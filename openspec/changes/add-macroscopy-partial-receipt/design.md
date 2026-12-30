## Decisions

### 1. Uma ocorrência por caso, responsável por amostra
Uma ocorrência `MACROSCOPIA` por amostra mudaria o painel, a linha do fluxo e o retorno por erro (PT-0006), que esperam uma ocorrência por caso. O recebimento por amostra fica abaixo da ocorrência, numa tabela própria. O `responsavel_inicio` da ocorrência passa a ser informativo: é quem recebeu primeiro.

### 2. Tabela `ap_recebimentos_amostra`
A tabela guarda caso, ocorrência, código da amostra, quem recebeu e quando, e quem concluiu e quando. Unicidade: `(caso_etapa_id, codigo_amostra)`.
- Usamos tabela própria, e não o payload do item `AMOSTRA` (`ap_itens_material`), porque o item nasce na Recepção e é da Dupla A.
- A tabela também permite contar, para o Painel, sem ler JSON.
- A unicidade resolve a corrida: a segunda pessoa recebe 409.

### 3. Sem linhas, o caso é compartilhado, como antes
Um caso sem linhas de recebimento está numa de duas situações: ainda não chegou, ou foi recebido inteiro (`POST /chegadas`, ou todas as amostras marcadas de uma vez). Nos dois, vale a regra de antes: qualquer perfil autorizado retoma o rascunho. A restrição por amostra só existe quando o caso foi dividido. Assim, o fluxo comum de uma pessoa não muda, e os casos em andamento no deploy continuam funcionando.

### 4. Rascunho único, mesclado por amostra
O registro continua um por ocorrência (`ap_registros_macroscopia.caso_etapa_id` é único).
- Com o caso dividido, a gravação aplica do formulário só as amostras editáveis pela pessoa e mantém as demais como estão gravadas.
- A gravação usa a versão atual, sem 409 por alterações de outra pessoa.
- Uma amostra alheia diferente da gravada dá 403; ausente ou igual, é ignorada.
- Custo: duas abas da mesma pessoa no mesmo caso dividido não se protegem entre si pelo controle de versão. A última gravação vale.

### 5. Conclusão por pessoa; a última encaminha
- A conclusão valida as pendências só das amostras da pessoa.
- O texto de cada amostra fica no rascunho (`textoLaudo` do item), e as linhas de recebimento recebem `concluida_em`.
- Quando não falta ninguém, a conclusão é a de sempre: retrato dos cassetes, texto do caso, versão do laudo, fim da ocorrência e Processamento.
- As amostras já concluídas entram com o texto que cada pessoa gravou. A chave `textoLaudo` sai do registro concluído.
- O caso só sai da Macroscopia com todas as amostras concluídas, porque o Processamento recebe o caso inteiro até a PT-0013.

### 6. Retornos recomeçam o recebimento
A revisão da peça e o retorno por erro abrem uma ocorrência nova, sem linhas. O caso é recebido de novo, inteiro ou por amostra. O card sugeria devolver as amostras aos mesmos responsáveis; não copiamos porque:
- a revisão da peça costuma ser feita por outra pessoa (patologista);
- na devolução, a amostra que volta é nova.

O histórico mostra quem recebeu cada amostra antes.

### 7. Correção do laudo sem restrição por amostra
`POST /laudo/versoes` continua exigindo só `macroscopia:corrigir_laudo`. A correção pelo staff do texto feito pelo técnico é o fluxo documentado (04/12) e fica auditada com a amostra.

## Risks / Trade-offs

- **Amostra presa:** sem transferência, uma amostra recebida por quem saiu do turno só é concluída por essa pessoa. A mitigação é a transferência pela coordenação, que depende de decisão.
- **Mock:** o mock espelha recebimento, mescla e conclusão parcial, mas não barra cassetes de outra pessoa; a tela os desabilita.
- **Migração:** o deploy precisa de `alembic upgrade head` (`f6b3d8e1a742`, depois de `e5a2c7d9b431` do M17).

## Open Questions

- Cada amostra segue ao Processamento quando concluída, ou o caso espera todas? Esta implementação espera todas.
- Quem pode transferir uma amostra: só a coordenação, ou a própria pessoa?
- O recebimento na Macroscopia substitui o protocolo de saída da Recepção, ou os dois coexistem?
- As letras dos cassetes recomeçam por amostra? (Questão do M16, ainda em aberto.)
