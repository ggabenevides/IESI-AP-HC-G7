"""Cria `ap_recebimentos_amostra`: recebimento de cada amostra na Macroscopia (M18).

Revision ID: f6b3d8e1a742
Revises: e5a2c7d9b431
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f6b3d8e1a742"
down_revision: Union[str, Sequence[str], None] = "e5a2c7d9b431"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ap_recebimentos_amostra",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("caso_numero", sa.String(length=40), sa.ForeignKey("ap_casos.numero_interno"), nullable=False),
        sa.Column("caso_etapa_id", sa.Integer(), sa.ForeignKey("ap_casos_etapa.id"), nullable=False),
        sa.Column("codigo_amostra", sa.String(length=80), nullable=False),
        sa.Column("recebida_por", sa.Text(), nullable=False),
        sa.Column("recebida_em", sa.String(length=40), nullable=False),
        sa.Column("concluida_por", sa.Text(), nullable=True),
        sa.Column("concluida_em", sa.String(length=40), nullable=True),
        sa.UniqueConstraint("caso_etapa_id", "codigo_amostra", name="uq_ap_recebimentos_amostra_ocorrencia"),
    )
    op.create_index("ix_ap_recebimentos_amostra_caso_numero", "ap_recebimentos_amostra", ["caso_numero"])
    op.create_index("ix_ap_recebimentos_amostra_caso_etapa_id", "ap_recebimentos_amostra", ["caso_etapa_id"])


def downgrade() -> None:
    op.drop_index("ix_ap_recebimentos_amostra_caso_etapa_id", table_name="ap_recebimentos_amostra")
    op.drop_index("ix_ap_recebimentos_amostra_caso_numero", table_name="ap_recebimentos_amostra")
    op.drop_table("ap_recebimentos_amostra")
