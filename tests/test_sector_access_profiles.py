"""Verificações de autenticação mock e autorização por perfil do Sistema AP."""

from src.auth.authorization import Perfil, Permissao, resolver_permissoes
from src.auth.auth import AuthHandler, MockIdentityProvider


def autenticar(client, usuario: str, senha: str = "demo") -> dict[str, str]:
    resposta = client.post("/api/login", data={"username": usuario, "password": senha})
    assert resposta.status_code == 200
    return {"Authorization": f"Bearer {resposta.json()['access_token']}"}


def test_catalogo_contem_nove_perfis_e_nega_permissoes_desconhecidas():
    assert len(list(Perfil)) == 9
    assert resolver_permissoes(["PERFIL_INEXISTENTE"]) == []
    assert Permissao.DEVOLUCOES_ALTERAR_SITUACAO.value in resolver_permissoes([Perfil.RECEPCIONISTA.value])
    assert Permissao.DEVOLUCOES_ALTERAR_SITUACAO.value in resolver_permissoes([Perfil.COORDENACAO_ADMINISTRADOR.value])
    assert Permissao.DEVOLUCOES_ALTERAR_SITUACAO.value not in resolver_permissoes([Perfil.CITOTECNICO.value])


def test_login_retorna_perfis_e_permissoes_resolvidas(client):
    headers = autenticar(client, "recepcionista")
    resposta = client.get("/api/users/me", headers=headers)

    assert resposta.status_code == 200
    assert resposta.json()["profiles"] == [Perfil.RECEPCIONISTA.value]
    assert Permissao.RECEPCAO_RECEBER.value in resposta.json()["permissions"]
    assert Permissao.DEVOLUCOES_CONSULTAR.value in resposta.json()["permissions"]
    assert Permissao.DEVOLUCOES_ALTERAR_SITUACAO.value in resposta.json()["permissions"]
    assert Permissao.CASOS_CANCELAR.value not in resposta.json()["permissions"]


def test_login_ignora_perfis_e_permissoes_forjados_pelo_cliente(client):
    resposta = client.post("/api/login", data={
        "username": "recepcionista",
        "password": "demo",
        "profiles": Perfil.COORDENACAO_ADMINISTRADOR.value,
        "permissions": Permissao.CASOS_CANCELAR.value,
    })

    assert resposta.status_code == 200
    headers = {"Authorization": f"Bearer {resposta.json()['access_token']}"}
    identidade = client.get("/api/users/me", headers=headers)

    assert identidade.status_code == 200
    assert identidade.json()["profiles"] == [Perfil.RECEPCIONISTA.value]
    assert Permissao.CASOS_CANCELAR.value not in identidade.json()["permissions"]
    assert client.post("/api/ap/casos/cancelamento", headers=headers, json={
        "numeroInterno": "HP-NAO-EXISTE/26",
        "motivo": "Tentativa com permissão forjada",
    }).status_code == 403


def test_identidades_mock_disponibilizam_os_nove_perfis(client):
    resposta = client.get("/api/auth/options")
    assert resposta.status_code == 200
    perfis_disponiveis = {perfil for usuario in resposta.json()["users"] for perfil in usuario["profiles"]}
    assert perfis_disponiveis == {perfil.value for perfil in Perfil}


def test_usuario_sem_perfil_autentica_mas_nao_acessa_endpoint_de_dados(client):
    headers = autenticar(client, "sem-perfil")
    assert client.get("/api/users/me", headers=headers).status_code == 200
    assert client.get("/api/pacientes", headers=headers).status_code == 403


def test_admin_local_nao_tem_permissao_total_por_grupo(client):
    headers = autenticar(client, "admin", "admin")
    assert client.get("/api/admin-only-data", headers=headers).status_code == 200
    assert client.get("/api/admin/ad-user-search/maria.souza", headers=headers).status_code == 200


def test_operacao_admin_recusa_perfil_sem_permissao(client):
    headers = autenticar(client, "recepcionista")
    assert client.get("/api/admin-only-data", headers=headers).status_code == 403


def test_uniao_de_multiplos_perfis(client):
    headers = autenticar(client, "recepcao-coordenacao")
    dados = client.get("/api/users/me", headers=headers).json()
    assert len(dados["profiles"]) == 2
    assert Permissao.RECEPCAO_RECEBER.value in dados["permissions"]
    assert Permissao.DEVOLUCOES_CONSULTAR.value in dados["permissions"]
    assert Permissao.DEVOLUCOES_ALTERAR_SITUACAO.value in dados["permissions"]
    assert Permissao.CASOS_CANCELAR.value in dados["permissions"]


