# case-search Specification (Delta)

## ADDED Requirements

### Requirement: Exibição e filtro de designação de patologista na Consulta de Casos
The system SHALL display the assigned pathologist name or a `"Pendente de designação"` badge for each active case in `ConsultaCasos.vue`, and SHALL offer a quick filter **"Pendentes de designação"** for users holding `casos:designar_patologista`.

#### Scenario: Caso ativo sem patologista exibe selo de pendente na consulta
- **WHEN** o usuário visualiza a tabela de `ConsultaCasos.vue` contendo um caso ativo sem `patologistaDesignado`
- **THEN** a coluna de patologista exibe o selo `"Pendente de designação"`

#### Scenario: Coordenação filtra rapidamente casos pendentes de designação
- **WHEN** um usuário com `casos:designar_patologista` ativa o filtro **"Pendentes de designação"** em `ConsultaCasos.vue`
- **THEN** a listagem exibe apenas os casos ativos que ainda não possuem `patologistaDesignado` e adiciona o respectivo chip removível na barra de filtros
