<template>
  <Modal :show="show" size="xl" :close-on-backdrop="false" @close="fechar">
    <template #header>
      Corrigir laudo macroscópico ·
      <template v-if="amostra">{{ rotuloAmostra(amostra) }} · versão {{ versaoAtual }}</template>
      <template v-else>versão {{ versaoAtual }}</template>
    </template>

    <form id="form-correcao-laudo" class="space-y-4" novalidate @submit.prevent="enviar">
      <!-- M17: a correção é de uma amostra; as outras ficam como estão. -->
      <div v-if="textos.length">
        <label for="correcao-laudo-amostra" class="form-label">Amostra *</label>
        <SelectBusca
          id="correcao-laudo-amostra"
          :model-value="codigoAmostra"
          :opcoes="textos.map((item) => ({ valor: item.codigoAmostra, rotulo: `${rotuloAmostra(item)} · versão ${item.versao}` }))"
          rotulo="Amostra cujo texto será corrigido"
          :disabled="enviando"
          @update:model-value="escolherAmostra(String($event))"
        />
      </div>
      <Alert v-else variant="info">Laudo no formato anterior (texto único do caso): a correção vale para o texto inteiro.</Alert>
      <div>
        <label for="correcao-laudo-texto" class="form-label">{{ amostra ? `Texto da ${rotuloAmostra(amostra).toLowerCase()}` : 'Texto do laudo' }} *</label>
        <textarea id="correcao-laudo-texto" v-model="texto" rows="12" class="form-control text-sm" maxlength="50000"
                  :aria-invalid="erros.texto ? 'true' : undefined" />
        <p v-if="erros.texto" class="mt-1 text-sm text-paper-danger-strong">{{ erros.texto }}</p>
      </div>
      <div>
        <label for="correcao-laudo-motivo" class="form-label">Motivo da correção *</label>
        <input id="correcao-laudo-motivo" v-model="motivo" type="text" class="form-control" maxlength="2000"
               :aria-invalid="erros.motivo ? 'true' : undefined" />
        <p v-if="erros.motivo" class="mt-1 text-sm text-paper-danger-strong">{{ erros.motivo }}</p>
      </div>
      <Alert variant="info">
        A versão {{ versaoAtual }} fica guardada como substituída e continua visível no histórico de versões do laudo.
      </Alert>
      <Alert v-if="erro" variant="danger">{{ erro }}</Alert>
    </form>

    <template #footer>
      <Button variant="secondary" :disabled="enviando" @click="fechar">Voltar</Button>
      <Button type="submit" form="form-correcao-laudo" :loading="enviando">Gravar versão {{ versaoAtual + 1 }}</Button>
    </template>
  </Modal>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue';
import Alert from '../../Alert.vue';
import Button from '../../Button.vue';
import Modal from '../../Modal.vue';
import SelectBusca from '../../SelectBusca.vue';
import { ordemAmostra, rotuloAmostra } from '../../../helpers/laudoMacroscopia';
import { mensagemDeErro } from '../../../services/ap';
import type { CorrecaoLaudoInput, LaudoMacroscopicoVersao } from '../../../types/ap';

/**
 * Correção do texto (técnico, residente ou staff, 04/12): nova versão com motivo.
 * M17: com textos por amostra, corrige uma amostra; no formato anterior, o texto do caso.
 */
const props = defineProps<{
  show: boolean;
  numeroInterno: string;
  vigente: LaudoMacroscopicoVersao;
  corrigir: (input: CorrecaoLaudoInput) => Promise<void>;
  /** Amostra aberta ao mostrar o modal (botão “Corrigir” de uma amostra). */
  amostraInicial?: string | null;
}>();
const emit = defineEmits<{ (e: 'close'): void; (e: 'corrigido', codigoAmostra: string | null): void }>();

const texto = ref('');
const motivo = ref('');
const enviando = ref(false);
const erro = ref<string | null>(null);
const erros = reactive<{ texto?: string; motivo?: string }>({});
const codigoAmostra = ref<string | null>(null);

const textos = computed(() => [...(props.vigente.textosAmostras ?? [])].sort(ordemAmostra));
const amostra = computed(() => textos.value.find((item) => item.codigoAmostra === codigoAmostra.value) ?? null);
const versaoAtual = computed(() => amostra.value?.versao ?? props.vigente.versao);
const textoVigente = computed(() => amostra.value?.texto ?? props.vigente.texto);

function escolherAmostra(codigo: string): void {
  codigoAmostra.value = codigo;
  texto.value = textoVigente.value;
  erros.texto = undefined;
}

watch(() => props.show, (aberto) => {
  if (!aberto) return;
  codigoAmostra.value = textos.value.find((item) => item.codigoAmostra === props.amostraInicial)?.codigoAmostra
    ?? textos.value[0]?.codigoAmostra ?? null;
  texto.value = textoVigente.value;
  motivo.value = '';
  erro.value = null;
  Object.assign(erros, { texto: undefined, motivo: undefined });
}, { immediate: true });

function fechar(): void {
  if (!enviando.value) emit('close');
}

async function enviar(): Promise<void> {
  erros.texto = !texto.value.trim()
    ? 'O texto do laudo não pode ficar vazio.'
    : texto.value.trim() === textoVigente.value.trim() ? 'O texto é igual ao da versão vigente.' : undefined;
  erros.motivo = motivo.value.trim() ? undefined : 'Informe o motivo da correção.';
  if (erros.texto || erros.motivo) return;
  enviando.value = true;
  erro.value = null;
  try {
    await props.corrigir({
      numeroInterno: props.numeroInterno, texto: texto.value, motivo: motivo.value, versaoVigente: versaoAtual.value,
      codigoAmostra: amostra.value?.codigoAmostra ?? null,
    });
    emit('corrigido', amostra.value?.codigoAmostra ?? null);
  } catch (falha) {
    erro.value = mensagemDeErro(falha);
  } finally {
    enviando.value = false;
  }
}
</script>
