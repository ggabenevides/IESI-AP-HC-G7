# Design

## Context

Veja [proposal.md](proposal.md) para a motivação de negócio sobre o incremento do M10 (`add-technical-processing`).

No estado atual do repositório:
- `ProcessamentoController` (`src/controllers/processamento_controller.py`) herda de `EtapaSetorController`, atende exclusivamente casos `HP` (`TIPOS_EXAME = frozenset({"HP"})`) e persiste lâminas em `ap_itens_material` e o registro final da etapa (`RegistroEtapa`) em `caso["registros"]` dentro de `ap_casos.payload`.
- `GET /api/ap/processamento/bancada?numero=` retorna `caso`, `amostras`, `ocorrencia`, `ultimaConclusao`, `editavel`, `macroscopia` (com `rotaProcessamento`), `cassetes`, `laminas`, `catalogoColoracoes` e `nomesColoracoes`.
- `POST /api/ap/processamento/conclusao` recebe apenas `CasoProcessamentoInput(numero_interno)` e grava `registro_etapa_processamento(...)` usando diretamente `(macro or {}).get("rotaProcessamento")`.
- `DetalheCaso.vue` renderiza a aba **Processamento** via `RegistrosEtapa.vue`, que já exibe `registro.campos` (`{rotulo, valor}`) em grade responsiva.

## Goals / Non-Goals

**Goals:**
- Permitir confirmar/ajustar a rota (`HISTOTECNICO` | `MANUAL`) e registrar observações técnicas (`<= 2000` chars) na bancada (`PUT /api/ap/processamento/bancada`) e/ou diretamente na conclusão (`POST /api/ap/processamento/conclusao`), sem criar tabela de rascunho versionado nem migração Alembic.
- Preservar retrocompatibilidade com chamadas existentes a `POST /api/ap/processamento/conclusao` que enviam apenas `numeroInterno` (quando a Macroscopia já definiu `rotaProcessamento` ou a bancada já salvou `rota`).
- Registrar auditoria explícita antes/depois em `audit_logs` (`NEGOCIO_CLINICO`) sempre que a rota efetiva diferir da sugerida na Macroscopia.
- Exibir rota efetiva e observações técnicas na bancada (editável e somente leitura após conclusão) e na aba **Processamento** de `DetalheCaso.vue`.

**Non-Goals:**
- Nova tabela SQL ou migração Alembic para rascunho versionado de Processamento HP.
- Alteração do escopo de modalidades (`CG`/`CCV`) ou subetapas detalhadas de histotécnica.

## Decisions

### 1. Persistência enxuta no `payload` de `ap_casos` (sem nova tabela)
- **Decisão:** Guardar um objeto `processamento` no `payload` do caso (`ap_casos.payload`, salvo via `self.casos.salvar_caso(caso)`):
  ```json
  {
    "ocorrenciaId": 12,
    "rota": "MANUAL",
    "observacao": "Tecido calcificado exigiu processamento manual.",
    "atualizadoPor": {"login": "processamento", "nome": "Técnico de Processamento"},
    "atualizadoEm": "2026-12-22T09:00:00Z"
  }
  ```
