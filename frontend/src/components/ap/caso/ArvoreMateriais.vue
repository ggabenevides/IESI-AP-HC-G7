<template>
  <ul :class="nivel > 0 ? 'ml-6 border-l border-gray-200 pl-4' : ''" class="space-y-2">
    <li v-for="item in itens" :key="item.codigo">
      <div
        :id="`material-${item.codigo}`"
        :class="item.codigo === destaque ? 'border-paper-warning bg-paper-warning-soft ring-2 ring-paper-warning' : 'border-gray-200 bg-white'"
        class="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-md border px-3 py-2 text-sm"
      >
        <component :is="icones[item.tipoItem]" class="h-5 w-5 shrink-0 text-gray-500" aria-hidden="true" />
        <span class="font-bold tabular-nums text-gray-900">{{ item.codigo }}</span>
        <span class="text-gray-700">{{ item.tipoItem === 'BLOCO' ? `Cassete ${item.rotulo}` : item.tipoItem === 'LAMINA' ? `Lâmina ${item.rotulo}` : item.rotulo }}</span>
        <span v-if="item.tipoItem === 'LAMINA' && item.coloracao" class="text-xs text-gray-600">{{ nomeLamina(item.coloracao) }}</span>
        <span v-if="item.tipoItem === 'BLOCO' && textoFragmentos(item)" class="text-xs text-gray-600">{{ textoFragmentos(item) }}</span>
        <span v-if="item.coloracoesEspeciais?.length" class="text-xs text-gray-600">{{ item.coloracoesEspeciais.map(nomeEspecial).join(', ') }}</span>
        <span v-if="item.tipoItem === 'BLOCO' && item.descricao" class="basis-full text-xs text-gray-500">{{ item.descricao }}</span>
        <Badge v-if="item.origem !== 'ROTINA'" variant="info" size="sm">{{ ORIGENS_ITEM[item.origem] }}</Badge>
        <span class="ml-auto flex items-center gap-2 text-xs text-gray-500">
          <span>{{ formatarDataHora(item.criadoEm) }} · {{ item.criadoPor.nome }}</span>
          <button
            v-if="permitirImpressao && (item.tipoItem === 'BLOCO' || item.tipoItem === 'LAMINA')"
            type="button"
            class="focus-ring rounded p-1 text-gray-500 transition hover:bg-gray-100 hover:text-paper-primary-strong"
            :aria-label="`Imprimir etiqueta de ${item.tipoItem === 'BLOCO' ? `Cassete ${item.rotulo}` : `Lâmina ${item.rotulo}`}`"
            title="Imprimir etiqueta"
            @click="emit('imprimir', item)"
          >
            <PrinterIcon class="h-4 w-4" aria-hidden="true" />
          </button>
        </span>
        <span v-if="item.codigo === destaque" class="sr-only">(item lido)</span>
      </div>
      <ArvoreMateriais
        v-if="item.filhos.length"
        :itens="item.filhos"
        :nivel="nivel + 1"
        :destaque="destaque"
        :nomes-coloracoes="nomesColoracoes"
        :permitir-impressao="permitirImpressao"
        @imprimir="emit('imprimir', $event)"
      />
    </li>
  </ul>
</template>

<script setup lang="ts">
import type { Component } from 'vue';
import { BeakerIcon, CubeIcon, PrinterIcon, RectangleStackIcon, Squares2X2Icon, StopIcon } from '@heroicons/vue/24/outline';
import Badge from '../../Badge.vue';
import { NOMES_COLORACOES, NOMES_COLORACOES_LAMINA } from '../../../constants/ap';
import { formatarDataHora } from '../../../helpers/formato';
import { textoFragmentos } from '../../../helpers/laudoMacroscopia';
import type { ItemMaterial, OrigemItemMaterial, TipoItemMaterial } from '../../../types/ap';

/** Árvore recursiva amostra → bloco/cell-block → lâmina; o cassete (BLOCO) mostra fragmentos e colorações. */
const props = withDefaults(
  defineProps<{
    itens: ItemMaterial[];
    nivel?: number;
    destaque?: string;
    nomesColoracoes?: Record<string, string>;
    permitirImpressao?: boolean;
  }>(),
  { nivel: 0, destaque: undefined, nomesColoracoes: undefined, permitirImpressao: false },
);

const emit = defineEmits<{ (e: 'imprimir', item: ItemMaterial): void }>();

const nomeLamina = (codigo: string): string =>
  props.nomesColoracoes?.[codigo] ?? NOMES_COLORACOES_LAMINA[codigo] ?? codigo;

const nomeEspecial = (codigo: string): string =>
  props.nomesColoracoes?.[codigo] ?? NOMES_COLORACOES[codigo] ?? codigo;

const icones: Record<TipoItemMaterial, Component> = {
  AMOSTRA: BeakerIcon,
  FRAGMENTO: Squares2X2Icon,
  BLOCO: CubeIcon,
  CELL_BLOCK: StopIcon,
  LAMINA: RectangleStackIcon,
};

const ORIGENS_ITEM: Record<OrigemItemMaterial, string> = {
  ROTINA: 'Rotina',
  COMPLEMENTAR: 'Solicitação complementar',
  EXTERNA: 'Externa',
  CONGELACAO: 'Congelação',
};
</script>
