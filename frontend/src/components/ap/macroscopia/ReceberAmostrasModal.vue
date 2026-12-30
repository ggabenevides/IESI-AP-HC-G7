<template>
  <Modal :show="show" size="xl" :close-on-backdrop="false" @close="fechar">
    <template #header>
      Receber amostras<template v-if="consulta"> · {{ consulta.numeroInterno }}</template>
    </template>

    <p v-if="carregando" class="text-sm text-gray-500" aria-live="polite">Carregando as amostras do caso…</p>
    <Alert v-else-if="erroCarga" variant="danger">{{ erroCarga }}</Alert>
    <form v-else-if="consulta" id="form-receber-amostras" class="space-y-4" novalidate @submit.prevent="receber(marcadas)">
      <p class="text-sm text-gray-600">
        <Badge v-if="consulta.urgente" variant="danger" size="sm" class="mr-1">URGENTE</Badge>
        {{ consulta.nomePaciente }} ·
        {{ consulta.recebidas }} de {{ consulta.total }} {{ consulta.total === 1 ? 'amostra recebida' : 'amostras recebidas' }}
      </p>
      <Alert v-if="consulta.modo === 'INTEIRO'" variant="info">
        O caso foi recebido inteiro{{ consulta.amostras[0]?.recebidaPor ? ` por ${consulta.amostras[0].recebidaPor.nome}` : '' }}:
        abra a bancada para registrar.
      </Alert>
      <fieldset v-else>
        <legend class="form-label">Selecione as amostras sob sua responsabilidade</legend>
        <ul class="divide-y divide-gray-200 rounded-md border border-gray-200">
          <li v-for="amostra in consulta.amostras" :key="amostra.codigoAmostra"
              :class="amostra.recebidaPor ? 'bg-gray-100 text-gray-500' : 'bg-white'" class="flex items-start gap-3 p-3">
            <input :id="`receber-${amostra.codigoAmostra}`" v-model="marcadas" type="checkbox" :value="amostra.codigoAmostra"
                   :disabled="!!amostra.recebidaPor || enviando" class="focus-ring mt-1.5" />
            <label :for="`receber-${amostra.codigoAmostra}`" class="flex-1">
              <!-- O selo fica centralizado na altura do nome da amostra (e desce para a linha seguinte se não couber). -->
              <span class="flex flex-wrap items-center gap-x-2 gap-y-1 font-semibold" :class="amostra.recebidaPor ? 'text-gray-500' : 'text-gray-800'">
                <span>{{ rotuloAmostra(amostra) }}</span>
                <Badge v-if="amostra.codigoAmostra === consulta.amostraLida" variant="info" size="sm">Etiqueta lida</Badge>
              </span>
              <span v-if="amostra.recebidaPor" class="block text-xs">
                Recebida por {{ amostra.recebidaPor.nome }} · {{ formatarDataHora(amostra.recebidaEm) }}{{ amostra.concluidaEm ? ' · concluída' : '' }}
              </span>
            </label>
          </li>
        </ul>
      </fieldset>
      <Alert v-if="erro" variant="danger">{{ erro }}</Alert>
    </form>

    <template #footer>
      <!-- O rodapé do Modal não quebra linha: os botões ficam num grupo que quebra em telas estreitas. -->
      <div class="flex w-full flex-wrap justify-end gap-2 [&>button]:grow [&>button]:whitespace-nowrap sm:[&>button]:grow-0">
      <Button variant="secondary" :disabled="enviando" @click="fechar">Voltar</Button>
      <Button v-if="consulta && consulta.modo !== 'NAO_RECEBIDO'" variant="secondary" :disabled="enviando"
              @click="emit('abrir', consulta.numeroInterno)">
        Abrir a bancada
      </Button>
      <template v-if="consulta && consulta.modo !== 'INTEIRO' && livres.length">
        <Button variant="secondary" :loading="enviando && enviandoTodas" :disabled="enviando" @click="receber(null)">
          {{ consulta.recebidas ? 'Receber as restantes' : 'Receber todas' }}
        </Button>
        <Button type="submit" form="form-receber-amostras" :loading="enviando && !enviandoTodas" :disabled="enviando || !marcadas.length">
          {{ marcadas.length === 1 ? 'Receber a marcada' : marcadas.length ? `Receber as ${marcadas.length} marcadas` : 'Receber as marcadas' }}
        </Button>
      </template>
      </div>
    </template>
  </Modal>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import Alert from '../../Alert.vue';
import Badge from '../../Badge.vue';
import Button from '../../Button.vue';
import Modal from '../../Modal.vue';
import { formatarDataHora } from '../../../helpers/formato';
import { rotuloAmostra } from '../../../helpers/laudoMacroscopia';
import { mensagemDeErro } from '../../../services/ap';
import type { ConsultaRecebimento } from '../../../types/ap';

/**
 * Recebimento por amostra na Macroscopia (M18, visita do HC de 23/12): a pistola lê a
 * solicitação (7 dígitos) e a pessoa marca as amostras que ficam com ela. As já recebidas
 * aparecem em cinza; a etiqueta de 10 dígitos já vem marcada.
 */
const props = defineProps<{
  show: boolean;
  /** Código lido ou número interno. */
  codigo: string;
  consultar: (codigo: string) => Promise<ConsultaRecebimento>;
  receberAmostras: (codigo: string, amostras: string[] | null) => Promise<ConsultaRecebimento>;
}>();
const emit = defineEmits<{
  (e: 'close'): void;
  (e: 'recebido', resultado: ConsultaRecebimento): void;
  (e: 'abrir', numeroInterno: string): void;
}>();

const consulta = ref<ConsultaRecebimento | null>(null);
const carregando = ref(false);
const erroCarga = ref<string | null>(null);
const erro = ref<string | null>(null);
const marcadas = ref<string[]>([]);
const enviando = ref(false);
const enviandoTodas = ref(false);

const livres = computed(() => (consulta.value?.amostras ?? []).filter((item) => !item.recebidaPor));

watch(() => props.show, async (aberto) => {
  if (!aberto) return;
  consulta.value = null;
  erro.value = null;
  erroCarga.value = null;
  marcadas.value = [];
  carregando.value = true;
  try {
    consulta.value = await props.consultar(props.codigo);
    const lida = consulta.value.amostras.find((item) => item.codigoAmostra === consulta.value?.amostraLida && !item.recebidaPor);
    marcadas.value = lida ? [lida.codigoAmostra] : [];
  } catch (falha) {
    erroCarga.value = mensagemDeErro(falha);
  } finally {
    carregando.value = false;
  }
}, { immediate: true });

function fechar(): void {
  if (!enviando.value) emit('close');
}

async function receber(amostras: string[] | null): Promise<void> {
  if (!consulta.value) return;
  enviando.value = true;
  enviandoTodas.value = amostras === null;
  erro.value = null;
  try {
    emit('recebido', await props.receberAmostras(consulta.value.numeroInterno, amostras));
  } catch (falha) {
    erro.value = mensagemDeErro(falha);
    // Outra pessoa pode ter recebido no meio tempo: mostra a situação nova.
    try {
      consulta.value = await props.consultar(consulta.value.numeroInterno);
      marcadas.value = marcadas.value.filter((codigo) => livres.value.some((item) => item.codigoAmostra === codigo));
    } catch {
      /* mantém a lista anterior */
    }
  } finally {
    enviando.value = false;
  }
}
</script>
