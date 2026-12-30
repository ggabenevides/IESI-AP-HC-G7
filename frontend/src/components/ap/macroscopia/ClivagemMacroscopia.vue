<template>
  <component :is="embutido ? 'div' : Card">
    <div v-if="!embutido" class="mb-2 flex flex-wrap items-center gap-3">
      <!-- Totais na linha de base do título, à direita dele (mesmo padrão da bancada do Processamento). -->
      <div class="flex flex-wrap items-baseline gap-x-3">
        <h3 class="text-lg font-bold text-gray-800">Clivagem em cassetes *</h3>
        <span class="text-sm text-gray-500" aria-live="polite">{{ cassetes.length ? totaisDaBancada : 'Nenhum cassete registrado' }}</span>
      </div>
      <div v-if="cassetesComCodigo.length > 0" class="ml-auto flex flex-wrap items-center gap-2">
        <Button
          size="sm"
          variant="secondary"
          @click="emit('imprimir-todos')"
        >
          <PrinterIcon class="mr-1.5 h-4 w-4" aria-hidden="true" /> Imprimir tudo
        </Button>
      </div>
    </div>
    <p v-if="!embutido" class="text-sm text-gray-500">{{ AJUDA }}</p>

    <section v-for="(amostra, indice) in amostras" :key="amostra.codigoAmostra"
             :class="embutido ? '' : 'mt-4 rounded-md border border-gray-200 bg-gray-50 p-3'"
             :aria-labelledby="`clivagem-amostra-${amostra.codigoAmostra.replace(/[^A-Za-z0-9]/g, '-')}-${indice}`">
      <div class="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h4 :id="`clivagem-amostra-${amostra.codigoAmostra.replace(/[^A-Za-z0-9]/g, '-')}-${indice}`"
            :class="embutido ? 'form-label mb-0' : 'font-bold text-gray-800'">
          {{ embutido ? 'Clivagem em cassetes *' : rotuloAmostra(amostra) }}
        </h4>
        <span v-if="embutido && daAmostra(amostra).length" class="text-xs text-gray-500">{{ totaisClivagem(daAmostra(amostra)) }}</span>
        <Button v-if="editavel" size="sm" variant="secondary" class="ml-auto self-center" :loading="ocupado === amostra.codigoAmostra"
                @click="adicionar(amostra)">
          <PlusIcon class="mr-1 h-4 w-4" aria-hidden="true" /> Novo cassete
        </Button>
      </div>
      <p v-if="embutido" class="text-xs text-gray-500">{{ AJUDA }}</p>
      <!-- M16: a descrição é da amostra; aparece aqui para conferência (visita de 23/12, 0:59:20). -->
      <p v-else-if="descricoes?.[amostra.codigoAmostra]?.trim()" class="mt-1 line-clamp-2 text-sm text-gray-600">
        {{ descricoes[amostra.codigoAmostra] }}
      </p>

      <ul v-if="daAmostra(amostra).length" class="mt-3 space-y-2">
        <CasseteLinha
          v-for="cassete in daAmostra(amostra)"
          :id="`cassete-${cassete.codigo.replace(/[^A-Za-z0-9]/g, '-')}`"
          :key="cassete.codigo"
          :cassete="cassete"
          :catalogo="catalogo"
          :nomes-coloracoes="nomesEfetivos"
          :editavel="editavel"
          :removendo="ocupado === cassete.codigo"
          :subdividindo="ocupado === `subdividir:${cassete.codigo}`"
          :marcar-pendencias="marcarPendencias"
          :salvar="salvar"
          @remover="remover"
          @subdividir="subdividir"
          @imprimir="(c) => emit('imprimir', c)"
        />
      </ul>
      <div v-else class="mt-3 max-w-md">
        <label :for="`clivagem-justificativa-${amostra.codigoAmostra.replace(/[^A-Za-z0-9]/g, '-')}`" class="form-label">Sem cassete: justificativa</label>
        <SelectBusca
          :id="`clivagem-justificativa-${amostra.codigoAmostra.replace(/[^A-Za-z0-9]/g, '-')}`"
          :model-value="justificativas[amostra.codigoAmostra] ?? ''"
          :opcoes="opcoesJustificativa"
          rotulo="Justificativa da amostra sem cassete"
          :invalid="!!erros[amostra.codigoAmostra]"
          :disabled="!editavel"
          @update:model-value="(valor) => emit('justificar', amostra.codigoAmostra, (valor || null) as JustificativaSemCassete | null)"
        />
      </div>
      <p v-if="erros[amostra.codigoAmostra]" class="mt-1 text-sm text-paper-danger-strong">{{ erros[amostra.codigoAmostra] }}</p>
    </section>
  </component>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue';
