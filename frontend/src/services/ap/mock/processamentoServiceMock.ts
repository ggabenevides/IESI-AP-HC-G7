/**
 * Implementação mock do Processamento técnico, com as mesmas regras de
 * `src/controllers/processamento_controller.py` (lâminas por cassete e conclusão).
 */
import { db } from '../../../mocks/ap/db';
import type {
  BancadaProcessamento,
  CasoAp,
  CasseteMacroscopia,
  DadosBancadaProcessamento,
  ItemMaterial,
  LaminaProcessamento,
  Responsavel,
  SituacaoFilaMacroscopia,
} from '../../../types/ap';
import { ETAPAS } from '../../../constants/ap';
import { materialPorAmostra } from '../../../helpers/laudoMacroscopia';
import { ServiceError, type ProcessamentoService } from '../types';
import { coloracoesAtivasMock, nomesColoracoesLaminaMock } from './catalogoServiceMock';
import {
  ROTULOS_ROTA,
  STATUS_BLOQUEADOS,
  STATUS_FORA_DA_FILA,
  amostrasDoCaso,
  casoExistente,
  cassetesAtivos,
  itemFila,
  localizarCaso,
  ocorrenciaAtiva,
  prepararRetornoErroMacroscopiaMock,
  ultimoRegistroConcluido,
} from './macroscopiaServiceMock';
import { agoraIso, copia, latencia, montarCaso, registrarAuditoria, registrarHistorico } from './util';

const ETAPA = 'PROCESSAMENTO';
/** Citopatológico fica fora deste change (add-technical-processing). */
const TIPOS_EXAME = new Set(['HP']);

type LaminaMock = LaminaProcessamento & { removidoEm?: string };
/** Lâminas por número interno, inclusive as removidas (`codigo` nunca reaproveitado; `rotulo` usa o menor índice ativo livre). */
const laminasPorCaso = new Map<string, LaminaMock[]>();
/** Rota e observações técnicas salvas na bancada por caso. */
const dadosBancadaPorCaso = new Map<string, DadosBancadaProcessamento & { ocorrenciaId?: number }>();

function laminasAtivas(numeroInterno: string, cassetes: CasseteMacroscopia[]): LaminaProcessamento[] {
  const posicao = new Map(cassetes.map((item, indice) => [item.codigo, indice]));
  return (laminasPorCaso.get(numeroInterno) ?? [])
    .filter((item) => !item.removidoEm)
    .map(({ removidoEm: _removido, ...item }) => copia(item))
    .sort((a, b) => (posicao.get(a.codigoCassete) ?? 999) - (posicao.get(b.codigoCassete) ?? 999) || a.sequencia - b.sequencia);
}

/** Reflete as lâminas ativas como filhas `LAMINA` dos cassetes na árvore do caso. */
function sincronizarArvore(caso: CasoAp): void {
  const laminas = laminasAtivas(caso.numeroInterno, cassetesAtivos(caso.numeroInterno));
  for (const cassete of caso.materiais.flatMap((raiz) => raiz.filhos).filter((item) => item.tipoItem === 'BLOCO')) {
    cassete.filhos = laminas.filter((item) => item.codigoCassete === cassete.codigo).map((item): ItemMaterial => ({
      codigo: item.codigo, tipoItem: 'LAMINA', rotulo: item.rotulo, coloracao: item.coloracao,
      origem: 'ROTINA', status: 'DISPONIVEL', criadoPor: item.criadoPor, criadoEm: item.criadoEm, filhos: [],
    }));
  }
}

