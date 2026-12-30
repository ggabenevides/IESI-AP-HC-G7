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


class ConferirCassetesInput(PayloadRecepcao):
    """Conferência dos cassetes na bancada (PT-0013).

    Com `leitura`, confere o cassete do código lido; com `codigos`, os cassetes da lista;
    sem nenhum dos dois, todos os cassetes do caso ("receber todos").
    """

    numero_interno: str = Field(min_length=1, max_length=40)
    codigos: list[str] | None = Field(default=None, max_length=200)
    leitura: str | None = Field(default=None, min_length=1, max_length=80)


class AvisarFaltaCasseteInput(PayloadRecepcao):
    """Cassete que não chegou à bancada: avisa a Macroscopia sem rejeitar o caso."""

    numero_interno: str = Field(min_length=1, max_length=40)
    codigo_cassete: str = Field(min_length=1, max_length=80)
    observacao: str | None = Field(default=None, max_length=500)
