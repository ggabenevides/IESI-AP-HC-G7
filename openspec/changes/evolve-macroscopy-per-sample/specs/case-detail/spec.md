## ADDED Requirements

### Requirement: Material por amostra no registro da Macroscopia
Na aba **Macroscopia** do detalhe do caso, o registro concluído SHALL exibir uma vez o campo do material igual em todas as amostras e, por amostra, o que difere, com o rótulo "<campo> (amostra N)".

#### Scenario: Rotas diferentes entre amostras
- **WHEN** o usuário abre o detalhe de um caso cujas amostras 2 e 3 têm rotas diferentes
- **THEN** o registro exibe "Rota de processamento (amostra 2)" e "Rota de processamento (amostra 3)"
