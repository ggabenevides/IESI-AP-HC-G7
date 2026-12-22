# Tasks

## 1. Backend: schemas, helper de registro e endpoints de bancada/conclusão

- [x] 1.1 Atualizar `src/schemas/processamento.py` com `SalvarBancadaProcessamentoInput` (`numero_interno`, `rota: Literal["HISTOTECNICO", "MANUAL"]`, `observacao` opcional até 2000 caracteres) e `ConcluirProcessamentoInput` (`numero_interno`, `rota` opcional com fallback da bancada/macroscopia, `observacao` opcional até 2000 caracteres) e evoluir `registro_etapa_processamento` em `src/helpers/processamento_helper.py` para gravar a rota efetiva e, quando preenchida, o campo `"Observações técnicas"` no `RegistroEtapa`; verificar com testes unitários/API em `tests/test_processamento_api.py`.
- [x] 1.2 Implementar `salvar_bancada` e evoluir `obter_bancada` e `concluir` em `src/controllers/processamento_controller.py`, além da rota `PUT /api/ap/processamento/bancada` (`processamento:registrar`) e do body atualizado de `POST /api/ap/processamento/conclusao` (`processamento:concluir`) em `src/routers/processamento.py`, persistindo `processamento` no `payload` do caso sem nova tabela, exigindo rota efetiva (422 se ausente), gravando auditoria antes/depois em `audit_logs` (`NEGOCIO_CLINICO`) quando a rota diferir da Macroscopia e bloqueando mutações pós-conclusão (409); verificar em `tests/test_processamento_api.py` (confirmação da rota, alteração com auditoria antes/depois, observação exibida no detalhe do caso, 409 pós-conclusão e 403 RBAC).

## 2. Frontend: bancada, detalhe do caso e serviços HTTP/mock

- [x] 2.1 Atualizar tipos, store e serviços (`frontend/src/types/ap.ts`, `frontend/src/services/ap/types.ts`, `frontend/src/services/ap/http.ts`, `frontend/src/services/ap/mock/processamentoServiceMock.ts` e `frontend/src/stores/processamento.ts`) para expor `processamento` em `BancadaProcessamento`, `salvarBancada` (`PUT /api/ap/processamento/bancada`) e `concluir` aceitando `rota` e `observacao`; verificar compilação estrita com `npx vue-tsc --noEmit` em `frontend/`.
- [x] 2.2 Atualizar `frontend/src/views/ap/ProcessamentoCaso.vue` para exibir seletor de rota (`Histotécnico` / `Manual`, pré-preenchido pela Macroscopia ou valor salvo), aviso discreto quando a rota diferir da Macroscopia, campo `Observações técnicas`, botão para salvar dados da bancada e visualização somente leitura em casos concluídos, garantindo exibição do registro atualizado na aba Processamento de `DetalheCaso.vue`; verificar com `npx vue-tsc --noEmit` e `npm run build` em `frontend/`.

## 3. Verificação integrada e conformidade

- [x] 3.1 Executar `uv run pytest`, `npx vue-tsc --noEmit` e `npm run build` em `frontend/`, e `python audit_framework.py .`, confirmando todos os testes passando sem regressões e conformidade 11/11 (100%).

## Workflow follow-up

- Arquivar `evolve-technical-processing-hp` após a revisão e após o arquivamento de `add-technical-processing` (que introduz `technical-processing`).
