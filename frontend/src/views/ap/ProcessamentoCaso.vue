<template>
  <div class="space-y-4">
    <router-link to="/processamento" class="focus-ring inline-flex items-center gap-1 rounded text-sm text-paper-primary-strong hover:underline">
      <ArrowLeftIcon class="h-4 w-4" aria-hidden="true" /> Fila do Processamento
    </router-link>

    <LoadingIndicator v-if="carregando && !bancada" />
    <Alert v-else-if="erroCarga" variant="danger" title="Não foi possível abrir o caso">{{ erroCarga }}</Alert>

    <template v-else-if="bancada">
      <CabecalhoBancada :caso="bancada.caso" />

      <div v-if="bancada.ocorrencia && !concluido" class="flex justify-end">
        <Button variant="secondary" size="sm" @click="ncAberta = true">Rejeitar exame / Não conformidade</Button>
      </div>
      <NaoConformidadeBancada
        :show="ncAberta"
        etapa="PROCESSAMENTO"
        :identificador="bancada.caso.numeroInterno"
        :registrar="store.registrarNaoConformidade"
        @close="ncAberta = false"
        @registrada="aposNaoConformidade"
      />

      <Alert v-if="bancada.ocorrencia?.status === 'PENDENTE'" variant="info" title="Caso aguardando chegada na bancada">
        <p>Assuma o caso para gerar as lâminas.</p>
        <Button size="sm" class="mt-2" :loading="assumindo" @click="assumir">Assumir na bancada</Button>
      </Alert>

      <Alert v-if="concluido && bancada.ultimaConclusao" variant="success" title="Processamento concluído">
        {{ bancada.ultimaConclusao.responsavelFim?.nome }} · {{ formatarDataHora(bancada.ultimaConclusao.concluidaEm) }}.
        Caso encaminhado à {{ ETAPAS[bancada.caso.etapaAtual ?? 'MICROSCOPIA'] ?? 'Microscopia' }}.
      </Alert>

      <!-- Dados vindos da macroscopia, somente leitura -->
      <Card>
        <h3 class="text-lg font-bold text-gray-800">Da macroscopia</h3>
        <dl v-if="bancada.macroscopia" class="mt-3 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2 lg:grid-cols-4">
          <div><dt class="form-label">Rota sugerida</dt><dd class="font-bold">{{ rotaMacro }}</dd></div>
          <div><dt class="form-label">Tipo de material</dt><dd>{{ bancada.macroscopia.tipoMaterial || 'Não informado' }}</dd></div>
          <div><dt class="form-label">Sobra em fixador</dt><dd>{{ bancada.macroscopia.sobraEmFixador ? 'Sim' : 'Não' }}</dd></div>
          <div>
            <dt class="form-label">Macroscopia</dt>
            <dd>{{ bancada.macroscopia.responsavel.nome }} · {{ formatarDataHora(bancada.macroscopia.registradoEm) }}</dd>
          </div>
        </dl>
        <p v-else class="mt-2 text-sm text-gray-500">Não há registro de macroscopia concluído para este caso.</p>
      </Card>

      <!-- Rota efetiva e observações técnicas (editável em andamento; somente leitura quando concluído) -->
      <Card v-if="bancada.editavel || concluido">
        <div class="flex flex-wrap items-baseline justify-between gap-2">
          <h3 class="text-lg font-bold text-gray-800">Rota e observações técnicas</h3>
          <span v-if="bancada.processamento?.atualizadoEm" class="text-xs text-gray-500">
            Atualizado por {{ bancada.processamento.atualizadoPor?.nome || 'Técnico' }} · {{ formatarDataHora(bancada.processamento.atualizadoEm) }}
          </span>
        </div>

        <form v-if="bancada.editavel" class="mt-3 space-y-3" @submit.prevent="salvarDadosBancada">
          <fieldset>
            <legend class="form-label">Rota de processamento *</legend>
            <div class="mt-1 flex flex-wrap gap-2">
              <label
                v-for="opcao in OPCOES_ROTA"
                :key="opcao.valor"
                class="inline-flex cursor-pointer items-center gap-2 rounded-md border px-3 py-1.5 text-sm font-semibold"
                :class="
                  rotaSelecionada === opcao.valor
                    ? 'border-paper-primary bg-paper-primary/10 text-paper-primary-strong'
                    : 'border-gray-300 bg-gray-50 text-gray-700'
                "
              >
                <input
                  v-model="rotaSelecionada"
                  type="radio"
                  :value="opcao.valor"
                  class="text-paper-primary focus:ring-paper-primary"
                  :disabled="ocupado !== null"
                />
                {{ opcao.rotulo }}
              </label>
            </div>
            <p v-if="rotaAlteradaDaMacro" class="mt-1.5 text-xs font-semibold text-paper-warning-strong">
              Rota ajustada em relação à sugerida na Macroscopia ({{ rotaMacro }}). A alteração será registrada na auditoria.
            </p>
          </fieldset>

          <div>
            <label for="proc-observacao" class="form-label">Observações técnicas (opcional)</label>
            <textarea
              id="proc-observacao"
              v-model="observacaoTecnica"
              rows="2"
              maxlength="2000"
              class="form-control"
              placeholder="Ex.: intercorrências no processamento, tecido calcificado, necessidade de nova inclusão"
              :disabled="ocupado !== null"
            ></textarea>
          </div>

          <div class="flex justify-end">
            <Button
              type="submit"
              size="sm"
              variant="secondary"
              :loading="ocupado === 'bancada'"
              :disabled="ocupado !== null || !rotaSelecionada"
            >
              Salvar rota e observações
            </Button>
          </div>
        </form>

        <dl v-else class="mt-3 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
          <div>
            <dt class="form-label">Rota efetiva</dt>
            <dd class="font-bold">
              {{ rotaEfetivaRotulo }}
              <span v-if="rotaAlteradaSalva" class="ml-1.5 text-xs font-normal text-paper-warning-strong">
                (ajustada em relação à Macroscopia: {{ rotaMacro }})
              </span>
            </dd>
          </div>
          <div>
            <dt class="form-label">Observações técnicas</dt>
            <dd class="whitespace-pre-line text-gray-800">
              {{ bancada.processamento?.observacao || 'Nenhuma observação registrada.' }}
            </dd>
          </div>
        </dl>
      </Card>

      <Card>
        <div class="flex flex-wrap items-center gap-3">
          <!-- Totais na linha de base do título, à direita dele. -->
          <div class="flex flex-wrap items-baseline gap-x-3">
            <h3 class="text-lg font-bold text-gray-800">Lâminas por cassete *</h3>
            <span class="text-sm text-gray-500" aria-live="polite">{{ totais }}</span>
          </div>
          <div class="-my-0.5 ml-auto flex flex-wrap items-center gap-2">
            <Button
              v-if="laminasImprimiveis.length > 0"
              size="sm"
              variant="secondary"
              @click="abrirEtiquetasLaminas()"
            >
              <PrinterIcon class="mr-1.5 h-4 w-4" aria-hidden="true" /> Imprimir etiquetas
            </Button>
            <Button v-if="bancada.editavel && bancada.cassetes.length" size="sm" variant="secondary"
                    :loading="ocupado === 'sugeridas'" @click="gerarSugeridas">
              Gerar lâminas sugeridas
            </Button>
          </div>
        </div>
        <p class="text-sm text-gray-500">
          Sugestão: uma H&amp;E por cassete e uma lâmina a mais para cada coloração especial anotada na macro.
        </p>
        <Alert v-if="!bancada.cassetes.length" variant="warning" class="mt-3">
          O caso não tem cassetes registrados na Macroscopia, então não há lâminas a gerar e o processamento não pode ser concluído.
          Confira o registro da macroscopia do caso.
        </Alert>

        <section v-for="cassete in bancada.cassetes" :key="cassete.codigo" class="mt-4 rounded-md border border-gray-200 bg-gray-50 p-3"
                 :aria-labelledby="`proc-cassete-${idDe(cassete.codigo)}`">
          <div class="flex flex-wrap items-center gap-x-3 gap-y-1">
            <h4 :id="`proc-cassete-${idDe(cassete.codigo)}`" class="font-bold text-gray-800">Cassete {{ cassete.rotulo }}</h4>
            <span class="text-sm text-gray-600">{{ amostraDe(cassete.codigoAmostra) }}</span>
            <span v-if="textoFragmentos(cassete)" class="text-xs text-gray-500">{{ textoFragmentos(cassete) }}</span>
            <span v-if="cassete.coloracoesEspeciais.length" class="text-xs font-bold text-paper-primary-strong">
              Macro pediu: {{ cassete.coloracoesEspeciais.map(nomeColoracao).join(', ') }}
            </span>
          </div>

          <ul v-if="laminasDe(cassete.codigo).length" class="mt-3 flex flex-wrap gap-2">
            <li v-for="lamina in laminasDe(cassete.codigo)" :key="lamina.codigo"
                class="inline-flex items-center gap-2 rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm">
              <RectangleStackIcon class="h-4 w-4 text-gray-500" aria-hidden="true" />
              <span class="font-bold tabular-nums">{{ lamina.rotulo }}</span>
              <span>{{ nomeColoracao(lamina.coloracao) }}</span>
              <button
                v-if="lamina.codigo"
                type="button"
                class="focus-ring rounded-full text-gray-500 hover:text-paper-primary-strong"
                :aria-label="`Imprimir etiqueta da lâmina ${lamina.rotulo} (${nomeColoracao(lamina.coloracao)})`"
                title="Imprimir etiqueta da lâmina"
                @click="abrirEtiquetasLaminas([lamina.codigo])"
              >
                <PrinterIcon class="h-4 w-4" aria-hidden="true" />
              </button>
              <button v-if="bancada.editavel" type="button" class="focus-ring rounded-full text-gray-500 hover:text-paper-danger-strong"
                      :aria-label="`Remover a lâmina ${lamina.rotulo} (${nomeColoracao(lamina.coloracao)})`"
                      :disabled="ocupado !== null" @click="remover(lamina.codigo)">
                <XMarkIcon class="h-4 w-4" aria-hidden="true" />
              </button>
            </li>
          </ul>
          <p v-else class="mt-2 text-sm" :class="tentouConcluir ? 'font-bold text-paper-danger-strong' : 'text-gray-500'">
            Nenhuma lâmina gerada para este cassete.
          </p>

          <div v-if="bancada.editavel" class="mt-3 w-64">
            <SelectBusca :id="`proc-lamina-${idDe(cassete.codigo)}`" :model-value="null" :opcoes="opcoesColoracao"
                         :rotulo="`Acrescentar lâmina ao cassete ${cassete.rotulo}`" placeholder="Acrescentar lâmina"
                         :disabled="ocupado !== null" @update:model-value="(valor) => acrescentar(cassete.codigo, String(valor))" />
          </div>
        </section>
      </Card>

      <Alert v-if="erroAcao" variant="danger">{{ erroAcao }}</Alert>

      <div v-if="bancada.editavel" class="flex justify-end">
        <Button v-if="authStore.hasPermission('processamento:concluir')" :loading="ocupado === 'conclusao'"
                :disabled="!bancada.cassetes.length" @click="concluir">
          Concluir e encaminhar à Microscopia
        </Button>
      </div>

      <Alert v-else-if="!concluido && bancada.ocorrencia?.status !== 'PENDENTE'" variant="warning">
        O caso não está disponível para registro no Processamento (situação: {{ STATUS_CASO[bancada.caso.status]?.rotulo ?? bancada.caso.status }}).
      </Alert>

      <PrintPreview
        :show="etiquetasAbertas"
        tipo="ETIQUETAS_MATERIAIS"
        :materiais-etiqueta="dadosEtiquetasLaminas"
        :selecao-inicial="selecaoEtiquetas"
        @close="etiquetasAbertas = false"
      />
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useToast } from 'vue-toastification';
import { ArrowLeftIcon, PrinterIcon, RectangleStackIcon, XMarkIcon } from '@heroicons/vue/24/outline';
import Alert from '../../components/Alert.vue';
import Button from '../../components/Button.vue';
import Card from '../../components/Card.vue';
import LoadingIndicator from '../../components/LoadingIndicator.vue';
import SelectBusca from '../../components/SelectBusca.vue';
import CabecalhoBancada from '../../components/ap/bancada/CabecalhoBancada.vue';
import PrintPreview from '../../components/ap/PrintPreview.vue';
import NaoConformidadeBancada from '../../components/ap/bancada/NaoConformidadeBancada.vue';
import { ETAPAS, STATUS_CASO } from '../../constants/ap';
import { formatarDataHora } from '../../helpers/formato';
import { rotuloAmostra, textoFragmentos } from '../../helpers/laudoMacroscopia';
import { catalogoService, mensagemDeErro } from '../../services/ap';
import { useAuthStore } from '../../stores/auth';
import { useProcessamentoStore } from '../../stores/processamento';
import type { ColoracaoEspecial, DadosEtiquetasMateriais, ResultadoNaoConformidadeProcessamento, RotaProcessamento } from '../../types/ap';

