/**
 * Implementação mock da bancada de Macroscopia, com as mesmas regras de
 * `src/controllers/macroscopia_controller.py` (inclusive a clivagem em cassetes).
 */
import { temLacunaPendente } from '../../../helpers/mascaras';
import { db, proximoId } from '../../../mocks/ap/db';
import type {
  AmostraMacroscopia,
  LaudoMacroscopicoVersao,
  CasseteMacroscopia,
  DescricaoAmostraMacroscopia,
  ItemMaterial,
  BancadaMacroscopia,
  CasoAp,
  CasoEtapa,
  ItemFilaMacroscopia,
  RegistroMacroscopia,
  RegistroMacroscopiaInput,
  Responsavel,
  SituacaoFilaMacroscopia,
  SituacaoRecebimento,
  CorrecaoLaudoInput,
  LaudoMacroscopicoVersoes,
  TextoLaudoAmostra,
} from '../../../types/ap';
import {
  CAMPOS_MATERIAL_AMOSTRA,
  camposMaterialDetalhe,
  FRAGMENTOS_MAXIMO,
  JUSTIFICATIVAS_SEM_CASSETE,
  materialAmostraEntrada,
  materialConsolidado,
  materialPorAmostra,
  ordemAmostra,
  resumoClivagemAmostra,
  rotuloAmostra,
  textoAmostra,
  textoDoCaso,
  totaisClivagem,
} from '../../../helpers/laudoMacroscopia';
import { ETAPAS, MOTIVOS_NC_BANCADA, TIPOS_NAO_CONFORMIDADE } from '../../../constants/ap';
import { ServiceError, type MacroscopiaService } from '../types';
import { coloracoesAtivasMock, nomesColoracoesMock } from './catalogoServiceMock';
import { agoraIso, casoInterno, copia, latencia, montarCaso, normalizarCodigo, registrarAuditoria, registrarHistorico } from './util';

export const STATUS_FORA_DA_FILA = new Set(['DEVOLVIDO', 'CANCELADO']);
export const STATUS_BLOQUEADOS: Record<string, string> = {
  DEVOLVIDO: 'Devolvido',
  CANCELADO: 'Cancelado',
  LAUDO_CONCLUIDO: 'Laudo concluído',
  EM_ARQUIVAMENTO: 'Em arquivamento',
  ARQUIVADO: 'Arquivado',
};

/** Ocorrência ativa mais recente da etapa (Macroscopia por padrão). */
export function ocorrenciaAtiva(caso: CasoAp, etapa: CasoEtapa['etapa'] = 'MACROSCOPIA'): CasoEtapa | undefined {
  return [...caso.etapas]
    .reverse()
    .find((item) => item.etapa === etapa && (item.status === 'PENDENTE' || item.status === 'EM_ANDAMENTO'));
}

export function itemFila(caso: CasoAp, ocorrencia: CasoEtapa): ItemFilaMacroscopia {
  const amostras = caso.solicitacao.amostras ?? [];
  return {
    numeroInterno: caso.numeroInterno,
    tipoExame: caso.tipoExame,
    status: caso.status,
    codigoSolicitacao: caso.solicitacao.codigoSolicitacao,
    nomePaciente: caso.solicitacao.nomePaciente,
    prontuario: caso.solicitacao.prontuario,
    procedimento: caso.procedimento,
    materiais: amostras.map((amostra) => amostra.descricaoMaterial).filter((descricao): descricao is string => !!descricao),
    quantidadeAmostras: caso.quantidade || amostras.length,
    urgente: caso.urgente,
    dataSolicitacao: caso.solicitacao.dataSolicitacao,
    dataEntradaSap: caso.dataEntradaSap,
    naEtapaDesde: caso.etapaAtualDesde || caso.dataEntradaSap,
    situacao: ocorrencia.status as ItemFilaMacroscopia['situacao'],
    iniciadaEm: ocorrencia.iniciadaEm ?? null,
    responsavel: ocorrencia.responsavelInicio ?? null,
    ...resumoRecebimento(caso, ocorrencia),
  };
}

// --- Recebimento por amostra (M18), espelho do backend -------------------------------------

interface RecebimentoMock {
  codigoAmostra: string;
  recebidaPor: Responsavel;
  recebidaEm: string;
  concluidaEm: string | null;
  /** Texto do laudo gravado na conclusão parcial da pessoa. */
  textoLaudo?: string;
}

const recebimentosMock = new Map<string, RecebimentoMock[]>();
const chaveRecebimento = (caso: CasoAp, ocorrencia: CasoEtapa) => `${caso.numeroInterno}#${ocorrencia.sequencia}`;

function recebimentosDa(caso: CasoAp, ocorrencia: CasoEtapa | null | undefined): Map<string, RecebimentoMock> {
  if (!ocorrencia) return new Map();
  return new Map((recebimentosMock.get(chaveRecebimento(caso, ocorrencia)) ?? []).map((item) => [item.codigoAmostra, item]));
}

const editavelPor = (item: RecebimentoMock | undefined, usuario?: Responsavel | null) =>
  !!item && !!usuario && !item.concluidaEm && item.recebidaPor.login === usuario.login;

function resumoRecebimento(caso: CasoAp, ocorrencia: CasoEtapa): Partial<ItemFilaMacroscopia> {
  const linhas = [...recebimentosDa(caso, ocorrencia).values()];
  const total = caso.quantidade || (caso.solicitacao.amostras ?? []).length;
  return {
    amostrasRecebidas: linhas.length ? linhas.length : ocorrencia.status === 'PENDENTE' ? 0 : total,
    amostrasConcluidas: linhas.filter((item) => item.concluidaEm).length,
    recebimentoPorAmostra: linhas.length > 0,
    responsaveisAmostras: [...new Set(linhas.map((item) => item.recebidaPor.nome))].sort(),
  };
}

function situacaoRecebimento(caso: CasoAp, ocorrencia: CasoEtapa | null | undefined, usuario?: Responsavel | null): SituacaoRecebimento {
  const amostras = amostrasDoCaso(caso);
  const recebimentos = recebimentosDa(caso, ocorrencia);
  const inteiro = !!ocorrencia && ocorrencia.status !== 'PENDENTE' && recebimentos.size === 0;
  return {
    modo: inteiro ? 'INTEIRO' : recebimentos.size ? 'POR_AMOSTRA' : 'NAO_RECEBIDO',
    total: amostras.length,
    recebidas: inteiro ? amostras.length : recebimentos.size,
    concluidas: [...recebimentos.values()].filter((item) => item.concluidaEm).length,
    amostras: amostras.map((amostra) => {
      const item = recebimentos.get(amostra.codigoAmostra);
      return {
        ...amostra,
        recebidaPor: item?.recebidaPor ?? (inteiro ? ocorrencia?.responsavelInicio ?? null : null),
        recebidaEm: item?.recebidaEm ?? (inteiro ? ocorrencia?.iniciadaEm ?? null : null),
        concluidaEm: item?.concluidaEm ?? null,
        minha: inteiro || editavelPor(item, usuario),
      };
    }),
  };
}

function exigirAmostraEditavel(caso: CasoAp, ocorrencia: CasoEtapa, codigo: string, usuario: Responsavel): void {
  const recebimentos = recebimentosDa(caso, ocorrencia);
  if (!recebimentos.size || editavelPor(recebimentos.get(codigo), usuario)) return;
  const numero = amostrasDoCaso(caso).find((item) => item.codigoAmostra === codigo)?.numeroAmostra ?? codigo;
  const item = recebimentos.get(codigo);
  if (!item) throw new ServiceError(409, `A amostra ${numero} ainda não foi recebida. Receba-a pela leitura do código na fila.`);
  if (item.recebidaPor.login !== usuario.login) {
    throw new ServiceError(403, `A amostra ${numero} foi recebida por ${item.recebidaPor.nome}; só essa pessoa pode alterá-la.`);
  }
  throw new ServiceError(409, `A amostra ${numero} já foi concluída e não pode ser alterada.`);
}

