## ADDED Requirements

### Requirement: Rota de cada amostra na bancada do Processamento
`GET /api/ap/processamento/bancada?numero=` SHALL expor `macroscopia.rotasAmostras` com `codigoAmostra`, `numeroAmostra` e `rotaProcessamento` de cada amostra. `macroscopia.rotaProcessamento` SHALL vir preenchida só quando todas as amostras têm a mesma rota.

#### Scenario: Amostras com rotas diferentes
- **WHEN** a macroscopia concluiu a amostra 2 em Histotécnico e a amostra 3 em Manual
- **THEN** a bancada do Processamento traz `macroscopia.rotaProcessamento = null` e `rotasAmostras` com as duas rotas
- **AND** a tela mostra "Amostra 2: Histotécnico · Amostra 3: Manual" como rota sugerida
