"""Endpoints FastAPI da fila e chegada da bancada de Imuno-histoquímica (`/api/ap/ihq`)."""

from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth.auth import auth_handler
from ..auth.authorization import Permissao, exigir_permissao
from ..config import settings
from ..controllers.ihq_controller import IhqController
from ..dependencies import (
    get_caso_etapa_provider,
    get_documento_provider,
    get_ihq_provider,
    get_reception_provider,
)
from ..providers.interfaces.caso_etapa_provider_interface import CasoEtapaProviderInterface
from ..providers.interfaces.documento_provider_interface import DocumentoProviderInterface
from ..providers.interfaces.ihq_provider_interface import IhqProviderInterface
from ..providers.interfaces.reception_provider_interface import ReceptionProviderInterface
from ..resources.database import get_app_db_session
from ..schemas.ihq import (
    AtualizarRodadaIhqInput,
    ConcluirExameIhqInput,
    ConcluirRodadaIhqInput,
    CriarRodadaExternaIhqInput,
    CriarRodadaIhqInput,
    NaoConformidadeIhqInput,
    RegistrarChegadaIhqInput,
    SituacaoFilaIhq,
)
from .reception import _conflito_integridade, _ip_origem


router = APIRouter(
    prefix="/api/ap/ihq",
    tags=["Imuno-histoquímica"],
    dependencies=[Depends(auth_handler.decode_token)],
)


class _Dependencias:
    """Providers da bancada de IHQ na mesma sessão da auditoria (transação atômica)."""

    def __init__(
        self,
        ihq: IhqProviderInterface = Depends(get_ihq_provider),
        casos: ReceptionProviderInterface = Depends(get_reception_provider),
        etapas: CasoEtapaProviderInterface = Depends(get_caso_etapa_provider),
        documentos: DocumentoProviderInterface = Depends(get_documento_provider),
        session: AsyncSession = Depends(get_app_db_session),
    ):
        self.session = session
        self.controller = IhqController(ihq, casos, etapas, session, documentos=documentos)


@router.get("/fila")
async def listar_fila(
    situacao: SituacaoFilaIhq = Query(default="TODAS"),
    somente_urgentes: bool = Query(default=False, alias="somenteUrgentes"),
    busca: str | None = Query(default=None, max_length=120),
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.IHQ_REGISTRAR)),
    deps: _Dependencias = Depends(),
) -> list[dict[str, Any]]:
    """Lista exames IHQ ativos ordenados por urgência e data de recebimento mais antiga."""
    return await deps.controller.listar_fila(
        situacao=situacao,
        somente_urgentes=somente_urgentes,
        busca=busca,
    )


@router.post("/chegadas")
async def registrar_chegada(
    entrada: RegistrarChegadaIhqInput,
    request: Request,
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.IHQ_REGISTRAR)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Assume um exame de IHQ na bancada por código IH, caso de origem, item ou etiqueta AGHU."""
    try:
        return await deps.controller.registrar_chegada(
            entrada.codigo, usuario, _ip_origem(request)
        )
    except IntegrityError as erro:
        await _conflito_integridade(deps.session, erro)


@router.get("/bancada")
async def obter_bancada(
    codigo: str = Query(min_length=1, max_length=40, description="Código interno da IHQ, ex.: IH-0003/26"),
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.IHQ_REGISTRAR)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Dados consolidados da bancada da IHQ: exame, caso de origem, blocos, catálogo e rodadas."""
    return await deps.controller.obter_bancada(codigo)


@router.post("/rodadas", status_code=201)
async def criar_rodada(
    entrada: CriarRodadaIhqInput,
    request: Request,
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.IHQ_REGISTRAR)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Cria nova rodada interna em execução sob o mesmo código `IH-XXXX/AA`."""
    try:
        return await deps.controller.criar_rodada(
            entrada.model_dump(by_alias=True), usuario, _ip_origem(request)
        )
    except IntegrityError as erro:
        await _conflito_integridade(deps.session, erro)


@router.post("/rodadas/externa", status_code=201)
async def criar_rodada_externa(
    entrada: CriarRodadaExternaIhqInput,
    request: Request,
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.IHQ_REGISTRAR)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Envia rodada de IHQ para laboratório externo (laboratório opcional, sem CRUD)."""
    try:
        return await deps.controller.criar_rodada_externa(
            entrada.model_dump(by_alias=True), usuario, _ip_origem(request)
        )
    except IntegrityError as erro:
        await _conflito_integridade(deps.session, erro)


@router.post("/rodadas/retorno-externo")
async def registrar_retorno_externo(
    request: Request,
    codigo_interno_ihq: str = Form(..., alias="codigoInternoIhq"),
    rodada_id: int = Form(..., alias="rodadaId"),
    recebida_em: str = Form(..., alias="recebidaEm"),
    observacao: str | None = Form(default=None),
    arquivo: UploadFile = File(...),
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.IHQ_REGISTRAR)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Registra retorno externo com anexo PDF validado e conclui a rodada externa."""
    conteudo = await arquivo.read(settings.AP_MAX_PDF_BYTES + 1)
    try:
        return await deps.controller.registrar_retorno_externo(
            codigo_interno_ihq=codigo_interno_ihq,
            rodada_id=rodada_id,
            recebida_em=recebida_em,
            observacao=observacao,
            nome_arquivo=arquivo.filename,
            mime_type=arquivo.content_type,
            conteudo=conteudo,
            usuario=usuario,
            ip=_ip_origem(request),
        )
    except IntegrityError as erro:
        await _conflito_integridade(deps.session, erro)


@router.put("/rodadas")
async def atualizar_rodada(
    entrada: AtualizarRodadaIhqInput,
    request: Request,
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.IHQ_REGISTRAR)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Edita rodada interna em execução (sem leitura médica positivo/negativo e com soft delete)."""
    try:
        return await deps.controller.atualizar_rodada(
            entrada.model_dump(by_alias=True, exclude_unset=True), usuario, _ip_origem(request)
        )
    except IntegrityError as erro:
        await _conflito_integridade(deps.session, erro)


@router.post("/rodadas/conclusao")
async def concluir_rodada(
    entrada: ConcluirRodadaIhqInput,
    request: Request,
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.IHQ_REGISTRAR)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Conclui rodada interna exigindo ao menos 1 anticorpo EXECUTADO e nenhum pendente."""
    try:
        return await deps.controller.concluir_rodada(
            entrada.model_dump(by_alias=True, exclude_unset=True), usuario, _ip_origem(request)
        )
    except IntegrityError as erro:
        await _conflito_integridade(deps.session, erro)


@router.post("/conclusao")
async def concluir_exame(
    entrada: ConcluirExameIhqInput,
    request: Request,
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.IHQ_CONCLUIR)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Conclui tecnicamente a IHQ -> RETORNADA_MICROSCOPIA sem alterar o status do HP."""
    try:
        return await deps.controller.concluir_exame(
            entrada.model_dump(by_alias=True, exclude_unset=True), usuario, _ip_origem(request)
        )
    except IntegrityError as erro:
        await _conflito_integridade(deps.session, erro)


@router.post("/nao-conformidades")
async def registrar_nao_conformidade(
    entrada: NaoConformidadeIhqInput,
    request: Request,
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.IHQ_REGISTRAR)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Rejeita/interrompe apenas a IHQ na bancada sem alterar nem cancelar o caso HP de origem."""
    try:
        return await deps.controller.registrar_nao_conformidade(
            entrada.model_dump(by_alias=True), usuario, _ip_origem(request)
        )
    except IntegrityError as erro:
        await _conflito_integridade(deps.session, erro)