/** Rascunho único para várias pessoas: aplica só as amostras da pessoa, sobre a versão atual. */
function entradaMesclada<T extends RegistroMacroscopiaInput>(input: T, usuario: Responsavel): T {
  const caso = casoExistente(input.numeroInterno);
  const ocorrencia = ocorrenciaAtiva(caso);
  const recebimentos = recebimentosDa(caso, ocorrencia);
  if (!ocorrencia || !recebimentos.size) return input;
  const lista = registros.get(caso.numeroInterno) ?? [];
  const atual = lista[lista.length - 1]?.situacao === 'RASCUNHO' ? materialPorAmostra(copia(lista[lista.length - 1])) : undefined;
  const gravadas = new Map((atual?.descricoesAmostras ?? []).map((item) => [item.codigoAmostra, item]));
  const enviadas = new Map(input.descricoesAmostras.map((item) => [item.codigoAmostra.trim().toUpperCase(), item]));
  type Item = RegistroMacroscopiaInput['descricoesAmostras'][number];
  const descricoesAmostras = amostrasDoCaso(caso).flatMap((amostra): Item[] => {
    const codigo = amostra.codigoAmostra;
    const enviada = enviadas.get(codigo);
    if (editavelPor(recebimentos.get(codigo), usuario)) return enviada ? [enviada] : [];
    const gravada = gravadas.get(codigo);
    const normal = (valor: unknown) => (typeof valor === 'string' ? valor.trim() || null : valor ?? null);
    const campos = ['texto', 'justificativaSemCassete', 'mascaraTextoId', ...CAMPOS_MATERIAL_AMOSTRA] as const;
    const valor = (origem: unknown, campo: string) => (origem as Record<string, unknown> | undefined)?.[campo];
    if (enviada && campos.some((campo) => normal(valor(enviada, campo)) !== normal(valor(gravada, campo)))) {
      exigirAmostraEditavel(caso, ocorrencia, codigo, usuario);
    }
    return gravada ? [{ ...gravada, justificativaSemCassete: gravada.justificativaSemCassete ?? null }] : [];
  });
  return {
    ...input, versao: atual?.versao ?? 0, descricoesAmostras,
    tipoMaterial: null, medidas: null, pesoGramas: null, sobraEmFixador: null, rotaProcessamento: null,
  };
}

function temMaterialComCodigo(itens: ItemMaterial[], codigo: string): boolean {
  return itens.some((item) => item.codigo.toUpperCase() === codigo || temMaterialComCodigo(item.filhos ?? [], codigo));
}

/** Número interno, código de item (`-F2`, `-C1`, `-L3`, `-A`) ou etiqueta AGHU (código da solicitação). */
export function localizarCaso(codigo: string, etapa: CasoEtapa['etapa'] = 'MACROSCOPIA'): CasoAp {
  const leitura = normalizarCodigo(codigo);
  const porMaterial = db.casos.find((caso) => temMaterialComCodigo(caso.materiais ?? [], leitura));
  const direto = casoInterno(leitura) ?? porMaterial ?? casoInterno(leitura.replace(/-[FCL]\d+$/, ''));
  if (direto) return direto;
  const solicitacao = leitura.split(':')[0].replace(/-\d+$/, '');
  const candidatos = [solicitacao, /^\d{9,10}$/.test(solicitacao) ? solicitacao.slice(0, -3).replace(/^0+/, '') : ''];
  const casos = db.casos.filter((caso) => candidatos.includes(caso.solicitacao.codigoSolicitacao));
  const caso = casos.find((item) => item.etapaAtual === etapa) ?? casos[0];
  if (!caso) throw new ServiceError(404, `Nenhum caso recebido encontrado para o código ${leitura}.`);
  return caso;
}

/** Registros por número interno (o do fim da lista é o mais recente). */
const registros = new Map<string, RegistroMacroscopia[]>();
let proximoRegistroId = 1;
export const ROTULOS_ROTA = { HISTOTECNICO: 'Histotécnico', MANUAL: 'Manual' } as const;

/** Mesma regra do backend: amostras-raiz da árvore, com número e descrição do AGHU. */
export function amostrasDoCaso(caso: CasoAp): AmostraMacroscopia[] {
  const aghu = caso.solicitacao.amostras ?? [];
  const raizes = caso.materiais.filter((item) => (item.tipoItem ?? 'AMOSTRA') === 'AMOSTRA');
  const itens: Pick<ItemMaterial, 'codigo' | 'numeroAmostraAghu' | 'descricao'>[] = raizes.length
    ? raizes
    : aghu.map((_, indice) => ({ codigo: indice === 0 ? caso.numeroInterno : `${caso.numeroInterno}-F${indice + 1}` }));
  return itens.map((item, indice) => {
    const numero = String(item.numeroAmostraAghu ?? aghu[indice]?.numeroAmostra ?? indice + 1);
    const amostra = aghu.find((a) => String(a.numeroAmostra) === numero) ?? aghu[indice];
    return {
      codigoAmostra: item.codigo,
      numeroAmostra: numero,
      descricaoMaterial: amostra?.descricaoMaterial ?? item.descricao ?? '',
    };
  });
}

// --- Clivagem (espelha src/helpers/clivagem_helper.py) ------------------------------------

const ROTULO_CASSETE = /^([A-Z]{1,2})([1-9][0-9]?)?$/;

type CasseteMock = CasseteMacroscopia & { removidoEm?: string };
/** Cassetes por número interno, inclusive os removidos logicamente (o código nunca é reaproveitado). */
const cassetesPorCaso = new Map<string, CasseteMock[]>();

const base = (rotulo: string): string => ROTULO_CASSETE.exec(rotulo)?.[1] ?? rotulo;
const indiceLetra = (letras: string): number => [...letras].reduce((total, letra) => total * 26 + letra.charCodeAt(0) - 64, 0) - 1;
function letraDoIndice(indice: number): string {
  let letras = '';
  for (let n = indice + 1; n > 0; n = Math.floor((n - 1) / 26)) letras = String.fromCharCode(65 + ((n - 1) % 26)) + letras;
  return letras;
}
const ordemRotulo = (rotulo: string): number => {
  const partes = ROTULO_CASSETE.exec(rotulo);
  return partes ? indiceLetra(partes[1]) * 100 + Number(partes[2] ?? 0) : Number.MAX_SAFE_INTEGER;
};

export function cassetesAtivos(numeroInterno: string): CasseteMacroscopia[] {
  return (cassetesPorCaso.get(numeroInterno) ?? [])
    .filter((item) => !item.removidoEm)
    .map(({ removidoEm: _removido, ...item }) => copia(item))
    .sort((a, b) => ordemRotulo(a.rotulo) - ordemRotulo(b.rotulo));
}

function proximoRotulo(cassetes: CasseteMacroscopia[]): string {
  const usados = cassetes.map((item) => indiceLetra(base(item.rotulo)));
  return letraDoIndice(usados.length ? Math.max(...usados) + 1 : 0);
}

/** Reflete os cassetes ativos como filhos `BLOCO` das amostras na árvore do caso. */
function sincronizarArvore(caso: CasoAp): void {
  const ativos = cassetesAtivos(caso.numeroInterno);
  for (const raiz of caso.materiais) {
    raiz.filhos = [
      ...raiz.filhos.filter((filho) => filho.tipoItem !== 'BLOCO'),
      ...ativos.filter((item) => item.codigoAmostra === raiz.codigo).map((item): ItemMaterial => ({
        codigo: item.codigo, tipoItem: 'BLOCO', rotulo: item.rotulo, descricao: item.descricao ?? undefined,
        quantidadeFragmentos: item.quantidadeFragmentos, fragmentosVarios: item.fragmentosVarios,
        coloracoesEspeciais: item.coloracoesEspeciais, origem: 'ROTINA', status: 'DISPONIVEL',
        criadoPor: item.criadoPor, criadoEm: item.criadoEm, filhos: [],
      })),
    ];
  }
}

