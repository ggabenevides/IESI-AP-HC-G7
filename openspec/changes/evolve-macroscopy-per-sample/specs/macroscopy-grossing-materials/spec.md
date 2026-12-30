## ADDED Requirements

### Requirement: Subdivisão de cassete por região
`POST /api/ap/macroscopia/cassetes/subdivisao` (`macroscopia:registrar`) SHALL subdividir um cassete da macroscopia em andamento. Num cassete sem número, SHALL renomeá-lo para `<letra>1`, mantendo código, fragmentos e colorações, e criar `<letra>2`, numa única auditoria `MACROSCOPIA_CASSETE_SUBDIVIDIDO`. Num cassete já subdividido, SHALL criar o próximo número. A remoção que deixar uma única subdivisão SHALL devolvê-la à letra simples.

#### Scenario: Primeira subdivisão
- **WHEN** o macroscopista aciona "+ subdividir" no cassete `A`
- **THEN** o cassete `A` passa a `A1`, com o mesmo código e as mesmas colorações
- **AND** um cassete `A2` é criado na mesma amostra

#### Scenario: Nova subdivisão
- **WHEN** o macroscopista aciona "+ subdividir" com `B1` e `B2` existentes
- **THEN** o cassete `B3` é criado

#### Scenario: Remover até sobrar uma
- **WHEN** o macroscopista remove `A2` e sobra só `A1`
- **THEN** `A1` volta a ser `A`

### Requirement: Fragmentos de 1 a 99
Cada cassete SHALL aceitar de 1 a 99 fragmentos (`400` fora disso). A bancada SHALL oferecer de 1 a 24 e "Outros", que pede o número. "Vários" SHALL continuar exibido em cassetes antigos e SHALL NOT ser oferecido na tela.

#### Scenario: Fragmentos acima de 24
- **WHEN** o macroscopista escolhe "Outros" e informa 30
- **THEN** o cassete guarda 30 fragmentos

### Requirement: Descrição na amostra
O cassete novo SHALL NOT receber descrição. A alteração de um cassete antigo SHALL preservar a descrição que ele já tinha, e a bancada SHALL exibi-la só para leitura.

#### Scenario: Novo cassete
- **WHEN** o macroscopista cria um cassete
- **THEN** a linha mostra rótulo, fragmentos e colorações, sem campo de descrição
