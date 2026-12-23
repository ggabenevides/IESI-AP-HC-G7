## ADDED Requirements

### Requirement: Rota efetiva e observações técnicas na aba Processamento
Na aba **Processamento** do detalhe do caso (`/casos/:numero`), o registro concluído da etapa SHALL exibir a rota efetiva de processamento (`Histotécnico` ou `Manual`) e, quando preenchida, a observação técnica registrada no Processamento. Quando a observação técnica não tiver sido preenchida, o campo de observação SHALL NOT aparecer vazio no registro.

#### Scenario: Caso concluído com rota ajustada e observação técnica
- **WHEN** o usuário abre a aba Processamento de um caso concluído com rota efetiva `Manual` e observação técnica preenchida
- **THEN** o registro da etapa exibe "Rota de processamento: Manual" e o campo "Observações técnicas" com o texto gravado

#### Scenario: Caso concluído sem observação técnica
- **WHEN** o usuário abre a aba Processamento de um caso concluído sem observação técnica
- **THEN** o registro da etapa exibe a rota efetiva e as lâminas, sem exibir campo de observações técnicas vazio
