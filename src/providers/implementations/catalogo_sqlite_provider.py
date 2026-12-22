"""Provider SQLAlchemy assíncrono dos catálogos técnicos (`ap_anticorpos` e `ap_coloracoes_especiais`)."""

from datetime import datetime, timezone
import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...helpers.clivagem_helper import CATALOGO_COLORACOES, COLORACAO_IMPLICITA
from ...models.ap_coloracao_especial import ApColoracaoEspecial
from ...models.ap_ihq import ApAnticorpo
from ..interfaces.catalogo_provider_interface import CatalogoProviderInterface


_AUTORIA_SISTEMA = {"login": "sistema", "nome": "Carga inicial do sistema"}


def _dump(valor: Any) -> str:
    """Serializa estruturas JSON em UTF-8 compacto."""
    return json.dumps(valor, ensure_ascii=False, separators=(",", ":"))


def _anticorpo_payload(item: ApAnticorpo) -> dict[str, Any]:
    """Serializa linha de `ap_anticorpos` em camelCase."""
    return {
        "id": item.id,
        "nome": item.nome,
        "sigla": item.sigla,
        "descricao": item.descricao,
        "disponivelInternamentePadrao": item.disponivel_internamente_padrao,
        "ativo": item.ativo,
        "criadoPor": json.loads(item.criado_por),
        "criadoEm": item.criado_em,
        "atualizadoPor": json.loads(item.atualizado_por),
        "atualizadoEm": item.atualizado_em,
    }


def _coloracao_payload(item: ApColoracaoEspecial) -> dict[str, Any]:
    """Serializa linha de `ap_coloracoes_especiais` em camelCase."""
    return {
        "id": item.id,
        "codigo": item.codigo,
        "nome": item.nome,
        "ativo": item.ativo,
        "criadoPor": json.loads(item.criado_por),
        "criadoEm": item.criado_em,
        "atualizadoPor": json.loads(item.atualizado_por),
        "atualizadoEm": item.atualizado_em,
    }


