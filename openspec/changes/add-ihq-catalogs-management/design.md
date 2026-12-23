# Design

## Context

Motivação e escopo de negócio constam em `proposal.md` (decisão oficial do HC-UFPE de 21/12). Estado técnico atual na base:

- **Anticorpos:** a tabela `ap_anticorpos` já existe (`src/models/ap_ihq.py`), criada pela migração `c7d9e2f4a810`, com colunas `id`, `nome` (UNIQUE, `String(80)`), `sigla` (`String(40)`), `descricao` (`Text`), `disponivel_internamente_padrao` (`Boolean`), `ativo` (`Boolean`), `criado_por`, `criado_em`, `atualizado_por`, `atualizado_em`. Hoje `IhqController.obter_bancada()` já lê anticorpos ativos via `IhqSqliteProvider.listar_anticorpos(somente_ativos=True)`, e `IhqController._validar_anticorpos_ativos()` já exige que novos anticorpos adicionados a uma rodada estejam ativos.
- **Colorações especiais:** ainda não possuem tabela; estão fixadas em `CATALOGO_COLORACOES` (`src/helpers/clivagem_helper.py`, 15 itens sem `HE`) e espelhadas em `frontend/src/constants/ap.ts`. `MacroscopiaController` e `ProcessamentoController` leem e validam diretamente contra `CATALOGO_COLORACOES`, `NOMES_COLORACOES`, `COLORACOES_LAMINA` e `NOMES_COLORACOES_LAMINA`.
- **Migrações Alembic:** a revisão `head` atual é `c7a9e2f4b815` (`alembic/versions/c7a9e2f4b815_add_microscopy_opinion_review.py`). Os testes de API (`tests/conftest.py`) iniciam a aplicação com `lifespan`, que cria tabelas via `Base.metadata.create_all` em `development`/`test`/`testing`.
- **RBAC:** `tests/test_ihq_api.py` (linha 259) atualmente verifica que `"ihq:gerenciar_catalogos"` não existe em `Permissao` enquanto o endpoint de catálogos ainda não estava implementado (dívida técnica IHQ-0017).
- **Frontend:** `MascarasTexto.vue` (`/configuracoes/mascaras`) estabelece o padrão visual e estrutural de telas administrativas (`Card`, `Modal`, `Badge`, `Button`, `Alert`, `LoadingIndicator`, busca + checkbox "Mostrar desativadas" + auditoria de atualização). `Tabs.vue` já existe e implementa abas acessíveis com navegação por teclado. `DefaultLayout.vue` agrupa os itens operacionais/administrativos na lista principal (`itensPrincipais`, sem `secao: 'gestao'`) e reserva a seção `"Gestão"` para `Painel da Coordenação`.

## Goals / Non-Goals

**Goals:**
- Persistir colorações especiais em `ap_coloracoes_especiais` mantendo `CATALOGO_COLORACOES` apenas como lista-semente inicial e fallback de compatibilidade.
- Unificar a gestão administrativa dos dois catálogos vivos (`Anticorpos` e `Colorações Especiais`) com fluxo estritamente unidirecional (`Resource -> Provider -> Controller -> Router`), auditoria `CONFIGURACAO` atômica e sem exclusão física.
- Garantir reflexo imediato de novos cadastros e desativações nas bancadas de IHQ, Macroscopia e Processamento (tanto no modo HTTP quanto no modo mock de desenvolvimento), preservando integridade e legibilidade de registros históricos.
- Reutilizar integralmente os componentes do tema Paper (`Tabs.vue`, `Card.vue`, `Modal.vue`, `Badge.vue`, `Button.vue`, `Alert.vue`, `LoadingIndicator.vue`).

