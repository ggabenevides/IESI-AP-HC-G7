<template>
  <div class="space-y-4">
    <p class="text-sm text-gray-600">
      Catálogos vivos mantidos pela Coordenação do SAP. Editar ou desativar um item não altera rodadas de IHQ,
      cassetes nem lâminas já gravados.
    </p>

    <Card>
      <Tabs v-model="abaAtiva" :tabs="abas">
        <template #anticorpos>
          <div class="space-y-4">
            <p class="text-sm text-gray-600">
              Anticorpos e marcadores disponíveis para seleção na bancada de Imuno-histoquímica.
              A disponibilidade interna padrão funciona apenas como sugestão inicial na rodada.
            </p>

            <div class="flex flex-wrap items-end gap-3">
              <div class="min-w-[14rem] flex-1">
                <label for="anticorpos-busca" class="form-label">Buscar por nome, sigla ou descrição</label>
                <input
                  id="anticorpos-busca"
                  v-model="buscaAnticorpos"
                  class="form-control"
                  autocomplete="off"
                />
              </div>
              <label class="inline-flex h-[2.375rem] items-center gap-2 text-sm">
                <input
                  v-model="mostrarDesativadosAnticorpos"
                  type="checkbox"
                  class="focus-ring"
                />
                Mostrar desativados
              </label>
              <Button @click="abrirAnticorpo(null)">Novo anticorpo</Button>
            </div>

            <LoadingIndicator v-if="carregandoAnticorpos" class="mt-4" />
            <Alert v-else-if="erroAnticorpos" variant="danger" class="mt-4">{{ erroAnticorpos }}</Alert>
            <p v-else-if="anticorpos.length === 0" class="mt-4 text-sm text-gray-500">
              Nenhum anticorpo encontrado para os filtros informados.
            </p>
            <ul v-else class="mt-4 divide-y divide-gray-100">
              <li
                v-for="item in anticorpos"
                :key="item.id"
                class="flex flex-wrap items-start gap-3 py-3"
              >
                <div class="min-w-0 flex-1">
                  <p class="font-bold text-gray-800">
                    {{ item.nome }}
                    <span v-if="item.sigla && item.sigla !== item.nome" class="ml-1 font-normal text-gray-500">
                      ({{ item.sigla }})
                    </span>
                    <Badge v-if="!item.ativo" size="sm" class="ml-2">Desativado</Badge>
                    <Badge
                      v-else
                      size="sm"
                      :variant="item.disponivelInternamentePadrao ? 'success' : 'default'"
                      class="ml-2"
                    >
                      {{ item.disponivelInternamentePadrao ? 'Interno por padrão' : 'Externo por padrão' }}
                    </Badge>
                  </p>
                  <p v-if="item.descricao" class="mt-1 text-sm text-gray-600">{{ item.descricao }}</p>
                  <p class="mt-1 text-xs text-gray-400">
                    Atualizado por {{ item.atualizadoPor.nome }} · {{ formatarDataHora(item.atualizadoEm) }}
                  </p>
                </div>
                <div class="flex gap-2">
                  <Button size="sm" variant="secondary" @click="abrirAnticorpo(item)">Editar</Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    :loading="alternandoAnticorpoId === item.id"
                    @click="alternarAnticorpo(item)"
                  >
                    {{ item.ativo ? 'Desativar' : 'Reativar' }}
                  </Button>
                </div>
              </li>
            </ul>
          </div>
        </template>

        <template #coloracoes>
          <div class="space-y-4">
            <p class="text-sm text-gray-600">
              Colorações especiais selecionáveis na clivagem da Macroscopia e na geração de lâminas do Processamento.
              A coloração <strong>H&amp;E</strong> permanece implícita em todo cassete e não integra este catálogo.
            </p>

            <div class="flex flex-wrap items-end gap-3">
              <div class="min-w-[14rem] flex-1">
                <label for="coloracoes-busca" class="form-label">Buscar por código ou nome</label>
                <input
                  id="coloracoes-busca"
                  v-model="buscaColoracoes"
                  class="form-control"
                  autocomplete="off"
                />
              </div>
              <label class="inline-flex h-[2.375rem] items-center gap-2 text-sm">
                <input
                  v-model="mostrarDesativadosColoracoes"
                  type="checkbox"
                  class="focus-ring"
                />
                Mostrar desativados
              </label>
              <Button @click="abrirColoracao(null)">Nova coloração</Button>
            </div>

            <LoadingIndicator v-if="carregandoColoracoes" class="mt-4" />
            <Alert v-else-if="erroColoracoes" variant="danger" class="mt-4">{{ erroColoracoes }}</Alert>
            <p v-else-if="coloracoes.length === 0" class="mt-4 text-sm text-gray-500">
              Nenhuma coloração especial encontrada para os filtros informados.
            </p>
            <ul v-else class="mt-4 divide-y divide-gray-100">
              <li
                v-for="item in coloracoes"
                :key="item.id"
                class="flex flex-wrap items-start gap-3 py-3"
              >
                <div class="min-w-0 flex-1">
                  <p class="font-bold text-gray-800">
                    {{ item.nome }}
                    <code class="ml-2 rounded bg-gray-100 px-1.5 py-0.5 text-xs font-semibold text-gray-700">
                      {{ item.codigo }}
                    </code>
                    <Badge v-if="!item.ativo" size="sm" class="ml-2">Desativada</Badge>
                  </p>
                  <p class="mt-1 text-xs text-gray-400">
                    Atualizada por {{ item.atualizadoPor.nome }} · {{ formatarDataHora(item.atualizadoEm) }}
                  </p>
                </div>
                <div class="flex gap-2">
                  <Button size="sm" variant="secondary" @click="abrirColoracao(item)">Editar</Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    :loading="alternandoColoracaoId === item.id"
                    @click="alternarColoracao(item)"
                  >
                    {{ item.ativo ? 'Desativar' : 'Reativar' }}
                  </Button>
                </div>
              </li>
            </ul>
          </div>
        </template>
      </Tabs>
    </Card>

    <!-- Modal: Anticorpo (IHQ) -->
    <Modal :show="modalAnticorpoAberto" size="lg" :close-on-backdrop="false" @close="fecharAnticorpo">
      <template #header>
        {{ anticorpoAtual ? `Editar anticorpo · ${anticorpoAtual.nome}` : 'Novo anticorpo' }}
      </template>
      <form id="form-anticorpo" class="space-y-4" novalidate @submit.prevent="salvarAnticorpo">
        <div class="grid gap-3 md:grid-cols-2">
          <div>
            <label for="anticorpo-nome" class="form-label">Nome *</label>
            <input
              id="anticorpo-nome"
              v-model="formAnticorpo.nome"
              class="form-control"
              maxlength="80"
              autocomplete="off"
            />
          </div>
          <div>
            <label for="anticorpo-sigla" class="form-label">Sigla</label>
            <input
              id="anticorpo-sigla"
              v-model="formAnticorpo.sigla"
              class="form-control"
              maxlength="40"
              autocomplete="off"
            />
          </div>
        </div>
        <div>
          <label for="anticorpo-descricao" class="form-label">Descrição</label>
          <textarea
            id="anticorpo-descricao"
            v-model="formAnticorpo.descricao"
            rows="3"
            class="form-control text-sm"
            maxlength="2000"
          />
        </div>
        <label class="inline-flex items-center gap-2 text-sm text-gray-700">
          <input
            v-model="formAnticorpo.disponivelInternamentePadrao"
            type="checkbox"
            class="focus-ring"
          />
          Disponível internamente por padrão (sugestão inicial na bancada de IHQ)
        </label>
        <Alert v-if="erroFormAnticorpo" variant="danger">{{ erroFormAnticorpo }}</Alert>
      </form>
      <template #footer>
        <Button variant="secondary" :disabled="salvandoAnticorpo" @click="fecharAnticorpo">Voltar</Button>
        <Button type="submit" form="form-anticorpo" :loading="salvandoAnticorpo">Salvar</Button>
      </template>
    </Modal>

    <!-- Modal: Coloração especial -->
    <Modal :show="modalColoracaoAberto" size="md" :close-on-backdrop="false" @close="fecharColoracao">
      <template #header>
        {{ coloracaoAtual ? `Editar coloração · ${coloracaoAtual.nome}` : 'Nova coloração especial' }}
      </template>
      <form id="form-coloracao" class="space-y-4" novalidate @submit.prevent="salvarColoracao">
        <div>
          <label for="coloracao-codigo" class="form-label">Código *</label>
          <input
            id="coloracao-codigo"
            v-model="formColoracao.codigo"
            class="form-control uppercase disabled:cursor-not-allowed disabled:bg-gray-100 disabled:text-gray-500"
            maxlength="60"
            placeholder="ex.: ORCEINA ou PAS_DIASTASE"
            autocomplete="off"
            :readonly="Boolean(coloracaoAtual)"
            :disabled="Boolean(coloracaoAtual)"
          />
          <p class="mt-1 text-xs text-gray-500">
            <template v-if="coloracaoAtual">
              O código é imutável após o cadastro para preservar cassetes e lâminas já gravados.
            </template>
            <template v-else>
              Letras sem acento, números e sublinhado (_). H&amp;E (HE) é implícita e não deve ser cadastrada.
            </template>
          </p>
        </div>
        <div>
          <label for="coloracao-nome" class="form-label">Nome *</label>
          <input
            id="coloracao-nome"
            v-model="formColoracao.nome"
            class="form-control"
            maxlength="120"
            placeholder="ex.: Orceína"
            autocomplete="off"
          />
        </div>
        <Alert v-if="coloracaoAtual" variant="info">
          O código permanece fixo após a criação. Editar o nome não modifica cassetes nem lâminas já gravados.
        </Alert>
        <Alert v-if="erroFormColoracao" variant="danger">{{ erroFormColoracao }}</Alert>
      </form>
      <template #footer>
        <Button variant="secondary" :disabled="salvandoColoracao" @click="fecharColoracao">Voltar</Button>
        <Button type="submit" form="form-coloracao" :loading="salvandoColoracao">Salvar</Button>
      </template>
    </Modal>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue';
