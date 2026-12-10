## ADDED Requirements

### Requirement: Laudo na ficha restrito ao Arquivo e à Coordenação
O catálogo SHALL conceder `ficha:imprimir_laudo` somente aos perfis `TECNICO_ARQUIVO` e `COORDENACAO_ADMINISTRADOR`. Nenhum outro perfil SHALL recebê-la. Um usuário com vários perfis SHALL recebê-la se um deles for um desses dois. A permissão SHALL ser devolvida junto com as demais permissões do usuário autenticado.

#### Scenario: Técnico do Arquivo
- **WHEN** o usuário `arquivo` (perfil `TECNICO_ARQUIVO`) se autentica
- **THEN** suas permissões incluem `casos:consultar` e `ficha:imprimir_laudo`

#### Scenario: Coordenação
- **WHEN** o usuário `admin` (perfil `COORDENACAO_ADMINISTRADOR`) se autentica
- **THEN** suas permissões incluem `ficha:imprimir_laudo`

#### Scenario: Demais perfis
- **WHEN** um usuário com `RECEPCIONISTA`, `PATOLOGISTA_PRECEPTOR` ou qualquer outro perfil que não seja `TECNICO_ARQUIVO` nem `COORDENACAO_ADMINISTRADOR` se autentica
- **THEN** suas permissões não incluem `ficha:imprimir_laudo`

#### Scenario: Perfil combinado com a Coordenação
- **WHEN** o usuário `recepcao-coordenacao` se autentica
- **THEN** suas permissões incluem `ficha:imprimir_laudo`, concedida pela Coordenação
