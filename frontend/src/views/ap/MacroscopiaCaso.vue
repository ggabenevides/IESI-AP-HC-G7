<template>
  <div class="space-y-4">
    <router-link to="/macroscopia" class="focus-ring inline-flex items-center gap-1 rounded text-sm text-paper-primary-strong hover:underline">
      <ArrowLeftIcon class="h-4 w-4" aria-hidden="true" /> Fila da Macroscopia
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
      </CabecalhoBancada>

      <NaoConformidadeBancada :show="ncAberta" etapa="MACROSCOPIA" :numero-interno="bancada.caso.numeroInterno" :laudo-ja-registrado="bancada.laudos.length > 0" :registrar="store.registrarNaoConformidade"
                              @close="ncAberta = false" @registrada="aposNaoConformidade" />

      <Alert v-if="conflito" variant="warning" title="Alterado por outro usuário">
        <p>{{ conflito }}</p>
        <Button size="sm" variant="secondary" class="mt-2" @click="recarregar">Recarregar o registro</Button>
      </Alert>

      <!-- Caso ainda não assumido -->
      <Alert v-if="bancada.ocorrencia?.status === 'PENDENTE'" variant="info" title="Caso aguardando chegada na bancada">
        <p>O registro da macroscopia requer o recebimento prévio das amostras na bancada.</p>
        <Button size="sm" class="mt-2" @click="recebendo = true">Receber amostras</Button>
      </Alert>
      <!-- M18: caso dividido entre pessoas -->
      <Alert v-else-if="porAmostra && bancada.editavel" :variant="semReceber ? 'warning' : 'info'" title="Recebimento por amostra">
        <p>
          {{ bancada.recebimento!.recebidas }} de {{ bancada.recebimento!.total }} amostras recebidas ·
          {{ bancada.recebimento!.concluidas }} concluída{{ bancada.recebimento!.concluidas === 1 ? '' : 's' }}.
          Cada profissional registra e conclui somente as amostras sob sua responsabilidade. O caso é encaminhado ao Processamento após a conclusão da última amostra.
        </p>
        <Button v-if="semReceber" size="sm" variant="secondary" class="mt-2" @click="recebendo = true">Receber outras amostras</Button>
      </Alert>
      <ReceberAmostrasModal :show="recebendo" :codigo="bancada.caso.numeroInterno" :consultar="store.consultarRecebimento"
                            :receber-amostras="store.receberAmostras" @close="recebendo = false"
                            @abrir="recebendo = false" @recebido="aposRecebimento" />

      <!-- Registro concluído: leitura, cópia e impressão -->
      <Card v-if="concluido && bancada.registro">
        <div class="flex flex-wrap items-center gap-3">
          <!-- Título e versão alinhados pela linha de base; os botões, ao centro. -->
          <div class="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <h3 class="text-lg font-bold text-gray-800">Laudo da macroscopia</h3>
            <span class="text-sm text-gray-500">
              <template v-if="laudoVigente">Versão {{ laudoVigente.versao }} · {{ laudoVigente.autor.nome }} · {{ formatarDataHora(laudoVigente.registradoEm) }}</template>
              <template v-else>{{ bancada.registro.responsavel.nome }} · {{ formatarDataHora(bancada.registro.registradoEm) }}</template>
            </span>
          </div>
          <div class="ml-auto flex flex-wrap gap-2">
            <Button v-if="laudoVigente && !textosVigentes.length && authStore.hasPermission('macroscopia:corrigir_laudo')" variant="secondary" @click="corrigirAmostra(null)">
              Corrigir laudo
            </Button>
            <Button v-if="cassetesImprimiveis.length > 0" variant="secondary" @click="abrirEtiquetasCassetes()">
              Imprimir etiquetas dos cassetes
            </Button>
            <Button variant="secondary" @click="copiar(textoLaudoVigente, 'Texto do caso copiado.')">
              {{ textosVigentes.length ? 'Copiar todas' : 'Copiar texto' }}
            </Button>
            <Button variant="secondary" @click="imprimindo = true">Imprimir/PDF</Button>
          </div>
        </div>
        <!-- M17: um texto por amostra, para colar no campo dela no AGHU. -->
        <ol v-if="textosVigentes.length" class="mt-3 space-y-3">
          <li v-for="item in textosVigentes" :key="item.codigoAmostra" class="rounded-md border border-gray-200 bg-gray-50 p-3">
            <div class="flex flex-wrap items-center gap-2">
              <div class="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                <p class="font-bold text-gray-800">{{ rotuloAmostra(item) }}</p>
                <span class="text-xs text-gray-500">versão {{ item.versao }} · campo da amostra {{ item.numeroAmostra }} no AGHU</span>
              </div>
              <div class="ml-auto flex gap-2">
                <Button v-if="authStore.hasPermission('macroscopia:corrigir_laudo')" size="sm" variant="secondary"
                        @click="corrigirAmostra(item.codigoAmostra)">
                  Corrigir
                </Button>
                <Button size="sm" variant="secondary" :aria-label="`Copiar o texto da ${rotuloAmostra(item).toLowerCase()}`"
                        @click="copiar(item.texto, `Texto da amostra ${item.numeroAmostra} copiado.`)">
                  Copiar
                </Button>
              </div>
            </div>
            <pre class="mt-2 whitespace-pre-wrap font-sans text-sm">{{ item.texto }}</pre>
          </li>
        </ol>
        <template v-else>
          <p class="mt-3 text-sm font-bold text-gray-700">Laudo do caso (formato anterior)</p>
          <pre class="mt-1 whitespace-pre-wrap rounded-md border border-gray-200 bg-gray-50 p-4 font-sans text-sm">{{ textoLaudoVigente }}</pre>
        </template>
        <HistoricoLaudoMacroscopico v-if="bancada.laudos.length > 1" class="mt-4" :versoes="bancada.laudos" />
        <CorrecaoLaudoModal v-if="laudoVigente" :show="corrigindo" :numero-interno="bancada.caso.numeroInterno" :vigente="laudoVigente"
                            :amostra-inicial="amostraCorrigida" :corrigir="store.corrigirLaudo" @close="corrigindo = false"
                            @corrigido="aposCorrecao" />
      </Card>

      <!-- Formulário do registro -->
      <!-- Só depois de preencher o formulário deste caso: a bancada chega antes de `preencher()`. -->
      <form v-else-if="bancada.editavel && preenchidoPara === bancada.caso.numeroInterno" class="space-y-4" novalidate @submit.prevent>
        <!-- M15/M16: tudo por amostra, na ordem da bancada: tipo, medida, peso, descrição, clivagem, sobra e rota. -->
        <Card>
          <div class="flex flex-wrap items-center gap-3">
            <div class="flex flex-wrap items-baseline gap-x-3">
              <h3 class="text-lg font-bold text-gray-800">Amostras</h3>
              <span class="text-sm text-gray-500" aria-live="polite">
                {{ bancada.cassetes.length ? totaisClivagem(bancada.cassetes) : 'Nenhum cassete registrado' }}
              </span>
            </div>
            <div class="ml-auto flex flex-wrap gap-2">
              <Button v-if="bancada.amostras.length > 1 && temAmostraEditavel" size="sm" variant="secondary" @click="aplicarRotaATodas('HISTOTECNICO')">
                {{ porAmostra ? 'Aplicar histotécnico às minhas' : 'Aplicar histotécnico a todas' }}
              </Button>
              <Button v-if="cassetesImprimiveis.length" size="sm" variant="secondary" @click="abrirEtiquetasCassetes()">
                <PrinterIcon class="mr-1.5 h-4 w-4" aria-hidden="true" /> Imprimir etiquetas
              </Button>
            </div>
          </div>
          <p class="mt-1 text-sm text-gray-500">Confira o número e a descrição do AGHU antes de descrever cada amostra.</p>
          <datalist id="macro-tipos">
            <option v-for="tipo in sugestoesTipo" :key="tipo" :value="tipo" />
          </datalist>
          <section v-for="(amostra, indice) in bancada.amostras" :key="amostra.codigoAmostra"
                   class="mt-4 grid gap-3 border-t border-gray-200 pt-4 first-of-type:border-t-0 md:grid-cols-[14rem_1fr]"
                   :aria-labelledby="`macro-titulo-${indice}`">
            <div class="rounded-md border border-gray-200 bg-gray-50 p-3">
              <p :id="`macro-titulo-${indice}`" class="text-lg font-bold text-gray-800">Amostra {{ amostra.numeroAmostra }}</p>
              <p class="text-sm text-gray-600">{{ amostra.descricaoMaterial || 'Sem descrição no AGHU' }}</p>
              <p v-if="porAmostra" class="mt-2 text-xs" :class="podeEditar(amostra.codigoAmostra) ? 'text-paper-primary-strong' : 'text-gray-500'">
                {{ situacaoDaAmostra(amostra.codigoAmostra) }}
              </p>
            </div>
            <fieldset class="min-w-0 space-y-3" :disabled="!podeEditar(amostra.codigoAmostra)"
                      :class="podeEditar(amostra.codigoAmostra) ? '' : 'opacity-60'">
              <div class="grid gap-3 md:grid-cols-[1fr_12rem_8rem]">
                <div>
                  <label :for="`macro-tipo-${indice}`" class="form-label">Tipo de material *</label>
                  <input :id="`macro-tipo-${indice}`" v-model="form.materiais[amostra.codigoAmostra].tipoMaterial" list="macro-tipos"
                         class="form-control" maxlength="120" autocomplete="off" placeholder="Escolha ou digite outro"
                         :aria-invalid="erros.material[amostra.codigoAmostra]?.tipoMaterial ? 'true' : undefined" />
                  <p v-if="erros.material[amostra.codigoAmostra]?.tipoMaterial" class="mt-1 text-sm text-paper-danger-strong">
                    {{ erros.material[amostra.codigoAmostra].tipoMaterial }}
                  </p>
                </div>
                <div>
                  <label :for="`macro-medidas-${indice}`" class="form-label">Medidas</label>
                  <input :id="`macro-medidas-${indice}`" v-model="form.materiais[amostra.codigoAmostra].medidas" class="form-control"
                         placeholder="ex.: 2,0 x 1,0 x 0,5 cm" maxlength="500" />
                </div>
                <div>
                  <label :for="`macro-peso-${indice}`" class="form-label">Peso (g)</label>
                  <input :id="`macro-peso-${indice}`" v-model.number="form.materiais[amostra.codigoAmostra].pesoGramas" type="number"
                         min="0" step="0.1" class="form-control" />
                </div>
              </div>
              <div>
                <div class="mb-1 flex items-end justify-between gap-2">
                  <label :for="`macro-amostra-${indice}`" class="form-label mb-0">Descrição macroscópica *</label>
                  <Button v-if="mascaras.length" size="sm" variant="secondary" @click="amostraMascara = amostra">Usar máscara</Button>
                </div>
                <textarea :id="`macro-amostra-${indice}`" v-model="form.textos[amostra.codigoAmostra]" rows="4" class="form-control"
                          :aria-invalid="erros.amostras[amostra.codigoAmostra] ? 'true' : undefined" />
                <p v-if="erros.amostras[amostra.codigoAmostra]" class="mt-1 text-sm text-paper-danger-strong">
                  {{ erros.amostras[amostra.codigoAmostra] }}
                </p>
              </div>
              <ClivagemMacroscopia
                embutido
                :numero-interno="bancada.caso.numeroInterno"
                :amostras="[amostra]"
                :cassetes="bancada.cassetes"
                :catalogo="catalogoColoracoesAtivas"
                :nomes-coloracoes="nomesColoracoes"
                :justificativas-disponiveis="bancada.justificativasSemCassete"
                :justificativas="form.justificativas"
                :erros="erros.clivagem"
                :editavel="bancada.editavel && podeEditar(amostra.codigoAmostra)"
                :marcar-pendencias="tentouConcluir"
                @justificar="(codigo, valor) => { form.justificativas[codigo] = valor; erros.clivagem[codigo] = ''; }"
                @imprimir="(cassete) => abrirEtiquetasCassetes([cassete.codigo])"
              />
              <div class="grid gap-3 sm:grid-cols-2">
                <fieldset>
                  <legend class="form-label">Sobra em fixador *</legend>
                  <div class="flex gap-4">
                    <label v-for="opcao in opcoesSobra" :key="String(opcao.valor)" class="inline-flex items-center gap-2">
                      <input v-model="form.materiais[amostra.codigoAmostra].sobraEmFixador" type="radio" :name="`macro-sobra-${indice}`"
                             :value="opcao.valor" class="focus-ring" /> {{ opcao.rotulo }}
                    </label>
                  </div>
                  <p v-if="erros.material[amostra.codigoAmostra]?.sobraEmFixador" class="mt-1 text-sm text-paper-danger-strong">
                    {{ erros.material[amostra.codigoAmostra].sobraEmFixador }}
                  </p>
                </fieldset>
                <fieldset>
                  <legend class="form-label">Rota de processamento *</legend>
                  <div class="flex gap-4">
                    <label v-for="opcao in opcoesRota" :key="opcao.valor" class="inline-flex items-center gap-2">
                      <input v-model="form.materiais[amostra.codigoAmostra].rotaProcessamento" type="radio" :name="`macro-rota-${indice}`"
                             :value="opcao.valor" class="focus-ring" /> {{ opcao.rotulo }}
                    </label>
                  </div>
                  <p v-if="erros.material[amostra.codigoAmostra]?.rotaProcessamento" class="mt-1 text-sm text-paper-danger-strong">
                    {{ erros.material[amostra.codigoAmostra].rotaProcessamento }}
                  </p>
                </fieldset>
              </div>
            </fieldset>
          </section>
        </Card>

        <AplicarMascaraModal
          :show="!!amostraMascara"
          :rotulo="amostraMascara ? rotuloAmostra(amostraMascara) : ''"
          :mascaras="mascaras"
          :tipo-material="amostraMascara ? form.materiais[amostraMascara.codigoAmostra]?.tipoMaterial ?? '' : ''"
          :texto-atual="amostraMascara ? form.textos[amostraMascara.codigoAmostra] ?? '' : ''"
          @close="amostraMascara = null"
          @aplicar="aplicarMascara"
        />


        <!-- M17: um texto por amostra, para o campo dela no AGHU; gerado e ajustável antes de concluir. -->
        <Card v-if="temAmostraEditavel">
          <h3 class="text-lg font-bold text-gray-800">Texto do laudo por amostra</h3>
          <p class="text-sm text-gray-500">Gerado a partir de cada amostra; ajuste se necessário antes de concluir.</p>
          <p v-if="porAmostra" class="text-sm text-gray-500">São exibidas somente as amostras sob sua responsabilidade; o texto das demais cabe ao profissional que as recebeu.</p>
          <div v-for="(item, indice) in textosDoFormulario.filter((t) => podeEditar(t.codigoAmostra))" :key="item.codigoAmostra" class="mt-4">
            <div class="mb-2 flex flex-wrap items-end gap-2">
              <label :for="`macro-laudo-${indice}`" class="form-label mb-0">
                {{ rotuloAmostra(item) }} <span class="font-normal text-gray-500">→ campo da amostra {{ item.numeroAmostra }} no AGHU</span>
              </label>
              <div class="ml-auto flex gap-2">
                <Button v-if="textosManuais[item.codigoAmostra] !== undefined" size="sm" variant="secondary"
                        @click="restaurarTexto(item.codigoAmostra)">
                  Restaurar texto gerado
                </Button>
                <Button size="sm" variant="secondary" :aria-label="`Copiar o texto da ${rotuloAmostra(item).toLowerCase()}`"
                        :disabled="!item.texto.trim()" @click="copiar(item.texto, `Texto da amostra ${item.numeroAmostra} copiado.`)">
                  Copiar
                </Button>
              </div>
            </div>
            <textarea :id="`macro-laudo-${indice}`" :value="item.texto" rows="5" class="form-control text-sm"
                      @input="editarTexto(item.codigoAmostra, ($event.target as HTMLTextAreaElement).value)" />
          </div>
        </Card>

        <Alert v-if="erroAcao" variant="danger">{{ erroAcao }}</Alert>

        <div class="flex flex-wrap justify-end gap-3">
          <span v-if="bancada.registro" class="mr-auto self-center text-sm text-gray-500">
            Rascunho v{{ bancada.registro.versao }} · {{ bancada.registro.responsavel.nome }} · {{ formatarDataHora(bancada.registro.atualizadoEm) }}
          </span>
          <p v-if="!temAmostraEditavel" class="self-center text-sm text-gray-500">
            Nenhuma amostra deste caso está sob a responsabilidade do usuário atual{{ semReceber ? '; é necessário recebê-las antes do registro' : '' }}.
          </p>
          <Button v-if="temAmostraEditavel" variant="secondary" :loading="salvando" @click="salvar">Salvar rascunho</Button>
          <Button v-if="temAmostraEditavel && authStore.hasPermission('macroscopia:concluir')" :loading="concluindo" @click="concluir">
            {{ concluiParcial ? 'Concluir minhas amostras' : 'Concluir e encaminhar' }}
          </Button>
        </div>
      </form>

      <Alert v-else-if="!concluido && !bancada.editavel && bancada.ocorrencia?.status !== 'PENDENTE'" variant="warning">
        O caso não está disponível para registro na Macroscopia (situação: {{ STATUS_CASO[bancada.caso.status]?.rotulo ?? bancada.caso.status }}).
      </Alert>

      <PrintPreview
        :show="etiquetasAbertas"
        tipo="ETIQUETAS_MATERIAIS"
        :materiais-etiqueta="dadosEtiquetasCassetes"
        :selecao-inicial="selecaoEtiquetas"
        @close="etiquetasAbertas = false"
      />
    </template>

    <!-- Impressão do laudo (A4); usa o #print-root do CSS global de impressão -->
    <teleport to="body">
      <div v-if="imprimindo && bancada?.registro" id="print-root" class="fixed inset-0 z-50 flex flex-col bg-gray-600/95" role="dialog" aria-modal="true" aria-label="Impressão do laudo da macroscopia">
        <div class="no-print flex items-center justify-between bg-white px-6 py-3 shadow">
          <p class="font-bold text-gray-800">Laudo da macroscopia · {{ bancada.caso.numeroInterno }}</p>
          <div class="flex gap-2">
            <Button variant="secondary" @click="imprimindo = false">Fechar</Button>
            <Button @click="imprimir">Imprimir</Button>
          </div>
        </div>
        <div class="print-area flex-1 overflow-auto p-8">
          <div class="mx-auto max-w-[210mm] bg-white p-10 text-sm text-gray-900 shadow-lg">
            <p class="text-xs uppercase tracking-wide text-gray-500">Serviço de Anatomia Patológica · HC-UFPE</p>
            <h1 class="mt-1 text-xl font-bold">Laudo da macroscopia · {{ bancada.caso.numeroInterno }}</h1>
            <p class="mt-2">
              {{ bancada.caso.solicitacao.nomePaciente }} · Prontuário {{ bancada.caso.solicitacao.prontuario }} ·
              Solicitação AGHU {{ bancada.caso.solicitacao.codigoSolicitacao }}
            </p>
            <pre class="mt-6 whitespace-pre-wrap font-sans text-sm leading-relaxed">{{ textoLaudoVigente }}</pre>
            <p class="mt-10 border-t border-gray-300 pt-2">
              Responsável: {{ bancada.registro.responsavel.nome }} · {{ formatarDataHora(bancada.registro.registradoEm) }}
            </p>
          </div>
        </div>
      </div>
    </teleport>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue';
