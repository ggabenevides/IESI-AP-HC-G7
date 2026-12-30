## 1. Recebimento por amostra

- [ ] 1.1 Acordar com as Duplas A e C a tabela `ap_recebimentos_amostra`, a situação "Parcial" e a contagem do Painel; registrar no Painel (Dupla C).
- [x] 1.2 Modelo e migração `f6b3d8e1a742` de `ap_recebimentos_amostra`; ida e volta verificadas num banco descartável.
- [x] 1.3 `GET` e `POST /api/ap/macroscopia/recebimento` com seleção, 409 na corrida, histórico e auditoria.
- [x] 1.4 Rascunho, cassetes e conclusão restritos às amostras da pessoa (403 nas alheias; 409 nas não recebidas ou concluídas).
- [x] 1.5 Conclusão por pessoa; a última encaminha o caso ao Processamento.
- [x] 1.6 Fila: "Parcial (n de m)", responsáveis e filtro "Com amostras não recebidas".
- [x] 1.7 Telas: modal de recebimento (fila e bancada), amostras de outra pessoa em cinza e desabilitadas, "Concluir minhas amostras".
- [x] 1.8 Regressão: uma pessoa só (receber todas e `POST /chegadas`); leitura com 7 e com 10 dígitos e com o código do item.
- [x] 1.9 `pytest` (369), `vue-tsc`, `npm run build` e `audit_framework.py` (11/11).
- [ ] 1.10 Transferência de amostra (coordenação, com motivo), após a decisão de quem pode transferir.
- [ ] 1.11 Detalhe do caso: quem recebeu cada amostra fora da linha do tempo (hoje aparece só no histórico).
- [x] 1.12 Conferência visual da fila, do modal (desktop e celular), da bancada dividida, do concluído e do detalhe no navegador (29/12), com as correções da rodada.
- [ ] 1.13 `alembic upgrade head` no deploy.
