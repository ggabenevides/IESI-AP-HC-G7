## ADDED Requirements

### Requirement: Confirmação e ajuste de rota e observações na bancada
`GET /api/ap/processamento/bancada?numero=` SHALL expor `macroscopia.rotaProcessamento` junto da rota e observações salvas no Processamento. `PUT /api/ap/processamento/bancada` (`processamento:registrar`) SHALL salvar `rota` (`HISTOTECNICO` | `MANUAL`) e `observacao` opcional na ocorrência editável (`400` em falha de schema/enum, `409` após conclusão e `403` sem permissão).

#### Scenario: Salvamento de rota e observações na bancada editável
- **WHEN** um usuário com `processamento:registrar` envia `PUT /api/ap/processamento/bancada` com `numeroInterno`, `rota = "MANUAL"` e `observacao` para um caso HP em andamento
- **THEN** o servidor responde 200 persistindo a rota confirmada e a observação sem criar tabela versionada
- **AND** `GET /api/ap/processamento/bancada?numero=` passa a retornar os valores salvos preservando `macroscopia.rotaProcessamento`

#### Scenario: Tentativa de alteração após conclusão (409) ou sem permissão (403)
- **WHEN** um usuário tenta alterar `PUT /api/ap/processamento/bancada` de um caso cujo Processamento já foi concluído
- **THEN** o servidor responde 409
- **AND** um usuário sem `processamento:registrar` recebe 403

### Requirement: Rota obrigatória, observações e auditoria na conclusão
`POST /api/ap/processamento/conclusao` (`processamento:concluir`) SHALL aceitar `rota` (`HISTOTECNICO` | `MANUAL`; `400` fora do enum) e `observacao` opcional, exigindo uma rota efetiva para concluir (`422` se indisponível). Quando a rota efetiva diferir da sugerida na Macroscopia, SHALL auditar antes e depois em `audit_logs` (`NEGOCIO_CLINICO`).

#### Scenario: Alteração da rota em relação à Macroscopia auditada antes e depois
- **WHEN** a Macroscopia sugeriu `HISTOTECNICO` e o técnico ajusta a rota para `MANUAL` (via bancada ou conclusão) e conclui o Processamento
- **THEN** o caso é encaminhado à Microscopia com rota efetiva `MANUAL`
- **AND** `audit_logs` (`NEGOCIO_CLINICO`) registra explicitamente a rota anterior (`HISTOTECNICO`) e a nova rota (`MANUAL`)

#### Scenario: Conclusão sem rota disponível na Macroscopia nem informada
- **WHEN** um caso HP não possui `rotaProcessamento` na Macroscopia nem rota salva na bancada e a conclusão é enviada sem `rota`
- **THEN** o servidor responde 422 exigindo a seleção da rota de processamento

### Requirement: Interface da bancada para rota e observações técnicas
Na bancada editável (`/processamento/:numero`), a interface SHALL exibir seletor de rota (`Histotécnico` / `Manual`, pré-preenchido pela Macroscopia ou pelo valor salvo) e campo `Observações técnicas`, apresentando aviso discreto quando a rota selecionada diferir da sugerida na Macroscopia. Em casos concluídos, a interface SHALL exibir a rota efetiva e as observações registradas em modo somente leitura.

#### Scenario: Aviso discreto ao ajustar rota na bancada editável
- **WHEN** o técnico altera o seletor de rota de `Histotécnico` (sugerido pela Macroscopia) para `Manual` na bancada editável
- **THEN** a interface exibe aviso discreto informando que a rota difere da sugerida pela Macroscopia

#### Scenario: Visualização somente leitura após conclusão
- **WHEN** o usuário abre a bancada de um caso cujo Processamento já foi concluído
- **THEN** a rota efetiva e as observações técnicas registradas são exibidas em modo somente leitura, sem ação de edição
