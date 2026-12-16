# Tasks

## 1. Configuração

- [x] 1.1 Aceitar `csv` em `AP_REQUEST_FIXTURE` e adicionar `SOLICITACAO_CSV_PATH`, `AP_CSV_SEED_LIMITE` (≥ 1, padrão 200) e `AP_CSV_SEED_DATA_INICIO` (opcional, `AAAA-MM-DD`) em `src/config.py`, com validação em `validate_config`.

## 2. Backend

- [x] 2.1 Converter erros de leitura/parse do CSV em `RuntimeError` com mensagem clara no `SolicitacaoCsvProvider`.
- [x] 2.2 Criar `agrupar_para_recepcao()` em `solicitacao_controller.py`, agrupando os itens já mapeados por `<codigo>:<tipo>` no formato do frontend.
- [x] 2.3 No lifespan, com `csv`, selecionar via `listar_solicitacoes` (limite e data inicial), agrupar e chamar `seed_solicitacoes`; falhar o startup se o arquivo não existir ou não puder ser lido; logar só caminho e contagens.

## 3. Testes

- [x] 3.1 Seed via CSV fictício: grupos por tipo, amostras agrupadas, siglas fora do mapa descartadas.
- [x] 3.2 Idempotência: reinício não duplica nem desfaz recebimento.
- [x] 3.3 Limite e data inicial respeitados.
- [x] 3.4 Arquivo ausente e ilegível falham o startup com mensagem clara.
- [x] 3.5 `demo` e `minimal` continuam semeando o mesmo conjunto; `validate_config` aceita os valores válidos e recusa os inválidos.

## 4. Documentação e verificação

- [x] 4.1 Atualizar `.env.example`, `docs/SECRETS_E_CONFIGURACOES.md`, `docs/SETUP.md` e uma linha no README da microscopia (incluindo o aviso sobre apagar `data/app.db` ao trocar de fixture).
- [x] 4.2 Rodar `uv run pytest`, `uv run python audit_framework.py .` (11/11) e `npx vue-tsc --noEmit` no frontend.