**Non-Goals:**
- Expor qualquer endpoint, aba ou fluxo de CRUD para `ap_laboratorios_externos` (a tabela permanece intacta apenas para integridade referencial de `ap_rodadas_ihq.laboratorio_externo_id`).
- Alterar o fluxo de execução de rodadas de IHQ, laudo médico de IHQ ou envio externo.
- Introduzir exclusão física ou reescrita retroativa de cassetes, lâminas ou rodadas já gravados quando um item de catálogo é editado ou desativado.

## Decisions

### 1. Modelo `ApColoracaoEspecial` e reaproveitamento de `ApAnticorpo`
- Criar `src/models/ap_coloracao_especial.py` com a tabela `ap_coloracoes_especiais`:
  - `id`: `Integer`, `primary_key=True`, `autoincrement=True`
  - `codigo`: `String(60)`, `nullable=False`, `unique=True`
  - `nome`: `String(120)`, `nullable=False`, `unique=True`
  - `ativo`: `Boolean`, `nullable=False`, `default=True`
  - `criado_por`: `Text` (JSON `{"login", "nome"}`), `nullable=False`
  - `criado_em`: `String(40)` (ISO-8601), `nullable=False`
  - `atualizado_por`: `Text` (JSON `{"login", "nome"}`), `nullable=False`
  - `atualizado_em`: `String(40)` (ISO-8601), `nullable=False`
- Importar `ApColoracaoEspecial` em `alembic/env.py` e no módulo de provider carregado pelo `lifespan` (`src/main.py`) para garantir registro no `Base.metadata`.
- Reaproveitar `ApAnticorpo` em `src/models/ap_ihq.py` sem alterações de schema.
- **Alternativa descartada:** guardar colorações em `ap_mascaras_texto` ou em tabela genérica `ap_catalogos_itens` polimórfica. Descartada porque anticorpos já têm tabela tipada própria (`ap_anticorpos` com `sigla`, `descricao`, `disponivel_internamente_padrao`) e colorações exigem chave de domínio `codigo` UNIQUE além de `nome` UNIQUE.

### 2. Migração Alembic pós-`c7a9e2f4b815` e seed idempotente no `lifespan`
- Nova migração Alembic com `down_revision = "c7a9e2f4b815"`:
  - `upgrade()` cria `ap_coloracoes_especiais` e executa função auxiliar idempotente `seed_coloracoes_especiais(op.get_bind())` inserindo as 15 colorações de `CATALOGO_COLORACOES` (filtrando explicitamente `codigo != "HE"`, com autoria `{"login": "sistema", "nome": "Carga inicial do sistema"}`) somente quando o código ainda não existe.
  - `downgrade()` remove `ap_coloracoes_especiais`.
  - Não toca `ap_anticorpos`, `ap_laboratorios_externos` nem `ap_rodadas_ihq`, preservando os invariantes validados pelo teste de migração em `tests/test_ihq_api.py`.
- No `lifespan` de `src/main.py` (bloco restrito a `ENVIRONMENT in ("development", "test", "testing")`), chamar `await CatalogoSqliteProvider(session).garantir_coloracoes_iniciais()` para que ambientes iniciados via `Base.metadata.create_all` (como `pytest`) recebam exatamente as mesmas 15 colorações iniciais de forma idempotente.
- **Alternativa descartada:** popular apenas via `lifespan` e deixar a migração vazia. Descartada porque produção usa exclusivamente Alembic (sem `create_all` e sem `lifespan` de dev) e precisa iniciar com as 15 colorações especiais já disponíveis para Macroscopia e Processamento.

