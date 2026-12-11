## ADDED Requirements

### Requirement: Página de histórico na ficha
A ficha SHALL ter, logo após a ficha de trabalho e em folha nova, a página "Histórico de movimentação das amostras", para qualquer usuário que imprima a ficha, no detalhe do caso ou na Recepção. A página SHALL ter o cabeçalho institucional com o nº interno, a tabela do histórico e o mesmo rodapé da ficha. A primeira página SHALL permanecer igual à ficha de trabalho.

#### Scenario: Ficha impressa no detalhe do caso
- **WHEN** qualquer usuário com acesso ao caso abre "Imprimir ficha" no detalhe
- **THEN** a pré-visualização mostra a ficha de trabalho e, em outra folha, a página de histórico
- **AND** a impressão começa a página de histórico em uma nova folha

#### Scenario: Ficha impressa na Recepção
- **WHEN** a recepção imprime a ficha a partir do resultado do recebimento
- **THEN** a ficha tem a página de histórico com os eventos registrados até a entrada do caso

### Requirement: Conteúdo do histórico na ficha
A página de histórico SHALL listar todos os eventos do histórico imutável do caso, do mais antigo ao mais recente, em uma tabela com data e hora, setor, evento (título e, quando houver, descrição) e responsável.

#### Scenario: Caso com o fluxo completo
- **WHEN** a ficha de um caso HP com eventos da Recepção ao Arquivo é impressa
- **THEN** a tabela lista todos os eventos, começando pela entrada confirmada na Recepção e terminando pelo evento mais recente

#### Scenario: Evento com descrição
- **WHEN** um evento do histórico tem descrição
- **THEN** a linha do evento mostra o título e, abaixo, a descrição

#### Scenario: Histórico longo
- **WHEN** o histórico não cabe em uma folha
- **THEN** a tabela continua na folha seguinte com o cabeçalho repetido, sem cortar uma linha ao meio

### Requirement: Página de laudo na ficha
Para quem tem `ficha:imprimir_laudo`, a ficha impressa no detalhe do caso SHALL ter, depois da página de histórico e em folha nova, a página "Laudo final", com o cabeçalho institucional, os campos do registro da etapa Aprovação (como patologista responsável e residente), o texto do laudo, "Validado por" com o nome do responsável e a data e hora do registro, e o mesmo rodapé. Sem registro de Aprovação no caso, a página SHALL NOT ser incluída.

#### Scenario: Técnico do Arquivo imprime a ficha de um caso arquivado
- **WHEN** um usuário com o perfil `TECNICO_ARQUIVO` abre "Imprimir ficha" de um caso com o laudo validado
- **THEN** a pré-visualização mostra três folhas: ficha de trabalho, histórico e laudo final
- **AND** a página de laudo mostra o patologista responsável, o texto do laudo e a data e hora da validação

#### Scenario: Coordenação imprime a ficha
- **WHEN** um usuário com o perfil `COORDENACAO_ADMINISTRADOR` abre "Imprimir ficha" de um caso com o laudo validado
- **THEN** a ficha também tem a página de laudo final

#### Scenario: Demais perfis
- **WHEN** um usuário sem `ficha:imprimir_laudo`, como o recepcionista ou o patologista, abre "Imprimir ficha"
- **THEN** a ficha tem só a ficha de trabalho e a página de histórico

#### Scenario: Caso ainda sem laudo
- **WHEN** um usuário com `ficha:imprimir_laudo` imprime a ficha de um caso que ainda não passou pela Aprovação
- **THEN** a ficha tem só a ficha de trabalho e a página de histórico, sem aviso de laudo pendente

### Requirement: Impressão local da ficha completa
A impressão da ficha com as páginas de histórico e de laudo SHALL ocorrer apenas no navegador usando `window.print()`, sem chamada de API, registro no histórico do caso ou `AuditLog`.

#### Scenario: Impressão das três páginas
- **WHEN** o Técnico do Arquivo imprime a ficha completa
- **THEN** o navegador imprime as três páginas sem criar registro no backend
