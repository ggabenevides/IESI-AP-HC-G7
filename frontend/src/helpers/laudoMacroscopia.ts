/**
 * Texto do laudo da macroscopia e resumo da clivagem; espelha `src/helpers/laudo_macroscopia_helper.py`
 * e `src/helpers/clivagem_helper.py` para a pré-visualização na bancada (o backend continua sendo a referência).
 */
import type { AmostraMacroscopia, CasseteMacroscopia, JustificativaSemCassete, RotaProcessamento } from '../types/ap';

type CasseteResumo = Pick<CasseteMacroscopia, 'rotulo' | 'quantidadeFragmentos' | 'fragmentosVarios' | 'coloracoesEspeciais'>;

/** M16: seletor de 1 a 24 e “Outros” até 99; espelha `clivagem_helper.py`. */
export const FRAGMENTOS_SELETOR = 24;
export const FRAGMENTOS_MAXIMO = 99;

export const JUSTIFICATIVAS_SEM_CASSETE: Record<JustificativaSemCassete, string> = {
  MATERIAL_EM_FIXADOR: 'material todo em fixador',
  MATERIAL_INSUFICIENTE: 'material insuficiente',
};

/** `Amostra 2 (LESÃO DE PELE – DORSO)`: número e descrição do AGHU, para evitar troca de amostras. */
export function rotuloAmostra(amostra: AmostraMacroscopia): string {
  const descricao = amostra.descricaoMaterial.trim();
  return `Amostra ${amostra.numeroAmostra}${descricao ? ` (${descricao})` : ''}`;
}

/** `1 fragmento`, `3 fragmentos` ou `Vários`; null quando ainda não informado. */
export function textoFragmentos(cassete: { quantidadeFragmentos?: number | null; fragmentosVarios?: boolean }): string | null {
  if (cassete.fragmentosVarios) return 'Vários';
  const quantidade = cassete.quantidadeFragmentos;
  if (!quantidade) return null;
  return `${quantidade} fragmento${quantidade > 1 ? 's' : ''}`;
}

/** `A (2 fragmentos; Giemsa)`. */
export function resumoCassete(cassete: CasseteResumo, nomesColoracoes: Record<string, string>): string {
  const partes = [textoFragmentos(cassete) ?? 'fragmentos não informados', ...cassete.coloracoesEspeciais.map((c) => nomesColoracoes[c] ?? c)];
  return `${cassete.rotulo} (${partes.join('; ')})`;
}

/** Linha da clivagem de uma amostra no laudo: cassetes ou a justificativa da ausência. */
export function resumoClivagemAmostra(
  cassetes: CasseteResumo[],
  justificativa: JustificativaSemCassete | null | undefined,
  nomesColoracoes: Record<string, string>,
): string | null {
  if (cassetes.length) return `Cassetes: ${cassetes.map((c) => resumoCassete(c, nomesColoracoes)).join(', ')}.`;
  return justificativa ? `Sem cassete: ${JUSTIFICATIVAS_SEM_CASSETE[justificativa]}.` : null;
}

/** `3 cassetes · 5 fragmentos`, ou `5 fragmentos + vários` quando algum cassete tem “Vários” (nunca inventa número). */
export function totaisClivagem(cassetes: Pick<CasseteResumo, 'quantidadeFragmentos' | 'fragmentosVarios'>[]): string {
  const contados = cassetes.filter((c) => !c.fragmentosVarios).reduce((soma, c) => soma + (c.quantidadeFragmentos ?? 0), 0);
  const varios = cassetes.some((c) => c.fragmentosVarios);
  const fragmentos = varios ? (contados ? `${contados} fragmento${contados !== 1 ? 's' : ''} + vários` : 'vários') : `${contados} fragmento${contados !== 1 ? 's' : ''}`;
  return `${cassetes.length} cassete${cassetes.length !== 1 ? 's' : ''} · ${fragmentos}`;
}

export interface MaterialLaudoMacroscopia {
  tipoMaterial?: string | null;
  pesoGramas?: number | null;
  medidas?: string | null;
  sobraEmFixador?: boolean | null;
}

