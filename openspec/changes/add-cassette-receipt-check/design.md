# Design

## Context

O Processamento já tem fila, chegada, lâminas por cassete, conclusão (`add-technical-processing`), rota e observações (`evolve-technical-processing-hp`) e não conformidade (`add-bench-rejection-nonconformity`). Os cassetes são itens `BLOCO` em `ap_itens_material`, e o payload de cada um é JSON gravado pela Macroscopia.

## Decisions

### Conferência e falta no payload do cassete, presas à ocorrência
- O cassete guarda duas chaves:
  - `conferencia: {ocorrenciaId, conferidoPor, conferidoEm}`;
  - `falta: {ocorrenciaId, avisadoPor, avisadoEm, observacao}`.
- A bancada considera os registros só quando `ocorrenciaId` é a ocorrência ativa do Processamento, ou a última concluída se não houver ocorrência ativa. Depois de um retorno por erro à Macroscopia, a passagem seguinte confere tudo de novo, sem limpar nada.
- O provider do Processamento mescla essas chaves no JSON bruto (`marcar_cassete`), sem passar pelo mapeamento da Macroscopia. Assim, rótulos legados como "Bloco A" e os demais campos da clivagem ficam como a Macroscopia gravou.
- *Alternativa descartada:* uma tabela `conferencia_cassete`. Exigiria migração, e o PR #25 já mexe na cadeia do Alembic.

### Conferência implícita
- Um cassete com lâmina ativa desta passagem, ou com lâmina legada sem passagem (carga de demonstração), conta como conferido, com `implicita = true`.
- Casos em andamento antes desta mudança continuam sem pedir conferência nova.
- Não é possível desfazer uma conferência implícita.

### Falta não bloqueia o restante
- O aviso de falta grava o evento `CASSETE_FALTANTE` no histórico (setor Processamento) e a auditoria `PROCESSAMENTO_CASSETE_FALTANTE`.
- Os demais cassetes seguem normalmente. A conclusão continua exigindo lâmina em todo cassete, então o caso espera o cassete chegar.
- Quando o cassete chega, conferir grava `CASSETE_RECEBIDO_APOS_FALTA`. A falta continua visível na bancada como histórico da passagem.

### Leitura na chegada
- `registrar_chegada` é estendido no `ProcessamentoController`: se o código lido for de um cassete do caso, ele é conferido na mesma transação, já com o caso assumido.
- A resposta traz `cassetesConferidos`.

### Códigos de resposta
- 400: schema (por exemplo, `codigoCassete` vazio).
- 403: sem `processamento:registrar`.
- 404: cassete de outro caso em desfazer ou falta.
- 409: caso não assumido ou concluído, desfazer com lâmina, falta repetida ou falta de cassete já conferido.
- 422: código lido que não é do caso, lâminas sem conferência.

## Risks / Trade-offs

- O aviso à Macroscopia é passivo, pelo histórico do caso. Uma fila de pendências entre setores fica para quando a equipe decidir o `PT-0014`.
