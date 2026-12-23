"""Testes de designação de patologista pela Coordenação (add-pathologist-assignment)."""

import json
import sqlite3

from tests.test_reception_api import token


ELEGIVEIS = "/api/ap/patologistas-elegiveis"
DESIGNAR = "/api/ap/casos/patologista"
FILA_MICROSCOPIA = "/api/ap/microscopia/fila"
FILA_APROVACAO = "/api/ap/microscopia/aprovacao/fila"
PAINEL_RESUMO = "/api/ap/painel/resumo"


def _inserir_usuario_patologista(client, login: str, nome: str, ativo: bool = True) -> None:
    """Cria usuário local com perfil PATOLOGISTA_PRECEPTOR para cenários de troca/inativo."""
    banco = client.app.state.app_db.engine.url.database
    with sqlite3.connect(banco) as conexao:
        cursor = conexao.execute(
            "INSERT INTO usuario (login_institucional, nome, ativo) VALUES (?, ?, ?)",
            (login, nome, 1 if ativo else 0),
        )
        usuario_id = cursor.lastrowid
        perfil_id = conexao.execute(
            "SELECT id FROM perfil WHERE codigo = 'PATOLOGISTA_PRECEPTOR'"
        ).fetchone()[0]
        conexao.execute(
            "INSERT INTO usuario_perfil (usuario_id, perfil_id) VALUES (?, ?)",
            (usuario_id, perfil_id),
        )


def _auditoria(client, acao: str, recurso: str) -> list[dict]:
    banco = client.app.state.app_db.engine.url.database
    with sqlite3.connect(banco) as conexao:
        linhas = conexao.execute(
            "SELECT usuario, categoria, dados_anteriores, dados_novos, ip_origem "
            "FROM audit_logs WHERE acao = ? AND recurso = ? ORDER BY id ASC",
            (acao, recurso),
        ).fetchall()
    return [
        {
            "usuario": linha[0],
            "categoria": linha[1],
            "dadosAnteriores": json.loads(linha[2]) if linha[2] else None,
            "dadosNovos": json.loads(linha[3]) if linha[3] else None,
            "ipOrigem": linha[4],
        }
        for linha in linhas
    ]


def _receber_caso_hp(client) -> str:
    """Recebe a primeira solicitação pendente HP disponível e retorna seu número interno."""
    rec_headers = token(client, "recepcionista")
    pendentes = client.get("/api/ap/solicitacoes/pendentes", headers=rec_headers).json()
    hp = next(item for item in pendentes if item.get("tipoExameSugerido") == "HP")
    resposta = client.post(
        "/api/ap/recebimentos",
        headers=rec_headers,
        json={
            "solicitacaoId": hp["id"],
            "tipoExame": "HP",
            "urgente": True,
            "procedimento": "Biópsia",
        },
    )
    assert resposta.status_code == 201
    return resposta.json()["numeroInterno"]


def _forcar_caso_em_etapa(client, numero: str, status: str, etapa: str) -> None:
    """Ajusta status/etapa de um caso no banco de teste para exercitar filas médicas e painel."""
    banco = client.app.state.app_db.engine.url.database
    with sqlite3.connect(banco) as conexao:
        payload_str = conexao.execute(
            "SELECT payload FROM ap_casos WHERE numero_interno = ?",
            (numero,),
        ).fetchone()[0]
        payload = json.loads(payload_str)
        payload["status"] = status
        payload["etapaAtual"] = etapa
        conexao.execute(
            "UPDATE ap_casos SET status = ?, payload = ? WHERE numero_interno = ?",
            (status, json.dumps(payload, ensure_ascii=False), numero),
        )