function camposCassete(
  input: { quantidadeFragmentos?: number | null; fragmentosVarios?: boolean; descricao?: string | null; coloracoesEspeciais?: string[] },
  preservadas: Set<string> = new Set(),
) {
  const quantidade = input.quantidadeFragmentos ?? null;
  const varios = !!input.fragmentosVarios;
  if (quantidade && varios) throw new ServiceError(422, 'Informe a quantidade de fragmentos ou “Vários”, não os dois.');
  if (quantidade !== null && (quantidade < 1 || quantidade > FRAGMENTOS_MAXIMO)) throw new ServiceError(400, "Erro de validação no campo 'quantidadeFragmentos'.");
  const ativas = new Set(coloracoesAtivasMock().map((item) => item.codigo));
  const coloracoes: string[] = [];
  for (const bruto of input.coloracoesEspeciais ?? []) {
    const codigo = bruto.trim().toUpperCase();
    if (codigo === 'HE') throw new ServiceError(422, 'A H&E é feita em todo cassete e não precisa ser marcada.');
    if (!ativas.has(codigo) && !preservadas.has(codigo)) throw new ServiceError(422, `A coloração ${bruto} não está ativa no catálogo.`);
    if (!coloracoes.includes(codigo)) coloracoes.push(codigo);
  }
  return { quantidadeFragmentos: varios ? null : quantidade, fragmentosVarios: varios, descricao: input.descricao?.trim() || null, coloracoesEspeciais: coloracoes };
}

function validarRotulo(bruto: string, codigoAmostra: string, cassetes: CasseteMacroscopia[], codigoAtual?: string): string {
  const rotulo = bruto.replace(/\s+/g, '').toUpperCase();
  if (!ROTULO_CASSETE.test(rotulo)) throw new ServiceError(422, 'Rótulo de cassete inválido: use a letra (A, B…) e, para subdividir, um número (B1, B2…).');
  const outros = cassetes.filter((item) => item.codigo !== codigoAtual);
  if (outros.some((item) => item.rotulo === rotulo)) throw new ServiceError(422, `O rótulo ${rotulo} já existe neste caso.`);
  const letra = base(rotulo);
  const mesmaLetra = outros.filter((item) => base(item.rotulo) === letra);
  if (mesmaLetra.some((item) => item.codigoAmostra !== codigoAmostra)) throw new ServiceError(422, `A letra ${letra} já está em cassete de outra amostra.`);
  if (rotulo === letra && mesmaLetra.length) throw new ServiceError(422, `O cassete ${letra} está subdividido; use ${letra}1, ${letra}2…`);
  if (rotulo !== letra && mesmaLetra.some((item) => item.rotulo === letra)) throw new ServiceError(422, `Renomeie o cassete ${letra} para ${letra}1 antes de criar outra subdivisão.`);
  return rotulo;
}

/** Clivagem só muda com a Macroscopia em andamento (mesmas guardas do registro). */
function clivagemEditavel(numeroInterno: string): { caso: CasoAp; ocorrencia: CasoEtapa } {
  const caso = casoExistente(numeroInterno);
  if (STATUS_BLOQUEADOS[caso.status]) throw new ServiceError(409, `O caso ${caso.numeroInterno} está "${STATUS_BLOQUEADOS[caso.status]}" e não aceita registro de macroscopia.`);
  const ocorrencia = ocorrenciaAtiva(caso);
  if (!ocorrencia) throw new ServiceError(409, `A macroscopia do caso ${caso.numeroInterno} já foi concluída e não pode ser alterada.`);
  if (ocorrencia.status !== 'EM_ANDAMENTO') throw new ServiceError(409, `Assuma o caso ${caso.numeroInterno} na bancada antes de registrar a macroscopia.`);
  return { caso, ocorrencia };
}

function cassetedaOcorrencia(caso: CasoAp, codigo: string, ocorrencia: CasoEtapa): CasseteMock {
  const cassete = (cassetesPorCaso.get(caso.numeroInterno) ?? []).find((item) => item.codigo === codigo.trim().toUpperCase() && !item.removidoEm);
  if (!cassete) throw new ServiceError(404, `Cassete ${codigo} não encontrado no caso ${caso.numeroInterno}.`);
  if (cassete.ocorrenciaMacroscopiaId !== ocorrencia.sequencia) {
    throw new ServiceError(409, `O cassete ${cassete.rotulo} é de uma macroscopia já concluída e não pode ser alterado.`);
  }
  return cassete;
}

function novoCassete(caso: CasoAp, codigoAmostra: string, rotulo: string, campos: ReturnType<typeof camposCassete>, ocorrencia: CasoEtapa, usuario: Responsavel): CasseteMock {
  const lista = cassetesPorCaso.get(caso.numeroInterno) ?? [];
  const cassete: CasseteMock = {
    codigo: `${caso.numeroInterno}-C${lista.length + 1}`, codigoAmostra, rotulo, ...campos,
    ocorrenciaMacroscopiaId: ocorrencia.sequencia, criadoPor: usuario, criadoEm: agoraIso(),
  };
  cassetesPorCaso.set(caso.numeroInterno, [...lista, cassete]);
  return cassete;
}

export function casoExistente(numeroInterno: string): CasoAp {
  const caso = casoInterno(numeroInterno);
  if (!caso) throw new ServiceError(404, `Caso ${normalizarCodigo(numeroInterno)} não encontrado.`);
  return caso;
}

function bancada(caso: CasoAp, usuario?: Responsavel | null): BancadaMacroscopia {
  const ocorrencia = ocorrenciaAtiva(caso) ?? null;
  const lista = registros.get(caso.numeroInterno) ?? [];
  const ultimo = lista[lista.length - 1] ?? null;
  const registro = ocorrencia ? (ultimo?.situacao === 'RASCUNHO' ? ultimo : null) : (ultimo?.situacao === 'CONCLUIDO' ? ultimo : null);
  const recebimentos = recebimentosDa(caso, ocorrencia);
  const editavelCaso = ocorrencia?.status === 'EM_ANDAMENTO' && !STATUS_BLOQUEADOS[caso.status] && (!registro || registro.situacao === 'RASCUNHO');
  return {
    caso: copia({
      numeroInterno: caso.numeroInterno, tipoExame: caso.tipoExame, status: caso.status, etapaAtual: caso.etapaAtual,
      urgente: caso.urgente, procedimento: caso.procedimento, quantidade: caso.quantidade,
      dataEntradaSap: caso.dataEntradaSap, solicitacao: caso.solicitacao,
    }),
    amostras: amostrasDoCaso(caso),
    ocorrencia: ocorrencia ? { ...ocorrencia } : null,
    registro: registro ? materialPorAmostra(copia(registro)) : null,
    editavel: editavelCaso,
    recebimento: situacaoRecebimento(caso, ocorrencia, usuario),
    amostrasEditaveis: amostrasDoCaso(caso)
      .filter((amostra) => editavelCaso && (!recebimentos.size || editavelPor(recebimentos.get(amostra.codigoAmostra), usuario)))
      .map((amostra) => amostra.codigoAmostra),
    cassetes: cassetesAtivos(caso.numeroInterno),
    laudos: copia(caso.laudoMacroscopico ?? []),
    catalogoColoracoes: coloracoesAtivasMock(),
    nomesColoracoes: nomesColoracoesMock(),
    justificativasSemCassete: Object.entries(JUSTIFICATIVAS_SEM_CASSETE).map(([codigo, rotulo]) => ({
      codigo: codigo as keyof typeof JUSTIFICATIVAS_SEM_CASSETE,
      rotulo: rotulo[0].toUpperCase() + rotulo.slice(1),
    })),
  };
}

