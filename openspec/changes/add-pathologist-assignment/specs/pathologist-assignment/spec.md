# pathologist-assignment Specification

## Purpose

Permitir que a Coordenação do SAP designe ou altere o patologista responsável por um caso ativo em qualquer etapa do fluxo, com rastreabilidade em histórico e auditoria, visibilidade e filtro nas filas médicas e indicador agregado sem dados pessoais no Painel da Coordenação.

## ADDED Requirements

### Requirement: Listagem de patologistas elegíveis para designação
The system SHALL expose `GET /api/ap/patologistas-elegiveis` protected by `casos:designar_patologista`, returning active local users who hold an active `PATOLOGISTA_PRECEPTOR` profile, with only `login` and `nome` fields ordered alphabetically by name.

#### Scenario: Coordenação consulta lista de patologistas elegíveis
- **WHEN** um usuário com `casos:designar_patologista` chama `GET /api/ap/patologistas-elegiveis`
- **THEN** o sistema retorna HTTP 200 com a lista de usuários ativos que possuem o perfil `PATOLOGISTA_PRECEPTOR` ativo, contendo apenas `{ "login", "nome" }`

#### Scenario: Usuários inativos ou sem perfil PATOLOGISTA_PRECEPTOR ficam de fora
- **WHEN** existem no banco local usuários inativos ou usuários ativos apenas com outros perfis (como `MEDICO_RESIDENTE` ou `COORDENACAO_ADMINISTRADOR`)
- **THEN** nenhum deles aparece na lista retornada por `GET /api/ap/patologistas-elegiveis`

#### Scenario: Perfil sem permissão tenta listar patologistas elegíveis
- **WHEN** um usuário sem `casos:designar_patologista` chama `GET /api/ap/patologistas-elegiveis`
- **THEN** o sistema retorna HTTP 403

### Requirement: Designação e alteração do patologista responsável em qualquer etapa ativa
The system SHALL expose `PATCH /api/ap/casos/patologista` (`casos:designar_patologista`), accepting `{ numeroInterno, patologistaLogin }` in the body (`400` on missing/empty schema fields) on any active case. When the pathologist changes, it MUST persist `patologistaDesignado`, append `PATOLOGISTA_DESIGNADO` history, and record `NEGOCIO_CLINICO` audit atomically; reassigning the same pathologist (case-insensitive) MUST be an idempotent `200` no-op.

#### Scenario: Atribuição inicial em caso ativo em qualquer etapa
- **WHEN** a Coordenação envia `PATCH /api/ap/casos/patologista` com `numeroInterno` de um caso ativo (por exemplo, `RECEBIDO`, `EM_MACROSCOPIA`, `EM_PROCESSAMENTO`, `EM_MICROSCOPIA` ou `AGUARDANDO_APROVACAO`) e um `patologistaLogin` ativo com perfil `PATOLOGISTA_PRECEPTOR`
- **THEN** o sistema grava `patologistaDesignado = {"login", "nome"}` no caso, registra evento `PATOLOGISTA_DESIGNADO` no histórico e grava `audit_logs` (`NEGOCIO_CLINICO`) com `dados_anteriores`, `dados_novos` e `ip_origem` na mesma transação atômica, retornando HTTP 200 com o caso atualizado

#### Scenario: Alteração do patologista previamente designado
- **WHEN** a Coordenação envia `PATCH /api/ap/casos/patologista` informando outro patologista elegível para um caso que já possuía patologista designado
- **THEN** o sistema substitui `patologistaDesignado`, registra novo evento `PATOLOGISTA_DESIGNADO` no histórico e grava `dados_anteriores` (patologista anterior) e `dados_novos` (novo patologista) em `audit_logs`

#### Scenario: Designação repetida do mesmo patologista é idempotente
- **WHEN** a Coordenação envia `PATCH /api/ap/casos/patologista` informando o mesmo `patologistaLogin` (comparação normalizada/case-insensitive) já designado no caso ativo
- **THEN** o sistema retorna HTTP 200 com o caso atual sem gravar novo evento `PATOLOGISTA_DESIGNADO` no histórico e sem gravar nova entrada `DESIGNAR_PATOLOGISTA` em `audit_logs`

#### Scenario: Validação de patologista inelegível ou inexistente
- **WHEN** a Coordenação informa um `patologistaLogin` inexistente, inativo ou sem perfil `PATOLOGISTA_PRECEPTOR` ativo
- **THEN** o sistema rejeita a operação com HTTP 422 sem alterar o caso nem gravar histórico ou auditoria

#### Scenario: Tentativa de designar em caso encerrado ou bloqueado
- **WHEN** a Coordenação tenta designar patologista para um caso em status `LAUDO_CONCLUIDO`, `EM_ARQUIVAMENTO`, `ARQUIVADO`, `DEVOLVIDO` ou `CANCELADO`
- **THEN** o sistema rejeita a operação com HTTP 409 sem alterar o caso

#### Scenario: Perfil sem permissão tenta designar patologista
- **WHEN** um técnico de processamento, residente, patologista ou outro perfil sem `casos:designar_patologista` chama `PATCH /api/ap/casos/patologista`
- **THEN** o sistema retorna HTTP 403

### Requirement: Exposição e filtro "Designados para mim" nas filas de Microscopia e Aprovação
The system SHALL include `patologistaDesignado` (`{"login", "nome"}` or `null`) in each item of the Microscopy (`GET /api/ap/microscopia/fila`) and Approval (`GET /api/ap/microscopia/aprovacao/fila`) queues, and provide a **"Designados para mim"** toggle filter in both frontend views without restricting visibility of the full queue or preventing another authorized pathologist from reviewing any case.

#### Scenario: Patologista filtra exames designados para ele na fila
- **WHEN** o patologista autenticado ativa o filtro **"Designados para mim"** em `FilaMicroscopia.vue` ou `FilaAprovacao.vue`
- **THEN** a tabela exibe apenas os casos cujo `patologistaDesignado.login` corresponde ao login do usuário autenticado (comparação case-insensitive)

#### Scenario: Visualização da fila completa e revisão por outro patologista preservadas
- **WHEN** o filtro **"Designados para mim"** está desativado
- **THEN** a fila exibe todos os casos elegíveis (com nome do patologista designado ou indicação de pendente) e qualquer patologista autorizado continua podendo abrir e revisar qualquer caso da fila

### Requirement: Indicador de exames ativos por patologista no Painel da Coordenação (sem PII)
The system SHALL include a `porPatologista` aggregation in `GET /api/ap/painel/resumo` and render an **"Exames ativos por patologista"** indicator block in `PainelCoordenacao.vue` showing active case counts per assigned pathologist plus a `"Pendente de designação"` entry. The payload MUST NOT contain any patient-identifying data (RN-05).

#### Scenario: Painel agrega exames ativos por patologista e pendentes de designação
- **WHEN** a Coordenação carrega `GET /api/ap/painel/resumo` com casos ativos designados a diferentes patologistas e casos ativos sem designação
- **THEN** o campo `porPatologista` lista cada patologista com sua contagem de casos ativos (e urgentes) e inclui a contagem consolidada de casos ativos `"Pendente de designação"`, excluindo casos devolvidos, cancelados e arquivados

#### Scenario: Ausência estrita de dados pessoais de pacientes no Painel
- **WHEN** `GET /api/ap/painel/resumo` é consultado
- **THEN** a resposta contém apenas agregações numéricas e nomes/logins de patologistas (profissionais), sem nenhum nome de paciente, prontuário, solicitação AGHU ou número interno de caso
