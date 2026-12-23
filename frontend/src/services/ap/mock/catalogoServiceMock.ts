/**
 * Implementação mock dos catálogos técnicos vivos (Anticorpos e Colorações Especiais),
 * compartilhada com os mocks de IHQ, Macroscopia e Processamento.
 */
import { CATALOGO_COLORACOES } from '../../../constants/ap';
import type {
  AnticorpoCatalogo,
  AnticorpoCatalogoItem,
  AnticorpoInput,
  AtualizarColoracaoEspecialInput,
  ColoracaoEspecial,
  ColoracaoEspecialInput,
  ColoracaoEspecialItem,
  FiltrosCatalogo,
  Responsavel,
} from '../../../types/ap';
import { ServiceError, type CatalogoService } from '../types';
import { agoraIso, copia, latencia, normalizarTexto, registrarAuditoria } from './util';

const AUTORIA_SISTEMA: Responsavel = { login: 'sistema', nome: 'Carga inicial do sistema' };
const DATA_INICIAL = '2026-11-01T08:00:00.000Z';
const CODIGO_COLORACAO_REGEX = /^[A-Z0-9_]+$/;

const NOMES_ANTICORPOS_INICIAIS = [
  'HER2',
  'PMS2',
  'MLH1',
  'MSH6',
  'MSH2',
  'P63',
  'Ki-67',
  'RE',
  'RP',
  'CD20',
  'CD3',
  'CD30',
  'CDX2',
  'CK7',
  'CK20',
  'TTF-1',
  'S100',
];

const anticorpos: AnticorpoCatalogoItem[] = NOMES_ANTICORPOS_INICIAIS.map((nome, indice) => ({
  id: indice + 1,
  nome,
  sigla: nome,
  descricao: null,
  disponivelInternamentePadrao: true,
  ativo: true,
  criadoPor: AUTORIA_SISTEMA,
  criadoEm: DATA_INICIAL,
  atualizadoPor: AUTORIA_SISTEMA,
  atualizadoEm: DATA_INICIAL,
}));

const coloracoes: ColoracaoEspecialItem[] = CATALOGO_COLORACOES.map((item, indice) => ({
  id: indice + 1,
  codigo: item.codigo,
  nome: item.nome,
  ativo: true,
  criadoPor: AUTORIA_SISTEMA,
  criadoEm: DATA_INICIAL,
  atualizadoPor: AUTORIA_SISTEMA,
  atualizadoEm: DATA_INICIAL,
}));

let proximoIdAnticorpo = anticorpos.length + 1;
let proximoIdColoracao = coloracoes.length + 1;

const limparEspacos = (valor: string | null | undefined): string =>
  (valor ?? '').trim().replace(/\s+/g, ' ');

const normalizarCodigoColoracao = (codigo: string): string =>
  codigo.trim().replace(/\s+/g, '_').toUpperCase();

const ordenarPorNome = <T extends { nome: string; id: number }>(lista: T[]): T[] =>
  [...lista].sort((a, b) => a.nome.localeCompare(b.nome, 'pt-BR', { sensitivity: 'base' }) || a.id - b.id);

/** Anticorpos ativos para consumo pelo mock da bancada de IHQ. */
export function anticorposAtivosMock(): AnticorpoCatalogo[] {
  return ordenarPorNome(anticorpos.filter((item) => item.ativo)).map(
    ({ id, nome, sigla, descricao, disponivelInternamentePadrao, ativo }) => ({
      id,
      nome,
      sigla,
      descricao,
      disponivelInternamentePadrao,
      ativo,
    }),
  );
}

/** Colorações especiais ativas (sem H&E) para consumo pelos mocks de Macroscopia e Processamento. */
export function coloracoesAtivasMock(): ColoracaoEspecial[] {
  return ordenarPorNome(coloracoes.filter((item) => item.ativo)).map(({ codigo, nome }) => ({
    codigo,
    nome,
  }));
}

/** Mapa completo `codigo -> nome` (ativas e desativadas) para exibição histórica na Macroscopia. */
export function nomesColoracoesMock(): Record<string, string> {
  return Object.fromEntries(coloracoes.map((item) => [item.codigo, item.nome]));
}

