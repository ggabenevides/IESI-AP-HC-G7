<template>
  <div class="space-y-4">
    <router-link to="/processamento" class="focus-ring inline-flex items-center gap-1 rounded text-sm text-paper-primary-strong hover:underline">
      <ArrowLeftIcon class="h-4 w-4" aria-hidden="true" /> Fila do Processamento
    </router-link>

    <LoadingIndicator v-if="carregando && !bancada" />
    <Alert v-else-if="erroCarga" variant="danger" title="Não foi possível abrir o caso">{{ erroCarga }}</Alert>

    <template v-else-if="bancada">
      <CabecalhoBancada :caso="bancada.caso">
        <template #acoes>
          <Button v-if="bancada.ocorrencia && !concluido" variant="danger-outline" size="sm" @click="ncAberta = true">
            Rejeitar exame
          </Button>
        </template>
        <template #rodape>
          <dl v-if="bancada.macroscopia" class="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <dt class="form-label">Material</dt>
              <dd>{{ bancada.macroscopia.tipoMaterial || 'Não informado' }}</dd>
            </div>
            <div>
              <dt class="form-label">Rota sugerida</dt>
              <dd class="font-bold">{{ rotaMacro }}</dd>
            </div>
            <div>
              <dt class="form-label">Sobra em fixador</dt>
              <dd>{{ bancada.macroscopia.sobraEmFixador === null ? 'Não informado' : (bancada.macroscopia.sobraEmFixador ? 'Sim' : 'Não') }}</dd>
            </div>
            <div>
              <dt class="form-label">Macroscopia</dt>
              <dd>{{ bancada.macroscopia.responsavel.nome }} · {{ formatarDataHora(bancada.macroscopia.registradoEm) }}</dd>
            </div>
          </dl>
          <p v-else class="text-xs text-gray-500">Sem registro de macroscopia concluído para este caso.</p>
        </template>
      </CabecalhoBancada>

      <NaoConformidadeBancada
        :show="ncAberta"
        etapa="PROCESSAMENTO"
        :identificador="bancada.caso.numeroInterno"
        :registrar="store.registrarNaoConformidade"
        @close="ncAberta = false"
        @registrada="aposNaoConformidade"
      />

      <Alert v-if="bancada.ocorrencia?.status === 'PENDENTE'" variant="info" title="Caso aguardando chegada na bancada">
        <p>Assuma o caso para gerar as lâminas.</p>
        <Button size="sm" class="mt-2" :loading="assumindo" @click="assumir">Assumir na bancada</Button>
      </Alert>

      <Alert v-if="concluido && bancada.ultimaConclusao" variant="success" title="Processamento concluído">
        {{ bancada.ultimaConclusao.responsavelFim?.nome }} · {{ formatarDataHora(bancada.ultimaConclusao.concluidaEm) }}.
        Encaminhado à {{ ETAPAS[bancada.caso.etapaAtual ?? 'MICROSCOPIA'] ?? 'Microscopia' }}.
      </Alert>

      <!-- Rota efetiva e observações técnicas -->
      <Card v-if="bancada.editavel || concluido">
        <div v-if="bancada.editavel" class="grid gap-4 md:grid-cols-[17rem_1fr] md:items-start">
          <fieldset>
            <legend class="form-label">Rota de processamento *</legend>
            <div class="mt-1 flex flex-wrap gap-2">
              <label
                v-for="opcao in OPCOES_ROTA"
                :key="opcao.valor"
                class="inline-flex cursor-pointer items-center gap-2 rounded-md border px-3 py-2 text-sm font-semibold"
                :class="
                  rotaSelecionada === opcao.valor
                    ? 'border-paper-primary bg-paper-primary/10 text-paper-primary-strong'
                    : 'border-gray-300 bg-gray-50 text-gray-700'
                "
              >
                <input
                  v-model="rotaSelecionada"
                  type="radio"
                  name="proc-rota"
                  :value="opcao.valor"
                  class="text-paper-primary focus:ring-paper-primary"
                  :disabled="ocupado !== null"
                />
                {{ opcao.rotulo }}
              </label>
            </div>
          </fieldset>

          <div>
            <label for="proc-observacao" class="form-label">Observações técnicas</label>
            <textarea
              id="proc-observacao"
              v-model="observacaoTecnica"
              rows="2"
              maxlength="2000"
              class="form-control"
              placeholder="Ex.: tecido calcificado, descalcificação adicional, nova inclusão"
              :disabled="ocupado !== null"
            ></textarea>
          </div>
        </div>

        <dl v-else class="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[14rem_1fr]">
          <div>
            <dt class="form-label">Rota de processamento</dt>
            <dd class="font-bold">{{ rotaEfetivaRotulo }}</dd>
          </div>
          <div>
            <dt class="form-label">Observações técnicas</dt>
            <dd class="whitespace-pre-line text-gray-800">
              {{ bancada.processamento?.observacao || '—' }}
            </dd>
          </div>
        </dl>
      </Card>

      <Card>
        <div class="mb-2 flex flex-wrap items-center gap-3">
          <div class="flex flex-wrap items-baseline gap-x-3">
            <h3 class="text-lg font-bold text-gray-800">Cassetes e lâminas *</h3>
            <span class="text-sm text-gray-500" aria-live="polite">{{ totais }}</span>
          </div>
          <!-- No celular as ações ocupam a largura do cartão (lado a lado só se o texto couber inteiro); a partir de sm, à direita do título. -->
          <div class="flex w-full flex-wrap items-center gap-2 sm:ml-auto sm:w-auto">
            <Button
              v-if="laminasImprimiveis.length > 0"
              size="sm"
              variant="secondary"
              class="flex-auto sm:flex-none"
              @click="abrirEtiquetasLaminas()"
            >
              <PrinterIcon class="mr-1.5 h-4 w-4" aria-hidden="true" /> Imprimir tudo
            </Button>
            <Button v-if="bancada.editavel && bancada.cassetes.length" size="sm" variant="secondary" class="flex-auto sm:flex-none"
                    :loading="ocupado === 'sugeridas'" :disabled="ocupado !== null || !conferidos.length" @click="gerarSugeridas">
              Gerar lâminas sugeridas
            </Button>
          </div>
        </div>
        <p class="text-sm text-gray-500">
          Confira cada cassete recebido antes de gerar as lâminas. Padrão: 1 H&amp;E por cassete + 1 lâmina por coloração especial.
        </p>

        <form v-if="bancada.editavel && bancada.cassetes.length" novalidate
              class="mt-3 flex flex-wrap items-end gap-2 rounded-md border border-gray-200 p-3" @submit.prevent="conferirLeitura">
          <div class="min-w-0 grow basis-56">
            <label for="proc-leitura-cassete" class="form-label">Ler código do cassete</label>
            <input id="proc-leitura-cassete" ref="campoLeitura" v-model="leitura" type="text" autocomplete="off"
                   class="form-control" placeholder="Leia a etiqueta ou digite o código" :disabled="ocupado !== null" />
          </div>
          <Button type="submit" size="sm" :disabled="!leitura.trim() || ocupado !== null" :loading="ocupado === 'leitura'">
            Conferir
          </Button>
          <Button size="sm" variant="outline" :disabled="!pendentes.length || ocupado !== null"
                  :loading="ocupado === 'todos'" @click="conferirTodos">
            Conferir todos
          </Button>
          <p class="w-full text-sm text-gray-600" aria-live="polite">{{ resumoConferencia }}</p>
        </form>
        <Alert v-if="!bancada.cassetes.length" variant="warning" class="mt-3">
          Nenhum cassete registrado na Macroscopia para este caso.
        </Alert>

        <div v-for="grupo in gruposAmostra" :key="grupo.codigoAmostra" class="mt-4">
          <h4 class="text-sm font-bold uppercase tracking-wide text-gray-600">{{ grupo.rotulo }}</h4>
          <section v-for="cassete in grupo.cassetes" :key="cassete.codigo" class="mt-2 rounded-md border bg-gray-50 p-3"
                   :class="cassete.falta && !cassete.conferencia ? 'border-paper-warning/60' : 'border-gray-200'"
                   :aria-labelledby="`proc-cassete-${idDe(cassete.codigo)}`">
            <div class="flex flex-wrap items-center gap-x-3 gap-y-1">
              <h5 :id="`proc-cassete-${idDe(cassete.codigo)}`" class="font-bold text-gray-800">Cassete {{ cassete.rotulo }}</h5>
              <span v-if="textoFragmentos(cassete)" class="text-xs text-gray-500">{{ textoFragmentos(cassete) }}</span>
              <span v-if="cassete.coloracoesEspeciais.length" class="text-xs font-bold text-paper-primary-strong">
                Solicitado: {{ cassete.coloracoesEspeciais.map(nomeColoracao).join(', ') }}
              </span>
              <Badge v-if="cassete.conferencia" variant="success" class="gap-1">
                <CheckCircleIcon class="h-4 w-4 shrink-0" aria-hidden="true" /> Conferido
              </Badge>
              <Badge v-else-if="cassete.falta" variant="warning" class="gap-1">
                <ExclamationTriangleIcon class="h-4 w-4 shrink-0" aria-hidden="true" /> Não recebido · Macroscopia avisada
              </Badge>
              <Badge v-else-if="bancada.ocorrencia" variant="default">Aguardando conferência</Badge>
            </div>
            <p v-if="cassete.conferencia && !cassete.conferencia.implicita" class="mt-1 text-xs text-gray-500">
              Conferido por {{ cassete.conferencia.conferidoPor?.nome }} · {{ formatarDataHora(cassete.conferencia.conferidoEm) }}
              <template v-if="cassete.falta"> · falta avisada antes, por {{ cassete.falta.avisadoPor.nome }}</template>
            </p>
            <p v-else-if="cassete.conferencia?.implicita" class="mt-1 text-xs text-gray-500">Lâminas geradas antes da conferência por cassete.</p>
            <p v-else-if="cassete.falta" class="mt-1 text-xs text-paper-warning-strong">
              Avisado por {{ cassete.falta.avisadoPor.nome }} · {{ formatarDataHora(cassete.falta.avisadoEm) }}<template
                v-if="cassete.falta.observacao"> · {{ cassete.falta.observacao }}</template>
            </p>

            <div v-if="bancada.editavel" class="mt-2 flex flex-wrap items-center gap-2">
              <template v-if="!cassete.conferencia">
                <Button size="sm" variant="outline" :disabled="ocupado !== null" :loading="ocupado === `conferir:${cassete.codigo}`"
                        :aria-label="`Conferir o cassete ${cassete.rotulo}`" @click="conferirUm(cassete.codigo)">
                  Conferir
                </Button>
                <Button v-if="!cassete.falta" size="sm" variant="secondary" :disabled="ocupado !== null"
                        :aria-label="`Avisar a Macroscopia que o cassete ${cassete.rotulo} não chegou`" @click="abrirFalta(cassete)">
                  Avisar falta à Macroscopia
                </Button>
              </template>
              <button v-else-if="!cassete.conferencia.implicita && !laminasDe(cassete.codigo).length" type="button"
                      class="focus-ring rounded text-sm text-paper-primary-strong hover:underline disabled:opacity-50"
                      :disabled="ocupado !== null" @click="desfazer(cassete.codigo)">
                Desfazer conferência
              </button>
            </div>

            <ul v-if="laminasDe(cassete.codigo).length" class="mt-3 flex flex-wrap gap-2">
              <li v-for="lamina in laminasDe(cassete.codigo)" :key="lamina.codigo"
                  class="inline-flex items-center gap-2 rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm">
                <RectangleStackIcon class="h-4 w-4 text-gray-500" aria-hidden="true" />
                <span class="font-bold tabular-nums">{{ lamina.rotulo }}</span>
                <span>{{ nomeColoracao(lamina.coloracao) }}</span>
                <button
                  v-if="lamina.codigo"
                  type="button"
                  class="focus-ring rounded-full text-gray-500 hover:text-paper-primary-strong"
                  :aria-label="`Imprimir etiqueta da lâmina ${lamina.rotulo} (${nomeColoracao(lamina.coloracao)})`"
                  title="Imprimir etiqueta da lâmina"
                  @click="abrirEtiquetasLaminas([lamina.codigo])"
                >
                  <PrinterIcon class="h-4 w-4" aria-hidden="true" />
                </button>
                <button v-if="bancada.editavel" type="button" class="focus-ring rounded-full text-gray-500 hover:text-paper-danger-strong"
                        :aria-label="`Remover a lâmina ${lamina.rotulo} (${nomeColoracao(lamina.coloracao)})`"
                        :disabled="ocupado !== null" @click="remover(lamina.codigo)">
                  <XMarkIcon class="h-4 w-4" aria-hidden="true" />
                </button>
              </li>
            </ul>
            <p v-else class="mt-2 text-sm" :class="tentouConcluir ? 'font-bold text-paper-danger-strong' : 'text-gray-500'">
              {{ cassete.conferencia || !bancada.ocorrencia ? 'Nenhuma lâmina gerada para este cassete.' : 'Confira o cassete para gerar as lâminas.' }}
            </p>

            <div v-if="bancada.editavel && cassete.conferencia" class="mt-3 w-full max-w-64">
              <SelectBusca :id="`proc-lamina-${idDe(cassete.codigo)}`" :model-value="null" :opcoes="opcoesColoracao"
                           :rotulo="`Acrescentar lâmina ao cassete ${cassete.rotulo}`" placeholder="Acrescentar lâmina"
                           :disabled="ocupado !== null" @update:model-value="(valor) => acrescentar(cassete.codigo, String(valor))" />
            </div>
          </section>
        </div>
      </Card>

      <Alert v-if="erroAcao" variant="danger">{{ erroAcao }}</Alert>

      <!-- No celular o botão ocupa a largura do conteúdo; a partir de sm, só a do texto, à direita. -->
      <div v-if="bancada.editavel" class="flex justify-end">
        <Button v-if="authStore.hasPermission('processamento:concluir')" class="w-full sm:w-auto" :loading="ocupado === 'conclusao'"
                :disabled="!bancada.cassetes.length" @click="concluir">
          Concluir e encaminhar à Microscopia
        </Button>
      </div>

      <Alert v-else-if="!concluido && bancada.ocorrencia?.status !== 'PENDENTE'" variant="warning">
        O caso não está disponível para registro no Processamento (situação: {{ STATUS_CASO[bancada.caso.status]?.rotulo ?? bancada.caso.status }}).
      </Alert>

      <Modal :show="!!casseteFalta" size="md" :close-on-backdrop="false" @close="casseteFalta = null">
        <template #header>Cassete {{ casseteFalta?.rotulo }} não recebido</template>
        <form id="form-falta-cassete" novalidate class="space-y-3" @submit.prevent="confirmarFalta">
          <p class="text-sm text-gray-600">
            A Macroscopia é avisada pelo histórico do caso <strong class="whitespace-nowrap">{{ bancada.caso.numeroInterno }}</strong>.
            O caso continua no Processamento: os demais cassetes seguem normalmente e este fica pendente até chegar e ser conferido.
          </p>
          <div class="form-group mb-0">
            <label for="falta-observacao" class="form-label">Observação</label>
            <textarea id="falta-observacao" v-model="observacaoFalta" rows="2" maxlength="500" class="form-control"
                      placeholder="Ex.: não veio no rack do histotécnico"></textarea>
          </div>
        </form>
        <template #footer>
          <Button variant="secondary" :disabled="ocupado === 'falta'" @click="casseteFalta = null">Voltar</Button>
          <Button type="submit" form="form-falta-cassete" variant="warning" :loading="ocupado === 'falta'">Avisar à Macroscopia</Button>
        </template>
      </Modal>

      <PrintPreview
        :show="etiquetasAbertas"
        tipo="ETIQUETAS_MATERIAIS"
        :materiais-etiqueta="dadosEtiquetasLaminas"
        :selecao-inicial="selecaoEtiquetas"
        @close="etiquetasAbertas = false"
      />
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useToast } from 'vue-toastification';
import {
  ArrowLeftIcon, CheckCircleIcon, ExclamationTriangleIcon, PrinterIcon, RectangleStackIcon, XMarkIcon,
} from '@heroicons/vue/24/outline';
import Alert from '../../components/Alert.vue';
import Badge from '../../components/Badge.vue';
import Button from '../../components/Button.vue';
import Card from '../../components/Card.vue';
import LoadingIndicator from '../../components/LoadingIndicator.vue';
import Modal from '../../components/Modal.vue';
import SelectBusca from '../../components/SelectBusca.vue';
import CabecalhoBancada from '../../components/ap/bancada/CabecalhoBancada.vue';
import PrintPreview from '../../components/ap/PrintPreview.vue';
import NaoConformidadeBancada from '../../components/ap/bancada/NaoConformidadeBancada.vue';
import { ETAPAS, STATUS_CASO } from '../../constants/ap';
import { formatarDataHora } from '../../helpers/formato';
import { rotuloAmostra, textoFragmentos } from '../../helpers/laudoMacroscopia';
import { catalogoService, mensagemDeErro } from '../../services/ap';
import { useAuthStore } from '../../stores/auth';
import { useProcessamentoStore } from '../../stores/processamento';
import type {
  CasseteProcessamento, ColoracaoEspecial, DadosEtiquetasMateriais, ResultadoNaoConformidadeProcessamento, RotaProcessamento,
} from '../../types/ap';

