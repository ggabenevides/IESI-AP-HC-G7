## Why

A ficha impressa hoje só traz os dados da solicitação e um quadro de acompanhamento em branco. Quem pega a ficha não vê por onde as amostras passaram, e o Técnico do Arquivo, que guarda a ficha junto com blocos e lâminas, não tem nela o laudo final validado pelo patologista. Com o histórico e o laudo na ficha, o arquivo físico passa a bastar como registro do caso (CARE-RF012, RF013, UC031).

## What Changes

- A ficha de todos os perfis ganha uma página nova, logo depois da ficha de trabalho, com o **histórico de movimentação das amostras**: os eventos imutáveis do caso em ordem cronológica, com data e hora, setor, evento e responsável. Vale no detalhe do caso e na Recepção, sem permissão nova.
- Para `TECNICO_ARQUIVO` e `COORDENACAO_ADMINISTRADOR`, a ficha impressa no detalhe do caso ganha mais uma página com o **laudo final**: o registro da etapa Aprovação, com o texto do laudo, o patologista e a data e hora da validação. Se o caso ainda não tem esse registro, a página não entra.
- A primeira página continua igual à ficha de trabalho atual. As páginas novas seguem o mesmo padrão visual (cabeçalho institucional, blocos com borda, rodapé com caso, solicitação e emissão) e começam em folha nova.
- Nova permissão `ficha:imprimir_laudo`, concedida somente a `TECNICO_ARQUIVO` e `COORDENACAO_ADMINISTRADOR`.
- A impressão continua local (`window.print()`), sem nova API, histórico ou auditoria. Os dados já chegam no caso.

## Capabilities

### New Capabilities

Nenhuma.

### Modified Capabilities

- `sample-labels`: novos requisitos para a página de histórico (todos) e para a página de laudo (restrita a `ficha:imprimir_laudo`).
- `sector-access-control`: o catálogo passa a conceder `ficha:imprimir_laudo` a `TECNICO_ARQUIVO` e `COORDENACAO_ADMINISTRADOR`.

## Impact

- Backend: `src/auth/authorization.py` (nova permissão); `tests/test_sector_access_profiles.py`.
- Frontend: `frontend/src/components/ap/PrintPreview.vue` (folhas novas na pré-visualização, usado no detalhe do caso e na Recepção), novos componentes das páginas de histórico e de laudo ao lado de `FichaTrabalho.vue`, `frontend/src/views/ap/DetalheCaso.vue` (passa a decisão do laudo), `frontend/src/index.css` (quebra de página).
- Sem mudança de API, banco, migração ou dependências.
- `docs/desenvolvimento/microscopia/ESTADO-ATUAL.md`: tabela de permissões ganha a nova linha.
