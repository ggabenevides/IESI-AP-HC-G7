## ADDED Requirements

### Requirement: Não conformidade e rejeição na bancada de Processamento
`POST /api/ap/processamento/nao-conformidades` (`processamento:registrar`) SHALL validar schema/enum (`400`), motivo e justificativa de `"OUTROS"` (`422`), ocorrência ativa (`409`) e permissão (`403`), gravando `ap_nao_conformidades`, histórico e auditoria (`NEGOCIO_CLINICO`). Em `RETORNO_MACROSCOPIA`, SHALL criar novo `RASCUNHO` (`versao = 1`) a partir do último concluído (sem alterá-lo) e reatribuir os cassetes ativos à nova ocorrência.

#### Scenario: Retorno por erro à Macroscopia a partir do Processamento
- **WHEN** o técnico registra não conformidade no Processamento com motivo `DIVERGENCIA_CASSETES` e desfecho `RETORNO_MACROSCOPIA`
- **THEN** a ocorrência `PROCESSAMENTO` é encerrada como `DISPENSADA` com código em `RETORNOS`
- **AND** uma nova ocorrência `MACROSCOPIA` `PENDENTE` é aberta com selo "Retorno por erro" (`tipo = "ERRO"`), novo rascunho pré-preenchido a partir do último registro concluído, histórico anterior intacto e cassetes ativos reatribuídos à nova ocorrência para permitir edição e nova conclusão sem exigir criação de cassete extra

#### Scenario: Rejeição do exame na etapa de Processamento
- **WHEN** o técnico registra não conformidade no Processamento com desfecho `REJEITAR_EXAME`
- **THEN** a ocorrência ativa é dispensada, o caso sai da fila ativa (`DEVOLVIDO`) com registro em `ap_nao_conformidades`, histórico e auditoria `NEGOCIO_CLINICO`
- **AND** o cancelamento administrativo formal continua restrito a perfis com `casos:cancelar` (403 sem permissão)

#### Scenario: Motivo `OUTROS` sem justificativa ou etapa já concluída
- **WHEN** o técnico escolhe motivo `OUTROS` sem preencher `justificativa`
- **THEN** o servidor responde 422
- **AND** tentativas após conclusão do Processamento respondem 409

### Requirement: Ação de rejeição e não conformidade em ProcessamentoCaso
Na bancada do Processamento (`/processamento/:numero`), enquanto a ocorrência estiver ativa, a interface SHALL oferecer a ação **"Rejeitar exame / Registrar não conformidade"** usando o componente compartilhado `components/ap/bancada/NaoConformidadeBancada.vue`, com motivos do Processamento, campo **"Justificativa"** sempre visível e seleção entre retorno por erro à Macroscopia e rejeição do exame.

#### Scenario: Abertura do modal na bancada do Processamento
- **WHEN** o técnico clica em "Rejeitar exame / Registrar não conformidade" em um caso HP ativo no Processamento
- **THEN** o modal exibe os motivos provisórios do Processamento, o campo aberto "Justificativa" e os dois desfechos operacionais
