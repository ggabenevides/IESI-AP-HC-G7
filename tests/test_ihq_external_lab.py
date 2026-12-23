"""Testes do fluxo externo de IHQ com envio sem laboratório obrigatório e retorno em PDF (IHQ-0004)."""

import hashlib
import json
from pathlib import Path
import sqlite3
from unittest.mock import AsyncMock

import pytest

from src.helpers.ihq_helper import (
    derivar_status_exame,
    normalizar_data_hora_iso,
    validar_pdf_upload,
)
from tests.test_reception_api import token


BANCADA_IHQ = "/api/ap/ihq/bancada"
FILA_IHQ = "/api/ap/ihq/fila"
RODADAS_IHQ = "/api/ap/ihq/rodadas"
RODADAS_EXTERNAS_IHQ = "/api/ap/ihq/rodadas/externa"
RETORNO_EXTERNO_IHQ = "/api/ap/ihq/rodadas/retorno-externo"
CONCLUSAO_RODADA_IHQ = "/api/ap/ihq/rodadas/conclusao"
CONCLUSAO_IHQ = "/api/ap/ihq/conclusao"
DOCUMENTOS = "/api/ap/documentos"

PDF_VALIDO = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"


def _headers(client, usuario: str) -> dict[str, str]:
    return token(client, usuario)


def _auditoria(client, acao: str) -> list[dict]:
    """Lê registros de `audit_logs` para a ação informada."""
    banco = client.app.state.app_db.engine.url.database
    with sqlite3.connect(banco) as conexao:
        linhas = conexao.execute(
            "SELECT usuario, categoria, recurso, dados_anteriores, dados_novos, ip_origem "
            "FROM audit_logs WHERE acao = ? ORDER BY id ASC",
            (acao,),
        ).fetchall()
    return [
        {
            "usuario": linha[0],
            "categoria": linha[1],
            "recurso": linha[2],
            "dadosAnteriores": json.loads(linha[3]) if linha[3] else None,
            "dadosNovos": json.loads(linha[4]) if linha[4] else None,
            "ipOrigem": linha[5],
        }
        for linha in linhas
    ]


# --- 1. Helpers puros: precedência de status e validação de PDF --------------------


def test_derivar_status_exame_cobre_precedencia_completa_com_documento():
    assert (
        derivar_status_exame(
            "SOLICITADA",
            [{"id": 1, "viaExecucao": "INTERNA", "status": "PLANEJADA"}],
            chegada_registrada=False,
        )
        == "SOLICITADA"
    )
    assert (
        derivar_status_exame(
            "SOLICITADA",
            [{"id": 1, "viaExecucao": "INTERNA", "status": "PLANEJADA"}],
            chegada_registrada=True,
        )
        == "EM_EXECUCAO_INTERNA"
    )
    assert (
        derivar_status_exame(
            "EM_EXECUCAO_INTERNA",
            [{"id": 2, "viaExecucao": "EXTERNA", "status": "AGUARDANDO_RESULTADO"}],
            chegada_registrada=True,
        )
        == "AGUARDANDO_EXTERNO"
    )
    assert (
        derivar_status_exame(
            "AGUARDANDO_EXTERNO",
            [
                {
                    "id": 2,
                    "viaExecucao": "EXTERNA",
                    "status": "CONCLUIDA",
                    "documentos": [{"id": 99}],
                }
            ],
            chegada_registrada=True,
        )
        == "RESULTADO_RECEBIDO"
    )
    # Nova rodada aberta tem precedência sobre resultado recebido anterior.
    assert (
        derivar_status_exame(
            "RESULTADO_RECEBIDO",
            [
                {
                    "id": 2,
                    "viaExecucao": "EXTERNA",
                    "status": "CONCLUIDA",
                    "documentos": [{"id": 99}],
                },
                {"id": 3, "viaExecucao": "INTERNA", "status": "EM_EXECUCAO"},
            ],
            chegada_registrada=True,
        )
        == "EM_EXECUCAO_INTERNA"
    )
    assert (
        derivar_status_exame(
            "RETORNADA_MICROSCOPIA",
            [{"id": 2, "viaExecucao": "EXTERNA", "status": "AGUARDANDO_RESULTADO"}],
            chegada_registrada=True,
        )
        == "RETORNADA_MICROSCOPIA"
    )