class CatalogoSqliteProvider(CatalogoProviderInterface):
    """Persistência APP_DB dos catálogos técnicos; participa da transação do controller."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def listar_anticorpos(
        self, *, incluir_desativados: bool = False
    ) -> list[dict[str, Any]]:
        """Lista anticorpos ordenados alfabeticamente pelo nome (sem filtro de caixa)."""
        consulta = select(ApAnticorpo).order_by(func.upper(ApAnticorpo.nome).asc(), ApAnticorpo.id.asc())
        if not incluir_desativados:
            consulta = consulta.where(ApAnticorpo.ativo.is_(True))
        resultado = await self.session.execute(consulta)
        return [_anticorpo_payload(item) for item in resultado.scalars().all()]

    async def buscar_anticorpo(self, anticorpo_id: int) -> dict[str, Any] | None:
        """Retorna um anticorpo pelo ID ou None."""
        item = await self.session.get(ApAnticorpo, anticorpo_id)
        return _anticorpo_payload(item) if item is not None else None

    async def criar_anticorpo(self, dados: dict[str, Any]) -> dict[str, Any]:
        """Insere novo anticorpo na sessão corrente sem confirmar a transação."""
        autoria = _dump(dados["atualizadoPor"])
        item = ApAnticorpo(
            nome=dados["nome"],
            sigla=dados.get("sigla"),
            descricao=dados.get("descricao"),
            disponivel_internamente_padrao=bool(dados.get("disponivelInternamentePadrao", True)),
            ativo=bool(dados.get("ativo", True)),
            criado_por=autoria,
            criado_em=dados["atualizadoEm"],
            atualizado_por=autoria,
            atualizado_em=dados["atualizadoEm"],
        )
        self.session.add(item)
        await self.session.flush()
        return _anticorpo_payload(item)

    async def atualizar_anticorpo(
        self, anticorpo_id: int, dados: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Atualiza campos permitidos de `ap_anticorpos` sem exclusão física."""
        item = await self.session.get(ApAnticorpo, anticorpo_id)
        if item is None:
            return None
        if "nome" in dados:
            item.nome = dados["nome"]
        if "sigla" in dados:
            item.sigla = dados["sigla"]
        if "descricao" in dados:
            item.descricao = dados["descricao"]
        if "disponivelInternamentePadrao" in dados:
            item.disponivel_internamente_padrao = bool(dados["disponivelInternamentePadrao"])
        if "ativo" in dados:
            item.ativo = bool(dados["ativo"])
        if "atualizadoPor" in dados:
            item.atualizado_por = _dump(dados["atualizadoPor"])
        if "atualizadoEm" in dados:
            item.atualizado_em = dados["atualizadoEm"]
        await self.session.flush()
        return _anticorpo_payload(item)

    async def listar_coloracoes(
        self, *, incluir_desativados: bool = False
    ) -> list[dict[str, Any]]:
        """Lista colorações especiais ordenadas alfabeticamente pelo nome."""
        consulta = select(ApColoracaoEspecial).order_by(
            func.upper(ApColoracaoEspecial.nome).asc(), ApColoracaoEspecial.id.asc()
        )
        if not incluir_desativados:
            consulta = consulta.where(ApColoracaoEspecial.ativo.is_(True))
        resultado = await self.session.execute(consulta)
        return [_coloracao_payload(item) for item in resultado.scalars().all()]

    async def buscar_coloracao(self, coloracao_id: int) -> dict[str, Any] | None:
        """Retorna uma coloração especial pelo ID ou None."""
        item = await self.session.get(ApColoracaoEspecial, coloracao_id)
        return _coloracao_payload(item) if item is not None else None

    async def criar_coloracao(self, dados: dict[str, Any]) -> dict[str, Any]:
        """Insere nova coloração especial na sessão corrente sem confirmar a transação."""
        autoria = _dump(dados["atualizadoPor"])
        item = ApColoracaoEspecial(
            codigo=dados["codigo"],
            nome=dados["nome"],
            ativo=bool(dados.get("ativo", True)),
            criado_por=autoria,
            criado_em=dados["atualizadoEm"],
            atualizado_por=autoria,
            atualizado_em=dados["atualizadoEm"],
        )
        self.session.add(item)
        await self.session.flush()
        return _coloracao_payload(item)

    async def atualizar_coloracao(
        self, coloracao_id: int, dados: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Atualiza campos permitidos de `ap_coloracoes_especiais` sem exclusão física."""
        item = await self.session.get(ApColoracaoEspecial, coloracao_id)
        if item is None:
            return None
        if "codigo" in dados:
            item.codigo = dados["codigo"]
        if "nome" in dados:
            item.nome = dados["nome"]
        if "ativo" in dados:
            item.ativo = bool(dados["ativo"])
        if "atualizadoPor" in dados:
            item.atualizado_por = _dump(dados["atualizadoPor"])
        if "atualizadoEm" in dados:
            item.atualizado_em = dados["atualizadoEm"]
        await self.session.flush()
        return _coloracao_payload(item)

    async def garantir_coloracoes_iniciais(self) -> int:
        """Popula de forma idempotente as colorações iniciais em bancos de desenvolvimento/teste."""
        existentes = {
            item.codigo.strip().upper()
            for item in (await self.session.execute(select(ApColoracaoEspecial))).scalars().all()
        }
        agora = datetime.now(timezone.utc).isoformat()
        autoria = _dump(_AUTORIA_SISTEMA)
        inseridos = 0
        for registro in CATALOGO_COLORACOES:
            codigo = str(registro["codigo"]).strip().upper()
            nome = str(registro["nome"]).strip()
            if not codigo or codigo == COLORACAO_IMPLICITA or codigo in existentes:
                continue
            self.session.add(
                ApColoracaoEspecial(
                    codigo=codigo,
                    nome=nome,
                    ativo=True,
                    criado_por=autoria,
                    criado_em=agora,
                    atualizado_por=autoria,
                    atualizado_em=agora,
                )
            )
            existentes.add(codigo)
            inseridos += 1
        if inseridos:
            await self.session.flush()
        return inseridos
