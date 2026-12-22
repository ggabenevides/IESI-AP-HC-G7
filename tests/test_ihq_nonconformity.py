"""Testes de rejeição/impedimento na bancada de IHQ (IHQ-0007)."""

import json
import sqlite3

import pytest

from src.helpers.caso_etapa_helper import RETORNOS, ler_retorno, observacao_retorno
from src.helpers.ihq_helper import MOTIVOS_NC_IHQ
from tests.test_reception_api import token


BANCADA_IHQ = "/api/ap/ihq/bancada"
FILA_IHQ = "/api/ap/ihq/fila"
NC_IHQ = "/api/ap/ihq/nao-conformidades"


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


def test_codigo_ihq_interrompida_e_motivos_provisorios():
    assert RETORNOS["IHQ_INTERROMPIDA"] == ("ERRO", "IHQ rejeitada/interrompida")
    assert ler_retorno(observacao_retorno("IHQ_INTERROMPIDA", "IH-0003/26: Bloco esgotado"))["tipo"] == "ERRO"
    assert "MATERIAL_INSUFICIENTE" in MOTIVOS_NC_IHQ
    assert "OUTROS" in MOTIVOS_NC_IHQ


def test_rejeicao_ihq_isola_hp_encerra_rodadas_e_ocorrencia_e_exibe_no_detalhe(demo_client):
    ihq_headers = token(demo_client, "ihq")
    patol_headers = token(demo_client, "patologista")

    # RBAC: perfis sem ihq:registrar recebem 403.
    for perfil in ("recepcionista", "macroscopia", "processamento", "arquivo"):
        assert (
            demo_client.post(
                NC_IHQ,
                headers=token(demo_client, perfil),
                json={"codigoInternoIhq": "IH-0003/26", "motivo": "MATERIAL_INSUFICIENTE"},
            ).status_code
            == 403
        )

    # Validações 422: OUTROS sem justificativa e motivo inválido.
    assert (
        demo_client.post(
            NC_IHQ,
            headers=ihq_headers,
            json={"codigoInternoIhq": "IH-0003/26", "motivo": "OUTROS"},
        ).status_code
        == 422
    )
    assert (
        demo_client.post(
            NC_IHQ,
            headers=ihq_headers,
            json={"codigoInternoIhq": "IH-0003/26", "motivo": "INVALIDO"},
        ).status_code
        == 422
    )

    bancada_antes = demo_client.get(
        BANCADA_IHQ, headers=ihq_headers, params={"codigo": "IH-0003/26"}
    ).json()
    caso_numero = bancada_antes["caso"]["numeroInterno"]
    status_hp_antes = bancada_antes["caso"]["status"]
    etapa_hp_antes = bancada_antes["caso"]["etapaAtual"]

    resp = demo_client.post(
        NC_IHQ,
        headers=ihq_headers,
        json={
            "codigoInternoIhq": "IH-0003/26",
            "motivo": "MATERIAL_INSUFICIENTE",
            "justificativa": "Bloco esgotado após cortes seriados.",
        },
    )
    assert resp.status_code == 200, resp.text
    corpo = resp.json()
    assert corpo["desfecho"] == "REJEITAR_IHQ"
    assert corpo["exame"]["status"] == "CANCELADA"
    assert corpo["exame"]["impedimento"]["motivo"] == "MATERIAL_INSUFICIENTE"
    assert corpo["exame"]["impedimento"]["justificativa"] == "Bloco esgotado após cortes seriados."
    assert corpo["naoConformidade"]["setor"] == "IHQ"
    assert corpo["naoConformidade"]["etapaCodigo"] == "IHQ"
    assert corpo["naoConformidade"]["observacao"] == "Bloco esgotado após cortes seriados."
    assert all(r["status"] == "CANCELADA" for r in corpo["bancada"]["rodadas"])
    assert corpo["ocorrencia"]["status"] == "DISPENSADA"
    assert "IHQ_INTERROMPIDA" in (corpo["ocorrencia"]["observacao"] or "")

    # Caso HP de origem NUNCA é alterado nem cancelado.
    caso_detalhe = demo_client.get(f"/api/ap/casos/{caso_numero}", headers=patol_headers).json()
    assert caso_detalhe["status"] == status_hp_antes
    assert caso_detalhe["etapaAtual"] == etapa_hp_antes
    ihq_no_detalhe = next(i for i in caso_detalhe["ihqs"] if i["codigoInternoIhq"] == "IH-0003/26")
    assert ihq_no_detalhe["impedimento"]["motivo"] == "MATERIAL_INSUFICIENTE"
    assert ihq_no_detalhe["impedimento"]["justificativa"] == "Bloco esgotado após cortes seriados."
    assert any(
        nc["etapaCodigo"] == "IHQ" and nc["observacao"] == "Bloco esgotado após cortes seriados."
        for nc in caso_detalhe["naoConformidades"]
    )

    # Sai da fila ativa da IHQ e nova tentativa responde 409.
    assert "IH-0003/26" not in [
        i["codigoInternoIhq"] for i in demo_client.get(FILA_IHQ, headers=ihq_headers).json()
    ]
    assert (
        demo_client.post(
            NC_IHQ,
            headers=ihq_headers,
            json={"codigoInternoIhq": "IH-0003/26", "motivo": "REACAO_INCONCLUSIVA"},
        ).status_code
        == 409
    )

    # Auditoria NEGOCIO_CLINICO registrada.
    logs = _auditoria(demo_client, "IHQ_NAO_CONFORMIDADE", "exame_ihq:IH-0003/26")
    assert len(logs) == 1
    assert logs[0]["categoria"] == "NEGOCIO_CLINICO"
    assert logs[0]["dadosNovos"]["impedimento"]["motivo"] == "MATERIAL_INSUFICIENTE"
    assert logs[0]["ipOrigem"] is not None


def test_falha_auditoria_nc_ihq_reverte_transacao(demo_client, monkeypatch):
    ihq_headers = token(demo_client, "ihq")

    async def falhar(*args, **kwargs):
        raise RuntimeError("auditoria indisponível")

    with monkeypatch.context() as patch, pytest.raises(RuntimeError):
        patch.setattr("src.controllers.ihq_controller.registrar_auditoria", falhar)
        demo_client.post(
            NC_IHQ,
            headers=ihq_headers,
            json={"codigoInternoIhq": "IH-0003/26", "motivo": "FALHA_CONTROLE_TECNICO"},
        )

    bancada = demo_client.get(
        BANCADA_IHQ, headers=ihq_headers, params={"codigo": "IH-0003/26"}
    ).json()
    assert bancada["exame"]["status"] == "EM_EXECUCAO_INTERNA"
    assert bancada["rodadas"][0]["status"] == "EM_EXECUCAO"