- **Racional:** Segue exatamente a decisão arquitetural do M10 (`add-technical-processing`, decisão #6: sem tabela própria para o Processamento HP) e atende diretamente à restrição de não criar tabela de rascunho versionado.
- **Alternativa considerada:** Criar tabela `ap_registros_processamento`. Descartada por introduzir migração e complexidade desnecessária para um registro único de 2 campos (rota + observação) no HP.

### 2. Contrato HTTP de leitura, salvamento e conclusão (`/api/ap/processamento`)
- **`GET /api/ap/processamento/bancada?numero=`:**
  - Mantém `macroscopia.rotaProcessamento` (sugerida na Macroscopia) inalterado.
  - Acrescenta `processamento`: `{ rota: "HISTOTECNICO" | "MANUAL" | null, observacao: string | null, atualizadoPor: Responsavel | null, atualizadoEm: string | null } | null` (lido de `caso.get("processamento")`, correspondente à ocorrência ativa ou à última concluída).
- **`PUT /api/ap/processamento/bancada`** (protegido por `Permissao.PROCESSAMENTO_REGISTRAR`):
  - Schema `SalvarBancadaProcessamentoInput(PayloadRecepcao)`: `numero_interno: str`, `rota: Literal["HISTOTECNICO", "MANUAL"]`, `observacao: str | None = Field(default=None, max_length=2000)`.
  - Valida `_ocorrencia_editavel(caso)` (responde `409` se concluído, não assumido, bloqueado ou não-HP).
  - Normaliza `observacao` (`strip() or None`), grava `caso["processamento"]`, persiste com `salvar_caso(caso)` e audita `PROCESSAMENTO_BANCADA_ATUALIZADA` em `audit_logs` (`NEGOCIO_CLINICO`) na mesma transação.
  - Quando a rota salva diferir de `macroscopia.rotaProcessamento` (ou do valor anterior), `dados_anteriores` e `dados_novos` incluem explicitamente `rotaSugeridaMacroscopia`, `rota` (antes/depois) e `observacao`.
  - Retorna `await self.obter_bancada(numero)`.
- **`POST /api/ap/processamento/conclusao`** (protegido por `Permissao.PROCESSAMENTO_CONCLUIR`):
  - Evolui o schema para `ConcluirProcessamentoInput(CasoProcessamentoInput)`: adiciona `rota: Literal["HISTOTECNICO", "MANUAL"] | None = None` e `observacao: str | None = Field(default=None, max_length=2000)`.
  - Ordem de resolução da rota efetiva: `entrada.rota` → `caso["processamento"]["rota"]` (se da ocorrência atual) → `macro["rotaProcessamento"]`. Se ainda `None`, responde HTTP `422` (`"Informe a rota de processamento antes de concluir."`).
  - Observação efetiva: se `"observacao"` foi enviada no payload (mesmo vazia para limpar), usa o valor normalizado; caso contrário, preserva `caso["processamento"]["observacao"]` se existir.
  - Atualiza `caso["processamento"]` com a rota e observação efetivas antes de salvar o caso, garantindo que `GET /api/ap/processamento/bancada?numero=` em modo somente leitura após conclusão exiba exatamente o que foi confirmado.
  - Na auditoria `PROCESSAMENTO_CONCLUIDO` (`NEGOCIO_CLINICO`), inclui explicitamente `rotaProcessamento` (anterior = rota sugerida pela Macroscopia; novo = rota efetiva) e `rotaAlterada: bool`, garantindo trilha antes/depois clara quando a rota divergir da Macroscopia.

### 3. `RegistroEtapa` na aba Processamento (`src/helpers/processamento_helper.py`)
- **Decisão:** Adicionar parâmetro opcional `observacao: str | None = None` em `registro_etapa_processamento(...)`.
  - O campo `{"rotulo": "Rota de processamento", "valor": ROTULOS_ROTA.get(rota or "", "Não informada")}` passa a receber a rota efetiva.
  - Quando `observacao` (após `strip()`) for não vazia, acrescenta `{"rotulo": "Observações técnicas", "valor": observacao_limpa}` em `campos` (omitido quando vazia).
- **Racional:** `RegistrosEtapa.vue` já renderiza `registro.campos` com rótulo em destaque e sem exigir alteração no componente compartilhado.

### 4. Frontend (`ProcessamentoCaso.vue`, store e serviços HTTP/mock)
- **`ProcessamentoCaso.vue`:**
  - Manter o card **"Da macroscopia"** (somente leitura) mostrando a sugestão original da Macroscopia.
  - Adicionar seção **"Rota e observações técnicas"** na bancada:
    - **Editável (`bancada.editavel`):** seletor de rota (`Histotécnico` / `Manual`, pré-preenchido com `bancada.processamento?.rota ?? bancada.macroscopia?.rotaProcessamento ?? null`), aviso discreto (`text-paper-warning-strong` / badge) quando `rotaSelecionada !== bancada.macroscopia?.rotaProcessamento`, campo `<textarea>` `Observações técnicas` (até 2000 caracteres) e botão **"Salvar dados da bancada"** (`PUT /api/ap/processamento/bancada`). Ao clicar em **"Concluir e encaminhar à Microscopia"**, envia `rota` e `observacao` atuais no corpo de `POST /api/ap/processamento/conclusao` (evitando perda de edição não salva).
    - **Somente leitura (concluído):** exibe a rota efetiva confirmada (com indicação discreta se foi ajustada em relação à Macroscopia) e as observações técnicas (ou `"Nenhuma observação registrada"` / oculto se ausente).
- **Serviços HTTP e Mock:**
  - `ProcessamentoService.salvarBancada(input, usuario)` → `PUT /api/ap/processamento/bancada`.
  - `ProcessamentoService.concluir(input, usuario)` → aceita `numeroInterno` + `rota?` + `observacao?` (mantendo assinatura limpa em `ProcessamentoService`, `http.ts`, `processamentoServiceMock.ts` e `stores/processamento.ts`).

## Risks / Trade-offs

- **[Chamadores ou testes antigos enviando apenas `{"numeroInterno": "..."}` em `POST /api/ap/processamento/conclusao`]** → Mitigado tornando `rota` e `observacao` opcionais no schema de conclusão e fazendo fallback automático para a rota salva na bancada ou sugerida pela Macroscopia (retornando `422` apenas se nenhuma das fontes tiver rota).
- **[Divergência visual entre rota sugerida na Macroscopia e rota efetiva no Processamento]** → Mitigado mantendo o card "Da macroscopia" intacto como referência histórica e destacando discretamente o ajuste na seção do Processamento.
