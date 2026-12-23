<template>
  <!--
    Etiqueta térmica 50 × 25 mm para cassete (BLOCO) ou lâmina (LAMINA).
    REGRA DE PRIVACIDADE (04-modelo-dados.md §2.3): exibir EXCLUSIVAMENTE identificadores opacos.
    Proibido nome do paciente, prontuário ou qualquer dado pessoal.
  -->
  <div class="etiqueta-material">
    <div class="flex items-baseline justify-between gap-1 leading-none">
      <span class="font-extrabold text-[9pt] tracking-tight tabular-nums">{{ numeroInterno }}</span>
      <span class="flex items-baseline gap-[0.8mm]">
        <span class="text-[6pt] font-extrabold uppercase tracking-wide">{{ tipoRotuloCurto }}</span>
        <span v-if="urgente" class="border border-black px-[0.6mm] text-[5.5pt] font-bold leading-none">URG</span>
      </span>
    </div>

    <Barcode :valor="item.codigo" class="mt-[0.8mm] h-[5.5mm] w-full" />
    <p class="mt-[0.5mm] text-center font-mono text-[5.5pt] font-bold leading-none tabular-nums">{{ item.codigo }}</p>

    <div class="mt-[1.2mm] flex items-baseline justify-between gap-1 border-t border-black/30 pt-[0.8mm] leading-tight">
      <span class="truncate text-[7.5pt] font-extrabold">{{ rotuloFormatado }}</span>
      <span v-if="nomeColoracao" class="shrink-0 text-[6.5pt] font-bold">{{ nomeColoracao }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import Barcode from './Barcode.vue';
import { NOMES_COLORACOES_LAMINA } from '../../constants/ap';
import type { ItemEtiquetaMaterial } from '../../types/ap';

const props = defineProps<{
  numeroInterno: string;
  urgente?: boolean;
  item: ItemEtiquetaMaterial;
  nomesColoracoes?: Record<string, string>;
}>();

const tipoRotuloCurto = computed(() => (props.item.tipoItem === 'BLOCO' ? 'CASSETE' : 'LÂMINA'));

const rotuloFormatado = computed(() =>
  props.item.tipoItem === 'BLOCO' ? `Cassete ${props.item.rotulo}` : `Lâmina ${props.item.rotulo}`,
);

const nomeColoracao = computed(() => {
  if (props.item.tipoItem !== 'LAMINA' || !props.item.coloracao) return '';
  const codigo = props.item.coloracao;
  return props.nomesColoracoes?.[codigo] ?? NOMES_COLORACOES_LAMINA[codigo] ?? (codigo === 'HE' ? 'H&E' : codigo);
});
</script>

<style scoped>
.etiqueta-material {
  width: 50mm;
  height: 25mm;
  padding: 1.4mm 1.6mm;
  overflow: hidden;
  background: #fff;
  color: #000;
  font-family: 'Nunito', ui-sans-serif, system-ui, sans-serif;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
}
</style>
