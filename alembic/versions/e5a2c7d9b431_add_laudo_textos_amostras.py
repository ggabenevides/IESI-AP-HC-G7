"""Acrescenta o retrato dos textos por amostra a cada versão do laudo macroscópico (M17).

Cada versão do laudo (`ap_registros_diagnostico`, tipo LAUDO_MACROSCOPICO) passa a guardar,
além do texto do caso, o texto de cada amostra com o número da versão dele. Versões
anteriores ficam com a coluna nula (formato anterior, texto único).

Revision ID: e5a2c7d9b431
Revises: d4f8a1c3e920
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e5a2c7d9b431"
down_revision: Union[str, Sequence[str], None] = "d4f8a1c3e920"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("ap_registros_diagnostico") as tabela:
        tabela.add_column(sa.Column("textos_amostras", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("ap_registros_diagnostico") as tabela:
        tabela.drop_column("textos_amostras")
