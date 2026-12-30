## ADDED Requirements

### Requirement: Recebimento por amostra
A leitura do código na Macroscopia SHALL listar as amostras do caso com quem já recebeu cada uma, marcando a amostra da etiqueta de 10 dígitos ou do código do item. `POST /api/ap/macroscopia/recebimento` SHALL registrar o recebimento só das amostras marcadas, com responsável e hora, histórico e auditoria. Uma amostra já recebida SHALL ser recusada com 409.

#### Scenario: Leitura da solicitação
- **WHEN** o técnico lê os 7 dígitos de uma solicitação com quatro amostras e marca a 1 e a 4
- **THEN** as amostras 1 e 4 ficam com o técnico
- **AND** a fila mostra o caso como "Parcial (2 de 4)"

#### Scenario: Segunda pessoa
- **WHEN** a residente lê a mesma solicitação
- **THEN** as amostras 1 e 4 aparecem em cinza, com o nome do técnico
- **AND** ela pode receber a 2 e a 3

#### Scenario: Etiqueta da amostra
- **WHEN** a leitura é a etiqueta de 10 dígitos cujos 3 últimos são 003
- **THEN** a amostra 3 já vem marcada

#### Scenario: Uma pessoa só
- **WHEN** uma pessoa recebe todas as amostras de um caso sem nenhuma recebida
- **THEN** o caso é assumido inteiro, como antes, sem restrição por amostra

### Requirement: Amostras não recebidas na fila
A fila SHALL informar `amostrasRecebidas`, `amostrasConcluidas` e `recebimentoPorAmostra` de cada caso e SHALL aceitar `comNaoRecebidas=true` para listar só os casos com alguma amostra não recebida.

#### Scenario: Filtro de não recebidas
- **WHEN** a coordenação filtra "Com amostras não recebidas"
- **THEN** a fila mostra os casos aguardando chegada e os parciais