/** Mesmas guardas e controle de versão do backend; devolve o registro gravado. */
function gravar(
  input: RegistroMacroscopiaInput,
  usuario: Responsavel,
  conclusao?: string,
  descricoesConcluidas?: DescricaoAmostraMacroscopia[],
): { caso: CasoAp; registro: RegistroMacroscopia } {
  const caso = casoExistente(input.numeroInterno);
  if (STATUS_BLOQUEADOS[caso.status]) throw new ServiceError(409, `O caso ${caso.numeroInterno} está "${STATUS_BLOQUEADOS[caso.status]}" e não aceita registro de macroscopia.`);
  const ocorrencia = ocorrenciaAtiva(caso);
  if (!ocorrencia) throw new ServiceError(409, `A macroscopia do caso ${caso.numeroInterno} já foi concluída e não pode ser alterada.`);
  if (ocorrencia.status !== 'EM_ANDAMENTO') throw new ServiceError(409, `Assuma o caso ${caso.numeroInterno} na bancada antes de registrar a macroscopia.`);
  const amostras = amostrasDoCaso(caso);
  const entradas = new Map(input.descricoesAmostras.map((item) => [item.codigoAmostra, item]));
  const descricoesAmostras = descricoesConcluidas ?? amostras.map((amostra) => ({
    ...amostra,
    texto: entradas.get(amostra.codigoAmostra)?.texto ?? '',
    justificativaSemCassete: entradas.get(amostra.codigoAmostra)?.justificativaSemCassete ?? null,
    mascaraTextoId: entradas.get(amostra.codigoAmostra)?.mascaraTextoId ?? null,
    ...materialAmostraEntrada(entradas.get(amostra.codigoAmostra), input),
  }));
  const consolidado = materialConsolidado(descricoesAmostras);
  const lista = registros.get(caso.numeroInterno) ?? [];
  const atual = lista[lista.length - 1]?.situacao === 'RASCUNHO' ? lista[lista.length - 1] : undefined;
  if ((atual?.versao ?? 0) !== input.versao) {
    throw new ServiceError(409, `O registro foi alterado por ${atual?.responsavel.nome ?? 'outro usuário'} (versão ${atual?.versao ?? 0}). Recarregue para ver as alterações antes de salvar.`);
  }
  const agora = agoraIso();
  const registro: RegistroMacroscopia = {
    id: atual?.id ?? proximoRegistroId++, casoNumero: caso.numeroInterno, casoEtapaId: ocorrencia.sequencia,
    situacao: conclusao === undefined ? 'RASCUNHO' : 'CONCLUIDO', versao: input.versao + 1,
    ...consolidado, descricoesAmostras, descricaoMacroscopica: conclusao ?? null, responsavel: usuario,
    criadoEm: atual?.criadoEm ?? agora, atualizadoEm: agora, registradoEm: conclusao === undefined ? null : agora,
  };
  registros.set(caso.numeroInterno, atual ? [...lista.slice(0, -1), registro] : [...lista, registro]);
  return { caso, registro };
}