import { useToast } from 'vue-toastification';
import { PlusIcon, PrinterIcon } from '@heroicons/vue/24/outline';
import Button from '../../Button.vue';
import Card from '../../Card.vue';
import SelectBusca from '../../SelectBusca.vue';
import CasseteLinha from './CasseteLinha.vue';
import { rotuloAmostra, totaisClivagem } from '../../../helpers/laudoMacroscopia';
import { mensagemDeErro } from '../../../services/ap';
import { useMacroscopiaStore } from '../../../stores/macroscopia';
import type { AmostraMacroscopia, CasseteMacroscopia, ColoracaoEspecial, JustificativaSemCassete } from '../../../types/ap';

/** Seção “Clivagem” da bancada: cassetes por amostra, gravados na hora (fora do rascunho). */
const props = defineProps<{
  numeroInterno: string;
  amostras: AmostraMacroscopia[];
  cassetes: CasseteMacroscopia[];
  catalogo: ColoracaoEspecial[];
  nomesColoracoes?: Record<string, string>;
  justificativasDisponiveis: { codigo: JustificativaSemCassete; rotulo: string }[];
  /** Justificativas do formulário (vão no rascunho, com a descrição de cada amostra). */
  justificativas: Record<string, JustificativaSemCassete | null>;
  erros: Record<string, string>;
  editavel: boolean;
  marcarPendencias: boolean;
  /** Dentro do bloco da amostra (M16): sem cartão, título nem totais do caso. */
  embutido?: boolean;
  /** Descrição de cada amostra, exibida para conferência na clivagem do caso inteiro. */
  descricoes?: Record<string, string>;
}>();

const AJUDA = 'A letra é a região da amostra, em sequência no caso. Para cortar mais cassetes da mesma região, use “+ subdividir”.';
const emit = defineEmits<{
  (e: 'justificar', codigoAmostra: string, justificativa: JustificativaSemCassete | null): void;
  (e: 'imprimir', cassete: CasseteMacroscopia): void;
  (e: 'imprimir-todos'): void;
}>();

const cassetesComCodigo = computed(() => props.cassetes.filter((c) => Boolean(c.codigo)));

const store = useMacroscopiaStore();
const toast = useToast();
/** Ação em andamento: código da amostra, do cassete ou `atalho`. */
const ocupado = ref<string | null>(null);

const nomesEfetivos = computed(() => ({
  ...(props.nomesColoracoes ?? {}),
  ...Object.fromEntries(props.catalogo.map((item) => [item.codigo, item.nome])),
}));

/** Totais na bancada: `2 cassete(s) · 5 fragmento(s)`; com “Vários”, `5 fragmento(s) + vários` (nunca inventa número). */
const totaisDaBancada = computed(() => {
  const contados = props.cassetes.filter((c) => !c.fragmentosVarios).reduce((soma, c) => soma + (c.quantidadeFragmentos ?? 0), 0);
  const varios = props.cassetes.some((c) => c.fragmentosVarios);
  const fragmentos = varios ? (contados ? `${contados} fragmento(s) + vários` : 'vários fragmentos') : `${contados} fragmento(s)`;
  return `${props.cassetes.length} cassete(s) · ${fragmentos}`;
});

const opcoesJustificativa = computed(() => [
  { valor: '', rotulo: 'Sem justificativa' },
  ...props.justificativasDisponiveis.map((item) => ({ valor: item.codigo, rotulo: item.rotulo })),
]);

const daAmostra = (amostra: AmostraMacroscopia): CasseteMacroscopia[] =>
  props.cassetes.filter((item) => item.codigoAmostra === amostra.codigoAmostra);

async function executar(chave: string, acao: () => Promise<unknown>): Promise<void> {
  ocupado.value = chave;
  try {
    await acao();
  } catch (erro) {
    toast.error(mensagemDeErro(erro, 'Não foi possível alterar a clivagem.'));
    throw erro;
  } finally {
    ocupado.value = null;
  }
}

function adicionar(amostra: AmostraMacroscopia): void {
  executar(amostra.codigoAmostra, () =>
    store.criarCassete({ numeroInterno: props.numeroInterno, codigoAmostra: amostra.codigoAmostra }),
  ).catch(() => undefined);
}

function subdividir(cassete: CasseteMacroscopia): void {
  executar(`subdividir:${cassete.codigo}`, () => store.subdividirCassete(props.numeroInterno, cassete.codigo)).catch(() => undefined);
}

function remover(cassete: CasseteMacroscopia): void {
  executar(cassete.codigo, () => store.removerCassete(props.numeroInterno, cassete.codigo)).catch(() => undefined);
}

/** Usada pela linha; rejeita em erro para a linha voltar ao valor gravado. */
async function salvar(cassete: CasseteMacroscopia): Promise<void> {
  await executar(cassete.codigo, () =>
    store.alterarCassete({
      numeroInterno: props.numeroInterno,
      codigo: cassete.codigo,
      rotulo: cassete.rotulo,
      quantidadeFragmentos: cassete.quantidadeFragmentos,
      fragmentosVarios: cassete.fragmentosVarios,
      descricao: cassete.descricao,
      coloracoesEspeciais: cassete.coloracoesEspeciais,
    }),
  );
}
</script>
