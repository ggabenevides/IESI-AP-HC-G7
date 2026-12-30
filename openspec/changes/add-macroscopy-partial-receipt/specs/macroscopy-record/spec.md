## ADDED Requirements

### Requirement: Edição restrita às amostras de cada pessoa
Com o caso recebido por amostra, o rascunho, os cassetes e a conclusão SHALL aceitar mudanças só nas amostras recebidas pela pessoa e ainda não concluídas. Uma amostra de outra pessoa SHALL ser recusada com 403, e uma não recebida ou já concluída, com 409. As amostras ausentes do formulário ou iguais às gravadas SHALL ficar como estão.

#### Scenario: Edição de amostra alheia
- **WHEN** a residente tenta salvar a descrição da amostra 1, recebida pelo técnico
- **THEN** o servidor responde 403

#### Scenario: Duas pessoas no mesmo rascunho
- **WHEN** o técnico grava a amostra 1 sobre uma versão anterior à da residente
- **THEN** a gravação é aceita
- **AND** a amostra da residente fica como ela deixou

### Requirement: Conclusão por pessoa
"Concluir minhas amostras" SHALL validar só as amostras da pessoa e gravar o texto delas, deixando o caso na Macroscopia. A conclusão da última amostra SHALL concluir a Macroscopia e encaminhar o caso ao Processamento, com o texto de cada amostra gravado por quem a concluiu.

#### Scenario: Última conclusão
- **WHEN** a residente conclui as amostras 2 e 3 depois que o técnico concluiu a 1 e a 4
- **THEN** a Macroscopia do caso é concluída
- **AND** o caso segue ao Processamento