export const macroscopiaServiceMock: MacroscopiaService = {
  async listarFila(situacao: SituacaoFilaMacroscopia = 'TODAS') {
    await latencia();
    return db.casos
      .filter((caso) => !STATUS_FORA_DA_FILA.has(caso.status))
      .flatMap((caso) => {
        const ocorrencia = ocorrenciaAtiva(caso);
        return ocorrencia ? [itemFila(caso, ocorrencia)] : [];
      })
      .filter((item) => situacao === 'TODAS' || item.situacao === situacao)
      .sort(
        (a, b) =>
          Number(b.urgente) - Number(a.urgente) ||
          a.dataSolicitacao.localeCompare(b.dataSolicitacao) ||
          a.numeroInterno.localeCompare(b.numeroInterno),
      );
  },

  async registrarChegada(codigo: string, usuario: Responsavel) {
    await latencia();
    const caso = localizarCaso(codigo);
    if (STATUS_BLOQUEADOS[caso.status]) {
      throw new ServiceError(409, `O caso ${caso.numeroInterno} está "${STATUS_BLOQUEADOS[caso.status]}" e não pode ser assumido na Macroscopia.`);
    }
    const ocorrencia = ocorrenciaAtiva(caso);
    if (!ocorrencia) {
      const etapaAtual = caso.etapaAtual ? ETAPAS[caso.etapaAtual] : 'nenhuma';
      throw new ServiceError(409, `O caso ${caso.numeroInterno} não está na Macroscopia (etapa atual: ${etapaAtual}).`);
    }
    if (ocorrencia.status === 'EM_ANDAMENTO') {
      return { registrada: false, ocorrencia: { ...ocorrencia }, assumidoPor: ocorrencia.responsavelInicio ?? null, caso: montarCaso(caso) };
    }
    const anterior = { ...ocorrencia };
    Object.assign(ocorrencia, { status: 'EM_ANDAMENTO', iniciadaEm: agoraIso(), responsavelInicio: usuario });
    const statusAnterior = caso.status;
    caso.status = 'EM_MACROSCOPIA';
    registrarHistorico(caso, usuario, 'Macroscopia', 'ETAPA_RECEBIDA', 'Recebido na Macroscopia', `Material assumido na bancada por ${usuario.nome}.`);
    registrarAuditoria(usuario, 'MACROSCOPIA_CHEGADA', `caso_ap:${caso.numeroInterno}`,
      { status: statusAnterior, ocorrencia: anterior }, { status: caso.status, ocorrencia: { ...ocorrencia } });
    return { registrada: true, ocorrencia: { ...ocorrencia }, assumidoPor: usuario, caso: montarCaso(caso) };
  },

  async consultarRecebimento(codigo, usuario) {
    await latencia();
    const caso = localizarCaso(codigo);
    if (STATUS_BLOQUEADOS[caso.status]) {
      throw new ServiceError(409, `O caso ${caso.numeroInterno} está "${STATUS_BLOQUEADOS[caso.status]}" e não pode ser assumido na Macroscopia.`);
    }
    const ocorrencia = ocorrenciaAtiva(caso);
    if (!ocorrencia) {
      const etapaAtual = caso.etapaAtual ? ETAPAS[caso.etapaAtual] : 'nenhuma';
      throw new ServiceError(409, `O caso ${caso.numeroInterno} não está na Macroscopia (etapa atual: ${etapaAtual}).`);
    }
    const amostras = amostrasDoCaso(caso);
    const leitura = normalizarCodigo(codigo);
    const sufixo = /^\d{10}$/.test(leitura) ? Number(leitura.slice(-3)) : /-(\d+)$/.exec(leitura)?.[1];
    // O número interno é também o código da 1ª amostra; lido, indica o caso, não a amostra.
    const amostraLida = leitura === caso.numeroInterno ? null : amostras.find((item) => item.codigoAmostra === leitura)?.codigoAmostra
      ?? (sufixo !== undefined ? amostras.find((item) => Number(item.numeroAmostra) === Number(sufixo))?.codigoAmostra : undefined)
      ?? null;
    return {
      numeroInterno: caso.numeroInterno, tipoExame: caso.tipoExame, urgente: caso.urgente,
      nomePaciente: caso.solicitacao.nomePaciente, amostraLida, ...situacaoRecebimento(caso, ocorrencia, usuario),
    };
  },

  async receberAmostras(codigo, selecao, usuario) {
    const consulta = await this.consultarRecebimento(codigo, usuario);
    const caso = casoExistente(consulta.numeroInterno);
    const ocorrencia = ocorrenciaAtiva(caso)!;
    const recebimentos = recebimentosDa(caso, ocorrencia);
    if (consulta.modo === 'INTEIRO') {
      throw new ServiceError(409, `O caso ${caso.numeroInterno} já foi recebido inteiro por ${ocorrencia.responsavelInicio?.nome ?? 'outra pessoa'} na Macroscopia.`);
    }
    const amostras = amostrasDoCaso(caso);
    const livres = amostras.filter((item) => !recebimentos.has(item.codigoAmostra)).map((item) => item.codigoAmostra);
    const marcadas = selecao === null ? livres : [...new Set(selecao.map(normalizarCodigo))];
    for (const item of marcadas) {
      const amostra = amostras.find((a) => a.codigoAmostra === item);
      if (!amostra) throw new ServiceError(422, `A amostra ${item} não pertence a este caso.`);
      const recebida = recebimentos.get(item);
      if (recebida) throw new ServiceError(409, `A amostra ${amostra.numeroAmostra} já foi recebida por ${recebida.recebidaPor.nome}.`);
    }
    if (!marcadas.length) throw new ServiceError(selecao === null ? 409 : 422, selecao === null ? `Todas as amostras do caso ${caso.numeroInterno} já foram recebidas.` : 'Marque ao menos uma amostra a receber.');
    if (!recebimentos.size && marcadas.length === amostras.length) {
      const chegada = await this.registrarChegada(caso.numeroInterno, usuario);
      return { ...(await this.consultarRecebimento(caso.numeroInterno, usuario)), registrada: chegada.registrada };
    }
    const agora = agoraIso();
    const primeiro = ocorrencia.status === 'PENDENTE';
    if (primeiro) {
      Object.assign(ocorrencia, { status: 'EM_ANDAMENTO', iniciadaEm: agora, responsavelInicio: usuario });
      caso.status = 'EM_MACROSCOPIA';
    }
    const novos = marcadas.map((codigoAmostra) => ({ codigoAmostra, recebidaPor: usuario, recebidaEm: agora, concluidaEm: null }));
    recebimentosMock.set(chaveRecebimento(caso, ocorrencia), [...recebimentos.values(), ...novos]);
    const numeros = amostras.filter((item) => marcadas.includes(item.codigoAmostra)).map((item) => item.numeroAmostra).join(', ');
    registrarHistorico(caso, usuario, 'Macroscopia', primeiro ? 'ETAPA_RECEBIDA' : 'AMOSTRAS_RECEBIDAS',
      primeiro ? 'Recebido na Macroscopia' : 'Amostras recebidas na Macroscopia',
      `Amostra${marcadas.length === 1 ? '' : 's'} ${numeros} recebida${marcadas.length === 1 ? '' : 's'} por ${usuario.nome} (${recebimentos.size + novos.length} de ${amostras.length}).`);
    registrarAuditoria(usuario, 'MACROSCOPIA_RECEBIMENTO_AMOSTRAS', `caso_ap:${caso.numeroInterno}`, null, { recebidas: novos });
    return { ...(await this.consultarRecebimento(caso.numeroInterno, usuario)), registrada: true };
  },

  async obterBancada(numeroInterno: string, usuario?: Responsavel) {
    await latencia();
    return bancada(casoExistente(numeroInterno), usuario);
  },

  async salvarRascunho(entradaOriginal, usuario) {
    await latencia();
    const casoAtual = casoExistente(entradaOriginal.numeroInterno);
    const recebimentosAtuais = recebimentosDa(casoAtual, ocorrenciaAtiva(casoAtual));
    const input = entradaMesclada(entradaOriginal, usuario);
    if (recebimentosAtuais.size && ![...recebimentosAtuais.values()].some((item) => editavelPor(item, usuario))) {
      throw new ServiceError(409, `O caso ${casoAtual.numeroInterno} não tem amostras sob a responsabilidade do usuário atual para alterar.`);
    }
    const { caso, registro } = gravar(input, usuario);
    registrarAuditoria(usuario, 'MACROSCOPIA_RASCUNHO', `caso_ap:${caso.numeroInterno}`, null, { versao: registro.versao });
    return copia(registro);
  },

  async concluir(entradaOriginal, usuario) {
    await latencia();
    let input = entradaMesclada(entradaOriginal, usuario);
    const caso = casoExistente(input.numeroInterno);
    const amostras = amostrasDoCaso(caso);
    // M18: com recebimento por amostra, cada pessoa conclui as suas; a última fecha o caso.
    const ocorrenciaAtual = ocorrenciaAtiva(caso);
    const recebimentos = recebimentosDa(caso, ocorrenciaAtual);
    const minhas = [...recebimentos.values()].filter((item) => editavelPor(item, usuario)).map((item) => item.codigoAmostra);
    if (recebimentos.size && !minhas.length) throw new ServiceError(409, `O caso ${caso.numeroInterno} não tem amostras sob a responsabilidade do usuário atual para concluir.`);
    const faltam = recebimentos.size
      ? amostras.filter((item) => !minhas.includes(item.codigoAmostra) && !recebimentos.get(item.codigoAmostra)?.concluidaEm)
      : [];
    if (recebimentos.size) {
      const proprios = (input.textosLaudo ?? []).filter((item) => minhas.includes(item.codigoAmostra.trim().toUpperCase()));
      const alheios = [...recebimentos.values()].filter((item) => !minhas.includes(item.codigoAmostra) && item.textoLaudo)
        .map((item) => ({ codigoAmostra: item.codigoAmostra, texto: item.textoLaudo! }));
      input = { ...input, textosLaudo: [...proprios, ...alheios], textoLaudo: undefined };
    }
    const entradas = new Map(input.descricoesAmostras.map((item) => [item.codigoAmostra, item]));
    const sequencia = ocorrenciaAtiva(caso)?.sequencia;
    const cassetes = cassetesAtivos(caso.numeroInterno).filter((item) => item.ocorrenciaMacroscopiaId === sequencia);
    const descricoes: DescricaoAmostraMacroscopia[] = amostras.map((amostra) => {
      const daAmostra = cassetes.filter((item) => item.codigoAmostra === amostra.codigoAmostra).map(
        ({ codigo, rotulo, quantidadeFragmentos, fragmentosVarios, descricao, coloracoesEspeciais }) =>
          ({ codigo, rotulo, quantidadeFragmentos, fragmentosVarios, descricao, coloracoesEspeciais }),
      );
      return {
        ...amostra,
        texto: entradas.get(amostra.codigoAmostra)?.texto.trim() ?? '',
        justificativaSemCassete: daAmostra.length ? null : entradas.get(amostra.codigoAmostra)?.justificativaSemCassete ?? null,
        mascaraTextoId: entradas.get(amostra.codigoAmostra)?.mascaraTextoId ?? null,
        ...materialAmostraEntrada(entradas.get(amostra.codigoAmostra), input),
        cassetes: daAmostra,
      };
    });
    const daAmostra = (item: DescricaoAmostraMacroscopia) => `a${rotuloAmostra(item).slice(1)}`;
    const avaliadas = recebimentos.size ? descricoes.filter((item) => minhas.includes(item.codigoAmostra)) : descricoes;
    const pendencias = [
      ...avaliadas.filter((item) => !item.tipoMaterial).map((item) => `Informe o tipo de material da ${daAmostra(item)}.`),
      ...avaliadas.filter((item) => !item.texto).map((item) => `Descreva a a${rotuloAmostra(item).slice(1)}.`),
      ...avaliadas.filter((item) => temLacunaPendente(item.texto)).map((item) => `Preencha as lacunas da máscara na a${rotuloAmostra(item).slice(1)}.`),
      ...avaliadas.flatMap((item) => [
        ...(item.sobraEmFixador === null || item.sobraEmFixador === undefined ? [`Informe se há sobra em fixador na ${daAmostra(item)}.`] : []),
        ...(item.rotaProcessamento ? [] : [`Informe a rota de processamento da ${daAmostra(item)}.`]),
      ]),
      ...avaliadas.flatMap((item) => [
        ...(!item.cassetes?.length && !item.justificativaSemCassete ? [`Registre ao menos um cassete da a${rotuloAmostra(item).slice(1)} ou justifique a ausência.`] : []),
        ...(item.cassetes ?? []).filter((c) => !c.fragmentosVarios && !c.quantidadeFragmentos).map((c) => `Informe os fragmentos do cassete ${c.rotulo}.`),
      ]),
    ];
    if (pendencias.length) throw new ServiceError(422, pendencias.join(' '));
    const nomesColoracoes = nomesColoracoesMock();
    const clivagem = (item: DescricaoAmostraMacroscopia) => resumoClivagemAmostra(item.cassetes ?? [], item.justificativaSemCassete, nomesColoracoes);
    if (faltam.length) {
      // Conclusão parcial: grava o texto das amostras da pessoa e as fecha; o caso fica na Macroscopia.
      const editadosParciais = new Map((input.textosLaudo ?? []).map((item) => [item.codigoAmostra.trim().toUpperCase(), item.texto.trim()]));
      const agoraParcial = agoraIso();
      for (const codigo of minhas) {
        const item = descricoes.find((d) => d.codigoAmostra === codigo)!;
        const texto = editadosParciais.get(codigo) || textoAmostra({ ...item, clivagem: clivagem(item) });
        if (temLacunaPendente(texto)) throw new ServiceError(422, `Preencha as lacunas da máscara no texto da a${rotuloAmostra(item).slice(1)}.`);
        Object.assign(recebimentos.get(codigo)!, { textoLaudo: texto, concluidaEm: agoraParcial });
      }
      gravar(input, usuario);
      registrarHistorico(caso, usuario, 'Macroscopia', 'MACROSCOPIA_AMOSTRAS_CONCLUIDAS', 'Amostras concluídas na Macroscopia',
        `Amostras concluídas por ${usuario.nome}. Faltam as amostras ${faltam.map((item) => item.numeroAmostra).join(', ')}.`);
      registrarAuditoria(usuario, 'MACROSCOPIA_AMOSTRAS_CONCLUIDAS', `caso_ap:${caso.numeroInterno}`, null, { amostras: minhas });
      return bancada(caso, usuario);
    }
    for (const codigo of minhas) recebimentos.get(codigo)!.concluidaEm = agoraIso();
    // M17: um texto por amostra; o texto do caso junta todos. `textoLaudo` sozinho é o cliente antigo.
    const editados = new Map((input.textosLaudo ?? []).map((item) => [item.codigoAmostra.trim().toUpperCase(), item.texto.trim()]));
    const desconhecida = [...editados.keys()].find((codigo) => !descricoes.some((item) => item.codigoAmostra === codigo));
    if (desconhecida) throw new ServiceError(422, `A amostra ${desconhecida} não pertence a este caso.`);
    let laudo: string;
    let textosAmostras: TextoLaudoAmostra[] | null = null;
    if (input.textoLaudo?.trim() && !editados.size) {
      laudo = input.textoLaudo.trim();
      if (temLacunaPendente(laudo)) throw new ServiceError(422, 'Preencha as lacunas da máscara no texto do laudo.');
    } else {
      const versoesAnteriores = new Map((laudoVigente(caso)?.textosAmostras ?? []).map((item) => [item.codigoAmostra, item.versao]));
      textosAmostras = [...descricoes].sort(ordemAmostra).map((item) => ({
        codigoAmostra: item.codigoAmostra, numeroAmostra: item.numeroAmostra, descricaoMaterial: item.descricaoMaterial,
        texto: editados.get(item.codigoAmostra) || textoAmostra({ ...item, clivagem: clivagem(item) }),
        versao: (versoesAnteriores.get(item.codigoAmostra) ?? 0) + 1,
      }));
      const comLacuna = textosAmostras.filter((item) => temLacunaPendente(item.texto));
      if (comLacuna.length) {
        throw new ServiceError(422, comLacuna.map((item) => `Preencha as lacunas da máscara no texto da a${rotuloAmostra(item).slice(1)}.`).join(' '));
      }
      laudo = textoDoCaso(caso.numeroInterno, textosAmostras);
    }
    const { registro } = gravar(input, usuario, laudo, descricoes);
    const ocorrencia = ocorrenciaAtiva(caso)!;
    const agora = agoraIso();
    registrarVersaoLaudo(caso, {
      registroMacroscopiaId: registro.id, texto: laudo, textosAmostras, autor: usuario, registradoEm: agora,
      motivoCorrecao: laudoVigente(caso) ? 'Nova macroscopia após revisão da peça' : null,
    });
    Object.assign(ocorrencia, { status: 'CONCLUIDA', concluidaEm: agora, responsavelFim: usuario });
    caso.etapas.push({ etapa: 'PROCESSAMENTO', sequencia: Math.max(...caso.etapas.map((e) => e.sequencia)) + 1, status: 'PENDENTE' });
    Object.assign(caso, { status: 'EM_PROCESSAMENTO', etapaAtual: 'PROCESSAMENTO', etapaAtualDesde: agora });
    caso.registros.push({
      etapa: 'MACROSCOPIA', titulo: 'Descrição macroscópica', texto: laudo, responsavel: usuario, registradoEm: agora,
      campos: [
        ...camposMaterialDetalhe(descricoes),
        ...(cassetes.length ? [{ rotulo: 'Clivagem', valor: totaisClivagem(cassetes) }] : []),
      ],
    });
    registrarHistorico(caso, usuario, 'Macroscopia', 'MACROSCOPIA_CONCLUIDA', 'Macroscopia concluída',
      `Laudo da macroscopia registrado (${amostras.length} ${amostras.length === 1 ? 'amostra' : 'amostras'}, ${cassetes.length} ${cassetes.length === 1 ? 'cassete' : 'cassetes'}). Encaminhado para ${ETAPAS.PROCESSAMENTO}.`);
    registrarAuditoria(usuario, 'MACROSCOPIA_CONCLUIDA', `caso_ap:${caso.numeroInterno}`, null, { versao: registro.versao });
    return bancada(caso, usuario);
  },

  async criarCassete(input, usuario) {
    await latencia();
    const { caso, ocorrencia } = clivagemEditavel(input.numeroInterno);
    const codigoAmostra = input.codigoAmostra.trim().toUpperCase();
    const amostra = amostrasDoCaso(caso).find((item) => item.codigoAmostra === codigoAmostra);
    if (!amostra) throw new ServiceError(422, `A amostra ${codigoAmostra} não pertence a este caso.`);
    const ativos = cassetesAtivos(caso.numeroInterno);
    const rotulo = validarRotulo(input.rotulo || proximoRotulo(ativos), codigoAmostra, ativos);
    // M16: a descrição é da amostra; o cassete novo não herda descrição.
    const campos = camposCassete(input);
    const criado = novoCassete(caso, codigoAmostra, rotulo, campos, ocorrencia, usuario);
    sincronizarArvore(caso);
    registrarAuditoria(usuario, 'MACROSCOPIA_CASSETE_CRIADO', `item_material:${criado.codigo}`, null, { ...criado });
    return { cassetes: cassetesAtivos(caso.numeroInterno) };
  },

  async alterarCassete(input, usuario) {
    await latencia();
    const { caso, ocorrencia } = clivagemEditavel(input.numeroInterno);
    const cassete = cassetedaOcorrencia(caso, input.codigo, ocorrencia);
    const anterior = { ...cassete };
    const rotulo = validarRotulo(input.rotulo, cassete.codigoAmostra, cassetesAtivos(caso.numeroInterno), cassete.codigo);
    const campos = camposCassete(input, new Set(anterior.coloracoesEspeciais));
    Object.assign(cassete, { rotulo, ...campos, descricao: campos.descricao ?? anterior.descricao ?? null });
    sincronizarArvore(caso);
    registrarAuditoria(usuario, 'MACROSCOPIA_CASSETE_ALTERADO', `item_material:${cassete.codigo}`, anterior, { ...cassete });
    return { cassetes: cassetesAtivos(caso.numeroInterno) };
  },

  async removerCassete(numeroInterno, codigo, usuario) {
    await latencia();
    const { caso, ocorrencia } = clivagemEditavel(numeroInterno);
    const cassete = cassetedaOcorrencia(caso, codigo, ocorrencia);
    const anterior = { ...cassete };
    cassete.removidoEm = agoraIso();
    registrarAuditoria(usuario, 'MACROSCOPIA_CASSETE_REMOVIDO', `item_material:${cassete.codigo}`, anterior, { ...cassete });
    // M16: a subdivisão que sobra sozinha volta à letra simples (A1 → A).
    const letra = base(cassete.rotulo);
    const restantes = (cassetesPorCaso.get(caso.numeroInterno) ?? []).filter((item) => !item.removidoEm && base(item.rotulo) === letra);
    if (restantes.length === 1 && restantes[0].rotulo !== letra) {
      const antes = { ...restantes[0] };
      restantes[0].rotulo = letra;
      registrarAuditoria(usuario, 'MACROSCOPIA_CASSETE_ALTERADO', `item_material:${antes.codigo}`, antes, { ...restantes[0] });
    }
    sincronizarArvore(caso);
    return { cassetes: cassetesAtivos(caso.numeroInterno) };
  },

  async subdividirCassete(input, usuario) {
    await latencia();
    const { caso, ocorrencia } = clivagemEditavel(input.numeroInterno);
    const origem = cassetedaOcorrencia(caso, input.codigo, ocorrencia);
    const letra = base(origem.rotulo);
    const antes = cassetesAtivos(caso.numeroInterno).filter((item) => base(item.rotulo) === letra);
    let renomeado: CasseteMock | null = null;
    if (origem.rotulo === letra) {
      origem.rotulo = `${letra}1`;
      renomeado = { ...origem };
    }
    const numeros = cassetesAtivos(caso.numeroInterno).filter((item) => base(item.rotulo) === letra).map((item) => ordemRotulo(item.rotulo) % 100);
    const rotulo = `${letra}${Math.max(0, ...numeros) + 1}`;
    if (!ROTULO_CASSETE.test(rotulo)) throw new ServiceError(422, `O cassete ${letra} já tem o máximo de subdivisões.`);
    const criado = novoCassete(caso, origem.codigoAmostra, rotulo, {
      quantidadeFragmentos: null, fragmentosVarios: false, descricao: null, coloracoesEspeciais: [],
    }, ocorrencia, usuario);
    sincronizarArvore(caso);
    registrarAuditoria(usuario, 'MACROSCOPIA_CASSETE_SUBDIVIDIDO', `item_material:${origem.codigo}`, { cassetes: antes }, { renomeado, criado: { ...criado } });
    return { cassetes: cassetesAtivos(caso.numeroInterno) };
  },

  async registrarNaoConformidade(input, usuario) {
    await latencia();
    const caso = casoExistente(input.numeroInterno);
    const numero = caso.numeroInterno;
    if (STATUS_BLOQUEADOS[caso.status]) throw new ServiceError(409, `O caso ${numero} está "${STATUS_BLOQUEADOS[caso.status]}" e não aceita não conformidade.`);
    const ocorrencia = ocorrenciaAtiva(caso);
    if (!ocorrencia) throw new ServiceError(409, `O caso ${numero} não está na Macroscopia.`);
    if (!MOTIVOS_NC_BANCADA.includes(input.tipo)) throw new ServiceError(422, 'Motivo de não conformidade não disponível na bancada.');
    const texto = input.descricao?.trim() ?? '';
    if (input.tipo === 'OUTROS' && !texto) throw new ServiceError(422, 'Descreva a não conformidade no motivo “Outros”.');
    const descricao = texto || TIPOS_NAO_CONFORMIDADE[input.tipo];
    const cancelar = input.macroSalvaNoAghu;
    if (!cancelar && laudoVigente(caso)) {
      throw new ServiceError(422, 'A macroscopia deste caso já foi concluída antes: a não conformidade só pode cancelar o exame.');
    }
    const agora = agoraIso();
    Object.assign(ocorrencia, {
      status: 'DISPENSADA', concluidaEm: agora, responsavelFim: usuario,
      observacao: `${cancelar ? 'EXAME_CANCELADO' : 'DEVOLVIDA_RECEPCAO'}: ${TIPOS_NAO_CONFORMIDADE[input.tipo]} — ${descricao}`,
    });
    const naoConformidade = {
      id: proximoId('naoConformidade'), casoNumero: numero, solicitacaoCodigo: caso.solicitacao.codigoSolicitacao,
      tipo: input.tipo, descricao, observacao: input.observacao?.trim() || undefined, setor: 'Macroscopia', etapa: 'Macroscopia',
      etapaCodigo: 'MACROSCOPIA' as const, unidadeOrigem: caso.solicitacao.unidade, registradoPor: usuario, registradoEm: agora,
      status: cancelar ? 'RESOLVIDA' as const : 'ABERTA' as const,
    };
    db.naoConformidades.push(naoConformidade);
    registrarHistorico(caso, usuario, 'Macroscopia', 'NAO_CONFORMIDADE', 'Não conformidade registrada',
      `${TIPOS_NAO_CONFORMIDADE[input.tipo]} — ${descricao} (identificada na Macroscopia).`);
    if (cancelar) {
      caso.status = 'CANCELADO';
      caso.cancelamento = { motivo: `Não conformidade na Macroscopia: ${descricao}. Abrir nova solicitação no AGHU.`, canceladoPor: usuario, canceladoEm: agora };
      registrarHistorico(caso, usuario, 'Macroscopia', 'CASO_CANCELADO', 'Exame cancelado',
        'A macro já havia salvo no AGHU: o exame foi cancelado e a Recepção deve abrir nova solicitação.');
    } else {
      caso.status = 'DEVOLVIDO';
      db.devolucoes.push({
        id: proximoId('devolucao'), naoConformidadeId: naoConformidade.id, casoNumero: numero,
        solicitacaoCodigo: caso.solicitacao.codigoSolicitacao, unidadeOrigem: caso.solicitacao.unidade, devolvidoPor: usuario,
        novaAmostraSolicitada: true, situacao: 'AGUARDANDO_NOVA_AMOSTRA', devolvidaEm: agora,
      });
      // A amostra que volta é nova (decisão de 08/12): os cassetes desta ocorrência são descartados.
      const descartados = (cassetesPorCaso.get(numero) ?? [])
        .filter((item) => !item.removidoEm && item.ocorrenciaMacroscopiaId === ocorrencia.sequencia);
      descartados.forEach((item) => { item.removidoEm = agora; });
      registrarHistorico(caso, usuario, 'Macroscopia', 'DEVOLUCAO', 'Devolvido à Recepção',
        'A macro ainda não havia salvo no AGHU: a Recepção cancela o recebimento e regulariza com a mesma solicitação.'
        + (descartados.length ? ` Cassetes descartados: ${descartados.map((item) => item.rotulo).join(', ')}.` : ''));
    }
    registrarAuditoria(usuario, 'MACROSCOPIA_NAO_CONFORMIDADE', `caso_ap:${numero}`, null, { status: caso.status, desfecho: cancelar ? 'CANCELAR_EXAME' : 'DEVOLVER_RECEPCAO' });
    return { desfecho: cancelar ? 'CANCELAR_EXAME' : 'DEVOLVER_RECEPCAO', caso: montarCaso(caso) };
  },

  async corrigirLaudo(input, usuario) {
    await latencia();
    const caso = casoExistente(input.numeroInterno);
    const numero = caso.numeroInterno;
    if (STATUS_BLOQUEADOS[caso.status]) throw new ServiceError(409, `O caso ${numero} está "${STATUS_BLOQUEADOS[caso.status]}" e não aceita correção do laudo.`);
    const texto = input.texto.trim();
    const motivo = input.motivo.trim();
    if (!motivo) throw new ServiceError(422, 'Informe o motivo da correção.');
    if (!texto) throw new ServiceError(422, 'O texto do laudo não pode ficar vazio.');
    const vigente = laudoVigente(caso);
    if (!vigente) throw new ServiceError(409, `O caso ${numero} ainda não tem laudo macroscópico.`);
    if (vigente.textosAmostras?.length) return corrigirTextoAmostra(caso, vigente, input, texto, motivo, usuario);
    if (input.codigoAmostra) {
      throw new ServiceError(422, 'Este laudo está no formato anterior (texto único do caso): corrija o texto do caso, sem escolher amostra.');
    }
    if (vigente.versao !== input.versaoVigente) {
      throw new ServiceError(409, `O laudo do caso ${numero} já está na versão ${vigente.versao}. Recarregue a página antes de corrigir.`);
    }
    if (texto === vigente.texto.trim()) throw new ServiceError(422, 'O texto corrigido é igual ao da versão vigente.');
    if (temLacunaPendente(texto)) throw new ServiceError(422, 'Preencha as lacunas da máscara no texto do laudo.');
    const agora = agoraIso();
    const nova = registrarVersaoLaudo(caso, {
      registroMacroscopiaId: vigente.registroMacroscopiaId, texto, autor: usuario, registradoEm: agora, motivoCorrecao: motivo,
    });
    // O detalhe mostra no registro da macro o texto da versão vigente.
    const registroMacro = [...caso.registros].reverse().find((item) => item.etapa === 'MACROSCOPIA');
    if (registroMacro) registroMacro.texto = texto;
    registrarHistorico(caso, usuario, 'Macroscopia', 'LAUDO_MACROSCOPICO_CORRIGIDO', 'Laudo macroscópico corrigido',
      `Versão ${nova.versao} (substitui a versão ${vigente.versao}). Motivo: ${motivo}`);
    registrarAuditoria(usuario, 'MACROSCOPIA_LAUDO_CORRIGIDO', `caso_ap:${numero}`, { versao: vigente.versao }, { versao: nova.versao, motivo });
    return { vigente: copia(nova), versoes: copia(caso.laudoMacroscopico ?? []) };
  },

  async umCassetePorAmostra(numeroInterno, usuario) {
    await latencia();
    const { caso, ocorrencia } = clivagemEditavel(numeroInterno);
    const criados: CasseteMock[] = [];
    for (const amostra of amostrasDoCaso(caso)) {
      const ativos = cassetesAtivos(caso.numeroInterno);
      if (ativos.some((item) => item.codigoAmostra === amostra.codigoAmostra)) continue;
      criados.push(novoCassete(caso, amostra.codigoAmostra, proximoRotulo(ativos), {
        quantidadeFragmentos: null, fragmentosVarios: false, descricao: null, coloracoesEspeciais: [],
      }, ocorrencia, usuario));
    }
    if (criados.length) {
      sincronizarArvore(caso);
      registrarAuditoria(usuario, 'MACROSCOPIA_CASSETES_POR_AMOSTRA', `caso_ap:${caso.numeroInterno}`, null, { cassetes: criados });
    }
    return { cassetes: cassetesAtivos(caso.numeroInterno), criados: criados.length };
  },
};