def test_provedor_mock_nao_e_selecionado_em_producao(monkeypatch):
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("AUTH_PROVIDER", "mock")
    try:
        AuthHandler()
    except RuntimeError as erro:
        assert "proibido em produção" in str(erro)
    else:
        raise AssertionError("O provedor mock foi aceito em produção")


def test_adapter_mock_valida_apenas_identidades_configuradas():
    provider = MockIdentityProvider()
    assert provider.authenticate("citotecnico", "demo")["profiles"] == [Perfil.CITOTECNICO.value]
    assert provider.authenticate("sem-perfil", "demo")["permissions"] == []


def test_laudo_na_ficha_somente_para_arquivo_e_coordenacao(client):
    """`ficha:imprimir_laudo` só para Técnico do Arquivo e Coordenação (add-archive-case-sheet)."""
    permissao = Permissao.FICHA_IMPRIMIR_LAUDO.value
    com_permissao = {"arquivo": "demo", "admin": "admin", "recepcao-coordenacao": "demo"}
    sem_permissao = ["recepcionista", "macroscopia", "processamento", "ihq", "residente",
                     "patologista", "citotecnico", "sem-perfil"]

    for usuario, senha in com_permissao.items():
        dados = client.get("/api/users/me", headers=autenticar(client, usuario, senha)).json()
        assert permissao in dados["permissions"], usuario
    for usuario in sem_permissao:
        dados = client.get("/api/users/me", headers=autenticar(client, usuario)).json()
        assert permissao not in dados["permissions"], usuario

    concedida = {perfil for perfil in Perfil if permissao in resolver_permissoes([perfil.value])}
    assert concedida == {Perfil.TECNICO_ARQUIVO, Perfil.COORDENACAO_ADMINISTRADOR}


def test_matriz_rbac_completa_200_e_403_por_perfil_em_todos_os_modulos(client):
    """Garante 200 e 403 para todos os 9 perfis + sem-perfil + recepcao-coordenacao em todos os módulos."""
    usuarios = {
        "recepcionista": autenticar(client, "recepcionista"),
        "macroscopia": autenticar(client, "macroscopia"),
        "processamento": autenticar(client, "processamento"),
        "ihq": autenticar(client, "ihq"),
        "residente": autenticar(client, "residente"),
        "patologista": autenticar(client, "patologista"),
        "citotecnico": autenticar(client, "citotecnico"),
        "arquivo": autenticar(client, "arquivo"),
        "admin": autenticar(client, "admin", "admin"),
        "recepcao-coordenacao": autenticar(client, "recepcao-coordenacao"),
        "sem-perfil": autenticar(client, "sem-perfil"),
    }

    todos_com_perfil = set(usuarios.keys()) - {"sem-perfil"}
    matriz_get: list[tuple[str, set[str]]] = [
        # Consulta de casos e solicitações
        ("/api/ap/casos", todos_com_perfil),
        ("/api/ap/casos/busca?termo=HP&limite=5", todos_com_perfil),
        ("/api/ap/solicitacoes/pendentes", todos_com_perfil),
        ("/api/solicitacoes", todos_com_perfil),
        # Devoluções e auditoria
        ("/api/ap/devolucoes", {"recepcionista", "admin", "recepcao-coordenacao"}),
        ("/api/ap/auditoria", {"admin", "recepcao-coordenacao"}),
        # Bancadas
        ("/api/ap/macroscopia/fila", {"macroscopia", "residente"}),
        ("/api/ap/macroscopia/mascaras", {"macroscopia", "residente"}),
        ("/api/ap/processamento/fila", {"processamento"}),
        ("/api/ap/ihq/fila", {"ihq"}),
        # Microscopia e fila de aprovação (D-002: somente PATOLOGISTA_PRECEPTOR revisa/aprova)
        ("/api/ap/microscopia/fila", {"residente", "patologista", "admin", "recepcao-coordenacao"}),
        ("/api/ap/microscopia/aprovacao/fila", {"patologista"}),
        # Documentos clínicos (403 explícito para Recepção e Arquivo)
        ("/api/ap/documentos", {"ihq", "residente", "patologista", "admin", "recepcao-coordenacao"}),
        # Gestão exclusiva da Coordenação: máscaras, catálogos e painel
        ("/api/ap/mascaras", {"admin", "recepcao-coordenacao"}),
        ("/api/ap/ihq/catalogos/anticorpos", {"admin", "recepcao-coordenacao"}),
        ("/api/ap/catalogos/coloracoes", {"admin", "recepcao-coordenacao"}),
        (
            "/api/ap/catalogos/coloracoes/ativas",
            {"macroscopia", "residente", "processamento", "admin", "recepcao-coordenacao"},
        ),
        ("/api/ap/painel/resumo", {"admin", "recepcao-coordenacao"}),
        ("/api/ap/patologistas-elegiveis", {"admin", "recepcao-coordenacao"}),
    ]

    for rota, permitidos in matriz_get:
        for usuario, headers in usuarios.items():
            resposta = client.get(rota, headers=headers)
            if usuario in permitidos:
                assert resposta.status_code == 200, f"{usuario} deveria ter 200 em {rota}, obteve {resposta.status_code}"
            else:
                assert resposta.status_code == 403, f"{usuario} deveria ter 403 em {rota}, obteve {resposta.status_code}"


