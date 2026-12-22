## ADDED Requirements

### Requirement: Exibição de impedimento e rejeição da IHQ na aba IHQ
Na aba `#ihq` do detalhe do caso (`/casos/:numero`), quando uma IHQ tiver sido rejeitada/interrompida pela bancada, o cartão do exame SHALL exibir o motivo padronizado, a justificativa (quando informada), o responsável e a data/hora do impedimento, preservando o caso de origem consultável e independente.

#### Scenario: Detalhe do caso exibe rejeição da IHQ sem alterar o HP
- **WHEN** o usuário abre a aba `#ihq` de um caso cuja IHQ foi rejeitada na bancada por `MATERIAL_INSUFICIENTE`
- **THEN** o cartão da IHQ exibe o bloco de impedimento/rejeição com motivo, justificativa, responsável e data/hora
- **AND** a aba Não conformidades também lista o registro vinculado à etapa `IHQ`
