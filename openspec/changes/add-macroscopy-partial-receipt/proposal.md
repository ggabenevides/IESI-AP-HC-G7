## Why

Antes do M18, a chegada à Macroscopia (`registrar_chegada`) **assumia o caso inteiro**: uma ocorrência `MACROSCOPIA`, um `responsavel_inicio`, e o registro aberto a qualquer perfil autorizado.

Na visita de 23/12, o SAP explicou três coisas:
- as amostras simples ficam com o técnico, e as complexas com o residente, o staff ou o patologista, às vezes no mesmo caso;
- cada pessoa responde pelas amostras que recebeu;
- os leitores leem só a solicitação (7 dígitos), e a etiqueta de 10 dígitos traz a amostra nos 3 últimos.

Origem: itens M-a, M-b e M-c da consolidação da visita; card M18. Depende do change `evolve-macroscopy-per-sample` (M15 e M17).

## What Changes

- **Leitura com seleção** (`GET /api/ap/macroscopia/recebimento?codigo=`):
  - lista as amostras do caso com quem já recebeu cada uma;
  - a etiqueta de 10 dígitos (ou o código do item `-F`) marca a amostra lida; os 7 dígitos não marcam nenhuma.
- **Recebimento** (`POST /api/ap/macroscopia/recebimento`, `{codigo, amostras}`):
  - grava quem recebeu e quando, com histórico e auditoria (`MACROSCOPIA_RECEBIMENTO_AMOSTRAS`);
  - o primeiro recebimento inicia a ocorrência;
  - amostra já recebida dá 409, inclusive na corrida (unicidade por ocorrência);
  - `amostras: null` recebe todas as livres (“Receber todas” ou “Receber as restantes”).
- **Uma pessoa só continua como antes:** receber todas de uma vez, sem nenhuma recebida, é a chegada do caso inteiro, sem restrição por amostra. `POST /chegadas` continua igual.
- **Edição restrita:** com o caso dividido, cada pessoa altera só as próprias amostras ainda não concluídas:
  - 403 nas amostras de outra pessoa;
  - 409 nas não recebidas ou já concluídas;
  - vale para o rascunho, os cassetes e a conclusão.
- **Rascunho mesclado:** o registro continua um só por ocorrência. A gravação aplica as amostras da pessoa sobre a versão atual, e duas pessoas não se bloqueiam pelo controle de versão.
- **Conclusão por amostra:**
  - “Concluir minhas amostras” valida só as amostras da pessoa e grava o texto delas (M17);
  - a última conclusão fecha o caso e o encaminha ao Processamento, como antes.
- **Fila:**
  - “Parcial (n de m)”, com quem tem as amostras e quantas foram concluídas;
  - filtro “Com amostras não recebidas” (`comNaoRecebidas=true` na API, ou o botão na tela).

## Fora deste change (pendente)

- **Transferência** de amostra entre pessoas pela coordenação, com motivo: falta decidir quem pode transferir (Open Questions). Por ora, uma amostra fica com quem a recebeu até ser concluída.
- **Contagem no Painel** (Dupla C): a API da fila já traz `amostrasRecebidas` e o filtro.
- **Correção do laudo** continua com a permissão `macroscopia:corrigir_laudo`, sem restrição por quem recebeu: o staff corrige o texto do técnico (04/12).

## Capabilities

### Modified Capabilities

- `macroscopy-worklist`: leitura com seleção de amostras e situação parcial na fila.
- `macroscopy-record`: edição e conclusão restritas às amostras de cada pessoa.

## Impact

- **Dados:** tabela nova `ap_recebimentos_amostra` (migração `f6b3d8e1a742`), sem mudança em `ap_casos_etapa`.
- **Backend:**
  - `src/models/ap_registro_macroscopia.py` (`ApRecebimentoAmostra`);
  - provider da Macroscopia (`listar_recebimentos`, `registrar_recebimentos`, `concluir_recebimentos`);
  - `src/controllers/etapa_setor_controller.py`: `_caso_para_chegada`, extraído de `registrar_chegada` sem mudar o comportamento; `ocorrenciaId` no item da fila;
  - `src/controllers/macroscopia_controller.py`, `src/routers/macroscopia.py`, `src/schemas/macroscopia.py`.
- **Frontend:**
  - modal novo `ReceberAmostrasModal.vue`;
  - `FilaSetor.vue` (prop opcional `aoLer`, sem efeito no Processamento), `MacroscopiaFila.vue`, `MacroscopiaCaso.vue`;
  - tipos, serviço HTTP, mock e store.
- **Testes:** `tests/test_macroscopia_recebimento_por_amostra.py`.