function bancada(caso: CasoAp): BancadaProcessamento {
  const ocorrencia = ocorrenciaAtiva(caso, ETAPA);
  const macro = ultimoRegistroConcluido(caso.numeroInterno);
  const cassetes = cassetesAtivos(caso.numeroInterno);
  const concluidas = caso.etapas.filter((item) => item.etapa === ETAPA && item.status === 'CONCLUIDA');
  const ultimaConclusao = concluidas.length ? { ...concluidas[concluidas.length - 1] } : null;
  const salvo = dadosBancadaPorCaso.get(caso.numeroInterno);
  const ocorrenciaRef = ocorrencia?.sequencia ?? ultimaConclusao?.sequencia;
  const processamento =
    salvo && (salvo.ocorrenciaId === undefined || ocorrenciaRef === undefined || salvo.ocorrenciaId === ocorrenciaRef)
      ? {
          rota: salvo.rota,
          observacao: salvo.observacao,
          atualizadoPor: salvo.atualizadoPor,
          atualizadoEm: salvo.atualizadoEm,
        }
      : null;
  return {
    caso: copia({
      numeroInterno: caso.numeroInterno, tipoExame: caso.tipoExame, status: caso.status, etapaAtual: caso.etapaAtual,
      urgente: caso.urgente, procedimento: caso.procedimento, quantidade: caso.quantidade,
      dataEntradaSap: caso.dataEntradaSap, solicitacao: caso.solicitacao,
    }),
    amostras: amostrasDoCaso(caso),
    ocorrencia: ocorrencia ? { ...ocorrencia } : null,
    ultimaConclusao,
    editavel: ocorrencia?.status === 'EM_ANDAMENTO' && !STATUS_BLOQUEADOS[caso.status] && TIPOS_EXAME.has(caso.tipoExame),
    macroscopia: macro
      ? { tipoMaterial: macro.tipoMaterial, rotaProcessamento: macro.rotaProcessamento, sobraEmFixador: macro.sobraEmFixador,
          responsavel: macro.responsavel, registradoEm: macro.registradoEm,
          rotasAmostras: materialPorAmostra(macro).descricoesAmostras.map(({ codigoAmostra, numeroAmostra, rotaProcessamento }) =>
            ({ codigoAmostra, numeroAmostra, rotaProcessamento: rotaProcessamento ?? null })) }
      : null,
    processamento,
    cassetes,
    laminas: laminasAtivas(caso.numeroInterno, cassetes),
    catalogoColoracoes: [{ codigo: 'HE', nome: 'H&E' }, ...coloracoesAtivasMock()],
    nomesColoracoes: nomesColoracoesLaminaMock(),
  };
}

/** Mesmas guardas do backend: assumido, não concluído, não bloqueado e HP. */
function ocorrenciaEditavel(caso: CasoAp) {
  const numero = caso.numeroInterno;
  if (STATUS_BLOQUEADOS[caso.status]) throw new ServiceError(409, `O caso ${numero} está "${STATUS_BLOQUEADOS[caso.status]}" e não aceita registro no Processamento.`);
  const ocorrencia = ocorrenciaAtiva(caso, ETAPA);
  if (!ocorrencia) {
    if (caso.etapas.some((item) => item.etapa === ETAPA && item.status === 'CONCLUIDA')) {
      throw new ServiceError(409, `O processamento do caso ${numero} já foi concluído e não pode ser alterado.`);
    }
    throw new ServiceError(409, `O caso ${numero} não está no Processamento.`);
  }
  if (!TIPOS_EXAME.has(caso.tipoExame)) throw new ServiceError(409, `Exames ${caso.tipoExame} ainda não são atendidos no Processamento neste sistema.`);
  if (ocorrencia.status !== 'EM_ANDAMENTO') throw new ServiceError(409, `Assuma o caso ${numero} na bancada antes de registrar o processamento.`);
  return ocorrencia;
}

function proximaSequenciaAtiva(casseteCodigo: string, todas: LaminaMock[]): number {
  const ocupadas = new Set<number>();
  for (const item of todas) {
    if (item.codigoCassete !== casseteCodigo || item.removidoEm) continue;
    if (typeof item.sequencia === 'number' && item.sequencia > 0) {
      ocupadas.add(item.sequencia);
    } else {
      const partes = item.rotulo.split('.');
      const num = Number(partes[partes.length - 1]);
      if (Number.isInteger(num) && num > 0) ocupadas.add(num);
    }
  }
  let sequencia = 1;
  while (ocupadas.has(sequencia)) sequencia += 1;
  return sequencia;
}

function novaLamina(caso: CasoAp, cassete: CasseteMacroscopia, coloracao: string, ocorrenciaId: number, usuario: Responsavel): LaminaMock {
  const todas = laminasPorCaso.get(caso.numeroInterno) ?? [];
  const sequencia = proximaSequenciaAtiva(cassete.codigo, todas);
  const lamina: LaminaMock = {
    codigo: `${caso.numeroInterno}-L${todas.length + 1}`, codigoCassete: cassete.codigo,
    rotulo: `${cassete.rotulo}.${sequencia}`, rotuloCassete: cassete.rotulo, sequencia, coloracao,
    ocorrenciaProcessamentoId: ocorrenciaId, criadoPor: usuario, criadoEm: agoraIso(),
  };
  laminasPorCaso.set(caso.numeroInterno, [...todas, lamina]);
  return lamina;
}