const props = defineProps<{ numero: string }>();

const store = useProcessamentoStore();
const authStore = useAuthStore();
const toast = useToast();

const carregando = ref(false);
const erroCarga = ref<string | null>(null);
const erroAcao = ref<string | null>(null);
const assumindo = ref(false);
const ncAberta = ref(false);
const etiquetasAbertas = ref(false);
const selecaoEtiquetas = ref<string[] | null>(null);
/** Operação em andamento: `sugeridas`, `bancada`, `conclusao` ou o código do cassete/lâmina. */
const ocupado = ref<string | null>(null);
/** Depois da 1ª tentativa de concluir, os cassetes sem lâmina ficam destacados. */
const tentouConcluir = ref(false);
const coloracoesAtivasApi = ref<ColoracaoEspecial[] | null>(null);
const rotaSelecionada = ref<RotaProcessamento | null>(null);
const observacaoTecnica = ref('');

const bancada = computed(() => store.bancada);
const concluido = computed(() => !bancada.value?.ocorrencia && !!bancada.value?.ultimaConclusao);
const catalogoAtivo = computed<ColoracaoEspecial[]>(() =>
  coloracoesAtivasApi.value
    ? [{ codigo: 'HE', nome: 'H&E' }, ...coloracoesAtivasApi.value]
    : (bancada.value?.catalogoColoracoes ?? []),
);
const nomes = computed<Record<string, string>>(() => ({
  HE: 'H&E',
  ...(bancada.value?.nomesColoracoes ?? {}),
  ...Object.fromEntries(catalogoAtivo.value.map((item) => [item.codigo, item.nome])),
}));
const opcoesColoracao = computed(() => catalogoAtivo.value.map((item) => ({ valor: item.codigo, rotulo: item.nome })));
const ROTULOS_ROTA: Record<RotaProcessamento, string> = { HISTOTECNICO: 'Histotécnico', MANUAL: 'Manual' };
const OPCOES_ROTA: { valor: RotaProcessamento; rotulo: string }[] = [
  { valor: 'HISTOTECNICO', rotulo: 'Histotécnico' },
  { valor: 'MANUAL', rotulo: 'Manual' },
];
const rotaMacro = computed(() => {
  const valor = bancada.value?.macroscopia?.rotaProcessamento;
  return valor ? ROTULOS_ROTA[valor] : 'Não informada';
});
const rotaEfetivaRotulo = computed(() => {
  const valor = bancada.value?.processamento?.rota ?? bancada.value?.macroscopia?.rotaProcessamento;
  return valor ? ROTULOS_ROTA[valor] : 'Não informada';
});
const rotaAlteradaDaMacro = computed(() => {
  const sugerida = bancada.value?.macroscopia?.rotaProcessamento;
  return Boolean(sugerida && rotaSelecionada.value && rotaSelecionada.value !== sugerida);
});
const rotaAlteradaSalva = computed(() => {
  const sugerida = bancada.value?.macroscopia?.rotaProcessamento;
  const efetiva = bancada.value?.processamento?.rota;
  return Boolean(sugerida && efetiva && efetiva !== sugerida);
});
const totais = computed(() => {
  const laminas = bancada.value?.laminas.length ?? 0;
  const cassetes = bancada.value?.cassetes.length ?? 0;
  return `${laminas} lâmina(s) · ${cassetes} cassete(s)`;
});

