# Tasks

## 1. M15: registro por amostra

- [x] 1.1 Acrescentar `tipo_material`, `medidas`, `peso_gramas`, `sobra_em_fixador` e `rota_processamento` opcionais a `DescricaoAmostraInput` (`src/schemas/macroscopia.py`).
- [x] 1.2 Em `src/helpers/laudo_macroscopia_helper.py`, criar `material_por_amostra` (leitura tolerante) e `material_consolidado`; evoluir `texto_consolidado` (campo comum no topo, diferente por amostra) e `registro_etapa` (campo por amostra quando difere).
- [x] 1.3 Em `src/controllers/macroscopia_controller.py`, gravar o material por amostra em `_dados_registro`, consolidar as colunas, aplicar a leitura tolerante em `obter_registro` e listar pendências por amostra.
- [x] 1.4 Expor `macroscopia.rotasAmostras` em `GET /api/ap/processamento/bancada`.
- [x] 1.5 Testes em `tests/test_macroscopia_material_por_amostra.py`: rascunho por amostra, pendências por amostra, texto do laudo, rotas no Processamento e no detalhe, cliente antigo e registro anterior ao M15.
- [x] 1.6 Frontend: tipos, `helpers/laudoMacroscopia.ts` (espelho do backend), mocks da Macroscopia e do Processamento, `MacroscopiaCaso.vue` (bloco por amostra, sobra e rota depois da clivagem, "Aplicar histotécnico a todas") e `ProcessamentoCaso.vue` (rotas por amostra).
- [ ] 1.7 Ensaiar na bancada (demo) um caso com duas amostras de tipos e rotas diferentes.

## 2. M16: clivagem por região

- [x] 2.1 "+ subdividir" (A → A1/A2, depois A3) atômico, preservando o código do cassete; reverter a "A" quando restar uma subdivisão.
- [x] 2.2 Fragmentos 1–24 e "Outros" (até 99); "Vários" só leitura em registros antigos.
- [x] 2.3 Remover a descrição do cassete da tela; manter a leitura dos antigos.
- [x] 2.4 Mover a clivagem para dentro do bloco de cada amostra.
- [ ] 2.5 Confirmar com o SAP se as letras recomeçam por amostra (até lá, `proximo_rotulo` continua no caso inteiro).
- [x] 2.6 Testes em `tests/test_macroscopia_subdivisao.py` e ajustes em `tests/test_macroscopia_api.py` (fragmentos até 99; cassete novo sem descrição).

## 3. M17: laudo macroscópico por amostra

- [x] 3.1 Um texto por amostra, gerado (`texto_amostra`) e ajustável antes de concluir, com "Copiar" em cada um; o texto do caso (`texto_do_caso`) junta todos.
- [x] 3.2 Retrato dos textos por amostra em cada versão do laudo (coluna `textos_amostras`, migração `e5a2c7d9b431`); correção por amostra (`codigoAmostra`), que sobe só a versão dela.
- [x] 3.3 Laudo de texto único (anterior ao M17) exibido como "formato anterior" e corrigido inteiro.
- [x] 3.4 Telas: textos por amostra na bancada, modal de correção com escolha da amostra (bancada e detalhe), histórico por amostra; `05-interfaces.md` atualizado.
- [x] 3.5 Testes em `tests/test_macroscopia_laudo_api.py`, `tests/test_macroscopia_material_por_amostra.py` e `tests/test_fluxo_feliz_macroscopia.py`.
- [ ] 3.6 Acordar com a Dupla C a leitura dos textos por amostra (`laudoMacroscopico[].textosAmostras`) na Microscopia e na ficha; hoje elas leem o texto do caso, que já traz todas as amostras.
- [ ] 3.7 Confirmar com o SAP se o "Copiar" deve levar o rótulo da amostra (hoje copia só o texto) e se a rota entra no texto (hoje não entra).

## 4. Verificação integrada

- [x] 4.1 M15: `uv run pytest`, `npx vue-tsc --noEmit`, `npm run build` e `python audit_framework.py .`.
- [x] 4.2 Repetir após o M16.
- [x] 4.3 Repetir após o M17.
- [ ] 4.4 Aplicar `alembic upgrade head` nos bancos persistentes (deploy) antes de subir esta versão.

## Workflow follow-up

- Arquivar após `add-macroscopy-record`, `add-technical-processing` e `evolve-technical-processing-hp`.
