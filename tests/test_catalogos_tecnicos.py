"""Testes de API, migração, RBAC, auditoria e integração dos catálogos técnicos (IHQ-0006)."""

import importlib.util
import json
from pathlib import Path
import sqlite3

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
import sqlalchemy as sa

from src.auth.authorization import Perfil, Permissao, resolver_permissoes
from src.helpers.clivagem_helper import CATALOGO_COLORACOES
from src.main import app
from tests.test_macroscopia_api import CASSETES, CONCLUSAO, REGISTRO, clivado, formulario
from tests.test_processamento_api import BANCADA as PROC_BANCADA
from tests.test_processamento_api import CHEGADA as PROC_CHEGADA
from tests.test_processamento_api import CONCLUIR as PROC_CONCLUIR
from tests.test_processamento_api import LAMINAS as PROC_LAMINAS
from tests.test_processamento_api import SUGERIDAS as PROC_SUGERIDAS
from tests.test_processamento_api import conferir_todos
from tests.test_reception_api import token


ANTICORPOS = "/api/ap/ihq/catalogos/anticorpos"
COLORACOES = "/api/ap/catalogos/coloracoes"
COLORACOES_ATIVAS = "/api/ap/catalogos/coloracoes/ativas"
IHQ_BANCADA = "/api/ap/ihq/bancada"
IHQ_RODADAS = "/api/ap/ihq/rodadas"


def _auditoria(client, acao: str) -> list[dict]:
    """Lê registros de auditoria diretamente de `audit_logs` para a ação informada."""
    banco = client.app.state.app_db.engine.url.database
    with sqlite3.connect(banco) as conexao:
        linhas = conexao.execute(
            "SELECT usuario, categoria, recurso, dados_anteriores, dados_novos, ip_origem "
            "FROM audit_logs WHERE acao = ? ORDER BY id ASC",
            (acao,),
        ).fetchall()
    return [
        {
            "usuario": usuario,
            "categoria": categoria,
            "recurso": recurso,
            "dadosAnteriores": json.loads(anterior) if anterior else None,
            "dadosNovos": json.loads(novo) if novo else None,
            "ipOrigem": ip,
        }
        for usuario, categoria, recurso, anterior, novo, ip in linhas
    ]


def _carregar_modulo_migracao():
    caminho = (
        Path(__file__).resolve().parent.parent
        / "alembic"
        / "versions"
        / "d4f8a1c3e920_add_coloracoes_especiais_catalog.py"
    )
    spec = importlib.util.spec_from_file_location("migracao_coloracoes_especiais", caminho)
    modulo = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(modulo)
    return modulo


# --- 1. Migração Alembic e carga inicial idempotente ---------------------------------------


