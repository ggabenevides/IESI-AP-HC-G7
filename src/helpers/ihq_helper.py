"""Máquina de estados, regras de precedência e validações puras de Imuno-histoquímica."""

from collections.abc import Collection, Mapping, Sequence
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any


PDF_MAGIC_HEADER = b"%PDF-"
PDF_MIME_TYPE = "application/pdf"


STATUS_EXAME_IHQ = (
    "SOLICITADA",
    "EM_EXECUCAO_INTERNA",
    "AGUARDANDO_EXTERNO",
    "RESULTADO_RECEBIDO",
    "RETORNADA_MICROSCOPIA",
    "RESULTADO_REGISTRADO",
    "CANCELADA",
)

STATUS_EXAME_ENCERRADOS = (
    "CANCELADA",
    "RETORNADA_MICROSCOPIA",
    "RESULTADO_REGISTRADO",
)

STATUS_EXAME_ATIVOS_FILA = (
    "SOLICITADA",
    "EM_EXECUCAO_INTERNA",
    "AGUARDANDO_EXTERNO",
    "RESULTADO_RECEBIDO",
)

VIAS_EXECUCAO_RODADA = ("INTERNA", "EXTERNA")

STATUS_RODADA_IHQ = (
    "PLANEJADA",
    "EM_EXECUCAO",
    "AGUARDANDO_RESULTADO",
    "CONCLUIDA",
    "CANCELADA",
)

STATUS_RODADA_ABERTAS = (
    "PLANEJADA",
    "EM_EXECUCAO",
    "AGUARDANDO_RESULTADO",
)

DISPONIBILIDADES_VERIFICADAS = ("INTERNO", "EXTERNO")

STATUS_ANTICORPO_RODADA = (
    "SOLICITADO",
    "EXECUTADO",
    "PENDENTE",
    "CANCELADO",
)

STATUS_ANTICORPO_PENDENTES_CONCLUSAO = ("SOLICITADO", "PENDENTE")

TIPOS_BLOCO_IHQ = ("BLOCO", "CELL_BLOCK")

# Lista provisória de motivos de não conformidade/rejeição na bancada de IHQ (IHQ-0007; HC 21/12).
MOTIVOS_NC_IHQ: dict[str, str] = {
    "MATERIAL_INSUFICIENTE": "Material insuficiente / bloco esgotado",
    "BLOCO_NAO_LOCALIZADO": "Bloco não localizado ou divergente",
    "FALHA_CONTROLE_TECNICO": "Falha de controle técnico",
    "REACAO_INCONCLUSIVA": "Reação inconclusiva",
    "OUTROS": "Outros",
}


def _via_rodada(rodada: Mapping[str, Any]) -> str:
    """Lê `viaExecucao` ou `via_execucao` normalizado em caixa alta."""
    return str(rodada.get("viaExecucao") or rodada.get("via_execucao") or "").strip().upper()


def _rodada_tem_documento(
    rodada: Mapping[str, Any], rodadas_com_documento_ids: Collection[int]
) -> bool:
    """Indica se uma rodada externa já possui documento anexado ativo."""
    rodada_id = rodada.get("id")
    if rodada_id is not None and rodada_id in rodadas_com_documento_ids:
        return True
    return bool(
        rodada.get("possuiDocumento")
        or rodada.get("possui_documento")
        or rodada.get("documentos")
    )


def exame_imutavel(status_atual: str) -> bool:
    """Retorna True quando mutações diretas na bancada devem responder 409."""
    return status_atual in STATUS_EXAME_ENCERRADOS


def derivar_status_exame(
    status_atual: str,
    rodadas: Sequence[Mapping[str, Any]],
    *,
    chegada_registrada: bool | None = None,
    rodadas_com_documento_ids: Collection[int] = (),
) -> str:
    """Deriva o status consolidado de `ap_exames_ihq` conforme precedência de `design.md` (§5).

    Ordem de precedência:
    1. `CANCELADA`, `RETORNADA_MICROSCOPIA` ou `RESULTADO_REGISTRADO` -> preserva;
    2. Rodada externa em `AGUARDANDO_RESULTADO` -> `AGUARDANDO_EXTERNO`;
    3. Rodada em `EM_EXECUCAO`, ou `PLANEJADA` com chegada registrada (`EM_ANDAMENTO`) -> `EM_EXECUCAO_INTERNA`;
    4. Rodada `PLANEJADA` sem chegada registrada, ou nenhuma rodada ativa/concluída e exame não assumido -> `SOLICITADA`;
    5. Rodada externa `CONCLUIDA` com documento recebido e etapa técnica aberta -> `RESULTADO_RECEBIDO`;
    6. Exame assumido sem rodada aberta -> `EM_EXECUCAO_INTERNA`.
    """
    status_limpo = str(status_atual or "SOLICITADA").strip().upper() or "SOLICITADA"
    if status_limpo in STATUS_EXAME_ENCERRADOS:
        return status_limpo

    assumido = (
        status_limpo != "SOLICITADA"
        if chegada_registrada is None
        else bool(chegada_registrada)
    )
    rodadas_validas = [r for r in rodadas if r.get("status") != "CANCELADA"]

    if any(
        _via_rodada(r) == "EXTERNA" and r.get("status") == "AGUARDANDO_RESULTADO"
        for r in rodadas_validas
    ):
        return "AGUARDANDO_EXTERNO"

    if any(r.get("status") == "EM_EXECUCAO" for r in rodadas_validas) or (
        assumido and any(r.get("status") == "PLANEJADA" for r in rodadas_validas)
    ):
        return "EM_EXECUCAO_INTERNA"

    if any(r.get("status") == "PLANEJADA" for r in rodadas_validas) or (
        not rodadas_validas and not assumido
    ):
        return "SOLICITADA"

    if any(
        _via_rodada(r) == "EXTERNA"
        and r.get("status") == "CONCLUIDA"
        and _rodada_tem_documento(r, rodadas_com_documento_ids)
        for r in rodadas_validas
    ):
        return "RESULTADO_RECEBIDO"

    return "EM_EXECUCAO_INTERNA"


