## Why

Com o frontend em `VITE_AP_SERVICE_MODE=api`, a Recepção lê as solicitações de `ap_solicitacoes` (APP_DB), que no startup só é semeada pela fixture fictícia (`AP_REQUEST_FIXTURE=demo|minimal`). O CSV exportado do AGHU (`SOLICITACAO_CSV_PATH`) só alimenta `GET /api/solicitacoes`, então não dá para exercitar a Recepção em modo API com a carga do CSV, como o modo mock do frontend já faz.

## What Changes

- `AP_REQUEST_FIXTURE` passa a aceitar `csv` (`demo` continua o padrão). Continua restrito a desenvolvimento/testes, pois depende de `AP_REQUEST_PROVIDER=mock`.
- No startup, com `csv`, o backend lê o arquivo de `SOLICITACAO_CSV_PATH` pelo `SolicitacaoCsvProvider`, seleciona as solicitações pelo `listar_solicitacoes` do `solicitacao_controller` (mesmo mapeamento, filtro por data, ordem por mais recente e limite por solicitação distinta) e agrupa os itens por `<codigoSolicitacao>:<tipoExame>`, no mesmo formato do agrupamento do frontend, antes de chamar `seed_solicitacoes`.
- Novas variáveis validadas em `src/config.py`:
  - `AP_CSV_SEED_LIMITE` (inteiro ≥ 1, padrão `200`, igual ao frontend): número máximo de solicitações distintas semeadas.
  - `AP_CSV_SEED_DATA_INICIO` (opcional, `AAAA-MM-DD`): só semeia solicitações a partir dessa data.
- O seed é idempotente: reiniciar o backend não duplica grupos nem sobrescreve o estado local de grupos já existentes.
- Se o arquivo não existir ou não puder ser lido, o startup falha com mensagem clara, sem cair para a fixture fictícia.
- `SolicitacaoCsvProvider` converte erros de leitura/parse em `RuntimeError` com mensagem clara (também melhora o 503 de `/api/solicitacoes`).

Fora desta mudança: o modo mock do frontend (`cargaSolicitacoes.ts`), qualquer conexão real com o AGHU e limpeza automática do APP_DB ao trocar de fixture.

## Capabilities

### Modified Capabilities
- `reception-api`: o provedor de solicitações de desenvolvimento passa a poder ser semeado a partir do CSV do AGHU, com limite e data inicial configuráveis.

## Impact

- `src/config.py`: `csv` em `AP_REQUEST_FIXTURE`; `SOLICITACAO_CSV_PATH`, `AP_CSV_SEED_LIMITE` e `AP_CSV_SEED_DATA_INICIO`.
- `src/controllers/solicitacao_controller.py`: `agrupar_para_recepcao()`.
- `src/providers/implementations/solicitacao_csv_provider.py`: erros de leitura como `RuntimeError`.
- `src/main.py`: ramo `csv` no lifespan.
- `tests/test_reception_csv_seed.py` (novo), usando apenas `tests/fixtures/solicitacoes_teste.csv`.
- `.env.example`, `docs/SECRETS_E_CONFIGURACOES.md`, `docs/SETUP.md`, `docs/desenvolvimento/microscopia/README.md`.
