"""Contrato de persistência das lâminas geradas no Processamento técnico."""

from abc import ABC, abstractmethod
from typing import Any


class ProcessamentoProviderInterface(ABC):
    """Lâminas (`ApItemMaterial` do tipo `LAMINA`), filhas dos cassetes da macroscopia."""

    @abstractmethod
    async def listar_laminas(self, caso_numero: str, incluir_removidas: bool = False) -> list[dict[str, Any]]:
        """Lista as lâminas do caso, com `codigo` e `codigoCassete`, na ordem de criação."""

    @abstractmethod
    async def proximo_codigo_lamina(self, caso_numero: str) -> str:
        """Próximo código opaco de lâmina do caso; nunca reaproveita o de uma lâmina removida."""

    @abstractmethod
    async def criar_lamina(
        self, caso_numero: str, codigo: str, codigo_cassete: str, dados: dict[str, Any]
    ) -> dict[str, Any]:
        """Cria a lâmina como filha do cassete, na transação aberta."""

    @abstractmethod
    async def atualizar_lamina(self, codigo: str, dados: dict[str, Any]) -> dict[str, Any]:
        """Substitui o payload da lâmina (remoção lógica, por exemplo)."""

    @abstractmethod
    async def marcar_cassete(self, codigo: str, alteracoes: dict[str, Any]) -> None:
        """Mescla chaves do Processamento (conferência, aviso de falta) no payload do cassete.

        Só as chaves informadas mudam; valor `None` remove a chave. Os demais campos da
        clivagem ficam como a Macroscopia gravou.
        """
