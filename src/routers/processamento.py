"""Endpoints FastAPI da bancada do Processamento técnico."""

from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth.auth import auth_handler
from ..auth.authorization import Permissao, exigir_permissao
from ..controllers.etapa_setor_controller import SituacaoFila
from ..controllers.processamento_controller import ProcessamentoController
from ..dependencies import (
    get_caso_etapa_provider,
    get_catalogo_provider,
    get_macroscopia_provider,
    get_processamento_provider,
    get_reception_provider,
)
from ..providers.interfaces.caso_etapa_provider_interface import CasoEtapaProviderInterface
from ..providers.interfaces.catalogo_provider_interface import CatalogoProviderInterface
from ..providers.interfaces.macroscopia_provider_interface import MacroscopiaProviderInterface
from ..providers.interfaces.processamento_provider_interface import ProcessamentoProviderInterface
from ..providers.interfaces.reception_provider_interface import ReceptionProviderInterface
from ..resources.database import get_app_db_session
from ..schemas.macroscopia import RegistrarChegadaInput
from ..schemas.processamento import (
    AvisarFaltaCasseteInput,
    CasoProcessamentoInput,
    ConferirCassetesInput,
    ConcluirProcessamentoInput,
    NaoConformidadeProcessamentoInput,
    NovaLaminaInput,
    SalvarBancadaProcessamentoInput,
)
from .reception import _conflito_integridade, _ip_origem


router = APIRouter(
    prefix="/api/ap/processamento",
    tags=["Processamento"],
    dependencies=[Depends(auth_handler.decode_token)],
)


class _Dependencias:
    """Providers da bancada na mesma sessão da auditoria (uma transação por requisição)."""

    def __init__(
        self,
        casos: ReceptionProviderInterface = Depends(get_reception_provider),
        etapas: CasoEtapaProviderInterface = Depends(get_caso_etapa_provider),
        laminas: ProcessamentoProviderInterface = Depends(get_processamento_provider),
        macroscopia: MacroscopiaProviderInterface = Depends(get_macroscopia_provider),
        catalogo: CatalogoProviderInterface = Depends(get_catalogo_provider),
        session: AsyncSession = Depends(get_app_db_session),
    ):
        self.session = session
        self.controller = ProcessamentoController(
            casos, etapas, session, laminas, macroscopia, catalogo
        )


@router.get("/fila")
async def listar_fila(
    situacao: SituacaoFila = Query(default="TODAS"),
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.PROCESSAMENTO_REGISTRAR)),
    deps: _Dependencias = Depends(),
) -> list[dict[str, Any]]:
    """Fila do Processamento: urgentes no topo e, depois, a solicitação mais antiga."""
    return await deps.controller.listar_fila(situacao)


@router.post("/chegadas")
async def registrar_chegada(
    entrada: RegistrarChegadaInput,
    request: Request,
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.PROCESSAMENTO_REGISTRAR)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Assume o caso por leitura do código interno, do cassete, da lâmina ou da etiqueta AGHU."""
    try:
        return await deps.controller.registrar_chegada(entrada.codigo, usuario, _ip_origem(request))
    except IntegrityError as erro:
        await _conflito_integridade(deps.session, erro)


@router.get("/bancada")
async def obter_bancada(
    numero: str = Query(min_length=1, max_length=40, description="Número interno, ex.: HP-0001/26"),
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.PROCESSAMENTO_REGISTRAR)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Caso, dados da macro, rota/observação do processamento, cassetes e lâminas da bancada."""
    return await deps.controller.obter_bancada(numero)