function formatarBlocoMaterial(material?: MaterialLaudoMacroscopia): string | null {
  if (!material) return null;
  const linhas: string[] = [];
  const tipo = (material.tipoMaterial ?? '').trim().replace(/\.+$/, '');
  if (tipo) linhas.push(`Material: ${tipo}.`);

  const partesFisicas: string[] = [];
  if (typeof material.pesoGramas === 'number' && !Number.isNaN(material.pesoGramas)) {
    partesFisicas.push(`Peso: ${material.pesoGramas} g`);
  }
  const medidas = (material.medidas ?? '').trim().replace(/\.+$/, '');
  if (medidas) partesFisicas.push(`Medidas: ${medidas}`);
  if (partesFisicas.length) linhas.push(`${partesFisicas.join(' · ')}.`);

  if (material.sobraEmFixador !== null && material.sobraEmFixador !== undefined) {
    linhas.push(`Sobra em fixador: ${material.sobraEmFixador ? 'Sim' : 'Não'}.`);
  }
  return linhas.length ? linhas.join('\n') : null;
}

/** Campos do material registrados em cada amostra (M15); espelha `CAMPOS_MATERIAL_AMOSTRA`. */
export const CAMPOS_MATERIAL_AMOSTRA = ['tipoMaterial', 'medidas', 'pesoGramas', 'sobraEmFixador', 'rotaProcessamento'] as const;
type CampoMaterial = (typeof CAMPOS_MATERIAL_AMOSTRA)[number];
type CampoTexto = Exclude<CampoMaterial, 'rotaProcessamento'>;
const CAMPOS_TEXTO: CampoTexto[] = ['tipoMaterial', 'pesoGramas', 'medidas', 'sobraEmFixador'];
const DIFERENTES = Symbol('diferentes');

function vazio(valor: unknown): boolean {
  return valor === null || valor === undefined || (typeof valor === 'string' && !valor.trim());
}

/** O valor comum a todas as amostras, ou `DIFERENTES`. */
function valorComum<T>(itens: T[], ler: (item: T) => unknown): unknown {
  if (!itens.length) return null;
  const primeiro = ler(itens[0]) ?? null;
  return itens.every((item) => (ler(item) ?? null) === primeiro) ? primeiro : DIFERENTES;
}

/**
 * Número interno no topo, resumo do material e um parágrafo por amostra com a clivagem ao fim.
 * O material vem de cada amostra (M15): o campo igual em todas vai para o resumo do topo; o que
 * difere vai para o parágrafo da amostra. `material` (do caso) completa amostras sem o campo.
 */
export function textoConsolidado(
  numeroInterno: string,
  descricoes: (AmostraMacroscopia & MaterialLaudoMacroscopia & { texto: string; clivagem?: string | null })[],
  material?: MaterialLaudoMacroscopia,
): string {
  const amostras = descricoes.map((item) => {
    const completo: typeof item = { ...item };
    for (const campo of CAMPOS_TEXTO) {
      if (vazio(completo[campo]) && material && !vazio(material[campo])) {
        (completo as unknown as Record<string, unknown>)[campo] = material[campo];
      }
    }
    return completo;
  });
  const comuns = Object.fromEntries(CAMPOS_TEXTO.map((campo) => [campo, valorComum(amostras, (a) => a[campo])])) as Record<CampoTexto, unknown>;
  const porAmostra = CAMPOS_TEXTO.filter((campo) => comuns[campo] === DIFERENTES);
  const doTopo = Object.fromEntries(
    CAMPOS_TEXTO.filter((campo) => comuns[campo] !== DIFERENTES).map((campo) => [campo, comuns[campo]]),
  ) as MaterialLaudoMacroscopia;
  const blocoMaterial = amostras.length ? formatarBlocoMaterial(doTopo) : null;
  const paragrafos = amostras.map((item) => {
    let paragrafo = `${rotuloAmostra(item)}: ${item.texto.trim()}`;
    if (porAmostra.length) {
      const proprio = formatarBlocoMaterial(Object.fromEntries(porAmostra.map((campo) => [campo, item[campo]])) as MaterialLaudoMacroscopia);
      if (proprio) paragrafo += `\n${proprio}`;
    }
    return item.clivagem ? `${paragrafo}\n${item.clivagem}` : paragrafo;
  });
  return [numeroInterno, ...(blocoMaterial ? [blocoMaterial] : []), ...paragrafos].join('\n\n');
}

