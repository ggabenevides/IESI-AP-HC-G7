<template>
  <div class="space-y-4">
    <router-link
      to="/ihq"
      class="focus-ring inline-flex items-center gap-1 rounded text-sm text-paper-primary-strong hover:underline"
    >
      <ArrowLeftIcon class="h-4 w-4" aria-hidden="true" /> Fila da IHQ
    </router-link>

    <LoadingIndicator v-if="carregando && !bancada" />
    <Alert v-else-if="erroCarga" variant="danger" title="Não foi possível abrir a bancada da IHQ">
      {{ erroCarga }}
    </Alert>

    <template v-else-if="bancada">
      <CabecalhoBancada :caso="bancada.caso">
        <template #acoes>
          <Button
            v-if="podeRejeitar"
            variant="danger-outline"
            size="sm"
            @click="ncAberta = true"
          >
            Rejeitar exame
          </Button>
        </template>
        <template #rodape>
          <div class="flex flex-wrap items-center gap-x-5 gap-y-2 text-sm">
            <div class="flex items-center gap-2">
              <span class="text-base font-extrabold text-gray-900 tabular-nums">
                {{ bancada.exame.codigoInternoIhq }}
              </span>
              <Badge :variant="STATUS_EXAME_IHQ[bancada.exame.status].variante" size="sm">
                {{ STATUS_EXAME_IHQ[bancada.exame.status].rotulo }}
              </Badge>
            </div>
            <span class="text-gray-600">
              AGHU IHQ {{ bancada.exame.solicitacaoAghuCodigo }} · Recebida em {{ formatarDataHora(bancada.exame.recebidaEm) }}
            </span>
            <span class="inline-flex items-center gap-1.5 text-gray-700">
              <span class="text-gray-500">Blocos disponíveis:</span>
              <strong v-if="bancada.blocosDisponiveis.length">
                {{ bancada.blocosDisponiveis.length }}
                {{ bancada.blocosDisponiveis.length === 1 ? 'bloco' : 'blocos' }}
              </strong>
              <Badge v-else variant="warning" size="sm">Aguardando blocos do HP</Badge>
            </span>
            <span v-if="bancada.exame.concluidaTecnicamenteEm" class="text-gray-600">
              Concluída em {{ formatarDataHora(bancada.exame.concluidaTecnicamenteEm) }}
            </span>
          </div>
        </template>
      </CabecalhoBancada>

      <NaoConformidadeBancada
        :show="ncAberta"
        etapa="IHQ"
        :identificador="bancada.exame.codigoInternoIhq"
        :registrar="store.registrarNaoConformidade"
        @close="ncAberta = false"
        @registrada="aposNaoConformidade"
      />

      <!-- Faixas contextuais -->
      <Alert
        v-if="bancada.exame.status === 'SOLICITADA'"
        variant="info"
        title="Exame aguardando chegada na bancada"
      >
        <p>Assuma o exame para registrar a execução da IHQ.</p>
        <Button size="sm" class="mt-2" :loading="assumindo" @click="assumir">Assumir na bancada</Button>
      </Alert>

      <Alert
        v-else-if="bancada.exame.status === 'RETORNADA_MICROSCOPIA' || bancada.exame.status === 'RESULTADO_REGISTRADO'"
        variant="success"
        title="IHQ concluída"
      >
        Execução técnica encerrada e liberada para leitura médica.
      </Alert>

      <Alert
        v-else-if="bancada.exame.status === 'CANCELADA'"
        variant="warning"
        :title="bancada.exame.impedimento ? 'Exame IHQ rejeitado' : 'Exame IHQ cancelado'"
      >
        <template v-if="bancada.exame.impedimento">
          <p>
            <strong>Motivo:</strong> {{ bancada.exame.impedimento.motivoRotulo }}
            <template v-if="bancada.exame.impedimento.justificativa">
              — {{ bancada.exame.impedimento.justificativa }}
            </template>
          </p>
          <p class="mt-1 text-xs">
            {{ bancada.exame.impedimento.registradoPor.nome }} · {{ formatarDataHora(bancada.exame.impedimento.registradoEm) }}
          </p>
        </template>
        <template v-else>
          Este exame foi cancelado e está disponível apenas para consulta.
        </template>
      </Alert>

      <!-- Card unificado: Execução da IHQ -->
      <Card>
        <h3 class="text-lg font-bold text-gray-800">Execução da IHQ</h3>

        <!-- CASO A: Exame assumido sem nenhuma rodada registrada -->
        <template v-if="bancada.editavel && bancada.rodadas.length === 0">
          <Alert v-if="!bancada.blocosDisponiveis.length" variant="warning" class="mt-3">
            O caso <span class="whitespace-nowrap">{{ bancada.caso.numeroInterno }}</span> ainda não possui blocos ativos disponíveis para iniciar a IHQ.
          </Alert>
          <form v-else class="mt-3 space-y-4" @submit.prevent="criarExecucaoInicial">
            <fieldset>
              <legend class="form-label">Via de execução *</legend>
              <div class="mt-1 flex flex-wrap gap-2">
                <label
                  class="inline-flex cursor-pointer items-center gap-2 rounded-md border px-3 py-1.5 text-sm font-semibold"
                  :class="
                    novaRodada.viaExecucao === 'INTERNA'
                      ? 'border-paper-primary bg-paper-primary/10 text-paper-primary-strong'
                      : 'border-gray-300 bg-gray-50 text-gray-700'
                  "
                >
                  <input
                    v-model="novaRodada.viaExecucao"
                    type="radio"
                    value="INTERNA"
                    class="text-paper-primary focus:ring-paper-primary"
                  />
                  Execução interna
                </label>
                <label
                  class="inline-flex cursor-pointer items-center gap-2 rounded-md border px-3 py-1.5 text-sm font-semibold"
                  :class="
                    novaRodada.viaExecucao === 'EXTERNA'
                      ? 'border-paper-warning bg-paper-warning-soft text-paper-warning-strong'
                      : 'border-gray-300 bg-gray-50 text-gray-700'
                  "
                >
                  <input
                    v-model="novaRodada.viaExecucao"
                    type="radio"
                    value="EXTERNA"
                    class="text-paper-primary focus:ring-paper-primary"
                  />
                  Envio para laboratório externo
                </label>
              </div>
            </fieldset>

            <div v-if="novaRodada.viaExecucao === 'EXTERNA'" class="max-w-xs">
              <label for="ihq-nova-rodada-envio" class="form-label">Data e hora de envio *</label>
              <input
                id="ihq-nova-rodada-envio"
                v-model="novaRodada.enviadaEm"
                type="datetime-local"
                required
                class="form-control"
                :disabled="ocupado !== null"
              />
            </div>

            <div>
              <p class="form-label">Blocos utilizados *</p>
              <div class="mt-1 flex flex-wrap gap-2">
                <label
                  v-for="bloco in bancada.blocosDisponiveis"
                  :key="bloco.codigo"
                  class="inline-flex cursor-pointer items-center gap-2 rounded-md border border-gray-300 bg-gray-50 px-3 py-1.5 text-sm"
                >
                  <input
                    v-model="novaRodada.blocosSelecionados"
                    type="checkbox"
                    :value="bloco.codigo"
                    class="rounded border-gray-300 text-paper-primary focus:ring-paper-primary"
                  />
                  <span class="font-semibold">{{ bloco.rotulo }}</span>
                  <span class="text-xs text-gray-500">({{ bloco.codigo }})</span>
                </label>
              </div>
            </div>

            <div>
              <label for="ihq-nova-rodada-anticorpo" class="form-label">Anticorpos *</label>
              <div class="flex flex-wrap items-center gap-2">
                <div class="w-72">
                  <SelectBusca
                    id="ihq-nova-rodada-anticorpo"
                    :model-value="null"
                    :opcoes="opcoesAnticorposDisponiveis(novaRodada.anticorpoIds)"
                    rotulo="Selecionar anticorpo"
                    placeholder="Selecionar anticorpo"
                    :disabled="ocupado !== null"
                    @update:model-value="(valor) => adicionarAnticorpoNovaRodada(Number(valor))"
                  />
                </div>
                <ul class="flex flex-wrap gap-1.5">
                  <li
                    v-for="id in novaRodada.anticorpoIds"
                    :key="id"
                    class="inline-flex items-center gap-1.5 rounded-full border border-gray-300 bg-gray-100 px-3 py-1 text-xs font-semibold text-gray-800"
                  >
                    {{ nomeAnticorpo(id) }}
                    <button
                      type="button"
                      class="focus-ring rounded-full text-gray-500 hover:text-paper-danger-strong"
                      :aria-label="`Remover ${nomeAnticorpo(id)}`"
                      @click="removerAnticorpoNovaRodada(id)"
                    >
                      <XMarkIcon class="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  </li>
                </ul>
              </div>
            </div>

            <div>
              <label for="ihq-nova-rodada-obs" class="form-label">Observação técnica</label>
              <input
                id="ihq-nova-rodada-obs"
                v-model="novaRodada.observacao"
                type="text"
                class="form-control"
                placeholder="Ex.: bateria inicial sobre bloco B"
              />
            </div>

            <div class="flex justify-end">
              <Button type="submit" :loading="ocupado === 'nova-rodada'" :disabled="ocupado !== null">
                {{ novaRodada.viaExecucao === 'EXTERNA' ? 'Registrar envio externo' : 'Iniciar execução interna' }}
              </Button>
            </div>
          </form>
        </template>

        <!-- CASO B: Rodada interna em execução -->
        <template v-else-if="bancada.editavel && rodadaAtiva && rodadaAtiva.viaExecucao === 'INTERNA' && rascunhos[rodadaAtiva.id]">
          <div class="mt-3 space-y-4">
            <div class="flex flex-wrap items-center justify-between gap-2 text-xs text-gray-500">
              <div class="flex flex-wrap items-center gap-2">
                <Badge variant="info" size="sm">Execução interna</Badge>
                <Badge :variant="STATUS_RODADA_IHQ[rodadaAtiva.status].variante" size="sm">
                  {{ STATUS_RODADA_IHQ[rodadaAtiva.status].rotulo }}
                </Badge>
              </div>
              <span v-if="rodadaAtiva.iniciadaEm">Iniciada em {{ formatarDataHora(rodadaAtiva.iniciadaEm) }}</span>
            </div>

            <div>
              <p class="form-label">Blocos utilizados *</p>
              <div class="mt-1 flex flex-wrap gap-2">
                <label
                  v-for="bloco in bancada.blocosDisponiveis"
                  :key="bloco.codigo"
                  class="inline-flex cursor-pointer items-center gap-2 rounded-md border border-gray-300 bg-white px-3 py-1.5 text-sm"
                >
                  <input
                    v-model="rascunhos[rodadaAtiva.id].blocosSelecionados"
                    type="checkbox"
                    :value="bloco.codigo"
                    class="rounded border-gray-300 text-paper-primary focus:ring-paper-primary"
                  />
                  <span class="font-semibold">{{ bloco.rotulo }}</span>
                  <span class="text-xs text-gray-500">({{ bloco.codigo }})</span>
                </label>
              </div>
            </div>

            <div>
              <div class="mb-2 flex flex-wrap items-end justify-between gap-2">
                <p class="form-label mb-0">Anticorpos *</p>
                <div class="w-64">
                  <SelectBusca
                    :id="`ihq-add-anticorpo-${rodadaAtiva.id}`"
                    :model-value="null"
                    :opcoes="opcoesAnticorposDisponiveis(rascunhos[rodadaAtiva.id].anticorpos.map((a) => a.anticorpoId))"
                    rotulo="Acrescentar anticorpo"
                    placeholder="Acrescentar anticorpo"
                    :disabled="ocupado !== null"
                    @update:model-value="(valor) => adicionarAnticorpoRascunho(rodadaAtiva!.id, Number(valor))"
                  />
                </div>
              </div>

              <ul class="space-y-2">
                <li
                  v-for="item in rascunhos[rodadaAtiva.id].anticorpos"
                  :key="item.anticorpoId"
                  class="grid grid-cols-[1fr_auto] items-center gap-2 rounded-md border border-gray-200 bg-gray-50 p-3 sm:flex sm:flex-row"
                >
                  <!-- No celular: nome e "remover" na 1ª linha; status e nota abaixo, na largura toda. -->
                  <div class="min-w-28">
                    <span class="font-bold text-gray-900">{{ item.nome }}</span>
                  </div>
                  <div class="col-span-2 sm:w-40">
                    <SelectBusca
                      :id="`ihq-status-anticorpo-${rodadaAtiva.id}-${item.anticorpoId}`"
                      v-model="item.status"
                      :opcoes="opcoesStatusAnticorpo"
                      :rotulo="`Status do anticorpo ${item.nome}`"
                      :disabled="ocupado !== null"
                    />
                  </div>
                  <input
                    v-model="item.observacaoTecnica"
                    type="text"
                    :aria-label="`Nota técnica para ${item.nome}`"
                    class="form-control col-span-2 flex-1"
                    placeholder="Nota técnica (ex.: controle adequado, tecido escasso)"
                  />
                  <button
                    type="button"
                    class="focus-ring col-start-2 row-start-1 inline-flex items-center justify-center rounded-md p-2 text-gray-500 hover:bg-gray-200 hover:text-paper-danger-strong"
                    :aria-label="`Remover ${item.nome}`"
                    :disabled="rascunhos[rodadaAtiva.id].anticorpos.length <= 1 || ocupado !== null"
                    @click="removerAnticorpoRascunho(rodadaAtiva!.id, item.anticorpoId)"
                  >
                    <XMarkIcon class="h-4 w-4" aria-hidden="true" />
                  </button>
                </li>
              </ul>
            </div>

            <div>
              <label :for="`ihq-obs-rodada-${rodadaAtiva.id}`" class="form-label">Observação técnica</label>
              <textarea
                :id="`ihq-obs-rodada-${rodadaAtiva.id}`"
                v-model="rascunhos[rodadaAtiva.id].observacao"
                rows="2"
                class="form-control"
                placeholder="Ex.: controles positivos adequados"
              ></textarea>
            </div>

            <div v-if="authStore.hasPermission('ihq:concluir')" class="flex justify-end">
              <Button
                :loading="ocupado === `concluir-${rodadaAtiva.id}`"
                :disabled="ocupado !== null"
                @click="concluirFluxoInterno(rodadaAtiva.id)"
              >
                Concluir IHQ
              </Button>
            </div>
          </div>
        </template>

        <!-- CASO C: Rodada externa aguardando resultado (ex.: IH-0002/26) -->
        <template v-else-if="bancada.editavel && rodadaAtiva && rodadaAtiva.viaExecucao === 'EXTERNA' && rodadaAtiva.status === 'AGUARDANDO_RESULTADO' && retornosExternos[rodadaAtiva.id]">
          <div class="mt-3 space-y-4">
            <div class="rounded-md border border-gray-200 bg-gray-50 p-3 text-sm">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <div class="flex flex-wrap items-center gap-2">
                  <Badge variant="warning" size="sm">Laboratório externo</Badge>
                  <Badge :variant="STATUS_RODADA_IHQ[rodadaAtiva.status].variante" size="sm">
                    {{ STATUS_RODADA_IHQ[rodadaAtiva.status].rotulo }}
                  </Badge>
                  <span v-if="rodadaAtiva.laboratorioExternoNome" class="text-xs text-gray-600">
                    · {{ rodadaAtiva.laboratorioExternoNome }}
                  </span>
                </div>
                <span v-if="rodadaAtiva.enviadaEm" class="text-xs text-gray-500">
                  Enviada em {{ formatarDataHora(rodadaAtiva.enviadaEm) }}
                </span>
              </div>
              <div class="mt-2 flex flex-wrap gap-x-6 gap-y-1 text-gray-700">
                <span><strong>Blocos:</strong> {{ rodadaAtiva.blocosSelecionados.join(', ') || '—' }}</span>
                <span><strong>Anticorpos:</strong> {{ rodadaAtiva.anticorpos.map((a) => a.nome).join(', ') || '—' }}</span>
              </div>
              <p v-if="rodadaAtiva.observacao" class="mt-1 text-xs text-gray-600">
                {{ rodadaAtiva.observacao }}
              </p>
            </div>

            <form
              class="space-y-3 rounded-md border border-gray-200 bg-white p-4"
              @submit.prevent="registrarRetornoEConcluir(rodadaAtiva.id)"
            >
              <h4 class="font-bold text-gray-900">Registrar retorno externo (PDF)</h4>
              <Alert variant="info">
                Anexar o PDF aqui não substitui o anexo oficial no AGHU.
              </Alert>

              <div class="grid gap-3 sm:grid-cols-2">
                <div>
                  <label :for="`ihq-retorno-data-${rodadaAtiva.id}`" class="form-label">Data e hora de recebimento *</label>
                  <input
                    :id="`ihq-retorno-data-${rodadaAtiva.id}`"
                    v-model="retornosExternos[rodadaAtiva.id].recebidaEm"
                    type="datetime-local"
                    required
                    class="form-control"
                    :disabled="ocupado !== null"
                  />
                </div>
                <div>
                  <label :for="`ihq-retorno-pdf-${rodadaAtiva.id}`" class="form-label">Arquivo PDF *</label>
                  <input
                    :id="`ihq-retorno-pdf-${rodadaAtiva.id}`"
                    type="file"
                    accept="application/pdf,.pdf"
                    required
                    class="block w-full rounded-md border border-gray-300 bg-white text-sm text-gray-700 shadow-sm file:mr-3 file:cursor-pointer file:rounded-l-md file:border-0 file:border-r file:border-gray-300 file:bg-gray-100 file:px-3 file:py-2 file:text-sm file:font-semibold file:text-gray-800 hover:file:bg-gray-200 focus:border-paper-primary focus:outline-none focus:ring-1 focus:ring-paper-primary"
                    :disabled="ocupado !== null"
                    @change="(e) => selecionarArquivoRetorno(rodadaAtiva!.id, e)"
                  />
                </div>
              </div>

              <div>
                <label :for="`ihq-retorno-obs-${rodadaAtiva.id}`" class="form-label">Observação do retorno</label>
                <input
                  :id="`ihq-retorno-obs-${rodadaAtiva.id}`"
                  v-model="retornosExternos[rodadaAtiva.id].observacao"
                  type="text"
                  class="form-control"
                  placeholder="Ex.: resultado externo conferido na recepção da IHQ"
                  :disabled="ocupado !== null"
                />
              </div>

              <div class="flex justify-end">
                <!-- No celular o botão ocupa a largura dos campos; a partir de sm, só a do texto. -->
                <Button
                  type="submit"
                  class="w-full sm:w-auto"
                  :loading="ocupado === `retorno-${rodadaAtiva.id}`"
                  :disabled="ocupado !== null"
                >
                  Registrar retorno e concluir IHQ
                </Button>
              </div>
            </form>
          </div>
        </template>

        <!-- CASO D: Exame editável com rodada(s) já concluída(s) (ex.: RESULTADO_RECEBIDO ainda não concluído tecnicamente) -->
        <template v-else-if="bancada.editavel && ultimaRodada">
          <div class="mt-3 space-y-4">
            <section class="rounded-md border border-gray-200 bg-gray-50 p-4">
              <header class="flex flex-wrap items-center justify-between gap-2">
                <div class="flex flex-wrap items-center gap-2">
                  <Badge :variant="ultimaRodada.viaExecucao === 'INTERNA' ? 'info' : 'warning'" size="sm">
                    {{ ultimaRodada.viaExecucao === 'INTERNA' ? 'Execução interna' : 'Laboratório externo' }}
                  </Badge>
                  <Badge :variant="STATUS_RODADA_IHQ[ultimaRodada.status].variante" size="sm">
                    {{ STATUS_RODADA_IHQ[ultimaRodada.status].rotulo }}
                  </Badge>
                  <span v-if="ultimaRodada.laboratorioExternoNome" class="text-xs text-gray-600">
                    · {{ ultimaRodada.laboratorioExternoNome }}
                  </span>
                </div>
                <span class="text-xs text-gray-500">
                  <template v-if="ultimaRodada.viaExecucao === 'EXTERNA' && ultimaRodada.enviadaEm">
                    Enviada {{ formatarDataHora(ultimaRodada.enviadaEm) }}
                  </template>
                  <template v-else-if="ultimaRodada.iniciadaEm">
                    Iniciada {{ formatarDataHora(ultimaRodada.iniciadaEm) }}
                  </template>
                  <template v-if="ultimaRodada.recebidaEm"> · Recebida {{ formatarDataHora(ultimaRodada.recebidaEm) }}</template>
                  <template v-if="ultimaRodada.concluidaEm"> · Concluída {{ formatarDataHora(ultimaRodada.concluidaEm) }}</template>
                </span>
              </header>

              <p class="mt-2 text-sm text-gray-700">
                <strong>Blocos:</strong> {{ ultimaRodada.blocosSelecionados.join(', ') || 'Não informados' }}
              </p>

              <ul class="mt-2 flex flex-wrap gap-2">
                <li
                  v-for="item in ultimaRodada.anticorpos"
                  :key="item.id"
                  class="rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm"
                >
                  <span class="font-bold text-gray-900">{{ item.nome }}</span>
                  <span class="ml-1.5 text-xs text-gray-500">{{ STATUS_ANTICORPO_RODADA[item.status] }}</span>
                  <span v-if="item.observacaoTecnica" class="block text-xs text-gray-600">{{ item.observacaoTecnica }}</span>
                </li>
              </ul>

              <p v-if="ultimaRodada.observacao" class="mt-2 text-sm text-gray-600">
                <strong>Observação:</strong> {{ ultimaRodada.observacao }}
              </p>

              <div v-if="(ultimaRodada.documentos?.length ?? 0) > 0" class="mt-3 rounded-md border border-gray-200 bg-white p-3">
                <p class="text-xs font-bold uppercase text-gray-500">Resultado externo anexado (PDF)</p>
                <ul class="mt-2 space-y-2">
                  <li
                    v-for="doc in ultimaRodada.documentos"
                    :key="doc.id"
                    class="flex flex-wrap items-center justify-between gap-2 text-sm"
                  >
                    <div class="flex min-w-0 items-center gap-2">
                      <DocumentArrowDownIcon class="h-4 w-4 shrink-0 text-paper-primary-strong" aria-hidden="true" />
                      <span class="truncate font-semibold text-gray-900">{{ doc.nomeArquivo }}</span>
                      <span v-if="doc.tamanhoBytes" class="text-xs text-gray-500">
                        ({{ formatarTamanhoArquivo(doc.tamanhoBytes) }})
                      </span>
                      <span class="text-xs text-gray-500">· {{ formatarDataHora(doc.enviadoEm) }}</span>
                    </div>
                    <Button
                      v-if="authStore.hasPermission('documentos:consultar')"
                      size="sm"
                      variant="secondary"
                      :loading="ocupado === `pdf-${doc.id}`"
                      :disabled="ocupado !== null"
                      @click="abrirPdf(doc)"
                    >
                      Abrir PDF
                    </Button>
                  </li>
                </ul>
              </div>
            </section>

            <div v-if="authStore.hasPermission('ihq:concluir')" class="flex justify-end">
              <Button
                :loading="ocupado === 'conclusao-exame'"
                :disabled="ocupado !== null"
                @click="concluirEtapaTecnica(ultimaRodada.observacao ?? null)"
              >
                Concluir IHQ
              </Button>
            </div>
          </div>
        </template>

        <!-- Modo somente leitura (exame SOLICITADA sem rodadas, RETORNADA_MICROSCOPIA, RESULTADO_REGISTRADO ou CANCELADA) -->
        <template v-else-if="!bancada.editavel">
          <p
            v-if="bancada.rodadas.length === 0 && !observacaoConsolidada"
            class="mt-3 rounded-md border border-dashed border-gray-300 p-4 text-sm text-gray-500"
          >
            Nenhuma execução registrada.
          </p>
          <p
            v-if="observacaoConsolidada && !rodadaJaExibeObservacaoConsolidada"
            class="mt-3 rounded-md border border-gray-200 bg-gray-50 p-3 text-sm text-gray-800"
          >
            <strong>Observação técnica:</strong> {{ observacaoConsolidada }}
          </p>
        </template>

        <!-- Histórico compacto de rodadas (todas quando !editavel, ou rodadas anteriores quando editavel) -->
        <div
          v-if="rodadasSomenteLeitura.length > 0"
          class="mt-4 space-y-3"
          :class="bancada.editavel ? 'border-t border-gray-200 pt-4' : ''"
        >
          <p v-if="bancada.editavel" class="text-xs font-bold uppercase text-gray-500">
            Rodadas anteriores
          </p>
          <section
            v-for="rodada in rodadasSomenteLeitura"
            :key="rodada.id"
            class="rounded-md border border-gray-200 bg-gray-50 p-3.5"
          >
            <header class="flex flex-wrap items-center justify-between gap-2">
              <div class="flex flex-wrap items-center gap-2">
                <h4 v-if="bancada.rodadas.length > 1" class="text-sm font-bold text-gray-900">
                  Rodada {{ rodada.numeroRodada }}
                </h4>
                <Badge :variant="rodada.viaExecucao === 'INTERNA' ? 'info' : 'warning'" size="sm">
                  {{ rodada.viaExecucao === 'INTERNA' ? 'Execução interna' : 'Laboratório externo' }}
                </Badge>
                <Badge :variant="STATUS_RODADA_IHQ[rodada.status].variante" size="sm">
                  {{ STATUS_RODADA_IHQ[rodada.status].rotulo }}
                </Badge>
                <span v-if="rodada.laboratorioExternoNome" class="text-xs text-gray-600">
                  · {{ rodada.laboratorioExternoNome }}
                </span>
              </div>
              <span class="text-xs text-gray-500">
                <template v-if="rodada.viaExecucao === 'EXTERNA' && rodada.enviadaEm">
                  Enviada {{ formatarDataHora(rodada.enviadaEm) }}
                </template>
                <template v-else-if="rodada.iniciadaEm">
                  Iniciada {{ formatarDataHora(rodada.iniciadaEm) }}
                </template>
                <template v-if="rodada.recebidaEm"> · Recebida {{ formatarDataHora(rodada.recebidaEm) }}</template>
                <template v-if="rodada.concluidaEm"> · Concluída {{ formatarDataHora(rodada.concluidaEm) }}</template>
              </span>
            </header>

            <p class="mt-2 text-sm text-gray-700">
              <strong>Blocos:</strong> {{ rodada.blocosSelecionados.join(', ') || 'Não informados' }}
            </p>

            <ul class="mt-2 flex flex-wrap gap-2">
              <li
                v-for="item in rodada.anticorpos"
                :key="item.id"
                class="rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm"
              >
                <span class="font-bold text-gray-900">{{ item.nome }}</span>
                <span class="ml-1.5 text-xs text-gray-500">{{ STATUS_ANTICORPO_RODADA[item.status] }}</span>
                <span v-if="item.observacaoTecnica" class="block text-xs text-gray-600">
                  {{ item.observacaoTecnica }}
                </span>
              </li>
            </ul>

            <p v-if="rodada.observacao" class="mt-2 text-sm text-gray-600">
              <strong>Observação:</strong> {{ rodada.observacao }}
            </p>

            <div v-if="(rodada.documentos?.length ?? 0) > 0" class="mt-3 rounded-md border border-gray-200 bg-white p-3">
              <p class="text-xs font-bold uppercase text-gray-500">Resultado externo anexado (PDF)</p>
              <ul class="mt-2 space-y-2">
                <li
                  v-for="doc in rodada.documentos"
                  :key="doc.id"
                  class="flex flex-wrap items-center justify-between gap-2 text-sm"
                >
                  <div class="flex min-w-0 items-center gap-2">
                    <DocumentArrowDownIcon class="h-4 w-4 shrink-0 text-paper-primary-strong" aria-hidden="true" />
                    <span class="truncate font-semibold text-gray-900">{{ doc.nomeArquivo }}</span>
                    <span v-if="doc.tamanhoBytes" class="text-xs text-gray-500">
                      ({{ formatarTamanhoArquivo(doc.tamanhoBytes) }})
                    </span>
                    <span class="text-xs text-gray-500">· {{ formatarDataHora(doc.enviadoEm) }}</span>
                  </div>
                  <Button
                    v-if="authStore.hasPermission('documentos:consultar')"
                    size="sm"
                    variant="secondary"
                    :loading="ocupado === `pdf-${doc.id}`"
                    :disabled="ocupado !== null"
                    @click="abrirPdf(doc)"
                  >
                    Abrir PDF
                  </Button>
                </li>
              </ul>
            </div>
          </section>
        </div>
      </Card>

      <Alert v-if="erroAcao" variant="danger">{{ erroAcao }}</Alert>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue';