import { useRouter } from 'vue-router';
import { useToast } from 'vue-toastification';
import { z } from 'zod';
import { ArrowLeftIcon, PrinterIcon } from '@heroicons/vue/24/outline';
import Alert from '../../components/Alert.vue';
import Button from '../../components/Button.vue';
import Card from '../../components/Card.vue';
import LoadingIndicator from '../../components/LoadingIndicator.vue';
import CabecalhoBancada from '../../components/ap/bancada/CabecalhoBancada.vue';
import PrintPreview from '../../components/ap/PrintPreview.vue';
import ClivagemMacroscopia from '../../components/ap/macroscopia/ClivagemMacroscopia.vue';
import NaoConformidadeBancada from '../../components/ap/bancada/NaoConformidadeBancada.vue';
import CorrecaoLaudoModal from '../../components/ap/laudo/CorrecaoLaudoModal.vue';
import AplicarMascaraModal from '../../components/ap/macroscopia/AplicarMascaraModal.vue';
import ReceberAmostrasModal from '../../components/ap/macroscopia/ReceberAmostrasModal.vue';
import { temLacunaPendente } from '../../helpers/mascaras';
import HistoricoLaudoMacroscopico from '../../components/ap/laudo/HistoricoLaudoMacroscopico.vue';
import { STATUS_CASO } from '../../constants/ap';
import { formatarDataHora } from '../../helpers/formato';
import { ordemAmostra, resumoClivagemAmostra, rotuloAmostra, textoAmostra, totaisClivagem } from '../../helpers/laudoMacroscopia';
import { catalogoService, mascaraService, mensagemDeErro, ServiceError } from '../../services/ap';
import { useAuthStore } from '../../stores/auth';
import { useMacroscopiaStore } from '../../stores/macroscopia';
import type { AmostraMacroscopia, ColoracaoEspecial, DadosEtiquetasMateriais, JustificativaSemCassete, MascaraTexto, RegistroMacroscopiaInput, ResultadoNaoConformidadeMacroscopia, RotaProcessamento } from '../../types/ap';

