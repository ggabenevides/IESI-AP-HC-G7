<template>
  <li class="grid gap-3 rounded-md border border-gray-200 bg-white p-3 lg:grid-cols-[5.5rem_11rem_1fr_auto]">
    <div>
      <label :for="`${id}-rotulo`" class="form-label">Cassete</label>
      <input
        :id="`${id}-rotulo`"
        v-model="local.rotulo"
        class="form-control text-center font-bold uppercase tabular-nums"
        maxlength="6"
        autocomplete="off"
        :disabled="!editavel || gravando"
        :aria-describedby="`${id}-ajuda`"
        @change="gravar"
      />
      <span :id="`${id}-ajuda`" class="sr-only">Letra da região; para subdividir, use “+ subdividir”. Edite só para corrigir.</span>
    </div>
    <div>
      <label :for="`${id}-fragmentos`" class="form-label">Fragmentos *</label>
      <SelectBusca
        :id="`${id}-fragmentos`"
        :model-value="fragmentos"
        :opcoes="opcoesFragmentos"
        rotulo="Fragmentos"
        placeholder="Informe"
        :invalid="!fragmentos && marcarPendencias"
        :disabled="!editavel || gravando"
        @update:model-value="alterarFragmentos"
      />
      <!-- “Outros”: mais de 24 fragmentos, informados em número (M16). -->
      <div v-if="outrosAberto" class="mt-2">
        <label :for="`${id}-outros`" class="sr-only">Quantidade de fragmentos acima de {{ FRAGMENTOS_SELETOR }}</label>
        <input
          :id="`${id}-outros`"
          v-model.number="local.outros"
          type="number"
          :min="FRAGMENTOS_SELETOR + 1"
          :max="FRAGMENTOS_MAXIMO"
          class="form-control tabular-nums"
          :placeholder="`${FRAGMENTOS_SELETOR + 1} a ${FRAGMENTOS_MAXIMO}`"
          :aria-invalid="outrosInvalido ? 'true' : undefined"
          :disabled="!editavel || gravando"
          @change="gravarOutros"
        />
        <p v-if="outrosInvalido" class="mt-1 text-xs text-paper-danger-strong">
          Informe de {{ FRAGMENTOS_SELETOR + 1 }} a {{ FRAGMENTOS_MAXIMO }}.
        </p>
      </div>
    </div>
    <div class="space-y-2">
      <!-- M16: a descrição é da amostra; cassetes antigos continuam mostrando a sua. -->
      <p v-if="cassete.descricao" class="text-sm text-gray-600">
        <span class="text-xs font-bold uppercase text-gray-500">Descrição (registro anterior)</span> · {{ cassete.descricao }}
      </p>
      <div class="flex flex-wrap items-center gap-2">
        <!-- Rótulo em linha própria: os selos e o seletor quebram juntos em telas estreitas. -->
        <p class="w-full text-xs text-gray-500"><span class="font-bold uppercase">Colorações especiais</span> · H&amp;E inclusa</p>
        <span
          v-for="codigo in local.coloracoesEspeciais"
          :key="codigo"
          class="inline-flex items-center gap-1 rounded-full bg-paper-primary-soft px-2 py-0.5 text-xs font-bold text-paper-primary-strong"
        >
          {{ nomes[codigo] ?? codigo }}
          <button
            v-if="editavel"
            type="button"
            class="focus-ring rounded-full"
            :aria-label="`Retirar ${nomes[codigo] ?? codigo} do cassete ${cassete.rotulo}`"
            :disabled="gravando"
            @click="retirarColoracao(codigo)"
          >
            <XMarkIcon class="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </span>
        <div v-if="editavel && opcoesColoracao.length" class="w-56">
          <SelectBusca
            :id="`${id}-coloracao`"
            :model-value="null"
            :opcoes="opcoesColoracao"
            rotulo="Acrescentar coloração especial"
            placeholder="Acrescentar coloração"
            :disabled="gravando"
            @update:model-value="acrescentarColoracao"
          />
        </div>
      </div>
    </div>
    <div class="flex items-end gap-1.5">
      <Button
        v-if="editavel"
        variant="secondary"
        size="sm"
        :loading="subdividindo"
        :aria-label="`Subdividir o cassete ${cassete.rotulo}`"
        :title="subdivisaoDica"
        @click="emit('subdividir', cassete)"
      >
        <PlusIcon class="mr-1 h-4 w-4" aria-hidden="true" /> subdividir
      </Button>
      <Button
        v-if="cassete.codigo"
        variant="secondary"
        size="sm"
        :aria-label="`Imprimir etiqueta do cassete ${cassete.rotulo}`"
        title="Imprimir etiqueta do cassete"
        @click="emit('imprimir', cassete)"
      >
        <PrinterIcon class="h-4 w-4" aria-hidden="true" />
      </Button>
      <Button
        v-if="editavel"
        variant="secondary"
        size="sm"
        :loading="removendo"
        :aria-label="`Remover o cassete ${cassete.rotulo}`"
        @click="emit('remover', cassete)"
      >
        <TrashIcon class="h-4 w-4" aria-hidden="true" />
      </Button>
    </div>
  </li>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue';
