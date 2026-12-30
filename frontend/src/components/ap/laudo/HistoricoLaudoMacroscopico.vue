<template>
  <section aria-label="Versões do laudo macroscópico">
    <div class="flex flex-wrap items-center gap-3">
      <h4 class="text-sm font-bold text-gray-700">Versões do laudo ({{ versoes.length }})</h4>
      <!-- M17: as versões de cada amostra, para conferir só o texto que mudou. -->
      <div v-if="amostras.length" class="ml-auto w-72">
        <SelectBusca
          id="historico-laudo-amostra"
          :model-value="filtro"
          :opcoes="[{ valor: '', rotulo: 'Texto do caso (todas as amostras)' }, ...amostras.map((a) => ({ valor: a.codigoAmostra, rotulo: rotuloAmostra(a) }))]"
          rotulo="Ver versões de"
          @update:model-value="filtro = String($event); aberta = null"
        />
      </div>
    </div>
    <ol class="mt-2 space-y-2">
      <li v-for="item in lista" :key="item.id" class="rounded-md border border-gray-200 p-3">
        <div class="flex flex-wrap items-center gap-2 text-sm">
          <span class="font-bold text-gray-800">
            <template v-if="item.amostra">{{ rotuloAmostra(item.amostra) }} · versão {{ item.amostra.versao }}</template>
            <template v-else>Versão {{ item.versao }}</template>
          </span>
          <Badge :variant="item.status === 'CONCLUIDO' ? 'success' : 'default'" size="sm">
            {{ item.status === 'CONCLUIDO' ? 'Vigente' : 'Substituída' }}
          </Badge>
          <span class="text-gray-500">{{ item.autor.nome }} · {{ formatarDataHora(item.registradoEm) }}</span>
          <button v-if="item.textoAnterior !== null" type="button" class="focus-ring ml-auto text-sm font-bold text-paper-primary-strong underline"
                  :aria-expanded="aberta === item.id" @click="aberta = aberta === item.id ? null : item.id">
            {{ aberta === item.id ? 'Ocultar diferenças' : 'Ver diferenças' }}
          </button>
        </div>
        <p v-if="item.motivoCorrecao" class="mt-1 text-sm text-gray-700"><strong>Motivo:</strong> {{ item.motivoCorrecao }}</p>
        <div v-if="aberta === item.id && item.textoAnterior !== null" class="mt-2 rounded-md border border-gray-200 bg-gray-50 p-2 font-mono text-xs">
          <p class="mb-1 font-sans text-gray-500">Em relação à versão {{ item.versaoAnterior }}:</p>
          <p v-for="(linha, indice) in diffLinhas(item.textoAnterior, item.textoAtual)" :key="indice"
             :class="CLASSES[linha.tipo]" class="whitespace-pre-wrap px-1">
            <span aria-hidden="true">{{ SINAIS[linha.tipo] }}</span>
            <span class="sr-only">{{ ROTULOS[linha.tipo] }}</span>{{ linha.texto || ' ' }}
          </p>
        </div>
      </li>
    </ol>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue';
import Badge from '../../Badge.vue';
import SelectBusca from '../../SelectBusca.vue';
import { ordemAmostra, rotuloAmostra } from '../../../helpers/laudoMacroscopia';
import { diffLinhas, type LinhaDiff } from '../../../helpers/diffLinhas';
import { formatarDataHora } from '../../../helpers/formato';
import type { LaudoMacroscopicoVersao, TextoLaudoAmostra } from '../../../types/ap';

/** Histórico imutável das versões, da vigente para a 1, com a diferença em relação à anterior. */
const props = defineProps<{ versoes: LaudoMacroscopicoVersao[] }>();

const aberta = ref<number | null>(null);
/** Código da amostra cujas versões são listadas; vazio, as versões do texto do caso. */
const filtro = ref('');
const ordenadas = computed(() => [...props.versoes].sort((a, b) => b.versao - a.versao));
const anterior = (item: LaudoMacroscopicoVersao) => props.versoes.find((v) => v.id === item.versaoAnteriorId);

const amostras = computed<TextoLaudoAmostra[]>(() => {
  const mais = ordenadas.value.find((item) => item.textosAmostras?.length);
  return [...(mais?.textosAmostras ?? [])].sort(ordemAmostra);
});

type ItemHistorico = LaudoMacroscopicoVersao & {
  amostra: TextoLaudoAmostra | null;
  textoAtual: string;
  textoAnterior: string | null;
  versaoAnterior: number | null;
};

const lista = computed<ItemHistorico[]>(() => {
  if (!filtro.value) {
    return ordenadas.value.map((item) => {
      const previa = anterior(item);
      return { ...item, amostra: null, textoAtual: item.texto, textoAnterior: previa?.texto ?? null, versaoAnterior: previa?.versao ?? null };
    });
  }
  // Uma entrada por versão da amostra: a versão do caso em que o texto dela mudou.
  const itens: ItemHistorico[] = [];
  for (const item of ordenadas.value) {
    const atual = item.textosAmostras?.find((t) => t.codigoAmostra === filtro.value);
    if (!atual) continue;
    const previa = anterior(item)?.textosAmostras?.find((t) => t.codigoAmostra === filtro.value) ?? null;
    if (previa && previa.versao === atual.versao) continue;
    // A mais recente da amostra é a vigente dela, mesmo que a versão do caso já tenha sido substituída.
    itens.push({ ...item, status: itens.length ? 'SUBSTITUIDO' : 'CONCLUIDO', amostra: atual, textoAtual: atual.texto, textoAnterior: previa?.texto ?? null, versaoAnterior: previa?.versao ?? null });
  }
  return itens;
});

const CLASSES: Record<LinhaDiff['tipo'], string> = {
  igual: 'text-gray-700',
  removida: 'bg-paper-danger-soft text-paper-danger-strong line-through',
  adicionada: 'bg-paper-success-soft text-paper-success-strong',
};
const SINAIS: Record<LinhaDiff['tipo'], string> = { igual: '  ', removida: '− ', adicionada: '+ ' };
const ROTULOS: Record<LinhaDiff['tipo'], string> = { igual: '', removida: 'Removido: ', adicionada: 'Incluído: ' };
</script>