const props = defineProps<{ numero: string }>();

const store = useProcessamentoStore();
const authStore = useAuthStore();
const toast = useToast();

const carregando = ref(false);
const erroCarga = ref<string | null>(null);
const erroAcao = ref<string | null>(null);
const assumindo = ref(false);
const ncAberta = ref(false);
const etiquetasAbertas = ref(false);
const selecaoEtiquetas = ref<string[] | null>(null);
/** Operação em andamento: `sugeridas`, `conclusao` ou o código do cassete/lâmina. */
const ocupado = ref<string | null>(null);
/** Depois da 1ª tentativa de concluir, os cassetes sem lâmina ficam destacados. */
const tentouConcluir = ref(false);
const coloracoesAtivasApi = ref<ColoracaoEspecial[] | null>(null);
const rotaSelecionada = ref<RotaProcessamento | null>(null);
/** PT-0013: leitura do código do cassete e cassete cujo aviso de falta está aberto. */
const leitura = ref('');
const campoLeitura = ref<HTMLInputElement | null>(null);
const casseteFalta = ref<CasseteProcessamento | null>(null);
const observacaoFalta = ref('');
const observacaoTecnica = ref('');

const bancada = computed(() => store.bancada);
const concluido = computed(() => !bancada.value?.ocorrencia && !!bancada.value?.ultimaConclusao);
const catalogoAtivo = computed<ColoracaoEspecial[]>(() =>
  coloracoesAtivasApi.value
    ? [{ codigo: 'HE', nome: 'H&E' }, ...coloracoesAtivasApi.value]
    : (bancada.value?.catalogoColoracoes ?? []),
);
const nomes = computed<Record<string, string>>(() => ({
  HE: 'H&E',
  ...(bancada.value?.nomesColoracoes ?? {}),
  ...Object.fromEntries(catalogoAtivo.value.map((item) => [item.codigo, item.nome])),
}));
const opcoesColoracao = computed(() => catalogoAtivo.value.map((item) => ({ valor: item.codigo, rotulo: item.nome })));
const ROTULOS_ROTA: Record<RotaProcessamento, string> = { HISTOTECNICO: 'Histotécnico', MANUAL: 'Manual' };
const OPCOES_ROTA: { valor: RotaProcessamento; rotulo: string }[] = [
  { valor: 'HISTOTECNICO', rotulo: 'Histotécnico' },
  { valor: 'MANUAL', rotulo: 'Manual' },
];
const rotaMacro = computed(() => {
  const valor = bancada.value?.macroscopia?.rotaProcessamento;
  return valor ? ROTULOS_ROTA[valor] : 'Não informada';
});
const rotaEfetivaRotulo = computed(() => {
  const valor = bancada.value?.processamento?.rota ?? bancada.value?.macroscopia?.rotaProcessamento;
  return valor ? ROTULOS_ROTA[valor] : 'Não informada';
});
const totais = computed(() => {
  const laminas = bancada.value?.laminas.length ?? 0;
  const cassetes = bancada.value?.cassetes.length ?? 0;
  return `${laminas} lâmina(s) · ${cassetes} cassete(s)`;
});

