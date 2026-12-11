<template>
  <!-- Folha da ficha com o laudo final validado (registro da etapa Aprovação). -->
  <article class="ficha-trabalho">
    <FichaCabecalho :caso="caso" titulo="Laudo final" :emitida-em="emitidaEm" />

    <section class="bloco">
      <h2>{{ laudo.titulo }}</h2>
      <dl v-if="laudo.campos.length" class="grid grid-cols-2 gap-x-[6mm]">
        <div v-for="campo in laudo.campos" :key="campo.rotulo">
          <dt>{{ campo.rotulo }}</dt>
          <dd>{{ campo.valor }}</dd>
        </div>
      </dl>
    </section>

    <section v-if="laudo.texto" class="bloco texto-laudo">
      <h2>Texto do laudo</h2>
      <p class="whitespace-pre-line text-[10pt]">{{ laudo.texto }}</p>
    </section>

    <section class="bloco">
      <p>
        <span class="rotulo">Validado por:</span> <strong>{{ laudo.responsavel.nome }}</strong>
        em {{ formatarDataHora(laudo.registradoEm) }}
      </p>
    </section>

    <FichaRodape :caso="caso" :emitida-em="emitidaEm" />
  </article>
</template>

<script setup lang="ts">
import FichaCabecalho from './FichaCabecalho.vue';
import FichaRodape from './FichaRodape.vue';
import './ficha.css';
import { formatarDataHora } from '../../helpers/formato';
import type { CasoAp, RegistroEtapa } from '../../types/ap';

/** `laudo`: último registro da etapa APROVACAO do caso (quem monta a ficha garante que existe). */
defineProps<{ caso: CasoAp; laudo: RegistroEtapa; emitidaEm: string }>();
</script>

<style scoped>
/* Um laudo longo pode passar para a folha seguinte. */
.ficha-trabalho .bloco.texto-laudo {
  break-inside: auto;
}
</style>
