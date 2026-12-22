"""Endpoints FastAPI para gestão dos catálogos técnicos (Anticorpos e Colorações Especiais)."""

from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth.auth import auth_handler
from ..auth.authorization import Permissao, exigir_alguma_permissao, exigir_permissao
from ..controllers.catalogo_controller import CatalogoController
from ..dependencies import get_catalogo_provider
from ..providers.interfaces.catalogo_provider_interface import CatalogoProviderInterface
from ..resources.database import get_app_db_session
from ..schemas.catalogo import (
    AnticorpoInput,
    AtualizarColoracaoEspecialInput,
    ColoracaoEspecialInput,
    SituacaoCatalogoInput,
)
from .reception import _conflito_integridade, _ip_origem


router = APIRouter(
    prefix="/api/ap",
    tags=["Catálogos técnicos"],
    dependencies=[Depends(auth_handler.decode_token)],
)


class _Dependencias:
    """Provider e sessão compartilhados para manter a auditoria na mesma transação."""

    def __init__(
        self,
        provider: CatalogoProviderInterface = Depends(get_catalogo_provider),
        session: AsyncSession = Depends(get_app_db_session),
    ):
        self.session = session
        self.controller = CatalogoController(provider, session)


# --- Anticorpos (IHQ) ----------------------------------------------------------------------


@router.get("/ihq/catalogos/anticorpos")
async def listar_anticorpos(
    busca: str | None = Query(default=None, max_length=120),
    incluir_desativados: bool = Query(default=False, alias="incluirDesativados"),
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.IHQ_GERENCIAR_CATALOGOS)),
    deps: _Dependencias = Depends(),
) -> list[dict[str, Any]]:
    """Lista anticorpos do catálogo de IHQ (ativos por padrão ou todos com `incluirDesativados`)."""
    return await deps.controller.listar_anticorpos(
        incluir_desativados=incluir_desativados,
        busca=busca,
    )


@router.post("/ihq/catalogos/anticorpos", status_code=201)
async def criar_anticorpo(
    entrada: AnticorpoInput,
    request: Request,
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.IHQ_GERENCIAR_CATALOGOS)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Cadastra um novo anticorpo no catálogo de IHQ."""
    try:
        return await deps.controller.criar_anticorpo(
            entrada.model_dump(by_alias=True), usuario, _ip_origem(request)
        )
    except IntegrityError as erro:
        await _conflito_integridade(deps.session, erro)


@router.put("/ihq/catalogos/anticorpos/{anticorpo_id}")
async def atualizar_anticorpo(
    anticorpo_id: int,
    entrada: AnticorpoInput,
    request: Request,
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.IHQ_GERENCIAR_CATALOGOS)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Atualiza metadados de um anticorpo sem alterar rodadas já gravadas."""
    try:
        return await deps.controller.atualizar_anticorpo(
            anticorpo_id, entrada.model_dump(by_alias=True), usuario, _ip_origem(request)
        )
    except IntegrityError as erro:
        await _conflito_integridade(deps.session, erro)


@router.patch("/ihq/catalogos/anticorpos/{anticorpo_id}/situacao")
async def alterar_situacao_anticorpo(
    anticorpo_id: int,
    entrada: SituacaoCatalogoInput,
    request: Request,
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.IHQ_GERENCIAR_CATALOGOS)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Desativa ou reativa logicamente um anticorpo (sem exclusão física)."""
    return await deps.controller.alterar_situacao_anticorpo(
        anticorpo_id, entrada.ativo, usuario, _ip_origem(request)
    )


# --- Colorações Especiais (Macroscopia e Processamento) ------------------------------------


@router.get("/catalogos/coloracoes/ativas")
async def listar_coloracoes_ativas(
    usuario: dict[str, Any] = Depends(
        exigir_alguma_permissao(
            Permissao.MACROSCOPIA_REGISTRAR,
            Permissao.PROCESSAMENTO_REGISTRAR,
            Permissao.IHQ_GERENCIAR_CATALOGOS,
        )
    ),
    deps: _Dependencias = Depends(),
) -> list[dict[str, Any]]:
    """Lista apenas colorações especiais ativas (sem H&E) para consumo das bancadas."""
    return await deps.controller.listar_coloracoes_ativas()


@router.get("/catalogos/coloracoes")
async def listar_coloracoes(
    busca: str | None = Query(default=None, max_length=120),
    incluir_desativados: bool = Query(default=False, alias="incluirDesativados"),
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.IHQ_GERENCIAR_CATALOGOS)),
    deps: _Dependencias = Depends(),
) -> list[dict[str, Any]]:
    """Lista colorações especiais para administração (ativos por padrão ou com desativados)."""
    return await deps.controller.listar_coloracoes(
        incluir_desativados=incluir_desativados,
        busca=busca,
    )


@router.post("/catalogos/coloracoes", status_code=201)
async def criar_coloracao(
    entrada: ColoracaoEspecialInput,
    request: Request,
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.IHQ_GERENCIAR_CATALOGOS)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Cadastra uma nova coloração especial (H&E permanece implícita e é recusada)."""
    try:
        return await deps.controller.criar_coloracao(
            entrada.model_dump(by_alias=True), usuario, _ip_origem(request)
        )
    except IntegrityError as erro:
        await _conflito_integridade(deps.session, erro)


@router.put("/catalogos/coloracoes/{coloracao_id}")
async def atualizar_coloracao(
    coloracao_id: int,
    entrada: AtualizarColoracaoEspecialInput,
    request: Request,
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.IHQ_GERENCIAR_CATALOGOS)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Atualiza o nome de uma coloração especial mantendo seu `codigo` imutável."""
    try:
        return await deps.controller.atualizar_coloracao(
            coloracao_id,
            entrada.model_dump(by_alias=True, exclude_unset=True),
            usuario,
            _ip_origem(request),
        )
    except IntegrityError as erro:
        await _conflito_integridade(deps.session, erro)


@router.patch("/catalogos/coloracoes/{coloracao_id}/situacao")
async def alterar_situacao_coloracao(
    coloracao_id: int,
    entrada: SituacaoCatalogoInput,
    request: Request,
    usuario: dict[str, Any] = Depends(exigir_permissao(Permissao.IHQ_GERENCIAR_CATALOGOS)),
    deps: _Dependencias = Depends(),
) -> dict[str, Any]:
    """Desativa ou reativa logicamente uma coloração especial (sem exclusão física)."""
    return await deps.controller.alterar_situacao_coloracao(
        coloracao_id, entrada.ativo, usuario, _ip_origem(request)
    )
