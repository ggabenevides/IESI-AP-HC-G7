<template>
  <Modal :show="show" size="md" :close-on-backdrop="false" @close="fechar">
    <template #header>Rejeitar exame / Registrar não conformidade · {{ identificadorEfetivo }}</template>

    <form id="form-nc-bancada" class="space-y-4" novalidate @submit.prevent="enviar">
      <div>
        <label for="nc-bancada-motivo" class="form-label">Motivo *</label>
        <SelectBusca
          id="nc-bancada-motivo"
          v-model="motivo"
          :opcoes="opcoesMotivoEfetivas"
          rotulo="Motivo da rejeição ou não conformidade"
          placeholder="Selecione o motivo"
          :invalid="!!erros.motivo"
        />
        <p v-if="erros.motivo" class="mt-1 text-sm text-paper-danger-strong">{{ erros.motivo }}</p>
      </div>

      <div>
        <label for="nc-bancada-justificativa" class="form-label">
          Justificativa{{ motivo === 'OUTROS' ? ' *' : ' (opcional)' }}
        </label>
        <textarea
          id="nc-bancada-justificativa"
          v-model="justificativa"
          rows="3"
          class="form-control"
          maxlength="2000"
          placeholder="Descreva os detalhes da rejeição ou não conformidade identificada na bancada"
          :aria-invalid="erros.justificativa ? 'true' : undefined"
        />
        <p v-if="erros.justificativa" class="mt-1 text-sm text-paper-danger-strong">{{ erros.justificativa }}</p>
      </div>

      <!-- Fluxo da Macroscopia: preservado integralmente (regra AGHU de 18/11) -->
      <template v-if="etapaEfetiva === 'MACROSCOPIA'">
        <p v-if="laudoJaRegistrado" class="text-sm text-gray-600">
          A macroscopia deste caso já foi concluída antes (revisão da peça), com laudo registrado no sistema. Por isso, a não
          conformidade só pode cancelar o exame.
        </p>
        <fieldset v-else>
          <legend class="form-label">A macro já salvou algo neste exame no AGHU? *</legend>
          <div class="flex gap-4">
            <label class="inline-flex items-center gap-2">
              <input v-model="salvouAghu" type="radio" name="nc-bancada-aghu" :value="false" class="focus-ring" /> Não
            </label>
            <label class="inline-flex items-center gap-2">
              <input v-model="salvouAghu" type="radio" name="nc-bancada-aghu" :value="true" class="focus-ring" /> Sim
            </label>
          </div>
          <p v-if="erros.desfecho" class="mt-1 text-sm text-paper-danger-strong">{{ erros.desfecho }}</p>
        </fieldset>
        <Alert v-if="salvouAghu !== null" :variant="salvouAghu ? 'warning' : 'info'">
          <template v-if="salvouAghu">
            <strong>Cancelar exame (nova solicitação).</strong> Depois de a macro salvar, o AGHU não permite rejeitar/devolver: o caso será
            cancelado e a Recepção abre uma nova solicitação, com outro número interno.
          </template>
          <template v-else>
            <strong>Rejeitar e retornar à Recepção (mesma solicitação).</strong> A Recepção cancela o recebimento no AGHU e, quando a amostra
            voltar, regulariza o caso, que retorna à fila da Macroscopia. Como a amostra será nova, os cassetes registrados agora
            são descartados e a próxima macroscopia começa do zero.
          </template>
        </Alert>
      </template>

      <!-- Fluxo do Processamento Técnico: retorno por erro à Macroscopia ou rejeição na etapa -->
      <template v-else-if="etapaEfetiva === 'PROCESSAMENTO'">
        <fieldset>
          <legend class="form-label">Desfecho *</legend>
          <div class="mt-1 space-y-2">
            <label class="flex cursor-pointer items-start gap-2 rounded-md border border-gray-200 bg-gray-50 p-2.5 text-sm">
              <input
                v-model="desfechoProcessamento"
                type="radio"
                name="nc-bancada-desfecho-proc"
                value="RETORNO_MACROSCOPIA"
                class="focus-ring mt-0.5"
              />
              <span>
                <strong class="block text-gray-900">Retorno por erro à Macroscopia</strong>
                <span class="text-xs text-gray-600">
                  Retorna o caso à fila da Macroscopia com selo "Retorno por erro" para ajuste de clivagem ou cassete faltante, preservando o histórico.
                </span>
              </span>
            </label>
            <label class="flex cursor-pointer items-start gap-2 rounded-md border border-gray-200 bg-gray-50 p-2.5 text-sm">
              <input
                v-model="desfechoProcessamento"
                type="radio"
                name="nc-bancada-desfecho-proc"
                value="REJEITAR_EXAME"
                class="focus-ring mt-0.5"
              />
              <span>
                <strong class="block text-gray-900">Rejeitar exame na etapa</strong>
                <span class="text-xs text-gray-600">
                  Registra a não conformidade e retira o caso da fila ativa do Processamento (cancelamento administrativo formal continua restrito à Coordenação).
                </span>
              </span>
            </label>
          </div>
          <p v-if="erros.desfecho" class="mt-1 text-sm text-paper-danger-strong">{{ erros.desfecho }}</p>
        </fieldset>
      </template>

      <!-- Fluxo da IHQ: rejeita/interrompe apenas IH-XXXX/26 sem tocar no HP -->
      <template v-else-if="etapaEfetiva === 'IHQ'">
        <Alert variant="warning" title="Rejeição isolada da IHQ">
          Esta ação rejeita/interrompe apenas o exame <strong>{{ identificadorEfetivo }}</strong> (encerrando rodadas abertas e a etapa de IHQ).
          O caso HP de origem <strong>não</strong> é alterado nem cancelado.
        </Alert>
      </template>

      <Alert v-if="erro" variant="danger">{{ erro }}</Alert>
    </form>

    <template #footer>
      <Button variant="secondary" :disabled="enviando" @click="fechar">Voltar</Button>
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
  if (etapaEfetiva.value === 'IHQ') return 'danger';
  if (etapaEfetiva.value === 'PROCESSAMENTO') {
    return desfechoProcessamento.value === 'REJEITAR_EXAME' ? 'danger' : 'primary';
  }
  return salvouAghu.value ? 'danger' : 'primary';
});

const rotuloBotao = computed(() => {
  if (etapaEfetiva.value === 'IHQ') return 'Rejeitar IHQ';
  if (etapaEfetiva.value === 'PROCESSAMENTO') {
    return desfechoProcessamento.value === 'RETORNO_MACROSCOPIA'
      ? 'Retornar à Macroscopia'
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
    erros.desfecho = salvouAghu.value === null ? 'Informe se a macro já salvou no AGHU.' : undefined;
  } else if (etapaEfetiva.value === 'PROCESSAMENTO') {
    erros.desfecho = desfechoProcessamento.value ? undefined : 'Selecione o desfecho da não conformidade.';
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
