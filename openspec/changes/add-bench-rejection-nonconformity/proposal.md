# Proposal

## Why

Nas decisões oficiais do HC-UFPE em 21/12 (alinhadas a `HC5 RF011` / `CARE-RF020`), confirmou-se que um exame pode ser **rejeitado** em qualquer etapa operacional do SAP, usando expressamente a terminologia **"Rejeitado" / "Rejeitar exame"** nas bancadas (em vez de "devolvido"), com seleção de motivo padronizado (+ `"OUTROS"`) acompanhada de um **campo aberto de justificativa sempre visível** na tela.

Atualmente, apenas a bancada de Macroscopia possui registro de não conformidade (`add-macroscopy-return-flow`). As bancadas de **Processamento Técnico (`PT-0006`)** e **Imuno-histoquímica (`IHQ-0007`)** não dispõem de mecanismo para registrar rejeições/impedimentos nem retornar casos com erro de clivagem do Processamento à Macroscopia, nem um componente de modal compartilhado entre as bancadas.

## What Changes

- **Componente compartilhado (`frontend/src/components/ap/bancada/NaoConformidadeBancada.vue`):**
  - Mover e generalizar `NaoConformidadeBancada.vue` de `frontend/src/components/ap/macroscopia/` para `frontend/src/components/ap/bancada/`, preservando intacto o comportamento atual da Macroscopia (incluindo pergunta do AGHU e regra de laudo já registrado).
  - Parametrizar por etapa (`MACROSCOPIA`, `PROCESSAMENTO`, `IHQ`), lista de motivos e opções de desfecho, adotando os rótulos **"Rejeitar exame / Registrar não conformidade"** e exibindo sempre o campo aberto **"Justificativa"** (obrigatório quando motivo = `"OUTROS"`, opcional e aceito nos demais).
- **Processamento Técnico (`PT-0006` — `POST /api/ap/processamento/nao-conformidades`, exige `processamento:registrar`):**
  - Manter lista provisória enxuta e centralizada de motivos no backend (`DIVERGENCIA_CASSETES`, `CASSETE_SEM_IDENTIFICACAO`, `BLOCO_INSUFICIENTE_DANIFICADO`, `LAMINA_INVIAVEL`, `OUTROS`) + `justificativa` aberta (até 2000 caracteres).
  - Suportar dois desfechos:
    1. **Retorno por erro à Macroscopia (`RETORNO_MACROSCOPIA`):** encerra a ocorrência `PROCESSAMENTO` como `DISPENSADA` com código padronizado em `RETORNOS`, abre nova ocorrência `MACROSCOPIA` `PENDENTE` com selo `"Retorno por erro"` (`tipo = "ERRO"`), preserva rascunho/histórico existentes, grava `ap_nao_conformidades` (`etapa = "PROCESSAMENTO"`), histórico e auditoria (`NEGOCIO_CLINICO`).
    2. **Rejeitar exame na etapa (`REJEITAR_EXAME`):** grava `ap_nao_conformidades` (`etapa = "PROCESSAMENTO"`), registra o impedimento/rejeição retirando o caso da fila ativa (`DEVOLVIDO`, sem realizar cancelamento administrativo formal — que continua exclusivo de `casos:cancelar`, respondendo `403` sem permissão), encerra a ocorrência ativa como `DISPENSADA` com código em `RETORNOS`, grava histórico e auditoria (`NEGOCIO_CLINICO`).
- **Imuno-histoquímica (`IHQ-0007` — `POST /api/ap/ihq/nao-conformidades`, exige `ihq:registrar`):**
  - Adicionar `"IHQ_INTERROMPIDA": ("ERRO", "IHQ rejeitada/interrompida")` em `RETORNOS` de `src/helpers/caso_etapa_helper.py` (além dos códigos de erro do Processamento).
  - Manter lista provisória enxuta e centralizada de motivos no backend (`MATERIAL_INSUFICIENTE`, `BLOCO_NAO_LOCALIZADO`, `FALHA_CONTROLE_TECNICO`, `REACAO_INCONCLUSIVA`, `OUTROS`) + `justificativa` aberta (até 2000 caracteres).
  - Gravar `ap_nao_conformidades` (`setor = "IHQ"`, `etapa = "IHQ"`, `codigoInternoIhq`), encerrar rodadas abertas (`CANCELADA`) e dispensar apenas a ocorrência `IHQ` vinculada por `codigo_interno_ihq` em `ap_casos_etapa` com `observacao_retorno("IHQ_INTERROMPIDA", ...)`.
  - Atualizar **somente** `IH-XXXX/26` (encerrando-a com metadados de rejeição/impedimento), **nunca** alterando `ApCaso.status` nem cancelando o caso HP de origem, com histórico e auditoria (`NEGOCIO_CLINICO`).
  - Exibir o impedimento/rejeição na aba `#ihq` de `DetalheCaso.vue` e na faixa somente leitura de `IhqCaso.vue`.
