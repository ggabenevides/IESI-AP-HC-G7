"""Controller dos catálogos técnicos vivos: Anticorpos (IHQ) e Colorações Especiais."""

import re
import unicodedata
from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ..helpers.audit_helper import registrar_auditoria
from ..helpers.clivagem_helper import COLORACAO_IMPLICITA
from ..providers.interfaces.catalogo_provider_interface import CatalogoProviderInterface
from .reception_controller import agora_iso, responsavel_autenticado


_CODIGO_COLORACAO = re.compile(r"^[A-Z0-9_]+$")


def _normalizar_espacos(valor: str | None) -> str:
    """Remove espaços nas extremidades e colapsa espaços internos múltiplos."""
    return " ".join((valor or "").strip().split())


def _normalizar_opcional(valor: str | None) -> str | None:
    """Normaliza campo textual opcional; retorna None se vazio."""
    limpo = _normalizar_espacos(valor)
    return limpo or None


def _normalizar_busca(texto: str) -> str:
    """Remove acentos e normaliza em maiúsculas para busca tolerante."""
    decomposto = unicodedata.normalize("NFD", _normalizar_espacos(texto))
    sem_acentos = "".join(ch for ch in decomposto if unicodedata.category(ch) != "Mn")
    return sem_acentos.upper()


def _normalizar_codigo_coloracao(codigo: str | None) -> str:
    """Normaliza código de coloração especial (maiúsculas, espaços colapsados para `_`)."""
    return re.sub(r"\s+", "_", (codigo or "").strip()).upper()