import { useToast } from 'vue-toastification';
import { ArrowLeftIcon, DocumentArrowDownIcon, XMarkIcon } from '@heroicons/vue/24/outline';
import Alert from '../../components/Alert.vue';
import Badge from '../../components/Badge.vue';
import Button from '../../components/Button.vue';
import Card from '../../components/Card.vue';
import LoadingIndicator from '../../components/LoadingIndicator.vue';
import SelectBusca from '../../components/SelectBusca.vue';
import CabecalhoBancada from '../../components/ap/bancada/CabecalhoBancada.vue';
import NaoConformidadeBancada from '../../components/ap/bancada/NaoConformidadeBancada.vue';
import {
  STATUS_ANTICORPO_RODADA,
  STATUS_EXAME_IHQ,
  STATUS_RODADA_IHQ,
} from '../../constants/ap';
import { abrirBlobPdf, formatarDataHora, formatarTamanhoArquivo } from '../../helpers/formato';
import { mensagemDeErro } from '../../services/ap';
import { useAuthStore } from '../../stores/auth';
import { useIhqStore } from '../../stores/ihq';
import type { AnticorpoRodadaResumo, DocumentoClinico, RodadaIhqResumo } from '../../types/ap';

interface RascunhoAnticorpo {
  anticorpoId: number;
  nome: string;
  disponibilidadeVerificada: 'INTERNO' | 'EXTERNO';
  status: AnticorpoRodadaResumo['status'];
  observacaoTecnica: string;
}

