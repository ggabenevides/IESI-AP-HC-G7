# Proposal

## Why

Na decisão oficial do HC-UFPE de 21/12, a Coordenação do SAP confirmou a necessidade de manter dois catálogos técnicos vivos sem depender de alterações em código ou deploy: **Anticorpos** (usados na bancada de Imuno-histoquímica) e **Colorações Especiais** (usadas na clivagem da Macroscopia e na geração de lâminas do Processamento, permanecendo H&E implícita). Atualmente, os anticorpos só existem em tabela sem interface nem endpoints administrativos (`ap_anticorpos`) e as colorações especiais estão fixadas em constante no código (`CATALOGO_COLORACOES` em `src/helpers/clivagem_helper.py` e `frontend/src/constants/ap.ts`).

Na mesma reunião, o HC decidiu que o sistema **não** deve fazer distinção entre laboratórios externos (parceria com Fleury interrompida). Portanto, a gestão administrativa de laboratórios externos fica explicitamente fora deste escopo, atendendo o card **IHQ-0006** com foco nos dois catálogos operacionais necessários ao SAP.

## What Changes

- **Persistência de Colorações Especiais e reaproveitamento de Anticorpos:**
  - Criar o modelo `ApColoracaoEspecial` (`ap_coloracoes_especiais`: `id`, `codigo` UNIQUE, `nome` UNIQUE, `ativo`, `criado_por`, `criado_em`, `atualizado_por`, `atualizado_em`) importado em `alembic/env.py`.
  - Criar migração Alembic encadeada após `c7a9e2f4b815` que cria `ap_coloracoes_especiais` e popula de forma idempotente as 15 colorações atuais de `CATALOGO_COLORACOES` (sem `HE`), além de carga inicial idempotente no `lifespan` em ambientes de desenvolvimento/teste.
  - Reaproveitar `ap_anticorpos` existente em `src/models/ap_ihq.py`. Exclusão física (`DELETE`) é proibida em ambos os catálogos; toda desativação é lógica (`ativo = False`).
- **Controle de acesso (RBAC):**
  - Reintroduzir `Permissao.IHQ_GERENCIAR_CATALOGOS = "ihq:gerenciar_catalogos"` em `src/auth/authorization.py`, concedida **exclusivamente** a `COORDENACAO_ADMINISTRADOR`. Perfis sem essa permissão recebem `403` e não veem o item no menu.
  - Permitir leitura das colorações especiais ativas (`GET /api/ap/catalogos/coloracoes/ativas`) aos perfis com `macroscopia:registrar`, `processamento:registrar` ou `ihq:gerenciar_catalogos`.
- **APIs de Gestão e Consulta (Default-Private, Router -> Controller -> Provider):**
  - **Anticorpos (`/api/ap/ihq/catalogos/anticorpos`):** `GET` (com filtros `busca` e `incluirDesativados`), `POST`, `PUT /{id}` e `PATCH /{id}/situacao` protegidos por `ihq:gerenciar_catalogos`.
  - **Colorações Especiais (`/api/ap/catalogos/coloracoes`):** `GET` (com filtros `busca` e `incluirDesativados`), `POST`, `PUT /{id}` e `PATCH /{id}/situacao` protegidos por `ihq:gerenciar_catalogos`, além de `GET /api/ap/catalogos/coloracoes/ativas` para consumo das bancadas.
  - Validação de duplicidade case-insensitive (ignorando espaços extras) retornando HTTP `409` (`{"detail": "..."}`), bloqueio de cadastro de `HE` (`422`) e auditoria `CONFIGURACAO` atômica (`dados_anteriores`, `dados_novos`, `ip_origem`) em todas as mutações.
  - Desativar ou editar qualquer item não altera rodadas de IHQ (`disponibilidade_verificada`), cassetes ou lâminas já gravados.
- **Integração com Macroscopia e Processamento:**
  - `MacroscopiaController` e `ProcessamentoController` passam a validar novas marcações de colorações especiais contra os registros ativos de `ap_coloracoes_especiais`, preservando compatibilidade de leitura e exibição de códigos históricos/desativados já gravados em cassetes e lâminas.
