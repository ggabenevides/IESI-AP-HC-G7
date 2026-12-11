## Context

A ficha é montada em [FichaTrabalho.vue](../../../frontend/src/components/ap/FichaTrabalho.vue) e exibida por [PrintPreview.vue](../../../frontend/src/components/ap/PrintPreview.vue), que é aberto em dois lugares: no detalhe do caso ([DetalheCaso.vue](../../../frontend/src/views/ap/DetalheCaso.vue), botão "Imprimir ficha", visível a todos os perfis) e no resultado do recebimento na Recepção ([ItemResultado.vue](../../../frontend/src/components/ap/recepcao/ItemResultado.vue)). A impressão é local (`window.print()`), com a página nomeada `ficha` (A4, margem 12 mm) definida em `frontend/src/index.css`.

O `CasoAp` que chega nos dois lugares já traz tudo o que as páginas novas precisam:
- `historico: HistoricoCaso[]`: eventos imutáveis com `titulo`, `descricao`, `setor`, `usuario`, `ocorridoEm`. É a mesma fonte da aba "Histórico" e cobre CARE-RF012.
- `registros: RegistroEtapa[]`: o registro da etapa `APROVACAO` tem título "Laudo", campos (patologista responsável, residente), `texto`, `responsavel` e `registradoEm`. É a mesma fonte da aba "Laudo".

Um caso só chega ao Arquivo depois de o laudo ser finalizado, então todo caso arquivado tem o registro `APROVACAO`.

## Goals / Non-Goals

**Goals:**
- Página de histórico na ficha de todos, no detalhe e na Recepção.
- Página de laudo só para Arquivo e Coordenação.
- Reaproveitar o estilo da ficha atual (cabeçalho, blocos com borda, rodapé).

**Non-Goals:**
- Registrar arquivamento, local de guarda ou saída de material (tabelas `arquivamento*` e `saida_material` continuam fora).
- Histórico por item (amostra, bloco, lâmina): o modelo ainda não grava movimentação por item; a página usa o histórico do caso.
- Novo endpoint, auditoria da impressão ou geração de PDF no servidor.
- Mudar o conteúdo da primeira página, as abas do caso ou o botão "Imprimir ficha".

## Decisions

**1. Histórico sem permissão nova.** Quem imprime a ficha já tem acesso ao caso (`casos:consultar` no detalhe, `recepcao:receber` na Recepção), e o histórico já aparece na aba "Histórico". A página entra sempre.

**2. Laudo por permissão nova, não por nome de perfil.** `ficha:imprimir_laudo` entra no catálogo de `src/auth/authorization.py`, concedida a `TECNICO_ARQUIVO` e `COORDENACAO_ADMINISTRADOR`. O frontend consulta `authStore.hasPermission(...)`, como já faz com as demais ações. Alternativa descartada: testar `profiles.includes(...)` no Vue, que contraria o requisito "Interface coerente com autorização efetiva". A permissão não protege dados (o laudo já é visível na aba "Laudo" a quem tem `casos:consultar`); ela só define o conteúdo da impressão. Por isso não há endpoint novo.

**3. Um componente por página.** Novos `FichaHistorico.vue` e `FichaLaudo.vue` em `frontend/src/components/ap/`, recebendo `caso` e `emitidaEm`. `FichaTrabalho.vue` só perde os estilos que passam a ser compartilhados. Para manter o mesmo visual sem copiar CSS, os estilos de folha, `.bloco`, `h2`, `dt`/rótulo e tabela vão para `frontend/src/components/ap/ficha.css`, importada pelos três componentes, sem mudar valores. O cabeçalho e o rodapé das páginas novas ficam em `FichaCabecalho.vue` e `FichaRodape.vue`, para não repetir markup.

**4. `PrintPreview` monta as folhas.** Para `tipo === 'FICHA_TRABALHO'` renderiza sempre a ficha de trabalho e a página de histórico, cada uma em uma folha `.pagina-ficha`. Nova prop opcional `incluirLaudo` (padrão `false`) adiciona a folha de laudo quando o caso tem registro `APROVACAO`. Só `DetalheCaso.vue` passa a prop, a partir da permissão. A Recepção não passa (o caso recém-recebido não tem laudo). O título da barra mostra o número de páginas, por exemplo "Ficha de trabalho (A4, 3 páginas)".

**5. Quebra de página.** No `@media print`, toda `.pagina-ficha` depois da primeira usa `break-before: page`, sobre a mesma página nomeada `ficha`. A tabela do histórico repete o cabeçalho (`thead { display: table-header-group }`) e cada linha usa `break-inside: avoid`. O texto do laudo pode quebrar entre folhas, porque um laudo longo não cabe em uma.

**6. Conteúdo.**
- Cabeçalho das páginas novas: linha institucional, título da página ("Histórico de movimentação das amostras" ou "Laudo final"), nº interno e tipo de exame; sem código de barras, que já está na página 1.
- Histórico: ordenado por `ocorridoEm` crescente (desempate por `id`), o inverso da aba "Histórico", porque a ficha se lê como um registro do início ao fim. Colunas: Data/hora, Setor, Evento (título em negrito + descrição), Responsável.
- Laudo: último registro com `etapa === 'APROVACAO'`. Mostra os `campos` como `dl`, o `texto` com `whitespace-pre-line` e a linha "Validado por {responsavel.nome} em {registradoEm}".

## Risks / Trade-offs

- [O registro `APROVACAO` hoje vem de mock/fixture, pois o fluxo de aprovação ainda não existe] → A página lê o mesmo formato que a aba "Laudo" já exibe; quando o change de aprovação existir, a fonte deve continuar sendo esse registro (ou o change ajusta esta página).
- [A ficha de todos fica com uma folha a mais] → Pedido do negócio; o histórico de um caso recém-recebido ocupa poucas linhas.
- [Histórico com muitos eventos gera várias folhas] → Cabeçalho da tabela repetido e linhas sem corte.

## Migration Plan

Sem migração de dados. A permissão nova passa a vir em `/api/users/me` após o deploy; quem estiver logado a recebe no próximo login ou refresh do usuário. Rollback: reverter o commit.
