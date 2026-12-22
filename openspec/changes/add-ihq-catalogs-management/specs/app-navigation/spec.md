## ADDED Requirements

### Requirement: Item e rota de Catálogos técnicos
O menu lateral SHALL exibir o item `"Catálogos técnicos"` na lista principal de navegação, apontando para `/configuracoes/catalogos`, exclusivamente para usuários autenticados que possuam a permissão `ihq:gerenciar_catalogos`. O acesso direto à rota `/configuracoes/catalogos` sem essa permissão SHALL ser recusado pelo roteador do frontend.

#### Scenario: Coordenação visualiza o item no menu
- **WHEN** um usuário com `ihq:gerenciar_catalogos` abre o sistema
- **THEN** o item `"Catálogos técnicos"` aparece na lista principal do menu lateral e navega para `/configuracoes/catalogos`
- **AND** quando `/configuracoes/catalogos` está aberta, o item `"Catálogos técnicos"` fica destacado como ativo

#### Scenario: Perfil sem permissão não vê o item nem acessa a rota
- **WHEN** um usuário sem `ihq:gerenciar_catalogos` (como `TECNICO_IHQ` ou `PROFISSIONAL_MACROSCOPIA`) abre o sistema ou navega diretamente para `/configuracoes/catalogos`
- **THEN** o item `"Catálogos técnicos"` não é exibido no menu lateral
- **AND** o roteador redireciona o usuário para sua rota inicial permitida
