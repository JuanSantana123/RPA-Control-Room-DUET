"""give each AI provider an editable template

Revision ID: c4e8a2f61d57
Revises: b7d2e4a91c36
Create Date: 2026-12-16

- baboon_ai_providers.template (JSONB): how to build the request and
  where to read the answer. No provider stays fixed in code; Claude and
  the OpenAI format become ready-made, editable templates.
- Backfill: anthropic rows get the Claude template (without the
  server-side fallback beta when the model never had it) and the
  Anthropic base URL; openai_compatible rows get the OpenAI template.
  The copies below are frozen on purpose: a migration must not change
  when the application's ready-made templates change later.

Downgrade refuses while a provider uses a template the previous version
could not serve (edited, custom, or not matching its kind).
"""

from collections.abc import Sequence
import copy
import json

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "c4e8a2f61d57"
down_revision: str | None = "b7d2e4a91c36"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


ANTHROPIC_BASE_URL = "https://api.anthropic.com/v1"

MODELS_WITH_FALLBACK = (
    "claude-opus-5-5",
    "claude-opus-5",
    "claude-sonnet-5-5",
    "claude-fable-5-2",
    "claude-fable-5-1",
    "claude-fable-5",
)

CLAUDE_TEMPLATE = {'pedido': {'caminho': '/messages',
            'cabecalhos': {'x-api-key': '{chave}',
                           'anthropic-version': '2023-06-01',
                           'anthropic-beta': 'server-side-fallback-2026-07-01'},
            'corpo': {'model': '{{modelo}}',
                      'system': '{{sistema}}',
                      'messages': '{{mensagens}}',
                      'tools': '{{ferramentas}}',
                      'max_tokens': 4000,
                      'output_config': {'effort': 'medium'},
                      'fallbacks': 'default'},
            'sem_ferramentas_agora': {'tool_choice': {'type': 'none'}}},
 'mensagens': {'usuario': {'role': 'user', 'content': '{{texto}}'},
               'assistente': {'role': 'assistant', 'content': '{{texto}}'},
               'assistente_pedindo_fonte': {'role': 'assistant',
                                            'content': '{{resposta:content}}'},
               'resultado_da_fonte': {'type': 'tool_result',
                                      'tool_use_id': '{{id}}',
                                      'content': '{{resultado}}'},
               'resultados_juntos': {'role': 'user', 'content': '{{itens}}'}},
 'ferramenta': {'name': '{{nome}}',
                'description': '{{descricao}}',
                'input_schema': '{{esquema}}'},
 'resposta': {'texto': 'content[type=text].text',
              'pedidos_de_fonte': 'content[type=tool_use]',
              'pedido_id': 'id',
              'pedido_nome': 'name',
              'pedido_argumentos': 'input',
              'motivo': 'stop_reason',
              'motivo_recusa': ['refusal'],
              'motivo_corte': ['max_tokens'],
              'modelo': 'model',
              'erro_mensagem': 'error.message',
              'troca_de_modelo': {'lista': 'content',
                                  'marcador': 'type=fallback',
                                  'nao_reenviar_antes': ['thinking',
                                                         'redacted_thinking',
                                                         'tool_use']}}}

OPENAI_TEMPLATE = {'pedido': {'caminho': '/chat/completions',
            'cabecalhos': {'Authorization': 'Bearer {chave}'},
            'corpo': {'model': '{{modelo}}',
                      'messages': '{{mensagens}}',
                      'tools': '{{ferramentas}}',
                      'max_tokens': 4000},
            'sem_ferramentas_agora': {'tool_choice': 'none'}},
 'mensagens': {'sistema': {'role': 'system', 'content': '{{sistema}}'},
               'usuario': {'role': 'user', 'content': '{{texto}}'},
               'assistente': {'role': 'assistant', 'content': '{{texto}}'},
               'assistente_pedindo_fonte': {'role': 'assistant',
                                            'content': '{{resposta:choices[0].message.content}}',
                                            'tool_calls': '{{resposta:choices[0].message.tool_calls}}'},
               'resultado_da_fonte': {'role': 'tool',
                                      'tool_call_id': '{{id}}',
                                      'content': '{{resultado}}'}},
 'ferramenta': {'type': 'function',
                'function': {'name': '{{nome}}',
                             'description': '{{descricao}}',
                             'parameters': '{{esquema}}'}},
 'resposta': {'texto': 'choices[0].message.content',
              'pedidos_de_fonte': 'choices[0].message.tool_calls',
              'pedido_id': 'id',
              'pedido_nome': 'function.name',
              'pedido_argumentos': 'function.arguments',
              'motivo': 'choices[0].finish_reason',
              'motivo_recusa': ['content_filter'],
              'motivo_corte': ['length'],
              'modelo': 'model',
              'erro_mensagem': 'error.message'}}


def claude_template(model: str) -> dict:
    template = copy.deepcopy(CLAUDE_TEMPLATE)
    if model not in MODELS_WITH_FALLBACK:
        template["pedido"]["cabecalhos"].pop("anthropic-beta", None)
        template["pedido"]["corpo"].pop("fallbacks", None)
    return template


def upgrade() -> None:
    op.add_column(
        "baboon_ai_providers",
        sa.Column("template", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    connection = op.get_bind()
    rows = connection.execute(sa.text("SELECT id, kind, model, base_url FROM baboon_ai_providers")).all()
    for row in rows:
        if row.kind == "anthropic":
            template = claude_template(row.model)
            base_url = row.base_url or ANTHROPIC_BASE_URL
        else:
            template = copy.deepcopy(OPENAI_TEMPLATE)
            base_url = row.base_url
        connection.execute(
            sa.text(
                "UPDATE baboon_ai_providers SET template = CAST(:template AS JSONB), base_url = :base_url "
                "WHERE id = :id"
            ),
            {"template": json.dumps(template), "base_url": base_url, "id": row.id},
        )
    op.alter_column("baboon_ai_providers", "template", nullable=False)


def _served_by_previous_version(kind: str, model: str, base_url: str | None, template: dict) -> bool:
    if kind == "anthropic":
        return base_url in (None, ANTHROPIC_BASE_URL) and template in (
            claude_template(model),
            claude_template(MODELS_WITH_FALLBACK[0]),
            claude_template(""),
        )
    return bool(base_url) and template == OPENAI_TEMPLATE


def downgrade() -> None:
    connection = op.get_bind()
    rows = connection.execute(
        sa.text("SELECT id, name, kind, model, base_url, template FROM baboon_ai_providers")
    ).all()
    blocked = [
        row.name
        for row in rows
        if not _served_by_previous_version(row.kind, row.model, row.base_url, row.template)
    ]
    if blocked:
        raise RuntimeError(
            f"{len(blocked)} AI provider(s) use a template the previous version cannot serve. "
            "Use the ready-made template again (or delete the provider) before downgrading."
        )
    op.drop_column("baboon_ai_providers", "template")
