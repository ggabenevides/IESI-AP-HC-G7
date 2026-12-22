<template>
  <div>
    <p v-if="registros.length === 0" class="rounded-md border border-dashed border-gray-300 p-6 text-center text-sm text-gray-500">
      {{ vazio }}
    </p>
    <div v-else class="space-y-4">
      <article v-for="(registro, i) in registros" :key="i" class="rounded-lg border border-gray-200 p-4">
        <header class="mb-3 flex flex-wrap items-baseline justify-between gap-2">
          <h3 class="font-bold text-gray-800">{{ registro.titulo }}</h3>
          <p class="text-xs text-gray-500">{{ registro.responsavel.nome }} · {{ formatarDataHora(registro.registradoEm) }}</p>
        </header>
        <dl class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <div v-for="campo in registro.campos" :key="campo.rotulo">
            <dt class="text-xs font-bold uppercase text-gray-500">{{ campo.rotulo }}</dt>
            <dd class="text-sm text-gray-800">{{ campo.valor }}</dd>
          </div>
        </dl>
        <div v-if="registro.texto" class="mt-3">
          <p class="mb-1 text-xs font-bold uppercase text-gray-500">
            {{ registro.etapa === 'MACROSCOPIA' ? 'Laudo macroscópico' : 'Texto registrado' }}
          </p>
          <p class="whitespace-pre-line rounded-md border border-gray-200 bg-gray-50 p-3 text-sm text-gray-800">{{ registro.texto }}</p>
        </div>
      </article>
    </div>
  </div>
</template>

<script setup lang="ts">
import { formatarDataHora } from '../../../helpers/formato';
import type { RegistroEtapa } from '../../../types/ap';

/** Registros de etapas posteriores à recepção. */
defineProps<{ registros: RegistroEtapa[]; vazio: string }>();
</script>
