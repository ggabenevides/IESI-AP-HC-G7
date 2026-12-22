<template>
  <teleport to="body">
    <div
      v-if="show && (tipo === 'ETIQUETAS_MATERIAIS' ? !!materiaisEtiqueta : !!caso)"
      id="print-root"
      class="fixed inset-0 z-50 flex flex-col bg-gray-600/95"
      role="dialog"
      aria-modal="true"
      :aria-label="titulo"
    >
      <!-- Barra de ações (não é impressa) -->
      <div class="no-print flex flex-wrap items-center justify-between gap-3 bg-white px-6 py-3 shadow">
        <div class="flex items-center gap-3">
          <PrinterIcon class="h-6 w-6 text-paper-primary-strong" aria-hidden="true" />
          <div>
            <p class="font-bold text-gray-800">{{ titulo }}</p>
            <p class="text-xs text-gray-500">Pré-visualização em escala real · {{ numeroExibicao }}</p>
          </div>
        </div>
        <div class="flex gap-2">
          <Button variant="secondary" @click="emit('close')">Fechar</Button>
          <Button variant="primary" :disabled="botaoImprimirDesabilitado" @click="imprimir">
            <PrinterIcon class="h-5 w-5 mr-2" aria-hidden="true" /> Imprimir
          </Button>
        </div>
      </div>

      <!-- Seleção das etiquetas (não é impressa): só para casos com mais de uma amostra -->
      <fieldset
        v-if="tipo === 'ETIQUETAS' && amostras.length > 1"
        class="no-print border-t border-gray-200 bg-white px-6 py-3"
      >
        <legend class="sr-only">Amostras a imprimir</legend>
        <div class="flex flex-wrap items-center gap-x-4 gap-y-2">
          <span class="text-sm font-bold text-gray-700">Imprimir as etiquetas das amostras:</span>
          <label
            v-for="item in amostras"
            :key="item.codigo"
            :class="selecionadas.includes(item.codigo) ? 'border-paper-primary bg-paper-primary-soft' : 'border-gray-300 bg-white hover:bg-gray-50'"
            class="inline-flex max-w-xs cursor-pointer items-center gap-2 rounded-md border px-3 py-1.5 text-sm transition active:bg-gray-100"
          >
            <input v-model="selecionadas" type="checkbox" :value="item.codigo" class="focus-ring h-4 w-4 rounded" />
            <span class="truncate">
              <strong>{{ item.numeroAmostraAghu ?? item.rotulo }}</strong>
              <template v-if="item.descricao"> · {{ item.descricao }}</template>
            </span>
          </label>
          <Button size="sm" variant="secondary" :disabled="etiquetas.length === amostras.length" @click="selecionarTodas">
            Todas
          </Button>
        </div>
        <p v-if="etiquetas.length === 0" class="mt-2 text-sm font-semibold text-paper-danger-strong" role="status">
          Selecione ao menos uma amostra para imprimir.
        </p>
      </fieldset>

      <!-- Seleção das etiquetas de materiais (cassetes e lâminas) -->
      <fieldset
        v-if="tipo === 'ETIQUETAS_MATERIAIS' && itensMateriais.length > 0"
        class="no-print border-t border-gray-200 bg-white px-6 py-3"
      >
        <legend class="sr-only">Materiais a imprimir</legend>
        <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
          <span class="text-sm font-bold text-gray-700">Imprimir etiquetas:</span>
          <label
            v-for="item in itensMateriais"
            :key="item.codigo"
            :class="
              selecionadosMateriais.includes(item.codigo)
                ? 'border-paper-primary bg-paper-primary-soft'
                : 'border-gray-300 bg-white hover:bg-gray-50'
            "
            class="inline-flex max-w-xs cursor-pointer items-center gap-2 rounded-md border px-3 py-1.5 text-sm transition active:bg-gray-100"
          >
            <input v-model="selecionadosMateriais" type="checkbox" :value="item.codigo" class="focus-ring h-4 w-4 rounded" />
            <span class="truncate">
              <strong>{{ item.tipoItem === 'BLOCO' ? `Cassete ${item.rotulo}` : `Lâmina ${item.rotulo}` }}</strong>
              <template v-if="item.tipoItem === 'LAMINA' && item.coloracao"> · {{ nomeColoracaoMaterial(item.coloracao) }}</template>
            </span>
          </label>
          <Button
            size="sm"
            variant="secondary"
            :disabled="materiaisSelecionados.length === itensMateriais.length"
            @click="selecionarTodosMateriais"
          >
            Selecionar todas
          </Button>
          <Button
            size="sm"
            variant="secondary"
            :disabled="materiaisSelecionados.length === 0"
            @click="limparSelecaoMateriais"
          >
            Limpar seleção
          </Button>
        </div>
        <p v-if="materiaisSelecionados.length === 0" class="mt-2 text-sm font-semibold text-paper-danger-strong" role="status">
          Selecione ao menos um item para imprimir.
        </p>
      </fieldset>

      <!-- Conteúdo impresso -->
      <div class="print-area flex-1 overflow-auto p-8">
        <div v-if="tipo === 'ETIQUETAS'" class="flex flex-wrap justify-center gap-6">
          <div v-for="item in etiquetas" :key="item.codigo" class="pagina-etiqueta shadow-lg">
            <EtiquetaFrasco :caso="casoEtiqueta!" :item="item" />
          </div>
        </div>
        <div v-else-if="tipo === 'ETIQUETAS_MATERIAIS' && materiaisEtiqueta" class="flex flex-wrap justify-center gap-6">
          <div v-for="item in materiaisSelecionados" :key="item.codigo" class="pagina-etiqueta shadow-lg">
            <EtiquetaMaterial
              :numero-interno="materiaisEtiqueta.numeroInterno"
              :urgente="materiaisEtiqueta.urgente"
              :item="item"
              :nomes-coloracoes="materiaisEtiqueta.nomesColoracoes"
            />
          </div>
        </div>
        <div v-else-if="caso" class="flex flex-col items-center gap-6">
          <div class="pagina-ficha bg-white p-[12mm] shadow-lg">
            <FichaTrabalho :caso="caso" :emitida-em="emitidaEm" />
          </div>
          <div class="pagina-ficha bg-white p-[12mm] shadow-lg">
            <FichaHistorico :caso="caso" :emitida-em="emitidaEm" />
          </div>
          <div v-if="laudo" class="pagina-ficha bg-white p-[12mm] shadow-lg">
            <FichaLaudo :caso="caso" :laudo="laudo" :emitida-em="emitidaEm" />
          </div>
        </div>
      </div>
    </div>
  </teleport>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { PrinterIcon } from '@heroicons/vue/24/outline';
