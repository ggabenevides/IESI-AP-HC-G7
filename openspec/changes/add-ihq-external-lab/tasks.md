# Tasks

## 1. Regras puras, validação de PDF e contratos de provider

- [x] 1.1 Revisar `src/helpers/ihq_helper.py` para garantir cobertura completa da precedência de `derivar_status_exame` (`AGUARDANDO_EXTERNO`, `EM_EXECUCAO_INTERNA`, `SOLICITADA`, `RESULTADO_RECEBIDO`, `RETORNADA_MICROSCOPIA`) e adicionar validação pura de PDF (extensão `.pdf`, MIME `application/pdf`, assinatura `%PDF-`, tamanho `1..AP_MAX_PDF_BYTES`), verificando com testes unitários iniciais em `tests/test_ihq_external_lab.py`.
- [x] 1.2 Estender `src/providers/interfaces/ihq_provider_interface.py` e `src/providers/implementations/ihq_sqlite_provider.py` com: (a) criação de rodada externa (`via_execucao="EXTERNA"`, `status="AGUARDANDO_RESULTADO"`, `laboratorio_externo_id` opcional, anticorpos `EXTERNO`/`PENDENTE`), (b) conclusão de rodada externa (marcando anticorpos ativos como `EXECUTADO` e gravando `recebida_em`/`concluida_em`) e (c) carregamento em lote dos documentos ativos (`ap_documentos`, sem `storageKey`) em `listar_rodadas_por_exames`, verificando ausência de N+1 e integridade dos dados em `tests/test_ihq_external_lab.py`.

## 2. Backend: envio externo, retorno com PDF e rollback atômico

- [x] 2.1 Adicionar schema `CriarRodadaExternaIhqInput` em `src/schemas/ihq.py` (com `enviadaEm` obrigatória e `laboratorioExternoId` opcional), injetar `DocumentoProviderInterface` em `IhqController` e implementar `criar_rodada_externa` e `POST /api/ap/ihq/rodadas/externa` (`ihq:registrar`), respeitando `IHQ-D07` (422 se rodada aberta), preservando `ApCaso.status` e gravando histórico/auditoria `NEGOCIO_CLINICO`; verificar em `tests/test_ihq_external_lab.py` (envio sem laboratório, 422 com rodada aberta e validação de blocos/anticorpos/data).
- [x] 2.2 Implementar `registrar_retorno_externo` em `src/controllers/ihq_controller.py` e `POST /api/ap/ihq/rodadas/retorno-externo` (`multipart/form-data`, `ihq:registrar`) em `src/routers/ihq.py`, salvando o PDF em `AP_DOCUMENTS_DIR` com nome opaco UUID, gravando `hash_sha256`/`tamanho_bytes` em `ap_documentos` (`RESULTADO_IHQ_EXTERNA`), removendo o arquivo físico no rollback em caso de falha de banco/auditoria, concluindo a rodada e atualizando o exame para `RESULTADO_RECEBIDO`; verificar em `tests/test_ihq_external_lab.py` (422 de PDF inválido/grande, 409/422 em rodada inválida, rollback físico sem arquivo órfão, `Cache-Control: no-store`, 403 para Recepção/Arquivo e fluxo ponta a ponta de conclusão de `IH-0002/26`).
- [x] 2.3 Documentar `AP_DOCUMENTS_DIR` e `AP_MAX_PDF_BYTES` em `docs/SECRETS_E_CONFIGURACOES.md` e atualizar `docs/desenvolvimento/ihq/DECISOES.md` encerrando `IHQ-D06` e registrando a decisão oficial de 21/12 (independência do HP e fluxo externo enxuto sem distinção de laboratórios); verificar consistência com `src/config.py` e `.env.example`.

## 3. Frontend: bancada, fila, detalhe do caso e serviços HTTP/mock

- [x] 3.1 Atualizar tipos e serviços (`frontend/src/types/ap.ts`, `frontend/src/services/ap/types.ts`, `frontend/src/services/ap/http.ts`, `frontend/src/services/ap/mock/ihqServiceMock.ts` e `frontend/src/stores/ihq.ts`) para incluir `documentos` em `RodadaIhqResumo`, `criarRodadaExterna`, `registrarRetornoExterno` (`FormData`) e download autenticado via `api.get('/api/ap/documentos/{id}/download', { responseType: 'blob' })`; verificar compilação estrita com `npx vue-tsc --noEmit` em `frontend/`.
- [x] 3.2 Atualizar `frontend/src/views/ap/IhqCaso.vue` para permitir escolher "Execução interna" ou "Envio para laboratório externo" na criação de rodada (sem dropdown obrigatório de laboratório), exibir o formulário "Registrar retorno externo (PDF)" em rodadas externas `AGUARDANDO_RESULTADO` com aviso explícito de não substituição do AGHU e disponibilizar botão autenticado para abrir/baixar o PDF anexado; verificar com `npx vue-tsc --noEmit` e revisão do fluxo da bancada para `IH-0002/26`.
- [x] 3.3 Atualizar `frontend/src/views/ap/IhqFila.vue` (exibição de `AGUARDANDO_EXTERNO` e `RESULTADO_RECEBIDO` sem depender de nome de laboratório) e `frontend/src/views/ap/DetalheCaso.vue` (exibição dos documentos PDF por rodada na aba `#ihq` com botão autenticado condicionado a `documentos:consultar`); verificar com `npx vue-tsc --noEmit` e `npm run build` em `frontend/`.

## 4. Verificação integrada e conformidade

- [x] 4.1 Executar a suíte completa de testes backend (`uv run pytest`), verificação de tipos e build do frontend (`npx vue-tsc --noEmit` e `npm run build` em `frontend/`) e auditoria arquitetural (`python audit_framework.py .`), confirmando 100% de conformidade (11/11) e todos os testes passando.

## Workflow follow-up

- Arquivar `add-ihq-external-lab` após a revisão e após o arquivamento de `add-ihq-execution` (que introduz `ihq-execution` e `clinical-documents`).