function resposta(caso: CasoAp, criadas?: number) {
  sincronizarArvore(caso);
  const laminas = laminasAtivas(caso.numeroInterno, cassetesAtivos(caso.numeroInterno));
  return criadas === undefined ? { laminas } : { laminas, criadas };
}

export const processamentoServiceMock: ProcessamentoService = {
  async listarFila(situacao: SituacaoFilaMacroscopia = 'TODAS') {
    await latencia();
    return db.casos
      .filter((caso) => !STATUS_FORA_DA_FILA.has(caso.status) && TIPOS_EXAME.has(caso.tipoExame))
      .flatMap((caso) => {
        const ocorrencia = ocorrenciaAtiva(caso, ETAPA);
        return ocorrencia ? [itemFila(caso, ocorrencia)] : [];
      })
      .filter((item) => situacao === 'TODAS' || item.situacao === situacao)
      .sort((a, b) => Number(b.urgente) - Number(a.urgente) || a.dataSolicitacao.localeCompare(b.dataSolicitacao) || a.numeroInterno.localeCompare(b.numeroInterno));
  },

  async registrarChegada(codigo, usuario) {
    await latencia();
    const caso = localizarCaso(codigo, ETAPA);
    const numero = caso.numeroInterno;
    if (STATUS_BLOQUEADOS[caso.status]) throw new ServiceError(409, `O caso ${numero} está "${STATUS_BLOQUEADOS[caso.status]}" e não pode ser assumido no Processamento.`);
    const ocorrencia = ocorrenciaAtiva(caso, ETAPA);
    if (!ocorrencia) {
      const etapaAtual = caso.etapaAtual ? ETAPAS[caso.etapaAtual] : 'nenhuma';
      throw new ServiceError(409, `O caso ${numero} não está no Processamento (etapa atual: ${etapaAtual}).`);
    }
    if (!TIPOS_EXAME.has(caso.tipoExame)) throw new ServiceError(409, `Exames ${caso.tipoExame} ainda não são atendidos no Processamento neste sistema.`);
    if (ocorrencia.status === 'EM_ANDAMENTO') {
      return { registrada: false, ocorrencia: { ...ocorrencia }, assumidoPor: ocorrencia.responsavelInicio ?? null, caso: montarCaso(caso) };
    }
    const anterior = { ...ocorrencia };
    Object.assign(ocorrencia, { status: 'EM_ANDAMENTO', iniciadaEm: agoraIso(), responsavelInicio: usuario });
    const statusAnterior = caso.status;
    caso.status = 'EM_PROCESSAMENTO';
    registrarHistorico(caso, usuario, 'Processamento', 'ETAPA_RECEBIDA', 'Recebido no Processamento', `Material assumido na bancada por ${usuario.nome}.`);
    registrarAuditoria(usuario, 'PROCESSAMENTO_CHEGADA', `caso_ap:${numero}`,
      { status: statusAnterior, ocorrencia: anterior }, { status: caso.status, ocorrencia: { ...ocorrencia } });
    return { registrada: true, ocorrencia: { ...ocorrencia }, assumidoPor: usuario, caso: montarCaso(caso) };
  },

  async obterBancada(numeroInterno) {
    await latencia();
    return bancada(casoExistente(numeroInterno));
  },

  async salvarBancada(input, usuario) {
    await latencia();
    const caso = casoExistente(input.numeroInterno);
    const ocorrencia = ocorrenciaEditavel(caso);
    const rotaMacro = ultimoRegistroConcluido(caso.numeroInterno)?.rotaProcessamento ?? null;
    const anterior = dadosBancadaPorCaso.get(caso.numeroInterno);
    const obsLimpa = input.observacao?.trim() || null;
    const agora = agoraIso();
    dadosBancadaPorCaso.set(caso.numeroInterno, {
      ocorrenciaId: ocorrencia.sequencia,
      rota: input.rota,
      observacao: obsLimpa,
      atualizadoPor: usuario,
      atualizadoEm: agora,
    });
    registrarAuditoria(
      usuario,
      'PROCESSAMENTO_BANCADA_ATUALIZADA',
      `caso_ap:${caso.numeroInterno}`,
      { rota: anterior?.rota ?? rotaMacro, observacao: anterior?.observacao ?? null },
      { rota: input.rota, rotaAlterada: Boolean(rotaMacro && input.rota !== rotaMacro), observacao: obsLimpa },
    );
    return bancada(caso);
  },

  async gerarLaminasSugeridas(numeroInterno, usuario) {
    await latencia();
    const caso = casoExistente(numeroInterno);
    const ocorrencia = ocorrenciaEditavel(caso);
    const cassetes = cassetesAtivos(caso.numeroInterno);
    const comLamina = new Set(laminasAtivas(caso.numeroInterno, cassetes).map((item) => item.codigoCassete));
    const criadas = cassetes
      .filter((cassete) => !comLamina.has(cassete.codigo))
      .flatMap((cassete) => ['HE', ...cassete.coloracoesEspeciais].map((coloracao) => novaLamina(caso, cassete, coloracao, ocorrencia.sequencia, usuario)));
    if (criadas.length) registrarAuditoria(usuario, 'PROCESSAMENTO_LAMINAS_SUGERIDAS', `caso_ap:${caso.numeroInterno}`, null, { laminas: criadas.length });
    return resposta(caso, criadas.length);
  },

  async criarLamina(input, usuario) {
    await latencia();
    const caso = casoExistente(input.numeroInterno);
    const ocorrencia = ocorrenciaEditavel(caso);
    const codigoCassete = input.codigoCassete.trim().toUpperCase();
    const cassete = cassetesAtivos(caso.numeroInterno).find((item) => item.codigo === codigoCassete);
    if (!cassete) throw new ServiceError(422, `O cassete ${codigoCassete} não pertence a este caso.`);
    const coloracao = input.coloracao.trim().toUpperCase();
    const ativas = new Set(['HE', ...coloracoesAtivasMock().map((item) => item.codigo)]);
    if (!ativas.has(coloracao)) throw new ServiceError(422, `A coloração ${input.coloracao} não está ativa no catálogo.`);
    const criada = novaLamina(caso, cassete, coloracao, ocorrencia.sequencia, usuario);
    registrarAuditoria(usuario, 'PROCESSAMENTO_LAMINA_CRIADA', `item_material:${criada.codigo}`, null, { ...criada });
    return resposta(caso);
  },

  async removerLamina(numeroInterno, codigo, usuario) {
    await latencia();
    const caso = casoExistente(numeroInterno);
    const ocorrencia = ocorrenciaEditavel(caso);
    const lamina = (laminasPorCaso.get(caso.numeroInterno) ?? []).find((item) => item.codigo === codigo.trim().toUpperCase() && !item.removidoEm);
    if (!lamina) throw new ServiceError(404, `Lâmina ${codigo} não encontrada no caso ${caso.numeroInterno}.`);
    if (lamina.ocorrenciaProcessamentoId !== ocorrencia.sequencia) {
      throw new ServiceError(409, `A lâmina ${lamina.rotulo} é de um processamento já concluído e não pode ser removida.`);
    }
    lamina.removidoEm = agoraIso();
    registrarAuditoria(usuario, 'PROCESSAMENTO_LAMINA_REMOVIDA', `item_material:${lamina.codigo}`, { ...lamina, removidoEm: undefined }, { ...lamina });
    return resposta(caso);
  },

  async concluir(entrada, usuario) {
    await latencia();
    const dados = typeof entrada === 'string' ? { numeroInterno: entrada } : entrada;
    const caso = casoExistente(dados.numeroInterno);
    const ocorrencia = ocorrenciaEditavel(caso);
    const cassetes = cassetesAtivos(caso.numeroInterno);
    const laminas = laminasAtivas(caso.numeroInterno, cassetes);
    if (!cassetes.length) throw new ServiceError(422, 'O caso não tem cassetes registrados na Macroscopia; não há lâminas a gerar.');
    const pendencias = cassetes
      .filter((cassete) => !laminas.some((item) => item.codigoCassete === cassete.codigo))
      .map((cassete) => `Gere ao menos uma lâmina do cassete ${cassete.rotulo}.`);
    if (pendencias.length) throw new ServiceError(422, pendencias.join(' '));
    const rotaMacro = ultimoRegistroConcluido(caso.numeroInterno)?.rotaProcessamento ?? null;
    const salvo = dadosBancadaPorCaso.get(caso.numeroInterno);
    const rotaEfetiva = dados.rota ?? salvo?.rota ?? rotaMacro;
    if (!rotaEfetiva) {
      throw new ServiceError(422, 'Informe a rota de processamento (Histotécnico ou Manual) antes de concluir.');
    }
    const obsEfetiva =
      'observacao' in dados ? (dados.observacao?.trim() || null) : (salvo?.observacao ?? null);
    const agora = agoraIso();
    Object.assign(ocorrencia, { status: 'CONCLUIDA', concluidaEm: agora, responsavelFim: usuario });
    caso.etapas.push({ etapa: 'MICROSCOPIA', sequencia: Math.max(...caso.etapas.map((e) => e.sequencia)) + 1, status: 'PENDENTE' });
    Object.assign(caso, { status: 'EM_MICROSCOPIA', etapaAtual: 'MICROSCOPIA', etapaAtualDesde: agora });
    dadosBancadaPorCaso.set(caso.numeroInterno, {
      ocorrenciaId: ocorrencia.sequencia,
      rota: rotaEfetiva,
      observacao: obsEfetiva,
      atualizadoPor: usuario,
      atualizadoEm: agora,
    });
    const nomes = nomesColoracoesLaminaMock();
    const nome = (codigo: string) => nomes[codigo] ?? codigo;
    const campos = [
      { rotulo: 'Rota de processamento', valor: ROTULOS_ROTA[rotaEfetiva] },
      { rotulo: 'Lâminas', valor: `${laminas.length} lâmina${laminas.length !== 1 ? 's' : ''} · ${cassetes.length} cassete${cassetes.length !== 1 ? 's' : ''}` },
      ...cassetes.map((cassete) => ({
        rotulo: `Cassete ${cassete.rotulo}`,
        valor: laminas.filter((item) => item.codigoCassete === cassete.codigo).map((item) => `${item.rotulo} (${nome(item.coloracao)})`).join(', '),
      })),
    ];
    if (obsEfetiva) campos.push({ rotulo: 'Observações técnicas', valor: obsEfetiva });
    caso.registros.push({
      etapa: 'PROCESSAMENTO', titulo: 'Processamento técnico', responsavel: usuario, registradoEm: agora,
      campos,
    });
    registrarHistorico(caso, usuario, 'Processamento', 'PROCESSAMENTO_CONCLUIDO', 'Processamento concluído',
      `${laminas.length} ${laminas.length === 1 ? 'lâmina' : 'lâminas'} de ${cassetes.length} ${cassetes.length === 1 ? 'cassete' : 'cassetes'}. Encaminhado para Microscopia.`);
    registrarAuditoria(
      usuario,
      'PROCESSAMENTO_CONCLUIDO',
      `caso_ap:${caso.numeroInterno}`,
      { rotaProcessamento: rotaMacro },
      { status: caso.status, etapaAtual: caso.etapaAtual, rotaProcessamento: rotaEfetiva, observacao: obsEfetiva },
    );
    return bancada(caso);
  },

  async registrarNaoConformidade(input, usuario) {
    await latencia();
    const caso = casoExistente(input.numeroInterno);
    const ocorrencia = ocorrenciaAtiva(caso, ETAPA);
    if (!ocorrencia) throw new ServiceError(409, `O caso ${caso.numeroInterno} não está ativo no Processamento.`);
    if (input.motivo === 'OUTROS' && !input.justificativa?.trim()) {
      throw new ServiceError(422, 'Informe a justificativa ao selecionar "Outros".');
    }
    const agora = agoraIso();
    const just = input.justificativa?.trim() || undefined;
    Object.assign(ocorrencia, { status: 'DISPENSADA', concluidaEm: agora, responsavelFim: usuario });
    caso.naoConformidades.push({
      id: Date.now(),
      casoNumero: caso.numeroInterno,
      tipo: input.motivo as never,
      descricao: just ?? input.motivo,
      observacao: just,
      setor: 'Processamento',
      etapa: 'Processamento',
      etapaCodigo: 'PROCESSAMENTO',
      unidadeOrigem: caso.solicitacao.unidade ?? '',
      registradoPor: usuario,
      registradoEm: agora,
      status: 'ABERTA',
    });
    if (input.desfecho === 'RETORNO_MACROSCOPIA') {
      const novaSequencia = Math.max(...caso.etapas.map((e) => e.sequencia)) + 1;
      caso.etapas.push({
        etapa: 'MACROSCOPIA',
        sequencia: novaSequencia,
        status: 'PENDENTE',
        observacao: `RETORNO_ERRO_PROCESSAMENTO: ${just ?? input.motivo}`,
      });
      prepararRetornoErroMacroscopiaMock(caso.numeroInterno, novaSequencia, usuario);
      Object.assign(caso, { status: 'EM_MACROSCOPIA', etapaAtual: 'MACROSCOPIA', etapaAtualDesde: agora });
    } else {
      caso.status = 'DEVOLVIDO';
    }
    registrarHistorico(caso, usuario, 'Processamento', 'NAO_CONFORMIDADE', 'Não conformidade registrada no Processamento', just);
    return { desfecho: input.desfecho, caso: montarCaso(caso) };
  },
};
