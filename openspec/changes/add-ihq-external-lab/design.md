# Design

## Context

Veja [proposal.md](proposal.md) para a motivação de negócio (`CARE-RF016` / `UC019` e decisão oficial do HC-UFPE de 21/12).

No estado atual do repositório (após `add-ihq-execution` e `add-ihq-catalogs-management`):
- `ap_rodadas_ihq` já possui `via_execucao`, `laboratorio_externo_id` (nullable), `enviada_em`, `recebida_em`, `concluida_em`, `status` e `blocos_selecionados`.
- `ap_documentos` (`src/models/ap_documento.py`), `DocumentoSqliteProvider` e `src/routers/documentos.py` (`GET /api/ap/documentos`, `GET /api/ap/documentos/{id}`, `GET /api/ap/documentos/{id}/download`) já existem, com `Cache-Control: no-store` e proteção por `Permissao.DOCUMENTOS_CONSULTAR` (concedida a `TECNICO_IHQ`, `MEDICO_RESIDENTE`, `PATOLOGISTA_PRECEPTOR` e `COORDENACAO_ADMINISTRADOR`; negada a `RECEPCIONISTA` e `TECNICO_ARQUIVO`).
- `src/config.py` já expõe `settings.AP_DOCUMENTS_DIR` (padrão `data/documentos`) e `settings.AP_MAX_PDF_BYTES` (padrão `10485760`), validado como positivo em `validate_config()`.
- `src/helpers/ihq_helper.py` já implementa `derivar_status_exame(...)`, mas ainda não há endpoints de criação de rodada externa nem de registro de retorno externo com upload de PDF, e `IhqSqliteProvider.listar_rodadas_por_exames` ainda não agrega os documentos anexados por rodada.
- Na carga demo, `IH-0002/26` (vinculado a `HP-0006/26`) possui Rodada 1 externa em `AGUARDANDO_RESULTADO`, bloqueada para conclusão técnica (`IHQ-D06`).

## Goals / Non-Goals

**Goals:**
- Implementar o ciclo completo de rodada externa de IHQ (envio sem laboratório obrigatório + retorno com PDF validado + conclusão da rodada + liberação da conclusão técnica) preservando `ApCaso.status` e a arquitetura em camadas (`Router → Controller → Provider → Resource`).
- Garantir atomicidade entre disco (`AP_DOCUMENTS_DIR`), banco (`ap_documentos`, `ap_rodadas_ihq`, `ap_rodadas_ihq_anticorpos`, `ap_exames_ihq`, `ap_historico_caso`) e auditoria (`audit_logs`), sem deixar arquivos órfãos em falhas.
- Expor os documentos por rodada em `GET /api/ap/ihq/bancada` e no detalhe do caso (`DetalheCaso.vue`, aba `#ihq`) sem queries N+1 e sem expor `storageKey`.
- Entregar UX enxuta em `IhqCaso.vue`, `IhqFila.vue` e `DetalheCaso.vue`, incluindo suporte no modo mock (`VITE_AP_SERVICE_MODE=mock`).

**Non-Goals:**
- Nova migração Alembic: todas as colunas necessárias (`ap_rodadas_ihq.laboratorio_externo_id` nullable, `enviada_em`, `recebida_em`, `ap_documentos.*`) já existem desde `c7d9e2f4a810`.
- CRUD ou seleção obrigatória de laboratórios externos (descartado pelo HC em 21/12; `ap_laboratorios_externos` permanece apenas para integridade histórica de rodadas já gravadas).
- Upload automático do PDF para o AGHU ou substituição/remoção de PDF após conclusão da rodada.

## Decisions