const conferidos = computed(() => (bancada.value?.cassetes ?? []).filter((item) => item.conferencia));
const pendentes = computed(() => (bancada.value?.cassetes ?? []).filter((item) => !item.conferencia));
const resumoConferencia = computed(() => {
  const total = bancada.value?.cassetes.length ?? 0;
  const faltantes = pendentes.value.filter((item) => item.falta).length;
  const base = `${conferidos.value.length} de ${total} cassete(s) conferido(s)`;
  return faltantes ? `${base} · ${faltantes} com falta avisada à Macroscopia` : base;
});
/** Cassetes agrupados pela amostra, na ordem das amostras do caso. */
const gruposAmostra = computed(() => {
  const cassetes = bancada.value?.cassetes ?? [];
  const ordem = (bancada.value?.amostras ?? []).map((item) => item.codigoAmostra);
  const codigos = [...new Set([...ordem, ...cassetes.map((item) => item.codigoAmostra)])];
  return codigos
    .map((codigoAmostra) => ({
      codigoAmostra,
      rotulo: amostraDe(codigoAmostra) || 'Amostra',
      cassetes: cassetes.filter((item) => item.codigoAmostra === codigoAmostra),
    }))
    .filter((grupo) => grupo.cassetes.length);
});

const nomeColoracao = (codigo: string): string => nomes.value[codigo] ?? codigo;
const laminasImprimiveis = computed(() => (bancada.value?.laminas ?? []).filter((item) => Boolean(item.codigo)));
const dadosEtiquetasLaminas = computed<DadosEtiquetasMateriais | null>(() => {
  if (!bancada.value) return null;
  return {
    numeroInterno: bancada.value.caso.numeroInterno,
    urgente: bancada.value.caso.urgente,
    titulo: 'Etiquetas de lâminas',
    nomesColoracoes: nomes.value,
    itens: laminasImprimiveis.value.map((l) => ({
      codigo: l.codigo,
      tipoItem: 'LAMINA',
      rotulo: l.rotulo,
      coloracao: l.coloracao,
    })),
  };
});

