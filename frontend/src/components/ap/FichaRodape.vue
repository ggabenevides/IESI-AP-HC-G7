<template>
  <!-- Rodapé comum às folhas da ficha. -->
  <footer class="mt-[4mm] flex justify-between border-t border-black pt-[1.5mm] text-[7.5pt]">
    <span>Caso {{ caso.numeroInterno }} · Solicitação AGHU {{ caso.solicitacao.codigoSolicitacao }}</span>
    <span>Emitida em {{ formatarDataHora(emitidaEm) }}</span>
  </footer>
</template>

<script setup lang="ts">
import { formatarDataHora } from '../../helpers/formato';
import type { CasoAp } from '../../types/ap';

defineProps<{ caso: CasoAp; emitidaEm: string }>();
</script>
