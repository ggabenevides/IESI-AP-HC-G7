"""Renomeia o status de caso AGUARDANDO_APROVACAO para PRE_LAUDADO.

Atualiza a coluna `ap_casos.status` e o mesmo valor no `payload` JSON. Histórico e
auditoria ficam como foram gravados.

Revision ID: d4e8b1c6a920
Revises: c7a9e2f4b815
"""
from typing import Sequence, Union

from alembic import op


revision: str = "d4e8b1c6a920"
down_revision: Union[str, Sequence[str], None] = "c7a9e2f4b815"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ANTIGO = "AGUARDANDO_APROVACAO"
NOVO = "PRE_LAUDADO"


def _renomear(de: str, para: str) -> None:
    """Troca o status `de` por `para` na coluna e no payload (qualquer formatação do JSON)."""
    op.execute(
        f"""
        UPDATE ap_casos
           SET status = '{para}',
               payload = json_set(payload, '$.status', '{para}')
         WHERE status = '{de}'
        """
    )


def upgrade() -> None:
    """Converte os casos com o nome antigo do status."""
    _renomear(ANTIGO, NOVO)


def downgrade() -> None:
    """Volta os casos ao nome antigo do status."""
    _renomear(NOVO, ANTIGO)