/** Último registro concluído do caso (o Processamento mostra a rota definida na macro). */
export function ultimoRegistroConcluido(numeroInterno: string): RegistroMacroscopia | undefined {
  return [...(registros.get(numeroInterno) ?? [])].reverse().find((item) => item.situacao === 'CONCLUIDO');
}

/**
 * Ao retornar por erro do Processamento à Macroscopia: cria novo rascunho v1 copiando
 * o último registro concluído (sem tocá-lo) e reatribui os cassetes ativos à nova ocorrência.
 */
export function prepararRetornoErroMacroscopiaMock(
  numeroInterno: string,
  novaSequenciaOcorrencia: number,
  usuario: Responsavel,
): void {
  const ultimo = ultimoRegistroConcluido(numeroInterno);
  if (ultimo) {
    const agora = agoraIso();
    const rascunho: RegistroMacroscopia = {
      id: proximoRegistroId++,
      casoNumero: numeroInterno,
      casoEtapaId: novaSequenciaOcorrencia,
      situacao: 'RASCUNHO',
      versao: 1,
      tipoMaterial: ultimo.tipoMaterial,
      descricoesAmostras: ultimo.descricoesAmostras.map(({ cassetes: _cassetes, ...amostra }) => copia(amostra)),
      descricaoMacroscopica: ultimo.descricaoMacroscopica,
      sobraEmFixador: ultimo.sobraEmFixador,
      pesoGramas: ultimo.pesoGramas,
      medidas: ultimo.medidas,
      rotaProcessamento: ultimo.rotaProcessamento,
      responsavel: copia(ultimo.responsavel ?? usuario),
      criadoEm: agora,
      atualizadoEm: agora,
      registradoEm: null,
    };
    const lista = registros.get(numeroInterno) ?? [];
    registros.set(numeroInterno, [...lista, rascunho]);
  }
  for (const cassete of cassetesPorCaso.get(numeroInterno) ?? []) {
    if (!cassete.removidoEm) {
      cassete.ocorrenciaMacroscopiaId = novaSequenciaOcorrencia;
    }
  }
}

