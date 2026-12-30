## ADDED Requirements

### Requirement: Texto do laudo por amostra
A conclusão da Macroscopia SHALL gerar um texto de laudo por amostra (material, medidas, peso, descrição, clivagem e sobra, sem número interno nem rótulo), editável antes da conclusão e copiável individualmente. O texto do caso SHALL juntar os textos de todas as amostras, na ordem do AGHU, com o número interno no topo.

#### Scenario: Copiar para o AGHU
- **WHEN** o macroscopista conclui um caso com quatro amostras
- **THEN** a bancada mostra quatro textos, cada um com o botão "Copiar"

#### Scenario: Texto ajustado de uma amostra
- **WHEN** a conclusão traz o texto ajustado só da amostra 3
- **THEN** a amostra 3 grava o texto ajustado e a amostra 2, o texto gerado, ambas na versão 1

### Requirement: Correção por amostra
`POST /api/ap/macroscopia/laudo/versoes` com `codigoAmostra` SHALL criar nova versão apenas do texto da amostra escolhida, exigindo motivo e a versão vigente dela (`409` se desatualizada). O laudo do caso SHALL ganhar uma nova versão com o texto refeito. Sem `codigoAmostra`, um laudo com textos por amostra SHALL ser recusado com `422`.

#### Scenario: Correção de uma amostra
- **WHEN** o macroscopista corrige o texto da amostra 2 com o motivo "medida errada"
- **THEN** a amostra 2 passa à versão 2
- **AND** as demais continuam na versão 1

### Requirement: Laudo no formato anterior
Laudos gravados antes dos textos por amostra SHALL ser exibidos como "Laudo do caso (formato anterior)", sem divisão automática, e corrigidos como texto único.

#### Scenario: Laudo antigo
- **WHEN** o detalhe abre um caso concluído antes deste change
- **THEN** o texto único aparece como "Laudo do caso (formato anterior)"
