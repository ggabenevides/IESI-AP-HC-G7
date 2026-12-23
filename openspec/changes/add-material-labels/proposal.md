# Proposal: Etiquetas de Materiais (Cassetes e Lâminas)

## Why

Atualmente, apenas a Recepção imprime etiquetas de frascos (`EtiquetaFrasco.vue`) e a ficha de trabalho (`FichaTrabalho.vue`). Conforme resposta oficial do HC-UFPE em 21/12, após a implantação operacional também será necessária a geração e impressão de etiquetas para **cassetes (`BLOCO`)** e **lâminas (`LAMINA`)**, garantindo rastreabilidade física por código de barras ao longo das bancadas de Macroscopia, Processamento Técnico, Microscopia e Arquivo. O sistema precisa sair pronto para gerar, pré-visualizar e imprimir essas etiquetas de forma individual ou em lote, sem expor dados pessoais do paciente (`docs/especificacao/04-modelo-dados.md` §2.3).

## What Changes

- **Novo componente `frontend/src/components/ap/EtiquetaMaterial.vue`:**
  - Inspirado em `EtiquetaFrasco.vue` e reutilizando `Barcode.vue` (Code 128-B), dedicado a itens `BLOCO` (cassete) e `LAMINA`.
  - Exibe exclusivamente identificadores opacos: código do item (`ap_itens_material.codigo`) em código de barras e em texto legível, número interno do caso (`numeroInterno`), badge `URG` quando urgente, rótulo do material (`Cassete A`, `Lâmina A.1`, etc.) e nome da coloração (para lâminas, resolvido via `nomesColoracoes` com fallback seguro para o código da coloração).
  - Proíbe explicitamente a exibição de nome completo do paciente, prontuário ou qualquer outro dado pessoal na etiqueta ou no código de barras.
- **Extensão de `frontend/src/components/ap/PrintPreview.vue`:**
  - Adiciona suporte ao novo modo de impressão `ETIQUETAS_MATERIAIS` com seleção individual e em lote ("Selecionar todas" / "Limpar seleção"), aceitando uma estrutura leve de dados de materiais (compatível tanto com `CasoAp` quanto com os objetos `bancada.caso` das bancadas de Macroscopia e Processamento).
  - Preserva 100% intactos os modos existentes `ETIQUETAS` (etiquetas de frasco da Recepção) e `FICHA_TRABALHO` (Recepção/Arquivo).
- **Ações de impressão nas bancadas e no detalhe do caso:**
  - **Macroscopia (`ClivagemMacroscopia.vue`, `CasseteLinha.vue` e `MacroscopiaCaso.vue`):** botão para imprimir etiqueta individual de um cassete registrado e botão em lote para todos os cassetes do caso.
  - **Processamento Técnico (`ProcessamentoCaso.vue`):** botão para imprimir etiqueta individual de uma lâmina registrada e botão em lote para todas as lâminas do caso.
  - **Detalhe do Caso (`ArvoreMateriais.vue` e `DetalheCaso.vue`):** ações de reimpressão individual (por bloco ou lâmina) e em lote na aba **Materiais** (`#materiais`), mantendo o contrato de operação local no navegador (`window.print()`).
- **Compatibilidade com leitura de código de barras:**
  - O código codificado no `Barcode.vue` é estritamente `item.codigo` (`ap_itens_material.codigo`), mantendo compatibilidade direta com os leitores nas bancadas e com a busca global em `BuscaCasoField.vue`.

## Capabilities

### New Capabilities

_(Nenhuma nova capability raiz; a funcionalidade estende as capabilities existentes `sample-labels` e `case-detail`.)_

### Modified Capabilities

- `sample-labels`: adiciona geração, pré-visualização, seleção individual/lote e impressão de etiquetas opacas para cassetes (`BLOCO`) e lâminas (`LAMINA`) nas bancadas de Macroscopia e Processamento, com vedação estrita de dados pessoais (LGPD / `04-modelo-dados.md` §2.3).
- `case-detail`: adiciona reimpressão individual e em lote de etiquetas de blocos (`BLOCO`) e lâminas (`LAMINA`) registrados na aba **Materiais** de `DetalheCaso.vue`.

## Impact

- **Frontend:**
  - Novo componente `frontend/src/components/ap/EtiquetaMaterial.vue` (e estilos de impressão em `frontend/src/components/ap/ficha.css` ou escopados, mantendo `@media print`).
  - Extensão retrocompatível de `frontend/src/components/ap/PrintPreview.vue` (novo valor `'ETIQUETAS_MATERIAIS'` em `TipoImpressao` e props opcionais dedicadas).
  - Ajustes em `frontend/src/components/ap/macroscopia/ClivagemMacroscopia.vue`, `frontend/src/components/ap/macroscopia/CasseteLinha.vue`, `frontend/src/views/ap/MacroscopiaCaso.vue`, `frontend/src/views/ap/ProcessamentoCaso.vue`, `frontend/src/components/ap/caso/ArvoreMateriais.vue` e `frontend/src/views/ap/DetalheCaso.vue`.
- **Backend / Banco de Dados:**
  - Nenhum endpoint novo, nenhuma alteração de schema e nenhuma migração Alembic (impressão é operação puramente local de pré-visualização e `window.print()` no navegador, sem geração de evento em histórico ou `audit_logs`, conforme já documentado em `docs/AUTHENTICATION.md` e `openspec/specs/sample-labels/spec.md`).
- **Segurança & Privacidade:**
  - Garante zero vazamento de dados pessoais (PII) em etiquetas físicas de cassetes e lâminas.

## Out of Scope

- Integração direta com drivers proprietários de impressoras de cassetes/lâminas (ZPL/TSPL/USB direto) — o sistema utiliza pré-visualização HTML/SVG + `window.print()` com `@media print`, seguindo o padrão já homologado para `EtiquetaFrasco.vue`.
- Persistência de contagem ou log de reimpressões no banco de dados.
- Alteração de etiquetas de frascos (`EtiquetaFrasco.vue`) ou da ficha de trabalho (`FichaTrabalho.vue`).