const props = defineProps<{ numero: string }>();

const store = useMacroscopiaStore();
const authStore = useAuthStore();
const toast = useToast();

const carregando = ref(false);
const erroCarga = ref<string | null>(null);
const erroAcao = ref<string | null>(null);
const conflito = ref<string | null>(null);
const salvando = ref(false);
const concluindo = ref(false);
const imprimindo = ref(false);
const etiquetasAbertas = ref(false);
const selecaoEtiquetas = ref<string[] | null>(null);
/** Texto ajustado à mão por amostra (M17); ausente, vale o gerado. */
const textosManuais = ref<Record<string, string>>({});
const amostraCorrigida = ref<string | null>(null);
/** Depois da 1ª tentativa de concluir, os cassetes sem fragmentos ficam destacados. */
const tentouConcluir = ref(false);
const ncAberta = ref(false);
const corrigindo = ref(false);
/** Máscaras ativas para o seletor de cada amostra (M8); sem máscara cadastrada, o botão não aparece. */
const mascaras = ref<MascaraTexto[]>([]);
const amostraMascara = ref<AmostraMacroscopia | null>(null);
const coloracoesAtivas = ref<ColoracaoEspecial[] | null>(null);

async function carregarColoracoesAtivas(): Promise<void> {
  try {
    coloracoesAtivas.value = await catalogoService.listarColoracoesAtivas();
  } catch {
    coloracoesAtivas.value = null;
  }
}