type ItemMaterial = Partial<Record<CampoMaterial, unknown>>;

/**
 * Valores do caso a partir das amostras; espelha `material_consolidado`: tipos distintos unidos
 * por "; ", sobra "Sim" se alguma amostra tem, e medidas, peso e rota só quando iguais em todas.
 */
export function materialConsolidado(amostras: ItemMaterial[]): {
  tipoMaterial: string | null;
  sobraEmFixador: boolean | null;
  medidas: string | null;
  pesoGramas: number | null;
  rotaProcessamento: RotaProcessamento | null;
} {
  const tipos: string[] = [];
  for (const amostra of amostras) {
    const tipo = String(amostra.tipoMaterial ?? '').trim();
    if (tipo && !tipos.includes(tipo)) tipos.push(tipo);
  }
  const sobras = amostras.map((a) => a.sobraEmFixador);
  const sobra = sobras.some((v) => v === true) ? true : sobras.length && sobras.every((v) => v === false) ? false : null;
  const comum = <T>(campo: CampoMaterial): T | null => {
    const valor = valorComum(amostras, (a) => a[campo]);
    return valor === DIFERENTES ? null : ((valor as T) ?? null);
  };
  return {
    tipoMaterial: tipos.join('; ').slice(0, 120) || null,
    sobraEmFixador: sobra,
    medidas: comum<string>('medidas'),
    pesoGramas: comum<number>('pesoGramas'),
    rotaProcessamento: comum<RotaProcessamento>('rotaProcessamento'),
  };
}

const ROTULOS_ROTA_LAUDO: Record<RotaProcessamento, string> = { HISTOTECNICO: 'Histotécnico', MANUAL: 'Manual' };

/** Campos do detalhe do caso; espelha `registro_etapa`: o que difere entre amostras sai por amostra. */
export function camposMaterialDetalhe(amostras: (ItemMaterial & { numeroAmostra: string })[]): { rotulo: string; valor: string }[] {
  const formatos: [CampoMaterial, string, (valor: unknown) => string, boolean][] = [
    ['tipoMaterial', 'Tipo de material', (v) => (v as string) || 'Não informado', true],
    ['medidas', 'Medidas', (v) => String(v), false],
    ['pesoGramas', 'Peso', (v) => `${v} g`, false],
    ['sobraEmFixador', 'Sobra em fixador', (v) => (v === true ? 'Sim' : v === false ? 'Não' : 'Não informado'), true],
    ['rotaProcessamento', 'Rota de processamento', (v) => ROTULOS_ROTA_LAUDO[v as RotaProcessamento] ?? 'Não informada', true],
  ];
  const campos: { rotulo: string; valor: string }[] = [];
  for (const [campo, rotulo, formatar, sempre] of formatos) {
    const comum = valorComum(amostras, (a) => a[campo]);
    if (comum === DIFERENTES) {
      for (const item of amostras) {
        if (sempre || !vazio(item[campo])) campos.push({ rotulo: `${rotulo} (amostra ${item.numeroAmostra})`, valor: formatar(item[campo]) });
      }
    } else if (sempre || !vazio(comum)) {
      campos.push({ rotulo, valor: formatar(comum) });
    }
  }
  return campos;
}

/**
 * Material de uma amostra no formulário recebido; espelha `_dados_registro`: o valor da amostra
 * prevalece e, sem ele, vale o do registro (clientes anteriores ao M15).
 */