const nomeColoracao = (codigo: string): string => nomes.value[codigo] ?? codigo;
const laminasImprimiveis = computed(() => (bancada.value?.laminas ?? []).filter((item) => Boolean(item.codigo)));
const dadosEtiquetasLaminas = computed<DadosEtiquetasMateriais | null>(() => {
  if (!bancada.value) return null;
  return {
    numeroInterno: bancada.value.caso.numeroInterno,
    urgente: bancada.value.caso.urgente,
    titulo: 'Etiquetas de lâminas',
    nomesColoracoes: nomes.value,
    itens: laminasImprimiveis.value.map((l) => ({
      codigo: l.codigo,
      tipoItem: 'LAMINA',
      rotulo: l.rotulo,
      coloracao: l.coloracao,
    })),
  };
});

function abrirEtiquetasLaminas(codigos?: string[]): void {
  if (!laminasImprimiveis.value.length) return;
  selecaoEtiquetas.value = codigos && codigos.length ? codigos : null;
  etiquetasAbertas.value = true;
}
const idDe = (codigo: string): string => codigo.replace(/[^A-Za-z0-9]/g, '-');
const laminasDe = (codigoCassete: string) => (bancada.value?.laminas ?? []).filter((item) => item.codigoCassete === codigoCassete);
function amostraDe(codigoAmostra: string): string {
  const amostra = bancada.value?.amostras.find((item) => item.codigoAmostra === codigoAmostra);
  return amostra ? rotuloAmostra(amostra) : '';
}