def test_validar_pdf_upload_e_data_iso():
    assert normalizar_data_hora_iso("2026-12-22", "enviadaEm") == "2026-12-22"
    assert normalizar_data_hora_iso("2026-12-22T10:30:00Z", "enviadaEm") == "2026-12-22T10:30:00Z"
    with pytest.raises(ValueError):
        normalizar_data_hora_iso("data-invalida", "enviadaEm")

    assert validar_pdf_upload("pasta/resultado.pdf", "application/pdf", PDF_VALIDO, 1024) == "resultado.pdf"
    with pytest.raises(ValueError, match="extensão"):
        validar_pdf_upload("resultado.png", "application/pdf", PDF_VALIDO, 1024)
    with pytest.raises(ValueError, match="MIME"):
        validar_pdf_upload("resultado.pdf", "image/png", PDF_VALIDO, 1024)
    with pytest.raises(ValueError, match="vazio"):
        validar_pdf_upload("resultado.pdf", "application/pdf", b"", 1024)
    with pytest.raises(ValueError, match="limite"):
        validar_pdf_upload("resultado.pdf", "application/pdf", PDF_VALIDO, 5)
    with pytest.raises(ValueError, match="%PDF-"):
        validar_pdf_upload("resultado.pdf", "application/pdf", b"NAO-EH-PDF", 1024)


# --- 2. Envio externo sem laboratório obrigatório + IHQ-D07 ------------------------


def test_envio_externo_sem_laboratorio_e_regra_sequencial_ihq_d07(demo_client):
    client = demo_client
    ihq_headers = _headers(client, "ihq")
    admin_headers = _headers(client, "admin")

    # IH-0003/26 começa com Rodada 1 interna EM_EXECUCAO -> tentativa de envio externo responde 422.
    bancada = client.get(BANCADA_IHQ, params={"codigo": "IH-0003/26"}, headers=ihq_headers).json()
    bloco = bancada["blocosDisponiveis"][0]["codigo"]
    anticorpo_id = bancada["catalogoAnticorpos"][0]["id"]
    rodada1 = bancada["rodadas"][0]
    status_caso_antes = bancada["caso"]["status"]

    r_aberta = client.post(
        RODADAS_EXTERNAS_IHQ,
        json={
            "codigoInternoIhq": "IH-0003/26",
            "blocosSelecionados": [bloco],
            "anticorpoIds": [anticorpo_id],
            "enviadaEm": "2026-12-22T09:00:00Z",
        },
        headers=ihq_headers,
    )
    assert r_aberta.status_code == 422

    # Conclui Rodada 1 interna para liberar Rodada 2 externa.
    assert (
        client.put(
            RODADAS_IHQ,
            json={
                "codigoInternoIhq": "IH-0003/26",
                "rodadaId": rodada1["id"],
                "anticorpos": [
                    {"anticorpoId": a["anticorpoId"], "status": "EXECUTADO"}
                    for a in rodada1["anticorpos"]
                ],
            },
            headers=ihq_headers,
        ).status_code
        == 200
    )
    assert (
        client.post(
            CONCLUSAO_RODADA_IHQ,
            json={"codigoInternoIhq": "IH-0003/26", "rodadaId": rodada1["id"]},
            headers=ihq_headers,
        ).status_code
        == 200
    )

    # Data inválida -> 422
    r_data_invalida = client.post(
        RODADAS_EXTERNAS_IHQ,
        json={
            "codigoInternoIhq": "IH-0003/26",
            "blocosSelecionados": [bloco],
            "anticorpoIds": [anticorpo_id],
            "enviadaEm": "invalida",
        },
        headers=ihq_headers,
    )
    assert r_data_invalida.status_code == 422

    # Envio externo válido SEM laboratorioExternoId -> 201
    r_envio = client.post(
        RODADAS_EXTERNAS_IHQ,
        json={
            "codigoInternoIhq": "IH-0003/26",
            "blocosSelecionados": [bloco],
            "anticorpoIds": [anticorpo_id],
            "enviadaEm": "2026-12-22T10:15:00Z",
            "observacao": "Encaminhado via logística externa",
        },
        headers=ihq_headers,
    )
    assert r_envio.status_code == 201, r_envio.text
    corpo = r_envio.json()
    rodada2 = corpo["rodada"]
    assert rodada2["numeroRodada"] == 2
    assert rodada2["viaExecucao"] == "EXTERNA"
    assert rodada2["laboratorioExternoId"] is None
    assert rodada2["laboratorioExternoNome"] is None
    assert rodada2["status"] == "AGUARDANDO_RESULTADO"
    assert rodada2["enviadaEm"] == "2026-12-22T10:15:00Z"
    assert rodada2["documentos"] == []
    assert all(
        a["disponibilidadeVerificada"] == "EXTERNO" and a["status"] == "PENDENTE"
        for a in rodada2["anticorpos"]
    )
    assert corpo["bancada"]["exame"]["status"] == "AGUARDANDO_EXTERNO"
    assert corpo["bancada"]["caso"]["status"] == status_caso_antes

    # Confirma na fila que aparece em AGUARDANDO_EXTERNO mesmo sem laboratório.
    fila = client.get(
        FILA_IHQ, params={"situacao": "AGUARDANDO_EXTERNO"}, headers=ihq_headers
    ).json()
    item_fila = next(i for i in fila if i["codigoInternoIhq"] == "IH-0003/26")
    assert item_fila["laboratorioExterno"] is None
    assert item_fila["diasAguardandoExterno"] is not None

    # Auditoria NEGOCIO_CLINICO registrada.
    logs = _auditoria(client, "IHQ_RODADA_EXTERNA_ENVIADA")
    assert len(logs) == 1
    assert logs[0]["categoria"] == "NEGOCIO_CLINICO"
    assert logs[0]["recurso"] == f"rodada_ihq:{rodada2['id']}"
    assert logs[0]["dadosNovos"]["exameStatus"] == "AGUARDANDO_EXTERNO"
    assert logs[0]["ipOrigem"] is not None