/** A vigente é a única versão não substituída. */
function laudoVigente(caso: CasoAp): LaudoMacroscopicoVersao | undefined {
  return [...(caso.laudoMacroscopico ?? [])].reverse().find((item) => item.status === 'CONCLUIDO');
}

/** Grava nova versão do laudo; a vigente, se houver, passa a SUBSTITUIDO. */
/** Correção de uma amostra (M17): só ela sobe de versão; o texto do caso é refeito. */
function corrigirTextoAmostra(
  caso: CasoAp,
  vigente: LaudoMacroscopicoVersao,
  input: CorrecaoLaudoInput,
  texto: string,
  motivo: string,
  usuario: Responsavel,
): LaudoMacroscopicoVersoes {
  const numero = caso.numeroInterno;
  const codigo = (input.codigoAmostra ?? '').trim().toUpperCase();
  if (!codigo) throw new ServiceError(422, 'Escolha a amostra cujo texto será corrigido.');
  const retrato = (vigente.textosAmostras ?? []).map((item) => ({ ...item }));
  const alvo = retrato.find((item) => item.codigoAmostra === codigo);
  if (!alvo) throw new ServiceError(422, `A amostra ${codigo} não pertence a este caso.`);
  const rotulo = rotuloAmostra(alvo);
  if (alvo.versao !== input.versaoVigente) {
    throw new ServiceError(409, `O texto da a${rotulo.slice(1)} já está na versão ${alvo.versao}. Recarregue a página antes de corrigir.`);
  }
  if (texto === alvo.texto.trim()) throw new ServiceError(422, 'O texto corrigido é igual ao da versão vigente.');
  if (temLacunaPendente(texto)) throw new ServiceError(422, 'Preencha as lacunas da máscara no texto do laudo.');
  const versaoAnterior = alvo.versao;
  Object.assign(alvo, { texto, versao: alvo.versao + 1 });
  const textoCaso = textoDoCaso(numero, retrato);
  const nova = registrarVersaoLaudo(caso, {
    registroMacroscopiaId: vigente.registroMacroscopiaId, texto: textoCaso, textosAmostras: retrato, autor: usuario,
    registradoEm: agoraIso(), motivoCorrecao: `Amostra ${alvo.numeroAmostra}: ${motivo}`,
  });
  const registroMacro = [...caso.registros].reverse().find((item) => item.etapa === 'MACROSCOPIA');
  if (registroMacro) registroMacro.texto = textoCaso;
  registrarHistorico(caso, usuario, 'Macroscopia', 'LAUDO_MACROSCOPICO_CORRIGIDO', 'Laudo macroscópico corrigido',
    `${rotulo}: versão ${alvo.versao} (substitui a versão ${versaoAnterior}). Motivo: ${motivo}`);
  registrarAuditoria(usuario, 'MACROSCOPIA_LAUDO_CORRIGIDO', `caso_ap:${numero}`,
    { versao: vigente.versao, amostra: codigo, versaoAmostra: versaoAnterior }, { versao: nova.versao, amostra: codigo, versaoAmostra: alvo.versao, motivo });
  return { vigente: copia(nova), versoes: copia(caso.laudoMacroscopico ?? []) };
}

function registrarVersaoLaudo(
  caso: CasoAp,
  dados: Pick<LaudoMacroscopicoVersao, 'registroMacroscopiaId' | 'texto' | 'autor' | 'registradoEm' | 'motivoCorrecao'>
    & { textosAmostras?: TextoLaudoAmostra[] | null },
): LaudoMacroscopicoVersao {
  const versoes = (caso.laudoMacroscopico ??= []);
  const vigente = laudoVigente(caso);
  if (vigente) vigente.status = 'SUBSTITUIDO';
  const nova: LaudoMacroscopicoVersao = {
    id: proximoId('laudoMacroscopico'), casoNumero: caso.numeroInterno, tipo: 'LAUDO_MACROSCOPICO',
    casoEtapaId: null, versao: (vigente?.versao ?? 0) + 1, versaoAnteriorId: vigente?.id ?? null, status: 'CONCLUIDO', ...dados,
  };
  versoes.push(nova);
  return nova;
}