function aplicarMascara(texto: string, mascaraId: number): void {
  const codigo = amostraMascara.value!.codigoAmostra;
  form.textos[codigo] = texto;
  form.mascaras[codigo] = mascaraId;
  erros.amostras[codigo] = '';
  amostraMascara.value = null;
}

async function carregarMascaras(): Promise<void> {
  try {
    mascaras.value = await mascaraService.listarAtivas();
  } catch {
    mascaras.value = [];
  }
}
/** Copiar e imprimir usam a versão vigente do laudo (add-macroscopy-report). */
const laudoVigente = computed(() => [...(bancada.value?.laudos ?? [])].reverse().find((item) => item.status === 'CONCLUIDO') ?? null);
const textoLaudoVigente = computed(() => laudoVigente.value?.texto ?? bancada.value?.registro?.descricaoMacroscopica ?? '');
/** Textos vigentes por amostra (M17); vazio nos laudos de texto único (formato anterior). */
const textosVigentes = computed(() => [...(laudoVigente.value?.textosAmostras ?? [])].sort(ordemAmostra));

function corrigirAmostra(codigoAmostra: string | null): void {
  amostraCorrigida.value = codigoAmostra;
  corrigindo.value = true;
}

function aposCorrecao(codigoAmostra: string | null): void {
  corrigindo.value = false;
  amostraCorrigida.value = codigoAmostra;
  const amostra = textosVigentes.value.find((item) => item.codigoAmostra === amostraCorrigida.value);
  toast.success(amostra
    ? `Texto da amostra ${amostra.numeroAmostra} corrigido: versão ${amostra.versao} vigente.`
    : `Laudo corrigido: versão ${laudoVigente.value?.versao} vigente.`);
}
const router = useRouter();