import { useToast } from 'vue-toastification';
import Alert from '../../components/Alert.vue';
import Badge from '../../components/Badge.vue';
import Button from '../../components/Button.vue';
import Card from '../../components/Card.vue';
import LoadingIndicator from '../../components/LoadingIndicator.vue';
import Modal from '../../components/Modal.vue';
import Tabs, { type TabItem } from '../../components/Tabs.vue';
import { useResponsavel } from '../../composables/useResponsavel';
import { formatarDataHora } from '../../helpers/formato';
import { catalogoService, mensagemDeErro } from '../../services/ap';
import type { AnticorpoCatalogoItem, ColoracaoEspecialItem } from '../../types/ap';

/** Gestão administrativa de Anticorpos (IHQ) e Colorações Especiais (Coordenação do SAP). */
const toast = useToast();
const responsavel = useResponsavel();

const abaAtiva = ref('anticorpos');

// --- Estado: Anticorpos (IHQ) ------------------------------------------------------------

const anticorpos = ref<AnticorpoCatalogoItem[]>([]);
const carregandoAnticorpos = ref(true);
const erroAnticorpos = ref<string | null>(null);
const buscaAnticorpos = ref('');
const mostrarDesativadosAnticorpos = ref(false);
const modalAnticorpoAberto = ref(false);
const anticorpoAtual = ref<AnticorpoCatalogoItem | null>(null);
const salvandoAnticorpo = ref(false);
const erroFormAnticorpo = ref<string | null>(null);
const alternandoAnticorpoId = ref<number | null>(null);
const formAnticorpo = reactive({
  nome: '',
  sigla: '',
  descricao: '',
  disponivelInternamentePadrao: true,
});