interface RascunhoRodada {
  blocosSelecionados: string[];
  observacao: string;
  anticorpos: RascunhoAnticorpo[];
}

interface RascunhoRetornoExterno {
  recebidaEm: string;
  observacao: string;
  arquivo: File | null;
}

function agoraLocalInput(): string {
  const agora = new Date();
  const deslocado = new Date(agora.getTime() - agora.getTimezoneOffset() * 60_000);
  return deslocado.toISOString().slice(0, 16);
}

const props = defineProps<{ numero: string }>();

const store = useIhqStore();
const authStore = useAuthStore();
const toast = useToast();

const carregando = ref(false);
const erroCarga = ref<string | null>(null);
const erroAcao = ref<string | null>(null);
const assumindo = ref(false);
const ncAberta = ref(false);
const ocupado = ref<string | null>(null);

const rascunhos = reactive<Record<number, RascunhoRodada>>({});
const retornosExternos = reactive<Record<number, RascunhoRetornoExterno>>({});
const novaRodada = reactive<{
  viaExecucao: 'INTERNA' | 'EXTERNA';
  enviadaEm: string;
  blocosSelecionados: string[];
  anticorpoIds: number[];
  observacao: string;
}>({
  viaExecucao: 'INTERNA',
  enviadaEm: agoraLocalInput(),
  blocosSelecionados: [],
  anticorpoIds: [],
  observacao: '',
});

