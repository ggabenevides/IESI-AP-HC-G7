# Tasks

## 1. Helpers puros e códigos de retorno

- [x] 1.1 Adicionar `"IHQ_INTERROMPIDA": ("ERRO", "IHQ rejeitada/interrompida")`, `"RETORNO_ERRO_PROCESSAMENTO": ("ERRO", "Retorno por erro (Processamento)")` e `"EXAME_REJEITADO": ("ERRO", "Exame rejeitado")` em `RETORNOS` de `src/helpers/caso_etapa_helper.py`, e definir as listas provisórias `MOTIVOS_NC_PROCESSAMENTO` em `src/helpers/processamento_helper.py` e `MOTIVOS_NC_IHQ` em `src/helpers/ihq_helper.py`; verificar com testes unitários em `tests/test_processamento_nonconformity.py` e `tests/test_ihq_nonconformity.py`.

## 2. Backend: Processamento Técnico (`PT-0006`)

- [x] 2.1 Adicionar `NaoConformidadeProcessamentoInput` em `src/schemas/processamento.py`, implementar `registrar_nao_conformidade` em `src/controllers/processamento_controller.py` (desfechos `RETORNO_MACROSCOPIA` com nova ocorrência `MACROSCOPIA` `PENDENTE` marcada com selo `"Retorno por erro"` preservando rascunho/histórico, e `REJEITAR_EXAME` retirando o caso da fila ativa sem cancelamento administrativo formal, com `ap_nao_conformidades`, histórico e auditoria `NEGOCIO_CLINICO` atômica) e expor `POST /api/ap/processamento/nao-conformidades` (`processamento:registrar`) em `src/routers/processamento.py`; verificar em `tests/test_processamento_nonconformity.py` (ambos os desfechos, `OUTROS` sem justificativa 422, pós-conclusão 409, RBAC 403, rollback em falha de auditoria e preservação de `casos:cancelar` 403).

## 3. Backend: Imuno-histoquímica (`IHQ-0007`)

- [x] 3.1 Estender `IhqProviderInterface` / `IhqSqliteProvider` com `registrar_impedimento_exame` (gravando `status = "CANCELADA"` e metadados `impedimento` no `payload` de `ap_exames_ihq`), adicionar `NaoConformidadeIhqInput` em `src/schemas/ihq.py`, implementar `registrar_nao_conformidade` em `src/controllers/ihq_controller.py` (gravando `ap_nao_conformidades`, encerrando rodadas abertas, dispensando a ocorrência `IHQ` vinculada por `codigo_interno_ihq` com `IHQ_INTERROMPIDA`, preservando integralmente `ApCaso.status` e auditando atomicamente em `NEGOCIO_CLINICO`) e expor `POST /api/ap/ihq/nao-conformidades` (`ihq:registrar`) em `src/routers/ihq.py`; verificar em `tests/test_ihq_nonconformity.py` (isolamento do HP, encerramento de rodadas e ocorrência, `OUTROS` sem justificativa 422, exame já encerrado 409, RBAC 403 e rollback em falha de auditoria).

## 4. Frontend: componente compartilhado, bancadas, detalhe e serviços HTTP/mock

- [x] 4.1 Mover e generalizar `frontend/src/components/ap/macroscopia/NaoConformidadeBancada.vue` para `frontend/src/components/ap/bancada/NaoConformidadeBancada.vue` parametrizado por etapa (`MACROSCOPIA`, `PROCESSAMENTO`, `IHQ`), lista de motivos e desfechos, adotando os rótulos "Rejeitar exame / Registrar não conformidade" e mantendo o campo aberto "Justificativa" sempre visível, e atualizar o import em `frontend/src/views/ap/MacroscopiaCaso.vue` preservando o comportamento da Macroscopia; verificar com `npx vue-tsc --noEmit` em `frontend/`.
- [x] 4.2 Atualizar constantes, tipos, stores e serviços HTTP/mock (`frontend/src/constants/ap.ts`, `frontend/src/types/ap.ts`, `frontend/src/services/ap/types.ts`, `frontend/src/services/ap/http.ts`, `frontend/src/services/ap/mock/processamentoServiceMock.ts`, `frontend/src/services/ap/mock/ihqServiceMock.ts`, `frontend/src/stores/processamento.ts` e `frontend/src/stores/ihq.ts`) para suportar `registrarNaoConformidade` no Processamento e na IHQ e os rótulos dos motivos provisórios; verificar com `npx vue-tsc --noEmit` em `frontend/`.
- [x] 4.3 Integrar `components/ap/bancada/NaoConformidadeBancada.vue` em `frontend/src/views/ap/ProcessamentoCaso.vue` e `frontend/src/views/ap/IhqCaso.vue` e exibir o impedimento/rejeição da IHQ na aba `#ihq` de `frontend/src/views/ap/DetalheCaso.vue` (e em `IhqCaso.vue` modo leitura); verificar com `npx vue-tsc --noEmit` e `npm run build` em `frontend/`.

## 5. Verificação integrada e conformidade

- [x] 5.1 Executar a suíte completa de testes backend (`uv run pytest`, incluindo `tests/test_processamento_nonconformity.py`, `tests/test_ihq_nonconformity.py` e regressão completa da Macroscopia), `npx vue-tsc --noEmit` e `npm run build` em `frontend/`, e `python audit_framework.py .` (11/11 — 100%).

## Workflow follow-up

- Arquivar `add-bench-rejection-nonconformity` após a revisão e após o arquivamento dos changes `add-technical-processing`, `add-ihq-execution` e `add-macroscopy-return-flow`.
