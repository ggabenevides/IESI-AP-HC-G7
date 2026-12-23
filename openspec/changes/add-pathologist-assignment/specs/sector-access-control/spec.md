# sector-access-control Specification (Delta)

## ADDED Requirements

### Requirement: Permissão exclusiva da Coordenação para designar patologista
The system SHALL define `Permissao.CASOS_DESIGNAR_PATOLOGISTA = "casos:designar_patologista"` and grant it EXCLUSIVELY to `Perfil.COORDENACAO_ADMINISTRADOR`. No other profile (including `TECNICO_PROCESSAMENTO`, `PATOLOGISTA_PRECEPTOR`, `MEDICO_RESIDENTE` or `RECEPCIONISTA`) SHALL receive this permission.

#### Scenario: Coordenação possui permissão para designar patologista
- **WHEN** um usuário com perfil `COORDENACAO_ADMINISTRADOR` autentica-se no sistema
- **THEN** sua lista efetiva de permissões contém `casos:designar_patologista`

#### Scenario: Nenhum outro perfil operacional recebe permissão de designação
- **WHEN** um usuário com qualquer combinação dos demais 8 perfis (sem `COORDENACAO_ADMINISTRADOR`) autentica-se no sistema
- **THEN** sua lista efetiva de permissões não contém `casos:designar_patologista` e tentativas de chamar `GET /api/ap/patologistas-elegiveis` ou `PATCH /api/ap/casos/patologista` retornam HTTP 403