/** O caso sai da bancada: volta à fila com o desfecho informado. */
async function aposNaoConformidade(resultado: ResultadoNaoConformidadeMacroscopia): Promise<void> {
  ncAberta.value = false;
  toast.success(resultado.desfecho === 'CANCELAR_EXAME'
    ? `Exame ${resultado.caso.numeroInterno} cancelado. A Recepção deve abrir nova solicitação.`
    : `Caso ${resultado.caso.numeroInterno} devolvido à Recepção.`);
  await router.push('/macroscopia');
}

const bancada = computed(() => store.bancada);
const concluido = computed(() => bancada.value?.registro?.situacao === 'CONCLUIDO');

/** Termos frequentes da planilha HC2; a entrada continua livre (autocompletar). */
const sugestoesTipo = ['Pele', 'Biópsia gástrica', 'Biópsia de cólon', 'Vesícula biliar', 'Apêndice cecal', 'Útero', 'Colo uterino', 'Mama', 'Próstata', 'Tireoide', 'Linfonodo'];
const opcoesSobra = [{ valor: true, rotulo: 'Sim' }, { valor: false, rotulo: 'Não' }];
const opcoesRota: { valor: RotaProcessamento; rotulo: string }[] = [
  { valor: 'HISTOTECNICO', rotulo: 'Histotécnico' },
  { valor: 'MANUAL', rotulo: 'Manual' },
];

