<template>
  <!-- Cabeçalho institucional das folhas complementares da ficha (histórico e laudo). -->
  <header class="flex items-start justify-between border-b-2 border-black pb-[3mm]">
    <div>
      <p class="text-[8pt] uppercase tracking-wide">Hospital das Clínicas da UFPE · Serviço de Anatomia Patológica</p>
      <h1 class="text-[15pt] font-extrabold leading-tight">{{ titulo }}</h1>
      <p class="text-[10pt]">
        <strong>{{ caso.numeroInterno }}</strong> · {{ TIPOS_EXAME[caso.tipoExame].nome }} ({{ caso.tipoExame }})
      </p>
    </div>
    <p class="text-right text-[8pt] leading-snug">Emitida em<br /><strong>{{ formatarDataHora(emitidaEm) }}</strong></p>
  </header>
</template>

<script setup lang="ts">
import { TIPOS_EXAME } from '../../constants/ap';
import { formatarDataHora } from '../../helpers/formato';
import type { CasoAp } from '../../types/ap';

defineProps<{ caso: CasoAp; titulo: string; emitidaEm: string }>();
</script>