const bancada = computed(() => store.bancada);
const podeRejeitar = computed(
  () =>
    Boolean(
      bancada.value &&
        !['CANCELADA', 'RETORNADA_MICROSCOPIA', 'RESULTADO_REGISTRADO'].includes(bancada.value.exame.status) &&
        authStore.hasPermission('ihq:registrar'),
    ),
);

const RODADAS_ABERTAS: RodadaIhqResumo['status'][] = ['PLANEJADA', 'EM_EXECUCAO', 'AGUARDANDO_RESULTADO'];

const rodadaAtiva = computed<RodadaIhqResumo | null>(
  () => (bancada.value?.rodadas ?? []).find((r) => RODADAS_ABERTAS.includes(r.status)) ?? null,
);

const ultimaRodada = computed<RodadaIhqResumo | null>(() => {
  const lista = bancada.value?.rodadas ?? [];
  return lista.length ? lista[lista.length - 1] : null;
});

/** Rodadas exibidas em modo somente leitura: todas quando exame encerrado, ou apenas as anteriores à rodada em foco quando editável. */
const rodadasSomenteLeitura = computed<RodadaIhqResumo[]>(() => {
  const lista = bancada.value?.rodadas ?? [];
  if (!bancada.value?.editavel) return lista;
  const focoId = rodadaAtiva.value?.id ?? ultimaRodada.value?.id ?? null;
  return focoId === null ? [] : lista.filter((r) => r.id !== focoId);
});

