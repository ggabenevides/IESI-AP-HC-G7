# Proposal

## Why

No incremento inicial do Processamento técnico (M10 — `add-technical-processing`, já integrado na `master`), a fila, a chegada, a geração de lâminas sugeridas/avulsas, a remoção lógica e a conclusão básica de casos HP foram entregues, mas a rota de processamento vinda da Macroscopia era apenas exibida em modo leitura e não havia campo para registrar observações técnicas da etapa.

Na rotina real do SAP, o técnico de Processamento precisa confirmar ou ajustar a rota efetivamente executada (`HISTOTECNICO` ou `MANUAL`, pré-preenchida pela Macroscopia) e registrar observações técnicas pertinentes ao preparo das lâminas, mantendo o modelo enxuto sem criar tabela de rascunho versionado para o HP.

## What Changes

- **Backend (`/api/ap/processamento`, número interno sempre no corpo ou na query — nunca na URL):**
  - `GET /api/ap/processamento/bancada?numero=` mantém `macroscopia.rotaProcessamento` (sugerida pela Macroscopia) e passa a retornar a rota confirmada/ajustada e as observações técnicas registradas no Processamento (quando houver).
  - Novo endpoint `PUT /api/ap/processamento/bancada` (protegido por `processamento:registrar`) para salvar/confirmar `rota` (`HISTOTECNICO` | `MANUAL`) e `observacao` (opcional, até 2000 caracteres) enquanto a ocorrência de Processamento estiver editável.
  - Evolução de `POST /api/ap/processamento/conclusao` (protegido por `processamento:concluir`) para aceitar `rota` (pré-preenchida pela Macroscopia ou salva na bancada, obrigatória para concluir — 422 se ausente) e `observacao` opcional (até 2000 caracteres).
  - Persistência enxuta no `payload` do caso (sem tabela nova nem migração Alembic), preservando a imutabilidade após conclusão (HTTP `409` em qualquer tentativa de alteração posterior) e RBAC (`403` para perfis sem `processamento:registrar`).
  - Auditoria explícita (`NEGOCIO_CLINICO` em `audit_logs`) registrando antes/depois quando a rota efetiva diferir da rota sugerida na Macroscopia.
  - Evolução de `registro_etapa_processamento` (`src/helpers/processamento_helper.py`) para gravar a rota efetiva e, quando preenchida, a observação técnica no `RegistroEtapa` exibido na aba **Processamento** de `DetalheCaso.vue`.
- **Frontend (`ProcessamentoCaso.vue`, `DetalheCaso.vue`, serviços HTTP e mock):**
  - Em `ProcessamentoCaso.vue` (modo editável), exibir seletor de rota (`Histotécnico` / `Manual`, pré-preenchido com a rota da Macroscopia ou com o valor salvo na bancada), campo `Observações técnicas`, ação para salvar os dados da bancada e aviso discreto quando a rota selecionada diferir da sugerida na Macroscopia.
  - Em casos já concluídos, exibir a rota efetiva e as observações técnicas registradas em modo somente leitura.
  - Em `DetalheCaso.vue` (aba **Processamento** via `RegistrosEtapa.vue`), exibir a rota efetiva e a observação técnica quando preenchida.
  - Atualizar tipos, store (`stores/processamento.ts`) e serviços HTTP/mock (`services/ap/http.ts`, `services/ap/mock/processamentoServiceMock.ts`).
- **Testes:**
  - Acrescentar testes cobrindo confirmação da rota, alteração de rota em relação à Macroscopia com auditoria antes/depois, exibição da observação técnica no detalhe do caso, bloqueio HTTP `409` pós-conclusão e RBAC `403`.
- **Fora de escopo:**
  - Criação de tabela de rascunho versionado ou migração Alembic para o Processamento HP.
  - Subetapas detalhadas de histotécnica, Citopatológico (`CG`/`CCV`) e retornos técnicos da Microscopia.

## Capabilities

### New Capabilities

<!-- Nenhuma nova capability: estende as capabilities existentes de Processamento técnico e Detalhe do caso. -->

### Modified Capabilities

- `technical-processing`: Confirmação ou ajuste da rota de processamento (`HISTOTECNICO` | `MANUAL`), registro de observações técnicas na bancada (`PUT /api/ap/processamento/bancada`) e na conclusão (`POST /api/ap/processamento/conclusao`), auditoria de alteração de rota e imutabilidade pós-conclusão.
- `case-detail`: Exibição da rota efetiva e das observações técnicas (quando preenchidas) no registro concluído da aba **Processamento**.

## Dependencies

- A capability `technical-processing` ainda não foi arquivada em `openspec/specs/` (introduzida pelo change ativo `add-technical-processing`). Este change acrescenta requisitos a ela (`## ADDED Requirements`) e deve ser arquivado após `add-technical-processing`.

## Impact

- **Backend (modificações):** `src/schemas/processamento.py`, `src/helpers/processamento_helper.py`, `src/controllers/processamento_controller.py`, `src/routers/processamento.py`, `tests/test_processamento_api.py`.
- **Frontend (modificações):** `frontend/src/types/ap.ts`, `frontend/src/services/ap/types.ts`, `frontend/src/services/ap/http.ts`, `frontend/src/services/ap/mock/processamentoServiceMock.ts`, `frontend/src/stores/processamento.ts`, `frontend/src/views/ap/ProcessamentoCaso.vue`.
- **Migrações Alembic:** nenhuma migração necessária (persistência enxuta no `payload` de `ap_casos`, no mesmo padrão do M10).