### 1. Endpoint dedicado para envio externo (`POST /api/ap/ihq/rodadas/externa`)
- **Decisão:** Criar `POST /api/ap/ihq/rodadas/externa` (status `201`, protegido por `Permissao.IHQ_REGISTRAR`) com schema `CriarRodadaExternaIhqInput` (`codigoInternoIhq`, `blocosSelecionados`, `anticorpoIds`, `enviadaEm`, `laboratorioExternoId: int | None = None`, `observacao: str | None = None`).
- **Racional:** Mantém `POST /api/ap/ihq/rodadas` (rodada interna) retrocompatível sem quebrar testes e contratos existentes, enquanto isola a validação obrigatória de `enviadaEm` e a gravação de `via_execucao = "EXTERNA"`, `status = "AGUARDANDO_RESULTADO"` e anticorpos com `disponibilidade_verificada = "EXTERNO"` e `status = "PENDENTE"`.
- **Alternativa considerada:** Sobrecarregar `POST /api/ap/ihq/rodadas` com `viaExecucao`. Descartada para evitar campos condicionalmente obrigatórios no mesmo schema Pydantic e manter auditoria/documentação Swagger explícita por operação.
- **Validação de `laboratorioExternoId`:** Quando nulo/omitido, grava `None`. Se eventualmente informado por cliente legado, valida que existe em `ap_laboratorios_externos` (422 se inexistente), sem exigir seleção na UI.
- **Validação de `enviadaEm`:** Aceita data ISO (`YYYY-MM-DD`) ou data/hora ISO-8601 válida; rejeita vazia ou malformada com HTTP `422`.

### 2. Retorno externo via `multipart/form-data` (`POST /api/ap/ihq/rodadas/retorno-externo`)
- **Decisão:** Criar `POST /api/ap/ihq/rodadas/retorno-externo` (protegido por `Permissao.IHQ_REGISTRAR`), recebendo campos `Form` (`codigoInternoIhq`, `rodadaId`, `recebidaEm`, `observacao` opcional) e `arquivo: UploadFile = File(...)`.
- **Racional:** `multipart/form-data` evita overhead de base64 em JSON e segue o padrão nativo do FastAPI para upload binário. O código interno (`IH-0002/26`) segue no corpo do formulário (nunca no path, preservando a decisão de códigos com barra).
- **Validação da rodada:**
  - Exame não editável (`SOLICITADA` ou encerrado) ou caso fora da fila → `409`.
  - Rodada inexistente ou de outro exame → `404`.
  - Rodada `INTERNA` ou com status diferente de `AGUARDANDO_RESULTADO` → `409`.
  - `recebidaEm` vazia ou malformada → `422`.
- **Validação rigorosa do PDF (helper puro ou método dedicado antes da escrita):**
  1. Nome do arquivo presente e extensão (case-insensitive) igual a `.pdf`;
  2. `content_type` igual a `application/pdf` (desconsiderando parâmetros como `; charset=...`);
  3. Leitura limitada em memória (`AP_MAX_PDF_BYTES + 1` bytes) para rejeitar arquivos acima de `settings.AP_MAX_PDF_BYTES` sem esgotar memória; arquivo vazio (`0` bytes) também retorna `422`;
  4. Assinatura binária inicial (`conteudo.startswith(b"%PDF-")`) obrigatória; qualquer violação responde `422`.

