# Tasks

## 1. Backend

- [x] 1.1 `marcar_cassete` no `ProcessamentoProviderInterface` e no provider SQLite, mesclando chaves no payload bruto do cassete.
- [x] 1.2 `ProcessamentoController`:
  - `_situacao_cassetes`, com conferência implícita;
  - `conferir_cassetes`, `desfazer_conferencia` e `avisar_falta`;
  - `registrar_chegada` conferindo o cassete lido;
  - restrição em `gerar_sugeridas`, `criar_lamina` e `concluir`;
  - `obter_bancada` expondo `conferencia` e `falta`.
- [x] 1.3 Schemas `ConferirCassetesInput` e `AvisarFaltaCasseteInput`; rotas `POST`/`DELETE /conferencias` e `POST /conferencias/falta`.
- [x] 1.4 Testes em `tests/test_processamento_conferencia.py`:
  - leitura, lista e todos;
  - falta e recebimento posterior;
  - desfazer;
  - RBAC;
  - retorno à Macroscopia;
  - conferência implícita.
  Os testes de fluxo existentes passam a conferir antes de gerar lâminas.

## 2. Frontend

- [x] 2.1 Tipos (`CasseteProcessamento`, `ConferenciaCassete`, `FaltaCassete`), contrato do serviço, HTTP, mock com as mesmas regras e store.
- [x] 2.2 `ProcessamentoCaso.vue`:
  - cassetes agrupados por amostra, com estado;
  - leitura do código, "Conferir todos", "Conferir" e "Desfazer conferência";
  - modal "Avisar falta à Macroscopia";
  - lâminas só em cassete conferido.

## 3. Verificação

- [x] 3.1 `uv run pytest`, `python audit_framework.py .` (11/11), `npx vue-tsc --noEmit`, `npm run build` e percurso da bancada no navegador (desktop e mobile).

## Workflow follow-up

- Arquivar depois de `add-technical-processing` e `evolve-technical-processing-hp`.
