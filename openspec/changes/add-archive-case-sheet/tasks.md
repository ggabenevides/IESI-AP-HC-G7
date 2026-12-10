## 1. Permissão do laudo na ficha (backend)

- [x] 1.1 Adicionar `Permissao.FICHA_IMPRIMIR_LAUDO = "ficha:imprimir_laudo"` em `src/auth/authorization.py` e concedê-la somente a `TECNICO_ARQUIVO` e `COORDENACAO_ADMINISTRADOR`; verificar lendo o catálogo que nenhum outro perfil a recebe
- [x] 1.2 Cobrir em `tests/test_sector_access_profiles.py`: `arquivo`, `admin` e `recepcao-coordenacao` recebem a permissão; os demais usuários mock não recebem; verificar com `pytest tests/test_sector_access_profiles.py`
- [x] 1.3 Acrescentar a linha `ficha:imprimir_laudo` (colunas Arquivo e Coord./Admin) na tabela de permissões de `docs/desenvolvimento/microscopia/ESTADO-ATUAL.md`; verificar que a tabela continua com as 9 colunas de perfil

## 2. Páginas novas da ficha (frontend)

- [x] 2.1 Extrair os estilos da folha, dos blocos, títulos, rótulos e tabela de `FichaTrabalho.vue` para `frontend/src/components/ap/ficha.css` sem mudar valores, e criar `FichaCabecalho.vue` e `FichaRodape.vue` para as páginas novas; verificar que a ficha de trabalho fica idêntica à atual na pré-visualização
- [x] 2.2 Criar `FichaHistorico.vue` (props `caso`, `emitidaEm`): tabela com os eventos em ordem crescente, colunas Data/hora, Setor, Evento com descrição, Responsável; verificar com `npx vue-tsc --noEmit` em `frontend/`
- [x] 2.3 Criar `FichaLaudo.vue` (props `caso`, `emitidaEm`): campos do último registro `APROVACAO`, texto do laudo e "Validado por … em …"; verificar com `npx vue-tsc --noEmit`
- [x] 2.4 Em `PrintPreview.vue`, renderizar para a ficha a folha de trabalho, a de histórico e, com a prop opcional `incluirLaudo` e registro `APROVACAO` no caso, a de laudo; título da barra com o número de páginas; verificar que `ItemResultado.vue` continua sem passar `incluirLaudo`
- [x] 2.5 Em `frontend/src/index.css`, no `@media print`, fazer cada folha da ficha depois da primeira começar em nova página, repetir o cabeçalho da tabela do histórico e evitar corte de linha; verificar com a impressão do navegador (PDF) que cada página começa em folha nova
- [x] 2.6 Em `DetalheCaso.vue`, passar `:incluir-laudo="authStore.hasPermission('ficha:imprimir_laudo')"` ao `PrintPreview`, sem mudar botões, abas ou textos; verificar com `npx vue-tsc --noEmit`

## 3. Verificação integrada

- [x] 3.1 No navegador, como `arquivo` e como `admin`: "Imprimir ficha" de um caso com Aprovação mostra 3 folhas (trabalho, histórico, laudo); de um caso sem Aprovação mostra 2 folhas
- [x] 3.2 No navegador, como `recepcionista` e `patologista`: "Imprimir ficha" mostra 2 folhas (trabalho e histórico); a ficha do resultado da Recepção também mostra 2 folhas
- [x] 3.3 Confirmar que imprimir não gera chamada de API nem evento no histórico do caso
- [x] 3.4 Rodar `pytest`, `npx vue-tsc --noEmit` (em `frontend/`) e `python audit_framework.py .` com 100% de conformidade

## Workflow follow-up

- Commit somente quando o usuário pedir; arquivar o change após a entrega.