### 3. Armazenamento opaco em `AP_DOCUMENTS_DIR` e rollback físico atômico
- **Decisão:** Gerar `storage_key = f"{uuid.uuid4().hex}.pdf"` (sem nome de paciente, prontuário ou código de caso no caminho), criar `AP_DOCUMENTS_DIR` se necessário, gravar o binário em disco, calcular `hash_sha256 = hashlib.sha256(conteudo).hexdigest()` e `tamanho_bytes = len(conteudo)`, e executar toda a persistência em banco + `registrar_auditoria` dentro de um bloco `try/except`:
  - `DocumentoProviderInterface.criar(...)` grava em `ap_documentos` (`tipo_documento = "RESULTADO_IHQ_EXTERNA"`, `caso_numero`, `rodada_ihq_id`, `nome_arquivo` sanitizado via `Path(filename).name`, `storage_key`, `mime_type = "application/pdf"`, `tamanho_bytes`, `hash_sha256`, `enviado_por`, `enviado_em`);
  - `IhqProviderInterface.concluir_rodada_externa(...)` marca os anticorpos ativos da rodada como `EXECUTADO` e transita condicionalmente `ApRodadaIhq` de `AGUARDANDO_RESULTADO` → `CONCLUIDA` (`recebida_em`, `concluida_em`, `observacao` opcional);
  - Recalcula `ap_exames_ihq.status` via `derivar_status_exame(..., chegada_registrada=True, rodadas_com_documento_ids=...)` → `RESULTADO_RECEBIDO` e sincroniza resumo;
  - Registra histórico `IHQ_RETORNO_EXTERNO_REGISTRADO` e auditoria `NEGOCIO_CLINICO` (`IHQ_RETORNO_EXTERNO_REGISTRADO`);
  - Em qualquer exceção (incluindo conflito de concorrência, falha de DB ou falha de auditoria), executa `await self.session.rollback()` e remove o arquivo físico recém-gravado (`caminho.unlink(missing_ok=True)`).
- **Racional:** Garante invariante "sem lixo órfão em disco" e "sem documento no banco sem arquivo físico".
- **Injeção de dependência:** Adicionar `DocumentoProviderInterface` em `_Dependencias` de `src/routers/ihq.py` e no construtor de `IhqController` (compartilhando a mesma `AsyncSession`).

### 4. Exposição de documentos por rodada sem N+1
- **Decisão:** Em `IhqSqliteProvider.listar_rodadas_por_exames(...)`, executar uma consulta adicional em lote sobre `ApDocumento` (`WHERE rodada_ihq_id IN (...) AND removido_em IS NULL ORDER BY id ASC`) e anexar `"documentos": [...]` em cada rodada serializada (mesmo formato público de `DocumentoSqliteProvider._payload`, sem `storageKey`).
- **Racional:** Como tanto `IhqController.obter_bancada` quanto `ReceptionSqliteProvider` (detalhe do caso) reutilizam `listar_rodadas_por_exames`, a exposição dos PDFs por rodada na bancada e na aba `#ihq` de `DetalheCaso.vue` ocorre de forma consistente e sem N+1.
- **Segurança no download:** O frontend baixa via `api.get('/api/ap/documentos/' + id + '/download', { responseType: 'blob' })` (que envia o `Authorization: Bearer` pelos interceptadores de `services/api.ts`) e abre/baixa via `URL.createObjectURL(blob)` com revogação posterior. Nunca usa `<a href="/api/ap/documentos/...">` direto (que não enviaria o header `Authorization` nem respeitaria o fluxo SPA). Na aba `#ihq` de `DetalheCaso.vue`, o botão só é renderizado quando `authStore.hasPermission('documentos:consultar')`, e o backend garante `403` para Recepção e Arquivo.

### 5. Regra de precedência em `src/helpers/ihq_helper.py`
- **Decisão:** Revisar `derivar_status_exame` para confirmar que `RESULTADO_RECEBIDO` é retornado sempre que existir rodada externa `CONCLUIDA` com documento ativo (seja por `rodadas_com_documento_ids` ou pela lista `rodada["documentos"]`) e nenhuma rodada aberta, enquanto o exame não foi concluído tecnicamente. Manter `concluir_exame` preservando `ApCaso.status` e verificar que `IH-0002/26` passa por `AGUARDANDO_EXTERNO` → `RESULTADO_RECEBIDO` → `RETORNADA_MICROSCOPIA` sem tocar em `HP-0006/26`.

