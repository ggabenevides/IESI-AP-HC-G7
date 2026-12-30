# Interfaces e Integrações

## 1. Protótipos
* Links para Figma ou diretório /assets.

## 2. Hardware
* Impressoras térmicas e leitores de código de barras.

## 3. Software
* Integração com AGHU. 

### [SCHEMA] Interface de Integração (TypeScript)
```typescript
interface IHospitalApi {
  getPatientData(id: string): Promise<PatientRecord>;
  syncProntuario(data: ProntuarioUpdate): Promise<SyncResponse>;
  checkLdapAuth(credentials: AuthInfo): Promise<AuthStatus>;
}
```

## 4. Telas da Macroscopia e do Processamento

As telas abaixo atendem UC010 (Registrar macroscopia) e UC011 (Gerar e versionar laudo macroscópico), além do processamento técnico que liga a Macroscopia à Microscopia. O número interno do caso contém “/” (ex.: `HP-0009/26`). Por isso, a API o recebe no corpo ou na query, nunca no caminho. Todas as mutações gravam histórico do caso e auditoria na mesma transação.

### 4.1 Fila da Macroscopia (`MacroscopiaFila.vue`, rota `/macroscopia`)

- **Perfis:** `macroscopia:registrar` (profissional da macroscopia e residente; decisão provisória de 09/12 pendente de confirmação do SAP quanto à operação da bancada pelo patologista). **Caso de uso:** UC010.
- **API:** `GET /api/ap/macroscopia/fila?situacao=TODAS|PENDENTE|EM_ANDAMENTO&comNaoRecebidas=`, `GET|POST /api/ap/macroscopia/recebimento` (M18) e `POST /api/ap/macroscopia/chegadas` (`{codigo}`, caso inteiro, mantido para clientes antigos).
- **Conteúdo:**
  - urgentes no topo; em seguida, as solicitações mais antigas;
  - colunas: caso (com o código AGHU e a data da solicitação), paciente, procedimento e material, situação na etapa (aguardando chegada ou em andamento, tempo na etapa e quem assumiu) e ação (Assumir ou Abrir);
  - filtros: situação, busca (número interno, AGHU, prontuário ou nome), “Somente urgentes” e “Com amostras não recebidas”. Os filtros agem sobre a fila já carregada, sem mudar a ordem, e o total mostra “N de M casos”;
  - caso dividido entre pessoas: “Parcial (n de m)”, com quem tem as amostras, quantas foram concluídas e o botão “Receber”.
- **Leitura e recebimento por amostra (`ReceberAmostrasModal.vue`, M18, visita de 23/12):**
  - o campo único aceita a etiqueta AGHU (7 ou 10 dígitos), o número interno ou o código de um item de material (amostra `-F`, cassete `-C`, lâmina `-L`);
  - a leitura abre a lista das amostras do caso. A etiqueta de 10 dígitos ou o código `-F` já marcam a amostra; as recebidas por outra pessoa aparecem em cinza, com o nome e a hora;
  - “Receber as marcadas”, “Receber todas” ou “Receber as restantes”. Receber todas de uma vez, sem nenhuma recebida, assume o caso inteiro, como antes do M18.
- **Selos de retorno:** “Revisão da peça” (retorno técnico, pedido pela Microscopia) e “Regularizado após devolução” (retorno por erro). O motivo aparece na dica do selo.
- A fila genérica é o componente `FilaSetor.vue`, também usado pelo Processamento.

### 4.2 Bancada da Macroscopia (`MacroscopiaCaso.vue`, rota `/macroscopia/:numero`)

- **Perfis:** `macroscopia:registrar` para registrar e `macroscopia:concluir` para concluir. **Casos de uso:** UC010 e UC011.
- **Recebimento por amostra (M18):** com o caso dividido, cada amostra mostra com quem está, e só as da pessoa ficam editáveis. As demais aparecem desabilitadas, e o servidor responde 403 nas alheias e 409 nas não recebidas ou concluídas. “Concluir minhas amostras” fecha as dela; a última conclusão encaminha o caso ao Processamento. O caso ainda não recebido mostra “Receber amostras”.
- **API:**
  - `GET /api/ap/macroscopia/registro?numero=`;
  - `PUT /api/ap/macroscopia/registro` (rascunho, com controle de versão);
  - `POST /api/ap/macroscopia/conclusao`.
- **Cabeçalho (`CabecalhoBancada.vue`):** número interno, urgência, status, paciente, prontuário, solicitação AGHU, procedimento e informações clínicas.
- **Registro, tudo por amostra (M15, visita de 23/12),** com o número e a descrição do AGHU ao lado para evitar troca, na ordem:
  - tipo de material (obrigatório; sugestões ou texto livre), medidas e peso (opcionais);
  - descrição (obrigatória). O botão “Usar máscara” aparece quando há máscara ativa (ver 4.5);
  - clivagem (abaixo);
  - sobra em fixador (Sim ou Não) e rota de processamento (histotécnico, já marcado, ou manual), ambas obrigatórias. “Aplicar histotécnico a todas” marca a rota de todas as amostras; com o caso dividido (M18), vira “Aplicar histotécnico às minhas”.
  - Os campos de mesmo nome do registro trazem o valor consolidado das amostras (lidos pelo Processamento, pela ficha e pelo detalhe); `GET /api/ap/processamento/bancada` traz também `macroscopia.rotasAmostras`.