- **Frontend (Vue 3 + TypeScript, padrão `MascarasTexto.vue`):**
  - Nova tela `frontend/src/views/ap/CatalogosTecnicos.vue` na rota `/configuracoes/catalogos` (`requiresPermission: 'ihq:gerenciar_catalogos'`), estruturada com `Tabs.vue` em duas abas: **"Anticorpos (IHQ)"** e **"Colorações especiais"**, com busca, filtro "Mostrar desativados", criar/editar e desativar/reativar.
  - Novo item `"Catálogos técnicos"` na lista única principal do `DefaultLayout.vue` (condicionado a `ihq:gerenciar_catalogos`).
  - `ClivagemMacroscopia.vue`, `ProcessamentoCaso.vue` e serviços HTTP/mock em `frontend/src/services/ap/` passam a consumir as colorações ativas da API, refletindo imediatamente novos cadastros.
- **Fora de escopo:**
  - CRUD ou qualquer distinção administrativa de laboratórios externos (`ap_laboratorios_externos` permanece inalterada no banco apenas para integridade histórica de rodadas existentes).
  - Alterações de fluxo médico/externo de IHQ (`IHQ-0004`, `IHQ-0005`, `IHQ-0007`, `IHQ-0008`, `IHQ-0010`).

## Capabilities

### New Capabilities

- `technical-catalogs`: Gestão auditada e sem exclusão física dos catálogos técnicos vivos de Anticorpos (IHQ) e Colorações Especiais (Macroscopia e Processamento), incluindo persistência de colorações, APIs administrativas e de consulta ativa, e tela de administração com abas.

### Modified Capabilities

- `sector-access-control`: Reintrodução da permissão `ihq:gerenciar_catalogos` concedida exclusivamente a `COORDENACAO_ADMINISTRADOR` e autorização de consulta de colorações ativas para `macroscopia:registrar`, `processamento:registrar` e `ihq:gerenciar_catalogos`.
- `app-navigation`: Inclusão do item `"Catálogos técnicos"` (`/configuracoes/catalogos`) na lista principal do menu lateral, visível somente com `ihq:gerenciar_catalogos`, e guarda da rota no Vue Router.
- `macroscopy-grossing-materials`: Validação e carregamento das colorações especiais da clivagem a partir do catálogo persistido ativo no banco, preservando compatibilidade com códigos já gravados/desativados.
- `technical-processing`: Validação e carregamento das colorações especiais de lâminas a partir do catálogo persistido ativo no banco (mantendo H&E implícita), preservando compatibilidade com códigos já gravados/desativados.

## Dependencies

- As capacidades `macroscopy-grossing-materials` e `technical-processing` ainda não foram arquivadas em `openspec/specs/` (são introduzidas respectivamente pelos changes ativos `add-macroscopy-grossing-materials` e `add-technical-processing`). Este change apenas acrescenta requisitos a essas capacidades e deve ser arquivado após a conclusão/arquivamento desses changes.

## Impact

- **Backend (novos arquivos):** `src/models/ap_coloracao_especial.py`, migração Alembic pós-`c7a9e2f4b815`, `src/providers/interfaces/catalogo_provider_interface.py`, `src/providers/implementations/catalogo_sqlite_provider.py`, `src/schemas/catalogo.py`, `src/controllers/catalogo_controller.py`, `src/routers/catalogos.py`, `tests/test_catalogos_tecnicos.py`.
- **Backend (modificações):** `alembic/env.py`, `src/auth/authorization.py`, `src/dependencies.py`, `src/main.py`, `src/helpers/clivagem_helper.py`, `src/helpers/laudo_macroscopia_helper.py`, `src/helpers/processamento_helper.py`, `src/controllers/macroscopia_controller.py`, `src/controllers/processamento_controller.py`, `src/routers/macroscopia.py`, `src/routers/processamento.py`, `tests/test_ihq_api.py`.
- **Frontend (novos arquivos):** `frontend/src/views/ap/CatalogosTecnicos.vue`, `frontend/src/services/ap/mock/catalogoServiceMock.ts`.
- **Frontend (modificações):** `frontend/src/router/index.ts`, `frontend/src/layouts/DefaultLayout.vue`, `frontend/src/types/ap.ts`, `frontend/src/services/ap/types.ts`, `frontend/src/services/ap/http.ts`, `frontend/src/services/ap/index.ts`, `frontend/src/services/ap/mock/ihqServiceMock.ts`, `frontend/src/services/ap/mock/macroscopiaServiceMock.ts`, `frontend/src/services/ap/mock/processamentoServiceMock.ts`, `frontend/src/views/ap/MacroscopiaCaso.vue`, `frontend/src/components/ap/macroscopia/ClivagemMacroscopia.vue`, `frontend/src/views/ap/ProcessamentoCaso.vue`.
- **Documentação:** `docs/desenvolvimento/ihq/DECISOES.md`.