### 3. Arquitetura em camadas e injeção de dependências
- **Provider dedicado:** `CatalogoProviderInterface` (`src/providers/interfaces/catalogo_provider_interface.py`) e `CatalogoSqliteProvider` (`src/providers/implementations/catalogo_sqlite_provider.py`), registrados em `src/dependencies.py` via `get_catalogo_provider`.
  - Operações de anticorpos: `listar_anticorpos(incluir_desativados, busca)`, `buscar_anticorpo(id)`, `criar_anticorpo(...)`, `atualizar_anticorpo(...)`.
  - Operações de colorações: `listar_coloracoes(incluir_desativados, busca)`, `buscar_coloracao(id)`, `criar_coloracao(...)`, `atualizar_coloracao(...)`, `garantir_coloracoes_iniciais()`.
  - Busca (`busca`) aplicada de forma tolerante a caixa e acentos (reaproveitando normalização NFD + maiúsculas, padrão já usado em `ihq_controller.py`), filtrando `nome`/`sigla`/`descricao` em anticorpos e `codigo`/`nome` em colorações.
- **Schemas:** `src/schemas/catalogo.py` herdando `PayloadRecepcao` (aliases camelCase):
  - `AnticorpoInput` (`nome`, `sigla`, `descricao`, `disponivel_internamente_padrao = True`)
  - `ColoracaoEspecialInput` (`codigo`, `nome` — usado no `POST`)
  - `AtualizarColoracaoEspecialInput` (`nome` obrigatório e `codigo` opcional — usado no `PUT`, que mantém `codigo` imutável)
  - `SituacaoCatalogoInput` (`ativo: bool`)
- **Controller:** `CatalogoController` (`src/controllers/catalogo_controller.py`) recebendo `CatalogoProviderInterface` e `AsyncSession`.
- **Router:** `src/routers/catalogos.py`, `APIRouter(prefix="/api/ap", tags=["Catálogos técnicos"], dependencies=[Depends(auth_handler.decode_token)])`, registrado em `src/main.py`.
  - Rotas de anticorpos: `GET/POST /api/ap/ihq/catalogos/anticorpos`, `PUT /api/ap/ihq/catalogos/anticorpos/{anticorpo_id}`, `PATCH /api/ap/ihq/catalogos/anticorpos/{anticorpo_id}/situacao`.
  - Rotas de colorações: `GET/POST /api/ap/catalogos/coloracoes`, `GET /api/ap/catalogos/coloracoes/ativas`, `PUT /api/ap/catalogos/coloracoes/{coloracao_id}`, `PATCH /api/ap/catalogos/coloracoes/{coloracao_id}/situacao`.
  - Captura de `IntegrityError` delegando a `_conflito_integridade` (HTTP 409) como proteção contra corrida concorrente.
- **Alternativa descartada:** colocar endpoints de colorações dentro de `src/routers/ihq.py` ou `IhqController`. Descartada porque colorações especiais atendem Macroscopia e Processamento (não IHQ) e `IhqController` já possui ~980 linhas.

### 4. Regras de validação, normalização e unicidade (409 / 422)
- **Normalização de texto livre (`nome`, `sigla`, `descricao`):** `strip()` + colapso de espaços internos múltiplos (`" ".join(valor.strip().split())`) para `nome` e comparação de unicidade `casefold()`. Campos opcionais vazios (`sigla`, `descricao`) viram `None`.
- **Normalização de `codigo` de coloração especial:** `strip()` + colapso de espaços internos para `_` (ou remoção de espaços extras nas extremidades e validação `^[A-Z0-9_]+$` após `upper()`). Especificamente: `codigo_norm = re.sub(r"\s+", "_", codigo.strip()).upper()`; rejeita com `422` se vazio, se contiver caracteres fora de `[A-Z0-9_]` ou se `codigo_norm == "HE"`.
- **Verificação de duplicidade (409):** feita antes da gravação comparando o valor normalizado (`casefold()` para `nome`, `upper()` para `codigo`) contra **todos** os registros da tabela (ativos e desativados), pois o banco possui `UNIQUE` em `ap_anticorpos.nome`, `ap_coloracoes_especiais.codigo` e `ap_coloracoes_especiais.nome`. Assim, uma tentativa duplicada com caixa ou espaços diferentes sempre responde HTTP `409` com `{"detail": "..."}` amigável.
- **Edição de item desativado:** o `PUT` permite corrigir campos (ex.: grafia ou descrição) sem alterar `ativo`, preservando a separação clara entre edição de metadados (`PUT`) e ativação/desativação (`PATCH /situacao`). Em qualquer caso, editar ou desativar nunca modifica rodadas IHQ (`disponibilidade_verificada`), cassetes ou lâminas já gravados.

