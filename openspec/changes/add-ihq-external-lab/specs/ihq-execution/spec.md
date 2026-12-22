## ADDED Requirements

### Requirement: Envio de rodada para laboratório externo
`POST /api/ap/ihq/rodadas/externa` (`ihq:registrar`) SHALL respeitar `IHQ-D07` (`422` se houver rodada aberta), validar exame editável, blocos/anticorpos ativos e `enviadaEm` (`400` em falha estrutural; `422` em regra de negócio), com `laboratorioExternoId` opcional. SHALL criar `ApRodadaIhq` (`EXTERNA`, `AGUARDANDO_RESULTADO`), levar o exame a `AGUARDANDO_EXTERNO`, preservar `ApCaso.status` e auditar (`NEGOCIO_CLINICO`).

#### Scenario: Envio externo sem seleção de laboratório
- **WHEN** um técnico de IHQ envia uma rodada externa com bloco ativo, anticorpos ativos e `enviadaEm` válida, omitindo `laboratorioExternoId`
- **THEN** o servidor responde 201 criando a rodada com `viaExecucao = "EXTERNA"`, `laboratorioExternoId = null` e `status = "AGUARDANDO_RESULTADO"`
- **AND** todos os anticorpos da rodada são gravados com `disponibilidadeVerificada = "EXTERNO"` e `status = "PENDENTE"`
- **AND** o exame passa a `AGUARDANDO_EXTERNO`, `ApCaso.status` permanece inalterado e são gravados histórico (`IHQ_RODADA_EXTERNA_ENVIADA`) e auditoria `NEGOCIO_CLINICO`

#### Scenario: Tentativa de envio externo com rodada já aberta
- **WHEN** o técnico tenta enviar uma rodada externa para um exame que já possui rodada `PLANEJADA`, `EM_EXECUCAO` ou `AGUARDANDO_RESULTADO`
- **THEN** o servidor responde 422 indicando a rodada aberta e não cria nova rodada

#### Scenario: Tentativa de envio externo com dados de negócio inválidos
- **WHEN** o técnico envia uma rodada externa com `enviadaEm` malformada, sem blocos ativos do caso ou sem anticorpos ativos
- **THEN** o servidor responde 422 descrevendo a pendência e mantém o exame inalterado

### Requirement: Registro de retorno externo com anexo PDF
`POST /api/ap/ihq/rodadas/retorno-externo` (`multipart/form-data` com aliases `camelCase` no OpenAPI, `ihq:registrar`) SHALL responder `400` para campo obrigatório ausente, `409` se a rodada não for `EXTERNA` em `AGUARDANDO_RESULTADO`, e `422` para `recebidaEm` inválida/futura/anterior a `enviadaEm` ou PDF inválido. Ao concluir, SHALL gravar em `ap_documentos`, marcar anticorpos `EXECUTADO`, levar o exame a `RESULTADO_RECEBIDO`, preservar `ApCaso.status` e auditar atomicamente.

#### Scenario: Retorno externo válido libera conclusão técnica (inclusive `IH-0002/26`)
- **WHEN** o técnico registra o retorno externo da rodada `AGUARDANDO_RESULTADO` de `IH-0002/26` informando `recebidaEm` válida e anexando um PDF íntegro
- **THEN** o servidor responde 200 gravando o documento `RESULTADO_IHQ_EXTERNA` vinculado ao caso de origem e à rodada
- **AND** os anticorpos ativos da rodada passam a `EXECUTADO`, a rodada passa a `CONCLUIDA` e o exame passa a `RESULTADO_RECEBIDO`
- **AND** `ApCaso.status` permanece inalterado e a conclusão técnica posterior em `POST /api/ap/ihq/conclusao` leva o exame a `RETORNADA_MICROSCOPIA`

#### Scenario: Retorno externo com data futura ou anterior ao envio
- **WHEN** o técnico informa `recebidaEm` posterior ao instante atual ou anterior a `enviadaEm` da rodada externa
- **THEN** o servidor responde 422 sem gravar arquivo em disco nem alterar a rodada

#### Scenario: Retorno externo em rodada interna ou já concluída
- **WHEN** o técnico tenta registrar retorno externo para uma rodada `INTERNA` ou para uma rodada externa cujo status não é `AGUARDANDO_RESULTADO`
- **THEN** o servidor responde 409 e não grava arquivo em disco nem altera a rodada

### Requirement: Precedência completa de status da IHQ
A derivação de `ap_exames_ihq.status` SHALL seguir a precedência: estados encerrados preservam o status; `AGUARDANDO_RESULTADO` → `AGUARDANDO_EXTERNO`; `EM_EXECUCAO` ou `PLANEJADA` com chegada → `EM_EXECUCAO_INTERNA`; `PLANEJADA` sem chegada → `SOLICITADA`; rodada externa `CONCLUIDA` com PDF recebido e exame aberto → `RESULTADO_RECEBIDO`; após conclusão técnica → `RETORNADA_MICROSCOPIA`. Nenhuma transição SHALL alterar `ApCaso.status`.

#### Scenario: Derivação de `RESULTADO_RECEBIDO` após retorno externo
- **WHEN** uma rodada externa é concluída com documento PDF ativo anexado e não há outra rodada aberta
- **THEN** o status derivado do exame é `RESULTADO_RECEBIDO` até que seja criada nova rodada ou concluída a etapa técnica

#### Scenario: Precedência de rodada aberta sobre resultado recebido anterior
- **WHEN** um exame em `RESULTADO_RECEBIDO` inicia uma nova rodada interna `EM_EXECUCAO` ou nova rodada externa `AGUARDANDO_RESULTADO`
- **THEN** o status do exame muda respectivamente para `EM_EXECUCAO_INTERNA` ou `AGUARDANDO_EXTERNO`

### Requirement: Interface de bancada e fila para rodadas externas
Na bancada (`/ihq/:numero`), a criação de rodada SHALL permitir escolher "Execução interna" ou "Envio para laboratório externo", sem seleção obrigatória de laboratório. Em rodadas externas `AGUARDANDO_RESULTADO`, SHALL exibir o formulário "Registrar retorno externo (PDF)" com data de recebimento, upload `.pdf`, observação e aviso de que o anexo não substitui o AGHU. Rodadas com PDF SHALL oferecer abertura autenticada, e a fila (`/ihq`) SHALL operar sem exigir nome de laboratório.

#### Scenario: Criação de rodada externa na bancada
- **WHEN** o técnico seleciona "Envio para laboratório externo" na bancada de um exame sem rodada aberta, escolhe blocos, anticorpos e data de envio e submete o formulário
- **THEN** a rodada externa é criada sem exigir escolha de laboratório, a bancada recarrega exibindo o formulário "Registrar retorno externo (PDF)" e o exame passa a "Aguardando externo"

#### Scenario: Aviso de não substituição do AGHU no retorno externo
- **WHEN** o técnico visualiza o formulário "Registrar retorno externo (PDF)" em uma rodada externa `AGUARDANDO_RESULTADO`
- **THEN** a interface exibe explicitamente que o anexo do PDF no Sistema AP não substitui o anexo oficial no AGHU
