# Tasks: Etiquetas de Materiais (Cassetes e Lâminas)

## 1. Componente de Etiqueta de Material e Pré-visualização

- [x] 1.1 Criar `frontend/src/components/ap/EtiquetaMaterial.vue` (e tipos `ItemEtiquetaMaterial` / `DadosEtiquetasMateriais`), renderizando exclusivamente identificadores opacos (`item.codigo` em `<Barcode>` Code 128-B + texto, `numeroInterno`, selo `URG` condicional, rótulo `Cassete <rotulo>` / `Lâmina <rotulo>` e nome da coloração via `nomesColoracoes` com fallback `'H&E'` para `'HE'` ou próprio código), sem aceitar nem exibir dados pessoais do paciente; verificar estilos de tela e `@media print` compatíveis com `frontend/src/components/ap/ficha.css`.
- [x] 1.2 Estender `frontend/src/components/ap/PrintPreview.vue` para suportar `tipo = 'ETIQUETAS_MATERIAIS'` com props opcionais `materiaisEtiqueta` e `selecaoInicial`, controles de seleção individual, "Selecionar todas" e "Limpar seleção", mantendo 100% intactos os modos `ETIQUETAS` e `FICHA_TRABALHO`; verificar compilação sem erros com `cd frontend && npx vue-tsc --noEmit`.

## 2. Integração na Bancada de Macroscopia (Cassetes)

- [x] 2.1 Adicionar botão compacto de impressão individual em `frontend/src/components/ap/macroscopia/CasseteLinha.vue` (visível sempre que `cassete.codigo` existir, inclusive em modo leitura) emitindo `imprimir(cassete)`, e adicionar botão em lote "Imprimir etiquetas" em `frontend/src/components/ap/macroscopia/ClivagemMacroscopia.vue` quando houver cassetes com código; verificar tipagem com `npx vue-tsc --noEmit`.
- [x] 2.2 Integrar `<PrintPreview tipo="ETIQUETAS_MATERIAIS" ... />` em `frontend/src/views/ap/MacroscopiaCaso.vue` conectando os eventos individual (pré-selecionando apenas o cassete escolhido) e em lote (pré-selecionando todos os cassetes do caso) e garantindo que o código de barras receba `cassete.codigo`; verificar compilação e build.

## 3. Integração na Bancada de Processamento Técnico (Lâminas)

- [x] 3.1 Adicionar ação de impressão individual por lâmina e botão em lote "Imprimir etiquetas" em `frontend/src/views/ap/ProcessamentoCaso.vue`, integrando `<PrintPreview tipo="ETIQUETAS_MATERIAIS" ... />` com `nomesColoracoes` da bancada (tanto no modo editável quanto no concluído) e ocultando/desabilitando a ação em lote quando não houver lâminas registradas; verificar compilação com `npx vue-tsc --noEmit`.

## 4. Reimpressão no Detalhe do Caso (Aba Materiais)

- [x] 4.1 Adicionar prop opcional `permitirImpressao?: boolean` e evento `imprimir(item: ItemMaterial)` em `frontend/src/components/ap/caso/ArvoreMateriais.vue`, exibindo botão compacto de impressão apenas para nós `BLOCO` e `LAMINA` (não para `FRASCO`).
- [x] 4.2 Atualizar `frontend/src/views/ap/DetalheCaso.vue` na aba `#materiais` para habilitar `permitir-impressao`, exibir o botão em lote "Imprimir etiquetas (blocos e lâminas)" quando houver `BLOCO`/`LAMINA` no caso e abrir `<PrintPreview>` no modo `ETIQUETAS_MATERIAIS` sem afetar os modos existentes `ETIQUETAS` e `FICHA_TRABALHO`; verificar compilação com `npx vue-tsc --noEmit`.

## 5. Verificação de Integração e Conformidade

- [x] 5.1 Executar a bateria obrigatória de validação sem regressões: `cd frontend && npx vue-tsc --noEmit && npm run build`, `uv run pytest` e `python audit_framework.py .` (confirmando 11/11 — 100% EXCELENTE) e conferir que nenhuma migração Alembic ou exposição de dados pessoais em etiquetas foi introduzida.
