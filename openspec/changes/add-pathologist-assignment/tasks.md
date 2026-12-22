# Tasks: Designação de Patologista pela Coordenação

## 1. RBAC, Schemas e Endpoints de Designação (Backend)

- [x] 1.1 Adicionar `Permissao.CASOS_DESIGNAR_PATOLOGISTA = "casos:designar_patologista"` em `src/auth/authorization.py`, concedida exclusivamente a `Perfil.COORDENACAO_ADMINISTRADOR`; atualizar a matriz consolidada em `docs/AUTHENTICATION.md` e os testes de matriz de acesso em `tests/test_sector_access_profiles.py` verificando 200/403 para todos os perfis.
- [x] 1.2 Adicionar schema `DesignarPatologistaInput` (`numeroInterno`, `patologistaLogin`) em `src/schemas/reception.py`, implementar `listar_patologistas_elegiveis()` e `designar_patologista()` em `src/controllers/reception_controller.py` (com validações 404/409/422, atualização de `patologistaDesignado` no `payload` de `ap_casos`, evento `PATOLOGISTA_DESIGNADO` em `ap_historico_caso` e `registrar_auditoria()` em `NEGOCIO_CLINICO` com `dados_anteriores`, `dados_novos` e `ip_origem` na mesma transação atômica) e expor `GET /api/ap/patologistas-elegiveis` e `PATCH /api/ap/casos/patologista` em `src/routers/reception.py` (Default-Private Router, protegidos por `casos:designar_patologista`).

## 2. Filas de Microscopia/Aprovação e Painel da Coordenação (Backend)

- [x] 2.1 Incluir `patologistaDesignado` em `_item_da_fila(caso)` de `src/controllers/microscopy_controller.py` para `GET /api/ap/microscopia/fila` e `GET /api/ap/microscopia/aprovacao/fila`, mantendo a ordenação e a visibilidade completa da fila intactas.
- [x] 2.2 Atualizar `src/providers/implementations/painel_sqlite_provider.py` (extraindo apenas `urgente` e `patologistaDesignado` do `payload`, sem PII) e `src/controllers/painel_controller.py` para retornar `porPatologista` em `GET /api/ap/painel/resumo` com contagem de casos ativos e urgentes por patologista designado mais a entrada `"Pendente de designação"` (sem dupla contagem em casos ativos em múltiplas etapas).
- [x] 2.3 Criar `tests/test_patologista_designacao.py` cobrindo listagem de patologistas elegíveis, atribuição e troca em diferentes etapas ativas, rejeições 422 (login inválido/inativo/sem perfil `PATOLOGISTA_PRECEPTOR`), 409 (caso encerrado/arquivado/devolvido/cancelado) e 403 (perfis sem permissão), exposição em `GET /api/ap/microscopia/fila` e `GET /api/ap/microscopia/aprovacao/fila`, indicador `porPatologista` sem PII em `GET /api/ap/painel/resumo` e auditoria atômica; verificar com `uv run pytest tests/test_patologista_designacao.py tests/test_sector_access_profiles.py tests/test_painel.py`.

## 3. Tipos, Serviços e Stores (Frontend)

- [x] 3.1 Atualizar `frontend/src/types/ap.ts` com `patologistaDesignado?: UsuarioRef | null` em `CasoAp` e `ItemFilaMicroscopia`, e `porPatologista` em `ResumoPainel`; adicionar `listarPatologistasElegiveis()` e `designarPatologista()` nos modos HTTP e mock de `frontend/src/services/ap.ts` e ações correspondentes em `frontend/src/stores/casos.ts` (incluindo filtro `somentePendentesDesignacao`) e `frontend/src/stores/microscopia.ts` (incluindo filtro `somenteMeus`).

## 4. Telas de Consulta, Detalhe do Caso, Filas Médicas e Painel (Frontend)

- [x] 4.1 Atualizar `frontend/src/views/ap/ConsultaCasos.vue` para exibir o patologista designado ou selo `"Pendente de designação"` na tabela e oferecer o filtro rápido **"Pendentes de designação"** (com chip removível) visível apenas para quem possui `casos:designar_patologista`.
- [x] 4.2 Atualizar `frontend/src/views/ap/DetalheCaso.vue` para exibir o patologista designado ou `"Pendente de designação"` e, exclusivamente quando `ativo && authStore.hasPermission('casos:designar_patologista')`, exibir controle para atribuir ou alterar o patologista elegível com atualização imediata do caso e do histórico.
- [x] 4.3 Atualizar `frontend/src/views/ap/FilaMicroscopia.vue` e `frontend/src/views/ap/FilaAprovacao.vue` para exibir a coluna de patologista designado e oferecer o filtro toggle **"Designados para mim"** para patologistas (sem restringir a visualização da fila completa nem bloquear a revisão de qualquer caso).
- [x] 4.4 Atualizar `frontend/src/views/ap/PainelCoordenacao.vue` para exibir o bloco indicador **"Exames ativos por patologista"** (contagem por patologista + `"Pendente de designação"`), estritamente sem dados identificáveis de pacientes.

## 5. Verificação Final e Conformidade

- [x] 5.1 Executar a bateria obrigatória de validação sem regressões: `uv run pytest`, `cd frontend && npx vue-tsc --noEmit && npm run build` e `python audit_framework.py .` (confirmando 11/11 — 100% EXCELENTE), garantindo ausência de migração Alembic e conformidade total com RN-05.