@router.put("/bancada")
async def salvar_bancada(
    entrada: SalvarBancadaProcessamentoInput,
    request: Request,
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.PROCESSAMENTO_REGISTRAR)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Salva/confirma a rota e as observações técnicas na bancada do Processamento."""
    try:
        return await deps.controller.salvar_bancada(
            entrada.model_dump(by_alias=True), usuario, _ip_origem(request)
        )
    except IntegrityError as erro:
        await _conflito_integridade(deps.session, erro)


@router.post("/laminas/sugeridas")
async def gerar_laminas_sugeridas(
    entrada: CasoProcessamentoInput,
    request: Request,
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.PROCESSAMENTO_REGISTRAR)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Uma H&E e uma lâmina por coloração especial para cada cassete ainda sem lâmina (idempotente)."""
    try:
        return await deps.controller.gerar_sugeridas(entrada.numero_interno, usuario, _ip_origem(request))
    except IntegrityError as erro:
        await _conflito_integridade(deps.session, erro)


@router.post("/laminas")
async def criar_lamina(
    entrada: NovaLaminaInput,
    request: Request,
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.PROCESSAMENTO_REGISTRAR)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Acrescenta uma lâmina ao cassete (nova lâmina ou coloração a mais)."""
    try:
        return await deps.controller.criar_lamina(entrada.model_dump(by_alias=True), usuario, _ip_origem(request))
    except IntegrityError as erro:
        await _conflito_integridade(deps.session, erro)


@router.delete("/laminas")
async def remover_lamina(
    request: Request,
    numero: str = Query(min_length=1, max_length=40, description="Número interno, ex.: HP-0001/26"),
    codigo: str = Query(min_length=1, max_length=80, description="Código interno da lâmina"),
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.PROCESSAMENTO_REGISTRAR)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Remoção lógica da lâmina antes da conclusão; depois dela, 409."""
    return await deps.controller.remover_lamina(numero, codigo, usuario, _ip_origem(request))


@router.post("/conferencias")
async def conferir_cassetes(
    entrada: ConferirCassetesInput,
    request: Request,
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.PROCESSAMENTO_REGISTRAR)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Confere cassetes na bancada: pelo código lido, por uma lista ou todos (PT-0013)."""
    return await deps.controller.conferir_cassetes(entrada.model_dump(by_alias=True), usuario, _ip_origem(request))


@router.delete("/conferencias")
async def desfazer_conferencia(
    request: Request,
    numero: str = Query(min_length=1, max_length=40, description="Número interno, ex.: HP-0001/26"),
    codigo: str = Query(min_length=1, max_length=80, description="Código interno do cassete"),
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.PROCESSAMENTO_REGISTRAR)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Desfaz a conferência de um cassete ainda sem lâmina; com lâmina, 409."""
    return await deps.controller.desfazer_conferencia(numero, codigo, usuario, _ip_origem(request))


@router.post("/conferencias/falta")
async def avisar_falta_cassete(
    entrada: AvisarFaltaCasseteInput,
    request: Request,
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.PROCESSAMENTO_REGISTRAR)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Registra que o cassete não chegou e avisa a Macroscopia, sem rejeitar nem reabrir o caso."""
    return await deps.controller.avisar_falta(entrada.model_dump(by_alias=True), usuario, _ip_origem(request))


@router.post("/conclusao")
async def concluir(
    entrada: ConcluirProcessamentoInput,
    request: Request,
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.PROCESSAMENTO_CONCLUIR)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Exige lâmina em todo cassete e rota efetiva, encaminhando o caso à Microscopia (EM_MICROSCOPIA)."""
    try:
        return await deps.controller.concluir(
            entrada.model_dump(by_alias=True, exclude_unset=True), usuario, _ip_origem(request)
        )
    except IntegrityError as erro:
        await _conflito_integridade(deps.session, erro)


@router.post("/nao-conformidades")
async def registrar_nao_conformidade(
    entrada: NaoConformidadeProcessamentoInput,
    request: Request,
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.PROCESSAMENTO_REGISTRAR)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Registra não conformidade no Processamento: retorno por erro à Macroscopia ou rejeição do exame."""
    try:
        return await deps.controller.registrar_nao_conformidade(
            entrada.model_dump(by_alias=True), usuario, _ip_origem(request)
        )
    except IntegrityError as erro:
        await _conflito_integridade(deps.session, erro)
