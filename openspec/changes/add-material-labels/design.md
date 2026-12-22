# Design: Etiquetas de Materiais (Cassetes e Lâminas)

## Context

Veja `proposal.md` para a motivação de negócio (decisão oficial do HC-UFPE em 21/12) e `specs/sample-labels/spec.md` / `specs/case-detail/spec.md` para os requisitos comportamentais.

Atualmente o frontend já dispõe de:
- `Barcode.vue`: gera SVG Code 128-B a partir de `valor: string`.
- `EtiquetaFrasco.vue`: etiqueta térmica de `50mm × 25mm` (`.etiqueta-frasco`) com cabeçalho opaco, código de barras e identificação do frasco.
- `PrintPreview.vue`: modal de pré-visualização com `window.print()`, seleção individual/lote e `@media print` em `ficha.css`, atualmente aceitando `tipo: 'ETIQUETAS' | 'FICHA_TRABALHO'`, `caso: CasoAp | null` e `casoEtiqueta?: DadosEtiquetaRecepcao`.
- Nas bancadas (`MacroscopiaCaso.vue` e `ProcessamentoCaso.vue`), os dados do caso vêm do payload de bancada (`BancadaMacroscopia['caso']` / `BancadaProcessamento['caso']`), que é mais enxuto que `CasoAp` e traz `numeroInterno`, `urgente`, `cassetes` (com `codigo`, `rotulo`) e `laminas` (com `codigo`, `rotulo`, `coloracao`).
- Em `DetalheCaso.vue`, a aba **Materiais** delega a árvore de `FRASCO → BLOCO → LAMINA` para `ArvoreMateriais.vue`, que já recebe `itens` e `nomesColoracoes`.

## Goals / Non-Goals

**Goals:**
- Criar um componente reutilizável `EtiquetaMaterial.vue` estritamente livre de PII (`04-modelo-dados.md` §2.3), com formato térmico compacto compatível com `ficha.css` e `@media print`.
- Estender `PrintPreview.vue` de forma 100% retrocompatível para suportar `ETIQUETAS_MATERIAIS` a partir de uma estrutura leve (`DadosEtiquetasMateriais`), sem obrigar as bancadas a carregarem `CasoAp` completo.
- Oferecer impressão individual e em lote nas 3 superfícies solicitadas: Macroscopia (cassetes), Processamento (lâminas) e Detalhe do Caso (reimpressão de blocos e lâminas).
- Garantir que o valor codificado no `Barcode.vue` seja exatamente `ap_itens_material.codigo`.

**Non-Goals:**
- Não alterar endpoints de backend, modelos SQLAlchemy ou migrações Alembic.
- Não alterar `EtiquetaFrasco.vue`, `FichaTrabalho.vue` nem os fluxos existentes de `ETIQUETAS` e `FICHA_TRABALHO` na Recepção e no Arquivo.
- Não implementar integração direta com spooler/driver ZPL/TSPL ou controle de contagem de reimpressões no banco.

## Decisions

### 1. Contrato de dados leve para `EtiquetaMaterial.vue` e `PrintPreview.vue`
- **Decisão:** Criar interfaces leves (exportadas em `EtiquetaMaterial.vue` ou `types/ap.ts`):
  ```ts
  export interface ItemEtiquetaMaterial {
    codigo: string; // ap_itens_material.codigo — valor exato do barcode
    tipoItem: 'BLOCO' | 'LAMINA';
    rotulo: string; // Ex.: "A", "A.1"
    coloracao?: string | null; // Apenas para LAMINA (ex.: "HE", "PAS")
  }

  export interface DadosEtiquetasMateriais {
    numeroInterno: string;
    urgente?: boolean;
    itens: ItemEtiquetaMaterial[];
    nomesColoracoes?: Record<string, string>;
    titulo?: string; // Ex.: "Etiquetas de cassetes", "Etiquetas de lâminas", "Etiquetas de materiais"
  }
  ```
- **Props adicionadas em `PrintPreview.vue`:**
  - Estender `TipoImpressao` para `'ETIQUETAS' | 'FICHA_TRABALHO' | 'ETIQUETAS_MATERIAIS'`.
  - Adicionar `materiaisEtiqueta?: DadosEtiquetasMateriais | null` e `selecaoInicial?: string[] | null` (lista de códigos pré-selecionados ao abrir o modal).
  - Quando `tipo === 'ETIQUETAS_MATERIAIS'`, `PrintPreview.vue` usa `materiaisEtiqueta` (mesmo quando `caso` é `null`) e gerencia a seleção por `codigo` (`selecionadosMateriais: string[]`), inicializando com `selecaoInicial` (se informado e não vazio) ou com todos os `materiaisEtiqueta.itens.map((i) => i.codigo)` (modo lote).
- **Alternativa considerada:** Exigir `CasoAp` completo em `MacroscopiaCaso.vue` e `ProcessamentoCaso.vue`. Rejeitada porque as bancadas não carregam `CasoAp` completo e duplicariam chamadas HTTP desnecessárias, além de expor dados de paciente em memória que a etiqueta nem pode renderizar.

