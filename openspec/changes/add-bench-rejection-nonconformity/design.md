# Design

## Context

Veja [proposal.md](proposal.md) para a motivação de negócio (decisão oficial do HC em 21/12 + `HC5 RF011` / `CARE-RF020`).

No estado atual do repositório:
- A Macroscopia já possui `POST /api/ap/macroscopia/nao-conformidades` (`MacroscopiaController.registrar_nao_conformidade`), `frontend/src/components/ap/macroscopia/NaoConformidadeBancada.vue` e códigos padronizados em `RETORNOS` (`src/helpers/caso_etapa_helper.py`).
- `ProcessamentoController` (`src/controllers/processamento_controller.py`) e `IhqController` (`src/controllers/ihq_controller.py`) compartilham `ReceptionProviderInterface` (`adicionar_nao_conformidade`, `adicionar_devolucao`, `adicionar_historico`, `salvar_caso`) e `CasoEtapaProviderInterface` (`dispensar_ocorrencia`, `abrir_ocorrencia`), mas ainda não oferecem endpoints de não conformidade/rejeição.
- `ReceptionController.cancelar_ihq` já demonstra o padrão de encerramento isolado de `IH-XXXX/26` (cancelando rodadas abertas via `ihq.cancelar_rodadas_abertas` e dispensando a ocorrência `IHQ` vinculada por `codigo_interno_ihq`) sem alterar `ApCaso.status`.

## Goals / Non-Goals

**Goals:**
- Generalizar `NaoConformidadeBancada.vue` para `frontend/src/components/ap/bancada/NaoConformidadeBancada.vue` reutilizado por Macroscopia, Processamento e IHQ, adotando a terminologia **"Rejeitar exame / Registrar não conformidade"** e o campo **"Justificativa"** sempre visível.
- Entregar `POST /api/ap/processamento/nao-conformidades` (`PT-0006`) com dois desfechos (retorno por erro à Macroscopia e rejeição do exame na etapa) mantendo `casos:cancelar` exclusivo para cancelamento administrativo formal.
- Entregar `POST /api/ap/ihq/nao-conformidades` (`IHQ-0007`) com encerramento isolado de `IH-XXXX/26` (rodadas + ocorrência `IHQ` com `IHQ_INTERROMPIDA`) sem nunca alterar `ApCaso.status` nem cancelar o HP de origem.
- Manter listas provisórias de motivos isoladas e triviais de atualizar no backend.

**Non-Goals:**
- Nova tabela SQL ou migração Alembic (reutiliza `ap_nao_conformidades`, `ap_devolucoes`, `ap_casos_etapa`, `ap_exames_ihq.payload` e `audit_logs`).
- Alteração de permissões existentes (`casos:cancelar` permanece exclusiva de `COORDENACAO_ADMINISTRADOR`).

## Decisions

### 1. Códigos padronizados em `src/helpers/caso_etapa_helper.py` (`RETORNOS`)
- **Decisão:** Acrescentar ao dicionário `RETORNOS`:
  - `"RETORNO_ERRO_PROCESSAMENTO": ("ERRO", "Retorno por erro (Processamento)")` — usado na nova ocorrência `MACROSCOPIA` aberta pelo Processamento (para exibir o selo `"Retorno por erro"` na fila da Macroscopia) e na dispensa da ocorrência `PROCESSAMENTO`;
  - `"EXAME_REJEITADO": ("ERRO", "Exame rejeitado")` — usado na dispensa da ocorrência `PROCESSAMENTO` quando o desfecho for rejeição do exame na etapa;
  - `"IHQ_INTERROMPIDA": ("ERRO", "IHQ rejeitada/interrompida")` — usado na dispensa da ocorrência `IHQ` vinculada por `codigo_interno_ihq`.
- **Racional:** Reaproveita integralmente `observacao_retorno()` e `ler_retorno()` já consumidos pelas filas (`FilaSetor.vue`, `IhqFila.vue`) e pelos indicadores, sem alterar o domínio de `status` de `ap_casos_etapa`.

### 2. Listas provisórias de motivos centralizadas no backend
- **Decisão:** Declarar dicionários limpos e fáceis de substituir em helpers dedicados:
  - `MOTIVOS_NC_PROCESSAMENTO` em `src/helpers/processamento_helper.py`:
    - `DIVERGENCIA_CASSETES`: `"Divergência na quantidade de cassetes"`
    - `CASSETE_SEM_IDENTIFICACAO`: `"Cassete sem identificação ou divergente"`
    - `BLOCO_INSUFICIENTE_DANIFICADO`: `"Bloco/tecido insuficiente ou danificado"`
    - `LAMINA_INVIAVEL`: `"Lâmina inviável para análise"`
    - `OUTROS`: `"Outros"`
  - `MOTIVOS_NC_IHQ` em `src/helpers/ihq_helper.py`:
    - `MATERIAL_INSUFICIENTE`: `"Material insuficiente / bloco esgotado"`
    - `BLOCO_NAO_LOCALIZADO`: `"Bloco não localizado ou divergente"`
    - `FALHA_CONTROLE_TECNICO`: `"Falha de controle técnico"`
    - `REACAO_INCONCLUSIVA`: `"Reação inconclusiva"`
    - `OUTROS`: `"Outros"`