# --- 3. Retorno externo: validações 422 de PDF, 409 de rodada e rollback físico ----


def test_retorno_externo_valida_pdf_e_rejeita_rodada_interna(demo_client, tmp_path, monkeypatch):
    client = demo_client
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("src.config.settings.AP_DOCUMENTS_DIR", str(docs_dir))
    monkeypatch.setattr("src.config.settings.AP_MAX_PDF_BYTES", 200)
    ihq_headers = _headers(client, "ihq")

    # Rodada interna em IH-0003/26 -> 409
    bancada_interna = client.get(
        BANCADA_IHQ, params={"codigo": "IH-0003/26"}, headers=ihq_headers
    ).json()
    r_interna = client.post(
        RETORNO_EXTERNO_IHQ,
        data={
            "codigoInternoIhq": "IH-0003/26",
            "rodadaId": str(bancada_interna["rodadas"][0]["id"]),
            "recebidaEm": "2026-12-22T12:00:00Z",
        },
        files={"arquivo": ("laudo.pdf", PDF_VALIDO, "application/pdf")},
        headers=ihq_headers,
    )
    assert r_interna.status_code == 409

    # Rodada externa válida em IH-0002/26 com arquivos inválidos -> 422 e nenhum arquivo em disco
    bancada_ext = client.get(
        BANCADA_IHQ, params={"codigo": "IH-0002/26"}, headers=ihq_headers
    ).json()
    rodada_id = str(bancada_ext["rodadas"][0]["id"])

    casos_invalidos = [
        ("laudo.txt", PDF_VALIDO, "application/pdf"),
        ("laudo.pdf", PDF_VALIDO, "text/plain"),
        ("laudo.pdf", b"NOT-A-PDF-HEADER", "application/pdf"),
        ("laudo.pdf", b"", "application/pdf"),
        ("laudo.pdf", PDF_VALIDO + (b"x" * 250), "application/pdf"),
    ]
    for nome, conteudo, mime in casos_invalidos:
        resp = client.post(
            RETORNO_EXTERNO_IHQ,
            data={
                "codigoInternoIhq": "IH-0002/26",
                "rodadaId": rodada_id,
                "recebidaEm": "2026-12-22T12:00:00Z",
            },
            files={"arquivo": (nome, conteudo, mime)},
            headers=ihq_headers,
        )
        assert resp.status_code == 422, f"Esperado 422 para {(nome, mime, len(conteudo))}"

    assert list(docs_dir.iterdir()) == []


