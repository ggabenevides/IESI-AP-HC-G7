## ADDED Requirements

### Requirement: Componente compartilhado de rejeição e não conformidade nas bancadas
O modal de não conformidade SHALL residir em `frontend/src/components/ap/bancada/NaoConformidadeBancada.vue`, parametrizado por etapa (`MACROSCOPIA`, `PROCESSAMENTO`, `IHQ`), lista de motivos e desfechos. SHALL adotar o rótulo **"Rejeitar exame / Registrar não conformidade"** e manter o campo aberto **"Justificativa"** sempre visível (obrigatório em `"OUTROS"`), preservando integralmente o comportamento da Macroscopia.

#### Scenario: Macroscopia mantém seu comportamento no componente compartilhado
- **WHEN** o profissional abre "Rejeitar exame / Registrar não conformidade" em `MacroscopiaCaso.vue`
- **THEN** o modal exibe os motivos da Macroscopia, o campo aberto "Justificativa" e a pergunta sobre salvamento no AGHU (ou restrição quando já há laudo registrado), mantendo os desfechos existentes