def test_listar_patologistas_elegiveis_filtra_ativos_e_perfil(client):
    _inserir_usuario_patologista(client, "patologista2", "Dra. Helena Preceptora", ativo=True)
    _inserir_usuario_patologista(client, "patologista_inativo", "Dr. Inativo", ativo=False)

    admin_headers = token(client, "admin")
    resposta = client.get(ELEGIVEIS, headers=admin_headers)
    assert resposta.status_code == 200
    elegiveis = resposta.json()
    logins = {item["login"] for item in elegiveis}

    assert "patologista" in logins
    assert "patologista2" in logins
    assert "patologista_inativo" not in logins
    assert "residente" not in logins
    assert "admin" not in logins
    assert "processamento" not in logins
    for item in elegiveis:
        assert set(item.keys()) == {"login", "nome"}


def test_atribuicao_e_troca_com_historico_e_auditoria(client):
    _inserir_usuario_patologista(client, "patologista2", "Dra. Helena Preceptora", ativo=True)
    numero = _receber_caso_hp(client)
    admin_headers = token(client, "admin")

    # Atribuição inicial logo após recebimento (qualquer etapa ativa).
    resp1 = client.patch(
        DESIGNAR,
        headers=admin_headers,
        json={"numeroInterno": numero, "patologistaLogin": "patologista"},
    )
    assert resp1.status_code == 200
    caso1 = resp1.json()
    assert caso1["patologistaDesignado"] == {
        "login": "patologista",
        "nome": "Patologista / Preceptor",
    }

    # Confirma persistência tanto em GET /casos/{numero} quanto em GET /casos.
    detalhe = client.get(f"/api/ap/casos/{numero}", headers=admin_headers).json()
    assert detalhe["patologistaDesignado"]["login"] == "patologista"
    listagem = client.get("/api/ap/casos", headers=admin_headers).json()
    item_lista = next(c for c in listagem if c["numeroInterno"] == numero)
    assert item_lista["patologistaDesignado"]["login"] == "patologista"

    # Troca para segundo patologista em outra etapa (EM_MICROSCOPIA).
    _forcar_caso_em_etapa(client, numero, "EM_MICROSCOPIA", "MICROSCOPIA")
    resp2 = client.patch(
        DESIGNAR,
        headers=admin_headers,
        json={"numeroInterno": numero, "patologistaLogin": "PATOLOGISTA2"},
    )
    assert resp2.status_code == 200
    caso2 = resp2.json()
    assert caso2["patologistaDesignado"] == {
        "login": "patologista2",
        "nome": "Dra. Helena Preceptora",
    }

    # Histórico imutável contém os dois eventos PATOLOGISTA_DESIGNADO.
    eventos = [e for e in caso2["historico"] if e["evento"] == "PATOLOGISTA_DESIGNADO"]
    assert len(eventos) == 2
    assert eventos[0]["titulo"] == "Patologista designado"
    assert eventos[1]["titulo"] == "Patologista alterado"
    assert "Dra. Helena Preceptora" in eventos[1]["descricao"]

    # Auditoria NEGOCIO_CLINICO registra antes/depois e ip_origem nas duas operações.
    logs = _auditoria(client, "DESIGNAR_PATOLOGISTA", f"caso_ap:{numero}")
    assert len(logs) == 2
    assert logs[0]["categoria"] == "NEGOCIO_CLINICO"
    assert logs[0]["dadosAnteriores"] == {"patologistaDesignado": None}
    assert logs[0]["dadosNovos"]["patologistaDesignado"]["login"] == "patologista"
    assert logs[0]["ipOrigem"]
    assert logs[1]["dadosAnteriores"]["patologistaDesignado"]["login"] == "patologista"
    assert logs[1]["dadosNovos"]["patologistaDesignado"]["login"] == "patologista2"


