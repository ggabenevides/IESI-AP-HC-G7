## ADDED Requirements

### Requirement: Persistência e carga inicial dos catálogos técnicos
O sistema SHALL persistir colorações especiais em `ap_coloracoes_especiais` (`id`, `codigo` único, `nome` único, `ativo` e metadados de autoria/data) e SHALL reaproveitar `ap_anticorpos` para anticorpos da IHQ. A migração Alembic após `c7a9e2f4b815` SHALL criar a tabela e popular de forma idempotente as colorações iniciais sem `HE`. Exclusão física (`DELETE`) SHALL NOT ser suportada.

#### Scenario: Migração inicial de colorações especiais
- **WHEN** a migração Alembic é aplicada a um banco na revisão `c7a9e2f4b815`
- **THEN** a tabela `ap_coloracoes_especiais` é criada com as 15 colorações especiais iniciais ativas
- **AND** o código `HE` não é inserido no catálogo
- **AND** reaplicar a rotina de carga inicial não gera duplicidade nem erro

#### Scenario: Sem exclusão física nos catálogos
- **WHEN** um cliente tenta remover um anticorpo ou coloração especial
- **THEN** o sistema não oferece operação de exclusão física e permite apenas desativação lógica (`ativo = false`)

### Requirement: Gestão administrativa de anticorpos da IHQ
O sistema SHALL disponibilizar à Coordenação endpoints administrativos em `/api/ap/ihq/catalogos/anticorpos` para listar (`GET` com filtros opcionais `busca` e `incluirDesativados`), criar (`POST`), editar (`PUT /{id}`) e desativar/reativar (`PATCH /{id}/situacao`) anticorpos. O sistema SHALL NOT expor gestão administrativa de laboratórios externos neste módulo.

#### Scenario: Listagem com filtros de anticorpos
- **WHEN** a Coordenação consulta `GET /api/ap/ihq/catalogos/anticorpos` sem `incluirDesativados`
- **THEN** o sistema retorna apenas anticorpos ativos ordenados alfabeticamente pelo nome
- **AND** quando `incluirDesativados=true` é informado, inclui também os desativados
- **AND** quando `busca` é informado, filtra de forma insensível a maiúsculas/minúsculas e acentos por nome, sigla ou descrição

#### Scenario: Criação, edição e desativação lógica de anticorpo
- **WHEN** a Coordenação cria um anticorpo com nome válido, edita seus campos e depois altera sua situação para inativo
- **THEN** a criação responde `201` com `ativo = true`
- **AND** a edição responde `200` com os novos dados preservando o identificador
- **AND** a desativação responde `200` com `ativo = false`, retirando-o do catálogo ativo da bancada de IHQ

### Requirement: Gestão administrativa de colorações especiais
O sistema SHALL expor em `/api/ap/catalogos/coloracoes` listagem (`GET`), criação (`POST`), edição de nome (`PUT /{id}`) e ativação/desativação (`PATCH /{id}/situacao`). A coloração `HE` permanece implícita (`422` no cadastro) e `codigo` SHALL ser imutável após o `POST` (`422` se alterado no `PUT`), preservando cassetes e lâminas existentes.

#### Scenario: Cadastro de nova coloração especial
- **WHEN** a Coordenação envia `POST /api/ap/catalogos/coloracoes` com código e nome válidos
- **THEN** o sistema cria a coloração ativa com código normalizado em maiúsculas e responde `201`
- **AND** a nova coloração passa a ser retornada imediatamente em `GET /api/ap/catalogos/coloracoes/ativas`

#### Scenario: Imutabilidade do código na edição de coloração especial
- **WHEN** a Coordenação envia `PUT /api/ap/catalogos/coloracoes/{id}` informando um `codigo` diferente do código atual (comparação normalizada/case-insensitive)
- **THEN** o servidor responde `422` com `"O código da coloração é imutável após o cadastro."` e não altera a coluna `codigo`
- **AND** quando `codigo` é omitido ou igual ao atual, o servidor atualiza apenas `nome` e responde `200`, preservando o nome resolvido em lâminas e cassetes existentes

#### Scenario: Tentativa de cadastrar H&E
- **WHEN** a Coordenação tenta criar uma coloração especial com código `HE` (em qualquer caixa ou com espaços extras)
- **THEN** o servidor responde `422` informando que H&E é implícita e não integra o catálogo de colorações especiais

### Requirement: Consulta de colorações especiais ativas pelas bancadas
O sistema SHALL disponibilizar `GET /api/ap/catalogos/coloracoes/ativas` retornando exclusivamente as colorações especiais com `ativo = true` (sem `HE`), ordenadas alfabeticamente pelo nome.