function abrirEtiquetasLaminas(codigos?: string[]): void {
  if (!laminasImprimiveis.value.length) return;
  selecaoEtiquetas.value = codigos && codigos.length ? codigos : null;
  etiquetasAbertas.value = true;
}
const idDe = (codigo: string): string => codigo.replace(/[^A-Za-z0-9]/g, '-');
const laminasDe = (codigoCassete: string) => (bancada.value?.laminas ?? []).filter((item) => item.codigoCassete === codigoCassete);
function amostraDe(codigoAmostra: string): string {
  const amostra = bancada.value?.amostras.find((item) => item.codigoAmostra === codigoAmostra);
  return amostra ? rotuloAmostra(amostra) : '';
}

async function carregarColoracoesAtivas(): Promise<void> {
  try {
    coloracoesAtivasApi.value = await catalogoService.listarColoracoesAtivas();
  } catch {
    coloracoesAtivasApi.value = null;
  }
}

function sincronizarFormulario(): void {
  rotaSelecionada.value =
    bancada.value?.processamento?.rota ?? bancada.value?.macroscopia?.rotaProcessamento ?? null;
  observacaoTecnica.value = bancada.value?.processamento?.observacao ?? '';
}

async function recarregar(): Promise<void> {
  carregando.value = true;
  erroCarga.value = null;
  erroAcao.value = null;
  tentouConcluir.value = false;
  try {
    await Promise.all([store.abrirBancada(props.numero), carregarColoracoesAtivas()]);
    sincronizarFormulario();
  } catch (erro) {
    erroCarga.value = mensagemDeErro(erro);
  } finally {
    carregando.value = false;
  }
}