def test_designacao_repetida_mesmo_patologista_eh_idempotente_sem_duplicar_historico_ou_auditoria(
    client,
):
    """PT-0009: designar novamente o mesmo patologista (mesmo com caixa/espaços diferentes) é no-op."""
    numero = _receber_caso_hp(client)
    admin_headers = token(client, "admin")

    primeira = client.patch(
        DESIGNAR,
        headers=admin_headers,
        json={"numeroInterno": numero, "patologistaLogin": "patologista"},
    )
    assert primeira.status_code == 200
    eventos_antes = [
        e for e in primeira.json()["historico"] if e["evento"] == "PATOLOGISTA_DESIGNADO"
    ]
    logs_antes = _auditoria(client, "DESIGNAR_PATOLOGISTA", f"caso_ap:{numero}")
    assert len(eventos_antes) == 1
    assert len(logs_antes) == 1

    # Repete a designação com o mesmo login (inclusive variando caixa/espaços) -> 200 sem novos registros.
    for login_repetido in ("patologista", "  PATOLOGISTA  "):
        repetida = client.patch(
            DESIGNAR,
            headers=admin_headers,
            json={"numeroInterno": numero, "patologistaLogin": login_repetido},
        )
        assert repetida.status_code == 200
        assert repetida.json()["patologistaDesignado"] == {
            "login": "patologista",
            "nome": "Patologista / Preceptor",
        }
        eventos_depois = [
            e for e in repetida.json()["historico"] if e["evento"] == "PATOLOGISTA_DESIGNADO"
        ]
        assert len(eventos_depois) == 1
        assert len(_auditoria(client, "DESIGNAR_PATOLOGISTA", f"caso_ap:{numero}")) == 1


def test_validacoes_422_409_404_e_403(client):
    _inserir_usuario_patologista(client, "patologista_inativo", "Dr. Inativo", ativo=False)
    numero = _receber_caso_hp(client)
    admin_headers = token(client, "admin")

    # 404 para caso inexistente.
    assert (
        client.patch(
            DESIGNAR,
            headers=admin_headers,
            json={"numeroInterno": "HP-9999/26", "patologistaLogin": "patologista"},
        ).status_code
        == 404
    )

    # 422 para login inexistente, inativo e sem perfil PATOLOGISTA_PRECEPTOR.
    for login_invalido in ("nao_existe", "patologista_inativo", "residente", "processamento", "admin"):
        assert (
            client.patch(
                DESIGNAR,
                headers=admin_headers,
                json={"numeroInterno": numero, "patologistaLogin": login_invalido},
            ).status_code
            == 422
        )

    # 403 para perfis sem permissão (ex.: processamento, patologista, residente).
    for perfil in ("processamento", "patologista", "residente"):
        hdr = token(client, perfil)
        assert client.get(ELEGIVEIS, headers=hdr).status_code == 403
        assert (
            client.patch(
                DESIGNAR,
                headers=hdr,
                json={"numeroInterno": numero, "patologistaLogin": "patologista"},
            ).status_code
            == 403
        )

    # 409 para caso encerrado / cancelado / arquivado / devolvido.
    for status_bloqueado in ("LAUDO_CONCLUIDO", "EM_ARQUIVAMENTO", "ARQUIVADO", "DEVOLVIDO", "CANCELADO"):
        _forcar_caso_em_etapa(client, numero, status_bloqueado, "ARQUIVO")
        assert (
            client.patch(
                DESIGNAR,
                headers=admin_headers,
                json={"numeroInterno": numero, "patologistaLogin": "patologista"},
            ).status_code
            == 409
        )


def test_rollback_atomico_em_falha_de_auditoria(client, monkeypatch):
    numero = _receber_caso_hp(client)
    admin_headers = token(client, "admin")

    async def falhar_auditoria(*args, **kwargs):
        raise RuntimeError("falha simulada na auditoria")

    monkeypatch.setattr("src.controllers.reception_controller.registrar_auditoria", falhar_auditoria)

    try:
        resp = client.patch(
            DESIGNAR,
            headers=admin_headers,
            json={"numeroInterno": numero, "patologistaLogin": "patologista"},
        )
        assert resp.status_code == 500
    except RuntimeError:
        pass

    detalhe = client.get(f"/api/ap/casos/{numero}", headers=admin_headers).json()
    assert detalhe.get("patologistaDesignado") is None
    assert not any(e["evento"] == "PATOLOGISTA_DESIGNADO" for e in detalhe["historico"])