#### Scenario: Coloração desativada sai da consulta ativa
- **WHEN** uma coloração especial é desativada pela Coordenação
- **THEN** ela deixa de constar na resposta de `GET /api/ap/catalogos/coloracoes/ativas`
- **AND** continua visível na listagem administrativa quando `incluirDesativados=true`

### Requirement: Unicidade case-insensitive e validação de entrada
O sistema SHALL rejeitar com HTTP `409` duplicidade de `nome` em anticorpos ou de `nome`/`codigo` em colorações especiais (case-insensitive e ignorando espaços extras, inclusive desativados). Falhas estruturais de schema SHALL responder `400`, e violações de negócio nos controllers SHALL responder `422`.

#### Scenario: Falha estrutural versus violação de regra de negócio
- **WHEN** um cliente omite campo obrigatório no payload JSON ou excede o limite do schema
- **THEN** o servidor responde `400` pelo tratador global de validação
- **AND** quando envia texto em branco após normalização, formato inválido de código, `HE` ou alteração de `codigo` no `PUT`, responde `422`

#### Scenario: Duplicidade de anticorpo com caixa e espaços diferentes
- **WHEN** já existe o anticorpo `"Ki-67"` (ativo ou desativado) e a Coordenação envia `"  ki-67  "`
- **THEN** o servidor responde `409` com mensagem descritiva em `detail` e não persiste duplicata

#### Scenario: Duplicidade de código ou nome de coloração especial
- **WHEN** já existe a coloração `PAS` (`"PAS"`) e a Coordenação tenta cadastrar código `" pas "` ou nome `"  pas  "`
- **THEN** o servidor responde `409` com mensagem descritiva em `detail`

### Requirement: Preservação histórica ao editar ou desativar itens
Desativar ou editar um anticorpo ou uma coloração especial SHALL NOT alterar rodadas de IHQ (inclusive `disponibilidade_verificada` e anticorpos já vinculados), cassetes da Macroscopia ou lâminas do Processamento já gravados.

#### Scenario: Alteração e desativação de anticorpo usado em rodada IHQ
- **WHEN** um anticorpo já vinculado a uma rodada de IHQ tem `disponivelInternamentePadrao` alterado ou é desativado
- **THEN** o campo `disponibilidade_verificada`, o status e a presença do anticorpo na rodada existente permanecem inalterados

#### Scenario: Desativação de coloração usada em cassete e lâmina
- **WHEN** uma coloração especial já gravada em um cassete ou lâmina é desativada
- **THEN** o cassete e a lâmina já gravados mantêm o código e continuam legíveis sem erro

### Requirement: Auditoria atômica de alterações nos catálogos
Toda mutação em anticorpos ou colorações especiais (`POST`, `PUT`, `PATCH /situacao`) SHALL gravar registro em `audit_logs` na mesma transação com `categoria = "CONFIGURACAO"`, usuário da identidade autenticada, `ip_origem`, `dados_anteriores` e `dados_novos`. Em caso de falha na gravação da auditoria, a operação SHALL sofrer rollback integral.

#### Scenario: Auditoria de criação, edição e mudança de situação
- **WHEN** a Coordenação cria, edita ou desativa um anticorpo ou uma coloração especial
- **THEN** um registro de auditoria com `categoria = "CONFIGURACAO"`, `dados_anteriores`, `dados_novos` e `ip_origem` é persistido atomicamente

#### Scenario: Rollback em falha de auditoria
- **WHEN** a persistência da auditoria falha durante a criação ou edição de um item de catálogo
- **THEN** a alteração do catálogo não é confirmada no banco

### Requirement: Tela administrativa de catálogos técnicos
O frontend SHALL disponibilizar a tela `/configuracoes/catalogos` com duas abas — **"Anticorpos (IHQ)"** e **"Colorações especiais"** — oferecendo, em cada aba, busca textual, alternador **"Mostrar desativados"**, criação/edição via modal (mantendo o campo `Código` somente leitura/desabilitado na edição de coloração especial e enviando apenas `nome` no `PUT`) e ativação/desativação lógica. A tela SHALL NOT exibir aba ou controles de laboratórios externos.

#### Scenario: Alternância entre abas e gestão na interface
- **WHEN** um usuário com `ihq:gerenciar_catalogos` acessa `/configuracoes/catalogos`
- **THEN** vê as abas "Anticorpos (IHQ)" e "Colorações especiais" com busca, filtro "Mostrar desativados", criação, edição e ativação/desativação lógica
- **AND** não há aba nem referência de cadastro de laboratórios externos
