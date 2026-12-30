"""Regras de negócio do Processamento técnico: fila, chegada, lâminas por cassete e conclusão."""

from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ..helpers.caso_etapa_helper import observacao_retorno
from ..helpers.clivagem_helper import COLORACAO_IMPLICITA, ordem_rotulo
from ..helpers.fluxo_helper import STATUS_CASO_POR_ETAPA, proxima_etapa
from ..helpers.processamento_helper import (
    COLORACOES_LAMINA,
    MOTIVOS_NC_PROCESSAMENTO,
    NOMES_COLORACOES_LAMINA,
    coloracoes_sugeridas,
    registro_etapa_processamento,
    rotulo_lamina,
)
from ..providers.interfaces.caso_etapa_provider_interface import CasoEtapaProviderInterface
from ..providers.interfaces.catalogo_provider_interface import CatalogoProviderInterface
from ..providers.interfaces.macroscopia_provider_interface import MacroscopiaProviderInterface
from ..providers.interfaces.processamento_provider_interface import ProcessamentoProviderInterface
from ..providers.interfaces.reception_provider_interface import ReceptionProviderInterface
from .etapa_setor_controller import EtapaSetorController
from .macroscopia_controller import amostras_do_caso
from .reception_controller import (
    ETAPAS,
    STATUS_CASO_BLOQUEADOS,
    _auditar,
    _evento_historico,
    agora_iso,
    normalizar_codigo,
    responsavel_autenticado,
)


ETAPA = "PROCESSAMENTO"
SETOR_PROCESSAMENTO = "Processamento"


