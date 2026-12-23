<template>
  <Modal :show="show" size="md" :close-on-backdrop="false" @close="fechar">
    <template #header>
      <span class="block leading-tight">Rejeitar exame</span>
      <span class="mt-0.5 block text-xs font-normal text-gray-500">Registrar não conformidade</span>
    </template>

    <form id="form-nc-bancada" class="space-y-4" novalidate @submit.prevent="enviar">
      <div>
        <label for="nc-bancada-motivo" class="form-label">Motivo *</label>
        <SelectBusca
          id="nc-bancada-motivo"
          v-model="motivo"
          :opcoes="opcoesMotivoEfetivas"
          rotulo="Motivo"
          placeholder="Selecione o motivo"
          :invalid="!!erros.motivo"
        />
        <p v-if="erros.motivo" class="mt-1 text-sm text-paper-danger-strong">{{ erros.motivo }}</p>
      </div>

      <div>
        <label for="nc-bancada-justificativa" class="form-label">
          Justificativa{{ motivo === 'OUTROS' ? ' *' : '' }}
        </label>
        <textarea
          id="nc-bancada-justificativa"
          v-model="justificativa"
          rows="3"
          class="form-control"
          maxlength="2000"
          placeholder="Detalhes adicionais sobre o motivo"
          :aria-invalid="erros.justificativa ? 'true' : undefined"
        />
        <p v-if="erros.justificativa" class="mt-1 text-sm text-paper-danger-strong">{{ erros.justificativa }}</p>
      </div>

      <!-- Fluxo da Macroscopia -->
      <template v-if="etapaEfetiva === 'MACROSCOPIA'">
        <Alert v-if="laudoJaRegistrado" variant="warning">
          Este caso já possui laudo macroscópico registrado; só é possível cancelar o exame.
        </Alert>
        <template v-else>
          <fieldset>
            <legend class="form-label">A macroscopia já salvou algo neste exame no AGHU? *</legend>
            <div class="mt-1 flex gap-4">
              <label class="inline-flex items-center gap-2 text-sm text-gray-800">
                <input v-model="salvouAghu" type="radio" name="nc-bancada-aghu" :value="false" class="focus-ring" /> Não
              </label>
              <label class="inline-flex items-center gap-2 text-sm text-gray-800">
                <input v-model="salvouAghu" type="radio" name="nc-bancada-aghu" :value="true" class="focus-ring" /> Sim
              </label>
            </div>
            <p v-if="erros.desfecho" class="mt-1 text-sm text-paper-danger-strong">{{ erros.desfecho }}</p>
          </fieldset>
          <Alert v-if="salvouAghu !== null" :variant="salvouAghu ? 'warning' : 'info'">
            <template v-if="salvouAghu">
              O exame será cancelado e a Recepção precisará abrir uma nova solicitação.
            </template>
            <template v-else>
              O exame volta para a Recepção na mesma solicitação e os cassetes atuais são descartados.
            </template>
          </Alert>
        </template>
      </template>

      <!-- Fluxo do Processamento Técnico -->
      <template v-else-if="etapaEfetiva === 'PROCESSAMENTO'">
        <fieldset>
          <legend class="form-label">O que fazer com o exame? *</legend>
          <div class="mt-1 space-y-2">
            <label class="flex cursor-pointer items-start gap-2.5 rounded-md border border-gray-200 bg-gray-50 p-3 text-sm">
              <input
                v-model="desfechoProcessamento"
                type="radio"
                name="nc-bancada-desfecho-proc"
                value="RETORNO_MACROSCOPIA"
                class="focus-ring mt-0.5"
              />
              <span>
                <strong class="block text-gray-900">Devolver à Macroscopia</strong>
                <span class="text-xs text-gray-600">
                  Retorna à fila da Macroscopia para corrigir clivagem ou cassete.
                </span>
              </span>
            </label>
            <label class="flex cursor-pointer items-start gap-2.5 rounded-md border border-gray-200 bg-gray-50 p-3 text-sm">
              <input
                v-model="desfechoProcessamento"
                type="radio"
                name="nc-bancada-desfecho-proc"
                value="REJEITAR_EXAME"
                class="focus-ring mt-0.5"
              />
              <span>
                <strong class="block text-gray-900">Rejeitar exame</strong>
                <span class="text-xs text-gray-600">
                  Interrompe o processamento e retira o exame da fila.
                </span>
              </span>
            </label>
          </div>
          <p v-if="erros.desfecho" class="mt-1 text-sm text-paper-danger-strong">{{ erros.desfecho }}</p>
        </fieldset>
      </template>

      <!-- Fluxo da IHQ -->
      <template v-else-if="etapaEfetiva === 'IHQ'">
        <Alert variant="warning">
          Interrompe apenas este exame de IHQ. O exame histopatológico (HP) de origem não é alterado.
        </Alert>
      </template>

      <Alert v-if="erro" variant="danger">{{ erro }}</Alert>
    </form>

    <template #footer>
      <Button variant="secondary" :disabled="enviando" @click="fechar">Cancelar</Button>
      <Button type="submit" form="form-nc-bancada" :variant="varianteBotao" :loading="enviando">
        {{ rotuloBotao }}
      </Button>
    </template>
  </Modal>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue';
import Alert from '../../Alert.vue';
import Button from '../../Button.vue';
import Modal from '../../Modal.vue';
import SelectBusca from '../../SelectBusca.vue';
import {
  MOTIVOS_NC_BANCADA,
  MOTIVOS_NC_IHQ,
  MOTIVOS_NC_PROCESSAMENTO,
  TIPOS_NAO_CONFORMIDADE,
} from '../../../constants/ap';
import { mensagemDeErro } from '../../../services/ap';
import type {
  DesfechoNaoConformidadeProcessamento,
  NaoConformidadeIhqInput,
  NaoConformidadeMacroscopiaInput,
  NaoConformidadeProcessamentoInput,
  TipoNaoConformidadeCodigo,
} from '../../../types/ap';