### 5. Integração com Macroscopia e Processamento (preservação histórica)
- Injetar `catalogo: CatalogoProviderInterface | None = None` em `MacroscopiaController` e `ProcessamentoController` (passado pelos roteadores `src/routers/macroscopia.py` e `src/routers/processamento.py` via `Depends(get_catalogo_provider)`). Caso `catalogo` não seja injetado (ex.: chamadas diretas legadas), mantém fallback para `CATALOGO_COLORACOES`.
- **Helpers puros (`clivagem_helper.py`, `laudo_macroscopia_helper.py`, `processamento_helper.py`):** aceitar parâmetro opcional `nomes_coloracoes: dict[str, str] | None = None` em `resumo_cassete`, `resumo_clivagem_amostra`, `texto_consolidado`, `registro_etapa`, `resumo_laminas` e `registro_etapa_processamento`, usando `NOMES_COLORACOES` / `NOMES_COLORACOES_LAMINA` como padrão retrocompatível.
- **Macroscopia:**
  - `obter_registro` carrega colorações ativas do banco para `catalogoColoracoes` (opções selecionáveis). Para que cassetes antigos com colorações já desativadas exibam o nome correto no `CasseteLinha` e no texto gerado, o controller pode também enriquecer/garantir que códigos já presentes nos cassetes do caso tenham seu nome resolvido (ou o frontend resolve via `catalogoColoracoes` + fallback; melhor: `obter_registro` inclui `catalogoColoracoes` com as colorações ativas — para não poluir o seletor — e na geração do laudo do backend passa o mapa completo de todas as colorações do banco). No `CasseteLinha.vue`, se houver código em `cassete.coloracoesEspeciais` não presente na lista ativa, exibe o código (ou o nome se fornecido num mapa auxiliar `nomesColoracoesHistoricas` / resolvido pelo backend) sem jamais incluir desativadas nas opções de acréscimo.
  - `_campos_cassete` passa a receber `codigos_ativos: set[str]` e `codigos_ja_gravados: set[str] = set()`:
    - `HE` continua recusado com `422`;
    - código novo não presente em `codigos_ativos` (inexistente ou desativado) responde `422`;
    - em `alterar_cassete`, códigos que **já estavam** no cassete anterior são aceitos em `codigos_ja_gravados`, permitindo editar fragmentos ou descrição de um cassete sem forçar a perda de uma coloração desativada posteriormente.
- **Processamento:**
  - `obter_bancada` retorna `catalogoColoracoes` = `[{"codigo": "HE", "nome": "H&E"}, *coloracoes_ativas_do_banco]`.
  - `_criar_lamina` valida `coloracao == "HE"` ou `coloracao in codigos_ativos_do_banco` (`422` se inexistente ou desativada).
  - `_gerar_sugeridas` e `concluir` preservam compatibilidade com qualquer código já gravado nos cassetes/lâminas, passando o mapa completo (ativas + desativadas + `HE`) para `registro_etapa_processamento`.

### 6. RBAC (`src/auth/authorization.py`)
- Reintroduzir `Permissao.IHQ_GERENCIAR_CATALOGOS = "ihq:gerenciar_catalogos"` e associá-la **exclusivamente** a `Perfil.COORDENACAO_ADMINISTRADOR` em `PERMISSOES_POR_PERFIL`.
- Adicionar helper `exigir_alguma_permissao(*permissoes: Permissao)` em `src/auth/authorization.py` (mesma lógica de `exigir_permissao`, validando `any(p.value in identidade["permissions"] for p in permissoes)`) para proteger `GET /api/ap/catalogos/coloracoes/ativas` com `(Permissao.MACROSCOPIA_REGISTRAR, Permissao.PROCESSAMENTO_REGISTRAR, Permissao.IHQ_GERENCIAR_CATALOGOS)`.
- Atualizar `tests/test_ihq_api.py` (linha 259) substituindo a asserção temporária pela verificação de que `ihq:gerenciar_catalogos` existe e pertence exclusivamente a `COORDENACAO_ADMINISTRADOR`.

