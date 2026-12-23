"""Contrato de persistência dos catálogos técnicos vivos (Anticorpos e Colorações Especiais)."""

from abc import ABC, abstractmethod
from typing import Any


class CatalogoProviderInterface(ABC):
    """Operações de leitura, criação e edição (sem exclusão física) dos catálogos técnicos."""

    # --- Anticorpos (IHQ) ------------------------------------------------------------------

    @abstractmethod
    async def listar_anticorpos(
        self, *, incluir_desativados: bool = False
    ) -> list[dict[str, Any]]:
        """Lista anticorpos ordenados alfabeticamente pelo nome."""

    @abstractmethod
    async def buscar_anticorpo(self, anticorpo_id: int) -> dict[str, Any] | None:
        """Busca um anticorpo pelo identificador."""

    @abstractmethod
    async def criar_anticorpo(self, dados: dict[str, Any]) -> dict[str, Any]:
        """Cria um novo anticorpo na sessão atual."""

    @abstractmethod
    async def atualizar_anticorpo(
        self, anticorpo_id: int, dados: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Atualiza campos ou situação lógica de um anticorpo existente."""

    # --- Colorações Especiais (Macroscopia e Processamento) --------------------------------

    @abstractmethod
    async def listar_coloracoes(
        self, *, incluir_desativados: bool = False
    ) -> list[dict[str, Any]]:
        """Lista colorações especiais ordenadas alfabeticamente pelo nome."""

    @abstractmethod
    async def buscar_coloracao(self, coloracao_id: int) -> dict[str, Any] | None:
        """Busca uma coloração especial pelo identificador."""

    @abstractmethod
    async def criar_coloracao(self, dados: dict[str, Any]) -> dict[str, Any]:
        """Cria uma nova coloração especial na sessão atual."""

    @abstractmethod
    async def atualizar_coloracao(
        self, coloracao_id: int, dados: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Atualiza campos ou situação lógica de uma coloração especial existente."""

    @abstractmethod
    async def garantir_coloracoes_iniciais(self) -> int:
        """Popula de forma idempotente as colorações iniciais (sem `HE`) em bancos dev/test."""
