## MODIFIED Requirements

### Requirement: Provedor fictício de solicitações somente em desenvolvimento

O backend SHALL fornecer solicitações fictícias por um provedor de desenvolvimento/testes substituível pela interface de provider. O provedor SHALL permitir simular indisponibilidade com erro 503. O sistema SHALL NOT usar fixture como dado do AGHU em produção, realizar conexão real com AGHU nesta mudança ou alternar silenciosamente para o mock quando uma fonte falhar. A carga inicial SHALL vir da fixture fictícia ou do CSV do AGHU (`AP_REQUEST_FIXTURE=demo|minimal|csv`).

#### Scenario: Consulta no ambiente de desenvolvimento

- **WHEN** o ambiente de desenvolvimento/testes seleciona o provedor fictício
- **THEN** a API lê solicitações fictícias do APP_DB inicializadas por fixture idempotente
- **AND** alterações operacionais não são sobrescritas a cada inicialização

#### Scenario: Fixture selecionada em produção

- **WHEN** a aplicação está em produção e a configuração seleciona o provedor fictício
- **THEN** a inicialização falha fechada ou as operações dependentes são recusadas com erro explícito
- **AND** nenhum dado fictício é apresentado como dado institucional

#### Scenario: Carga inicial a partir do CSV do AGHU

- **WHEN** o ambiente de desenvolvimento/testes usa `AP_REQUEST_FIXTURE=csv` com um arquivo legível em `SOLICITACAO_CSV_PATH`
- **THEN** o APP_DB recebe as solicitações do CSV agrupadas por `<codigoSolicitacao>:<tipoExame>`, cada grupo com suas amostras, em `AGUARDANDO_RECEBIMENTO`
- **AND** itens cuja sigla não pertence à Anatomia Patológica são descartados
- **AND** são semeadas no máximo `AP_CSV_SEED_LIMITE` solicitações distintas, as mais recentes, a partir de `AP_CSV_SEED_DATA_INICIO` quando informada

#### Scenario: Reinício com carga do CSV

- **WHEN** o backend é reiniciado com `AP_REQUEST_FIXTURE=csv` sobre um APP_DB já semeado
- **THEN** nenhum grupo é duplicado
- **AND** o estado local de grupos já existentes, como um recebimento, é preservado

#### Scenario: CSV ausente ou ilegível

- **WHEN** `AP_REQUEST_FIXTURE=csv` e o arquivo de `SOLICITACAO_CSV_PATH` não existe ou não pode ser lido
- **THEN** a inicialização falha com mensagem que identifica o problema e o caminho configurado
- **AND** o sistema não carrega a fixture fictícia no lugar

#### Scenario: Configuração inválida da carga do CSV

- **WHEN** `AP_REQUEST_FIXTURE` não é `demo`, `minimal` ou `csv`, `AP_CSV_SEED_LIMITE` não é inteiro positivo ou `AP_CSV_SEED_DATA_INICIO` não está no formato `AAAA-MM-DD`
- **THEN** a validação de configuração falha na inicialização com mensagem explícita