- **Frontend e testes:**
  - Integrar `components/ap/bancada/NaoConformidadeBancada.vue` em `MacroscopiaCaso.vue`, `ProcessamentoCaso.vue` e `IhqCaso.vue`, com suporte HTTP e mock.
  - Criar `tests/test_processamento_nonconformity.py` e `tests/test_ihq_nonconformity.py`, preservando toda a suíte de regressão da Macroscopia.
- **Fora de escopo:**
  - Alteração de permissões de cancelamento administrativo (`casos:cancelar` continua exclusiva da Coordenação).
  - Lista definitiva de motivos do HC (as listas provisórias ficam centralizadas no backend para substituição trivial).
  - Nova tabela SQL ou migração Alembic (reutiliza `ap_nao_conformidades`, `ap_devolucoes`, `ap_casos_etapa`, `ap_exames_ihq.payload` e `audit_logs`).

## Capabilities

### New Capabilities

<!-- Nenhuma nova capability: estende as capabilities existentes das bancadas, de IHQ e do detalhe do caso. -->

### Modified Capabilities

- `technical-processing`: Registro de não conformidade/rejeição na bancada de Processamento (`POST /api/ap/processamento/nao-conformidades`) com dois desfechos (retorno por erro à Macroscopia e rejeição do exame na etapa), motivos provisórios e justificativa aberta.
- `ihq-execution`: Registro de rejeição/impedimento na bancada de IHQ (`POST /api/ap/ihq/nao-conformidades`), encerramento isolado de rodadas e da ocorrência `IHQ` vinculada (`IHQ_INTERROMPIDA`) sem alterar o caso HP de origem.
- `macroscopy-return-flow`: Reaproveitamento do componente compartilhado `components/ap/bancada/NaoConformidadeBancada.vue` com rótulo "Rejeitar exame / Registrar não conformidade" e campo "Justificativa" sempre visível, mantendo intacto o comportamento da Macroscopia.
- `case-detail`: Exibição do impedimento/rejeição da IHQ na aba `#ihq` e das não conformidades de Processamento e IHQ na aba de não conformidades.

## Dependencies

- As capabilities `technical-processing`, `ihq-execution` e `macroscopy-return-flow` ainda não foram arquivadas em `openspec/specs/` (introduzidas pelos changes ativos `add-technical-processing`, `add-ihq-execution` e `add-macroscopy-return-flow`). Este change acrescenta requisitos a essas capabilities (`## ADDED Requirements`) e deve ser arquivado após eles.

## Impact

- **Backend (novos arquivos):** `tests/test_processamento_nonconformity.py`, `tests/test_ihq_nonconformity.py`.
- **Backend (modificações):** `src/helpers/caso_etapa_helper.py`, `src/helpers/processamento_helper.py`, `src/helpers/ihq_helper.py`, `src/schemas/processamento.py`, `src/schemas/ihq.py`, `src/controllers/processamento_controller.py`, `src/controllers/ihq_controller.py`, `src/routers/processamento.py`, `src/routers/ihq.py`, `src/providers/interfaces/ihq_provider_interface.py`, `src/providers/implementations/ihq_sqlite_provider.py`.
- **Frontend (novo/movido):** `frontend/src/components/ap/bancada/NaoConformidadeBancada.vue` (substituindo `frontend/src/components/ap/macroscopia/NaoConformidadeBancada.vue`).
- **Frontend (modificações):** `frontend/src/constants/ap.ts`, `frontend/src/types/ap.ts`, `frontend/src/services/ap/types.ts`, `frontend/src/services/ap/http.ts`, `frontend/src/services/ap/mock/processamentoServiceMock.ts`, `frontend/src/services/ap/mock/ihqServiceMock.ts`, `frontend/src/stores/processamento.ts`, `frontend/src/stores/ihq.ts`, `frontend/src/views/ap/MacroscopiaCaso.vue`, `frontend/src/views/ap/ProcessamentoCaso.vue`, `frontend/src/views/ap/IhqCaso.vue`, `frontend/src/views/ap/DetalheCaso.vue`.
- **Migrações Alembic:** nenhuma migração necessária.