async function executar(chave: string, acao: () => Promise<unknown>): Promise<boolean> {
  ocupado.value = chave;
  erroAcao.value = null;
  try {
    await acao();
    return true;
  } catch (erro) {
    toast.error(mensagemDeErro(erro, 'Não foi possível concluir a operação.'));
    return false;
  } finally {
    ocupado.value = null;
  }
}

async function assumir(): Promise<void> {
  assumindo.value = true;
  try {
    await store.registrarChegada(props.numero);
    await recarregar();
  } catch (erro) {
    erroAcao.value = mensagemDeErro(erro);
  } finally {
    assumindo.value = false;
  }
}

function gerarSugeridas(): void {
  void executar('sugeridas', async () => {
    const { criadas, pendentesConferencia } = await store.gerarLaminasSugeridas(props.numero);
    if (pendentesConferencia) {
      toast.info(`${pendentesConferencia} cassete(s) ainda sem conferência ficaram sem lâmina.`);
    } else if (!criadas) {
      toast.info('Todos os cassetes conferidos já têm lâmina.');
    }
  });
}

function rotulosConferidos(rotulos: string[]): string {
  return rotulos.length === 1 ? `Cassete ${rotulos[0]} conferido.` : `Cassetes ${rotulos.join(', ')} conferidos.`;
}