async function carregarColoracoesAtivas(): Promise<void> {
  try {
    coloracoesAtivasApi.value = await catalogoService.listarColoracoesAtivas();
  } catch {
    coloracoesAtivasApi.value = null;
  }
}

function sincronizarFormulario(): void {
  rotaSelecionada.value =
    bancada.value?.processamento?.rota ?? bancada.value?.macroscopia?.rotaProcessamento ?? null;
  observacaoTecnica.value = bancada.value?.processamento?.observacao ?? '';
}

async function recarregar(): Promise<void> {
  carregando.value = true;
  erroCarga.value = null;
  erroAcao.value = null;
  tentouConcluir.value = false;
  try {
    await Promise.all([store.abrirBancada(props.numero), carregarColoracoesAtivas()]);
    sincronizarFormulario();
  } catch (erro) {
    erroCarga.value = mensagemDeErro(erro);
  } finally {
    carregando.value = false;
  }
}

async function executar(chave: string, acao: () => Promise<unknown>): Promise<boolean> {
  ocupado.value = chave;
  erroAcao.value = null;
  try {
    await acao();
    return true;
  } catch (erro) {
    toast.error(mensagemDeErro(erro, 'Não foi possível alterar as lâminas.'));
    return false;
  } finally {
    ocupado.value = null;
  }
}

