import { defineStore } from 'pinia';
import { ref } from 'vue';
import { useResponsavel } from '../composables/useResponsavel';
import { auditoriaService, casoService } from '../services/ap';
import type { AuditLog, CasoAp, CasoElegivelIhq, Responsavel, ResultadoBuscaCasos, StatusCaso, TipoCasoPrincipal } from '../types/ap';

/** Filtros da Consulta de casos (mantidos ao ir e voltar do detalhe). */
export interface FiltrosConsulta {
  busca: string;
  status: StatusCaso | '';
  tipo: TipoCasoPrincipal | '';
  /** Período de entrada em dias; 0 = qualquer data. */
  periodoDias: number;
  somenteUrgentes: boolean;
  somentePendentesDesignacao: boolean;
}

export const filtrosConsultaVazios = (): FiltrosConsulta => ({
  busca: '',
  status: '',
  tipo: '',
  periodoDias: 0,
  somenteUrgentes: false,
  somentePendentesDesignacao: false,
});

/**
 * Casos de anatomia patológica: lista da consulta, caso aberto no detalhe e ações sobre o caso.
 */
export const useCasosStore = defineStore('casos', () => {
  const responsavel = useResponsavel();

  const casos = ref<CasoAp[]>([]);
  const carregando = ref(false);
  const casoAtual = ref<CasoAp | null>(null);
  const carregandoCaso = ref(false);
  const patologistasElegiveis = ref<Responsavel[]>([]);
  const auditoria = ref<AuditLog[]>([]);
  const filtros = ref<FiltrosConsulta>(filtrosConsultaVazios());
  let identidadeFiltroStatusInicializado: string | null = null;

  function inicializarFiltroStatusConsulta(username: string, profiles: string[]): void {
    const tecnicoArquivo = profiles.includes('TECNICO_ARQUIVO');
    const identidade = `${username}:${tecnicoArquivo}`;
    if (identidadeFiltroStatusInicializado === identidade) return;

    filtros.value.status = tecnicoArquivo ? 'ARQUIVADO' : '';
    identidadeFiltroStatusInicializado = identidade;
  }

  /** Carrega todos os casos para a consulta. */
  async function carregar(): Promise<void> {
    carregando.value = true;
    try {
      casos.value = await casoService.listar();
    } finally {
      carregando.value = false;
    }
  }

  /** Carrega um caso para o detalhe (`null` quando não existe). */
  async function carregarCaso(numeroInterno: string): Promise<CasoAp | null> {
    carregandoCaso.value = true;
    if (casoAtual.value?.numeroInterno !== numeroInterno) casoAtual.value = null;
    try {
      casoAtual.value = await casoService.obter(numeroInterno);
      return casoAtual.value;
    } finally {
      carregandoCaso.value = false;
    }
  }

  /** Recarrega o caso aberto, se houver. */
  async function recarregarCasoAtual(): Promise<void> {
    if (casoAtual.value) casoAtual.value = await casoService.obter(casoAtual.value.numeroInterno);
  }

  async function cancelar(numeroInterno: string, motivo: string): Promise<CasoAp> {
    const caso = await casoService.cancelar(numeroInterno, motivo, responsavel.value);
    if (casoAtual.value?.numeroInterno === numeroInterno) casoAtual.value = caso;
    return caso;
  }

  async function cancelarIhq(codigoInternoIhq: string, motivo: string): Promise<CasoAp> {
    const caso = await casoService.cancelarIhq(codigoInternoIhq, motivo, responsavel.value);
    if (casoAtual.value?.numeroInterno === caso.numeroInterno) casoAtual.value = caso;
    return caso;
  }

  async function listarPatologistasElegiveis(): Promise<Responsavel[]> {
    patologistasElegiveis.value = await casoService.listarPatologistasElegiveis();
    return patologistasElegiveis.value;
  }

  async function designarPatologista(numeroInterno: string, patologistaLogin: string): Promise<CasoAp> {
    const caso = await casoService.designarPatologista(numeroInterno, patologistaLogin, responsavel.value);
    if (casoAtual.value?.numeroInterno === caso.numeroInterno) casoAtual.value = caso;
    const indice = casos.value.findIndex((c) => c.numeroInterno === caso.numeroInterno);
    if (indice !== -1) casos.value[indice] = caso;
    return caso;
  }

  function buscarElegiveisIhq(termo: string): Promise<CasoElegivelIhq[]> {
    return casoService.buscarElegiveisIhq(termo);
  }

  /** Busca global de casos (campo do topo). */
  function buscar(termo: string, limite: number): Promise<ResultadoBuscaCasos> {
    return casoService.buscar(termo, limite);
  }

  /** Carrega a trilha de auditoria (inspeção e futura integração; não há tela). */
  async function carregarAuditoria(): Promise<AuditLog[]> {
    auditoria.value = await auditoriaService.listar();
    return auditoria.value;
  }

  return {
    casos,
    carregando,
    casoAtual,
    carregandoCaso,
    patologistasElegiveis,
    auditoria,
    filtros,
    inicializarFiltroStatusConsulta,
    carregar,
    carregarCaso,
    recarregarCasoAtual,
    cancelar,
    cancelarIhq,
    listarPatologistasElegiveis,
    designarPatologista,
    buscarElegiveisIhq,
    buscar,
    carregarAuditoria,
  };
});
