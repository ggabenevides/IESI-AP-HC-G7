<template>
  <!-- Folha da ficha com o histórico imutável do caso, do mais antigo ao mais recente. -->
  <article class="ficha-trabalho">
    <FichaCabecalho :caso="caso" titulo="Histórico de movimentação das amostras" :emitida-em="emitidaEm" />

    <section class="bloco historico">
      <h2>Movimentações ({{ eventos.length }})</h2>
      <p v-if="eventos.length === 0">Nenhuma movimentação registrada.</p>
      <table v-else class="w-full border-collapse text-[8.5pt]">
        <thead>
          <tr>
            <th class="w-[17%]">Data/hora</th>
            <th class="w-[18%]">Setor</th>
            <th class="w-[43%]">Evento</th>
            <th class="w-[22%]">Responsável</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="evento in eventos" :key="evento.id">
            <td class="tabular-nums">{{ formatarDataHora(evento.ocorridoEm) }}</td>
            <td>{{ evento.setor }}</td>
            <td>
              <p class="font-bold">{{ evento.titulo }}</p>
              <p v-if="evento.descricao" class="whitespace-pre-line">{{ evento.descricao }}</p>
            </td>
            <td>{{ evento.usuario.nome }}</td>
          </tr>
        </tbody>
      </table>
    </section>

    <FichaRodape :caso="caso" :emitida-em="emitidaEm" />
  </article>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import FichaCabecalho from './FichaCabecalho.vue';
import FichaRodape from './FichaRodape.vue';
import './ficha.css';
import { formatarDataHora } from '../../helpers/formato';
import type { CasoAp } from '../../types/ap';

const props = defineProps<{ caso: CasoAp; emitidaEm: string }>();

/** Ordem cronológica crescente (a aba "Histórico" mostra o inverso); desempate pelo id. */
const eventos = computed(() =>
  [...props.caso.historico].sort((a, b) => a.ocorridoEm.localeCompare(b.ocorridoEm) || a.id - b.id),
);
</script>

<style scoped>
/* A tabela pode ocupar várias folhas: o bloco quebra, a linha não. */
.ficha-trabalho .bloco.historico {
  break-inside: auto;
}
.historico thead {
  display: table-header-group;
}
.historico tr {
  break-inside: avoid;
}
.ficha-trabalho .bloco.historico td {
  height: auto;
  vertical-align: top;
}
</style>