import { PlusIcon, PrinterIcon, TrashIcon, XMarkIcon } from '@heroicons/vue/24/outline';
import Button from '../../Button.vue';
import SelectBusca from '../../SelectBusca.vue';
import { FRAGMENTOS_MAXIMO, FRAGMENTOS_SELETOR } from '../../../helpers/laudoMacroscopia';
import type { CasseteMacroscopia, ColoracaoEspecial } from '../../../types/ap';

/** Um cassete da clivagem; cada alteração é gravada na hora e a lista volta do servidor. */
const props = defineProps<{
  id: string;
  cassete: CasseteMacroscopia;
  catalogo: ColoracaoEspecial[];
  nomesColoracoes?: Record<string, string>;
  editavel: boolean;
  removendo: boolean;
  subdividindo?: boolean;
  marcarPendencias: boolean;
  /** Grava a alteração; rejeita em erro (a linha volta ao valor do servidor). */
  salvar: (cassete: CasseteMacroscopia) => Promise<void>;
}>();
const emit = defineEmits<{
  (e: 'remover', cassete: CasseteMacroscopia): void;
  (e: 'subdividir', cassete: CasseteMacroscopia): void;
  (e: 'imprimir', cassete: CasseteMacroscopia): void;
}>();

/** Visita de 23/12: “vai abrir 1, 2, 3, 4, 5, até 24 […] ou outros”. “Vários” só aparece em cassete antigo. */
const opcoesFragmentos = computed(() => [
  ...Array.from({ length: FRAGMENTOS_SELETOR }, (_, i) => ({ valor: String(i + 1), rotulo: String(i + 1) })),
  { valor: 'OUTROS', rotulo: `Outros (> ${FRAGMENTOS_SELETOR})` },
  ...(props.cassete.fragmentosVarios ? [{ valor: 'VARIOS', rotulo: 'Vários (registro anterior)' }] : []),
]);

const local = reactive({ rotulo: '', coloracoesEspeciais: [] as string[], outros: null as number | null });
const gravando = ref(false);
const escolheuOutros = ref(false);

function reiniciar(): void {
  local.rotulo = props.cassete.rotulo;
  local.coloracoesEspeciais = [...props.cassete.coloracoesEspeciais];
  const quantidade = props.cassete.quantidadeFragmentos ?? 0;
  local.outros = quantidade > FRAGMENTOS_SELETOR ? quantidade : null;
  escolheuOutros.value = false;
}
watch(() => props.cassete, reiniciar, { immediate: true, deep: true });

const nomes = computed(() => ({
  ...Object.fromEntries(props.catalogo.map((item) => [item.codigo, item.nome])),
  ...(props.nomesColoracoes ?? {}),
}));
const opcoesColoracao = computed(() =>
  props.catalogo.filter((item) => !local.coloracoesEspeciais.includes(item.codigo)).map((item) => ({ valor: item.codigo, rotulo: item.nome })),
);
const fragmentos = computed(() => {
  if (escolheuOutros.value) return 'OUTROS';
  if (props.cassete.fragmentosVarios) return 'VARIOS';
  const quantidade = props.cassete.quantidadeFragmentos;
  if (!quantidade) return null;
  return quantidade > FRAGMENTOS_SELETOR ? 'OUTROS' : String(quantidade);
});
const outrosAberto = computed(() => fragmentos.value === 'OUTROS');
const outrosInvalido = computed(() => {
  const valor = local.outros;
  return typeof valor === 'number' && !Number.isNaN(valor) && (valor <= FRAGMENTOS_SELETOR || valor > FRAGMENTOS_MAXIMO);
});
/** `A` → `A1` e `A2`; com `A1`…, acrescenta o próximo número. */
const subdivisaoDica = computed(() => {
  const partes = /^([A-Z]{1,2})(\d*)$/.exec(props.cassete.rotulo);
  if (!partes) return 'Subdividir a região';
  return partes[2] ? `Acrescentar outra subdivisão de ${partes[1]}` : `Dividir ${partes[1]} em ${partes[1]}1 e ${partes[1]}2`;
});

async function enviar(alteracao: Partial<CasseteMacroscopia>): Promise<void> {
  gravando.value = true;
  try {
    await props.salvar({
      ...props.cassete,
      rotulo: local.rotulo,
      coloracoesEspeciais: [...local.coloracoesEspeciais],
      ...alteracao,
    });
  } catch {
    reiniciar();
  } finally {
    gravando.value = false;
  }
}

function gravar(): void {
  if (local.rotulo.trim().toUpperCase() !== props.cassete.rotulo) void enviar({});
}

function alterarFragmentos(valor: string | number): void {
  if (valor === 'VARIOS') return; // só exibição de cassete antigo
  if (valor === 'OUTROS') {
    escolheuOutros.value = true; // grava quando o número for informado
    return;
  }
  escolheuOutros.value = false;
  void enviar({ fragmentosVarios: false, quantidadeFragmentos: Number(valor) });
}

function gravarOutros(): void {
  const valor = local.outros;
  if (typeof valor !== 'number' || Number.isNaN(valor) || outrosInvalido.value) return;
  if (valor === props.cassete.quantidadeFragmentos) return;
  void enviar({ fragmentosVarios: false, quantidadeFragmentos: valor });
}

function acrescentarColoracao(codigo: string | number): void {
  local.coloracoesEspeciais.push(String(codigo));
  void enviar({});
}

function retirarColoracao(codigo: string): void {
  local.coloracoesEspeciais = local.coloracoesEspeciais.filter((item) => item !== codigo);
  void enviar({});
}
</script>
