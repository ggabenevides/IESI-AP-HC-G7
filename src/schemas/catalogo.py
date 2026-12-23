"""Schemas HTTP de entrada para gestão dos catálogos técnicos (aliases camelCase)."""

from pydantic import Field

from .reception import PayloadRecepcao


class AnticorpoInput(PayloadRecepcao):
    """Criação ou edição de anticorpo do catálogo da IHQ."""

    nome: str = Field(max_length=80)
    sigla: str | None = Field(default=None, max_length=40)
    descricao: str | None = Field(default=None, max_length=2000)
    disponivel_internamente_padrao: bool = True


class ColoracaoEspecialInput(PayloadRecepcao):
    """Criação de coloração especial (H&E é implícita e recusada pelo controller)."""

    codigo: str = Field(max_length=60)
    nome: str = Field(max_length=120)


class AtualizarColoracaoEspecialInput(PayloadRecepcao):
    """Edição de coloração especial: `codigo` é imutável após o cadastro."""

    codigo: str | None = Field(default=None, max_length=60)
    nome: str = Field(max_length=120)


class SituacaoCatalogoInput(PayloadRecepcao):
    """Desativação lógica ou reativação de item de catálogo (sem exclusão física)."""

    ativo: bool