def test_segregacao_critica_aprovacao_documentos_mascaras_e_catalogos(client):
    """Confirma invariantes críticas do HC: D-002 (só patologista aprova), catálogos/máscaras só admin e docs 403 Recepção/Arquivo."""
    # D-002: apenas PATOLOGISTA_PRECEPTOR possui microscopia:revisar_parecer.
    com_revisao = {
        p for p in Perfil if Permissao.MICROSCOPIA_REVISAR_PARECER.value in resolver_permissoes([p.value])
    }
    assert com_revisao == {Perfil.PATOLOGISTA_PRECEPTOR}

    # Máscaras, catálogos técnicos e designação de patologista exclusivos de COORDENACAO_ADMINISTRADOR.
    com_mascaras = {p for p in Perfil if Permissao.MASCARAS_GERENCIAR.value in resolver_permissoes([p.value])}
    com_catalogos = {p for p in Perfil if Permissao.IHQ_GERENCIAR_CATALOGOS.value in resolver_permissoes([p.value])}
    com_designacao = {
        p for p in Perfil if Permissao.CASOS_DESIGNAR_PATOLOGISTA.value in resolver_permissoes([p.value])
    }
    assert com_mascaras == {Perfil.COORDENACAO_ADMINISTRADOR}
    assert com_catalogos == {Perfil.COORDENACAO_ADMINISTRADOR}
    assert com_designacao == {Perfil.COORDENACAO_ADMINISTRADOR}

    # Nenhum perfil sem COORDENACAO_ADMINISTRADOR pode chamar PATCH /api/ap/casos/patologista.
    for usuario in (
        "recepcionista",
        "macroscopia",
        "processamento",
        "ihq",
        "residente",
        "patologista",
        "citotecnico",
        "arquivo",
        "sem-perfil",
    ):
        hdr = autenticar(client, usuario)
        assert (
            client.patch(
                "/api/ap/casos/patologista",
                headers=hdr,
                json={"numeroInterno": "HP-0001/26", "patologistaLogin": "patologista"},
            ).status_code
            == 403
        )

    # COORDENACAO_ADMINISTRADOR recebe 403 em aprovação e devolução de parecer.
    admin_headers = autenticar(client, "admin", "admin")
    assert client.post(
        "/api/ap/microscopia/parecer/aprovacao",
        headers=admin_headers,
        json={"numeroInterno": "HP-0001/26"},
    ).status_code == 403
    assert client.post(
        "/api/ap/microscopia/parecer/devolucao",
        headers=admin_headers,
        json={"numeroInterno": "HP-0001/26", "motivo": "Teste"},
    ).status_code == 403

    # Recepção e Arquivo recebem 403 em todos os endpoints de documentos.
    for usuario in ("recepcionista", "arquivo"):
        hdr = autenticar(client, usuario)
        assert client.get("/api/ap/documentos", headers=hdr).status_code == 403
        assert client.get("/api/ap/documentos/1", headers=hdr).status_code == 403
        assert client.get("/api/ap/documentos/1/download", headers=hdr).status_code == 403