const observacaoConsolidada = computed(
  () => (bancada.value?.exame.observacaoTecnica || bancada.value?.exame.resultadoTecnico || '').trim() || null,
);

const rodadaJaExibeObservacaoConsolidada = computed(() => {
  if (!observacaoConsolidada.value) return false;
  return (bancada.value?.rodadas ?? []).some((r) => (r.observacao ?? '').trim() === observacaoConsolidada.value);
});

const opcoesStatusAnticorpo = (Object.keys(STATUS_ANTICORPO_RODADA) as AnticorpoRodadaResumo['status'][]).map(
  (valor) => ({ valor, rotulo: STATUS_ANTICORPO_RODADA[valor] }),
);

function nomeAnticorpo(id: number): string {
  return bancada.value?.catalogoAnticorpos.find((a) => a.id === id)?.nome ?? `#${id}`;
}

function opcoesAnticorposDisponiveis(jaSelecionados: number[]): { valor: number; rotulo: string }[] {
  const set = new Set(jaSelecionados);
  return (bancada.value?.catalogoAnticorpos ?? [])
    .filter((a) => a.ativo && !set.has(a.id))
    .map((a) => ({ valor: a.id, rotulo: a.nome }));
}

function sincronizarRascunhos(): void {
  for (const chave of Object.keys(rascunhos)) {
    delete rascunhos[Number(chave)];
  }
  for (const chave of Object.keys(retornosExternos)) {
    delete retornosExternos[Number(chave)];
  }
  if (!bancada.value) return;
  for (const rodada of bancada.value.rodadas) {
    if (bancada.value.editavel && rodada.viaExecucao === 'INTERNA' && RODADAS_ABERTAS.includes(rodada.status)) {
      rascunhos[rodada.id] = {
        blocosSelecionados: [...rodada.blocosSelecionados],
        observacao: rodada.observacao ?? bancada.value.exame.observacaoTecnica ?? '',
        anticorpos: rodada.anticorpos.map((a) => ({
          anticorpoId: a.anticorpoId,
          nome: a.nome,
          disponibilidadeVerificada: a.disponibilidadeVerificada,
          status: a.status,
          observacaoTecnica: a.observacaoTecnica ?? '',
        })),
      };
    }
    if (bancada.value.editavel && rodada.viaExecucao === 'EXTERNA' && rodada.status === 'AGUARDANDO_RESULTADO') {
      retornosExternos[rodada.id] = {
        recebidaEm: agoraLocalInput(),
        observacao: '',
        arquivo: null,
      };
    }
  }
  if (!novaRodada.blocosSelecionados.length && bancada.value.blocosDisponiveis.length === 1) {
    novaRodada.blocosSelecionados = [bancada.value.blocosDisponiveis[0].codigo];
  }
}