import Button from '../Button.vue';
import EtiquetaFrasco from './EtiquetaFrasco.vue';
import EtiquetaMaterial from './EtiquetaMaterial.vue';
import FichaHistorico from './FichaHistorico.vue';
import FichaLaudo from './FichaLaudo.vue';
import FichaTrabalho from './FichaTrabalho.vue';
import { NOMES_COLORACOES_LAMINA } from '../../constants/ap';
import type { CasoAp, DadosEtiquetaRecepcao, DadosEtiquetasMateriais, RegistroEtapa, TipoImpressao, VersaoParecer } from '../../types/ap';

const props = defineProps<{
  show: boolean;
  caso?: CasoAp | null;
  casoEtiqueta?: DadosEtiquetaRecepcao;
  materiaisEtiqueta?: DadosEtiquetasMateriais | null;
  /** Códigos pré-selecionados ao abrir `ETIQUETAS_MATERIAIS`; omitido seleciona todos. */
  selecaoInicial?: string[] | null;
  tipo: TipoImpressao;
  /** Inclui a folha do laudo final na ficha (permissão `ficha:imprimir_laudo`); só o detalhe do caso passa. */
  incluirLaudo?: boolean;
}>();
const emit = defineEmits<{ (e: 'close'): void }>();

const casoEtiqueta = computed(() => props.casoEtiqueta ?? props.caso ?? null);

const emitidaEm = ref(new Date().toISOString());

/** Uma etiqueta por amostra-raiz do caso. */
const amostras = computed(() => casoEtiqueta.value?.materiais.filter((m) => m.tipoItem === 'AMOSTRA') ?? []);

/** Códigos das amostras marcadas para impressão (todas por padrão). */
const selecionadas = ref<string[]>([]);
const selecionarTodas = () => {
  selecionadas.value = amostras.value.map((m) => m.codigo);
};

/** Etiquetas pré-visualizadas e impressas: só as amostras marcadas, na ordem do caso. */
const etiquetas = computed(() => amostras.value.filter((m) => selecionadas.value.includes(m.codigo)));

/** Itens (blocos/lâminas) disponíveis no modo `ETIQUETAS_MATERIAIS`. */
const itensMateriais = computed(() => props.materiaisEtiqueta?.itens ?? []);
const selecionadosMateriais = ref<string[]>([]);