def test_retorno_externo_rejeita_recebida_em_futura_ou_anterior_a_enviada_em(
    demo_client, tmp_path, monkeypatch
):
    """IHQ-0004: bloqueia recebidaEm no futuro e recebidaEm anterior a enviadaEm com HTTP 422."""
    client = demo_client
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("src.config.settings.AP_DOCUMENTS_DIR", str(docs_dir))
    ihq_headers = _headers(client, "ihq")

    # Conclui Rodada 1 interna de IH-0003/26 e envia Rodada 2 externa com enviadaEm explícita.
    bancada = client.get(BANCADA_IHQ, params={"codigo": "IH-0003/26"}, headers=ihq_headers).json()
    bloco = bancada["blocosDisponiveis"][0]["codigo"]
    anticorpo_id = bancada["catalogoAnticorpos"][0]["id"]
    rodada1 = bancada["rodadas"][0]
    assert (
        client.put(
            RODADAS_IHQ,
            json={
                "codigoInternoIhq": "IH-0003/26",
                "rodadaId": rodada1["id"],
                "anticorpos": [
                    {"anticorpoId": a["anticorpoId"], "status": "EXECUTADO"}
                    for a in rodada1["anticorpos"]
                ],
            },
            headers=ihq_headers,
        ).status_code
        == 200
    )
    assert (
        client.post(
            CONCLUSAO_RODADA_IHQ,
            json={"codigoInternoIhq": "IH-0003/26", "rodadaId": rodada1["id"]},
            headers=ihq_headers,
        ).status_code
        == 200
    )
    envio = client.post(
        RODADAS_EXTERNAS_IHQ,
        json={
            "codigoInternoIhq": "IH-0003/26",
            "blocosSelecionados": [bloco],
            "anticorpoIds": [anticorpo_id],
            "enviadaEm": "2026-12-20T10:00:00Z",
        },
        headers=ihq_headers,
    )
    assert envio.status_code == 201, envio.text
    rodada_ext_id = str(envio.json()["rodada"]["id"])

    # 1. recebidaEm futura -> 422
    futura = client.post(
        RETORNO_EXTERNO_IHQ,
        data={
            "codigoInternoIhq": "IH-0003/26",
            "rodadaId": rodada_ext_id,
            "recebidaEm": "2027-06-01T10:00:00Z",
        },
        files={"arquivo": ("laudo.pdf", PDF_VALIDO, "application/pdf")},
        headers=ihq_headers,
    )
    assert futura.status_code == 422
    assert futura.json()["detail"] == "A data de recebimento não pode ser futura."

    # 2. recebidaEm anterior a enviadaEm -> 422
    anterior = client.post(
        RETORNO_EXTERNO_IHQ,
        data={
            "codigoInternoIhq": "IH-0003/26",
            "rodadaId": rodada_ext_id,
            "recebidaEm": "2026-12-20T09:59:00Z",
        },
        files={"arquivo": ("laudo.pdf", PDF_VALIDO, "application/pdf")},
        headers=ihq_headers,
    )
    assert anterior.status_code == 422
    assert anterior.json()["detail"] == "A data de recebimento não pode ser anterior à data de envio."

    # Nenhum arquivo órfão foi gravado e a rodada permanece AGUARDANDO_RESULTADO.
    assert list(docs_dir.iterdir()) == []
    bancada_depois = client.get(
        BANCADA_IHQ, params={"codigo": "IH-0003/26"}, headers=ihq_headers
    ).json()
    assert bancada_depois["rodadas"][-1]["status"] == "AGUARDANDO_RESULTADO"


def test_openapi_retorno_externo_documenta_campos_camelcase_em_multipart(client):
    """OpenAPI de POST /api/ap/ihq/rodadas/retorno-externo expõe exatamente os aliases camelCase."""
    spec = client.get("/openapi.json").json()
    op = spec["paths"][RETORNO_EXTERNO_IHQ]["post"]
    schema_multipart = op["requestBody"]["content"]["multipart/form-data"]["schema"]
    if "$ref" in schema_multipart:
        nome_schema = schema_multipart["$ref"].rsplit("/", 1)[-1]
        schema_multipart = spec["components"]["schemas"][nome_schema]
    propriedades = schema_multipart["properties"]
    obrigatorios = set(schema_multipart.get("required") or [])
    for campo in ("codigoInternoIhq", "rodadaId", "recebidaEm", "arquivo"):
        assert campo in propriedades, propriedades
        assert campo in obrigatorios, obrigatorios
    assert "observacao" in propriedades
    for snake in ("codigo_interno_ihq", "rodada_id", "recebida_em"):
        assert snake not in propriedades


