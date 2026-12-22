## ADDED Requirements

### Requirement: Rejeição e impedimento na bancada de IHQ
`POST /api/ap/ihq/nao-conformidades` (`ihq:registrar`) SHALL aceitar motivo padronizado de IHQ (+ `"OUTROS"`) e `justificativa` (obrigatória para `"OUTROS"`, opcional nos demais). SHALL gravar `ap_nao_conformidades` (`setor = "IHQ"`, `etapa = "IHQ"`), encerrar rodadas abertas, dispensar a ocorrência `IHQ` vinculada por `codigo_interno_ihq` com `IHQ_INTERROMPIDA`, encerrar somente `IH-XXXX/26` sem alterar `ApCaso.status`, e auditar atomicamente (`NEGOCIO_CLINICO`).

#### Scenario: Rejeição de IHQ preserva integralmente o caso HP de origem
- **WHEN** o técnico de IHQ registra não conformidade/rejeição em `IH-0003/26` com motivo `MATERIAL_INSUFICIENTE` e justificativa
- **THEN** o servidor responde 200 encerrando rodadas abertas e dispensando apenas a ocorrência `IHQ` de `IH-0003/26` com `IHQ_INTERROMPIDA`
- **AND** `IH-0003/26` sai da fila ativa da IHQ com o impedimento registrado, enquanto o caso HP de origem mantém seu status e etapa inalterados

#### Scenario: Motivo `OUTROS` sem justificativa, exame encerrado (409) ou sem permissão (403)
- **WHEN** o técnico escolhe motivo `OUTROS` sem justificativa
- **THEN** o servidor responde 422
- **AND** tentativas em IHQ já encerrada/cancelada respondem 409 e perfis sem `ihq:registrar` recebem 403

### Requirement: Ação de rejeição na bancada de IHQ
Na bancada de IHQ (`/ihq/:numero`), enquanto o exame estiver ativo, a interface SHALL oferecer **"Rejeitar exame / Registrar não conformidade"** via `components/ap/bancada/NaoConformidadeBancada.vue`, exibindo os motivos de IHQ, o campo **"Justificativa"** sempre visível e aviso de que o caso HP de origem não é alterado.

#### Scenario: Rejeição acionada na bancada de IHQ
- **WHEN** o técnico aciona "Rejeitar exame / Registrar não conformidade" em `IhqCaso.vue`
- **THEN** o modal solicita motivo de IHQ e justificativa, informa que apenas a IHQ será interrompida e recarrega a bancada em modo somente leitura após confirmação
