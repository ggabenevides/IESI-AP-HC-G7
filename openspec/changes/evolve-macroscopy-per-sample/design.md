# Design

## Context

Veja [proposal.md](proposal.md). Hoje `ap_registros_macroscopia` tem uma coluna por campo do material (`tipo_material`, `medidas`, `peso_gramas`, `sobra_em_fixador`, `rota_processamento`) e um JSON `descricoes_amostras` com o texto, a justificativa sem cassete e a máscara de cada amostra. O Processamento (`processamento_controller.py`), o retorno por erro (PT-0006), a ficha e o detalhe do caso leem as colunas.

## Decisions

### 1. Material dentro de `descricoes_amostras`, consolidado nas colunas
- **Decisão:** gravar os cinco campos em cada item do JSON e recalcular as colunas a cada gravação (`material_consolidado`).
- **Por quê:** evita migração e mantém os leitores atuais funcionando. A coluna nula sinaliza "difere entre amostras"; quem precisa do detalhe lê as amostras.
- **Alternativa descartada:** tabela `ap_materiais_amostra`. Seria mais normalizada, mas exigiria migração e mudança em todos os leitores, sem ganho para o protótipo.

### 2. Leitura tolerante e entrada retrocompatível
- `material_por_amostra(registro)` copia o valor do caso para a amostra que não tem o campo; nunca sobrescreve um valor da amostra.
- `_dados_registro` usa o campo do registro como padrão das amostras que não trazem o próprio. Um cliente antigo, que envia só os campos do caso, continua funcionando.

### 3. Rota obrigatória por amostra; padrão na tela
- O backend exige a rota de cada amostra na conclusão (422), como já exigia a do caso.
- A tela pré-marca Histotécnico (visita de 23/12: a manual é a exceção) e oferece "Aplicar histotécnico a todas".

### 4. Texto do laudo
- O campo com o mesmo valor em todas as amostras fica no resumo do topo; assim, um caso de uma amostra ou com material igual mantém exatamente o formato anterior.
- O que difere vai para o parágrafo da amostra, antes da linha de clivagem.

### 5. Processamento
- `macroscopia.rotasAmostras` traz a rota de cada amostra. Com rotas diferentes, `macroscopia.rotaProcessamento` vem nula; a bancada mostra "Amostra 2: Histotécnico · Amostra 3: Manual" e o técnico escolhe a rota efetiva da etapa, como já faz quando falta a sugestão.
- A confirmação da rota por amostra no Processamento fica para um incremento do PT.

### 6. Subdivisão como operação (M16)
- Renomear `A` para `A1` e criar `A2` acontecem na mesma requisição e na mesma auditoria; o estado "A1 sozinho" não nasce da tela.
- O código do cassete (`-C{n}`) não muda: colorações, etiquetas e lâminas continuam ligadas a ele.
- Na remoção, a subdivisão que sobra sozinha volta à letra. Os números das outras não são refeitos.

### 7. Clivagem dentro da amostra (M16)
- `ClivagemMacroscopia` ganhou o modo `embutido`; a bancada o usa uma vez por amostra, entre a descrição e a sobra/rota.

### 8. Textos por amostra no retrato da versão do laudo (M17)
- **Decisão:** cada versão do laudo (`ap_registros_diagnostico`) guarda, além do texto do caso, o retrato JSON dos textos por amostra com a versão de cada um. Corrigir uma amostra cria uma versão nova do caso em que só ela muda.
- **Por quê:** as versões do laudo são imutáveis (só passam a `SUBSTITUIDO`); guardar as versões dentro do registro concluído (`versoesLaudo`, como o card sugeria) o tornaria editável depois da conclusão. O texto do caso continua no mesmo campo, e os leitores da Dupla C não mudam.
- **Custo:** uma coluna nova e a migração `e5a2c7d9b431`. Bancos de desenvolvimento criados por `create_all` precisam de `alembic upgrade head`, como na migração `c7a9e2f4b815`.
- Na nova macroscopia após revisão da peça, cada amostra continua a numeração das suas versões.

## Risks / Trade-offs

- **Letras por amostra:** se o SAP disser que a amostra 2 recomeça em `A`, o rótulo deixa de ser único no caso, e etiqueta e lâmina precisarão do número da amostra (`2-A1`). `proximo_rotulo` não foi alterado.
- **"Vários" na API:** continua aceito para não quebrar clientes e dados antigos; só a tela deixou de oferecer.
- **`tipo_material` consolidado** é truncado em 120 caracteres quando há muitos tipos distintos; o valor completo fica nas amostras.
