## ADDED Requirements

### Requirement: Material, sobra e rota registrados por amostra
O registro da macroscopia SHALL guardar `tipoMaterial`, `medidas`, `pesoGramas`, `sobraEmFixador` e `rotaProcessamento` em cada item de `descricoesAmostras`. Os campos de mesmo nome no registro SHALL conter o valor consolidado das amostras: tipos distintos unidos por "; "; sobra `true` se alguma amostra tem sobra, `false` se nenhuma tem e nulo se falta informar; medidas, peso e rota iguais em todas as amostras, ou nulos se diferem.

#### Scenario: Rascunho com amostras de materiais diferentes
- **WHEN** o residente salva um rascunho em que a amostra 2 é "Útero", com sobra e rota Histotécnico, e a amostra 3 é "Biópsia de colo", sem sobra e rota Manual
- **THEN** cada amostra do registro devolve o próprio tipo, sobra e rota
- **AND** o registro traz `tipoMaterial = "Útero; Biópsia de colo"`, `sobraEmFixador = true` e `rotaProcessamento = null`

#### Scenario: Cliente que envia o material só no registro
- **WHEN** a gravação traz `tipoMaterial`, `sobraEmFixador` e `rotaProcessamento` no registro e nenhum desses campos nas amostras
- **THEN** cada amostra recebe esses valores

#### Scenario: Registro anterior ao M15
- **WHEN** a bancada abre um registro gravado só com o material do caso
- **THEN** cada amostra exibe o material do caso, sem alterar o registro gravado

### Requirement: Pendências de conclusão por amostra
`POST /api/ap/macroscopia/conclusao` SHALL responder 422 quando alguma amostra não tiver tipo de material, sobra em fixador ou rota de processamento, nomeando a amostra. Medidas e peso SHALL continuar opcionais.

#### Scenario: Amostra sem tipo, sobra e rota
- **WHEN** a conclusão é enviada com a amostra 3 sem tipo, sem sobra e sem rota
- **THEN** o servidor responde 422 com "Informe o tipo de material da amostra 3", "Informe se há sobra em fixador na amostra 3" e "Informe a rota de processamento da amostra 3"

### Requirement: Material no texto do laudo
O texto gerado na conclusão SHALL trazer no resumo do topo os campos do material iguais em todas as amostras e, no parágrafo de cada amostra, os que diferem. Com material igual em todas as amostras, o texto SHALL manter o formato anterior.

#### Scenario: Sobra igual e tipos diferentes
- **WHEN** as duas amostras têm sobra em fixador e tipos diferentes
- **THEN** o topo traz "Sobra em fixador: Sim." e cada parágrafo traz "Material: <tipo da amostra>."

### Requirement: Bancada com material por amostra
A bancada (`/macroscopia/:numero`) SHALL pedir, para cada amostra, tipo de material (sugestões ou texto livre), medidas, peso e descrição; depois da clivagem, sobra em fixador e rota de cada amostra. A rota SHALL vir pré-marcada em Histotécnico, com a ação "Aplicar histotécnico a todas".

#### Scenario: Caso com duas amostras
- **WHEN** o residente abre a bancada de um caso com duas amostras
- **THEN** vê um bloco de material e descrição para cada amostra e, depois da clivagem, sobra e rota para cada uma, com Histotécnico marcado
