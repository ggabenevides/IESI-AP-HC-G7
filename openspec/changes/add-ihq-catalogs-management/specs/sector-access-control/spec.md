## ADDED Requirements

### Requirement: Permissão de gestão dos catálogos técnicos
O catálogo de permissões SHALL incluir `ihq:gerenciar_catalogos` e concedê-la exclusivamente ao perfil `COORDENACAO_ADMINISTRADOR`. Todos os endpoints administrativos de `/api/ap/ihq/catalogos/anticorpos` e `/api/ap/catalogos/coloracoes` SHALL exigir `ihq:gerenciar_catalogos`, respondendo `403` a qualquer identidade sem essa permissão.

#### Scenario: Coordenação acessa gestão de catálogos
- **WHEN** uma identidade com o perfil `COORDENACAO_ADMINISTRADOR` chama os endpoints de listagem administrativa, criação, edição ou alteração de situação de anticorpos e colorações especiais
- **THEN** o backend autoriza a operação

#### Scenario: Perfis operacionais e clínicos sem acesso à gestão de catálogos
- **WHEN** uma identidade com `TECNICO_IHQ`, `PROFISSIONAL_MACROSCOPIA`, `TECNICO_PROCESSAMENTO`, `MEDICO_RESIDENTE`, `PATOLOGISTA_PRECEPTOR`, `RECEPCIONISTA`, `CITOTECNICO` ou `TECNICO_ARQUIVO` chama os endpoints administrativos de anticorpos ou colorações especiais
- **THEN** o servidor responde `403` e não executa a operação

### Requirement: Permissão de consulta de colorações especiais ativas
O endpoint `GET /api/ap/catalogos/coloracoes/ativas` SHALL ser acessível a identidades autenticadas que possuam ao menos uma das permissões `macroscopia:registrar`, `processamento:registrar` ou `ihq:gerenciar_catalogos`, respondendo `403` aos demais perfis.

#### Scenario: Bancadas de Macroscopia e Processamento consultam colorações ativas
- **WHEN** uma identidade com `macroscopia:registrar`, `processamento:registrar` ou `ihq:gerenciar_catalogos` chama `GET /api/ap/catalogos/coloracoes/ativas`
- **THEN** o servidor responde `200` com a lista de colorações especiais ativas

#### Scenario: Perfil sem atuação nas bancadas ou gestão de catálogos
- **WHEN** uma identidade apenas com perfil `RECEPCIONISTA`, `CITOTECNICO` ou `TECNICO_ARQUIVO` chama `GET /api/ap/catalogos/coloracoes/ativas`
- **THEN** o servidor responde `403`