const selecionarTodosMateriais = () => {
  selecionadosMateriais.value = itensMateriais.value.map((m) => m.codigo);
};
const limparSelecaoMateriais = () => {
  selecionadosMateriais.value = [];
};
const inicializarSelecaoMateriais = () => {
  const disponiveis = new Set(itensMateriais.value.map((m) => m.codigo));
  const inicial = (props.selecaoInicial ?? []).filter((codigo) => disponiveis.has(codigo));
  selecionadosMateriais.value = inicial.length > 0 ? inicial : itensMateriais.value.map((m) => m.codigo);
};
const materiaisSelecionados = computed(() =>
  itensMateriais.value.filter((m) => selecionadosMateriais.value.includes(m.codigo)),
);
const nomeColoracaoMaterial = (codigo: string): string =>
  props.materiaisEtiqueta?.nomesColoracoes?.[codigo] ?? NOMES_COLORACOES_LAMINA[codigo] ?? (codigo === 'HE' ? 'H&E' : codigo);

const numeroExibicao = computed(() =>
  props.tipo === 'ETIQUETAS_MATERIAIS'
    ? (props.materiaisEtiqueta?.numeroInterno ?? '')
    : (casoEtiqueta.value?.numeroInterno ?? props.caso?.numeroInterno ?? ''),
);

const botaoImprimirDesabilitado = computed(
  () =>
    (props.tipo === 'ETIQUETAS' && etiquetas.value.length === 0) ||
    (props.tipo === 'ETIQUETAS_MATERIAIS' && materiaisSelecionados.value.length === 0),
);

/** Laudo final: parecer aprovado do caso HP; sem ele (ou sem permissão) a folha não entra. */
const laudo = computed(() => {
  if (!props.incluirLaudo || !props.caso) return null;
  
  // Novo fluxo: parecer aprovado (do endpoint de microscopia)
  // Legado: último registro da etapa APROVACAO
  // Preferir novo fluxo se disponível.
  if (props.caso.parecerAprovado) {
    const parecer = props.caso.parecerAprovado as VersaoParecer;
    // Converter VersaoParecer para RegistroEtapa (são estruturas diferentes)
    return {
      etapa: 'APROVACAO',
      titulo: 'Parecer aprovado',
      campos: [],
      texto: parecer.texto,
      responsavel: parecer.revisadoPor ?? { login: '', nome: 'Desconhecido' },
      registradoEm: parecer.revisadoEm ?? parecer.registradoEm ?? new Date().toISOString(),
    } as RegistroEtapa;
  }
  
  return props.caso.registros.filter((r) => r.etapa === 'APROVACAO').at(-1) ?? null;
});

/** Ficha de trabalho + histórico, e o laudo quando houver. */
const paginasFicha = computed(() => (laudo.value ? 3 : 2));

const titulo = computed(() => {
  if (props.tipo === 'ETIQUETAS') {
    return `Etiquetas de frasco · ${etiquetas.value.length} etiqueta(s)`;
  }
  if (props.tipo === 'ETIQUETAS_MATERIAIS') {
    const base = props.materiaisEtiqueta?.titulo ?? 'Etiquetas de materiais';
    return `${base} · ${materiaisSelecionados.value.length} etiqueta(s)`;
  }
  return `Ficha de trabalho (A4, ${paginasFicha.value} páginas)`;
});

watch(
  () => [props.show, props.tipo, props.selecaoInicial, props.materiaisEtiqueta] as const,
  ([aberto]) => {
    if (!aberto) return;
    emitidaEm.value = new Date().toISOString();
    if (props.tipo === 'ETIQUETAS_MATERIAIS') {
      inicializarSelecaoMateriais();
    } else {
      selecionarTodas();
    }
  },
  { immediate: true },
);

/** Abre a impressão física do conteúdo pré-visualizado no navegador. */
const imprimir = () => {
  if (props.tipo === 'ETIQUETAS_MATERIAIS') {
    if (materiaisSelecionados.value.length === 0) return;
    window.print();
    return;
  }
  if (!props.caso) return;
  if (props.tipo === 'ETIQUETAS' && etiquetas.value.length === 0) return;
  window.print();
};

const aoTeclar = (evento: KeyboardEvent) => {
  if (evento.key === 'Escape' && props.show) emit('close');
};
onMounted(() => document.addEventListener('keydown', aoTeclar));
onUnmounted(() => document.removeEventListener('keydown', aoTeclar));
</script>
