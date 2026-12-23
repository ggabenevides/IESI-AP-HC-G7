"""Schemas HTTP da bancada do Processamento técnico (aliases camelCase como na Recepção)."""

from typing import Literal

from pydantic import Field

from .reception import PayloadRecepcao


RotaProcessamento = Literal["HISTOTECNICO", "MANUAL"]
DesfechoNaoConformidadeProcessamento = Literal["RETORNO_MACROSCOPIA", "REJEITAR_EXAME"]


class CasoProcessamentoInput(PayloadRecepcao):
    """Caso da bancada (lâminas sugeridas); o número interno tem barra e vai no corpo."""

    numero_interno: str = Field(min_length=1, max_length=40)


class SalvarBancadaProcessamentoInput(PayloadRecepcao):
    """Confirmação ou ajuste da rota e observações técnicas na bancada do Processamento."""

    numero_interno: str = Field(min_length=1, max_length=40)
    rota: RotaProcessamento
    observacao: str | None = Field(default=None, max_length=2000)


class ConcluirProcessamentoInput(CasoProcessamentoInput):
    """Conclusão do Processamento: rota opcional no corpo quando já há rota da Macro/bancada."""

    rota: RotaProcessamento | None = None
    observacao: str | None = Field(default=None, max_length=2000)


class NovaLaminaInput(PayloadRecepcao):
    """Lâmina avulsa sob um cassete: nova lâmina ou coloração a mais (código do catálogo, ex.: HE, GIEMSA)."""

    numero_interno: str = Field(min_length=1, max_length=40)
    codigo_cassete: str = Field(min_length=1, max_length=80)
    coloracao: str = Field(min_length=1, max_length=40)


class NaoConformidadeProcessamentoInput(PayloadRecepcao):
    """Rejeição ou retorno por erro à Macroscopia a partir da bancada de Processamento."""

    numero_interno: str = Field(min_length=1, max_length=40)
    motivo: str = Field(min_length=1, max_length=60)
    justificativa: str | None = Field(default=None, max_length=2000)
    desfecho: DesfechoNaoConformidadeProcessamento