/** Material de uma amostra no formulário (M15). */
interface MaterialForm {
  tipoMaterial: string;
  medidas: string;
  pesoGramas: number | null;
  sobraEmFixador: boolean | null;
  rotaProcessamento: RotaProcessamento | null;
}
type ErrosMaterial = Partial<Record<'tipoMaterial' | 'sobraEmFixador' | 'rotaProcessamento', string>>;

const form = reactive({
  /** Material por amostra, na ordem da bancada: tipo, medidas, peso; sobra e rota depois da clivagem. */
  materiais: {} as Record<string, MaterialForm>,
  textos: {} as Record<string, string>,
  justificativas: {} as Record<string, JustificativaSemCassete | null>,
  /** Máscara aplicada por amostra (só referência; o texto é copiado). */
  mascaras: {} as Record<string, number | null>,
});
const erros = reactive({
  material: {} as Record<string, ErrosMaterial>,
  amostras: {} as Record<string, string>,
  clivagem: {} as Record<string, string>,
});

const catalogoColoracoesAtivas = computed(() => coloracoesAtivas.value ?? bancada.value?.catalogoColoracoes ?? []);
const nomesColoracoes = computed(() => ({
  ...(bancada.value?.nomesColoracoes ?? {}),
  ...Object.fromEntries(catalogoColoracoesAtivas.value.map((c) => [c.codigo, c.nome])),
}));
const cassetesDa = (codigoAmostra: string) => (bancada.value?.cassetes ?? []).filter((c) => c.codigoAmostra === codigoAmostra);
const cassetesImprimiveis = computed(() => (bancada.value?.cassetes ?? []).filter((c) => Boolean(c.codigo)));
const dadosEtiquetasCassetes = computed<DadosEtiquetasMateriais | null>(() => {
  if (!bancada.value) return null;
  return {
    numeroInterno: bancada.value.caso.numeroInterno,
    urgente: bancada.value.caso.urgente,
    titulo: 'Etiquetas de cassetes',
    itens: cassetesImprimiveis.value.map((c) => ({
      codigo: c.codigo,
      tipoItem: 'BLOCO',
      rotulo: c.rotulo,
    })),
  };
});

function abrirEtiquetasCassetes(codigos?: string[]): void {
  if (!cassetesImprimiveis.value.length) return;
  selecaoEtiquetas.value = codigos && codigos.length ? codigos : null;
  etiquetasAbertas.value = true;
}

/** `v-model.number` deixa `''` no campo apagado; só número vale como peso. */
function pesoNormalizado(valor: unknown): number | null {
  return typeof valor === 'number' && !Number.isNaN(valor) ? valor : null;
}

function materialDaEntrada(codigoAmostra: string) {
  const material = form.materiais[codigoAmostra];
  return {
    tipoMaterial: material?.tipoMaterial.trim() || null,
    medidas: material?.medidas.trim() || null,
    pesoGramas: pesoNormalizado(material?.pesoGramas),
    sobraEmFixador: material?.sobraEmFixador ?? null,
    rotaProcessamento: material?.rotaProcessamento ?? null,
  };
}

function aplicarRotaATodas(rota: RotaProcessamento): void {
  for (const [codigo, material] of Object.entries(form.materiais)) if (podeEditar(codigo)) material.rotaProcessamento = rota;
  for (const item of Object.values(erros.material)) delete item.rotaProcessamento;
}

// --- M18: recebimento por amostra -------------------------------------------------------
const recebendo = ref(false);
const porAmostra = computed(() => bancada.value?.recebimento?.modo === 'POR_AMOSTRA');
const semReceber = computed(() => (bancada.value?.recebimento?.amostras ?? []).some((item) => !item.recebidaPor));
/** Sem a lista (cliente antigo ou caso inteiro), vale a regra de antes: todas, se o caso é editável. */
function podeEditar(codigo: string): boolean {
  if (!bancada.value?.editavel) return false;
  return bancada.value.amostrasEditaveis ? bancada.value.amostrasEditaveis.includes(codigo) : true;
}
function situacaoDaAmostra(codigo: string): string {
  const item = bancada.value?.recebimento?.amostras.find((a) => a.codigoAmostra === codigo);
  if (!item?.recebidaPor) return 'Ainda não recebida';
  const quem = item.minha || podeEditar(codigo) ? 'Sob sua responsabilidade' : `Com ${item.recebidaPor.nome}`;
  return item.concluidaEm ? `${quem} · concluída` : quem;
}
const temAmostraEditavel = computed(() => (bancada.value?.amostras ?? []).some((item) => podeEditar(item.codigoAmostra)));
/** Concluir fecha só as amostras da pessoa enquanto outras não estiverem concluídas. */
const concluiParcial = computed(() =>
  porAmostra.value && (bancada.value?.recebimento?.amostras ?? []).some((item) => !podeEditar(item.codigoAmostra) && !item.concluidaEm),
);
async function aposRecebimento(): Promise<void> {
  recebendo.value = false;
  await recarregar();
}