def test_retorno_externo_faz_rollback_fisico_quando_auditoria_falha(
    demo_client, tmp_path, monkeypatch
):
    client = demo_client
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("src.config.settings.AP_DOCUMENTS_DIR", str(docs_dir))
    ihq_headers = _headers(client, "ihq")

    bancada_antes = client.get(
        BANCADA_IHQ, params={"codigo": "IH-0002/26"}, headers=ihq_headers
    ).json()
    rodada_id = bancada_antes["rodadas"][0]["id"]

    monkeypatch.setattr(
        "src.controllers.ihq_controller.registrar_auditoria",
        AsyncMock(side_effect=RuntimeError("Falha simulada na auditoria")),
    )

    with pytest.raises(RuntimeError, match="Falha simulada na auditoria"):
        client.post(
            RETORNO_EXTERNO_IHQ,
            data={
                "codigoInternoIhq": "IH-0002/26",
                "rodadaId": str(rodada_id),
                "recebidaEm": "2026-12-22T13:00:00Z",
            },
            files={"arquivo": ("resultado-her2.pdf", PDF_VALIDO, "application/pdf")},
            headers=ihq_headers,
        )

    # Nenhum arquivo órfão em disco e rodada continua AGUARDANDO_RESULTADO.
    assert list(docs_dir.iterdir()) == []
    bancada_depois = client.get(
        BANCADA_IHQ, params={"codigo": "IH-0002/26"}, headers=ihq_headers
    ).json()
    assert bancada_depois["exame"]["status"] == "AGUARDANDO_EXTERNO"
    assert bancada_depois["rodadas"][0]["status"] == "AGUARDANDO_RESULTADO"
    assert bancada_depois["rodadas"][0]["documentos"] == []


# --- 4. Fluxo ponta a ponta de IH-0002/26, download no-store e RBAC 403 ------------