- **Validação de `justificativa`:** Sempre aceita (até 2000 caracteres); obrigatória (`422`) quando `motivo == "OUTROS"`. Quando preenchida nos demais motivos, é concatenada na observação/descrição e preservada em `ap_nao_conformidades.descricao` / `observacao`.

### 3. Processamento Técnico (`POST /api/ap/processamento/nao-conformidades`, `processamento:registrar`)
- **Schema (`NaoConformidadeProcessamentoInput` em `src/schemas/processamento.py`):**
  - `numero_interno: str`
  - `motivo: str` (validado contra `MOTIVOS_NC_PROCESSAMENTO`, 422 se inválido)
  - `justificativa: str | None = Field(default=None, max_length=2000)`
  - `desfecho: Literal["RETORNO_MACROSCOPIA", "REJEITAR_EXAME"]`
- **Guarda de estado:** Exige caso existente, tipo atendido (`HP`), não bloqueado e ocorrência `PROCESSAMENTO` ativa (`PENDENTE` ou `EM_ANDAMENTO`); se já concluído ou fora da etapa, responde `409`.
- **Desfecho `RETORNO_MACROSCOPIA` (retorno por erro à Macroscopia):**
  1. Dispensa a ocorrência `PROCESSAMENTO` com `observacao_retorno("RETORNO_ERRO_PROCESSAMENTO", resumo)`.
  2. Abre nova ocorrência `MACROSCOPIA` `PENDENTE` com `observacao_retorno("RETORNO_ERRO_PROCESSAMENTO", resumo)` (preservando rascunho/laudo/histórico anteriores da Macroscopia; `ler_retorno` classifica `tipo = "ERRO"` → selo `"Retorno por erro"`).
  3. Atualiza `caso.status = "EM_MACROSCOPIA"`, `etapaAtual = "MACROSCOPIA"`, `etapaAtualDesde = agora`.
  4. Grava `ap_nao_conformidades` (`setor = "Processamento"`, `etapa = "Processamento"`, `etapaCodigo = "PROCESSAMENTO"`, `desfecho = "RETORNO_MACROSCOPIA"`, `status = "ABERTA"`).
  5. Grava histórico (`NAO_CONFORMIDADE` + `RETORNO_ETAPA`) e auditoria atômica `PROCESSAMENTO_NAO_CONFORMIDADE` (`NEGOCIO_CLINICO`).
- **Desfecho `REJEITAR_EXAME` (rejeitar exame na etapa):**
  1. Dispensa a ocorrência `PROCESSAMENTO` com `observacao_retorno("EXAME_REJEITADO", resumo)`.
  2. Grava `ap_nao_conformidades` (`setor = "Processamento"`, `etapa = "Processamento"`, `etapaCodigo = "PROCESSAMENTO"`, `desfecho = "REJEITAR_EXAME"`, `status = "ABERTA"`, `statusCasoAnterior = "EM_PROCESSAMENTO"`).
  3. Grava registro de saída/rejeição em `ap_devolucoes` (`rejeicaoNaRecepcao = False`, `novaAmostraSolicitada = True`, `situacao = "AGUARDANDO_NOVA_AMOSTRA"`) e atualiza `caso.status = "DEVOLVIDO"` (retirando o caso da fila ativa sem executar cancelamento administrativo formal — `POST /api/ap/casos/cancelamento` permanece restrito a `casos:cancelar`, respondendo `403` sem permissão).
  4. Grava histórico (`NAO_CONFORMIDADE` + `EXAME_REJEITADO`) e auditoria atômica `PROCESSAMENTO_NAO_CONFORMIDADE` (`NEGOCIO_CLINICO`).

### 4. Imuno-histoquímica (`POST /api/ap/ihq/nao-conformidades`, `ihq:registrar`)
- **Schema (`NaoConformidadeIhqInput` em `src/schemas/ihq.py`):**
  - `codigo_interno_ihq: str`
  - `motivo: str` (validado contra `MOTIVOS_NC_IHQ`, 422 se inválido)
  - `justificativa: str | None = Field(default=None, max_length=2000)`