async function assumir(): Promise<void> {
  assumindo.value = true;
  try {
    await store.registrarChegada(props.numero);
    await recarregar();
  } catch (erro) {
    erroAcao.value = mensagemDeErro(erro);
  } finally {
    assumindo.value = false;
  }
}

function gerarSugeridas(): void {
  void executar('sugeridas', async () => {
    const { criadas } = await store.gerarLaminasSugeridas(props.numero);
    if (!criadas) toast.info('Todos os cassetes já têm lâmina.');
  });
}

function acrescentar(codigoCassete: string, coloracao: string): void {
  void executar(codigoCassete, () => store.criarLamina({ numeroInterno: props.numero, codigoCassete, coloracao }));
}

function remover(codigo: string): void {
  void executar(codigo, () => store.removerLamina(props.numero, codigo));
}

async function salvarDadosBancada(): Promise<void> {
  if (!rotaSelecionada.value) {
    erroAcao.value = 'Selecione a rota de processamento antes de salvar.';
    return;
  }
  ocupado.value = 'bancada';
  erroAcao.value = null;
  try {
    await store.salvarBancada({
      numeroInterno: props.numero,
      rota: rotaSelecionada.value,
      observacao: observacaoTecnica.value.trim() || null,
    });
    sincronizarFormulario();
    toast.success('Rota e observações técnicas salvas.');
  } catch (erro) {
    erroAcao.value = mensagemDeErro(erro);
    toast.error(erroAcao.value);
  } finally {
    ocupado.value = null;
  }
}

/** O servidor é a referência; a checagem local só destaca os cassetes sem lâmina. */
async function concluir(): Promise<void> {
  tentouConcluir.value = true;
  const semLamina = (bancada.value?.cassetes ?? []).filter((cassete) => !laminasDe(cassete.codigo).length);
  if (semLamina.length) {
    erroAcao.value = semLamina.map((cassete) => `Gere ao menos uma lâmina do cassete ${cassete.rotulo}.`).join(' ');
    return;
  }
  if (!rotaSelecionada.value) {
    erroAcao.value = 'Informe a rota de processamento (Histotécnico ou Manual) antes de concluir.';
    return;
  }
  ocupado.value = 'conclusao';
  erroAcao.value = null;
  try {
    await store.concluir({
      numeroInterno: props.numero,
      rota: rotaSelecionada.value,
      observacao: observacaoTecnica.value.trim() || null,
    });
    sincronizarFormulario();
    toast.success(`Processamento do caso ${props.numero} concluído. Encaminhado à Microscopia.`);
  } catch (erro) {
    erroAcao.value = mensagemDeErro(erro);
  } finally {
    ocupado.value = null;
  }
}

async function aposNaoConformidade(resultado: ResultadoNaoConformidadeProcessamento): Promise<void> {
  ncAberta.value = false;
  toast.success(
    resultado.desfecho === 'RETORNO_MACROSCOPIA'
      ? `Caso ${props.numero} retornado à Macroscopia por erro.`
      : `Exame ${props.numero} rejeitado na etapa de Processamento.`,
  );
  await recarregar();
}

watch(() => props.numero, recarregar, { immediate: true });
</script>