/** Mapa completo `codigo -> nome` incluindo `HE -> H&E` para o Processamento. */
export function nomesColoracoesLaminaMock(): Record<string, string> {
  return { HE: 'H&E', ...nomesColoracoesMock() };
}

function validarAnticorpo(input: AnticorpoInput, ignorarId?: number) {
  const nome = limparEspacos(input.nome);
  if (!nome) throw new ServiceError(422, 'Informe o nome do anticorpo.');
  const sigla = limparEspacos(input.sigla) || null;
  const descricao = limparEspacos(input.descricao) || null;
  const disponivelInternamentePadrao = Boolean(input.disponivelInternamentePadrao);
  const duplicado = anticorpos.find(
    (item) => item.id !== ignorarId && limparEspacos(item.nome).toLowerCase() === nome.toLowerCase(),
  );
  if (duplicado) {
    throw new ServiceError(409, `Já existe um anticorpo cadastrado com o nome “${duplicado.nome}”.`);
  }
  return { nome, sigla, descricao, disponivelInternamentePadrao };
}

function validarColoracao(input: ColoracaoEspecialInput, ignorarId?: number) {
  const codigo = normalizarCodigoColoracao(input.codigo);
  const nome = limparEspacos(input.nome);
  if (!codigo || !nome) {
    throw new ServiceError(422, 'Informe o código e o nome da coloração especial.');
  }
  if (codigo === 'HE') {
    throw new ServiceError(422, 'A coloração H&E (HE) é implícita e não integra o catálogo de colorações especiais.');
  }
  if (!CODIGO_COLORACAO_REGEX.test(codigo)) {
    throw new ServiceError(422, 'O código da coloração especial deve conter apenas letras sem acento, números e sublinhado (_).');
  }
  const duplicadoCodigo = coloracoes.find(
    (item) => item.id !== ignorarId && item.codigo.toUpperCase() === codigo,
  );
  if (duplicadoCodigo) {
    throw new ServiceError(409, `Já existe uma coloração especial cadastrada com o código “${duplicadoCodigo.codigo}”.`);
  }
  const duplicadoNome = coloracoes.find(
    (item) => item.id !== ignorarId && limparEspacos(item.nome).toLowerCase() === nome.toLowerCase(),
  );
  if (duplicadoNome) {
    throw new ServiceError(409, `Já existe uma coloração especial cadastrada com o nome “${duplicadoNome.nome}”.`);
  }
  return { codigo, nome };
}

