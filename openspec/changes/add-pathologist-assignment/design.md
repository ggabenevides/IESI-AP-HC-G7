# Design: Designação de Patologista pela Coordenação

## Context

Veja `proposal.md` para a decisão oficial do HC-UFPE (21/12) e os arquivos em `specs/` para os contratos comportamentais.

Situação atual do código:
- `ap_casos` armazena o agregado de cada caso em JSON (`payload`) + colunas indexadas (`numero_interno`, `tipo_exame`, `status`, `data_entrada`). O incremento anterior (`evolve-technical-processing-hp`) já utiliza campos enxutos dentro de `payload` sem necessidade de migração Alembic.
- `usuario`, `perfil` e `usuario_perfil` (`src/models/usuario_perfil.py`) mantêm o cadastro local de usuários ativos e seus perfis ativos (incluindo `PATOLOGISTA_PRECEPTOR`).
- `ReceptionController` (`src/controllers/reception_controller.py`) já possui `STATUS_CASO_BLOQUEADOS` (`DEVOLVIDO`, `CANCELADO`, `LAUDO_CONCLUIDO`, `EM_ARQUIVAMENTO`, `ARQUIVADO`), `adicionar_historico(...)`, `atualizar_caso(...)` e `registrar_auditoria(...)` na mesma sessão transacional.
- `MicroscopyController` (`src/controllers/microscopy_controller.py`) projeta `_item_da_fila(caso)` para `GET /api/ap/microscopia/fila` e `GET /api/ap/microscopia/aprovacao/fila`.
- `PainelSqliteProvider` (`src/providers/implementations/painel_sqlite_provider.py`) lê `ApCaso.numero_interno`, `ApCaso.tipo_exame`, `ApCaso.status` e `ApCaso.payload` — hoje extraindo apenas `urgente` e descartando o restante do payload para garantir ausência de PII (RN-05).

## Goals / Non-Goals

**Goals:**
- Persistir `patologistaDesignado` (`{"login", "nome"}` ou `null`) no `payload` de `ap_casos` sem nova migração Alembic.
- Garantir governança estrita de RBAC: `Permissao.CASOS_DESIGNAR_PATOLOGISTA` exclusiva de `COORDENACAO_ADMINISTRADOR`.
- Validar contra o banco local (`usuario` + `usuario_perfil` + `perfil`) que apenas usuários ativos com perfil `PATOLOGISTA_PRECEPTOR` ativo podem ser designados.
- Manter rastreabilidade completa (evento `PATOLOGISTA_DESIGNADO` em `ap_historico_caso` + auditoria `NEGOCIO_CLINICO` com `dados_anteriores`, `dados_novos` e `ip_origem` na mesma transação atômica).
- Expor o indicador **"Exames ativos por patologista"** no Painel da Coordenação sem violar a regra de zero PII de pacientes (RN-05).

**Non-Goals:**
- Não alterar schema SQL nem criar migração Alembic.
- Não impedir que outro patologista autorizado abra ou revise um caso designado a um colega (a designação organiza a carga de trabalho e o filtro pessoal, sem criar trava rígida que bloqueie cobertura/plantão).
- Não expor o controle de designação na bancada de Processamento Técnico (decisão explícita de 21/12).

## Decisions

### 1. Persistência em `ap_casos.payload` (`patologistaDesignado`)
- **Decisão:** Armazenar a chave opcional `"patologistaDesignado": {"login": str, "nome": str} | None` no JSON `payload` de `ap_casos`. Casos legados sem essa chave são tratados como `None` (`"Pendente de designação"`).
- **Alternativa considerada:** Criar coluna `patologista_designado_login` via migração Alembic. Rejeitada para manter consistência com a diretriz enxuta do escopo (sem nova migração Alembic) e com o padrão adotado em `evolve-technical-processing-hp`.

### 2. Consulta de patologistas elegíveis via camada Provider/Controller
- **Decisão:** Adicionar método `listar_patologistas_elegiveis()` e `buscar_patologista_elegivel(login)` (ou query SQLAlchemy na sessão do `ReceptionController` / `ReceptionSqliteProvider`) fazendo `JOIN` entre `Usuario`, `UsuarioPerfil` e `Perfil`, filtrando `Usuario.ativo.is_(True)`, `Perfil.codigo == Perfil.PATOLOGISTA_PRECEPTOR.value` e `Perfil.ativo.is_(True)`, ordenando por `Usuario.nome`.
- **Normalização de login:** Normalizar `patologistaLogin` com `.strip().lower()` para comparação com `Usuario.login_institucional`.
- **Rota no router `src/routers/reception.py`:** Registrar `GET /api/ap/patologistas-elegiveis` e `PATCH /api/ap/casos/patologista` **antes** da rota catch-all `GET /api/ap/casos/{numero:path}` (por clareza e segurança de roteamento), recebendo `numeroInterno` sempre no corpo JSON (`DesignarPatologistaInput` em `src/schemas/reception.py`), nunca na URL.

