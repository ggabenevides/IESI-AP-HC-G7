"""Testes de não conformidade e rejeição na bancada de Processamento Técnico (PT-0006)."""

import json
import sqlite3

import pytest

from src.helpers.caso_etapa_helper import RETORNOS, ler_retorno, observacao_retorno
from src.helpers.processamento_helper import MOTIVOS_NC_PROCESSAMENTO
from tests.test_macroscopia_api import CASSETES, CHEGADA as CHEGADA_MACRO, CONCLUSAO as CONCLUSAO_MACRO, REGISTRO, receber_hp
from tests.test_processamento_api import BANCADA, CHEGADA as CHEGADA_PROC, CONCLUIR, FILA, SUGERIDAS, assumido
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


def test_retorno_por_erro_preserva_rascunho_destrava_cassete_a_e_reconclui_sem_novo_cassete(client):
    """Ponta a ponta (PT-0006): Macro conclui com cassete A -> Proc retorna -> Macro edita A e reconclui só com A."""
    macro_headers = token(client, "macroscopia")
    residente_headers = token(client, "residente")
    proc_headers = token(client, "processamento")

    # 1. Recebe caso HP de 1 amostra (7712385:HP), assume na Macroscopia e cria apenas o cassete A.
    numero = receber_hp(client, "7712385:HP")
    assert client.post(CHEGADA_MACRO, headers=macro_headers, json={"codigo": numero}).status_code == 200
    reg_inicial = client.get(REGISTRO, headers=macro_headers, params={"numero": numero}).json()
    [amostra] = reg_inicial["amostras"]

    criado_a = client.post(
        CASSETES,
        headers=macro_headers,
        json={
            "numeroInterno": numero,
            "codigoAmostra": amostra["codigoAmostra"],
            "rotulo": "A",
            "quantidadeFragmentos": 2,
            "descricao": "Fragmento gástrico inicial",
        },
    )
    assert criado_a.status_code == 200, criado_a.text
    [cassete_a] = criado_a.json()["cassetes"]

    conclusao_1 = client.post(
        CONCLUSAO_MACRO,
        headers=residente_headers,
        json={
            "numeroInterno": numero,
            "versao": 0,
            "tipoMaterial": "Biópsia gástrica",
            "pesoGramas": 1.5,
            "medidas": "1,2 x 0,8 x 0,4 cm",
            "sobraEmFixador": True,
            "rotaProcessamento": "HISTOTECNICO",
            "descricoesAmostras": [
                {
                    "codigoAmostra": amostra["codigoAmostra"],
                    "texto": "Dois fragmentos pardacentos e elásticos.",
                    "justificativaSemCassete": None,
                }
            ],
            "textoLaudo": "",
        },
    )
    assert conclusao_1.status_code == 200, conclusao_1.text
    registro_concluido_1 = conclusao_1.json()["registro"]
    assert registro_concluido_1["situacao"] == "CONCLUIDO"

    # 2. Processamento assume e retorna por erro (DIVERGENCIA_CASSETES, RETORNO_MACROSCOPIA).
    assert client.post(CHEGADA_PROC, headers=proc_headers, json={"codigo": numero}).status_code == 200
    retorno = client.post(
        NC_PROCESSAMENTO,
        headers=proc_headers,
        json={
            "numeroInterno": numero,
            "motivo": "DIVERGENCIA_CASSETES",
            "justificativa": "Conferir quantidade de fragmentos no cassete A.",
            "desfecho": "RETORNO_MACROSCOPIA",
        },
    )
    assert retorno.status_code == 200, retorno.text
    nova_ocorrencia_id = retorno.json()["novaOcorrencia"]["id"]

    # 3. Macroscopia assume novamente; GET /macroscopia/registro traz o rascunho v1 pré-preenchido
    # e preserva intactos o registro concluído anterior, o laudo v1 e o histórico.
    assert client.post(CHEGADA_MACRO, headers=macro_headers, json={"codigo": numero}).status_code == 200
    bancada_retorno = client.get(REGISTRO, headers=macro_headers, params={"numero": numero}).json()
    assert bancada_retorno["editavel"] is True
    rascunho = bancada_retorno["registro"]
    assert rascunho is not None
    assert rascunho["id"] != registro_concluido_1["id"]
    assert rascunho["casoEtapaId"] == nova_ocorrencia_id
    assert rascunho["situacao"] == "RASCUNHO"
    assert rascunho["versao"] == 1
    assert rascunho["tipoMaterial"] == "Biópsia gástrica"
    assert rascunho["pesoGramas"] == 1.5
    assert rascunho["medidas"] == "1,2 x 0,8 x 0,4 cm"
    assert rascunho["sobraEmFixador"] is True
    assert rascunho["rotaProcessamento"] == "HISTOTECNICO"
    assert rascunho["descricoesAmostras"][0]["texto"] == "Dois fragmentos pardacentos e elásticos."
    assert len(bancada_retorno["laudos"]) == 1
    assert bancada_retorno["laudos"][0]["versao"] == 1
    assert bancada_retorno["laudos"][0]["status"] == "CONCLUIDO"

    detalhe_meio = client.get(f"/api/ap/casos/{numero}", headers=macro_headers).json()
    registros_macro_meio = [r for r in detalhe_meio["registros"] if r["etapa"] == "MACROSCOPIA"]
    assert len(registros_macro_meio) == 1
    assert registros_macro_meio[0]["registroMacroscopiaId"] == registro_concluido_1["id"]

    # 4. Editar o cassete A responde 200 (não 409).
    edicao_a = client.put(
        CASSETES,
        headers=macro_headers,
        json={
            "numeroInterno": numero,
            "codigo": cassete_a["codigo"],
            "rotulo": "A",
            "quantidadeFragmentos": 1,
            "descricao": "Fragmento gástrico conferido após retorno",
            "coloracoesEspeciais": [],
        },
    )
    assert edicao_a.status_code == 200, edicao_a.text
    assert [c["rotulo"] for c in edicao_a.json()["cassetes"]] == ["A"]
    assert edicao_a.json()["cassetes"][0]["ocorrenciaMacroscopiaId"] == nova_ocorrencia_id

    # 5. Concluir a Macroscopia novamente SEM criar nenhum cassete novo responde 200,
    # encaminha de volta ao Processamento e o Processamento recebe apenas o cassete A.
    conclusao_2 = client.post(
        CONCLUSAO_MACRO,
        headers=residente_headers,
        json={
            "numeroInterno": numero,
            "versao": rascunho["versao"],
            "tipoMaterial": rascunho["tipoMaterial"],
            "pesoGramas": rascunho["pesoGramas"],
            "medidas": rascunho["medidas"],
            "sobraEmFixador": rascunho["sobraEmFixador"],
            "rotaProcessamento": rascunho["rotaProcessamento"],
            "descricoesAmostras": [
                {
                    "codigoAmostra": amostra["codigoAmostra"],
                    "texto": "Um fragmento pardacento conferido após revisão.",
                    "justificativaSemCassete": None,
                }
            ],
            "textoLaudo": "",
        },
    )
    assert conclusao_2.status_code == 200, conclusao_2.text
    corpo_conc_2 = conclusao_2.json()
    assert corpo_conc_2["caso"]["status"] == "EM_PROCESSAMENTO"
    assert corpo_conc_2["caso"]["etapaAtual"] == "PROCESSAMENTO"
    assert len(corpo_conc_2["laudos"]) == 2
    assert [l["status"] for l in corpo_conc_2["laudos"]] == ["SUBSTITUIDO", "CONCLUIDO"]

    # Ambos os registros concluídos permanecem preservados no histórico/detalhe do caso.
    detalhe_final = client.get(f"/api/ap/casos/{numero}", headers=macro_headers).json()
    registros_macro_finais = [r for r in detalhe_final["registros"] if r["etapa"] == "MACROSCOPIA"]
    assert [r["registroMacroscopiaId"] for r in registros_macro_finais] == [
        registro_concluido_1["id"],
        rascunho["id"],
    ]

    # Processamento recebe apenas o cassete A (não A + B).
    bancada_proc = client.get(BANCADA, headers=proc_headers, params={"numero": numero}).json()
    assert [(c["codigo"], c["rotulo"], c["quantidadeFragmentos"]) for c in bancada_proc["cassetes"]] == [
        (cassete_a["codigo"], "A", 1)
    ]