### 2. Layout e vedação de PII em `EtiquetaMaterial.vue`
- **Decisão:** Seguir a mesma geometria física de `EtiquetaFrasco.vue` (`50mm × 25mm`, borda de corte em tela e `.pagina-etiqueta` com `page-break-after: always` em impressão), utilizando:
  - Linha superior: `numeroInterno` (negrito, `tabular-nums`), badge `URG` condicional e tipo curto (`CASSETE` / `LÂMINA`).
  - Miolo: `<Barcode :valor="item.codigo" :altura="24" :largura-modulo="1.05" />` com o `item.codigo` impresso em fonte monoespaçada logo abaixo.
  - Rodapé: rótulo formatado (`Cassete ${item.rotulo}` para `BLOCO`, `Lâmina ${item.rotulo}` para `LAMINA`) e, para `LAMINA`, o nome da coloração resolvido via `nomesColoracoes?.[item.coloracao] ?? item.coloracao` (ex.: `H&E`, `PAS`).
  - O componente sequer recebe props de paciente (`pacienteNome`, `prontuario`, `cpf`), garantindo estruturalmente em tempo de compilação TypeScript que nenhum dado pessoal possa ser exibido.
- **Alternativa considerada:** Reutilizar `EtiquetaFrasco.vue` com condicionais `v-if`. Rejeitada porque `EtiquetaFrasco.vue` acopla `FrascoRecepcao` (sítio anatômico, fixador, `numero`), enquanto `BLOCO`/`LAMINA` têm semântica distinta (rótulo + coloração) e exigiriam ramificações frágeis no componente da Recepção.

### 3. Integração nas três superfícies da UI
- **Macroscopia (`CasseteLinha.vue` → `ClivagemMacroscopia.vue` → `MacroscopiaCaso.vue`):**
  - `CasseteLinha.vue` ganha um botão compacto de impressão (ícone `PrinterIcon`, `variant="secondary"`, `size="sm"`, visível sempre que `cassete.codigo` existir — inclusive em casos já concluídos em modo leitura), emitindo `imprimir(cassete)`.
  - `ClivagemMacroscopia.vue` ganha um botão "Imprimir etiquetas" no cabeçalho quando `cassetes.length > 0`, emitindo `imprimir-todos` e repassando `imprimir(cassete)` de cada linha.
  - `MacroscopiaCaso.vue` centraliza o estado do `<PrintPreview tipo="ETIQUETAS_MATERIAIS" ... />`, mapeando `bancada.cassetes` para `DadosEtiquetasMateriais`.
- **Processamento Técnico (`ProcessamentoCaso.vue`):**
  - No bloco de lâminas registradas, adiciona botão em lote "Imprimir etiquetas" (quando `bancada.laminas.length > 0`) e botão individual `PrinterIcon` em cada linha de lâmina (visível tanto no estado editável quanto no concluído), abrindo `<PrintPreview tipo="ETIQUETAS_MATERIAIS" ... />` com `nomesColoracoes` da bancada.
- **Detalhe do Caso (`ArvoreMateriais.vue` → `DetalheCaso.vue`):**
  - `ArvoreMateriais.vue` recebe prop opcional `permitirImpressao?: boolean` (default `false` para não afetar outros usos eventuais) e emite `imprimir(item: ItemMaterial)` nos botões compactos exibidos apenas em nós `BLOCO` e `LAMINA`.
  - `DetalheCaso.vue` passa `permitir-impressao` na aba `#materiais`, adiciona botão em lote "Imprimir etiquetas (blocos e lâminas)" quando houver ao menos um `BLOCO` ou `LAMINA` em `caso.itensMaterial`, e reutiliza a instância de `<PrintPreview>` da tela alternando `tipoImpressao` entre `'ETIQUETAS'`, `'FICHA_TRABALHO'` e `'ETIQUETAS_MATERIAIS'`.

### 4. Resolução do nome da coloração
- **Decisão:** Utilizar `nomesColoracoes[codigo] ?? codigo` (reaproveitando o mesmo padrão já adotado em `ArvoreMateriais.vue` e `ProcessamentoCaso.vue`). Quando `codigo === 'HE'` e não houver entrada explícita em `nomesColoracoes`, aplicar fallback padrão `'H&E'` (consistente com `ProcessamentoCaso.vue`).

## Risks / Trade-offs

- **[Risk] Código longo de lâmina (ex.: `HP-0001/26-L-A1.1`) estourar a largura útil de 50mm do Code 128-B** → Mitigação: `Barcode.vue` já usa `viewBox` com `width="100%"` responsivo dentro de `.etiqueta-frasco` / `.etiqueta-material`; validar visualmente e manter `padding` horizontal enxuto e `max-width: 100%` no SVG para preservar legibilidade do leitor óptico.
- **[Risk] Regressão em `PrintPreview.vue` para Recepção/Arquivo** → Mitigação: manter `caso` e `casoEtiqueta` com comportamento intacto quando `tipo !== 'ETIQUETAS_MATERIAIS'`, isolando a computação e o estado de seleção do novo modo em `computed`/`ref` dedicados.
- **[Risk] Botão de impressão visível em `CasseteLinha.vue` para cassete sem código persistido** → Mitigação: condicionar a exibição do botão individual a `Boolean(cassete.codigo)` e filtrar apenas itens com `codigo` preenchido no lote.
