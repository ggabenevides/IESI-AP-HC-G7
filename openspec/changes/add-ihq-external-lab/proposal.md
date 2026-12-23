# Proposal

## Why

Na decisão oficial do HC-UFPE em 21/12 (alinhada a `CARE-RF016` / `UC019`), confirmou-se que a rodada de Imuno-histoquímica (IHQ) é o único fluxo terceirizado previsto no sistema e que o Sistema AP **não** deve fazer distinção entre laboratórios externos (parceria com Fleury interrompida). O controle operacional necessário é enxuto: sinalizar na bancada que uma rodada foi enviada para laboratório externo e, no retorno, anexar o PDF do resultado externo para dar baixa e concluir a rodada.

Atualmente, a fundação de IHQ (`add-ihq-execution`) cobre apenas rodadas internas e deixa o caso de demonstração `IH-0002/26` intencionalmente bloqueado em `AGUARDANDO_RESULTADO` (decisão `IHQ-D06`), impedindo a conclusão técnica de exames com rodada externa e a consulta autenticada do PDF do resultado na bancada e no detalhe do caso.

## What Changes

- **Regra de precedência de status (`src/helpers/ihq_helper.py`):**
  - Garantir cobertura completa e testes de borda para a derivação de `ap_exames_ihq.status`:
    - rodada externa `AGUARDANDO_RESULTADO` → `AGUARDANDO_EXTERNO`;
    - rodada `EM_EXECUCAO` ou `PLANEJADA` com chegada registrada → `EM_EXECUCAO_INTERNA`;
    - rodada `PLANEJADA` sem chegada registrada → `SOLICITADA`;
    - rodada externa `CONCLUIDA` com PDF recebido e exame ainda aberto → `RESULTADO_RECEBIDO`;
    - após conclusão técnica → `RETORNADA_MICROSCOPIA`.
  - Manter `ApCaso.status` inalterado em todas as operações de envio e retorno externo (independência do HP confirmada em 21/12).
- **Envio de rodada para laboratório externo (`POST /api/ap/ihq/rodadas/externa`, protegido por `ihq:registrar`):**
  - Respeitar a regra de rodadas sequenciais (`IHQ-D07`): responder HTTP `422` se já existir rodada aberta (`PLANEJADA`, `EM_EXECUCAO` ou `AGUARDANDO_RESULTADO`).
  - Exigir ao menos um bloco ativo válido do caso de origem (`BLOCO`/`CELL_BLOCK`), ao menos um anticorpo ativo do catálogo (gravando `disponibilidade_verificada = "EXTERNO"` e `status = "PENDENTE"`) e data/hora `enviadaEm` válida.
  - Tornar `laboratorioExternoId` **opcional** (pode ser nulo, sem exigir seleção de laboratório).
  - Criar `ApRodadaIhq(via_execucao="EXTERNA", status="AGUARDANDO_RESULTADO")`, sincronizar `ap_exames_ihq.status` (`AGUARDANDO_EXTERNO`) e anticorpos resumidos, gravar evento no histórico (`IHQ_RODADA_EXTERNA_ENVIADA`) e auditoria atômica (`NEGOCIO_CLINICO`).
- **Retorno externo com anexo PDF (`POST /api/ap/ihq/rodadas/retorno-externo`, `multipart/form-data`, protegido por `ihq:registrar`):**
  - Receber `codigoInternoIhq`, `rodadaId`, `recebidaEm`, `observacao` (opcional) e `arquivo` (`UploadFile`).
  - Validar que o exame está editável e que a rodada pertence ao exame, possui `via_execucao = "EXTERNA"` e está em `AGUARDANDO_RESULTADO` (respondendo `409`/`422` caso contrário).
  - Validar rigorosamente o PDF: extensão `.pdf`, tipo MIME `application/pdf`, assinatura binária inicial `%PDF-` e tamanho `<= settings.AP_MAX_PDF_BYTES` (respondendo `422` caso contrário).
  - Persistir o binário em `settings.AP_DOCUMENTS_DIR` com nome opaco (UUID, sem dados pessoais), calcular `hash_sha256` e `tamanho_bytes`, e registrar metadados em `ap_documentos` (`tipo_documento = "RESULTADO_IHQ_EXTERNA"`, vinculado a `caso_numero` e `rodada_ihq_id`).
  - Em caso de falha de banco ou auditoria, executar rollback da transação e remover o arquivo físico gravado em disco (sem lixo órfão).
  - Marcar anticorpos ativos da rodada como `EXECUTADO`, concluir a rodada (`status = "CONCLUIDA"`, `recebida_em`, `concluida_em`), recalcular `ap_exames_ihq.status` (`RESULTADO_RECEBIDO`) e gravar histórico (`IHQ_RETORNO_EXTERNO_REGISTRADO`) + auditoria atômica (`NEGOCIO_CLINICO`).