async function recarregar(): Promise<void> {
  carregando.value = true;
  erroCarga.value = null;
  erroAcao.value = null;
  novaRodada.viaExecucao = 'INTERNA';
  novaRodada.enviadaEm = agoraLocalInput();
  novaRodada.blocosSelecionados = [];
  novaRodada.anticorpoIds = [];
  novaRodada.observacao = '';
  try {
    await store.abrirBancada(props.numero);
    sincronizarRascunhos();
  } catch (erro) {
    erroCarga.value = mensagemDeErro(erro);
  } finally {
    carregando.value = false;
  }
}

async function assumir(): Promise<void> {
  assumindo.value = true;
  erroAcao.value = null;
  try {
    await store.registrarChegada(props.numero);
    toast.success(`Exame ${props.numero} assumido na bancada da IHQ.`);
    await recarregar();
  } catch (erro) {
    erroAcao.value = mensagemDeErro(erro);
    toast.error(erroAcao.value);
  } finally {
    assumindo.value = false;
  }
}

function adicionarAnticorpoRascunho(rodadaId: number, anticorpoId: number): void {
  const rascunho = rascunhos[rodadaId];
  if (!rascunho || !anticorpoId) return;
  if (rascunho.anticorpos.some((a) => a.anticorpoId === anticorpoId)) return;
  rascunho.anticorpos.push({
    anticorpoId,
    nome: nomeAnticorpo(anticorpoId),
    disponibilidadeVerificada: 'INTERNO',
    status: 'SOLICITADO',
    observacaoTecnica: '',
  });
}

