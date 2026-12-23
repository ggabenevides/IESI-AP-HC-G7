## ADDED Requirements

### Requirement: Documentos PDF das rodadas na aba IHQ
Na aba `#ihq` do detalhe do caso (`/casos/:numero`), cada rodada que possua documentos ativos anexados SHALL listar o nome e os metadados do PDF anexado. Para perfis com permissão `documentos:consultar`, a aba SHALL oferecer botão autenticado para abrir ou baixar o PDF via API (`/api/ap/documentos/{id}/download`). Perfis sem `documentos:consultar` (como Recepção e Arquivo) SHALL NOT ver o botão de abertura/download do PDF, permanecendo protegidos por 403 no backend.

#### Scenario: Usuário autorizado abre PDF do resultado externo na aba IHQ
- **WHEN** um patologista, residente, técnico de IHQ ou administrador abre a aba `#ihq` de um caso com rodada externa concluída com PDF
- **THEN** a rodada exibe o documento anexado e o botão para abrir/baixar o PDF mediante requisição autenticada

#### Scenario: Recepção ou Arquivo visualiza a aba IHQ sem acesso ao PDF
- **WHEN** um usuário com perfil `RECEPCIONISTA` ou `TECNICO_ARQUIVO` abre a aba `#ihq` do mesmo caso
- **THEN** o botão de abertura/download do PDF não é exibido
- **AND** uma chamada direta a `GET /api/ap/documentos/{id}/download` responde 403
