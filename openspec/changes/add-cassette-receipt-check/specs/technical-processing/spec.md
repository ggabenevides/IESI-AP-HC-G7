## ADDED Requirements

### Requirement: Conferência dos cassetes recebidos na bancada
- A bancada do Processamento SHALL exigir que cada cassete seja conferido antes de receber lâminas.
- `POST /api/ap/processamento/conferencias` (`processamento:registrar`) SHALL conferir:
  - o cassete do código lido (`leitura`);
  - os cassetes listados (`codigos`);
  - ou, sem nenhum dos dois, todos os cassetes do caso.
- A conferência SHALL valer só para a ocorrência ativa do Processamento.
- Um cassete com lâmina ativa da passagem, ou lâmina legada sem passagem, SHALL contar como conferido (`implicita = true`).

#### Scenario: Leitura do código confere só aquele cassete
- **WHEN** o técnico lê o código do cassete B de um caso assumido com cassetes A e B
- **THEN** o servidor responde 200 com `conferidosAgora = ["B"]`, e o cassete A continua sem conferência
- **AND** `POST /laminas/sugeridas` gera lâminas só para B e informa `pendentesConferencia = 1`

#### Scenario: Lâminas sem conferência
- **WHEN** nenhum cassete sem lâmina está conferido e o técnico pede as lâminas sugeridas, ou acrescenta uma lâmina a um cassete não conferido
- **THEN** o servidor responde 422 pedindo a conferência
- **AND** a conclusão responde 422 com "Confira o cassete X"

#### Scenario: Código de outro caso
- **WHEN** o código lido não é de um cassete do caso
- **THEN** o servidor responde 422 sem alterar nenhum cassete

#### Scenario: Leitura do cassete na chegada
- **WHEN** o técnico registra a chegada lendo o código de um cassete do caso
- **THEN** o caso é assumido e aquele cassete fica conferido, com `cassetesConferidos` na resposta

#### Scenario: Retorno à Macroscopia zera a conferência
- **WHEN** o Processamento retorna o caso por erro à Macroscopia
- **THEN** a bancada deixa de mostrar os cassetes como conferidos, e a passagem seguinte confere de novo

### Requirement: Aviso de cassete não recebido
- `POST /api/ap/processamento/conferencias/falta` (`processamento:registrar`) SHALL registrar que o cassete não chegou:
  - com evento no histórico do caso (setor Processamento) e auditoria;
  - sem rejeitar o exame nem reabrir a Macroscopia.
- Responde 409 quando o cassete já está conferido ou com falta avisada nesta passagem.

#### Scenario: Falta avisada e recebimento posterior
- **WHEN** o técnico avisa a falta do cassete A, com observação
- **THEN** o caso continua `EM_PROCESSAMENTO`, o histórico ganha `CASSETE_FALTANTE`, e a conclusão continua barrada até A ser conferido
- **AND** ao conferir A depois, o histórico ganha `CASSETE_RECEBIDO_APOS_FALTA`

### Requirement: Desfazer conferência
- `DELETE /api/ap/processamento/conferencias?numero=&codigo=` SHALL desfazer a conferência de um cassete sem lâmina.
- Responde 409 quando:
  - o cassete tem lâmina ou conferência implícita;
  - o cassete não está conferido.
- Responde 404 para cassete de outro caso.

#### Scenario: Conferência por engano
- **WHEN** o técnico desfaz a conferência de um cassete ainda sem lâmina
- **THEN** o cassete volta a "Aguardando conferência"
- **AND** desfazer a conferência de um cassete com lâmina responde 409

### Requirement: Interface de conferência na bancada
- A bancada SHALL agrupar os cassetes por amostra e mostrar o estado de cada um: Conferido, Aguardando conferência, ou Não recebido · Macroscopia avisada.
- A bancada SHALL oferecer:
  - campo de leitura do código, "Conferir todos" e "Conferir" por cassete;
  - "Avisar falta à Macroscopia", com observação opcional;
  - "Desfazer conferência".
- A bancada SHALL oferecer "Acrescentar lâmina" só em cassete conferido.

#### Scenario: Cassete faltante na bancada
- **WHEN** o técnico avisa a falta de um cassete pelo modal
- **THEN** o cassete mostra o aviso com responsável, horário e observação, e continua com a ação "Conferir" para quando chegar