### 3. Regras de validação, histórico e auditoria atômica
- **Decisão:** Em `ReceptionController.designar_patologista(numero_interno, patologista_login, usuario, ip_origem)`:
  1. Carrega o caso via `self.provider.obter_caso(normalizar_codigo(numero_interno))`; se não existir → HTTP `404`.
  2. Se `caso["status"] in STATUS_CASO_BLOQUEADOS` (`DEVOLVIDO`, `CANCELADO`, `LAUDO_CONCLUIDO`, `EM_ARQUIVAMENTO`, `ARQUIVADO`) → HTTP `409`.
  3. Valida `patologista_login` contra usuários ativos com perfil `PATOLOGISTA_PRECEPTOR` ativo; se inválido/inexistente/inativo/sem perfil → HTTP `422`.
  4. Captura `anterior = caso.get("patologistaDesignado")` e monta `novo = {"login": patologista["login"], "nome": patologista["nome"]}`.
  5. Atualiza `caso["patologistaDesignado"] = novo` via `self.provider.atualizar_caso(...)`.
  6. Adiciona evento imutável em `ap_historico_caso` com `evento = "PATOLOGISTA_DESIGNADO"`, `titulo = "Patologista designado"` (ou `"Patologista alterado"` quando já havia anterior) e descrição indicando o profissional designado (e anterior, se houver).
  7. Chama `registrar_auditoria(self.session, usuario=..., categoria="NEGOCIO_CLINICO", acao="DESIGNAR_PATOLOGISTA", recurso=f"caso_ap:{numero}", dados_anteriores={"patologistaDesignado": anterior}, dados_novos={"patologistaDesignado": novo}, ip_origem=ip_origem)` e faz `await self.session.commit()` (com `rollback()` em exceção).

### 4. Projeção na Microscopia e Aprovação
- **Decisão:** Em `src/controllers/microscopy_controller.py`, incluir `"patologistaDesignado": caso.get("patologistaDesignado")` em `_item_da_fila(caso)`. No frontend (`stores/microscopia.ts`, `FilaMicroscopia.vue`, `FilaAprovacao.vue`), adicionar `somenteMeus: boolean` em `FiltrosFila` e o botão toggle **"Designados para mim"** visível para usuários com perfil `PATOLOGISTA_PRECEPTOR` (ou `microscopia:revisar_parecer`), além da coluna **Patologista** na tabela.

### 5. Agregação sem PII no Painel da Coordenação
- **Decisão:**
  - Em `PainelSqliteProvider.listar_casos()`, extrair do `payload` **apenas** `urgente` e `patologistaDesignado` (`{"login", "nome"}` ou `None`), descartando todo o resto do payload (RN-05).
  - Em `PainelController.resumo()`, para cada caso ativo (mesma regra de `totais["ativos"]`, evitando dupla contagem quando o caso está em Microscopia + IHQ simultaneamente), acumular em `porPatologista`:
    - Se `patologistaDesignado` preenchido: agrupa por `login` com `{ login, nome, ativos, urgentes }`.
    - Se `None`: acumula em entrada fixa `{ login: null, nome: "Pendente de designação", ativos, urgentes }`.
  - Ordenação: patologistas designados por maior `ativos` (desempate alfabético por `nome`), mantendo `"Pendente de designação"` sempre em destaque no topo ou no fim da tabela (`PainelCoordenacao.vue`) quando `ativos > 0` (ou sempre visível para dar visibilidade imediata de pendências).
  - O contrato retornado adiciona `"porPatologista": list[dict]` ao JSON de `GET /api/ap/painel/resumo`, sem nenhum dado de paciente nem número de caso.

### 6. UI em `ConsultaCasos.vue` e `DetalheCaso.vue`
- **ConsultaCasos.vue:**
  - Adiciona coluna **Patologista** exibindo `patologistaDesignado.nome` ou badge `"Pendente de designação"` (para casos ativos sem designação; casos encerrados/cancelados sem designação mostram `—`).
  - Adiciona botão toggle **"Pendentes de designação"** visível apenas quando `authStore.hasPermission('casos:designar_patologista')`, filtrando `casoEstaAtivo(c.status) && !c.patologistaDesignado`.
- **DetalheCaso.vue:**
  - Exibe **Patologista designado** no cabeçalho/resumo (nome ou badge `"Pendente de designação"` quando ativo).
  - Quando `ativo && authStore.hasPermission('casos:designar_patologista')`, exibe botão/seletor compacto (**Designar patologista** / **Alterar patologista**) que carrega `GET /api/ap/patologistas-elegiveis` sob demanda e dispara `PATCH /api/ap/casos/patologista`, atualizando o caso e o histórico.
  - Em modo mock (`frontend/src/services/ap.ts`), implementa `listarPatologistasElegiveis()` e `designarPatologista()` para que o DemoDay em modo mock funcione de ponta a ponta.

## Risks / Trade-offs

- **[Risk] Contagem duplicada no Painel quando um caso está ativo em duas etapas simultâneas (ex.: Microscopia + IHQ)** → Mitigação: contabilizar `porPatologista` exatamente no mesmo ponto em que `totais["ativos"] += 1` (uma vez por caso distinto ativo).
- **[Risk] Desincronização de `docs/AUTHENTICATION.md` ou falha nos testes de matriz RBAC (`test_sector_access_profiles.py`)** → Mitigação: incluir tarefas explícitas para atualizar `docs/AUTHENTICATION.md` e expandir `tests/test_sector_access_profiles.py` validando `200` para `COORDENACAO_ADMINISTRADOR` e `403` para todos os demais perfis nos novos endpoints.
- **[Risk] Exposição acidental de PII no Painel** → Mitigação: `PainelSqliteProvider` continua projetando apenas campos estritamente não pessoais (`urgente` e `patologistaDesignado`), e `tests/test_patologista_designacao.py` validará explicitamente que nenhum nome de paciente, prontuário ou código AGHU aparece em `GET /api/ap/painel/resumo`.
