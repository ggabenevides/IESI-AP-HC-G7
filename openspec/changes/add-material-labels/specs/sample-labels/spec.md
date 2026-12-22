# sample-labels Specification (Delta)

## ADDED Requirements

### Requirement: Etiqueta opaca de material (cassete e lâmina)
The system SHALL render a printable label for material items of type `BLOCO` (cassette) and `LAMINA` (slide) containing ONLY opaque identifiers: the item code (`ap_itens_material.codigo`) encoded in a Code 128-B barcode and printed as text, the internal case number, the `URG` badge when urgent, the item label (`Cassete <rotulo>` or `Lâmina <rotulo>`), and the stain name for slides. The label MUST NOT display patient name, prontuário, or any personal patient data.

#### Scenario: Etiqueta de cassete (BLOCO) em caso urgente
- **WHEN** o usuário abre a pré-visualização de etiqueta para o cassete `A` de código `HP-0001/26-B-A` de um caso marcado como urgente
- **THEN** a etiqueta exibe o código de barras Code 128-B com o valor exato `HP-0001/26-B-A`, o código em texto legível, o número interno `HP-0001/26`, o selo `URG` e o rótulo `Cassete A`
- **AND** não exibe nome completo, prontuário, CPF ou qualquer dado pessoal do paciente em texto ou no código de barras

#### Scenario: Etiqueta de lâmina (LAMINA) com coloração resolvida
- **WHEN** o usuário abre a pré-visualização de etiqueta para a lâmina `A.1` de código `HP-0001/26-L-A.1` com coloração `PAS` presente no mapa de colorações
- **THEN** a etiqueta exibe o código de barras Code 128-B com o valor exato `HP-0001/26-L-A.1`, o número interno `HP-0001/26`, o rótulo `Lâmina A.1` e o nome legível da coloração resolvido pelo catálogo
- **AND** não exibe dados pessoais do paciente

#### Scenario: Etiqueta de lâmina com coloração ausente no catálogo
- **WHEN** a lâmina possui um código de coloração não encontrado no mapa de nomes de colorações
- **THEN** a etiqueta exibe o próprio código da coloração como fallback legível sem falhar na renderização

#### Scenario: Compatibilidade do código de barras com leitura nas bancadas
- **WHEN** uma etiqueta de cassete ou lâmina é gerada para impressão
- **THEN** o valor codificado no código de barras corresponde exatamente a `ap_itens_material.codigo`, permitindo leitura direta nas bancadas e na busca global de casos

### Requirement: Pré-visualização e seleção de etiquetas de materiais
The system SHALL extend the print preview dialog with a material labels mode (`ETIQUETAS_MATERIAIS`) supporting individual and batch selection ("Selecionar todas" / "Limpar seleção"), while preserving existing vial label (`ETIQUETAS`) and work sheet (`FICHA_TRABALHO`) modes unchanged. Printing MUST occur locally in the browser without persisting records or audit logs.

#### Scenario: Abertura em modo individual com pré-seleção
- **WHEN** o usuário aciona a impressão individual de um cassete ou lâmina específico
- **THEN** a pré-visualização abre no modo `ETIQUETAS_MATERIAIS` com apenas o item escolhido pré-selecionado, permitindo alternar outros itens do mesmo caso antes de imprimir

#### Scenario: Abertura em lote com todos os materiais selecionados
- **WHEN** o usuário aciona a impressão em lote de cassetes ou lâminas do caso
- **THEN** a pré-visualização abre com todos os itens daquele grupo selecionados e permite desmarcar itens específicos ou usar "Selecionar todas" / "Limpar seleção"

#### Scenario: Preservação dos modos de Recepção e Arquivo
- **WHEN** o usuário abre a pré-visualização a partir da Recepção (`ETIQUETAS` ou `FICHA_TRABALHO`) ou do Arquivo (`FICHA_TRABALHO`)
- **THEN** o comportamento, layout e props desses modos permanecem idênticos ao comportamento anterior sem regressões

### Requirement: Impressão de etiquetas nas bancadas de Macroscopia e Processamento
The system SHALL provide individual and batch material label printing actions directly on the Macroscopy bench (for registered cassettes) and on the Technical Processing bench (for registered slides), without requiring a full case detail payload.

#### Scenario: Impressão de cassetes na bancada de Macroscopia
- **WHEN** o profissional acessa um caso na Macroscopia com ao menos um cassete registrado na clivagem
- **THEN** a tela exibe ação para imprimir a etiqueta de um cassete específico na respectiva linha e ação em lote para imprimir todos os cassetes do caso

#### Scenario: Impressão de lâminas na bancada de Processamento Técnico
- **WHEN** o técnico acessa um caso no Processamento Técnico com ao menos uma lâmina registrada
- **THEN** a tela exibe ação para imprimir a etiqueta de uma lâmina específica na listagem e ação em lote para imprimir todas as lâminas do caso

#### Scenario: Caso sem materiais elegíveis na bancada
- **WHEN** o caso na Macroscopia ainda não possui cassetes ou o caso no Processamento ainda não possui lâminas registradas
- **THEN** a ação de impressão em lote não é exibida ou permanece desabilitada, evitando pré-visualização vazia