- **Clivagem (`ClivagemMacroscopia.vue`, dentro do bloco de cada amostra; M16):**
  - API: `POST|PUT|DELETE /api/ap/macroscopia/cassetes`, `POST /api/ap/macroscopia/cassetes/subdivisao` e `POST /api/ap/macroscopia/cassetes/por-amostra`;
  - a letra é a região da amostra, em sequência no caso. “+ subdividir” transforma A em A1 e A2 (A1 mantém o código) e, depois, acrescenta A3…; remover até sobrar uma subdivisão volta à letra simples;
  - fragmentos de 1 a 24 ou “Outros” (até 99); colorações especiais do catálogo, com a H&E implícita. O cassete não tem descrição (a descrição é da amostra); cassetes antigos com descrição ou “Vários” continuam exibidos;
  - amostra sem cassete exige justificativa (material todo em fixador ou insuficiente).
- **Texto do laudo por amostra (M17):** um texto por amostra, gerado do material, da descrição, da clivagem e da sobra, editável antes de concluir e com “Copiar”. A conclusão (`textosLaudo: [{codigoAmostra, texto}]`) é recusada se houver lacuna de máscara pendente. O texto do caso junta todos: número interno no topo e, por amostra na ordem do AGHU, o rótulo e o texto.
- **Depois de concluir:**
  - mostra o texto vigente de cada amostra, com “Copiar” e “Corrigir”, além de “Copiar todas” e “Imprimir/PDF” (o laudo fica guardado no sistema; o texto de cada amostra pode ser colado no campo dela no AGHU, conforme a visita de 23/12). Laudos anteriores ao M17 aparecem como “Laudo do caso (formato anterior)”;
  - “Corrigir”, com `macroscopia:corrigir_laudo` (`POST /api/ap/macroscopia/laudo/versoes`, com `codigoAmostra`, texto, motivo e a versão vigente da amostra): só a amostra escolhida sobe de versão, e o texto do caso ganha uma nova versão. No formato anterior, a correção vale para o texto inteiro, sem `codigoAmostra`. A correção também é recusada se houver lacuna de máscara pendente. O botão “Corrigir laudo” (`macroscopia:corrigir_laudo`) também fica disponível na aba **Macroscopia** do detalhe do caso (`DetalheCaso.vue`), com a escolha da amostra, permitindo a correção pelo patologista sem acesso à bancada;
  - o histórico de versões mostra as diferenças por linha (`HistoricoLaudoMacroscopico.vue`), do texto do caso ou de uma amostra escolhida.
- **Não conformidade (`NaoConformidadeBancada.vue`):**
  - API: `POST /api/ap/macroscopia/nao-conformidades`;
  - o motivo vem da lista padronizada, com texto livre só em “Outros”;
  - a pergunta “A macro já salvou algo neste exame no AGHU?” decide o desfecho: devolver à Recepção (mesma solicitação) ou cancelar o exame (nova solicitação);
  - na devolução, os cassetes daquela macroscopia são descartados, porque a amostra que volta é nova;
  - se o caso já tem laudo da macro (revisão da peça), a pergunta não aparece e o único desfecho é cancelar o exame.
- **Mensagens:** pendências da conclusão listadas por campo; conflito de edição (“alterado por outro usuário”) com opção de recarregar.

### 4.3 Revisão da peça (contrato com a Microscopia)

- **API:** `POST /api/ap/macroscopia/revisoes-peca` (`{numeroInterno, motivo}`), com `macroscopia:solicitar_revisao` (residente e patologista).
- A ocorrência de Microscopia fica dispensada, e o caso volta à fila da Macroscopia com o selo “Revisão da peça”. O botão fica na tela da Microscopia (Dupla C).

### 4.4 Processamento técnico (`ProcessamentoFila.vue` e `ProcessamentoCaso.vue`, rotas `/processamento` e `/processamento/:numero`)

- **Perfis:** `processamento:registrar` e `processamento:concluir` (técnico de processamento).
- **API:**
  - `GET /api/ap/processamento/fila` e `POST /api/ap/processamento/chegadas`;
  - `GET /api/ap/processamento/bancada?numero=`;
  - `POST /api/ap/processamento/laminas/sugeridas`, `POST /api/ap/processamento/laminas` e `DELETE /api/ap/processamento/laminas?numero=&codigo=`;
  - `POST /api/ap/processamento/conclusao`.
- **Conteúdo:**
  - card “Da macroscopia”, com rota, sobra em fixador e clivagem;
  - lâminas por cassete, com rótulo `A.1` e coloração. “Gerar lâminas sugeridas” cria a H&E e as colorações especiais marcadas na clivagem. É possível acrescentar e remover lâminas;
  - “Concluir e encaminhar à Microscopia” exige ao menos uma lâmina por cassete; sem cassetes registrados na macro, a tela avisa e o botão fica desabilitado.

### 4.5 Máscaras de texto (`MascarasTexto.vue`, rota `/configuracoes/mascaras`)

- **Perfil:** `mascaras:gerenciar` (coordenação). **Caso de uso:** UC035 (Gerenciar máscaras), em apoio a UC010.
- **API:**
  - `GET|POST /api/ap/mascaras`, `PUT /api/ap/mascaras/{id}` e `PATCH /api/ap/mascaras/{id}/situacao`;
  - na bancada: `GET /api/ap/macroscopia/mascaras` (só as ativas).
- **Conteúdo:**
  - lista com busca por nome ou tipo de material e a opção de mostrar as desativadas;
  - formulário com nome, tipo de material e texto, e pré-visualização dos campos gerados pelas lacunas;
  - desativar ou reativar, sem exclusão.
- **Lacunas:** `{{nome}}` gera um campo a digitar; `{{nome: opção 1 | opção 2}}` gera uma lista de escolha.
- **Na bancada (`AplicarMascaraModal.vue`):** as máscaras do tipo de material informado aparecem primeiro. O modal mostra os campos das lacunas e o texto montado, que é copiado para a descrição. Editar a máscara depois não altera registros existentes.
