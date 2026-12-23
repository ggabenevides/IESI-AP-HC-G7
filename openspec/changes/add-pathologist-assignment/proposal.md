# Proposal: Designação de Patologista pela Coordenação

## Why

Conforme decisão oficial do HC-UFPE em 21/12, a atribuição do patologista responsável por um exame **não** cabe ao técnico do Processamento Técnico, mas exclusivamente à **Coordenação do SAP**, que precisa poder designar ou alterar o patologista em qualquer etapa do fluxo ativo do caso. Enquanto não houver atribuição, o caso deve ficar sinalizado como `"Pendente de designação"` para a Coordenação; o patologista precisa visualizar e filtrar os exames designados a ele na Microscopia e na Aprovação; e a distribuição de exames ativos por patologista precisa compor os indicadores do Painel da Coordenação sem expor dados pessoais de pacientes (RN-05).

## What Changes

- **Persistência enxuta sem nova migração Alembic:**
  - Armazena `patologistaDesignado` (`{"login": string, "nome": string}` ou `null`) dentro do `payload` JSON de `ap_casos` (seguindo o mesmo padrão enxuto de `processamento` em `evolve-technical-processing-hp`), sem alterar o schema SQL.
- **RBAC exclusivo da Coordenação:**
  - Adiciona `Permissao.CASOS_DESIGNAR_PATOLOGISTA = "casos:designar_patologista"` em `src/auth/authorization.py`, concedida **exclusivamente** ao perfil `COORDENACAO_ADMINISTRADOR`.
  - Atualiza a matriz de permissões em `docs/AUTHENTICATION.md` e os testes de acesso por perfil em `tests/test_sector_access_profiles.py`.
- **Novos endpoints em `/api/ap` (Default-Private Router):**
  - `GET /api/ap/patologistas-elegiveis` (`casos:designar_patologista`): lista usuários ativos no banco local (`usuario` + `usuario_perfil`) que possuem o perfil `PATOLOGISTA_PRECEPTOR` ativo, retornando `login` e `nome`.
  - `PATCH /api/ap/casos/patologista` (`casos:designar_patologista`, corpo `{ numeroInterno, patologistaLogin }`): atribui ou altera o patologista responsável em qualquer etapa de um caso ativo (número interno sempre no corpo, nunca na URL). Retorna `422` se `patologistaLogin` for inexistente, inativo ou sem perfil `PATOLOGISTA_PRECEPTOR`; `409` se o caso estiver encerrado/arquivado/devolvido/cancelado; `403` para perfis sem permissão.
  - Grava evento `PATOLOGISTA_DESIGNADO` no histórico do caso (`ap_historico_caso`) e auditoria `NEGOCIO_CLINICO` (`dados_anteriores`, `dados_novos`, `ip_origem`) na mesma transação atômica.
- **Exibição, filtros e Painel da Coordenação (sem PII — RN-05):**
  - `ConsultaCasos.vue` e `DetalheCaso.vue`: exibem o nome do patologista designado ou o selo `"Pendente de designação"`, oferecem filtro rápido de pendentes na consulta para a Coordenação e controle de atribuição/alteração visível apenas para quem possui `casos:designar_patologista`.
  - `microscopy_controller.py`, `FilaMicroscopia.vue` e `FilaAprovacao.vue`: expõem `patologistaDesignado` no contrato da fila e oferecem o filtro **"Designados para mim"** para o patologista, sem impedir a visualização da fila completa nem que outro patologista autorizado assuma ou revise o caso.
  - `painel_controller.py` (`PainelSqliteProvider`) e `PainelCoordenacao.vue`: adicionam o bloco indicador **"Exames ativos por patologista"** (contagem por patologista designado + linha `"Pendente de designação"`), estritamente sem nenhum dado identificável de paciente (RN-05).
- **Testes automatizados:**
  - Nova suíte `tests/test_patologista_designacao.py` cobrindo atribuição e alteração em múltiplas etapas, validações `422`/`409`/`403`, exposição/filtro na Microscopia e Aprovação, indicador sem PII no Painel e atomicidade da auditoria.

## Capabilities

### New Capabilities

- `pathologist-assignment`: designação e alteração do patologista responsável pela Coordenação em qualquer etapa ativa do caso, listagem de patologistas elegíveis, histórico/auditoria atômica, filtro "Designados para mim" na Microscopia/Aprovação e indicador "Exames ativos por patologista" no Painel da Coordenação (sem PII).

### Modified Capabilities

- `sector-access-control`: inclui a permissão `casos:designar_patologista` atribuída exclusivamente a `COORDENACAO_ADMINISTRADOR`.
- `case-search`: inclui exibição do patologista designado / `"Pendente de designação"` e filtro rápido de casos pendentes de designação na consulta de casos.
- `case-detail`: inclui exibição do patologista designado / `"Pendente de designação"` e controle de atribuição/alteração restrito a `casos:designar_patologista`.

## Impact

- **Backend:**
  - `src/auth/authorization.py`, `src/schemas/reception.py`, `src/controllers/reception_controller.py`, `src/routers/reception.py`.
  - `src/controllers/microscopy_controller.py`.
  - `src/providers/implementations/painel_sqlite_provider.py`, `src/controllers/painel_controller.py`.
  - Nenhuma alteração de schema SQL nem migração Alembic.
- **Frontend:**
  - `frontend/src/types/ap.ts`, `frontend/src/services/ap.ts` (HTTP + mock), `frontend/src/stores/casos.ts`, `frontend/src/stores/microscopia.ts`, `frontend/src/stores/painel.ts`.
  - `frontend/src/views/ap/ConsultaCasos.vue`, `frontend/src/views/ap/DetalheCaso.vue`, `frontend/src/views/ap/FilaMicroscopia.vue`, `frontend/src/views/ap/FilaAprovacao.vue`, `frontend/src/views/ap/PainelCoordenacao.vue`.
- **Documentação e Testes:**
  - `docs/AUTHENTICATION.md` (matriz consolidada de permissões).
  - `tests/test_patologista_designacao.py` e `tests/test_sector_access_profiles.py`.
