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
      <CabecalhoBancada :caso="bancada.caso" />

      <div
        v-if="!['CANCELADA', 'RETORNADA_MICROSCOPIA', 'RESULTADO_REGISTRADO'].includes(bancada.exame.status) && authStore.hasPermission('ihq:registrar')"
        class="flex justify-end"
      >
        <Button variant="secondary" size="sm" @click="ncAberta = true">Rejeitar exame / Não conformidade</Button>
      </div>
      <NaoConformidadeBancada
        :show="ncAberta"
        etapa="IHQ"
        :identificador="bancada.exame.codigoInternoIhq"
        :registrar="store.registrarNaoConformidade"
        @close="ncAberta = false"
        @registrada="aposNaoConformidade"
      />

      <!-- Resumo do exame IHQ -->
      <Card>
        <div class="flex flex-wrap items-center gap-3">
          <h3 class="text-xl font-extrabold text-gray-900 tabular-nums">
            {{ bancada.exame.codigoInternoIhq }}
          </h3>
          <Badge :variant="STATUS_EXAME_IHQ[bancada.exame.status].variante" size="md">
            {{ STATUS_EXAME_IHQ[bancada.exame.status].rotulo }}
          </Badge>
          <span class="text-sm text-gray-500">
            AGHU IHQ {{ bancada.exame.solicitacaoAghuCodigo }} · Recebida {{ formatarDataHora(bancada.exame.recebidaEm) }}
          </span>
        </div>

        <dl class="mt-3 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <dt class="form-label">Registrada na Recepção por</dt>
            <dd>{{ bancada.exame.registradaPor?.nome || 'Não informado' }}</dd>
          </div>
          <div>
            <dt class="form-label">Blocos disponíveis no caso</dt>
            <dd>
              <span v-if="bancada.blocosDisponiveis.length" class="font-semibold">
                {{ bancada.blocosDisponiveis.length }}
                {{ bancada.blocosDisponiveis.length === 1 ? 'bloco' : 'blocos' }}
              </span>
              <Badge v-else variant="warning" size="sm">Aguardando blocos do HP</Badge>
            </dd>
          </div>
          <div>
            <dt class="form-label">Rodadas registradas</dt>
            <dd class="font-semibold">{{ bancada.rodadas.length }}</dd>
          </div>
          <div v-if="bancada.exame.concluidaTecnicamenteEm">
            <dt class="form-label">Concluída tecnicamente em</dt>
            <dd>{{ formatarDataHora(bancada.exame.concluidaTecnicamenteEm) }}</dd>
          </div>
        </dl>

        <p
          v-if="observacaoConsolidada"
          class="mt-3 rounded-md border border-gray-200 bg-gray-50 p-3 text-sm text-gray-800"
        >
          <strong>Observação técnica:</strong> {{ observacaoConsolidada }}
        </p>
      </Card>

      <!-- Faixas contextuais -->
      <Alert
        v-if="bancada.exame.status === 'SOLICITADA'"
        variant="info"
        title="Exame aguardando chegada na bancada de IHQ"
      >
        <p>Registre a chegada do exame para iniciar as rodadas internas.</p>
        <Button size="sm" class="mt-2" :loading="assumindo" @click="assumir">Assumir na bancada</Button>
      </Alert>

      <Alert
        v-else-if="bancada.exame.status === 'RETORNADA_MICROSCOPIA' || bancada.exame.status === 'RESULTADO_REGISTRADO'"
        variant="success"
        title="Etapa técnica da IHQ concluída"
      >
        O exame <span class="whitespace-nowrap">{{ bancada.exame.codigoInternoIhq }}</span> foi encerrado tecnicamente (somente leitura). A leitura diagnóstica
        por anticorpo e o laudo pertencem à etapa médica; o caso <span class="whitespace-nowrap">{{ bancada.caso.numeroInterno }}</span> permanece independente.
      </Alert>

      <Alert
        v-else-if="bancada.exame.status === 'CANCELADA'"
        variant="warning"
        :title="bancada.exame.impedimento ? 'Exame IHQ rejeitado / interrompido na bancada' : 'Exame IHQ cancelado'"
      >
        <template v-if="bancada.exame.impedimento">
          <p>
            <strong>Motivo:</strong> {{ bancada.exame.impedimento.motivoRotulo }}
            <template v-if="bancada.exame.impedimento.justificativa">
              — {{ bancada.exame.impedimento.justificativa }}
            </template>
          </p>
          <p class="mt-1 text-xs">
            {{ bancada.exame.impedimento.registradoPor.nome }} · {{ formatarDataHora(bancada.exame.impedimento.registradoEm) }}.
            O caso de origem <span class="whitespace-nowrap">{{ bancada.caso.numeroInterno }}</span> permanece inalterado.
          </p>
        </template>
        <template v-else>
          Este exame está cancelado e permanece disponível apenas para consulta.
        </template>
      </Alert>

      <!-- Rodadas registradas -->
      <Card>
        <div class="flex flex-wrap items-baseline justify-between gap-2">
          <h3 class="text-lg font-bold text-gray-800">Rodadas da IHQ</h3>
          <span class="text-xs text-gray-500">
            Registre apenas status e nota técnica da reação (leitura positivo/negativo é ato médico).
          </span>
        </div>

        <p
          v-if="bancada.rodadas.length === 0"
          class="mt-3 rounded-md border border-dashed border-gray-300 p-4 text-sm text-gray-500"
        >
          Nenhuma rodada registrada ainda para <span class="whitespace-nowrap">{{ bancada.exame.codigoInternoIhq }}</span>.
        </p>

        <div v-else class="mt-4 space-y-4">
          <section
            v-for="rodada in bancada.rodadas"
            :key="rodada.id"
            class="rounded-md border border-gray-200 bg-gray-50 p-4"
          >
            <header class="flex flex-wrap items-center justify-between gap-2">
              <div class="flex flex-wrap items-center gap-2">
                <h4 class="font-bold text-gray-900">Rodada {{ rodada.numeroRodada }}</h4>
                <Badge :variant="rodada.viaExecucao === 'INTERNA' ? 'info' : 'warning'" size="sm">
                  {{ rodada.viaExecucao === 'INTERNA' ? 'Interna' : 'Externa' }}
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

            <!-- Edição de rodada interna em execução -->
            <template v-if="rodadaEditavel(rodada) && rascunhos[rodada.id]">
              <div class="mt-3 space-y-4">
                <div>
                  <p class="form-label">Blocos utilizados *</p>
                  <div class="mt-1 flex flex-wrap gap-2">
                    <label
                      v-for="bloco in bancada.blocosDisponiveis"
                      :key="bloco.codigo"
                      class="inline-flex cursor-pointer items-center gap-2 rounded-md border border-gray-300 bg-white px-3 py-1.5 text-sm"
                    >
                      <input
                        v-model="rascunhos[rodada.id].blocosSelecionados"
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
                  <div class="flex flex-wrap items-end justify-between gap-2">
                    <p class="form-label mb-0">Anticorpos da rodada *</p>
                    <div class="w-64">
                      <SelectBusca
                        :id="`ihq-add-anticorpo-${rodada.id}`"
                        :model-value="null"
                        :opcoes="opcoesAnticorposDisponiveis(rascunhos[rodada.id].anticorpos.map((a) => a.anticorpoId))"
                        rotulo="Acrescentar anticorpo à rodada"
                        placeholder="Acrescentar anticorpo"
                        :disabled="ocupado !== null"
                        @update:model-value="(valor) => adicionarAnticorpoRascunho(rodada.id, Number(valor))"
                      />
                    </div>
                  </div>

                  <ul class="mt-2 space-y-2">
                    <li
                      v-for="item in rascunhos[rodada.id].anticorpos"
                      :key="item.anticorpoId"
                      class="flex flex-col gap-2 rounded-md border border-gray-200 bg-white p-3 sm:flex-row sm:items-center"
                    >
                      <div class="min-w-28">
                        <span class="font-bold text-gray-900">{{ item.nome }}</span>
                        <span class="ml-1.5 text-xs text-gray-500">({{ DISPONIBILIDADE_ANTICORPO[item.disponibilidadeVerificada] }})</span>
                      </div>
                      <div class="sm:w-40">
                        <SelectBusca
                          :id="`ihq-status-anticorpo-${rodada.id}-${item.anticorpoId}`"
                          v-model="item.status"
                          :opcoes="opcoesStatusAnticorpo"
                          :rotulo="`Status do anticorpo ${item.nome}`"
                          :disabled="ocupado !== null"
                        />
                      </div>
                      <input
                        v-model="item.observacaoTecnica"
                        type="text"
                        :aria-label="`Nota técnica da reação para ${item.nome}`"
                        class="form-control flex-1"
                        placeholder="Nota técnica da reação (ex.: controle adequado, tecido escasso)"
                      />
                      <button
                        type="button"
                        class="focus-ring inline-flex items-center justify-center rounded-md p-2 text-gray-500 hover:bg-gray-100 hover:text-paper-danger-strong"
                        :aria-label="`Remover ${item.nome} da rodada`"
                        :disabled="rascunhos[rodada.id].anticorpos.length <= 1 || ocupado !== null"
                        @click="removerAnticorpoRascunho(rodada.id, item.anticorpoId)"
                      >
                        <XMarkIcon class="h-4 w-4" aria-hidden="true" />
                      </button>
                    </li>
                  </ul>
                </div>

                <div>
                  <label :for="`ihq-obs-rodada-${rodada.id}`" class="form-label">Observação técnica da rodada</label>
                  <textarea
                    :id="`ihq-obs-rodada-${rodada.id}`"
                    v-model="rascunhos[rodada.id].observacao"
                    rows="2"
                    class="form-control"
                    placeholder="Observações técnicas do preparo ou bateria de reações"
                  ></textarea>
                </div>

                <div class="flex flex-wrap justify-end gap-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    :loading="ocupado === `salvar-${rodada.id}`"
                    :disabled="ocupado !== null"
                    @click="salvarRodada(rodada.id)"
                  >
                    Salvar rodada
                  </Button>
                  <Button
                    size="sm"
                    :loading="ocupado === `concluir-${rodada.id}`"
                    :disabled="ocupado !== null"
                    @click="fecharRodada(rodada.id)"
                  >
                    Concluir rodada {{ rodada.numeroRodada }}
                  </Button>
                </div>
              </div>
            </template>

            <!-- Exibição somente leitura da rodada -->
            <template v-else>
              <p class="mt-2 text-sm text-gray-700">
                <strong>Blocos:</strong>
                {{ rodada.blocosSelecionados.join(', ') || 'Não informados' }}
              </p>
              <ul class="mt-2 flex flex-wrap gap-2">
                <li
                  v-for="item in rodada.anticorpos"
                  :key="item.id"
                  class="rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm"
                >
                  <span class="font-bold text-gray-900">{{ item.nome }}</span>
                  <span class="ml-1.5 text-xs text-gray-500">
                    {{ STATUS_ANTICORPO_RODADA[item.status] }} · {{ DISPONIBILIDADE_ANTICORPO[item.disponibilidadeVerificada] }}
                  </span>
                  <span v-if="item.observacaoTecnica" class="block text-xs text-gray-600">
                    {{ item.observacaoTecnica }}
                  </span>
                </li>
              </ul>
              <p v-if="rodada.observacao" class="mt-2 text-sm text-gray-600">
                <strong>Observação:</strong> {{ rodada.observacao }}
              </p>

              <!-- Documentos PDF anexados à rodada -->
              <div v-if="(rodada.documentos?.length ?? 0) > 0" class="mt-3 rounded-md border border-gray-200 bg-white p-3">
                <p class="text-xs font-bold uppercase text-gray-500">Resultado externo anexado (PDF)</p>
                <ul class="mt-2 space-y-2">
                  <li
                    v-for="doc in rodada.documentos"
                    :key="doc.id"
                    class="flex flex-wrap items-center justify-between gap-2 text-sm"
                  >
                    <div class="flex items-center gap-2 min-w-0">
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

              <!-- Formulário de retorno externo (PDF) para rodadas externas aguardando resultado -->
              <form
                v-if="bancada.editavel && rodada.viaExecucao === 'EXTERNA' && rodada.status === 'AGUARDANDO_RESULTADO' && retornosExternos[rodada.id]"
                class="mt-4 space-y-3 rounded-md border border-paper-warning/40 bg-white p-4"
                @submit.prevent="enviarRetornoExterno(rodada.id)"
              >
                <h5 class="font-bold text-gray-900">Registrar retorno externo (PDF)</h5>
                <Alert variant="info">
                  Anexar o PDF do resultado externo no Sistema AP não substitui o anexo oficial do documento no AGHU.
                </Alert>

                <div class="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label :for="`ihq-retorno-data-${rodada.id}`" class="form-label">Data e hora de recebimento *</label>
                    <input
                      :id="`ihq-retorno-data-${rodada.id}`"
                      v-model="retornosExternos[rodada.id].recebidaEm"
                      type="datetime-local"
                      required
                      class="form-control"
                      :disabled="ocupado !== null"
                    />
                  </div>
                  <div>
                    <label :for="`ihq-retorno-pdf-${rodada.id}`" class="form-label">Arquivo do resultado (.pdf) *</label>
                    <input
                      :id="`ihq-retorno-pdf-${rodada.id}`"
                      type="file"
                      accept="application/pdf,.pdf"
                      required
                      class="form-control"
                      :disabled="ocupado !== null"
                      @change="(e) => selecionarArquivoRetorno(rodada.id, e)"
                    />
                  </div>
                </div>

                <div>
                  <label :for="`ihq-retorno-obs-${rodada.id}`" class="form-label">Observação do retorno (opcional)</label>
                  <input
                    :id="`ihq-retorno-obs-${rodada.id}`"
                    v-model="retornosExternos[rodada.id].observacao"
                    type="text"
                    class="form-control"
                    placeholder="Ex.: resultado externo conferido na recepção da IHQ"
                    :disabled="ocupado !== null"
                  />
                </div>

                <div class="flex justify-end">
                  <Button
                    type="submit"
                    size="sm"
                    :loading="ocupado === `retorno-${rodada.id}`"
                    :disabled="ocupado !== null"
                  >
                    Registrar retorno e concluir rodada {{ rodada.numeroRodada }}
                  </Button>
                </div>
              </form>
            </template>
          </section>
        </div>

        <!-- Nova rodada (interna ou envio externo) -->
        <section
          v-if="bancada.editavel"
          class="mt-5 rounded-md border border-paper-primary/30 bg-white p-4"
        >
          <h4 class="font-bold text-gray-900">Nova rodada</h4>
          <Alert v-if="!bancada.blocosDisponiveis.length" variant="warning" class="mt-3">
            O caso de origem <span class="whitespace-nowrap">{{ bancada.caso.numeroInterno }}</span> ainda não possui blocos ativos disponíveis para iniciar
            uma rodada de IHQ.
          </Alert>
          <p v-else-if="rodadasAbertas.length" class="mt-3 text-sm text-gray-600">
            As rodadas são sequenciais: conclua a rodada {{ numerosRodadasAbertas }} antes de iniciar outra.
          </p>
          <form v-else class="mt-3 space-y-3" @submit.prevent="criarNovaRodada">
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
              <p class="form-label">Blocos do caso de origem *</p>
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
              <label for="ihq-nova-rodada-anticorpo" class="form-label">Anticorpos da rodada *</label>
              <div class="flex flex-wrap items-center gap-2">
                <div class="w-72">
                  <SelectBusca
                    id="ihq-nova-rodada-anticorpo"
                    :model-value="null"
                    :opcoes="opcoesAnticorposDisponiveis(novaRodada.anticorpoIds)"
                    rotulo="Selecionar anticorpo"
                    placeholder="Selecionar anticorpo do catálogo"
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
              <label for="ihq-nova-rodada-obs" class="form-label">Observação técnica (opcional)</label>
              <input
                id="ihq-nova-rodada-obs"
                v-model="novaRodada.observacao"
                type="text"
                class="form-control"
                placeholder="Ex.: bateria inicial sobre bloco B"
              />
            </div>

            <div class="flex justify-end">
              <Button type="submit" size="sm" :loading="ocupado === 'nova-rodada'" :disabled="ocupado !== null">
                {{ novaRodada.viaExecucao === 'EXTERNA' ? 'Registrar envio externo' : 'Iniciar rodada interna' }}
              </Button>
            </div>
          </form>
        </section>
      </Card>

      <Alert v-if="erroAcao" variant="danger">{{ erroAcao }}</Alert>

      <!-- Conclusão técnica da IHQ -->
      <Card v-if="bancada.editavel && authStore.hasPermission('ihq:concluir')">
        <h3 class="text-lg font-bold text-gray-800">Conclusão técnica da IHQ</h3>
        <p class="mt-1 text-sm text-gray-600">
          Encerra a etapa técnica do exame <span class="whitespace-nowrap">{{ bancada.exame.codigoInternoIhq }}</span>. O resultado fica disponível na aba IHQ
          do caso <span class="whitespace-nowrap">{{ bancada.caso.numeroInterno }}</span>, cujo status atual é preservado.
        </p>
        <div class="mt-3">
          <label for="ihq-obs-final" class="form-label">Observação técnica consolidada (opcional)</label>
          <textarea
            id="ihq-obs-final"
            v-model="observacaoTecnicaFinal"
            rows="2"
            class="form-control"
            placeholder="Ex.: Reações internas executadas com controles positivos adequados."
          ></textarea>
        </div>
        <div class="mt-4 flex flex-wrap items-center justify-end gap-3">
          <p v-if="motivoBloqueioConclusao" id="ihq-conclusao-bloqueio" class="text-sm text-paper-warning-strong">
            {{ motivoBloqueioConclusao }}
          </p>
          <Button
            :loading="ocupado === 'conclusao-exame'"
            :disabled="ocupado !== null || motivoBloqueioConclusao !== null"
            :aria-describedby="motivoBloqueioConclusao ? 'ihq-conclusao-bloqueio' : undefined"
            @click="confirmandoConclusao = true"
          >
            Concluir etapa técnica da IHQ
          </Button>
        </div>
      </Card>

      <Modal :show="confirmandoConclusao" size="md" :close-on-backdrop="false" @close="confirmandoConclusao = false">
        <template #header>
          Concluir etapa técnica da IHQ
          <span class="whitespace-nowrap">{{ bancada.exame.codigoInternoIhq }}</span>
        </template>
        <Alert variant="warning" title="Confirme a conclusão">
          Após a conclusão, as rodadas do exame ficam somente leitura e não podem mais ser alteradas na bancada.
        </Alert>
        <p v-if="observacaoTecnicaFinal.trim()" class="mt-3 text-sm">
          <span class="font-bold">Observação técnica:</span> {{ observacaoTecnicaFinal.trim() }}
        </p>
        <template #footer>
          <Button variant="secondary" :disabled="ocupado !== null" @click="confirmandoConclusao = false">Voltar</Button>
          <Button :loading="ocupado === 'conclusao-exame'" @click="concluirEtapaTecnica">Confirmar conclusão</Button>
        </template>
      </Modal>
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
import Modal from '../../components/Modal.vue';
import SelectBusca from '../../components/SelectBusca.vue';
import CabecalhoBancada from '../../components/ap/bancada/CabecalhoBancada.vue';
import NaoConformidadeBancada from '../../components/ap/bancada/NaoConformidadeBancada.vue';
import {
  DISPONIBILIDADE_ANTICORPO,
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
const observacaoTecnicaFinal = ref('');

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
const observacaoConsolidada = computed(
  () => bancada.value?.exame.observacaoTecnica || bancada.value?.exame.resultadoTecnico || null,
);

const rodadaEditavel = (rodada: RodadaIhqResumo): boolean =>
  Boolean(bancada.value?.editavel && rodada.status === 'EM_EXECUCAO' && rodada.viaExecucao === 'INTERNA');

const opcoesStatusAnticorpo = (Object.keys(STATUS_ANTICORPO_RODADA) as AnticorpoRodadaResumo['status'][]).map(
  (valor) => ({ valor, rotulo: STATUS_ANTICORPO_RODADA[valor] }),
);

const RODADAS_ABERTAS: RodadaIhqResumo['status'][] = ['PLANEJADA', 'EM_EXECUCAO', 'AGUARDANDO_RESULTADO'];
const rodadasAbertas = computed(() =>
  (bancada.value?.rodadas ?? []).filter((r) => RODADAS_ABERTAS.includes(r.status)),
);
const numerosRodadasAbertas = computed(() => rodadasAbertas.value.map((r) => r.numeroRodada).join(', '));

/** Motivo pelo qual a conclusão técnica ainda não é possível (espelha as regras 422 do backend). */
const motivoBloqueioConclusao = computed<string | null>(() => {
  if (!bancada.value) return null;
  if (rodadasAbertas.value.length) {
    return `Conclua a rodada ${numerosRodadasAbertas.value} antes de encerrar a etapa técnica.`;
  }
  if (!bancada.value.rodadas.some((r) => r.status === 'CONCLUIDA')) {
    return 'Conclua ao menos uma rodada antes de encerrar a etapa técnica.';
  }
  return null;
});
const confirmandoConclusao = ref(false);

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
    if (rodadaEditavel(rodada)) {
      rascunhos[rodada.id] = {
        blocosSelecionados: [...rodada.blocosSelecionados],
        observacao: rodada.observacao ?? '',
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
  observacaoTecnicaFinal.value = bancada.value.exame.observacaoTecnica ?? '';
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

async function criarNovaRodada(): Promise<void> {
  if (!bancada.value) return;
  erroAcao.value = null;
  if (!novaRodada.blocosSelecionados.length) {
    erroAcao.value = 'Selecione ao menos um bloco ativo do caso de origem.';
    toast.error(erroAcao.value);
    return;
  }
  if (!novaRodada.anticorpoIds.length) {
    erroAcao.value = 'Selecione ao menos um anticorpo do catálogo.';
    toast.error(erroAcao.value);
    return;
  }
  if (novaRodada.viaExecucao === 'EXTERNA' && !novaRodada.enviadaEm.trim()) {
    erroAcao.value = 'Informe a data e hora de envio para o laboratório externo.';
    toast.error(erroAcao.value);
    return;
  }
  ocupado.value = 'nova-rodada';
  try {
    const res =
      novaRodada.viaExecucao === 'EXTERNA'
        ? await store.criarRodadaExterna({
            codigoInternoIhq: bancada.value.exame.codigoInternoIhq,
            blocosSelecionados: [...novaRodada.blocosSelecionados],
            anticorpoIds: [...novaRodada.anticorpoIds],
            enviadaEm: new Date(novaRodada.enviadaEm).toISOString(),
            observacao: novaRodada.observacao.trim() || null,
          })
        : await store.criarRodada({
            codigoInternoIhq: bancada.value.exame.codigoInternoIhq,
            blocosSelecionados: [...novaRodada.blocosSelecionados],
            anticorpoIds: [...novaRodada.anticorpoIds],
            observacao: novaRodada.observacao.trim() || null,
          });
    novaRodada.anticorpoIds = [];
    novaRodada.observacao = '';
    novaRodada.enviadaEm = agoraLocalInput();
    sincronizarRascunhos();
    toast.success(
      novaRodada.viaExecucao === 'EXTERNA'
        ? `Rodada ${res.rodada.numeroRodada} enviada para laboratório externo.`
        : `Rodada ${res.rodada.numeroRodada} iniciada.`,
    );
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

async function enviarRetornoExterno(rodadaId: number): Promise<void> {
  if (!bancada.value || !retornosExternos[rodadaId]) return;
  const form = retornosExternos[rodadaId];
  erroAcao.value = null;
  if (!form.recebidaEm.trim()) {
    erroAcao.value = 'Informe a data e hora de recebimento do resultado externo.';
    toast.error(erroAcao.value);
    return;
  }
  if (!form.arquivo) {
    erroAcao.value = 'Selecione o arquivo PDF do resultado externo.';
    toast.error(erroAcao.value);
    return;
  }
  ocupado.value = `retorno-${rodadaId}`;
  try {
    const res = await store.registrarRetornoExterno({
      codigoInternoIhq: bancada.value.exame.codigoInternoIhq,
      rodadaId,
      recebidaEm: new Date(form.recebidaEm).toISOString(),
      observacao: form.observacao.trim() || null,
      arquivo: form.arquivo,
    });
    sincronizarRascunhos();
    toast.success(`Retorno externo registrado e Rodada ${res.rodada.numeroRodada} concluída.`);
  } catch (erro) {
    erroAcao.value = mensagemDeErro(erro);
    toast.error(erroAcao.value);
  } finally {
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

async function salvarRodada(rodadaId: number): Promise<void> {
  if (!bancada.value || !rascunhos[rodadaId]) return;
  const rascunho = rascunhos[rodadaId];
  erroAcao.value = null;
  ocupado.value = `salvar-${rodadaId}`;
  try {
    await store.atualizarRodada({
      codigoInternoIhq: bancada.value.exame.codigoInternoIhq,
      rodadaId,
      blocosSelecionados: [...rascunho.blocosSelecionados],
      observacao: rascunho.observacao,
      anticorpos: rascunho.anticorpos.map((a) => ({
        anticorpoId: a.anticorpoId,
        status: a.status,
        observacaoTecnica: a.observacaoTecnica.trim() || null,
      })),
    });
    sincronizarRascunhos();
    toast.success('Alterações da rodada salvas.');
  } catch (erro) {
    erroAcao.value = mensagemDeErro(erro);
    toast.error(erroAcao.value);
  } finally {
    ocupado.value = null;
  }
}

async function fecharRodada(rodadaId: number): Promise<void> {
  if (!bancada.value || !rascunhos[rodadaId]) return;
  const rascunho = rascunhos[rodadaId];
  erroAcao.value = null;
  const pendentes = rascunho.anticorpos.filter(
    (a) => a.status === 'SOLICITADO' || a.status === 'PENDENTE',
  );
  if (pendentes.length) {
    erroAcao.value = `Existem anticorpos pendentes na rodada: ${pendentes.map((a) => a.nome).join(', ')}.`;
    toast.error(erroAcao.value);
    return;
  }
  if (!rascunho.anticorpos.some((a) => a.status === 'EXECUTADO')) {
    erroAcao.value = 'A rodada exige ao menos um anticorpo com status Executado para ser concluída.';
    toast.error(erroAcao.value);
    return;
  }
  ocupado.value = `concluir-${rodadaId}`;
  try {
    // Salva alterações locais pendentes antes de concluir a rodada.
    await store.atualizarRodada({
      codigoInternoIhq: bancada.value.exame.codigoInternoIhq,
      rodadaId,
      blocosSelecionados: [...rascunho.blocosSelecionados],
      observacao: rascunho.observacao,
      anticorpos: rascunho.anticorpos.map((a) => ({
        anticorpoId: a.anticorpoId,
        status: a.status,
        observacaoTecnica: a.observacaoTecnica.trim() || null,
      })),
    });
    const res = await store.concluirRodada({
      codigoInternoIhq: bancada.value.exame.codigoInternoIhq,
      rodadaId,
      observacao: rascunho.observacao,
    });
    sincronizarRascunhos();
    toast.success(`Rodada ${res.rodada.numeroRodada} concluída.`);
  } catch (erro) {
    erroAcao.value = mensagemDeErro(erro);
    toast.error(erroAcao.value);
  } finally {
    ocupado.value = null;
  }
}

async function concluirEtapaTecnica(): Promise<void> {
  if (!bancada.value) return;
  erroAcao.value = null;
  ocupado.value = 'conclusao-exame';
  try {
    await store.concluirExame({
      codigoInternoIhq: bancada.value.exame.codigoInternoIhq,
      observacaoTecnica: observacaoTecnicaFinal.value.trim() || null,
    });
    sincronizarRascunhos();
    toast.success(`Etapa técnica da IHQ ${bancada.value.exame.codigoInternoIhq} concluída.`);
  } catch (erro) {
    erroAcao.value = mensagemDeErro(erro);
    toast.error(erroAcao.value);
  } finally {
    ocupado.value = null;
    confirmandoConclusao.value = false;
  }
}

async function aposNaoConformidade(): Promise<void> {
  ncAberta.value = false;
  toast.success(`IHQ ${props.numero} rejeitada/interrompida na bancada. O caso HP permanece inalterado.`);
  sincronizarRascunhos();
}

watch(() => props.numero, recarregar, { immediate: true });
</script>
