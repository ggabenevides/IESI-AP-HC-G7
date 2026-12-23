"""Renomeação do status de caso AGUARDANDO_APROVACAO para PRE_LAUDADO.

Cobre a carga da demo, a conversão de bancos de desenvolvimento no startup e a migração Alembic.
"""

import asyncio
import json
from pathlib import Path
import sqlite3

from alembic import command
from alembic.config import Config

from src.providers.implementations.reception_sqlite_provider import ReceptionSqliteProvider
from tests.test_reception_api import token

CASOS_PRE_LAUDADOS_DEMO = ("HP-0004/26", "CCV-0001/26")


def _status_no_banco(caminho_db: str, numero: str) -> tuple[str, str]:
    """Status da coluna e do payload JSON de um caso."""
    with sqlite3.connect(caminho_db) as conexao:
        status, payload = conexao.execute(
            "SELECT status, payload FROM ap_casos WHERE numero_interno = ?", (numero,)
        ).fetchone()
    return status, json.loads(payload).get("status")


def test_demo_carrega_casos_pre_laudados(demo_client):
    """Os casos da demo na etapa Aprovação chegam com o status novo."""
    cabecalho = token(demo_client, "admin")
    for numero in CASOS_PRE_LAUDADOS_DEMO:
        resposta = demo_client.get(f"/api/ap/casos/{numero}", headers=cabecalho)
        assert resposta.status_code == 200, resposta.text
        assert resposta.json()["status"] == "PRE_LAUDADO"


def test_sincronizar_status_renomeados_converte_coluna_e_payload_e_e_idempotente(demo_client):
    """Um banco de desenvolvimento com o nome antigo é convertido, e repetir não altera nada."""
    caminho_db = demo_client.app.state.app_db.engine.url.database
    numero = CASOS_PRE_LAUDADOS_DEMO[0]
    with sqlite3.connect(caminho_db) as conexao:
        conexao.execute(
            "UPDATE ap_casos SET status = 'AGUARDANDO_APROVACAO', "
            "payload = json_set(payload, '$.status', 'AGUARDANDO_APROVACAO') "
            "WHERE numero_interno = ?",
            (numero,),
        )
        conexao.commit()
    assert _status_no_banco(caminho_db, numero) == ("AGUARDANDO_APROVACAO", "AGUARDANDO_APROVACAO")

    async def sincronizar() -> int:
        async with demo_client.app.state.app_db.async_session_maker() as session:
            convertidos = await ReceptionSqliteProvider(session).sincronizar_status_renomeados()
            await session.commit()
            return convertidos

    assert asyncio.run(sincronizar()) == 1
    assert _status_no_banco(caminho_db, numero) == ("PRE_LAUDADO", "PRE_LAUDADO")
    assert asyncio.run(sincronizar()) == 0


def test_migracao_alembic_renomeia_status_e_faz_downgrade(tmp_path, monkeypatch):
    """A migração troca o status na coluna e no payload; o downgrade restaura o nome antigo."""
    caminho_db = tmp_path / "migracao_pre_laudado.db"
    dsn = f"sqlite+aiosqlite:///{caminho_db.as_posix()}"
    monkeypatch.setenv("SQLITE_DSN", dsn)
    monkeypatch.setenv("APP_DB_URL", dsn)
    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))

    command.upgrade(cfg, "c7a9e2f4b815")
    with sqlite3.connect(caminho_db) as conexao:
        casos = [
            ("HP-9001/26", "9000001", "AGUARDANDO_APROVACAO"),
            ("HP-9002/26", "9000002", "EM_MICROSCOPIA"),
        ]
        for numero, codigo, status in casos:
            conexao.execute(
                "INSERT INTO ap_solicitacoes (id, codigo_solicitacao, tipo_exame, situacao_recepcao, data_solicitacao, payload) "
                "VALUES (?, ?, 'HP', 'RECEBIDA', '2026-12-01', '{}')",
                (f"{codigo}:HP", codigo),
            )
            # Formato com espaços, como o payload legado da demo.
            payload = json.dumps({"numeroInterno": numero, "status": status})
            conexao.execute(
                "INSERT INTO ap_casos (numero_interno, solicitacao_id, tipo_exame, status, data_entrada, payload) "
                "VALUES (?, ?, 'HP', ?, '2026-12-01', ?)",
                (numero, f"{codigo}:HP", status, payload),
            )
        conexao.commit()

    command.upgrade(cfg, "head")
    assert _status_no_banco(str(caminho_db), "HP-9001/26") == ("PRE_LAUDADO", "PRE_LAUDADO")
    assert _status_no_banco(str(caminho_db), "HP-9002/26") == ("EM_MICROSCOPIA", "EM_MICROSCOPIA")

    command.downgrade(cfg, "c7a9e2f4b815")
    assert _status_no_banco(str(caminho_db), "HP-9001/26") == ("AGUARDANDO_APROVACAO", "AGUARDANDO_APROVACAO")
