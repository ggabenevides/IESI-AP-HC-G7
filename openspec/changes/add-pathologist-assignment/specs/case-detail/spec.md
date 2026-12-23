# case-detail Specification (Delta)

## ADDED Requirements

### Requirement: Visualização e gestão da designação de patologista no Detalhe do Caso
The system SHALL display the assigned pathologist or `"Pendente de designação"` in `DetalheCaso.vue`. Users holding `casos:designar_patologista` MUST see an assignment/reassignment control for active cases, while users without this permission MUST only see the read-only status.

#### Scenario: Coordenação atribui ou altera o patologista no detalhe de um caso ativo
- **WHEN** um usuário com `casos:designar_patologista` abre um caso ativo em `DetalheCaso.vue`, seleciona um patologista elegível e confirma a designação
- **THEN** o sistema chama `PATCH /api/ap/casos/patologista`, atualiza o caso na tela exibindo o novo patologista e o novo evento na aba Histórico

#### Scenario: Demais perfis veem apenas leitura sem botão que gere 403
- **WHEN** um usuário sem `casos:designar_patologista` abre um caso em `DetalheCaso.vue`
- **THEN** a tela exibe o patologista designado (ou `"Pendente de designação"`) em modo somente leitura e não renderiza o controle de atribuição/alteração
