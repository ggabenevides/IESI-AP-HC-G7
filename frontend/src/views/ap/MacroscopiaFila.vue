<template>
  <FilaSetor
    v-model:situacao="store.situacao"
    prefixo="macro"
    no-setor="a Macroscopia"
    descricao="Casos encaminhados pela Recepção para a bancada de Macroscopia. Na leitura do código, indique as amostras sob sua responsabilidade."
    placeholder="Etiqueta AGHU, nº interno (ex.: HP-0001/26) ou código do item"
    rota-bancada="/macroscopia"
    :itens="store.fila"
    :carregando="store.carregando"
    :carregar="store.carregarFila"
    :registrar-chegada="store.registrarChegada"
    :ao-ler="(codigo) => (lido = codigo)"
  />
  <ReceberAmostrasModal
    :show="lido !== null"
    :codigo="lido ?? ''"
    :consultar="store.consultarRecebimento"
    :receber-amostras="store.receberAmostras"
    @close="lido = null"
    @abrir="abrir"
    @recebido="aposRecebimento"
  />
</template>

<script setup lang="ts">
import { ref } from 'vue';
import { useRouter } from 'vue-router';
import { useToast } from 'vue-toastification';
import FilaSetor from '../../components/ap/fila/FilaSetor.vue';
import ReceberAmostrasModal from '../../components/ap/macroscopia/ReceberAmostrasModal.vue';
import { useMacroscopiaStore } from '../../stores/macroscopia';
import type { ConsultaRecebimento } from '../../types/ap';

const store = useMacroscopiaStore();
const router = useRouter();
const toast = useToast();
/** Código lido; aberto, mostra a escolha das amostras (M18). */
const lido = ref<string | null>(null);

async function abrir(numeroInterno: string): Promise<void> {
  lido.value = null;
  await router.push(`/macroscopia/${numeroInterno}`);
}

async function aposRecebimento(resultado: ConsultaRecebimento): Promise<void> {
  const minhas = resultado.amostras.filter((item) => item.minha).length;
  toast.success(resultado.modo === 'INTEIRO'
    ? `Caso ${resultado.numeroInterno} assumido na bancada.`
    : `${minhas} ${minhas === 1 ? 'amostra recebida' : 'amostras recebidas'} no caso ${resultado.numeroInterno} (${resultado.recebidas} de ${resultado.total}).`);
  await abrir(resultado.numeroInterno);
}
</script>