class CatalogoController:
    """Orquestra CRUD lógico e auditoria `CONFIGURACAO` de anticorpos e colorações especiais."""

    def __init__(self, provider: CatalogoProviderInterface, session: AsyncSession):
        self.provider = provider
        self.session = session

    async def _auditar(
        self,
        usuario: dict[str, Any],
        ip: str | None,
        acao: str,
        recurso: str,
        anterior: Any,
        novo: Any,
    ) -> None:
        """Persiste auditoria `CONFIGURACAO` na mesma transação com rollback atômico em falha."""
        responsavel = responsavel_autenticado(usuario)
        try:
            await registrar_auditoria(
                db=self.session,
                usuario=responsavel["login"],
                categoria="CONFIGURACAO",
                acao=acao,
                recurso=recurso,
                dados_anteriores=anterior,
                dados_novos=novo,
                ip_origem=ip,
            )
        except Exception:
            await self.session.rollback()
            raise

    # --- Anticorpos (IHQ) ------------------------------------------------------------------

    async def listar_anticorpos(
        self, *, incluir_desativados: bool = False, busca: str | None = None
    ) -> list[dict[str, Any]]:
        """Lista anticorpos filtrando por situação e termo de busca tolerante a acentos/caixa."""
        itens = await self.provider.listar_anticorpos(incluir_desativados=incluir_desativados)
        if busca and busca.strip():
            termo = _normalizar_busca(busca)
            itens = [
                item
                for item in itens
                if any(
                    termo in _normalizar_busca(str(valor))
                    for valor in (item.get("nome"), item.get("sigla"), item.get("descricao"))
                    if valor
                )
            ]
        return itens

    async def _anticorpo_existente(self, anticorpo_id: int) -> dict[str, Any]:
        """Busca anticorpo existente ou responde 404."""
        item = await self.provider.buscar_anticorpo(anticorpo_id)
        if item is None:
            raise HTTPException(status_code=404, detail="Anticorpo não encontrado.")
        return item

    async def _validar_anticorpo(
        self, entrada: dict[str, Any], anticorpo_id: int | None = None
    ) -> dict[str, Any]:
        """Valida campos obrigatórios e unicidade case-insensitive (ignorando espaços extras)."""
        nome = _normalizar_espacos(entrada.get("nome"))
        if not nome:
            raise HTTPException(status_code=422, detail="Informe o nome do anticorpo.")
        sigla = _normalizar_opcional(entrada.get("sigla"))
        descricao = _normalizar_opcional(entrada.get("descricao"))
        disponivel_padrao = bool(entrada.get("disponivelInternamentePadrao", True))

        chave_nome = nome.casefold()
        for existente in await self.provider.listar_anticorpos(incluir_desativados=True):
            if existente["id"] != anticorpo_id and _normalizar_espacos(existente["nome"]).casefold() == chave_nome:
                raise HTTPException(
                    status_code=409,
                    detail=f"Já existe um anticorpo cadastrado com o nome “{existente['nome']}”.",
                )
        return {
            "nome": nome,
            "sigla": sigla,
            "descricao": descricao,
            "disponivelInternamentePadrao": disponivel_padrao,
        }

    async def criar_anticorpo(
        self, entrada: dict[str, Any], usuario: dict[str, Any], ip: str | None
    ) -> dict[str, Any]:
        """Cria novo anticorpo ativo e registra auditoria `CONFIGURACAO`."""
        campos = await self._validar_anticorpo(entrada)
        criado = await self.provider.criar_anticorpo(
            {
                **campos,
                "ativo": True,
                "atualizadoPor": responsavel_autenticado(usuario),
                "atualizadoEm": agora_iso(),
            }
        )
        await self._auditar(
            usuario, ip, "ANTICORPO_CRIADO", f"anticorpo:{criado['id']}", None, criado
        )
        return criado

    async def atualizar_anticorpo(
        self,
        anticorpo_id: int,
        entrada: dict[str, Any],
        usuario: dict[str, Any],
        ip: str | None,
    ) -> dict[str, Any]:
        """Edita metadados do anticorpo sem alterar rodadas já gravadas."""
        anterior = await self._anticorpo_existente(anticorpo_id)
        campos = await self._validar_anticorpo(entrada, anticorpo_id=anticorpo_id)
        atualizado = await self.provider.atualizar_anticorpo(
            anticorpo_id,
            {
                **campos,
                "atualizadoPor": responsavel_autenticado(usuario),
                "atualizadoEm": agora_iso(),
            },
        )
        if atualizado is None:
            raise HTTPException(status_code=404, detail="Anticorpo não encontrado.")
        await self._auditar(
            usuario, ip, "ANTICORPO_ALTERADO", f"anticorpo:{anticorpo_id}", anterior, atualizado
        )
        return atualizado

    async def alterar_situacao_anticorpo(
        self, anticorpo_id: int, ativo: bool, usuario: dict[str, Any], ip: str | None
    ) -> dict[str, Any]:
        """Desativa ou reativa logicamente um anticorpo (sem exclusão física)."""
        anterior = await self._anticorpo_existente(anticorpo_id)
        if anterior["ativo"] == ativo:
            return anterior
        atualizado = await self.provider.atualizar_anticorpo(
            anticorpo_id,
            {
                "ativo": ativo,
                "atualizadoPor": responsavel_autenticado(usuario),
                "atualizadoEm": agora_iso(),
            },
        )
        if atualizado is None:
            raise HTTPException(status_code=404, detail="Anticorpo não encontrado.")
        acao = "ANTICORPO_REATIVADO" if ativo else "ANTICORPO_DESATIVADO"
        await self._auditar(
            usuario, ip, acao, f"anticorpo:{anticorpo_id}", anterior, atualizado
        )
        return atualizado

    # --- Colorações Especiais (Macroscopia e Processamento) --------------------------------

    async def listar_coloracoes(
        self, *, incluir_desativados: bool = False, busca: str | None = None
    ) -> list[dict[str, Any]]:
        """Lista colorações especiais filtrando por situação e termo de busca."""
        itens = await self.provider.listar_coloracoes(incluir_desativados=incluir_desativados)
        if busca and busca.strip():
            termo = _normalizar_busca(busca)
            itens = [
                item
                for item in itens
                if any(
                    termo in _normalizar_busca(str(valor))
                    for valor in (item.get("codigo"), item.get("nome"))
                    if valor
                )
            ]
        return itens

    async def listar_coloracoes_ativas(self) -> list[dict[str, Any]]:
        """Lista apenas colorações especiais ativas (sem H&E) para consumo das bancadas."""
        return await self.provider.listar_coloracoes(incluir_desativados=False)

    async def _coloracao_existente(self, coloracao_id: int) -> dict[str, Any]:
        """Busca coloração especial existente ou responde 404."""
        item = await self.provider.buscar_coloracao(coloracao_id)
        if item is None:
            raise HTTPException(status_code=404, detail="Coloração especial não encontrada.")
        return item

    async def _validar_coloracao(
        self, entrada: dict[str, Any], coloracao_id: int | None = None
    ) -> dict[str, str]:
        """Valida código/nome, recusa H&E (422) e impede duplicidade case-insensitive (409)."""
        codigo = _normalizar_codigo_coloracao(entrada.get("codigo"))
        nome = _normalizar_espacos(entrada.get("nome"))
        if not codigo or not nome:
            raise HTTPException(
                status_code=422, detail="Informe o código e o nome da coloração especial."
            )
        if codigo == COLORACAO_IMPLICITA:
            raise HTTPException(
                status_code=422,
                detail="A coloração H&E (HE) é implícita e não integra o catálogo de colorações especiais.",
            )
        if not _CODIGO_COLORACAO.match(codigo):
            raise HTTPException(
                status_code=422,
                detail="O código da coloração especial deve conter apenas letras sem acento, números e sublinhado (_).",
            )

        chave_nome = nome.casefold()
        for existente in await self.provider.listar_coloracoes(incluir_desativados=True):
            if existente["id"] == coloracao_id:
                continue
            if existente["codigo"].strip().upper() == codigo:
                raise HTTPException(
                    status_code=409,
                    detail=f"Já existe uma coloração especial cadastrada com o código “{existente['codigo']}”.",
                )
            if _normalizar_espacos(existente["nome"]).casefold() == chave_nome:
                raise HTTPException(
                    status_code=409,
                    detail=f"Já existe uma coloração especial cadastrada com o nome “{existente['nome']}”.",
                )
        return {"codigo": codigo, "nome": nome}

    async def criar_coloracao(
        self, entrada: dict[str, Any], usuario: dict[str, Any], ip: str | None
    ) -> dict[str, Any]:
        """Cria nova coloração especial ativa e registra auditoria `CONFIGURACAO`."""
        campos = await self._validar_coloracao(entrada)
        criado = await self.provider.criar_coloracao(
            {
                **campos,
                "ativo": True,
                "atualizadoPor": responsavel_autenticado(usuario),
                "atualizadoEm": agora_iso(),
            }
        )
        await self._auditar(
            usuario,
            ip,
            "COLORACAO_ESPECIAL_CRIADA",
            f"coloracao_especial:{criado['id']}",
            None,
            criado,
        )
        return criado

    async def atualizar_coloracao(
        self,
        coloracao_id: int,
        entrada: dict[str, Any],
        usuario: dict[str, Any],
        ip: str | None,
    ) -> dict[str, Any]:
        """Edita o nome da coloração especial mantendo `codigo` imutável após o cadastro."""
        anterior = await self._coloracao_existente(coloracao_id)
        if "codigo" in entrada and entrada.get("codigo") is not None:
            codigo_informado = _normalizar_codigo_coloracao(entrada.get("codigo"))
            codigo_atual = _normalizar_codigo_coloracao(anterior["codigo"])
            if codigo_informado != codigo_atual:
                raise HTTPException(
                    status_code=422,
                    detail="O código da coloração é imutável após o cadastro.",
                )

        nome = _normalizar_espacos(entrada.get("nome"))
        if not nome:
            raise HTTPException(
                status_code=422, detail="Informe o nome da coloração especial."
            )
        chave_nome = nome.casefold()
        for existente in await self.provider.listar_coloracoes(incluir_desativados=True):
            if existente["id"] == coloracao_id:
                continue
            if _normalizar_espacos(existente["nome"]).casefold() == chave_nome:
                raise HTTPException(
                    status_code=409,
                    detail=f"Já existe uma coloração especial cadastrada com o nome “{existente['nome']}”.",
                )

        atualizado = await self.provider.atualizar_coloracao(
            coloracao_id,
            {
                "nome": nome,
                "atualizadoPor": responsavel_autenticado(usuario),
                "atualizadoEm": agora_iso(),
            },
        )
        if atualizado is None:
            raise HTTPException(status_code=404, detail="Coloração especial não encontrada.")
        await self._auditar(
            usuario,
            ip,
            "COLORACAO_ESPECIAL_ALTERADA",
            f"coloracao_especial:{coloracao_id}",
            anterior,
            atualizado,
        )
        return atualizado

    async def alterar_situacao_coloracao(
        self, coloracao_id: int, ativo: bool, usuario: dict[str, Any], ip: str | None
    ) -> dict[str, Any]:
        """Desativa ou reativa logicamente uma coloração especial (sem exclusão física)."""
        anterior = await self._coloracao_existente(coloracao_id)
        if anterior["ativo"] == ativo:
            return anterior
        atualizado = await self.provider.atualizar_coloracao(
            coloracao_id,
            {
                "ativo": ativo,
                "atualizadoPor": responsavel_autenticado(usuario),
                "atualizadoEm": agora_iso(),
            },
        )
        if atualizado is None:
            raise HTTPException(status_code=404, detail="Coloração especial não encontrada.")
        acao = "COLORACAO_ESPECIAL_REATIVADA" if ativo else "COLORACAO_ESPECIAL_DESATIVADA"
        await self._auditar(
            usuario,
            ip,
            acao,
            f"coloracao_especial:{coloracao_id}",
            anterior,
            atualizado,
        )
        return atualizado
