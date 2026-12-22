## ADDED Requirements

### Requirement: Validação rigorosa e armazenamento opaco de PDF externo
O upload de resultado externo SHALL validar extensão `.pdf`, MIME `application/pdf`, assinatura inicial `%PDF-` e tamanho `<= AP_MAX_PDF_BYTES` (422 caso contrário). O arquivo SHALL ser salvo em `AP_DOCUMENTS_DIR` com nome opaco UUID (sem dados pessoais), gravando `hash_sha256`, `tamanho_bytes` e `tipo_documento = "RESULTADO_IHQ_EXTERNA"` em `ap_documentos` (`caso_numero`, `rodada_ihq_id`). Em falha de banco ou auditoria, o arquivo físico SHALL ser removido no rollback.

#### Scenario: Rejeição de arquivo inválido no upload (422)
- **WHEN** o usuário envia um arquivo com extensão diferente de `.pdf`, MIME diferente de `application/pdf`, conteúdo binário que não inicia com `%PDF-` ou tamanho superior a `AP_MAX_PDF_BYTES`
- **THEN** o servidor responde 422 descrevendo o motivo da rejeição
- **AND** nenhum arquivo é gravado em `AP_DOCUMENTS_DIR` e nenhum registro é inserido em `ap_documentos`

#### Scenario: Rollback físico em falha de banco ou auditoria
- **WHEN** o PDF é gravado em `AP_DOCUMENTS_DIR`, mas ocorre erro ao gravar a transação ou o registro de auditoria
- **THEN** a transação no banco é revertida
- **AND** o arquivo físico recém-gravado é removido de `AP_DOCUMENTS_DIR`

#### Scenario: Nome opaco sem dados pessoais e integridade SHA-256
- **WHEN** um PDF válido é salvo no retorno externo de uma rodada
- **THEN** a `storage_key` utiliza identificador opaco UUID dentro de `AP_DOCUMENTS_DIR`, sem dados pessoais do paciente
- **AND** `ap_documentos` registra `tipo_documento = "RESULTADO_IHQ_EXTERNA"`, `hash_sha256` compatível com o conteúdo binário e `tamanho_bytes` exato

### Requirement: Exposição de metadados por rodada e download controlado
`GET /api/ap/ihq/bancada` e o detalhe do caso SHALL expor em cada rodada os documentos ativos anexados (sem `storageKey`). O download em `GET /api/ap/documentos/{id}/download` SHALL exigir `documentos:consultar` (403 para Recepção e Arquivo) e responder com `Cache-Control: no-store, no-cache, must-revalidate, max-age=0` e `Pragma: no-cache`.

#### Scenario: Download autorizado com `Cache-Control: no-store`
- **WHEN** um usuário com `documentos:consultar` (`ihq`, `residente`, `patologista` ou `admin`) solicita `GET /api/ap/documentos/{id}/download` de um resultado externo anexado
- **THEN** o servidor responde 200 com `Content-Type: application/pdf`, conteúdo íntegro do PDF e cabeçalho `Cache-Control` contendo `no-store`

#### Scenario: Bloqueio de download para Recepção e Arquivo
- **WHEN** um usuário com perfil `RECEPCIONISTA` ou `TECNICO_ARQUIVO` solicita `GET /api/ap/documentos/{id}/download`
- **THEN** o servidor responde 403