/** Mesmo texto que o backend gera na conclusão para cada amostra (material, descrição, clivagem e sobra). */
const textosGerados = computed<Record<string, string>>(() =>
  Object.fromEntries((bancada.value?.amostras ?? []).map((a) => [
    a.codigoAmostra,
    textoAmostra({
      ...materialDaEntrada(a.codigoAmostra),
      texto: form.textos[a.codigoAmostra] ?? '',
      clivagem: resumoClivagemAmostra(cassetesDa(a.codigoAmostra), form.justificativas[a.codigoAmostra], nomesColoracoes.value),
    }),
  ])),
);
const textosDoFormulario = computed(() =>
  [...(bancada.value?.amostras ?? [])].sort(ordemAmostra).map((a) => ({
    ...a,
    texto: textosManuais.value[a.codigoAmostra] ?? textosGerados.value[a.codigoAmostra] ?? '',
  })),
);

function editarTexto(codigoAmostra: string, valor: string): void {
  textosManuais.value = { ...textosManuais.value, [codigoAmostra]: valor };
}

function restaurarTexto(codigoAmostra: string): void {
  const { [codigoAmostra]: _descartado, ...resto } = textosManuais.value;
  textosManuais.value = resto;
}

/** Copia o registro salvo para o formulário. */
/** Caso cujo formulário já foi preenchido; antes disso, o formulário não é desenhado. */
const preenchidoPara = ref<string | null>(null);

function preencher(): void {
  const registro = bancada.value?.registro;
  // O backend já devolve o material do caso em cada amostra nos registros anteriores ao M15.
  form.materiais = Object.fromEntries(
    (bancada.value?.amostras ?? []).map((amostra) => {
      const salvo = registro?.descricoesAmostras.find((item) => item.codigoAmostra === amostra.codigoAmostra);
      return [amostra.codigoAmostra, {
        tipoMaterial: salvo?.tipoMaterial ?? '',
        medidas: salvo?.medidas ?? '',
        pesoGramas: salvo?.pesoGramas ?? null,
        sobraEmFixador: salvo?.sobraEmFixador ?? null,
        // Visita de 23/12: o histotécnico é o padrão; a manual é a exceção.
        rotaProcessamento: salvo?.rotaProcessamento ?? 'HISTOTECNICO',
      } satisfies MaterialForm];
    }),
  );
  erros.material = {};
  form.textos = Object.fromEntries(
    (bancada.value?.amostras ?? []).map((amostra) => [
      amostra.codigoAmostra,
      registro?.descricoesAmostras.find((item) => item.codigoAmostra === amostra.codigoAmostra)?.texto ?? '',
    ]),
  );
  form.justificativas = Object.fromEntries(
    (bancada.value?.amostras ?? []).map((amostra) => [
      amostra.codigoAmostra,
      registro?.descricoesAmostras.find((item) => item.codigoAmostra === amostra.codigoAmostra)?.justificativaSemCassete ?? null,
    ]),
  );
  form.mascaras = Object.fromEntries(
    (bancada.value?.amostras ?? []).map((amostra) => [
      amostra.codigoAmostra,
      registro?.descricoesAmostras.find((item) => item.codigoAmostra === amostra.codigoAmostra)?.mascaraTextoId ?? null,
    ]),
  );
  textosManuais.value = {};
  tentouConcluir.value = false;
  preenchidoPara.value = bancada.value?.caso.numeroInterno ?? null;
}

async function recarregar(): Promise<void> {
  carregando.value = true;
  erroCarga.value = null;
  erroAcao.value = null;
  conflito.value = null;
  // Não mostra, nem por um instante, a bancada de outro caso aberta antes.
  if (store.bancada?.caso.numeroInterno !== props.numero.trim().toUpperCase()) store.bancada = null;
  try {
    await Promise.all([store.abrirBancada(props.numero), carregarColoracoesAtivas()]);
    preencher();
  } catch (erro) {
    erroCarga.value = mensagemDeErro(erro);
  } finally {
    carregando.value = false;
  }
}

function entrada(): RegistroMacroscopiaInput {
  return {
    numeroInterno: bancada.value!.caso.numeroInterno,
    versao: bancada.value!.registro?.versao ?? 0,
    // M15: o material vai em cada amostra; os campos do caso ficam nulos (o backend consolida).
    tipoMaterial: null,
    // M18: com o caso dividido, vão só as amostras da pessoa (as demais ficam como gravadas).
    descricoesAmostras: Object.entries(form.textos).filter(([codigoAmostra]) => podeEditar(codigoAmostra)).map(([codigoAmostra, texto]) => ({
      codigoAmostra,
      texto,
      justificativaSemCassete: form.justificativas[codigoAmostra] ?? null,
      mascaraTextoId: form.mascaras[codigoAmostra] ?? null,
      ...materialDaEntrada(codigoAmostra),
    })),
    sobraEmFixador: null,
    pesoGramas: null,
    medidas: null,
    rotaProcessamento: null,
  };
}