def test_retorno_externo_e_conclusao_ponta_a_ponta_ih_0002_26(demo_client, tmp_path, monkeypatch):
    client = demo_client
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("src.config.settings.AP_DOCUMENTS_DIR", str(docs_dir))
    ihq_headers = _headers(client, "ihq")
    patologista_headers = _headers(client, "patologista")
    recepcao_headers = _headers(client, "recepcionista")
    arquivo_headers = _headers(client, "arquivo")
    admin_headers = _headers(client, "admin")

    bancada_antes = client.get(
        BANCADA_IHQ, params={"codigo": "IH-0002/26"}, headers=ihq_headers
    ).json()
    caso_numero = bancada_antes["caso"]["numeroInterno"]
    status_caso_antes = bancada_antes["caso"]["status"]
    rodada_antes = bancada_antes["rodadas"][0]
    obs_anterior = rodada_antes["observacao"]

    # Envia retorno externo com observacao vazia (apenas espaços) -> deve preservar obs anterior.
    r_retorno = client.post(
        RETORNO_EXTERNO_IHQ,
        data={
            "codigoInternoIhq": "IH-0002/26",
            "rodadaId": str(rodada_antes["id"]),
            "recebidaEm": "2026-12-22T14:00:00Z",
            "observacao": "   ",
        },
        files={"arquivo": ("resultado_her2.pdf", PDF_VALIDO, "application/pdf")},
        headers=ihq_headers,
    )
    assert r_retorno.status_code == 200, r_retorno.text
    corpo = r_retorno.json()

    # Documento gravado com nome opaco UUID em tmp_path e SHA-256 exato.
    doc = corpo["documento"]
    assert doc["tipoDocumento"] == "RESULTADO_IHQ_EXTERNA"
    assert doc["nomeArquivo"] == "resultado_her2.pdf"
    assert doc["tamanhoBytes"] == len(PDF_VALIDO)
    assert doc["hashSha256"] == hashlib.sha256(PDF_VALIDO).hexdigest()
    assert "storageKey" not in doc

    arquivos_disco = list(docs_dir.iterdir())
    assert len(arquivos_disco) == 1
    assert arquivos_disco[0].suffix == ".pdf"
    assert "IH-0002" not in arquivos_disco[0].name
    assert arquivos_disco[0].read_bytes() == PDF_VALIDO

    # Rodada concluída, anticorpos (inclusive SOLICITADO legado) -> EXECUTADO, observação preservada.
    rodada = corpo["rodada"]
    assert rodada["status"] == "CONCLUIDA"
    assert rodada["recebidaEm"] == "2026-12-22T14:00:00Z"
    assert rodada["concluidaEm"] is not None
    assert rodada["observacao"] == obs_anterior
    assert all(a["status"] == "EXECUTADO" for a in rodada["anticorpos"])
    assert len(rodada["documentos"]) == 1
    assert rodada["documentos"][0]["id"] == doc["id"]
    assert "storageKey" not in rodada["documentos"][0]

    # Exame -> RESULTADO_RECEBIDO; ApCaso.status inalterado.
    assert corpo["bancada"]["exame"]["status"] == "RESULTADO_RECEBIDO"
    assert corpo["bancada"]["caso"]["status"] == status_caso_antes

    # Exposto no detalhe do caso (aba #ihq).
    caso_detalhe = client.get(f"/api/ap/casos/{caso_numero}", headers=patologista_headers).json()
    ihq_no_caso = next(i for i in caso_detalhe["ihqs"] if i["codigoInternoIhq"] == "IH-0002/26")
    assert ihq_no_caso["status"] == "RESULTADO_RECEBIDO"
    assert len(ihq_no_caso["rodadas"][0]["documentos"]) == 1
    assert ihq_no_caso["rodadas"][0]["documentos"][0]["id"] == doc["id"]

    # Download autenticado com Cache-Control: no-store; 403 para Recepção e Arquivo.
    r_dl = client.get(f"{DOCUMENTOS}/{doc['id']}/download", headers=patologista_headers)
    assert r_dl.status_code == 200
    assert r_dl.content == PDF_VALIDO
    assert r_dl.headers["content-type"].startswith("application/pdf")
    assert "no-store" in r_dl.headers["cache-control"].lower()

    assert client.get(f"{DOCUMENTOS}/{doc['id']}/download", headers=recepcao_headers).status_code == 403
    assert client.get(f"{DOCUMENTOS}/{doc['id']}/download", headers=arquivo_headers).status_code == 403

    # Segunda tentativa de retorno na mesma rodada concluída -> 409.
    r_dup = client.post(
        RETORNO_EXTERNO_IHQ,
        data={
            "codigoInternoIhq": "IH-0002/26",
            "rodadaId": str(rodada_antes["id"]),
            "recebidaEm": "2026-12-22T15:00:00Z",
        },
        files={"arquivo": ("duplicado.pdf", PDF_VALIDO, "application/pdf")},
        headers=ihq_headers,
    )
    assert r_dup.status_code == 409

    # Conclusão técnica agora é liberada -> RETORNADA_MICROSCOPIA sem alterar o HP.
    r_conc = client.post(
        CONCLUSAO_IHQ,
        json={
            "codigoInternoIhq": "IH-0002/26",
            "observacaoTecnica": "Resultado externo conferido e anexado.",
        },
        headers=ihq_headers,
    )
    assert r_conc.status_code == 200, r_conc.text
    assert r_conc.json()["exame"]["status"] == "RETORNADA_MICROSCOPIA"
    assert r_conc.json()["bancada"]["caso"]["status"] == status_caso_antes

    # Auditoria NEGOCIO_CLINICO registrada.
    logs = _auditoria(client, "IHQ_RETORNO_EXTERNO_REGISTRADO")
    assert len(logs) == 1
    assert logs[0]["categoria"] == "NEGOCIO_CLINICO"
    assert logs[0]["recurso"] == f"rodada_ihq:{rodada_antes['id']}"
    assert logs[0]["dadosNovos"]["exameStatus"] == "RESULTADO_RECEBIDO"
    assert "storageKey" not in logs[0]["dadosNovos"]["documento"]
    assert logs[0]["ipOrigem"] is not None