export const catalogoServiceMock: CatalogoService = {
  async listarAnticorpos(filtros: FiltrosCatalogo = {}) {
    await latencia();
    const termo = filtros.busca ? normalizarTexto(filtros.busca) : '';
    const filtrados = anticorpos.filter((item) => {
      if (!filtros.incluirDesativados && !item.ativo) return false;
      if (!termo) return true;
      return [item.nome, item.sigla, item.descricao]
        .filter(Boolean)
        .some((valor) => normalizarTexto(String(valor)).includes(termo));
    });
    return copia(ordenarPorNome(filtrados));
  },

  async criarAnticorpo(input, usuario) {
    await latencia();
    const campos = validarAnticorpo(input);
    const agora = agoraIso();
    const criado: AnticorpoCatalogoItem = {
      id: proximoIdAnticorpo++,
      ...campos,
      ativo: true,
      criadoPor: usuario,
      criadoEm: agora,
      atualizadoPor: usuario,
      atualizadoEm: agora,
    };
    anticorpos.push(criado);
    registrarAuditoria(usuario, 'ANTICORPO_CRIADO', `anticorpo:${criado.id}`, null, { ...copia(criado) });
    return copia(criado);
  },

  async atualizarAnticorpo(id, input, usuario) {
    await latencia();
    const existente = anticorpos.find((item) => item.id === id);
    if (!existente) throw new ServiceError(404, 'Anticorpo não encontrado.');
    const anterior = copia(existente);
    const campos = validarAnticorpo(input, id);
    Object.assign(existente, campos, { atualizadoPor: usuario, atualizadoEm: agoraIso() });
    registrarAuditoria(usuario, 'ANTICORPO_ALTERADO', `anticorpo:${id}`, { ...anterior }, { ...copia(existente) });
    return copia(existente);
  },

  async alterarSituacaoAnticorpo(id, ativo, usuario) {
    await latencia();
    const existente = anticorpos.find((item) => item.id === id);
    if (!existente) throw new ServiceError(404, 'Anticorpo não encontrado.');
    if (existente.ativo === ativo) return copia(existente);
    const anterior = copia(existente);
    Object.assign(existente, { ativo, atualizadoPor: usuario, atualizadoEm: agoraIso() });
    registrarAuditoria(
      usuario,
      ativo ? 'ANTICORPO_REATIVADO' : 'ANTICORPO_DESATIVADO',
      `anticorpo:${id}`,
      { ...anterior },
      { ...copia(existente) },
    );
    return copia(existente);
  },

  async listarColoracoes(filtros: FiltrosCatalogo = {}) {
    await latencia();
    const termo = filtros.busca ? normalizarTexto(filtros.busca) : '';
    const filtrados = coloracoes.filter((item) => {
      if (!filtros.incluirDesativados && !item.ativo) return false;
      if (!termo) return true;
      return [item.codigo, item.nome].some((valor) => normalizarTexto(valor).includes(termo));
    });
    return copia(ordenarPorNome(filtrados));
  },

  async listarColoracoesAtivas() {
    await latencia();
    return copia(ordenarPorNome(coloracoes.filter((item) => item.ativo)));
  },

  async criarColoracao(input, usuario) {
    await latencia();
    const campos = validarColoracao(input);
    const agora = agoraIso();
    const criada: ColoracaoEspecialItem = {
      id: proximoIdColoracao++,
      ...campos,
      ativo: true,
      criadoPor: usuario,
      criadoEm: agora,
      atualizadoPor: usuario,
      atualizadoEm: agora,
    };
    coloracoes.push(criada);
    registrarAuditoria(
      usuario,
      'COLORACAO_ESPECIAL_CRIADA',
      `coloracao_especial:${criada.id}`,
      null,
      { ...copia(criada) },
    );
    return copia(criada);
  },

  async atualizarColoracao(id, input: AtualizarColoracaoEspecialInput, usuario) {
    await latencia();
    const existente = coloracoes.find((item) => item.id === id);
    if (!existente) throw new ServiceError(404, 'Coloração especial não encontrada.');
    if (
      input.codigo !== undefined &&
      normalizarCodigoColoracao(input.codigo) !== normalizarCodigoColoracao(existente.codigo)
    ) {
      throw new ServiceError(422, 'O código da coloração é imutável após o cadastro.');
    }
    const nome = limparEspacos(input.nome);
    if (!nome) {
      throw new ServiceError(422, 'Informe o nome da coloração especial.');
    }
    const duplicadoNome = coloracoes.find(
      (item) => item.id !== id && limparEspacos(item.nome).toLowerCase() === nome.toLowerCase(),
    );
    if (duplicadoNome) {
      throw new ServiceError(409, `Já existe uma coloração especial cadastrada com o nome “${duplicadoNome.nome}”.`);
    }
    const anterior = copia(existente);
    Object.assign(existente, { nome, atualizadoPor: usuario, atualizadoEm: agoraIso() });
    registrarAuditoria(
      usuario,
      'COLORACAO_ESPECIAL_ALTERADA',
      `coloracao_especial:${id}`,
      { ...anterior },
      { ...copia(existente) },
    );
    return copia(existente);
  },

  async alterarSituacaoColoracao(id, ativo, usuario) {
    await latencia();
    const existente = coloracoes.find((item) => item.id === id);
    if (!existente) throw new ServiceError(404, 'Coloração especial não encontrada.');
    if (existente.ativo === ativo) return copia(existente);
    const anterior = copia(existente);
    Object.assign(existente, { ativo, atualizadoPor: usuario, atualizadoEm: agoraIso() });
    registrarAuditoria(
      usuario,
      ativo ? 'COLORACAO_ESPECIAL_REATIVADA' : 'COLORACAO_ESPECIAL_DESATIVADA',
      `coloracao_especial:${id}`,
      { ...anterior },
      { ...copia(existente) },
    );
    return copia(existente);
  },
};