// --- Estado: Colorações especiais --------------------------------------------------------

const coloracoes = ref<ColoracaoEspecialItem[]>([]);
const carregandoColoracoes = ref(true);
const erroColoracoes = ref<string | null>(null);
const buscaColoracoes = ref('');
const mostrarDesativadosColoracoes = ref(false);
const modalColoracaoAberto = ref(false);
const coloracaoAtual = ref<ColoracaoEspecialItem | null>(null);
const salvandoColoracao = ref(false);
const erroFormColoracao = ref<string | null>(null);
const alternandoColoracaoId = ref<number | null>(null);
const formColoracao = reactive({
  codigo: '',
  nome: '',
});

const abas = computed<TabItem[]>(() => [
  { key: 'anticorpos', label: 'Anticorpos (IHQ)', count: anticorpos.value.length },
  { key: 'coloracoes', label: 'Colorações especiais', count: coloracoes.value.length },
]);

async function carregarAnticorpos(): Promise<void> {
  carregandoAnticorpos.value = true;
  erroAnticorpos.value = null;
  try {
    anticorpos.value = await catalogoService.listarAnticorpos({
      busca: buscaAnticorpos.value,
      incluirDesativados: mostrarDesativadosAnticorpos.value,
    });
  } catch (erro) {
    erroAnticorpos.value = mensagemDeErro(erro);
  } finally {
    carregandoAnticorpos.value = false;
  }
}