def test_filas_microscopia_e_aprovacao_expoem_patologista_designado(client):
    numero = _receber_caso_hp(client)
    admin_headers = token(client, "admin")
    pat_headers = token(client, "patologista")

    _forcar_caso_em_etapa(client, numero, "EM_MICROSCOPIA", "MICROSCOPIA")
    fila_antes = client.get(FILA_MICROSCOPIA, headers=pat_headers).json()
    item_antes = next(i for i in fila_antes if i["numeroInterno"] == numero)
    assert item_antes["patologistaDesignado"] is None

    assert (
        client.patch(
            DESIGNAR,
            headers=admin_headers,
            json={"numeroInterno": numero, "patologistaLogin": "patologista"},
        ).status_code
        == 200
    )

    fila_micro = client.get(FILA_MICROSCOPIA, headers=pat_headers).json()
    item_micro = next(i for i in fila_micro if i["numeroInterno"] == numero)
    assert item_micro["patologistaDesignado"]["login"] == "patologista"

    _forcar_caso_em_etapa(client, numero, "AGUARDANDO_APROVACAO", "APROVACAO")
    fila_aprov = client.get(FILA_APROVACAO, headers=pat_headers).json()
    item_aprov = next(i for i in fila_aprov if i["numeroInterno"] == numero)
    assert item_aprov["patologistaDesignado"]["login"] == "patologista"


def test_painel_por_patologista_invariante_e_zero_pii(client):
    numero = _receber_caso_hp(client)
    admin_headers = token(client, "admin")

    # Obtém dados do paciente do caso criado para garantir que NENHUM apareça no painel.
    detalhe = client.get(f"/api/ap/casos/{numero}", headers=admin_headers).json()
    nome_paciente = detalhe["solicitacao"]["nomePaciente"]
    prontuario = detalhe["solicitacao"]["prontuario"]
    codigo_aghu = detalhe["solicitacao"]["codigoSolicitacao"]

    # Designa o caso e verifica invariante + ausência de PII.
    assert (
        client.patch(
            DESIGNAR,
            headers=admin_headers,
            json={"numeroInterno": numero, "patologistaLogin": "patologista"},
        ).status_code
        == 200
    )

    # Adiciona uma ocorrência paralela de IHQ ao mesmo caso para garantir que não haja dupla contagem.
    banco = client.app.state.app_db.engine.url.database
    with sqlite3.connect(banco) as conexao:
        max_seq = conexao.execute(
            "SELECT COALESCE(MAX(sequencia), 0) FROM ap_casos_etapa WHERE caso_numero = ?",
            (numero,),
        ).fetchone()[0]
        conexao.execute(
            "INSERT INTO ap_casos_etapa (caso_numero, etapa, sequencia, status, origem_execucao, codigo_interno_ihq, criado_em) "
            "VALUES (?, 'IHQ', ?, 'EM_ANDAMENTO', 'INTERNA', 'IH-9999/26', '2026-12-22T10:00:00Z')",
            (numero, max_seq + 1),
        )

    resumo = client.get(PAINEL_RESUMO, headers=admin_headers).json()
    assert "porPatologista" in resumo
    por_pat = resumo["porPatologista"]
    assert sum(item["ativos"] for item in por_pat) == resumo["totais"]["ativos"]

    entrada_pat = next(item for item in por_pat if item["login"] == "patologista")
    assert entrada_pat["ativos"] >= 1
    assert any(item["login"] is None and item["nome"] == "Pendente de designação" for item in por_pat)

    # Zero PII de paciente no payload do painel (RN-05).
    texto_resumo = json.dumps(resumo, ensure_ascii=False)
    assert numero not in texto_resumo
    assert nome_paciente not in texto_resumo
    if prontuario:
        assert prontuario not in texto_resumo
    if codigo_aghu:
        assert codigo_aghu not in texto_resumo
