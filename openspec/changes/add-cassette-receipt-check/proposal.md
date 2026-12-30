# Proposal

## Why

Na visita ao HC em 23/12, o Processamento técnico pediu para conferir os cassetes que chegam da Macroscopia antes de gerar as lâminas (card `PT-0013`). Hoje a bancada gera lâminas para qualquer cassete registrado na clivagem, mesmo que ele não tenha chegado à bancada. Quando falta um cassete, a única saída é a não conformidade (`PT-0006`), que reabre a Macroscopia ou rejeita o exame. As duas saídas são desproporcionais para um cassete que só atrasou ou ficou no rack.

## What Changes

- **Backend (`/api/ap/processamento`, número interno sempre no corpo ou na query):**
  - `GET /bancada` passa a devolver, em cada cassete, `conferencia` (`conferidoPor`, `conferidoEm`, `implicita`) e `falta` (`avisadoPor`, `avisadoEm`, `observacao`). As duas valem só para a passagem atual pelo Processamento.
  - `POST /conferencias` (`processamento:registrar`) confere cassetes de três formas:
    - pela leitura do código (`leitura`);
    - por uma lista (`codigos`);
    - sem nenhum dos dois, todos de uma vez ("Conferir todos").
  - `DELETE /conferencias?numero=&codigo=` desfaz uma conferência feita por engano. Responde 409 se o cassete já tiver lâmina.
  - `POST /conferencias/falta` registra que o cassete não chegou. Grava um evento no histórico do setor Processamento, que avisa a Macroscopia, e uma entrada de auditoria. O caso não é rejeitado nem reaberto. Responde 409 se o cassete já estiver conferido ou com falta avisada.
  - `POST /chegadas`: ler o código de um cassete assume o caso e já confere aquele cassete.
  - `POST /laminas/sugeridas` só gera lâminas para cassetes conferidos. Se nenhum cassete sem lâmina estiver conferido, responde 422. A resposta passa a trazer `pendentesConferencia`.
  - `POST /laminas` responde 422 para cassete não conferido.
  - `POST /conclusao` passa a listar "Confira o cassete X" entre as pendências.
  - A conferência e a falta ficam no `payload` do cassete (`ap_itens_material`), presas ao id da ocorrência. Não há tabela nova nem migração.
- **Frontend (`ProcessamentoCaso.vue`, tipos, serviços HTTP e mock, store):**
  - Os cassetes aparecem agrupados por amostra, com o estado de cada um: Conferido, Aguardando conferência, ou Não recebido · Macroscopia avisada.
  - Campo de leitura do código, "Conferir todos", "Conferir" por cassete, "Avisar falta à Macroscopia" (com observação) e "Desfazer conferência".
  - Acrescentar lâmina só aparece em cassete conferido.
- **Ajuste do `PT-0006`:** cassete faltante deixa de ser motivo para reabrir a Macroscopia e é tratado nesta conferência. O retorno por erro fica reservado a erro de clivagem ou de identificação.

## Fora de escopo

- Cassete que chega depois da conclusão do Processamento (`PT-0014`): depende da Dúvida 4 e do `MIC-0004` (Dupla C).
- Notificação ativa à Macroscopia (fila ou alerta próprio). O aviso fica no histórico do caso, como os demais eventos entre setores.
- Citopatológico (`CG`/`CCV`, `PT-0004`).

## Capabilities

### Modified Capabilities

- `technical-processing`: conferência dos cassetes recebidos, aviso de falta e restrição das lâminas aos cassetes conferidos.