### 7. Auditoria `CONFIGURACAO` atômica
- Todas as mutações em `CatalogoController` invocam `registrar_auditoria()` na mesma `AsyncSession`, com rollback explícito em caso de exceção (mesmo padrão de `IhqController._auditar_ihq`):
  - `categoria="CONFIGURACAO"`
  - `usuario=responsavel_autenticado(usuario)["login"]`
  - `ip_origem=_ip_origem(request)`
  - Ações padronizadas:
    - Anticorpos: `ANTICORPO_CRIADO`, `ANTICORPO_ALTERADO`, `ANTICORPO_DESATIVADO`, `ANTICORPO_REATIVADO` (`recurso=f"anticorpo:{id}"`)
    - Colorações: `COLORACAO_ESPECIAL_CRIADA`, `COLORACAO_ESPECIAL_ALTERADA`, `COLORACAO_ESPECIAL_DESATIVADA`, `COLORACAO_ESPECIAL_REATIVADA` (`recurso=f"coloracao_especial:{id}"`)
  - `PATCH /situacao` quando o estado já é igual ao solicitado é idempotente (retorna o registro atual sem gerar log redundante, seguindo `MascaraController.alterar_situacao`).

### 8. Frontend (Vue 3 + TypeScript + Serviços HTTP/Mock)
- **Tipos (`frontend/src/types/ap.ts`):**
  - Expandir `AnticorpoCatalogo` com campos opcionais/de auditoria (`criadoPor`, `criadoEm`, `atualizadoPor`, `atualizadoEm`) ou criar `AnticorpoCatalogoItem` / `AnticorpoInput`, e criar `ColoracaoEspecialItem` (`id`, `codigo`, `nome`, `ativo`, `criadoPor`, `criadoEm`, `atualizadoPor`, `atualizadoEm`) e `ColoracaoEspecialInput` (`codigo`, `nome`), mantendo `ColoracaoEspecial` (`codigo`, `nome`) retrocompatível.
- **Serviço (`frontend/src/services/ap/`):**
  - Nova interface `CatalogoService` em `types.ts`, implementação HTTP `catalogoServiceHttp` em `http.ts` e implementação mock `catalogoServiceMock` em `mock/catalogoServiceMock.ts`, exportada como `catalogoService` em `index.ts`.
  - No modo mock, `ihqServiceMock.ts`, `macroscopiaServiceMock.ts` e `processamentoServiceMock.ts` consomem os arrays vivos mantidos em `catalogoServiceMock.ts`, de modo que criar/desativar itens na tela de Catálogos técnicos reflita imediatamente nas bancadas também em `VITE_AP_SERVICE_MODE=mock`.
- **Tela `frontend/src/views/ap/CatalogosTecnicos.vue`:**
  - Rota `/configuracoes/catalogos` (`name: 'Catálogos técnicos'`, `meta: { requiresAuth: true, requiresPermission: 'ihq:gerenciar_catalogos', menu: 'catalogos' }`) em `frontend/src/router/index.ts`.
  - Item `{ chave: 'catalogos', rotulo: 'Catálogos técnicos', para: '/configuracoes/catalogos', icone: TagIcon, requerLogin: true, permissao: 'ihq:gerenciar_catalogos' }` na lista única principal (`itens`, sem `secao: 'gestao'`, logo após `'mascaras'`) em `frontend/src/layouts/DefaultLayout.vue`.
  - Usa `Tabs.vue` com duas abas (`anticorpos`: `"Anticorpos (IHQ)"` e `coloracoes`: `"Colorações especiais"`), cada uma no padrão de `MascarasTexto.vue`: barra com busca, checkbox `"Mostrar desativados"`, botão primário de criação, lista com `Badge` de desativado, metadados de atualização, botões `"Editar"` e `"Desativar"`/`"Reativar"`, e `Modal.vue` com validação clara e exibição de erros HTTP (409/422) via `Alert.vue` e feedback via `vue-toastification`.