function conferirLeitura(): void {
  const codigo = leitura.value.trim();
  if (!codigo) return;
  void executar('leitura', async () => {
    const { conferidosAgora } = await store.conferirCassetes({ numeroInterno: props.numero, leitura: codigo });
    if (conferidosAgora.length) toast.success(rotulosConferidos(conferidosAgora));
    else toast.info('Esse cassete já estava conferido.');
    leitura.value = '';
  }).then(() => campoLeitura.value?.focus());
}

function conferirTodos(): void {
  void executar('todos', async () => {
    const { conferidosAgora } = await store.conferirCassetes({ numeroInterno: props.numero });
    if (conferidosAgora.length) toast.success(rotulosConferidos(conferidosAgora));
  });
}

function conferirUm(codigo: string): void {
  void executar(`conferir:${codigo}`, () => store.conferirCassetes({ numeroInterno: props.numero, codigos: [codigo] }));
}

function desfazer(codigo: string): void {
  void executar(`desfazer:${codigo}`, () => store.desfazerConferencia(props.numero, codigo));
}

function abrirFalta(cassete: CasseteProcessamento): void {
  observacaoFalta.value = '';
  casseteFalta.value = cassete;
}

function confirmarFalta(): void {
  const cassete = casseteFalta.value;
  if (!cassete) return;
  void executar('falta', async () => {
    await store.avisarFaltaCassete({
      numeroInterno: props.numero, codigoCassete: cassete.codigo, observacao: observacaoFalta.value.trim() || null,
    });
    casseteFalta.value = null;
    toast.success(`Falta do cassete ${cassete.rotulo} avisada à Macroscopia.`);
  });
}