- **Exposição de documentos por rodada e download seguro:**
  - Expor a lista de documentos ativos anexados em cada rodada em `GET /api/ap/ihq/bancada` e no detalhe do caso (`GET /api/ap/casos/{numero}`, aba `#ihq` de `DetalheCaso.vue`), sem expor `storageKey`.
  - Manter o download autenticado em `GET /api/ap/documentos/{id}/download` com `Cache-Control: no-store, no-cache, must-revalidate, max-age=0` e `Pragma: no-cache`, restrito a perfis com `documentos:consultar` (`403` para Recepção e Arquivo).
- **Frontend (`IhqCaso.vue`, `IhqFila.vue`, `DetalheCaso.vue` + serviços HTTP/mock):**
  - Na criação de rodada em `IhqCaso.vue`, permitir escolher entre **"Execução interna"** e **"Envio para laboratório externo"** (com data de envio e sem dropdown obrigatório de laboratório).
  - Em rodadas externas `AGUARDANDO_RESULTADO`, exibir formulário **"Registrar retorno externo (PDF)"** com data de recebimento, upload `.pdf`, observação opcional e aviso explícito de que o anexo no Sistema AP não substitui o anexo oficial no AGHU.
  - Exibir ação autenticada para abrir/baixar o PDF (`api.get('/api/ap/documentos/{id}/download', { responseType: 'blob' })`) na bancada (`IhqCaso.vue`) e na aba `#ihq` de `DetalheCaso.vue` (condicionada a `documentos:consultar`), liberando a conclusão técnica da IHQ (incluindo o caso demo `IH-0002/26`).
  - Ajustar `IhqFila.vue` para exibir `AGUARDANDO_EXTERNO` e `RESULTADO_RECEBIDO` de forma clara mesmo quando `laboratorioExterno` for nulo.
- **Documentação e testes:**
  - Documentar `AP_DOCUMENTS_DIR` e `AP_MAX_PDF_BYTES` em `docs/SECRETS_E_CONFIGURACOES.md`.
  - Atualizar `docs/desenvolvimento/ihq/DECISOES.md` (encerramento de `IHQ-D06` e registro da confirmação da independência do HP e do fluxo externo enxuto em 21/12).
  - Criar suíte `tests/test_ihq_external_lab.py` cobrindo envio externo sem laboratório, validações `422` de PDF, rollback físico em falha de auditoria/banco, cabeçalho `Cache-Control: no-store`, `403` para Recepção e Arquivo, e conclusão ponta a ponta de `IH-0002/26`.
- **Fora de escopo:**
  - CRUD administrativo de laboratórios externos (explicitamente descartado pelo HC em 21/12; `ap_laboratorios_externos` permanece apenas para integridade histórica).
  - Integração automática de upload de PDF para o AGHU.
  - Laudo diagnóstico da IHQ (`add-ihq-report`), ampliação a partir da Microscopia (`add-ihq-microscopy-request`) e remoção/substituição de PDF já anexado em rodada concluída.

## Capabilities

### New Capabilities

<!-- Nenhuma nova capability: estende as capabilities existentes de IHQ, documentos clínicos e detalhe do caso. -->

### Modified Capabilities

- `ihq-execution`: Envio de rodada externa sem laboratório obrigatório, registro de retorno externo com anexo PDF, conclusão da rodada externa e precedência completa de status do exame IHQ.
- `clinical-documents`: Upload e persistência segura de PDF de resultado externo em `AP_DOCUMENTS_DIR` com nome opaco (UUID), validação rigorosa (`%PDF-`, MIME, extensão, limite `AP_MAX_PDF_BYTES`), integridade `hash_sha256`, limpeza física em rollback e exposição de metadados por rodada.
- `case-detail`: Exibição dos documentos PDF anexados às rodadas na aba `#ihq` do detalhe do caso, com abertura/download autenticado condicionado a `documentos:consultar`.

## Dependencies

- As capabilities `ihq-execution` e `clinical-documents` ainda não foram arquivadas em `openspec/specs/` (são introduzidas pelo change ativo `add-ihq-execution`). Este change acrescenta requisitos a essas capabilities e deve ser arquivado após `add-ihq-execution`.

## Impact

- **Backend (novos arquivos):** `tests/test_ihq_external_lab.py`.
- **Backend (modificações):** `src/helpers/ihq_helper.py`, `src/schemas/ihq.py`, `src/providers/interfaces/ihq_provider_interface.py`, `src/providers/implementations/ihq_sqlite_provider.py`, `src/controllers/ihq_controller.py`, `src/routers/ihq.py`.
- **Frontend (modificações):** `frontend/src/types/ap.ts`, `frontend/src/services/ap/types.ts`, `frontend/src/services/ap/http.ts`, `frontend/src/services/ap/mock/ihqServiceMock.ts`, `frontend/src/stores/ihq.ts`, `frontend/src/views/ap/IhqCaso.vue`, `frontend/src/views/ap/IhqFila.vue`, `frontend/src/views/ap/DetalheCaso.vue`.
- **Documentação:** `docs/SECRETS_E_CONFIGURACOES.md`, `docs/desenvolvimento/ihq/DECISOES.md`.
- **Migrações Alembic:** nenhuma migração nova é necessária (`ap_rodadas_ihq.laboratorio_externo_id` já é nullable e `ap_documentos` já existe desde `c7d9e2f4a810`).