def resumo_anticorpos_rodadas(rodadas: Sequence[Mapping[str, Any]]) -> list[str]:
    """Extrai nomes distintos de anticorpos ativos nas rodadas não canceladas, em ordem cronológica."""
    nomes: list[str] = []
    vistos: set[str] = set()
    for rodada in rodadas:
        if rodada.get("status") == "CANCELADA":
            continue
        for item in rodada.get("anticorpos") or []:
            if item.get("removidoEm") or item.get("removido_em") or item.get("status") == "CANCELADO":
                continue
            nome = str(item.get("nome") or "").strip()
            if nome and nome not in vistos:
                vistos.add(nome)
                nomes.append(nome)
    return nomes


def normalizar_data_hora_iso(valor: str | None, campo: str) -> str:
    """Valida data (`YYYY-MM-DD`) ou data/hora ISO-8601 e devolve string normalizada."""
    texto = str(valor or "").strip()
    if not texto:
        raise ValueError(f"Informe uma data válida em {campo}.")
    candidato = texto.replace("Z", "+00:00")
    try:
        datetime.fromisoformat(candidato)
        return texto
    except ValueError:
        try:
            date.fromisoformat(texto)
            return texto
        except ValueError as erro:
            raise ValueError(f"Data/hora inválida em {campo}: '{texto}'.") from erro


def _parse_instante_utc(texto: str) -> tuple[datetime, bool]:
    """Converte string ISO-8601 já validada em datetime timezone-aware (UTC) e flag `tem_hora`."""
    limpo = texto.strip()
    if "T" in limpo or " " in limpo:
        dt = datetime.fromisoformat(limpo.replace("Z", "+00:00"))
        dt_utc = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
        return dt_utc, True
    dia = date.fromisoformat(limpo)
    return datetime(dia.year, dia.month, dia.day, 0, 0, tzinfo=timezone.utc), False


def validar_data_recebimento_externo(
    recebida_em: str | None,
    enviada_em: str | None,
    *,
    agora_utc: datetime | None = None,
) -> str:
    """Valida `recebidaEm` em UTC, bloqueando data futura (> agora + 1 min) ou anterior a `enviadaEm`."""
    recebida_iso = normalizar_data_hora_iso(recebida_em, "recebidaEm")
    recebida_dt, recebida_tem_hora = _parse_instante_utc(recebida_iso)
    referencia = agora_utc or datetime.now(timezone.utc)
    if referencia.tzinfo is None:
        referencia = referencia.replace(tzinfo=timezone.utc)
    limite_futuro = referencia.astimezone(timezone.utc) + timedelta(minutes=1)

    if recebida_tem_hora:
        if recebida_dt > limite_futuro:
            raise ValueError("A data de recebimento não pode ser futura.")
    elif recebida_dt.date() > limite_futuro.date():
        raise ValueError("A data de recebimento não pode ser futura.")

    if enviada_em and str(enviada_em).strip():
        enviada_iso = normalizar_data_hora_iso(str(enviada_em), "enviadaEm")
        enviada_dt, enviada_tem_hora = _parse_instante_utc(enviada_iso)
        if not recebida_tem_hora:
            if recebida_dt.date() < enviada_dt.date():
                raise ValueError("A data de recebimento não pode ser anterior à data de envio.")
        elif enviada_tem_hora:
            if recebida_dt < enviada_dt:
                raise ValueError("A data de recebimento não pode ser anterior à data de envio.")
        elif recebida_dt < enviada_dt:
            raise ValueError("A data de recebimento não pode ser anterior à data de envio.")

    return recebida_iso


def validar_pdf_upload(
    nome_arquivo: str | None,
    mime_type: str | None,
    conteudo: bytes,
    tamanho_maximo: int,
) -> str:
    """Valida extensão `.pdf`, MIME `application/pdf`, assinatura `%PDF-` e limite de tamanho."""
    nome_bruto = str(nome_arquivo or "").strip()
    nome_seguro = Path(nome_bruto.replace("\\", "/")).name
    if not nome_seguro or not nome_seguro.lower().endswith(".pdf"):
        raise ValueError("O arquivo do resultado externo deve ter extensão .pdf.")

    mime_base = str(mime_type or "").split(";", 1)[0].strip().lower()
    if mime_base != PDF_MIME_TYPE:
        raise ValueError("O arquivo enviado deve possuir tipo MIME application/pdf.")

    tamanho = len(conteudo)
    if tamanho == 0:
        raise ValueError("O arquivo PDF enviado está vazio.")
    if tamanho > tamanho_maximo:
        limite_mb = tamanho_maximo / (1024 * 1024)
        raise ValueError(
            f"O arquivo PDF excede o limite máximo permitido ({limite_mb:.1f} MB)."
        )

    if not conteudo.startswith(PDF_MAGIC_HEADER):
        raise ValueError(
            "O arquivo enviado não possui assinatura binária válida de documento PDF (%PDF-)."
        )

    return nome_seguro