def test_migracao_alembic_cria_e_popula_coloracoes_especiais_idempotentemente(
    tmp_path, monkeypatch
):
    caminho_db = tmp_path / "alembic_catalogos.db"
    dsn = f"sqlite+aiosqlite:///{caminho_db.as_posix()}"
    monkeypatch.setenv("APP_DB_URL", dsn)
    monkeypatch.setenv("SQLITE_DSN", dsn)

    cfg = Config("alembic.ini")
    command.upgrade(cfg, "c7a9e2f4b815")

    with sqlite3.connect(caminho_db) as conexao:
        tabelas = {
            linha[0]
            for linha in conexao.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        assert "ap_coloracoes_especiais" not in tabelas

    command.upgrade(cfg, "head")

    with sqlite3.connect(caminho_db) as conexao:
        linhas = conexao.execute(
            "SELECT codigo, nome, ativo FROM ap_coloracoes_especiais ORDER BY codigo"
        ).fetchall()
        assert len(linhas) == len(CATALOGO_COLORACOES)
        codigos = {codigo for codigo, _, _ in linhas}
        assert codigos == {item["codigo"] for item in CATALOGO_COLORACOES}
        assert "HE" not in codigos
        assert all(ativo == 1 for _, _, ativo in linhas)

    # Idempotência explícita da rotina de seed.
    modulo = _carregar_modulo_migracao()
    engine_sync = sa.create_engine(f"sqlite:///{caminho_db.as_posix()}")
    with engine_sync.begin() as conn:
        assert modulo.seed_coloracoes_especiais(conn) == 0
    engine_sync.dispose()

    command.downgrade(cfg, "c7a9e2f4b815")
    with sqlite3.connect(caminho_db) as conexao:
        tabelas = {
            linha[0]
            for linha in conexao.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        assert "ap_coloracoes_especiais" not in tabelas

    command.upgrade(cfg, "head")
    with sqlite3.connect(caminho_db) as conexao:
        assert conexao.execute("SELECT COUNT(*) FROM ap_coloracoes_especiais").fetchone() == (
            len(CATALOGO_COLORACOES),
        )


def test_lifespan_garante_carga_inicial_idempotente_de_coloracoes(tmp_path, monkeypatch):
    test_dsn = f"sqlite+aiosqlite:///{(tmp_path / 'lifespan.db').as_posix()}"
    monkeypatch.setenv("APP_DB_URL", test_dsn)
    monkeypatch.setenv("SQLITE_DSN", test_dsn)
    monkeypatch.setattr("src.config.settings.AP_REQUEST_FIXTURE", "minimal")

    with TestClient(app) as client_1:
        lista_1 = client_1.get(COLORACOES, headers=token(client_1, "admin")).json()
        assert len(lista_1) == len(CATALOGO_COLORACOES)
        assert all(item["codigo"] != "HE" for item in lista_1)

    with TestClient(app) as client_2:
        lista_2 = client_2.get(COLORACOES, headers=token(client_2, "admin")).json()
        assert len(lista_2) == len(CATALOGO_COLORACOES)


# --- 2. RBAC -------------------------------------------------------------------------------


def test_permissao_ihq_gerenciar_catalogos_exclusiva_da_coordenacao():
    concedidos = {
        perfil
        for perfil in Perfil
        if Permissao.IHQ_GERENCIAR_CATALOGOS.value in resolver_permissoes([perfil.value])
    }
    assert concedidos == {Perfil.COORDENACAO_ADMINISTRADOR}


@pytest.mark.parametrize(
    "usuario",
    [
        "ihq",
        "macroscopia",
        "processamento",
        "residente",
        "patologista",
        "recepcionista",
        "citotecnico",
        "arquivo",
        "sem-perfil",
    ],
)
def test_rotas_administrativas_de_catalogos_recusam_outros_perfis_com_403(client, usuario):
    headers = token(client, usuario)
    assert client.get(ANTICORPOS, headers=headers).status_code == 403
    assert client.post(ANTICORPOS, headers=headers, json={"nome": "SOX10"}).status_code == 403
    assert client.put(f"{ANTICORPOS}/1", headers=headers, json={"nome": "SOX10"}).status_code == 403
    assert (
        client.patch(f"{ANTICORPOS}/1/situacao", headers=headers, json={"ativo": False}).status_code
        == 403
    )

    assert client.get(COLORACOES, headers=headers).status_code == 403
    assert (
        client.post(COLORACOES, headers=headers, json={"codigo": "ORCEINA", "nome": "Orceína"}).status_code
        == 403
    )
    assert (
        client.put(f"{COLORACOES}/1", headers=headers, json={"codigo": "ORCEINA", "nome": "Orceína"}).status_code
        == 403
    )
    assert (
        client.patch(f"{COLORACOES}/1/situacao", headers=headers, json={"ativo": False}).status_code
        == 403
    )


def test_endpoint_coloracoes_ativas_autoriza_bancadas_e_coordenacao_apenas(client):
    for autorizado in ("macroscopia", "residente", "processamento", "admin"):
        resposta = client.get(COLORACOES_ATIVAS, headers=token(client, autorizado))
        assert resposta.status_code == 200, autorizado
        assert len(resposta.json()) == len(CATALOGO_COLORACOES)

    for negado in ("recepcionista", "citotecnico", "arquivo", "ihq", "patologista", "sem-perfil"):
        assert client.get(COLORACOES_ATIVAS, headers=token(client, negado)).status_code == 403


def test_catalogos_nao_expoem_exclusao_fisica_delete(client):
    headers = token(client, "admin")
    assert client.delete(f"{ANTICORPOS}/1", headers=headers).status_code == 405
    assert client.delete(f"{COLORACOES}/1", headers=headers).status_code == 405


# --- 3. CRUD, duplicidade 409, validações 422 e auditoria CONFIGURACAO ---------------------


def test_crud_anticorpos_filtros_duplicidade_409_e_auditoria_configuracao(client):
    headers = token(client, "admin")

    # Validação 422 para nome vazio
    assert client.post(ANTICORPOS, headers=headers, json={"nome": "   "}).status_code == 422

    # Criação
    criado_resp = client.post(
        ANTICORPOS,
        headers=headers,
        json={
            "nome": "  SOX   10  ",
            "sigla": "  SOX10 ",
            "descricao": "  Marcador melanocítico  ",
            "disponivelInternamentePadrao": True,
        },
    )
    assert criado_resp.status_code == 201, criado_resp.text
    anticorpo = criado_resp.json()
    assert anticorpo["nome"] == "SOX 10"
    assert anticorpo["sigla"] == "SOX10"
    assert anticorpo["descricao"] == "Marcador melanocítico"
    assert anticorpo["disponivelInternamentePadrao"] is True
    assert anticorpo["ativo"] is True

    # Duplicidade case-insensitive e espaços extras -> 409
    assert (
        client.post(ANTICORPOS, headers=headers, json={"nome": "  sox 10  "}).status_code == 409
    )
    assert (
        client.post(ANTICORPOS, headers=headers, json={"nome": "SOX   10"}).status_code == 409
    )

    # Busca tolerante a acento e caixa
    busca = client.get(
        ANTICORPOS, headers=headers, params={"busca": "melanocitico"}
    ).json()
    assert [item["id"] for item in busca] == [anticorpo["id"]]

    # Edição
    editado = client.put(
        f"{ANTICORPOS}/{anticorpo['id']}",
        headers=headers,
        json={
            "nome": "SOX10",
            "sigla": "SOX10",
            "descricao": "Marcador neural e melanocítico",
            "disponivelInternamentePadrao": False,
        },
    )
    assert editado.status_code == 200, editado.text
    assert editado.json()["nome"] == "SOX10"
    assert editado.json()["disponivelInternamentePadrao"] is False

    # Desativação lógica
    desativado = client.patch(
        f"{ANTICORPOS}/{anticorpo['id']}/situacao", headers=headers, json={"ativo": False}
    )
    assert desativado.status_code == 200 and desativado.json()["ativo"] is False

    # Não aparece na listagem padrão, aparece com incluirDesativados=true
    ativos = client.get(ANTICORPOS, headers=headers).json()
    assert all(item["id"] != anticorpo["id"] for item in ativos)
    todos = client.get(
        ANTICORPOS, headers=headers, params={"incluirDesativados": True}
    ).json()
    assert any(item["id"] == anticorpo["id"] and item["ativo"] is False for item in todos)

    # Mesmo desativado, impede duplicidade (409)
    assert client.post(ANTICORPOS, headers=headers, json={"nome": "sox10"}).status_code == 409

    # Reativação
    reativado = client.patch(
        f"{ANTICORPOS}/{anticorpo['id']}/situacao", headers=headers, json={"ativo": True}
    )
    assert reativado.status_code == 200 and reativado.json()["ativo"] is True

    # Auditoria CONFIGURACAO
    for acao in (
        "ANTICORPO_CRIADO",
        "ANTICORPO_ALTERADO",
        "ANTICORPO_DESATIVADO",
        "ANTICORPO_REATIVADO",
    ):
        logs = _auditoria(client, acao)
        assert len(logs) == 1, acao
        assert logs[0]["categoria"] == "CONFIGURACAO"
        assert logs[0]["usuario"] == "admin"
        assert logs[0]["recurso"] == f"anticorpo:{anticorpo['id']}"
        assert logs[0]["dadosNovos"] is not None
        assert logs[0]["ipOrigem"] is not None
    assert _auditoria(client, "ANTICORPO_ALTERADO")[0]["dadosAnteriores"]["nome"] == "SOX 10"


def test_crud_coloracoes_regras_he_duplicidade_409_e_auditoria_configuracao(client):
    headers = token(client, "admin")

    # H&E implícita é recusada com 422
    assert (
        client.post(COLORACOES, headers=headers, json={"codigo": "HE", "nome": "H&E"}).status_code
        == 422
    )
    assert (
        client.post(COLORACOES, headers=headers, json={"codigo": " he ", "nome": "Hematoxilina"}).status_code
        == 422
    )
    # Campos vazios ou código inválido -> 422
    assert (
        client.post(COLORACOES, headers=headers, json={"codigo": " ", "nome": "Orceína"}).status_code
        == 422
    )
    assert (
        client.post(COLORACOES, headers=headers, json={"codigo": "ORCEINA!", "nome": "Orceína"}).status_code
        == 422
    )

    # Criação
    criada_resp = client.post(
        COLORACOES,
        headers=headers,
        json={"codigo": "  orceina  ", "nome": "  Orceína  de  Shikata "},
    )
    assert criada_resp.status_code == 201, criada_resp.text
    coloracao = criada_resp.json()
    assert coloracao["codigo"] == "ORCEINA"
    assert coloracao["nome"] == "Orceína de Shikata"
    assert coloracao["ativo"] is True

    # Duplicidade de código e nome (case-insensitive e espaços extras) -> 409
    assert (
        client.post(COLORACOES, headers=headers, json={"codigo": " orceina ", "nome": "Outra"}).status_code
        == 409
    )
    assert (
        client.post(
            COLORACOES,
            headers=headers,
            json={"codigo": "NOVA_COL", "nome": "  ORCEÍNA   DE SHIKATA  "},
        ).status_code
        == 409
    )
    # Duplicidade contra semente inicial
    assert (
        client.post(COLORACOES, headers=headers, json={"codigo": " giemsa ", "nome": "Outro"}).status_code
        == 409
    )

    # Busca tolerante a acentos
    filtradas = client.get(
        COLORACOES, headers=headers, params={"busca": "orceina"}
    ).json()
    assert [item["id"] for item in filtradas] == [coloracao["id"]]

    # Edição
    editada = client.put(
        f"{COLORACOES}/{coloracao['id']}",
        headers=headers,
        json={"codigo": "ORCEINA", "nome": "Orceína"},
    )
    assert editada.status_code == 200 and editada.json()["nome"] == "Orceína"

    # Desativação e reativação
    desativada = client.patch(
        f"{COLORACOES}/{coloracao['id']}/situacao", headers=headers, json={"ativo": False}
    )
    assert desativada.status_code == 200 and desativada.json()["ativo"] is False
    assert all(
        item["codigo"] != "ORCEINA"
        for item in client.get(COLORACOES_ATIVAS, headers=token(client, "macroscopia")).json()
    )
    # Continua bloqueando duplicidade mesmo desativada
    assert (
        client.post(COLORACOES, headers=headers, json={"codigo": "ORCEINA", "nome": "Nova"}).status_code
        == 409
    )

    reativada = client.patch(
        f"{COLORACOES}/{coloracao['id']}/situacao", headers=headers, json={"ativo": True}
    )
    assert reativada.status_code == 200 and reativada.json()["ativo"] is True

    for acao in (
        "COLORACAO_ESPECIAL_CRIADA",
        "COLORACAO_ESPECIAL_ALTERADA",
        "COLORACAO_ESPECIAL_DESATIVADA",
        "COLORACAO_ESPECIAL_REATIVADA",
    ):
        logs = _auditoria(client, acao)
        assert len(logs) == 1, acao
        assert logs[0]["categoria"] == "CONFIGURACAO"
        assert logs[0]["usuario"] == "admin"
        assert logs[0]["recurso"] == f"coloracao_especial:{coloracao['id']}"
        assert logs[0]["ipOrigem"] is not None


def test_falha_na_auditoria_faz_rollback_atomico_nos_catalogos(client, monkeypatch):
    headers = token(client, "admin")

    async def falhar(*args, **kwargs):
        raise RuntimeError("auditoria indisponível")

    with monkeypatch.context() as patch, pytest.raises(RuntimeError):
        patch.setattr("src.controllers.catalogo_controller.registrar_auditoria", falhar)
        client.post(ANTICORPOS, headers=headers, json={"nome": "ROLLBACK_AB"})

    assert all(
        item["nome"] != "ROLLBACK_AB"
        for item in client.get(
            ANTICORPOS, headers=headers, params={"incluirDesativados": True}
        ).json()
    )

    with monkeypatch.context() as patch, pytest.raises(RuntimeError):
        patch.setattr("src.controllers.catalogo_controller.registrar_auditoria", falhar)
        client.post(
            COLORACOES,
            headers=headers,
            json={"codigo": "ROLLBACK_COL", "nome": "Rollback Coloração"},
        )

    assert all(
        item["codigo"] != "ROLLBACK_COL"
        for item in client.get(
            COLORACOES, headers=headers, params={"incluirDesativados": True}
        ).json()
    )


# --- 4. Integração com IHQ, Macroscopia e Processamento + preservação histórica ------------


def test_novo_anticorpo_disponivel_na_ihq_e_desativacao_preserva_rodada_existente(demo_client):
    headers_admin = token(demo_client, "admin")
    headers_ihq = token(demo_client, "ihq")

    # Cadastra novo anticorpo
    novo = demo_client.post(
        ANTICORPOS,
        headers=headers_admin,
        json={
            "nome": "GATA3",
            "sigla": "GATA3",
            "descricao": "Marcador mamário/urotelial",
            "disponivelInternamentePadrao": True,
        },
    )
    assert novo.status_code == 201, novo.text
    anticorpo_id = novo.json()["id"]

    # Novo anticorpo aparece imediatamente na bancada da IHQ
    bancada = demo_client.get(
        IHQ_BANCADA, headers=headers_ihq, params={"codigo": "IH-0003/26"}
    ).json()
    assert any(item["id"] == anticorpo_id for item in bancada["catalogoAnticorpos"])

    # Adiciona novo anticorpo à rodada EM_EXECUCAO existente de IH-0003/26
    rodada = bancada["rodadas"][0]
    anticorpos_atualizados = [
        {"anticorpoId": item["anticorpoId"], "status": item["status"]}
        for item in rodada["anticorpos"]
    ] + [{"anticorpoId": anticorpo_id, "status": "EXECUTADO"}]
    upd = demo_client.put(
        IHQ_RODADAS,
        headers=headers_ihq,
        json={
            "codigoInternoIhq": "IH-0003/26",
            "rodadaId": rodada["id"],
            "anticorpos": anticorpos_atualizados,
        },
    )
    assert upd.status_code == 200, upd.text
    item_na_rodada = next(
        item for item in upd.json()["rodada"]["anticorpos"] if item["anticorpoId"] == anticorpo_id
    )
    assert item_na_rodada["disponibilidadeVerificada"] == "INTERNO"

    # Coordenação altera `disponivelInternamentePadrao` para False e desativa o anticorpo
    assert (
        demo_client.put(
            f"{ANTICORPOS}/{anticorpo_id}",
            headers=headers_admin,
            json={
                "nome": "GATA3",
                "sigla": "GATA3",
                "descricao": "Atualizado",
                "disponivelInternamentePadrao": False,
            },
        ).status_code
        == 200
    )
    assert (
        demo_client.patch(
            f"{ANTICORPOS}/{anticorpo_id}/situacao",
            headers=headers_admin,
            json={"ativo": False},
        ).status_code
        == 200
    )

    # Sai do catálogo ativo da bancada, mas a rodada já gravada mantém disponibilidade_verificada = INTERNO
    bancada_depois = demo_client.get(
        IHQ_BANCADA, headers=headers_ihq, params={"codigo": "IH-0003/26"}
    ).json()
    assert all(item["id"] != anticorpo_id for item in bancada_depois["catalogoAnticorpos"])
    item_preservado = next(
        item
        for item in bancada_depois["rodadas"][0]["anticorpos"]
        if item["anticorpoId"] == anticorpo_id
    )
    assert item_preservado["disponibilidadeVerificada"] == "INTERNO"
    assert item_preservado["status"] == "EXECUTADO"


def test_coloracao_customizada_uso_imediato_e_preservacao_historica_macro_e_processamento(client):
    headers_admin = token(client, "admin")
    headers_macro = token(client, "macroscopia")
    headers_proc = token(client, "processamento")

    # 1. Coordenação cadastra coloração customizada
    criada = client.post(
        COLORACOES,
        headers=headers_admin,
        json={"codigo": "ORCEINA", "nome": "Orceína"},
    )
    assert criada.status_code == 201, criada.text
    coloracao_id = criada.json()["id"]

    # 2. Uso imediato na Macroscopia (disponível no registro e aceita em cassete)
    numero = clivado(client)
    reg_antes = client.get(REGISTRO, headers=headers_macro, params={"numero": numero}).json()
    assert any(item["codigo"] == "ORCEINA" for item in reg_antes["catalogoColoracoes"])
    assert reg_antes["nomesColoracoes"]["ORCEINA"] == "Orceína"

    cassetes = reg_antes["cassetes"]
    cassete_a, cassete_b = cassetes[0], cassetes[1]
    marcou = client.put(
        CASSETES,
        headers=headers_macro,
        json={
            "numeroInterno": numero,
            "codigo": cassete_a["codigo"],
            "rotulo": cassete_a["rotulo"],
            "quantidadeFragmentos": 2,
            "descricao": cassete_a["descricao"],
            "coloracoesEspeciais": ["ORCEINA"],
        },
    )
    assert marcou.status_code == 200, marcou.text

    # 3. Coordenação desativa ORCEINA após já ter sido marcada no cassete A
    assert (
        client.patch(
            f"{COLORACOES}/{coloracao_id}/situacao",
            headers=headers_admin,
            json={"ativo": False},
        ).status_code
        == 200
    )

    # Macroscopia não oferece mais ORCEINA no seletor, mas mantém nome legível em nomesColoracoes
    reg_desativada = client.get(REGISTRO, headers=headers_macro, params={"numero": numero}).json()
    assert all(item["codigo"] != "ORCEINA" for item in reg_desativada["catalogoColoracoes"])
    assert reg_desativada["nomesColoracoes"]["ORCEINA"] == "Orceína"

    # Recusa marcar ORCEINA em OUTRO cassete (422)
    recusado_macro = client.put(
        CASSETES,
        headers=headers_macro,
        json={
            "numeroInterno": numero,
            "codigo": cassete_b["codigo"],
            "rotulo": cassete_b["rotulo"],
            "quantidadeFragmentos": 1,
            "descricao": cassete_b["descricao"],
            "coloracoesEspeciais": ["ORCEINA"],
        },
    )
    assert recusado_macro.status_code == 422

    # Permite editar descrição/fragmentos do cassete A preservando ORCEINA já gravada
    preservou_macro = client.put(
        CASSETES,
        headers=headers_macro,
        json={
            "numeroInterno": numero,
            "codigo": cassete_a["codigo"],
            "rotulo": cassete_a["rotulo"],
            "quantidadeFragmentos": 3,
            "descricao": "Descrição ajustada",
            "coloracoesEspeciais": ["ORCEINA"],
        },
    )
    assert preservou_macro.status_code == 200, preservou_macro.text

    # Conclui Macroscopia: laudo gerado resolve o nome legível "Orceína"
    entrada_conclusao = formulario(numero)
    entrada_conclusao["textoLaudo"] = ""
    concluiu_macro = client.post(
        CONCLUSAO, headers=token(client, "residente"), json=entrada_conclusao
    )
    assert concluiu_macro.status_code == 200, concluiu_macro.text
    assert "Orceína" in concluiu_macro.json()["registro"]["descricaoMacroscopica"]

    # 4. Processamento: assume o caso e gera lâminas sugeridas preservando ORCEINA do cassete A
    assert (
        client.post(PROC_CHEGADA, headers=headers_proc, json={"codigo": numero}).status_code == 200
    )
    conferir_todos(client, numero)
    bancada_proc = client.get(
        PROC_BANCADA, headers=headers_proc, params={"numero": numero}
    ).json()
    assert all(item["codigo"] != "ORCEINA" for item in bancada_proc["catalogoColoracoes"])
    assert bancada_proc["nomesColoracoes"]["ORCEINA"] == "Orceína"
    assert bancada_proc["nomesColoracoes"]["HE"] == "H&E"

    sugeridas = client.post(
        PROC_SUGERIDAS, headers=headers_proc, json={"numeroInterno": numero}
    )
    assert sugeridas.status_code == 200, sugeridas.text
    assert any(item["coloracao"] == "ORCEINA" for item in sugeridas.json()["laminas"])

    # Recusa criar nova lâmina avulsa com ORCEINA desativada (422)
    recusado_proc = client.post(
        PROC_LAMINAS,
        headers=headers_proc,
        json={
            "numeroInterno": numero,
            "codigoCassete": cassete_b["codigo"],
            "coloracao": "ORCEINA",
        },
    )
    assert recusado_proc.status_code == 422

    # Cadastra segunda coloração ativa (AZUL_TOLUIDINA) e cria lâmina imediatamente
    nova_proc = client.post(
        COLORACOES,
        headers=headers_admin,
        json={"codigo": "AZUL_TOLUIDINA", "nome": "Azul de Toluidina"},
    )
    assert nova_proc.status_code == 201
    aceita_proc = client.post(
        PROC_LAMINAS,
        headers=headers_proc,
        json={
            "numeroInterno": numero,
            "codigoCassete": cassete_b["codigo"],
            "coloracao": "AZUL_TOLUIDINA",
        },
    )
    assert aceita_proc.status_code == 200, aceita_proc.text

    # Conclui Processamento: detalhe do caso traz nomesColoracoes e registros com nomes legíveis
    concluiu_proc = client.post(
        PROC_CONCLUIR, headers=headers_proc, json={"numeroInterno": numero}
    )
    assert concluiu_proc.status_code == 200, concluiu_proc.text
    caso_final = client.get(f"/api/ap/casos/{numero}", headers=token(client, "admin")).json()
    assert caso_final["nomesColoracoes"]["ORCEINA"] == "Orceína"
    assert caso_final["nomesColoracoes"]["AZUL_TOLUIDINA"] == "Azul de Toluidina"
    assert caso_final["nomesColoracoes"]["HE"] == "H&E"

    registro_macro = next(
        r for r in caso_final["registros"] if r["etapa"] == "MACROSCOPIA"
    )
    assert "Orceína" in (registro_macro["texto"] or "")
    assert not any(campo["rotulo"].startswith("Amostra ") for campo in registro_macro["campos"])

    registro_proc = next(
        r for r in caso_final["registros"] if r["etapa"] == "PROCESSAMENTO"
    )
    valores_proc = " ".join(campo["valor"] for campo in registro_proc["campos"])
    assert "Orceína" in valores_proc
    assert "Azul de Toluidina" in valores_proc


def test_codigo_coloracao_imutavel_no_put_preserva_laminas_ja_gravadas(client):
    """IHQ-0006: após criar ORCEINA e usá-la numa lâmina, PUT com código diferente responde 422."""
    headers_admin = token(client, "admin")
    headers_macro = token(client, "macroscopia")
    headers_proc = token(client, "processamento")

    criada = client.post(
        COLORACOES,
        headers=headers_admin,
        json={"codigo": "ORCEINA", "nome": "Orceína"},
    )
    assert criada.status_code == 201, criada.text
    coloracao_id = criada.json()["id"]

    # Conclui Macroscopia e cria uma lâmina com ORCEINA no Processamento.
    numero = clivado(client)
    assert (
        client.post(CONCLUSAO, headers=token(client, "residente"), json=formulario(numero)).status_code
        == 200
    )
    assert (
        client.post(PROC_CHEGADA, headers=headers_proc, json={"codigo": numero}).status_code == 200
    )
    conferir_todos(client, numero)
    cassete_a = client.get(
        PROC_BANCADA, headers=headers_proc, params={"numero": numero}
    ).json()["cassetes"][0]
    lamina_resp = client.post(
        PROC_LAMINAS,
        headers=headers_proc,
        json={
            "numeroInterno": numero,
            "codigoCassete": cassete_a["codigo"],
            "coloracao": "ORCEINA",
        },
    )
    assert lamina_resp.status_code == 200, lamina_resp.text

    # Tentativa de alterar o código via PUT responde 422 e não libera ORCEINA para outro cadastro.
    tentativa_troca = client.put(
        f"{COLORACOES}/{coloracao_id}",
        headers=headers_admin,
        json={"codigo": "ORC_SHIKATA", "nome": "Orceína de Shikata"},
    )
    assert tentativa_troca.status_code == 422
    assert tentativa_troca.json()["detail"] == "O código da coloração é imutável após o cadastro."
    assert (
        client.post(
            COLORACOES,
            headers=headers_admin,
            json={"codigo": "ORCEINA", "nome": "Outra coisa"},
        ).status_code
        == 409
    )

    # PUT enviando apenas `nome` (ou `codigo` igual em outra caixa) responde 200 preservando o código.
    apenas_nome = client.put(
        f"{COLORACOES}/{coloracao_id}",
        headers=headers_admin,
        json={"nome": "Orceína de Shikata"},
    )
    assert apenas_nome.status_code == 200, apenas_nome.text
    assert apenas_nome.json()["codigo"] == "ORCEINA"
    assert apenas_nome.json()["nome"] == "Orceína de Shikata"

    mesmo_codigo = client.put(
        f"{COLORACOES}/{coloracao_id}",
        headers=headers_admin,
        json={"codigo": "  orceina  ", "nome": "Orceína Clássica"},
    )
    assert mesmo_codigo.status_code == 200, mesmo_codigo.text
    assert mesmo_codigo.json()["codigo"] == "ORCEINA"
    assert mesmo_codigo.json()["nome"] == "Orceína Clássica"

    # A lâmina já gravada mantém `coloracao == "ORCEINA"` e resolve o nome sem quebrar.
    bancada_proc = client.get(
        PROC_BANCADA, headers=headers_proc, params={"numero": numero}
    ).json()
    assert any(item["coloracao"] == "ORCEINA" for item in bancada_proc["laminas"])
    assert bancada_proc["nomesColoracoes"]["ORCEINA"] == "Orceína Clássica"
    caso_detalhe = client.get(f"/api/ap/casos/{numero}", headers=headers_macro).json()
    assert caso_detalhe["nomesColoracoes"]["ORCEINA"] == "Orceína Clássica"
