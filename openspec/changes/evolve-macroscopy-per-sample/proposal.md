# Proposal

## Why

Na visita ao HC de 23/12, o SAP confirmou que "a lógica da macroscopia vai ser sempre por amostra". Um mesmo caso pode reunir uma peça cirúrgica e uma biópsia, com tipo, medidas, peso, sobra em fixador e rota de processamento diferentes. O registro atual (M4, `add-macroscopy-record`) guarda esses campos uma única vez por caso, e a bancada os pede antes das descrições.

Este change reúne os cards M15 (registro por amostra), M16 (clivagem por região) e M17 (laudo macroscópico por amostra). O M18 (recebimento parcial por amostra) fica no change próprio `add-macroscopy-partial-receipt`.

## What Changes

- **M15: registro por amostra** (implementado neste incremento)
  - Cada item de `descricoesAmostras` passa a ter `tipoMaterial`, `medidas`, `pesoGramas`, `sobraEmFixador` e `rotaProcessamento`.
  - As colunas do caso em `ap_registros_macroscopia` continuam preenchidas com o **valor consolidado** das amostras: os tipos distintos unidos por "; "; sobra "Sim" se alguma amostra tem sobra; medidas, peso e rota só quando iguais em todas, senão nulos. Assim, Processamento, ficha e detalhe continuam lendo as colunas sem migração.
  - Leitura tolerante: registros e rascunhos anteriores mostram o material do caso em cada amostra. Um cliente que ainda envia o material só no caso tem esse valor aplicado a todas as amostras.
  - Pendências de conclusão passam a ser por amostra ("Informe o tipo de material da amostra 3 (…)"). Medidas e peso continuam opcionais.
  - Texto do laudo: o campo igual em todas as amostras fica no resumo do topo, como antes; o que difere vai para o parágrafo da amostra.
  - Detalhe do caso: o campo que difere aparece por amostra ("Rota de processamento (amostra 3)").
  - Bancada do Processamento: `macroscopia.rotasAmostras` expõe a rota de cada amostra; `macroscopia.rotaProcessamento` só vem preenchida quando a rota é a mesma em todas.
  - Tela: um bloco por amostra na ordem tipo → medidas → peso → descrição; depois a clivagem; depois sobra e rota de cada amostra, com rota pré-marcada em Histotécnico e "Aplicar histotécnico a todas".
- **M16: clivagem por região** (implementado neste incremento)
  - `POST /api/ap/macroscopia/cassetes/subdivisao` (`macroscopia:registrar`): num cassete `A`, renomeia para `A1` (mesmo código, colorações e fragmentos) e cria `A2`; num já subdividido, cria o próximo número. Uma auditoria só (`MACROSCOPIA_CASSETE_SUBDIVIDIDO`).
  - Remover até sobrar uma subdivisão devolve a letra simples (`A1` → `A`). Os números das demais não são refeitos (`A1`, `A3`), porque as etiquetas podem já ter sido impressas.
  - Fragmentos de 1 a 99: seletor de 1 a 24 e "Outros" com número. "Vários" continua aceito na API e exibido em cassetes antigos, mas a tela não o oferece.
  - O cassete novo não herda nem pede descrição; a alteração preserva a descrição dos antigos, que continua exibida.
  - A edição manual do rótulo continua, para correção, com as validações de hoje.
  - Na bancada, a clivagem passa para dentro do bloco de cada amostra.
  - A sequência de letras continua no caso inteiro, até a resposta do SAP.
- **M17: laudo macroscópico por amostra** (implementado neste incremento)
  - Na conclusão, cada amostra recebe o próprio texto (material, medidas, peso, descrição, clivagem e sobra), sem número interno nem rótulo, ajustável antes de concluir (`textosLaudo`) e com "Copiar".
  - O texto do caso (`descricaoMacroscopica` e `texto` da versão do laudo) junta todos: número interno no topo e, por amostra na ordem do AGHU, o rótulo e o texto. Microscopia, ficha e detalhe continuam lendo esse texto.
  - Cada versão do laudo guarda o retrato dos textos por amostra, com a versão de cada um (`textosAmostras`, coluna nova `textos_amostras`).
  - A correção escolhe a amostra (`codigoAmostra`), exige motivo e a versão vigente dela; só ela sobe de versão, e o caso ganha uma versão com o motivo "Amostra N: …".
  - Laudos anteriores (texto único) não são divididos: aparecem como "Laudo do caso (formato anterior)" e são corrigidos inteiros.
  - `textoLaudo` (texto único) continua aceito na conclusão para clientes antigos.

## Capabilities

### Modified Capabilities

- `macroscopy-record`: material, sobra e rota por amostra; consolidado nas colunas do caso; pendências e texto do laudo por amostra.
- `technical-processing`: rota de cada amostra na bancada.
- `macroscopy-grossing-materials`: subdivisão por ação, fragmentos até 99 e descrição só na amostra.
- `macroscopy-report`: texto, edição, correção e versões por amostra.
- `case-detail`: campos do material por amostra quando diferem.

## Dependencies

- `macroscopy-record` e `technical-processing` ainda estão em changes ativos (`add-macroscopy-record`, `add-technical-processing`, `evolve-technical-processing-hp`); este change deve ser arquivado depois deles.
- O card M15 previa começar após o merge do PR #25 (renomeação de `AGUARDANDO_APROVACAO`). Este incremento não toca nos arquivos daquele PR (`fluxo_helper.py`, `caso_etapa_helper.py`).

## Impact

- **Backend:** `src/models/ap_registro_diagnostico.py`, `src/providers/implementations/macroscopia_sqlite_provider.py`, `src/helpers/clivagem_helper.py`, `src/routers/macroscopia.py`, `src/schemas/macroscopia.py`, `src/helpers/laudo_macroscopia_helper.py`, `src/controllers/macroscopia_controller.py`, `src/controllers/processamento_controller.py`; testes novos `tests/test_macroscopia_material_por_amostra.py` e `tests/test_macroscopia_subdivisao.py`.
- **Frontend:** `frontend/src/components/ap/laudo/CorrecaoLaudoModal.vue`, `frontend/src/components/ap/laudo/HistoricoLaudoMacroscopico.vue`, `frontend/src/views/ap/DetalheCaso.vue`, `frontend/src/components/ap/macroscopia/ClivagemMacroscopia.vue`, `frontend/src/components/ap/macroscopia/CasseteLinha.vue`, `frontend/src/services/ap/types.ts`, `frontend/src/services/ap/http.ts`, `frontend/src/stores/macroscopia.ts`, `frontend/src/types/ap.ts`, `frontend/src/helpers/laudoMacroscopia.ts`, `frontend/src/services/ap/mock/macroscopiaServiceMock.ts`, `frontend/src/services/ap/mock/processamentoServiceMock.ts`, `frontend/src/views/ap/MacroscopiaCaso.vue`, `frontend/src/views/ap/ProcessamentoCaso.vue`.
- **Migrações Alembic:** nenhuma no M15 e no M16 (os campos novos ficam no JSON `descricoes_amostras` e no payload do cassete); no M17, `e5a2c7d9b431_add_laudo_textos_amostras.py` acrescenta `textos_amostras` a `ap_registros_diagnostico`.
- **Documentação:** `docs/especificacao/05-interfaces.md` (seção 4.2).
