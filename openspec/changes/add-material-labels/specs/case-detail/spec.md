# case-detail Specification (Delta)

## ADDED Requirements

### Requirement: Reimpressão de etiquetas de blocos e lâminas na aba Materiais
The system SHALL allow users with access to the case detail view to reprint opaque labels for registered `BLOCO` (cassette) and `LAMINA` (slide) items directly from the **Materiais** tab (`#materiais`), either individually per item or in batch for all blocks and slides of the case.

#### Scenario: Reimpressão individual de bloco ou lâmina no detalhe do caso
- **WHEN** o usuário visualiza a aba **Materiais** de um caso com blocos (`BLOCO`) ou lâminas (`LAMINA`) registrados e aciona o botão de etiqueta em um item específico
- **THEN** o sistema abre a pré-visualização no modo `ETIQUETAS_MATERIAIS` com o item selecionado e exibe exclusivamente os identificadores opacos do material

#### Scenario: Reimpressão em lote na aba Materiais
- **WHEN** o usuário aciona a ação de imprimir etiquetas de blocos/lâminas na aba **Materiais**
- **THEN** o sistema abre a pré-visualização com todos os blocos e lâminas registrados do caso pré-selecionados, permitindo ajustar a seleção antes de chamar a impressão do navegador

#### Scenario: Caso apenas com frascos (sem blocos nem lâminas)
- **WHEN** o usuário visualiza a aba **Materiais** de um caso que possui apenas frascos (`FRASCO`) registrados
- **THEN** os frascos continuam sem ação de etiqueta de material na árvore e a reimpressão em lote de blocos/lâminas não é oferecida (a reimpressão de etiquetas de frasco permanece na ação dedicada da Recepção)