function removerAnticorpoRascunho(rodadaId: number, anticorpoId: number): void {
  const rascunho = rascunhos[rodadaId];
  if (!rascunho || rascunho.anticorpos.length <= 1) return;
  rascunho.anticorpos = rascunho.anticorpos.filter((a) => a.anticorpoId !== anticorpoId);
}

function adicionarAnticorpoNovaRodada(anticorpoId: number): void {
  if (!anticorpoId || novaRodada.anticorpoIds.includes(anticorpoId)) return;
  novaRodada.anticorpoIds.push(anticorpoId);
}

function removerAnticorpoNovaRodada(anticorpoId: number): void {
  novaRodada.anticorpoIds = novaRodada.anticorpoIds.filter((id) => id !== anticorpoId);
}

async function criarExecucaoInicial(): Promise<void> {
  if (!bancada.value) return;
  erroAcao.value = null;
  if (!novaRodada.blocosSelecionados.length) {
    erroAcao.value = 'Selecione ao menos um bloco do caso.';
    toast.error(erroAcao.value);
    return;
  }
  if (!novaRodada.anticorpoIds.length) {
    erroAcao.value = 'Selecione ao menos um anticorpo.';
    toast.error(erroAcao.value);
    return;
  }
  if (novaRodada.viaExecucao === 'EXTERNA' && !novaRodada.enviadaEm.trim()) {
    erroAcao.value = 'Informe a data e hora de envio.';
    toast.error(erroAcao.value);
    return;
  }
  ocupado.value = 'nova-rodada';
  try {
    const enviadaExterna = novaRodada.viaExecucao === 'EXTERNA';
    if (enviadaExterna) {
      await store.criarRodadaExterna({
        codigoInternoIhq: bancada.value.exame.codigoInternoIhq,
        blocosSelecionados: [...novaRodada.blocosSelecionados],
        anticorpoIds: [...novaRodada.anticorpoIds],
        enviadaEm: new Date(novaRodada.enviadaEm).toISOString(),
        observacao: novaRodada.observacao.trim() || null,
      });
    } else {
      await store.criarRodada({
        codigoInternoIhq: bancada.value.exame.codigoInternoIhq,
        blocosSelecionados: [...novaRodada.blocosSelecionados],
        anticorpoIds: [...novaRodada.anticorpoIds],
        observacao: novaRodada.observacao.trim() || null,
      });
    }
    novaRodada.anticorpoIds = [];
    novaRodada.observacao = '';
    novaRodada.enviadaEm = agoraLocalInput();
    sincronizarRascunhos();
    toast.success(enviadaExterna ? 'Envio para laboratório externo registrado.' : 'Execução interna iniciada.');
  } catch (erro) {
    erroAcao.value = mensagemDeErro(erro);
    toast.error(erroAcao.value);
  } finally {
    ocupado.value = null;
  }
}