async function carregarColoracoes(): Promise<void> {
  carregandoColoracoes.value = true;
  erroColoracoes.value = null;
  try {
    coloracoes.value = await catalogoService.listarColoracoes({
      busca: buscaColoracoes.value,
      incluirDesativados: mostrarDesativadosColoracoes.value,
    });
  } catch (erro) {
    erroColoracoes.value = mensagemDeErro(erro);
  } finally {
    carregandoColoracoes.value = false;
  }
}

// --- Ações: Anticorpos -------------------------------------------------------------------

function abrirAnticorpo(item: AnticorpoCatalogoItem | null): void {
  anticorpoAtual.value = item;
  Object.assign(formAnticorpo, {
    nome: item?.nome ?? '',
    sigla: item?.sigla ?? '',
    descricao: item?.descricao ?? '',
    disponivelInternamentePadrao: item?.disponivelInternamentePadrao ?? true,
  });
  erroFormAnticorpo.value = null;
  modalAnticorpoAberto.value = true;
}

function fecharAnticorpo(): void {
  if (!salvandoAnticorpo.value) modalAnticorpoAberto.value = false;
}

async function salvarAnticorpo(): Promise<void> {
  if (!formAnticorpo.nome.trim()) {
    erroFormAnticorpo.value = 'Informe o nome do anticorpo.';
    return;
  }
  salvandoAnticorpo.value = true;
  erroFormAnticorpo.value = null;
  try {
    const payload = {
      nome: formAnticorpo.nome,
      sigla: formAnticorpo.sigla.trim() || null,
      descricao: formAnticorpo.descricao.trim() || null,
      disponivelInternamentePadrao: formAnticorpo.disponivelInternamentePadrao,
    };
    if (anticorpoAtual.value) {
      await catalogoService.atualizarAnticorpo(anticorpoAtual.value.id, payload, responsavel.value);
    } else {
      await catalogoService.criarAnticorpo(payload, responsavel.value);
    }
    toast.success(anticorpoAtual.value ? 'Anticorpo atualizado.' : 'Anticorpo criado.');
    modalAnticorpoAberto.value = false;
    await carregarAnticorpos();
  } catch (erro) {
    erroFormAnticorpo.value = mensagemDeErro(erro);
  } finally {
    salvandoAnticorpo.value = false;
  }
}