/** Espelha a validação da conclusão no backend (que continua sendo a autoritativa). */
const esquemaMaterial = z.object({
  tipoMaterial: z.string({ invalid_type_error: 'Informe o tipo de material.' }).min(1, 'Informe o tipo de material.'),
  sobraEmFixador: z.boolean({ invalid_type_error: 'Informe se há sobra em fixador.' }),
  rotaProcessamento: z.enum(['HISTOTECNICO', 'MANUAL'], { invalid_type_error: 'Informe a rota de processamento.' }),
});

function validarConclusao(): boolean {
  // M15: tipo, sobra e rota são obrigatórios em cada amostra; medidas e peso, não.
  erros.material = Object.fromEntries(
    bancada.value!.amostras.filter((amostra) => podeEditar(amostra.codigoAmostra)).flatMap((amostra) => {
      const resultado = esquemaMaterial.safeParse(materialDaEntrada(amostra.codigoAmostra));
      if (resultado.success) return [];
      const campos = resultado.error.flatten().fieldErrors;
      return [[amostra.codigoAmostra, {
        tipoMaterial: campos.tipoMaterial?.[0],
        sobraEmFixador: campos.sobraEmFixador?.[0],
        rotaProcessamento: campos.rotaProcessamento?.[0],
      } satisfies ErrosMaterial]];
    }),
  );
  erros.amostras = Object.fromEntries(
    bancada.value!.amostras.filter((amostra) => podeEditar(amostra.codigoAmostra)).flatMap((amostra) => {
      const texto = form.textos[amostra.codigoAmostra] ?? '';
      if (!texto.trim()) return [[amostra.codigoAmostra, `Descreva a a${rotuloAmostra(amostra).slice(1)}.`]];
      // Máscara (M8): lacuna sem valor continua marcada com {{ }} e impede a conclusão.
      return temLacunaPendente(texto) ? [[amostra.codigoAmostra, 'Preencha as lacunas da máscara marcadas com {{ }}.']] : [];
    }),
  );
  // Clivagem (M5): cada amostra precisa de cassete ou justificativa, e cada cassete, dos fragmentos.
  erros.clivagem = Object.fromEntries(
    bancada.value!.amostras.filter((amostra) => podeEditar(amostra.codigoAmostra)).flatMap((amostra) => {
      const cassetes = cassetesDa(amostra.codigoAmostra);
      if (!cassetes.length && !form.justificativas[amostra.codigoAmostra]) {
        return [[amostra.codigoAmostra, `Registre ao menos um cassete da a${rotuloAmostra(amostra).slice(1)} ou justifique a ausência.`]];
      }
      const semFragmentos = cassetes.filter((c) => !c.fragmentosVarios && !c.quantidadeFragmentos).map((c) => c.rotulo);
      return semFragmentos.length ? [[amostra.codigoAmostra, `Informe os fragmentos ${semFragmentos.length === 1 ? 'do cassete' : 'dos cassetes'} ${semFragmentos.join(', ')}.`]] : [];
    }),
  );
  return Object.keys(erros.material).length === 0 && Object.keys(erros.amostras).length === 0 && Object.keys(erros.clivagem).length === 0;
}

function tratarErro(erro: unknown): void {
  if (erro instanceof ServiceError && erro.status === 409 && erro.detail.includes('alterado por')) {
    conflito.value = erro.detail;
  } else {
    erroAcao.value = mensagemDeErro(erro);
  }
}

async function salvar(): Promise<void> {
  erroAcao.value = null;
  salvando.value = true;
  try {
    await store.salvarRascunho(entrada());
    toast.success('Rascunho salvo.');
  } catch (erro) {
    tratarErro(erro);
  } finally {
    salvando.value = false;
  }
}

async function concluir(): Promise<void> {
  erroAcao.value = null;
  tentouConcluir.value = true;
  if (!validarConclusao()) {
    erroAcao.value = 'Preencha os campos obrigatórios destacados antes de concluir.';
    return;
  }
  concluindo.value = true;
  try {
    await store.concluir({
      ...entrada(),
      textosLaudo: textosDoFormulario.value.filter((item) => podeEditar(item.codigoAmostra))
        .map((item) => ({ codigoAmostra: item.codigoAmostra, texto: item.texto })),
    });
    if (store.bancada?.ocorrencia) {
      toast.success('Amostras concluídas. O caso será encaminhado ao Processamento após a conclusão das demais.');
    } else {
      toast.success(`Macroscopia de ${props.numero} concluída. Caso encaminhado ao Processamento técnico.`);
    }
  } catch (erro) {
    tratarErro(erro);
  } finally {
    concluindo.value = false;
  }
}

async function copiar(texto: string, aviso: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(texto);
    toast.success(aviso);
  } catch {
    toast.error('Não foi possível copiar. Selecione o texto e copie manualmente.');
  }
}

function imprimir(): void {
  window.print();
}

watch(() => props.numero, recarregar, { immediate: true });
void carregarMascaras();
</script>
