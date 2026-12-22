"""Cria o catálogo persistente de colorações especiais com carga inicial idempotente (sem H&E).

Revision ID: d4f8a1c3e920
Revises: c7a9e2f4b815
"""

from datetime import datetime, timezone
import json
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from src.helpers.clivagem_helper import CATALOGO_COLORACOES, COLORACAO_IMPLICITA


revision: str = "d4f8a1c3e920"
down_revision: Union[str, Sequence[str], None] = "c7a9e2f4b815"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_AUTORIA_SISTEMA = json.dumps(
    {"login": "sistema", "nome": "Carga inicial do sistema"},
    ensure_ascii=False,
    separators=(",", ":"),
)


def seed_coloracoes_especiais(conexao: sa.engine.Connection) -> int:
    """Insere de forma idempotente as colorações iniciais de `CATALOGO_COLORACOES` (sem `HE`)."""
    existentes = {
        str(linha[0]).strip().upper()
        for linha in conexao.execute(
            sa.text("SELECT codigo FROM ap_coloracoes_especiais")
        ).all()
    }
    agora = datetime.now(timezone.utc).isoformat()
    inseridos = 0
    for item in CATALOGO_COLORACOES:
        codigo = str(item["codigo"]).strip().upper()
        nome = str(item["nome"]).strip()
        if not codigo or codigo == COLORACAO_IMPLICITA or codigo in existentes:
            continue
        conexao.execute(
            sa.text(
                "INSERT INTO ap_coloracoes_especiais "
                "(codigo, nome, ativo, criado_por, criado_em, atualizado_por, atualizado_em) "
                "VALUES (:codigo, :nome, :ativo, :criado_por, :criado_em, :atualizado_por, :atualizado_em)"
            ),
            {
                "codigo": codigo,
                "nome": nome,
                "ativo": True,
                "criado_por": _AUTORIA_SISTEMA,
                "criado_em": agora,
                "atualizado_por": _AUTORIA_SISTEMA,
                "atualizado_em": agora,
            },
        )
        existentes.add(codigo)
        inseridos += 1
    return inseridos


def upgrade() -> None:
    """Cria `ap_coloracoes_especiais` e popula as colorações iniciais sem `HE`."""
    op.create_table(
        "ap_coloracoes_especiais",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("codigo", sa.String(length=60), nullable=False, unique=True),
        sa.Column("nome", sa.String(length=120), nullable=False, unique=True),
        sa.Column("ativo", sa.Boolean(), nullable=False),
        sa.Column("criado_por", sa.Text(), nullable=False),
        sa.Column("criado_em", sa.String(length=40), nullable=False),
        sa.Column("atualizado_por", sa.Text(), nullable=False),
        sa.Column("atualizado_em", sa.String(length=40), nullable=False),
    )
    seed_coloracoes_especiais(op.get_bind())


def downgrade() -> None:
    """Remove a tabela `ap_coloracoes_especiais`."""
    op.drop_table("ap_coloracoes_especiais")