### 6. Frontend (`IhqCaso.vue`, `IhqFila.vue`, `DetalheCaso.vue` e mock)
- **`IhqCaso.vue`:**
  - Substituir o bloco fixo "Nova rodada interna" por **"Nova rodada"** com seletor de via: `"Execução interna"` (padrão) ou `"Envio para laboratório externo"`. Na via externa, exibir campo de data/hora `enviadaEm` (padrão data/hora atual local) sem dropdown de laboratório, submetendo para `POST /api/ap/ihq/rodadas/externa`.
  - Em rodadas externas com `status === 'AGUARDANDO_RESULTADO'` e `bancada.editavel`, exibir o formulário **"Registrar retorno externo (PDF)"** com data/hora de recebimento (`recebidaEm`), input `<input type="file" accept="application/pdf,.pdf">`, observação opcional e `Alert` informativo explícito: *"Anexar o PDF no Sistema AP não substitui o anexo oficial do resultado no AGHU."*
  - Em rodadas que possuam `documentos.length > 0`, exibir cada PDF anexado com nome, tamanho formatado e botão **"Abrir PDF"** (usando `ihqService.baixarDocumento` / `documentoService`).
- **`IhqFila.vue`:**
  - Garantir que `AGUARDANDO_EXTERNO` exiba `diasAguardandoExterno` mesmo quando `laboratorioExterno` for nulo (já quase pronto; revisar textos para não presumir nome de laboratório) e que `RESULTADO_RECEBIDO` seja claramente destacado e filtrável.
- **`DetalheCaso.vue` (aba `#ihq`):**
  - Listar os documentos anexados em cada rodada com nome e data/tamanho; exibir botão **"Abrir PDF"** apenas quando `authStore.hasPermission('documentos:consultar')`.
- **Serviços HTTP e Mock (`frontend/src/services/ap/`):**
  - Adicionar `criarRodadaExterna`, `registrarRetornoExterno` e `baixarDocumento` (ou serviço `documentoService`) em `types.ts`, `http.ts`, `stores/ihq.ts` e `mock/ihqServiceMock.ts` (no mock, gerar um PDF mínimo em memória `%PDF-1.4...` para download funcional em desenvolvimento).

### 7. Catálogo de eventos e auditoria
- **Histórico (`ap_historico_caso`, `setor = "IHQ"`):**
  - `IHQ_RODADA_EXTERNA_ENVIADA`
  - `IHQ_RETORNO_EXTERNO_REGISTRADO`
- **Auditoria (`audit_logs`, `categoria = "NEGOCIO_CLINICO"`):**
  - `IHQ_RODADA_EXTERNA_ENVIADA` (`recurso = f"rodada_ihq:{rodada_id}"`)
  - `IHQ_RETORNO_EXTERNO_REGISTRADO` (`recurso = f"rodada_ihq:{rodada_id}"`, registrando `dados_anteriores` da rodada/exame e `dados_novos` incluindo metadados do documento sem `storageKey`)

## Risks / Trade-offs

- **[Arquivo órfão em caso de crash abrupto do processo entre gravação em disco e commit do banco]** → Mitigado na aplicação pelo `try/except` com `unlink(missing_ok=True)` no rollback; em produção, nomes UUID em `AP_DOCUMENTS_DIR` sem referência em `ap_documentos` podem ser auditados por rotina operacional de limpeza sem expor dados pessoais.
- **[Dependência de `python-multipart` para `UploadFile`/`Form` no FastAPI]** → Verificar presença em `pyproject.toml`/`requirements.txt` durante a implementação; se ausente, adicionar explicitamente.
- **[Pop-up blocker ao abrir Blob em nova aba no navegador]** → Ao abrir o PDF autenticado, usar `window.open(url, '_blank', 'noopener,noreferrer')` com fallback para download (`<a download>`) caso o navegador bloqueie pop-up, revogando o Object URL após breve intervalo.
- **[Compatibilidade com dados legados da demo (`IH-0002/26`)]** → `IH-0002/26` já possui `laboratorioExternoNome` na Rodada 1 da carga demo; a UI continua exibindo `laboratorioExternoNome` quando existir historicamente, mas nunca exige nem solicita laboratório em novos envios.