async function alternarAnticorpo(item: AnticorpoCatalogoItem): Promise<void> {
  alternandoAnticorpoId.value = item.id;
  try {
    await catalogoService.alterarSituacaoAnticorpo(item.id, !item.ativo, responsavel.value);
    toast.success(item.ativo ? `Anticorpo “${item.nome}” desativado.` : `Anticorpo “${item.nome}” reativado.`);
    await carregarAnticorpos();
  } catch (erro) {
    toast.error(mensagemDeErro(erro));
  } finally {
    alternandoAnticorpoId.value = null;
  }
}

// --- Ações: Colorações especiais ---------------------------------------------------------

function abrirColoracao(item: ColoracaoEspecialItem | null): void {
  coloracaoAtual.value = item;
  Object.assign(formColoracao, {
    codigo: item?.codigo ?? '',
    nome: item?.nome ?? '',
  });
  erroFormColoracao.value = null;
  modalColoracaoAberto.value = true;
}

function fecharColoracao(): void {
  if (!salvandoColoracao.value) modalColoracaoAberto.value = false;
}

async function salvarColoracao(): Promise<void> {
  if (coloracaoAtual.value) {
    if (!formColoracao.nome.trim()) {
      erroFormColoracao.value = 'Informe o nome da coloração especial.';
      return;
    }
  } else if (!formColoracao.codigo.trim() || !formColoracao.nome.trim()) {
    erroFormColoracao.value = 'Informe o código e o nome da coloração especial.';
    return;
  }
  salvandoColoracao.value = true;
  erroFormColoracao.value = null;
  try {
    if (coloracaoAtual.value) {
      await catalogoService.atualizarColoracao(
        coloracaoAtual.value.id,
        { nome: formColoracao.nome },
        responsavel.value,
      );
    } else {
      await catalogoService.criarColoracao(
        {
          codigo: formColoracao.codigo,
          nome: formColoracao.nome,
        },
        responsavel.value,
      );
    }
    toast.success(coloracaoAtual.value ? 'Coloração especial atualizada.' : 'Coloração especial criada.');
    modalColoracaoAberto.value = false;
    await carregarColoracoes();
  } catch (erro) {
    erroFormColoracao.value = mensagemDeErro(erro);
  } finally {
    salvandoColoracao.value = false;
  }
}

async function alternarColoracao(item: ColoracaoEspecialItem): Promise<void> {
  alternandoColoracaoId.value = item.id;
  try {
    await catalogoService.alterarSituacaoColoracao(item.id, !item.ativo, responsavel.value);
    toast.success(
      item.ativo
        ? `Coloração especial “${item.nome}” desativada.`
        : `Coloração especial “${item.nome}” reativada.`,
    );
    await carregarColoracoes();
  } catch (erro) {
    toast.error(mensagemDeErro(erro));
  } finally {
    alternandoColoracaoId.value = null;
  }
}

let timerBuscaAnticorpos: ReturnType<typeof setTimeout> | null = null;
watch(buscaAnticorpos, () => {
  if (timerBuscaAnticorpos) clearTimeout(timerBuscaAnticorpos);
  timerBuscaAnticorpos = setTimeout(() => {
    void carregarAnticorpos();
  }, 200);
});
watch(mostrarDesativadosAnticorpos, () => {
  void carregarAnticorpos();
});

let timerBuscaColoracoes: ReturnType<typeof setTimeout> | null = null;
watch(buscaColoracoes, () => {
  if (timerBuscaColoracoes) clearTimeout(timerBuscaColoracoes);
  timerBuscaColoracoes = setTimeout(() => {
    void carregarColoracoes();
  }, 200);
});
watch(mostrarDesativadosColoracoes, () => {
  void carregarColoracoes();
});

onMounted(() => {
  void Promise.all([carregarAnticorpos(), carregarColoracoes()]);
});
</script>