- **Consumo imediato nas bancadas:**
  - `MacroscopiaCaso.vue` / `ClivagemMacroscopia.vue`: ao carregar a bancada (ou montar `ClivagemMacroscopia.vue`), consulta `catalogoService.listarColoracoesAtivas()` (fazendo fallback para `bancada.catalogoColoracoes` em caso de falha transitória) para abastecer o seletor com as colorações ativas mais recentes.
  - `ProcessamentoCaso.vue`: ao abrir a bancada, consulta `catalogoService.listarColoracoesAtivas()` e compõe `[{ codigo: 'HE', nome: 'H&E' }, ...ativas]` (com fallback para `bancada.catalogoColoracoes`), mantendo resolução de nomes para lâminas históricas já gravadas.

## Risks / Trade-offs

- **[Edição do `codigo` de uma coloração já usada em cassetes/lâminas antigos]** → Como cassetes e lâminas armazenam o `codigo` em JSON (`coloracoesEspeciais` / `coloracao`), permitir editar `codigo` desvincularia lâminas já gravadas ou permitiria recadastrar o código antigo com outro nome. Mitigação: tornar `codigo` imutável após o `POST` (`PUT /api/ap/catalogos/coloracoes/{id}` responde `422` se `codigo` for enviado com valor diferente do atual e atualiza apenas `nome`), desabilitando o campo `Código` no modal de edição do frontend.
- **[Quebra de testes legados que assumiam lista fixa ou ausência de permissão]** → `tests/test_ihq_api.py:259` falha se não for atualizado quando `ihq:gerenciar_catalogos` for reintroduzida. Mitigação: atualizar explicitamente esse teste no mesmo change e rodar toda a suíte `uv run pytest`.
- **[Divergência entre banco Alembic e `create_all` em testes]** → Se `ap_coloracoes_especiais` só fosse populada pela migração Alembic, os testes existentes de Macroscopia e Processamento (`test_macroscopia_api.py`, `test_processamento_api.py`) falhariam por não encontrar `GIEMSA`, `PAS` etc. Mitigação: executar `garantir_coloracoes_iniciais()` de forma idempotente tanto na migração Alembic quanto no `lifespan` de `development`/`test`/`testing`.
- **[Divergência entre modo HTTP e modo mock no frontend]** → Se `macroscopiaServiceMock` e `processamentoServiceMock` continuassem lendo a constante estática `CATALOGO_COLORACOES`, novos cadastros não refletiriam no modo mock. Mitigação: centralizar o estado mock dos catálogos em `catalogoServiceMock.ts` e consumi-lo nos mocks de IHQ, Macroscopia e Processamento.

## Migration Plan

1. Aplicar a migração Alembic `alembic upgrade head` (revisão encadeada após `c7a9e2f4b815`), que cria `ap_coloracoes_especiais` e popula idempotentemente as 15 colorações especiais iniciais (sem `HE`).
2. Em caso de necessidade de reversão antes de cadastros em produção, executar `alembic downgrade c7a9e2f4b815` (remove `ap_coloracoes_especiais`; `ap_anticorpos`, cassetes, lâminas e rodadas permanecem intactos).
3. Atualizar `docs/desenvolvimento/ihq/DECISOES.md` consolidando a decisão oficial de 21/12 (gestão exclusiva pela Coordenação e exclusão de CRUD de laboratórios externos).