function acrescentar(codigoCassete: string, coloracao: string): void {
  void executar(codigoCassete, () => store.criarLamina({ numeroInterno: props.numero, codigoCassete, coloracao }));
}

function remover(codigo: string): void {
  void executar(codigo, () => store.removerLamina(props.numero, codigo));
}

/** O servidor é a referência; a checagem local só destaca os cassetes sem conferência ou sem lâmina. */
async function concluir(): Promise<void> {
  tentouConcluir.value = true;
  const semLamina = (bancada.value?.cassetes ?? []).filter((cassete) => !laminasDe(cassete.codigo).length);
  if (semLamina.length) {
    erroAcao.value = semLamina
      .map((cassete) => cassete.conferencia
        ? `Gere ao menos uma lâmina do cassete ${cassete.rotulo}.`
        : `Confira o cassete ${cassete.rotulo} (ou aguarde a chegada dele, se a falta foi avisada).`)
      .join(' ');
    return;
  }
  if (!rotaSelecionada.value) {
    erroAcao.value = 'Informe a rota de processamento (Histotécnico ou Manual) antes de concluir.';
    return;
  }
  ocupado.value = 'conclusao';
  erroAcao.value = null;
  try {
    await store.concluir({
      numeroInterno: props.numero,
      rota: rotaSelecionada.value,
      observacao: observacaoTecnica.value.trim() || null,
    });
    sincronizarFormulario();
    toast.success(`Processamento de ${props.numero} concluído. Encaminhado à Microscopia.`);
  } catch (erro) {
    erroAcao.value = mensagemDeErro(erro);
  } finally {
    ocupado.value = null;
  }
}

async function aposNaoConformidade(resultado: ResultadoNaoConformidadeProcessamento): Promise<void> {
  ncAberta.value = false;
  toast.success(
    resultado.desfecho === 'RETORNO_MACROSCOPIA'
      ? `Caso ${props.numero} devolvido à Macroscopia.`
      : `Exame ${props.numero} rejeitado no Processamento.`,
  );
  await recarregar();
}

watch(() => props.numero, recarregar, { immediate: true });
</script>