function selecionarArquivoRetorno(rodadaId: number, evento: Event): void {
  const input = evento.target as HTMLInputElement | null;
  if (!retornosExternos[rodadaId]) return;
  retornosExternos[rodadaId].arquivo = input?.files?.[0] ?? null;
}

async function registrarRetornoEConcluir(rodadaId: number): Promise<void> {
  if (!bancada.value || !retornosExternos[rodadaId]) return;
  const form = retornosExternos[rodadaId];
  const codigoIhq = bancada.value.exame.codigoInternoIhq;
  const obsAnterior = rodadaAtiva.value?.observacao ?? null;
  erroAcao.value = null;
  if (!form.recebidaEm.trim()) {
    erroAcao.value = 'Informe a data e hora de recebimento.';
    toast.error(erroAcao.value);
    return;
  }
  if (!form.arquivo) {
    erroAcao.value = 'Selecione o arquivo PDF do resultado externo.';
    toast.error(erroAcao.value);
    return;
  }
  const obs = form.observacao.trim() || null;
  ocupado.value = `retorno-${rodadaId}`;
  try {
    await store.registrarRetornoExterno({
      codigoInternoIhq: codigoIhq,
      rodadaId,
      recebidaEm: new Date(form.recebidaEm).toISOString(),
      observacao: obs,
      arquivo: form.arquivo,
    });
    if (authStore.hasPermission('ihq:concluir')) {
      await store.concluirExame({
        codigoInternoIhq: codigoIhq,
        observacaoTecnica: obs ?? obsAnterior,
      });
      toast.success(`Retorno registrado e IHQ ${codigoIhq} concluída.`);
    } else {
      toast.success('Retorno externo registrado.');
    }
  } catch (erro) {
    erroAcao.value = mensagemDeErro(erro);
    toast.error(erroAcao.value);
  } finally {
    sincronizarRascunhos();
    ocupado.value = null;
  }
}

async function abrirPdf(doc: DocumentoClinico): Promise<void> {
  erroAcao.value = null;
  ocupado.value = `pdf-${doc.id}`;
  try {
    const blob = await store.baixarDocumento(doc.id);
    abrirBlobPdf(blob, doc.nomeArquivo);
  } catch (erro) {
    erroAcao.value = mensagemDeErro(erro, 'Não foi possível abrir o arquivo PDF.');
    toast.error(erroAcao.value);
  } finally {
    ocupado.value = null;
  }
}

async function concluirFluxoInterno(rodadaId: number): Promise<void> {
  if (!bancada.value || !rascunhos[rodadaId]) return;
  const rascunho = rascunhos[rodadaId];
  const codigoIhq = bancada.value.exame.codigoInternoIhq;
  erroAcao.value = null;

  if (!rascunho.blocosSelecionados.length) {
    erroAcao.value = 'Selecione ao menos um bloco utilizado.';
    toast.error(erroAcao.value);
    return;
  }
  const pendentes = rascunho.anticorpos.filter(
    (a) => a.status === 'SOLICITADO' || a.status === 'PENDENTE',
  );
  if (pendentes.length) {
    erroAcao.value = `Defina o status técnico antes de concluir: ${pendentes.map((a) => a.nome).join(', ')}.`;
    toast.error(erroAcao.value);
    return;
  }
  if (!rascunho.anticorpos.some((a) => a.status === 'EXECUTADO')) {
    erroAcao.value = 'Marque ao menos um anticorpo como Executado para concluir a IHQ.';
    toast.error(erroAcao.value);
    return;
  }

  const obs = rascunho.observacao.trim() || null;
  ocupado.value = `concluir-${rodadaId}`;
  try {
    await store.atualizarRodada({
      codigoInternoIhq: codigoIhq,
      rodadaId,
      blocosSelecionados: [...rascunho.blocosSelecionados],
      observacao: obs,
      anticorpos: rascunho.anticorpos.map((a) => ({
        anticorpoId: a.anticorpoId,
        status: a.status,
        observacaoTecnica: a.observacaoTecnica.trim() || null,
      })),
    });
    await store.concluirRodada({
      codigoInternoIhq: codigoIhq,
      rodadaId,
      observacao: obs,
    });
    await store.concluirExame({
      codigoInternoIhq: codigoIhq,
      observacaoTecnica: obs,
    });
    toast.success(`IHQ ${codigoIhq} concluída.`);
  } catch (erro) {
    erroAcao.value = mensagemDeErro(erro);
    toast.error(erroAcao.value);
  } finally {
    sincronizarRascunhos();
    ocupado.value = null;
  }
}

async function concluirEtapaTecnica(observacaoTecnica: string | null): Promise<void> {
  if (!bancada.value) return;
  const codigoIhq = bancada.value.exame.codigoInternoIhq;
  erroAcao.value = null;
  ocupado.value = 'conclusao-exame';
  try {
    await store.concluirExame({
      codigoInternoIhq: codigoIhq,
      observacaoTecnica,
    });
    sincronizarRascunhos();
    toast.success(`IHQ ${codigoIhq} concluída.`);
  } catch (erro) {
    erroAcao.value = mensagemDeErro(erro);
    toast.error(erroAcao.value);
  } finally {
    ocupado.value = null;
  }
}

async function aposNaoConformidade(): Promise<void> {
  ncAberta.value = false;
  toast.success(`IHQ ${props.numero} rejeitada. O caso HP permanece inalterado.`);
  sincronizarRascunhos();
}

watch(() => props.numero, recarregar, { immediate: true });
</script>