class ProcessamentoController(EtapaSetorController):
    """Gera as lâminas dos cassetes da macro e encaminha o caso à Microscopia."""

    ETAPA = ETAPA
    SETOR = SETOR_PROCESSAMENTO
    NO_SETOR = "no Processamento"
    # Citopatológico (centrifugação, cell-block) fica fora deste change (add-technical-processing).
    TIPOS_EXAME = frozenset({"HP"})

    def __init__(
        self,
        casos: ReceptionProviderInterface,
        etapas: CasoEtapaProviderInterface,
        session: AsyncSession,
        laminas: ProcessamentoProviderInterface | None = None,
        macroscopia: MacroscopiaProviderInterface | None = None,
        catalogo: CatalogoProviderInterface | None = None,
    ):
        super().__init__(casos, etapas, session)
        self._laminas = laminas
        self._macroscopia = macroscopia
        self._catalogo = catalogo

    async def _coloracoes_ativas_lamina(self) -> list[dict[str, str]]:
        """H&E implícita seguida das colorações especiais ativas do banco."""
        if self._catalogo is None:
            return list(COLORACOES_LAMINA)
        itens = await self._catalogo.listar_coloracoes(incluir_desativados=False)
        return [
            {"codigo": COLORACAO_IMPLICITA, "nome": "H&E"},
            *[{"codigo": item["codigo"], "nome": item["nome"]} for item in itens],
        ]

    async def _nomes_coloracoes_lamina(self) -> dict[str, str]:
        """Mapa completo `codigo -> nome` (H&E + ativas e desativadas) para preservação histórica."""
        if self._catalogo is None:
            return dict(NOMES_COLORACOES_LAMINA)
        itens = await self._catalogo.listar_coloracoes(incluir_desativados=True)
        return {
            **NOMES_COLORACOES_LAMINA,
            **{item["codigo"]: item["nome"] for item in itens},
            COLORACAO_IMPLICITA: "H&E",
        }

    @property
    def laminas(self) -> ProcessamentoProviderInterface:
        if self._laminas is None:
            raise RuntimeError("ProcessamentoController sem provider de lâminas.")
        return self._laminas

    @property
    def macroscopia(self) -> MacroscopiaProviderInterface:
        if self._macroscopia is None:
            raise RuntimeError("ProcessamentoController sem provider da macroscopia.")
        return self._macroscopia

    async def _cassetes(self, numero: str) -> list[dict[str, Any]]:
        cassetes = await self.macroscopia.listar_cassetes(numero)
        return sorted(cassetes, key=lambda item: ordem_rotulo(item["rotulo"]))

    async def _laminas_ordenadas(self, numero: str, cassetes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Lâminas ativas na ordem dos cassetes e, dentro do cassete, na ordem de criação."""
        posicao = {item["codigo"]: indice for indice, item in enumerate(cassetes)}
        laminas = await self.laminas.listar_laminas(numero)
        return sorted(laminas, key=lambda item: (posicao.get(item["codigoCassete"], len(posicao)), item.get("sequencia", 0)))

    def _processamento_da_ocorrencia(
        self, caso: dict[str, Any], ocorrencia_id: int | None
    ) -> dict[str, Any] | None:
        """Lê dados de rota/observação salvos em `caso['processamento']` validando `ocorrenciaId`."""
        dados = caso.get("processamento")
        if not isinstance(dados, dict):
            return None
        salvo_id = dados.get("ocorrenciaId")
        if salvo_id is not None and ocorrencia_id is not None and salvo_id != ocorrencia_id:
            return None
        return {
            "rota": dados.get("rota"),
            "observacao": dados.get("observacao"),
            "atualizadoPor": dados.get("atualizadoPor"),
            "atualizadoEm": dados.get("atualizadoEm"),
        }

    async def obter_bancada(self, numero: str) -> dict[str, Any]:
        """Caso, dados da macro, rota/observação do processamento, cassetes e lâminas."""
        caso = await self._caso_existente(numero)
        numero = caso["numeroInterno"]
        ocorrencia = await self.etapas.buscar_ocorrencia_ativa(numero, ETAPA)
        macro = await self.macroscopia.buscar_ultimo_concluido(numero)
        cassetes = await self._cassetes(numero)
        concluidas = [item for item in await self.etapas.listar_etapas(numero) if item["etapa"] == ETAPA and item["status"] == "CONCLUIDA"]
        ultima_conclusao = concluidas[-1] if concluidas else None
        editavel = (
            ocorrencia is not None
            and ocorrencia["status"] == "EM_ANDAMENTO"
            and caso["status"] not in STATUS_CASO_BLOQUEADOS
            and self._atende(caso["tipoExame"])
        )
        if ocorrencia is not None:
            dados_proc = self._processamento_da_ocorrencia(caso, ocorrencia["id"])
        elif ultima_conclusao is not None:
            dados_proc = self._processamento_da_ocorrencia(caso, ultima_conclusao["id"])
        else:
            dados_proc = None
        laminas = await self._laminas_ordenadas(numero, cassetes)
        referencia = ocorrencia or ultima_conclusao
        return {
            "caso": {chave: caso.get(chave) for chave in (
                "numeroInterno", "tipoExame", "status", "etapaAtual", "urgente", "procedimento",
                "quantidade", "dataEntradaSap", "solicitacao",
            )},
            "amostras": amostras_do_caso(caso),
            "ocorrencia": ocorrencia,
            "ultimaConclusao": ultima_conclusao,
            "editavel": editavel,
            "macroscopia": {
                chave: macro.get(chave)
                for chave in ("tipoMaterial", "rotaProcessamento", "sobraEmFixador", "responsavel", "registradoEm")
            } if macro else None,
            "processamento": dados_proc,
            "cassetes": self._situacao_cassetes(cassetes, laminas, referencia["id"] if referencia else None),
            "laminas": laminas,
            "catalogoColoracoes": await self._coloracoes_ativas_lamina(),
            "nomesColoracoes": await self._nomes_coloracoes_lamina(),
        }

    async def _ocorrencia_editavel(self, caso: dict[str, Any]) -> dict[str, Any]:
        """Lâminas só mudam depois de assumir o caso e antes de concluir o Processamento."""
        numero = caso["numeroInterno"]
        if caso["status"] in STATUS_CASO_BLOQUEADOS:
            rotulo = STATUS_CASO_BLOQUEADOS[caso["status"]]
            raise HTTPException(status_code=409, detail=f'O caso {numero} está "{rotulo}" e não aceita registro no Processamento.')
        ocorrencia = await self.etapas.buscar_ocorrencia_ativa(numero, ETAPA)
        if ocorrencia is None:
            etapas = await self.etapas.listar_etapas(numero)
            if any(item["etapa"] == ETAPA and item["status"] == "CONCLUIDA" for item in etapas):
                raise HTTPException(status_code=409, detail=f"O processamento do caso {numero} já foi concluído e não pode ser alterado.")
            raise HTTPException(status_code=409, detail=f"O caso {numero} não está no Processamento.")
        if not self._atende(caso["tipoExame"]):
            raise HTTPException(status_code=409, detail=f"Exames {caso['tipoExame']} ainda não são atendidos no Processamento neste sistema.")
        if ocorrencia["status"] != "EM_ANDAMENTO":
            raise HTTPException(status_code=409, detail=f"Assuma o caso {numero} na bancada antes de registrar o processamento.")
        return ocorrencia

    @staticmethod
    def _proxima_sequencia_ativa(cassete_codigo: str, todas: list[dict[str, Any]]) -> int:
        """Menor inteiro positivo livre entre as lâminas ativas do cassete (sem pular removidas)."""
        ocupadas: set[int] = set()
        for item in todas:
            if item.get("codigoCassete") != cassete_codigo or item.get("removidoEm"):
                continue
            seq = item.get("sequencia")
            if isinstance(seq, int) and seq > 0:
                ocupadas.add(seq)
            else:
                partes = str(item.get("rotulo") or "").rsplit(".", 1)
                if len(partes) == 2 and partes[1].isdigit():
                    ocupadas.add(int(partes[1]))
        sequencia = 1
        while sequencia in ocupadas:
            sequencia += 1
        return sequencia

    async def _nova_lamina(
        self, numero: str, cassete: dict[str, Any], coloracao: str, ocorrencia: dict[str, Any],
        responsavel: dict[str, str], agora: str, todas: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Cria a lâmina sob o cassete: `codigo` (-L{n}) nunca é reutilizado; `rotulo` usa o menor índice ativo livre."""
        sequencia = self._proxima_sequencia_ativa(cassete["codigo"], todas)
        criada = await self.laminas.criar_lamina(numero, await self.laminas.proximo_codigo_lamina(numero), cassete["codigo"], {
            "tipoItem": "LAMINA",
            "rotulo": rotulo_lamina(cassete["rotulo"], sequencia),
            "rotuloCassete": cassete["rotulo"],
            "sequencia": sequencia,
            "coloracao": coloracao,
            "origem": "ROTINA",
            "status": "DISPONIVEL",
            "ocorrenciaProcessamentoId": ocorrencia["id"],
            "criadoPor": responsavel,
            "criadoEm": agora,
        })
        todas.append(criada)
        return criada

    async def _resposta_laminas(self, numero: str, **extra: Any) -> dict[str, Any]:
        cassetes = await self._cassetes(numero)
        return {"laminas": await self._laminas_ordenadas(numero, cassetes), **extra}

    async def gerar_sugeridas(self, numero: str, usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        """Para cada cassete ainda sem lâmina: uma H&E e uma por coloração especial da macro."""
        return await self._com_codigo_unico(lambda: self._gerar_sugeridas(numero, usuario, ip))

    async def _gerar_sugeridas(self, numero: str, usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        caso = await self._caso_existente(numero)
        numero = caso["numeroInterno"]
        ocorrencia = await self._ocorrencia_editavel(caso)
        todas = await self.laminas.listar_laminas(numero, incluir_removidas=True)
        cassetes = self._situacao_cassetes(await self._cassetes(numero), todas, ocorrencia["id"])
        com_lamina = {item["codigoCassete"] for item in todas if not item.get("removidoEm")}
        sem_lamina = [cassete for cassete in cassetes if cassete["codigo"] not in com_lamina]
        conferidos = [cassete for cassete in sem_lamina if cassete["conferencia"]]
        if sem_lamina and not conferidos:
            raise HTTPException(status_code=422, detail="Confira os cassetes antes de gerar as lâminas.")
        responsavel, agora = responsavel_autenticado(usuario), agora_iso()
        criadas = [
            await self._nova_lamina(numero, cassete, coloracao, ocorrencia, responsavel, agora, todas)
            for cassete in conferidos
            for coloracao in coloracoes_sugeridas(cassete)
        ]
        if criadas:
            await _auditar(self.session, usuario, ip, "PROCESSAMENTO_LAMINAS_SUGERIDAS", f"caso_ap:{numero}", None, {"laminas": criadas})
        return await self._resposta_laminas(
            numero, criadas=len(criadas), pendentesConferencia=len(sem_lamina) - len(conferidos),
        )

    async def criar_lamina(self, entrada: dict[str, Any], usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        """Lâmina avulsa (nova lâmina ou coloração a mais) sob um cassete do caso."""
        return await self._com_codigo_unico(lambda: self._criar_lamina(entrada, usuario, ip))

    async def _criar_lamina(self, entrada: dict[str, Any], usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        caso = await self._caso_existente(entrada["numeroInterno"])
        numero = caso["numeroInterno"]
        ocorrencia = await self._ocorrencia_editavel(caso)
        codigo_cassete = entrada["codigoCassete"].strip().upper()
        cassete = next((item for item in await self._cassetes(numero) if item["codigo"] == codigo_cassete), None)
        if cassete is None:
            raise HTTPException(status_code=422, detail=f"O cassete {codigo_cassete} não pertence a este caso.")
        todas_antes = await self.laminas.listar_laminas(numero)
        if not self._situacao_cassetes([cassete], todas_antes, ocorrencia["id"])[0]["conferencia"]:
            raise HTTPException(status_code=422, detail=f"Confira o cassete {cassete['rotulo']} antes de gerar lâminas.")
        coloracao = entrada["coloracao"].strip().upper()
        codigos_ativos = {item["codigo"] for item in await self._coloracoes_ativas_lamina()}
        if coloracao not in codigos_ativos:
            raise HTTPException(status_code=422, detail=f"A coloração {entrada['coloracao']} não está ativa no catálogo.")
        todas = await self.laminas.listar_laminas(numero, incluir_removidas=True)
        criada = await self._nova_lamina(numero, cassete, coloracao, ocorrencia, responsavel_autenticado(usuario), agora_iso(), todas)
        await _auditar(self.session, usuario, ip, "PROCESSAMENTO_LAMINA_CRIADA", f"item_material:{criada['codigo']}", None, criada)
        return await self._resposta_laminas(numero)

    async def remover_lamina(self, numero: str, codigo: str, usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        """Remoção lógica antes da conclusão (sem DELETE físico, 06-arquitetura.md)."""
        caso = await self._caso_existente(numero)
        numero = caso["numeroInterno"]
        ocorrencia = await self._ocorrencia_editavel(caso)
        anterior = next((item for item in await self.laminas.listar_laminas(numero) if item["codigo"] == codigo.strip().upper()), None)
        if anterior is None:
            raise HTTPException(status_code=404, detail=f"Lâmina {codigo} não encontrada no caso {numero}.")
        if anterior.get("ocorrenciaProcessamentoId") != ocorrencia["id"]:
            raise HTTPException(status_code=409, detail=f"A lâmina {anterior['rotulo']} é de um processamento já concluído e não pode ser removida.")
        dados = {chave: valor for chave, valor in anterior.items() if chave not in ("codigo", "codigoCassete")}
        dados.update({"removidoPor": responsavel_autenticado(usuario), "removidoEm": agora_iso()})
        gravado = await self.laminas.atualizar_lamina(anterior["codigo"], dados)
        await _auditar(self.session, usuario, ip, "PROCESSAMENTO_LAMINA_REMOVIDA", f"item_material:{anterior['codigo']}", anterior, gravado)
        return await self._resposta_laminas(numero)

    async def salvar_bancada(
        self, entrada: dict[str, Any], usuario: dict[str, Any], ip: str | None
    ) -> dict[str, Any]:
        """Salva/confirma rota e observações técnicas na bancada sem criar tabela versionada."""
        caso = await self._caso_existente(entrada["numeroInterno"])
        numero = caso["numeroInterno"]
        ocorrencia = await self._ocorrencia_editavel(caso)
        macro = await self.macroscopia.buscar_ultimo_concluido(numero)
        rota_macro = (macro or {}).get("rotaProcessamento")
        anterior = self._processamento_da_ocorrencia(caso, ocorrencia["id"])

        rota_nova = str(entrada["rota"]).strip().upper()
        obs_bruta = entrada.get("observacao")
        obs_nova = obs_bruta.strip() if isinstance(obs_bruta, str) and obs_bruta.strip() else None
        responsavel = responsavel_autenticado(usuario)
        agora = agora_iso()

        caso["processamento"] = {
            "ocorrenciaId": ocorrencia["id"],
            "rota": rota_nova,
            "observacao": obs_nova,
            "atualizadoPor": responsavel,
            "atualizadoEm": agora,
        }
        await self.casos.salvar_caso(caso)
        rota_anterior = (anterior or {}).get("rota") or rota_macro
        await _auditar(
            self.session,
            usuario,
            ip,
            "PROCESSAMENTO_BANCADA_ATUALIZADA",
            f"caso_ap:{numero}",
            {
                "rota": rota_anterior,
                "rotaSugeridaMacroscopia": rota_macro,
                "observacao": (anterior or {}).get("observacao"),
            },
            {
                "rota": rota_nova,
                "rotaSugeridaMacroscopia": rota_macro,
                "rotaAlterada": bool(rota_macro and rota_nova != rota_macro),
                "observacao": obs_nova,
            },
        )
        return await self.obter_bancada(numero)

    async def concluir(
        self, entrada: dict[str, Any] | str, usuario: dict[str, Any], ip: str | None
    ) -> dict[str, Any]:
        """Exige lâmina em todo cassete e rota efetiva, fecha o Processamento e abre a Microscopia."""
        dados_entrada = {"numeroInterno": entrada} if isinstance(entrada, str) else entrada
        caso = await self._caso_existente(dados_entrada["numeroInterno"])
        numero = caso["numeroInterno"]
        ocorrencia = await self._ocorrencia_editavel(caso)
        cassetes = await self._cassetes(numero)
        laminas = await self._laminas_ordenadas(numero, cassetes)
        if not cassetes:
            raise HTTPException(status_code=422, detail="O caso não tem cassetes registrados na Macroscopia; não há lâminas a gerar.")
        pendencias = [
            (
                f"Gere ao menos uma lâmina do cassete {cassete['rotulo']}."
                if cassete["conferencia"]
                else f"Confira o cassete {cassete['rotulo']} (ou aguarde a chegada dele, se a falta foi avisada)."
            )
            for cassete in self._situacao_cassetes(cassetes, laminas, ocorrencia["id"])
            if not any(item["codigoCassete"] == cassete["codigo"] for item in laminas)
        ]
        if pendencias:
            raise HTTPException(status_code=422, detail=" ".join(pendencias))
        destino = proxima_etapa(caso["tipoExame"], ETAPA)
        if destino is None:
            raise HTTPException(status_code=409, detail=f"O fluxo do exame {caso['tipoExame']} não passa pelo Processamento.")

        # Valida rota efetiva ANTES de fechar/abrir ocorrências (evita mutação parcial em 422).
        macro = await self.macroscopia.buscar_ultimo_concluido(numero)
        rota_macro = (macro or {}).get("rotaProcessamento")
        salvo = self._processamento_da_ocorrencia(caso, ocorrencia["id"])
        rota_informada = dados_entrada.get("rota")
        rota_efetiva = (
            str(rota_informada).strip().upper()
            if rota_informada
            else ((salvo or {}).get("rota") or rota_macro)
        )
        if not rota_efetiva:
            raise HTTPException(
                status_code=422,
                detail="Informe a rota de processamento (Histotécnico ou Manual) antes de concluir.",
            )

        if "observacao" in dados_entrada:
            obs_bruta = dados_entrada.get("observacao")
            obs_efetiva = obs_bruta.strip() if isinstance(obs_bruta, str) and obs_bruta.strip() else None
        else:
            obs_efetiva = (salvo or {}).get("observacao")

        agora = agora_iso()
        responsavel = responsavel_autenticado(usuario)
        if await self.etapas.concluir_ocorrencia(ocorrencia["id"], responsavel, agora) is None:
            raise HTTPException(status_code=409, detail=f"O processamento do caso {numero} já foi concluído por outro usuário.")
        proxima = await self.etapas.abrir_ocorrencia(numero, destino)
        nomes_coloracoes = await self._nomes_coloracoes_lamina()
        registro = registro_etapa_processamento(
            cassetes,
            laminas,
            rota_efetiva,
            responsavel,
            agora,
            nomes_coloracoes=nomes_coloracoes,
            observacao=obs_efetiva,
        )

        status_anterior, etapa_anterior = caso["status"], caso.get("etapaAtual")
        caso.update({
            "status": STATUS_CASO_POR_ETAPA[destino],
            "etapaAtual": destino,
            "etapaAtualDesde": agora,
            "processamento": {
                "ocorrenciaId": ocorrencia["id"],
                "rota": rota_efetiva,
                "observacao": obs_efetiva,
                "atualizadoPor": responsavel,
                "atualizadoEm": agora,
            },
            "registros": [*(caso.get("registros") or []), registro],
        })
        await self.casos.salvar_caso(caso)
        await self.casos.adicionar_historico(numero, _evento_historico(
            responsavel, "PROCESSAMENTO_CONCLUIDO", "Processamento concluído",
            f"{len(laminas)} lâmina{'s' if len(laminas) != 1 else ''} de {len(cassetes)} cassete{'s' if len(cassetes) != 1 else ''}. "
            f"Encaminhado para {ETAPAS[destino]}.",
            setor=SETOR_PROCESSAMENTO, ocorrido_em=agora,
        ))
        await _auditar(
            self.session, usuario, ip, "PROCESSAMENTO_CONCLUIDO", f"caso_ap:{numero}",
            {
                "status": status_anterior,
                "etapaAtual": etapa_anterior,
                "rotaProcessamento": rota_macro,
                "observacao": (salvo or {}).get("observacao"),
            },
            {
                "status": caso["status"],
                "etapaAtual": destino,
                "rotaProcessamento": rota_efetiva,
                "rotaAlterada": bool(rota_macro and rota_efetiva != rota_macro),
                "observacao": obs_efetiva,
                "laminas": laminas,
                "proximaOcorrencia": proxima,
            },
        )
        return await self.obter_bancada(numero)

    # --- PT-0013: conferência e recebimento dos cassetes na bancada -----------------------------
    #
    # A conferência e o aviso de falta ficam no próprio cassete, presos à ocorrência do
    # Processamento: num retorno à Macroscopia, a passagem seguinte confere tudo de novo.

    @staticmethod
    def _da_ocorrencia(valor: Any, ocorrencia_id: int | None) -> dict[str, Any] | None:
        """Registro de conferência ou de falta, se for da passagem indicada."""
        if not isinstance(valor, dict) or ocorrencia_id is None or valor.get("ocorrenciaId") != ocorrencia_id:
            return None
        return {chave: item for chave, item in valor.items() if chave != "ocorrenciaId"}

    def _situacao_cassetes(
        self, cassetes: list[dict[str, Any]], laminas: list[dict[str, Any]], ocorrencia_id: int | None
    ) -> list[dict[str, Any]]:
        """Acrescenta `conferencia` e `falta` a cada cassete, válidas só para a passagem indicada.

        Cassete com lâmina desta passagem (ou lâmina antiga, sem passagem, da carga de
        demonstração) conta como conferido: as lâminas geradas antes da conferência existir
        continuam valendo.
        """
        com_lamina = {
            item["codigoCassete"] for item in laminas
            if not item.get("removidoEm")
            and ocorrencia_id is not None
            and item.get("ocorrenciaProcessamentoId") in (ocorrencia_id, None)
        }
        situacao = []
        for cassete in cassetes:
            conferencia = self._da_ocorrencia(cassete.get("conferencia"), ocorrencia_id)
            if conferencia is None and cassete["codigo"] in com_lamina:
                conferencia = {"conferidoPor": None, "conferidoEm": None, "implicita": True}
            elif conferencia is not None:
                conferencia["implicita"] = False
            situacao.append({**cassete, "conferencia": conferencia, "falta": self._da_ocorrencia(cassete.get("falta"), ocorrencia_id)})
        return situacao

    @staticmethod
    def _cassetes_alvo(
        cassetes: list[dict[str, Any]], codigos: list[str] | None, leitura: str | None
    ) -> list[dict[str, Any]]:
        """Cassetes indicados pela leitura, pela lista de códigos ou, sem nenhum dos dois, todos."""
        por_codigo = {item["codigo"]: item for item in cassetes}
        if leitura:
            lido = normalizar_codigo(leitura)
            if lido not in por_codigo:
                raise HTTPException(status_code=422, detail=f"O código {lido} não é de um cassete deste caso.")
            return [por_codigo[lido]]
        if codigos:
            pedidos = [normalizar_codigo(item) for item in codigos]
            estranhos = [item for item in pedidos if item not in por_codigo]
            if estranhos:
                raise HTTPException(status_code=422, detail=f"Cassete(s) que não pertencem a este caso: {', '.join(estranhos)}.")
            return [por_codigo[item] for item in dict.fromkeys(pedidos)]
        return list(cassetes)

    async def _conferir(
        self, caso: dict[str, Any], ocorrencia: dict[str, Any], alvos: list[dict[str, Any]],
        usuario: dict[str, Any], ip: str | None,
    ) -> list[dict[str, Any]]:
        """Marca como conferidos os alvos ainda pendentes; devolve os que mudaram."""
        numero = caso["numeroInterno"]
        laminas = await self.laminas.listar_laminas(numero)
        pendentes = [item for item in self._situacao_cassetes(alvos, laminas, ocorrencia["id"]) if not item["conferencia"]]
        if not pendentes:
            return []
        responsavel, agora = responsavel_autenticado(usuario), agora_iso()
        for cassete in pendentes:
            await self.laminas.marcar_cassete(cassete["codigo"], {
                "conferencia": {"ocorrenciaId": ocorrencia["id"], "conferidoPor": responsavel, "conferidoEm": agora},
            })
        avisados = [item for item in pendentes if item["falta"]]
        if avisados:
            rotulos = ", ".join(item["rotulo"] for item in avisados)
            await self.casos.adicionar_historico(numero, _evento_historico(
                responsavel, "CASSETE_RECEBIDO_APOS_FALTA", "Cassete recebido após aviso de falta",
                f"Cassete{'s' if len(avisados) > 1 else ''} {rotulos} conferido{'s' if len(avisados) > 1 else ''} no Processamento.",
                setor=SETOR_PROCESSAMENTO, ocorrido_em=agora,
            ))
        await _auditar(
            self.session, usuario, ip, "PROCESSAMENTO_CASSETES_CONFERIDOS", f"caso_ap:{numero}",
            None, {"ocorrenciaId": ocorrencia["id"], "cassetes": [item["codigo"] for item in pendentes]},
        )
        return pendentes

    async def conferir_cassetes(self, entrada: dict[str, Any], usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        """Confere cassetes na bancada: pela leitura do código, por uma lista ou todos ("receber todos")."""
        caso = await self._caso_existente(entrada["numeroInterno"])
        ocorrencia = await self._ocorrencia_editavel(caso)
        alvos = self._cassetes_alvo(await self._cassetes(caso["numeroInterno"]), entrada.get("codigos"), entrada.get("leitura"))
        if not alvos:
            raise HTTPException(status_code=422, detail="O caso não tem cassetes registrados na Macroscopia.")
        conferidos = await self._conferir(caso, ocorrencia, alvos, usuario, ip)
        return {**await self.obter_bancada(caso["numeroInterno"]), "conferidosAgora": [item["rotulo"] for item in conferidos]}

    async def _cassete_da_bancada(self, caso: dict[str, Any], ocorrencia: dict[str, Any], codigo: str) -> dict[str, Any]:
        numero = caso["numeroInterno"]
        lido = normalizar_codigo(codigo)
        cassete = next((item for item in await self._cassetes(numero) if item["codigo"] == lido), None)
        if cassete is None:
            raise HTTPException(status_code=404, detail=f"Cassete {lido} não encontrado no caso {numero}.")
        return self._situacao_cassetes([cassete], await self.laminas.listar_laminas(numero), ocorrencia["id"])[0]

    async def desfazer_conferencia(self, numero: str, codigo: str, usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        """Desfaz uma conferência marcada por engano, enquanto o cassete não tem lâmina."""
        caso = await self._caso_existente(numero)
        ocorrencia = await self._ocorrencia_editavel(caso)
        cassete = await self._cassete_da_bancada(caso, ocorrencia, codigo)
        if not cassete["conferencia"]:
            raise HTTPException(status_code=409, detail=f"O cassete {cassete['rotulo']} não está conferido.")
        if cassete["conferencia"]["implicita"] or any(
            item["codigoCassete"] == cassete["codigo"] for item in await self.laminas.listar_laminas(caso["numeroInterno"])
        ):
            raise HTTPException(status_code=409, detail=f"O cassete {cassete['rotulo']} já tem lâmina; remova as lâminas antes de desfazer a conferência.")
        await self.laminas.marcar_cassete(cassete["codigo"], {"conferencia": None})
        await _auditar(
            self.session, usuario, ip, "PROCESSAMENTO_CONFERENCIA_DESFEITA", f"item_material:{cassete['codigo']}",
            {"conferencia": cassete["conferencia"]}, {"conferencia": None},
        )
        return await self.obter_bancada(caso["numeroInterno"])

    async def avisar_falta(self, entrada: dict[str, Any], usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        """Registra que o cassete não chegou e avisa a Macroscopia, sem rejeitar nem reabrir o caso."""
        caso = await self._caso_existente(entrada["numeroInterno"])
        numero = caso["numeroInterno"]
        ocorrencia = await self._ocorrencia_editavel(caso)
        cassete = await self._cassete_da_bancada(caso, ocorrencia, entrada["codigoCassete"])
        if cassete["conferencia"]:
            raise HTTPException(status_code=409, detail=f"O cassete {cassete['rotulo']} já foi conferido.")
        if cassete["falta"]:
            raise HTTPException(status_code=409, detail=f"A falta do cassete {cassete['rotulo']} já foi avisada.")
        observacao = (entrada.get("observacao") or "").strip() or None
        responsavel, agora = responsavel_autenticado(usuario), agora_iso()
        falta = {"ocorrenciaId": ocorrencia["id"], "avisadoPor": responsavel, "avisadoEm": agora, "observacao": observacao}
        await self.laminas.marcar_cassete(cassete["codigo"], {"falta": falta})
        await self.casos.adicionar_historico(numero, _evento_historico(
            responsavel, "CASSETE_FALTANTE", "Cassete não recebido no Processamento",
            f"O cassete {cassete['rotulo']} não chegou à bancada do Processamento; Macroscopia avisada."
            + (f" Observação: {observacao}" if observacao else ""),
            setor=SETOR_PROCESSAMENTO, ocorrido_em=agora,
        ))
        await _auditar(
            self.session, usuario, ip, "PROCESSAMENTO_CASSETE_FALTANTE", f"item_material:{cassete['codigo']}",
            None, {"falta": falta},
        )
        return await self.obter_bancada(numero)

    async def registrar_chegada(self, codigo: str, usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        """Assume o caso; se o código lido for de um cassete, ele já fica conferido."""
        resultado = await super().registrar_chegada(codigo, usuario, ip)
        caso, ocorrencia = resultado["caso"], resultado["ocorrencia"]
        lido = normalizar_codigo(codigo)
        cassete = next((item for item in await self._cassetes(caso["numeroInterno"]) if item["codigo"] == lido), None)
        if cassete is not None and ocorrencia.get("status") == "EM_ANDAMENTO":
            conferidos = await self._conferir(caso, ocorrencia, [cassete], usuario, ip)
            resultado["cassetesConferidos"] = [item["rotulo"] for item in conferidos]
        return resultado

    async def registrar_nao_conformidade(
        self, entrada: dict[str, Any], usuario: dict[str, Any], ip: str | None
    ) -> dict[str, Any]:
        """Registra não conformidade no Processamento: retorno por erro à Macroscopia ou rejeição do exame."""
        caso = await self._caso_existente(entrada["numeroInterno"])
        numero = caso["numeroInterno"]
        if caso["status"] in STATUS_CASO_BLOQUEADOS:
            rotulo = STATUS_CASO_BLOQUEADOS[caso["status"]]
            raise HTTPException(
                status_code=409,
                detail=f'O caso {numero} está "{rotulo}" e não aceita registro de não conformidade no Processamento.',
            )
        if not self._atende(caso["tipoExame"]):
            raise HTTPException(
                status_code=409,
                detail=f"Exames {caso['tipoExame']} ainda não são atendidos no Processamento neste sistema.",
            )
        ocorrencia = await self.etapas.buscar_ocorrencia_ativa(numero, ETAPA)
        if ocorrencia is None:
            etapas = await self.etapas.listar_etapas(numero)
            if any(item["etapa"] == ETAPA and item["status"] == "CONCLUIDA" for item in etapas):
                raise HTTPException(
                    status_code=409,
                    detail=f"O processamento do caso {numero} já foi concluído e não aceita alteração.",
                )
            raise HTTPException(status_code=409, detail=f"O caso {numero} não está no Processamento.")

        motivo = str(entrada.get("motivo") or "").strip().upper()
        if motivo not in MOTIVOS_NC_PROCESSAMENTO:
            raise HTTPException(
                status_code=422,
                detail=f"Motivo de não conformidade inválido para o Processamento: '{motivo}'.",
            )
        justificativa = (entrada.get("justificativa") or "").strip() or None
        if motivo == "OUTROS" and not justificativa:
            raise HTTPException(
                status_code=422,
                detail="Informe a justificativa ao selecionar o motivo 'Outros'.",
            )

        rotulo_motivo = MOTIVOS_NC_PROCESSAMENTO[motivo]
        descricao = justificativa if motivo == "OUTROS" else rotulo_motivo
        resumo_retorno = f"{rotulo_motivo} — {justificativa}" if justificativa else rotulo_motivo
        desfecho = str(entrada["desfecho"]).strip().upper()
        agora = agora_iso()
        responsavel = responsavel_autenticado(usuario)
        solicitacao = caso["solicitacao"]
        status_anterior, etapa_anterior = caso["status"], caso.get("etapaAtual")

        codigo_dispensa = (
            "RETORNO_ERRO_PROCESSAMENTO" if desfecho == "RETORNO_MACROSCOPIA" else "EXAME_REJEITADO"
        )
        dispensada = await self.etapas.dispensar_ocorrencia(
            ocorrencia["id"],
            responsavel,
            agora,
            observacao_retorno(codigo_dispensa, resumo_retorno),
        )
        if dispensada is None:
            raise HTTPException(
                status_code=409,
                detail=f"O processamento do caso {numero} já foi encerrado por outro usuário.",
            )

        nao_conformidade = await self.casos.adicionar_nao_conformidade({
            "casoNumero": numero,
            "solicitacaoCodigo": solicitacao["codigoSolicitacao"],
            "solicitacaoIds": [solicitacao["id"]],
            "tipo": motivo,
            "descricao": descricao,
            "observacao": justificativa,
            "setor": SETOR_PROCESSAMENTO,
            "etapa": SETOR_PROCESSAMENTO,
            "etapaCodigo": ETAPA,
            "unidadeOrigem": solicitacao.get("unidade"),
            "registradoPor": responsavel,
            "registradoEm": agora,
            "status": "ABERTA",
            "statusCasoAnterior": "EM_PROCESSAMENTO",
            "desfecho": desfecho,
        })

        nova_ocorrencia = None
        devolucao = None
        if desfecho == "RETORNO_MACROSCOPIA":
            nova_ocorrencia = await self.etapas.abrir_ocorrencia(
                numero,
                "MACROSCOPIA",
                observacao_retorno("RETORNO_ERRO_PROCESSAMENTO", resumo_retorno),
            )
            if self._macroscopia is not None:
                ultimo_macro = await self.macroscopia.buscar_ultimo_concluido(numero)
                if ultimo_macro is not None:
                    descricoes_rascunho = [
                        {chave: valor for chave, valor in item.items() if chave != "cassetes"}
                        for item in (ultimo_macro.get("descricoesAmostras") or [])
                    ]
                    await self.macroscopia.criar(
                        numero,
                        nova_ocorrencia["id"],
                        {
                            "situacao": "RASCUNHO",
                            "tipoMaterial": ultimo_macro.get("tipoMaterial"),
                            "pesoGramas": ultimo_macro.get("pesoGramas"),
                            "medidas": ultimo_macro.get("medidas"),
                            "sobraEmFixador": ultimo_macro.get("sobraEmFixador"),
                            "rotaProcessamento": ultimo_macro.get("rotaProcessamento"),
                            "descricoesAmostras": descricoes_rascunho,
                            "descricaoMacroscopica": ultimo_macro.get("descricaoMacroscopica"),
                            "responsavel": ultimo_macro.get("responsavel") or responsavel,
                            "atualizadoEm": agora,
                        },
                    )
                await self.macroscopia.reatribuir_cassetes_ativos(numero, nova_ocorrencia["id"])
            caso.update({
                "status": STATUS_CASO_POR_ETAPA["MACROSCOPIA"],
                "etapaAtual": "MACROSCOPIA",
                "etapaAtualDesde": agora,
            })
        else:
            devolucao = await self.casos.adicionar_devolucao({
                "naoConformidadeId": nao_conformidade["id"],
                "casoNumero": numero,
                "solicitacaoCodigo": solicitacao["codigoSolicitacao"],
                "solicitacaoIds": [solicitacao["id"]],
                "unidadeOrigem": solicitacao.get("unidade"),
                "devolvidoPor": responsavel,
                "novaAmostraSolicitada": True,
                "situacao": "AGUARDANDO_NOVA_AMOSTRA",
                "devolvidaEm": agora,
                "statusCasoAnterior": "EM_PROCESSAMENTO",
                "rejeicaoNaRecepcao": False,
            })
            caso["status"] = "DEVOLVIDO"

        await self.casos.salvar_caso(caso)
        await self.casos.adicionar_historico(
            numero,
            _evento_historico(
                responsavel,
                "NAO_CONFORMIDADE",
                "Não conformidade registrada no Processamento",
                f"{resumo_retorno} (identificada no Processamento).",
                setor=SETOR_PROCESSAMENTO,
                ocorrido_em=agora,
            ),
        )
        if desfecho == "RETORNO_MACROSCOPIA":
            await self.casos.adicionar_historico(
                numero,
                _evento_historico(
                    responsavel,
                    "RETORNO_ETAPA",
                    "Retorno por erro à Macroscopia",
                    f"{resumo_retorno}. O caso volta à fila da Macroscopia com o histórico preservado.",
                    setor=SETOR_PROCESSAMENTO,
                    ocorrido_em=agora,
                ),
            )
        else:
            await self.casos.adicionar_historico(
                numero,
                _evento_historico(
                    responsavel,
                    "EXAME_REJEITADO",
                    "Exame rejeitado no Processamento",
                    f"{resumo_retorno}. Caso retirado da fila ativa para regularização/rejeição.",
                    setor=SETOR_PROCESSAMENTO,
                    ocorrido_em=agora,
                ),
            )

        await _auditar(
            self.session,
            usuario,
            ip,
            "PROCESSAMENTO_NAO_CONFORMIDADE",
            f"caso_ap:{numero}",
            {"status": status_anterior, "etapaAtual": etapa_anterior, "ocorrencia": ocorrencia},
            {
                "status": caso["status"],
                "etapaAtual": caso.get("etapaAtual"),
                "desfecho": desfecho,
                "motivo": motivo,
                "justificativa": justificativa,
                "ocorrencia": dispensada,
                "novaOcorrencia": nova_ocorrencia,
                "naoConformidade": nao_conformidade["id"],
                "devolucao": devolucao["id"] if devolucao else None,
            },
        )
        return {
            "desfecho": desfecho,
            "naoConformidade": nao_conformidade,
            "devolucao": devolucao,
            "novaOcorrencia": nova_ocorrencia,
            "caso": await self.casos.buscar_caso(numero) or caso,
        }
