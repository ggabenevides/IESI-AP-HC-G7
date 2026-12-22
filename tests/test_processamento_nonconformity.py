"""Testes de não conformidade e rejeição na bancada de Processamento Técnico (PT-0006)."""

import json
import sqlite3

import pytest

from src.helpers.caso_etapa_helper import RETORNOS, ler_retorno, observacao_retorno
from src.helpers.processamento_helper import MOTIVOS_NC_PROCESSAMENTO
from tests.test_processamento_api import BANCADA, CONCLUIR, FILA, SUGERIDAS, assumido
from tests.test_reception_api import token


NC_PROCESSAMENTO = "/api/ap/processamento/nao-conformidades"
FILA_MACRO = "/api/ap/macroscopia/fila"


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


def test_codigos_retorno_e_motivos_provisorios_processamento():
    assert "RETORNO_ERRO_PROCESSAMENTO" in RETORNOS
    assert "EXAME_REJEITADO" in RETORNOS
    assert ler_retorno(observacao_retorno("RETORNO_ERRO_PROCESSAMENTO", "Falta cassete B"))["tipo"] == "ERRO"
    assert "OUTROS" in MOTIVOS_NC_PROCESSAMENTO
    assert "DIVERGENCIA_CASSETES" in MOTIVOS_NC_PROCESSAMENTO


def test_retorno_por_erro_a_macroscopia_com_selo_e_auditoria(client):
    numero = assumido(client)
    proc_headers = token(client, "processamento")
    macro_headers = token(client, "macroscopia")

    # Validação 422 para OUTROS sem justificativa e motivo inválido.
    assert (
        client.post(
            NC_PROCESSAMENTO,
            headers=proc_headers,
            json={"numeroInterno": numero, "motivo": "OUTROS", "desfecho": "RETORNO_MACROSCOPIA"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            NC_PROCESSAMENTO,
            headers=proc_headers,
            json={"numeroInterno": numero, "motivo": "INEXISTENTE", "desfecho": "RETORNO_MACROSCOPIA"},
        ).status_code
        == 422
    )

    resp = client.post(
        NC_PROCESSAMENTO,
        headers=proc_headers,
        json={
            "numeroInterno": numero,
            "motivo": "DIVERGENCIA_CASSETES",
            "justificativa": "Macro registrou 2 cassetes mas chegou apenas 1.",
            "desfecho": "RETORNO_MACROSCOPIA",
        },
    )
    assert resp.status_code == 200, resp.text
    corpo = resp.json()
    assert corpo["desfecho"] == "RETORNO_MACROSCOPIA"
    assert corpo["caso"]["status"] == "EM_MACROSCOPIA"
    assert corpo["caso"]["etapaAtual"] == "MACROSCOPIA"
    assert corpo["naoConformidade"]["etapaCodigo"] == "PROCESSAMENTO"
    assert corpo["naoConformidade"]["observacao"] == "Macro registrou 2 cassetes mas chegou apenas 1."

    # Sai da fila do Processamento e entra na fila da Macroscopia com selo de retorno por erro.
    assert numero not in [i["numeroInterno"] for i in client.get(FILA, headers=proc_headers).json()]
    fila_macro = client.get(FILA_MACRO, headers=macro_headers).json()
    item_macro = next(i for i in fila_macro if i["numeroInterno"] == numero)
    assert item_macro["situacao"] == "PENDENTE"
    assert item_macro["retorno"]["tipo"] == "ERRO"
    assert item_macro["retorno"]["codigo"] == "RETORNO_ERRO_PROCESSAMENTO"

    # Auditoria NEGOCIO_CLINICO registrada.
    logs = _auditoria(client, "PROCESSAMENTO_NAO_CONFORMIDADE", f"caso_ap:{numero}")
    assert len(logs) == 1
    assert logs[0]["categoria"] == "NEGOCIO_CLINICO"
    assert logs[0]["dadosNovos"]["desfecho"] == "RETORNO_MACROSCOPIA"
    assert logs[0]["ipOrigem"] is not None


def test_rejeitar_exame_no_processamento_preserva_casos_cancelar_403_e_409_pos_conclusao(client):
    numero = assumido(client)
    proc_headers = token(client, "processamento")

    # RBAC: perfis sem processamento:registrar recebem 403.
    for perfil in ("recepcionista", "macroscopia", "ihq", "arquivo"):
        assert (
            client.post(
                NC_PROCESSAMENTO,
                headers=token(client, perfil),
                json={
                    "numeroInterno": numero,
                    "motivo": "LAMINA_INVIAVEL",
                    "desfecho": "REJEITAR_EXAME",
                },
            ).status_code
            == 403
        )

    # Cancelamento administrativo formal continua exigindo casos:cancelar (403 para processamento).
    assert (
        client.post(
            "/api/ap/casos/cancelamento",
            headers=proc_headers,
            json={"numeroInterno": numero, "motivo": "Tentativa sem permissão"},
        ).status_code
        == 403
    )

    resp = client.post(
        NC_PROCESSAMENTO,
        headers=proc_headers,
        json={
            "numeroInterno": numero,
            "motivo": "BLOCO_INSUFICIENTE_DANIFICADO",
            "justificativa": "Bloco carbonizado durante inclusão.",
            "desfecho": "REJEITAR_EXAME",
        },
    )
    assert resp.status_code == 200, resp.text
    corpo = resp.json()
    assert corpo["desfecho"] == "REJEITAR_EXAME"
    assert corpo["caso"]["status"] == "DEVOLVIDO"
    assert corpo["naoConformidade"]["statusCasoAnterior"] == "EM_PROCESSAMENTO"
    assert corpo["naoConformidade"]["observacao"] == "Bloco carbonizado durante inclusão."
    assert corpo["devolucao"]["statusCasoAnterior"] == "EM_PROCESSAMENTO"
    assert numero not in [i["numeroInterno"] for i in client.get(FILA, headers=proc_headers).json()]


def test_nc_processamento_pos_conclusao_responde_409(client):
    numero = assumido(client)
    proc_headers = token(client, "processamento")
    assert client.post(SUGERIDAS, headers=proc_headers, json={"numeroInterno": numero}).status_code == 200
    assert client.post(CONCLUIR, headers=proc_headers, json={"numeroInterno": numero}).status_code == 200
    pos = client.post(
        NC_PROCESSAMENTO,
        headers=proc_headers,
        json={"numeroInterno": numero, "motivo": "LAMINA_INVIAVEL", "desfecho": "REJEITAR_EXAME"},
    )
    assert pos.status_code == 409


def test_falha_auditoria_nc_processamento_reverte_transacao(client, monkeypatch):
    numero = assumido(client)
    proc_headers = token(client, "processamento")

    async def falhar(*args, **kwargs):
        raise RuntimeError("auditoria indisponível")

    with monkeypatch.context() as patch, pytest.raises(RuntimeError):
        patch.setattr("src.controllers.reception_controller.registrar_auditoria", falhar)
        client.post(
            NC_PROCESSAMENTO,
            headers=proc_headers,
            json={"numeroInterno": numero, "motivo": "LAMINA_INVIAVEL", "desfecho": "REJEITAR_EXAME"},
        )

    dados = client.get(BANCADA, headers=proc_headers, params={"numero": numero}).json()
    assert dados["caso"]["status"] == "EM_PROCESSAMENTO"
    assert dados["editavel"] is True