export function materialAmostraEntrada(
  amostra: Partial<Record<CampoMaterial, unknown>> | undefined,
  padrao: Partial<Record<CampoMaterial, unknown>>,
): {
  tipoMaterial: string | null;
  medidas: string | null;
  pesoGramas: number | null;
  sobraEmFixador: boolean | null;
  rotaProcessamento: RotaProcessamento | null;
} {
  const valor = (campo: CampoMaterial) => amostra?.[campo] ?? padrao[campo] ?? null;
  return {
    tipoMaterial: String(valor('tipoMaterial') ?? '').trim() || null,
    medidas: String(valor('medidas') ?? '').trim() || null,
    pesoGramas: valor('pesoGramas') as number | null,
    sobraEmFixador: valor('sobraEmFixador') as boolean | null,
    rotaProcessamento: valor('rotaProcessamento') as RotaProcessamento | null,
  };
}

/** Leitura tolerante (espelha `material_por_amostra`): amostras sem o campo recebem o do caso. */
export function materialPorAmostra<R extends Partial<Record<CampoMaterial, unknown>> & { descricoesAmostras: object[] }>(registro: R): R {
  // Só o registro anterior ao M15 (amostras sem nenhum campo do material) herda o do caso.
  const legado = !registro.descricoesAmostras.some((amostra) => CAMPOS_MATERIAL_AMOSTRA.some((campo) => campo in amostra));
  return {
    ...registro,
    descricoesAmostras: registro.descricoesAmostras.map((amostra) => {
      const item = { ...amostra } as Record<string, unknown>;
      for (const campo of CAMPOS_MATERIAL_AMOSTRA) {
        if (legado && vazio(item[campo]) && !vazio(registro[campo])) item[campo] = registro[campo];
        item[campo] ??= null;
      }
      return item;
    }),
  };
}

// --- Texto do laudo por amostra (M17); espelha `texto_amostra` e `texto_do_caso` -----------

/** Texto do campo da amostra no AGHU: material, descrição, clivagem e sobra; sem número interno nem rótulo. */
export function textoAmostra(
  item: MaterialLaudoMacroscopia & { texto: string; clivagem?: string | null },
): string {
  const linhas: string[] = [];
  const tipo = (item.tipoMaterial ?? '').trim().replace(/\.+$/, '');
  if (tipo) linhas.push(`Material: ${tipo}.`);
  const fisicas: string[] = [];
  const medidas = (item.medidas ?? '').trim().replace(/\.+$/, '');
  if (medidas) fisicas.push(`Medidas: ${medidas}`);
  if (typeof item.pesoGramas === 'number' && !Number.isNaN(item.pesoGramas)) fisicas.push(`Peso: ${item.pesoGramas} g`);
  if (fisicas.length) linhas.push(`${fisicas.join(' · ')}.`);
  const descricao = item.texto.trim();
  if (descricao) linhas.push(descricao);
  if (item.clivagem) linhas.push(item.clivagem);
  if (item.sobraEmFixador !== null && item.sobraEmFixador !== undefined) linhas.push(`Sobra em fixador: ${item.sobraEmFixador ? 'Sim' : 'Não'}.`);
  return linhas.join('\n');
}

/** Ordem do AGHU (`numeroAmostra`), não a ordem de conclusão. */
export function ordemAmostra(a: { numeroAmostra: string }, b: { numeroAmostra: string }): number {
  const na = /^\d+$/.test(a.numeroAmostra) ? Number(a.numeroAmostra) : Number.MAX_SAFE_INTEGER;
  const nb = /^\d+$/.test(b.numeroAmostra) ? Number(b.numeroAmostra) : Number.MAX_SAFE_INTEGER;
  return na - nb || a.numeroAmostra.localeCompare(b.numeroAmostra);
}

/** Texto do caso: número interno no topo e, por amostra, o rótulo e o texto vigente. */
export function textoDoCaso(numeroInterno: string, textos: (AmostraMacroscopia & { texto: string })[]): string {
  return [numeroInterno, ...[...textos].sort(ordemAmostra).map((item) => `${rotuloAmostra(item)}:\n${item.texto.trim()}`)].join('\n\n');
}