export type EtapaBancadaNc = 'MACROSCOPIA' | 'PROCESSAMENTO' | 'IHQ';

export type PayloadNaoConformidadeBancada =
  | NaoConformidadeMacroscopiaInput
  | NaoConformidadeProcessamentoInput
  | NaoConformidadeIhqInput;

const props = defineProps<{
  show: boolean;
  etapa?: EtapaBancadaNc;
  /** Identificador do registro (`numeroInterno` ou `codigoInternoIhq`). */
  identificador?: string;
  /** Alias mantido por compatibilidade com `MacroscopiaCaso.vue`. */
  numeroInterno?: string;
  /** Opções de motivo; quando omitidas, usa a lista padrão da etapa. */
  opcoesMotivo?: { valor: string; rotulo: string }[];
  /** Específico da Macroscopia: já existe laudo registrado (revisão da peça). */
  laudoJaRegistrado?: boolean;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  registrar: (input: any) => Promise<any>;
}>();

const emit = defineEmits<{
  (e: 'close'): void;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  (e: 'registrada', resultado: any): void;
}>();

const etapaEfetiva = computed<EtapaBancadaNc>(() => props.etapa ?? 'MACROSCOPIA');
const identificadorEfetivo = computed(() => props.identificador ?? props.numeroInterno ?? '');

const opcoesMotivoEfetivas = computed(() => {
  if (props.opcoesMotivo?.length) return props.opcoesMotivo;
  if (etapaEfetiva.value === 'PROCESSAMENTO') {
    return Object.entries(MOTIVOS_NC_PROCESSAMENTO).map(([valor, rotulo]) => ({ valor, rotulo }));
  }
  if (etapaEfetiva.value === 'IHQ') {
    return Object.entries(MOTIVOS_NC_IHQ).map(([valor, rotulo]) => ({ valor, rotulo }));
  }
  return MOTIVOS_NC_BANCADA.map((codigo) => ({ valor: codigo, rotulo: TIPOS_NAO_CONFORMIDADE[codigo] }));
});

const motivo = ref<string | null>(null);
const justificativa = ref('');
const salvouAghu = ref<boolean | null>(null);
const desfechoProcessamento = ref<DesfechoNaoConformidadeProcessamento | null>(null);
const enviando = ref(false);
const erro = ref<string | null>(null);
const erros = reactive<{ motivo?: string; justificativa?: string; desfecho?: string }>({});

const varianteBotao = computed<'danger' | 'primary'>(() => {
  if (etapaEfetiva.value === 'PROCESSAMENTO' && desfechoProcessamento.value === 'RETORNO_MACROSCOPIA') {
    return 'primary';
  }
  return 'danger';
});

const rotuloBotao = computed(() => {
  if (etapaEfetiva.value === 'IHQ') return 'Rejeitar IHQ';
  if (etapaEfetiva.value === 'PROCESSAMENTO') {
    return desfechoProcessamento.value === 'RETORNO_MACROSCOPIA'
      ? 'Devolver à Macroscopia'
      : 'Rejeitar exame';
  }
  return salvouAghu.value ? 'Cancelar exame' : 'Rejeitar exame';
});

watch(
  () => props.show,
  (aberto) => {
    if (!aberto) return;
    motivo.value = null;
    justificativa.value = '';
    salvouAghu.value = props.laudoJaRegistrado ? true : null;
    desfechoProcessamento.value = null;
    erro.value = null;
    Object.assign(erros, { motivo: undefined, justificativa: undefined, desfecho: undefined });
  },
);

function fechar(): void {
  if (!enviando.value) emit('close');
}

async function enviar(): Promise<void> {
  erros.motivo = motivo.value ? undefined : 'Selecione o motivo.';
  erros.justificativa =
    motivo.value === 'OUTROS' && !justificativa.value.trim()
      ? 'Informe a justificativa ao selecionar "Outros".'
      : undefined;

  if (etapaEfetiva.value === 'MACROSCOPIA') {
    erros.desfecho = salvouAghu.value === null ? 'Informe se a macroscopia já salvou no AGHU.' : undefined;
  } else if (etapaEfetiva.value === 'PROCESSAMENTO') {
    erros.desfecho = desfechoProcessamento.value ? undefined : 'Selecione o que fazer com o exame.';
  } else {
    erros.desfecho = undefined;
  }

  if (erros.motivo || erros.justificativa || erros.desfecho) return;

  enviando.value = true;
  erro.value = null;
  try {
    let payload: PayloadNaoConformidadeBancada;
    if (etapaEfetiva.value === 'MACROSCOPIA') {
      payload = {
        numeroInterno: identificadorEfetivo.value,
        tipo: motivo.value as TipoNaoConformidadeCodigo,
        descricao: justificativa.value.trim() || null,
        macroSalvaNoAghu: salvouAghu.value!,
      };
    } else if (etapaEfetiva.value === 'PROCESSAMENTO') {
      payload = {
        numeroInterno: identificadorEfetivo.value,
        motivo: motivo.value!,
        justificativa: justificativa.value.trim() || null,
        desfecho: desfechoProcessamento.value!,
      };
    } else {
      payload = {
        codigoInternoIhq: identificadorEfetivo.value,
        motivo: motivo.value!,
        justificativa: justificativa.value.trim() || null,
      };
    }

    const resultado = await props.registrar(payload);
    emit('registrada', resultado);
  } catch (falha) {
    erro.value = mensagemDeErro(falha);
  } finally {
    enviando.value = false;
  }
}
</script>