- **Guarda de estado:** Exige exame existente, não encerrado (`not exame_imutavel(exame["status"])`, respondendo `409` se `CANCELADA`/`RETORNADA_MICROSCOPIA`/`RESULTADO_REGISTRADO`) e caso de origem não bloqueado (`STATUS_FORA_DA_FILA` → `409`). Aceita tanto exame `SOLICITADA` quanto `EM_EXECUCAO_INTERNA`/`AGUARDANDO_EXTERNO`/`RESULTADO_RECEBIDO`.
- **Efeitos atômicos (preservando `ApCaso.status` e `etapaAtual` do HP):**
  1. Grava `ap_nao_conformidades` (`casoNumero`, `solicitacaoCodigo`, `tipo = motivo`, `descricao`, `setor = "IHQ"`, `etapa = "IHQ"`, `etapaCodigo = "IHQ"`, `codigoInternoIhq`, `desfecho = "REJEITAR_IHQ"`, `status = "RESOLVIDA"`).
  2. Encerra rodadas abertas de `IH-XXXX/26` via `self.ihq.cancelar_rodadas_abertas(codigo_ihq, agora=agora)`.
  3. Dispensa a ocorrência `IHQ` vinculada por `codigo_interno_ihq` em `ap_casos_etapa` com `observacao_retorno("IHQ_INTERROMPIDA", resumo)` (se existir ativa).
  4. Atualiza **somente** `ap_exames_ihq` (`status = "CANCELADA"`, registrando objeto `impedimento = {motivo, motivoRotulo, justificativa, registradoPor, registradoEm, naoConformidadeId}` no `payload` via novo método `registrar_impedimento_exame` no provider de IHQ). **Nunca** modifica `ApCaso.status` nem `etapaAtual`.
  5. Grava histórico (`NAO_CONFORMIDADE` no caso de origem, `setor = "IHQ"`) e auditoria atômica `IHQ_NAO_CONFORMIDADE` (`NEGOCIO_CLINICO`, `recurso = f"exame_ihq:{codigo_ihq}"`).

### 5. Componente compartilhado `frontend/src/components/ap/bancada/NaoConformidadeBancada.vue`
- **Decisão:** Mover `frontend/src/components/ap/macroscopia/NaoConformidadeBancada.vue` para `frontend/src/components/ap/bancada/NaoConformidadeBancada.vue` e remover o arquivo antigo após atualizar o import em `MacroscopiaCaso.vue`.
- **Props parametrizadas:**
  - `show: boolean`
  - `etapa: 'MACROSCOPIA' | 'PROCESSAMENTO' | 'IHQ'`
  - `identificador: string` (`numeroInterno` ou `codigoInternoIhq`)
  - `opcoesMotivo: { valor: string; rotulo: string }[]`
  - `laudoJaRegistrado?: boolean` (específico da Macroscopia)
  - `registrar: (payload) => Promise<T>` (callback tipado ou evento `@confirmar` / prop `registrar` por etapa)
- **UX padronizada:**
  - Título do modal: `Rejeitar exame / Registrar não conformidade · {{ identificador }}`.
  - Botão de abertura nas bancadas: `Rejeitar exame / Não conformidade`.
  - Campo aberto **`Justificativa`** sempre visível (`Justificativa *` quando `motivo === 'OUTROS'`, `Justificativa (opcional)` nos demais).
  - Na Macroscopia, mantém a pergunta do AGHU e os dois desfechos originais sem regressão.
  - No Processamento, exibe radio entre **"Retorno por erro à Macroscopia"** e **"Rejeitar exame na etapa"** com alerta explicativo de cada desfecho.
  - Na IHQ, exibe alerta explícito informando que apenas o exame `IH-XXXX/26` será rejeitado/interrompido e que o caso HP de origem permanece ativo e independente.
- **`DetalheCaso.vue` (aba `#ihq`):**
  - Exibir o bloco **"IHQ rejeitada / impedimento na bancada"** quando `ihq.impedimento` existir (motivo, justificativa, responsável e data/hora), além de manter o bloco existente de `ihq.cancelamento` para cancelamentos administrativos.
  - Em `constants/ap.ts`, registrar os rótulos dos motivos provisórios de Processamento e IHQ para que `rotuloNaoConformidade(nc)` na aba **Não conformidades** exiba textos legíveis em português.

## Risks / Trade-offs

- **[Mudança de caminho do componente `NaoConformidadeBancada.vue`]** → Verificar todas as referências no frontend (`MacroscopiaCaso.vue` e qualquer outro import) e validar com `npx vue-tsc --noEmit` + `npm run build`.
- **[Alteração futura da lista definitiva de motivos pelo HC]** → Mitigado centralizando `MOTIVOS_NC_PROCESSAMENTO` e `MOTIVOS_NC_IHQ` em helpers puros do backend e espelhando os rótulos em `frontend/src/constants/ap.ts` (com fallback seguro para o próprio código).
- **[Rollback atômico em falha de auditoria]** → Tanto `ProcessamentoController.registrar_nao_conformidade` quanto `IhqController.registrar_nao_conformidade` executam toda a mutação + `registrar_auditoria` na mesma sessão `AsyncSession`, revertendo integralmente em erro.
