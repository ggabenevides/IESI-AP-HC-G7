"""Regras de negócio da bancada de Macroscopia: fila, chegada, registro, clivagem e conclusão."""

from typing import Any

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..helpers.clivagem_helper import (
    CATALOGO_COLORACOES,
    COLORACAO_IMPLICITA,
    JUSTIFICATIVAS_SEM_CASSETE,
    NOMES_COLORACOES,
    ROTULO_CASSETE,
    base_do_rotulo,
    normalizar_rotulo,
    ordem_rotulo,
    proxima_subdivisao,
    proximo_rotulo,
    subdivisoes,
)
from ..helpers.aghu_barcode_helper import extrair_codigo_e_amostra
from ..helpers.caso_etapa_helper import observacao_retorno
from ..helpers.fluxo_helper import STATUS_CASO_POR_ETAPA, proxima_etapa
from ..helpers.laudo_macroscopia_helper import (
    CAMPOS_MATERIAL_AMOSTRA,
    material_consolidado,
    material_por_amostra,
    retrato_textos,
    rotulo_amostra,
    texto_amostra,
    texto_do_caso,
)
from ..helpers.mascara_helper import tem_lacuna_pendente
from ..providers.interfaces.caso_etapa_provider_interface import CasoEtapaProviderInterface
from ..providers.interfaces.catalogo_provider_interface import CatalogoProviderInterface
from ..providers.interfaces.macroscopia_provider_interface import MacroscopiaProviderInterface
from ..providers.interfaces.reception_provider_interface import ReceptionProviderInterface
from .etapa_setor_controller import STATUS_FORA_DA_FILA, EtapaSetorController, SituacaoFila
from .reception_controller import (
    ETAPAS,
    STATUS_CASO_BLOQUEADOS,
    TIPOS_NAO_CONFORMIDADE,
    _auditar,
    _evento_historico,
    agora_iso,
    normalizar_codigo,
    responsavel_autenticado,
)


ETAPA = "MACROSCOPIA"
SETOR_MACROSCOPIA = "Macroscopia"
__all__ = ["MacroscopiaController", "STATUS_FORA_DA_FILA", "SituacaoFila", "amostras_do_caso"]
# Motivos da lista padronizada que fazem sentido na bancada (11/11 e 04/12). Os motivos
# próprios da bancada (peça faltante, peças invertidas…) aguardam validação do SAP (M1).
MOTIVOS_NC_BANCADA = (
    "QUANTIDADE_FRASCOS_DIVERGENTE",
    "NUMERACAO_FRASCOS_DIVERGENTE",
    "PECAS_NAO_DESCRITAS",
    "EXAME_NAO_CORRESPONDE_MATERIAL",
    "LATERALIDADE_DIVERGENTE",
    "FALTA_DESCRICAO_FRASCO",
    "IDENTIFICACAO_ILEGIVEL",
    "ACONDICIONAMENTO_INADEQUADO",
    "OUTROS",
)


def amostras_do_caso(caso: dict[str, Any]) -> list[dict[str, str]]:
    """Amostras-raiz do caso (`ApItemMaterial`), com número e descrição do material vindos do AGHU.

    A descrição macroscópica é indexada pelo `codigo` do item da amostra, o mesmo que será
    pai dos cassetes. Itens antigos sem `numeroAmostraAghu` usam a amostra AGHU de mesma posição.
    """
    numero_interno = caso["numeroInterno"]
    amostras_aghu = (caso.get("solicitacao") or {}).get("amostras") or []
    raizes = [item for item in caso.get("materiais") or [] if item.get("tipoItem", "AMOSTRA") == "AMOSTRA"]
    if not raizes:  # caso sem itens: mesma regra de código da confirmação de entrada
        raizes = [
            {"codigo": numero_interno if indice == 0 else f"{numero_interno}-F{indice + 1}"}
            for indice in range(len(amostras_aghu))
        ]
    amostras = []
    for indice, item in enumerate(raizes):
        posicional = amostras_aghu[indice] if indice < len(amostras_aghu) else {}
        numero = str(item.get("numeroAmostraAghu") or posicional.get("numeroAmostra") or indice + 1)
        aghu = next((a for a in amostras_aghu if str(a.get("numeroAmostra")) == numero), posicional)
        amostras.append({
            "codigoAmostra": item["codigo"],
            "numeroAmostra": numero,
            "descricaoMaterial": aghu.get("descricaoMaterial") or item.get("descricao") or "",
        })
    return amostras


def _pendencias_conclusao(dados: dict[str, Any]) -> list[str]:
    """Campos obrigatórios da conclusão (HC5 RNF007), em mensagens para a interface."""
    pendencias = [
        f"Descreva a a{rotulo_amostra(item)[1:]}."  # "Descreva a amostra 2 (DESCRIÇÃO DO AGHU)."
        for item in dados["descricoesAmostras"]
        if not item["texto"].strip()
    ]
    for item in dados["descricoesAmostras"]:
        cassetes = item.get("cassetes") or []
        if not cassetes and not item.get("justificativaSemCassete"):
            pendencias.append(f"Registre ao menos um cassete da a{rotulo_amostra(item)[1:]} ou justifique a ausência.")
        pendencias.extend(
            f"Informe os fragmentos do cassete {cassete['rotulo']}."
            for cassete in cassetes
            if not cassete.get("fragmentosVarios") and not cassete.get("quantidadeFragmentos")
        )
    pendencias.extend(
        f"Preencha as lacunas da máscara na a{rotulo_amostra(item)[1:]}."
        for item in dados["descricoesAmostras"]
        if tem_lacuna_pendente(item["texto"])
    )
    # M15: tipo de material, sobra em fixador e rota são de cada amostra; medida e peso, opcionais.
    sem_tipo = [
        f"Informe o tipo de material da a{rotulo_amostra(item)[1:]}."
        for item in dados["descricoesAmostras"]
        if not (item.get("tipoMaterial") or "").strip()
    ]
    pendencias[:0] = sem_tipo
    for item in dados["descricoesAmostras"]:
        rotulo = f"a{rotulo_amostra(item)[1:]}"
        if item.get("sobraEmFixador") is None:
            pendencias.append(f"Informe se há sobra em fixador na {rotulo}.")
        if not item.get("rotaProcessamento"):
            pendencias.append(f"Informe a rota de processamento da {rotulo}.")
    return pendencias


def _normal(valor: Any) -> Any:
    """Texto vazio e ausente são iguais na comparação do formulário com o gravado."""
    if isinstance(valor, str):
        return valor.strip() or None
    return valor


# Campos de cada amostra que só a pessoa que a recebeu altera (M18).
_CAMPOS_DA_AMOSTRA = ("texto", "justificativaSemCassete", "mascaraTextoId", *CAMPOS_MATERIAL_AMOSTRA)


def _numeros(amostras: list[dict[str, Any]], codigos: list[str]) -> str:
    """"1, 2 e 4", na ordem do AGHU."""
    numeros = [item["numeroAmostra"] for item in amostras if item["codigoAmostra"] in codigos]
    if len(numeros) <= 1:
        return "".join(numeros)
    return numeros[0] if len(numeros) == 1 else f"{', '.join(numeros[:-1])} e {numeros[-1]}"


def _laudo_vigente(versoes: list[dict[str, Any]]) -> dict[str, Any] | None:
    """A vigente é a única versão não substituída."""
    return next((item for item in reversed(versoes) if item["status"] == "CONCLUIDO"), None)


class MacroscopiaController(EtapaSetorController):
    """Orquestra Recepção (agregado do caso), `caso_etapa` e registros da macroscopia na mesma sessão."""

    ETAPA = ETAPA
    SETOR = SETOR_MACROSCOPIA
    NO_SETOR = "na Macroscopia"

    def __init__(
        self,
        casos: ReceptionProviderInterface,
        etapas: CasoEtapaProviderInterface,
        session: AsyncSession,
        registros: MacroscopiaProviderInterface | None = None,
        catalogo: CatalogoProviderInterface | None = None,
    ):
        super().__init__(casos, etapas, session)
        self.registros = registros
        self.catalogo = catalogo

    async def _coloracoes_ativas(self) -> list[dict[str, str]]:
        """Colorações especiais ativas do banco (sem H&E), com fallback para o catálogo estático."""
        if self.catalogo is None:
            return list(CATALOGO_COLORACOES)
        itens = await self.catalogo.listar_coloracoes(incluir_desativados=False)
        return [{"codigo": item["codigo"], "nome": item["nome"]} for item in itens]

    async def _nomes_coloracoes(self) -> dict[str, str]:
        """Mapa completo `codigo -> nome` (ativas e desativadas) para exibir itens históricos."""
        if self.catalogo is None:
            return dict(NOMES_COLORACOES)
        itens = await self.catalogo.listar_coloracoes(incluir_desativados=True)
        return {**NOMES_COLORACOES, **{item["codigo"]: item["nome"] for item in itens}}

    # --- Registro da macroscopia (change add-macroscopy-record) -----------------------------

    def _exigir_registros(self) -> MacroscopiaProviderInterface:
        """O provider de registros só é necessário nas operações do registro."""
        if self.registros is None:
            raise RuntimeError("MacroscopiaController sem provider de registros.")
        return self.registros

    async def obter_registro(self, numero: str, usuario: dict[str, Any] | None = None) -> dict[str, Any]:
        """Dados da bancada: caso, amostras, ocorrência ativa e registro (rascunho ou último concluído)."""
        registros = self._exigir_registros()
        caso = await self._caso_existente(numero)
        ocorrencia = await self.etapas.buscar_ocorrencia_ativa(caso["numeroInterno"], ETAPA)
        registro = await registros.buscar_por_ocorrencia(ocorrencia["id"]) if ocorrencia else None
        if registro is None and ocorrencia is None:
            registro = await registros.buscar_ultimo_concluido(caso["numeroInterno"])
        amostras = amostras_do_caso(caso)
        recebimentos = await self._recebimentos(ocorrencia)
        editavel = (
            ocorrencia is not None
            and ocorrencia["status"] == "EM_ANDAMENTO"
            and caso["status"] not in STATUS_CASO_BLOQUEADOS
            and (registro is None or registro["situacao"] == "RASCUNHO")
        )
        return {
            "caso": {chave: caso.get(chave) for chave in (
                "numeroInterno", "tipoExame", "status", "etapaAtual", "urgente", "procedimento",
                "quantidade", "dataEntradaSap", "solicitacao",
            )},
            "amostras": amostras,
            "ocorrencia": ocorrencia,
            # Registros anteriores ao M15 exibem o material do caso em cada amostra.
            "registro": material_por_amostra(registro),
            "editavel": editavel,
            # M18: quem recebeu cada amostra e quais a pessoa pode alterar.
            "recebimento": self._situacao_recebimento(amostras, ocorrencia, recebimentos, usuario),
            "amostrasEditaveis": [
                item["codigoAmostra"] for item in amostras
                if editavel and (not recebimentos or self._editavel_por(recebimentos.get(item["codigoAmostra"]), usuario))
            ],
            "cassetes": await self._cassetes(caso["numeroInterno"]),
            # Copiar e imprimir usam a versão vigente do laudo (add-macroscopy-report).
            "laudos": await registros.listar_laudos(caso["numeroInterno"]),
            "catalogoColoracoes": await self._coloracoes_ativas(),
            "nomesColoracoes": await self._nomes_coloracoes(),
            "justificativasSemCassete": [
                {"codigo": codigo, "rotulo": rotulo.capitalize()} for codigo, rotulo in JUSTIFICATIVAS_SEM_CASSETE.items()
            ],
        }

    def _dados_registro(self, entrada: dict[str, Any], amostras: list[dict[str, str]]) -> dict[str, Any]:
        """Normaliza o formulário: uma descrição por amostra do caso, na ordem do recebimento."""
        recebidas = {amostra["codigoAmostra"] for amostra in amostras}
        textos: dict[str, str] = {}
        justificativas: dict[str, str | None] = {}
        mascaras: dict[str, int | None] = {}
        materiais: dict[str, dict[str, Any]] = {}
        # Padrão do registro, para amostras sem o próprio material (clientes anteriores ao M15).
        padrao = {
            "tipoMaterial": entrada.get("tipoMaterial"),
            "medidas": entrada.get("medidas"),
            "pesoGramas": entrada.get("pesoGramas"),
            "sobraEmFixador": entrada.get("sobraEmFixador"),
            "rotaProcessamento": entrada.get("rotaProcessamento"),
        }
        for item in entrada.get("descricoesAmostras", []):
            codigo = str(item["codigoAmostra"]).strip().upper()
            if codigo not in recebidas:
                raise HTTPException(status_code=422, detail=f"A amostra {codigo} não pertence a este caso.")
            textos[codigo] = item.get("texto") or ""
            justificativas[codigo] = item.get("justificativaSemCassete")
            mascaras[codigo] = item.get("mascaraTextoId")
            materiais[codigo] = {campo: item.get(campo) for campo in CAMPOS_MATERIAL_AMOSTRA}
        descricoes = []
        for amostra in amostras:
            codigo = amostra["codigoAmostra"]
            proprio = materiais.get(codigo, {})
            material = {
                campo: proprio.get(campo) if proprio.get(campo) is not None else padrao[campo]
                for campo in CAMPOS_MATERIAL_AMOSTRA
            }
            for campo in ("tipoMaterial", "medidas"):
                material[campo] = (material[campo] or "").strip() or None
            descricoes.append({
                **amostra,
                "texto": textos.get(codigo, ""),
                "justificativaSemCassete": justificativas.get(codigo),
                "mascaraTextoId": mascaras.get(codigo),
                **material,
            })
        # As colunas do caso guardam o consolidado das amostras (leitores do Processamento, da ficha e do detalhe).
        return {"descricoesAmostras": descricoes, **material_consolidado(descricoes)}

    async def _ocorrencia_editavel(self, caso: dict[str, Any]) -> dict[str, Any]:
        """Só se registra na ocorrência EM_ANDAMENTO, isto é, depois de assumir o caso na bancada."""
        numero = caso["numeroInterno"]
        if caso["status"] in STATUS_CASO_BLOQUEADOS:
            rotulo = STATUS_CASO_BLOQUEADOS[caso["status"]]
            raise HTTPException(status_code=409, detail=f'O caso {numero} está "{rotulo}" e não aceita registro de macroscopia.')
        ocorrencia = await self.etapas.buscar_ocorrencia_ativa(numero, ETAPA)
        if ocorrencia is None:
            if await self._exigir_registros().buscar_ultimo_concluido(numero):
                raise HTTPException(status_code=409, detail=f"A macroscopia do caso {numero} já foi concluída e não pode ser alterada.")
            raise HTTPException(status_code=409, detail=f"O caso {numero} não está na Macroscopia.")
        if ocorrencia["status"] != "EM_ANDAMENTO":
            raise HTTPException(status_code=409, detail=f"Assuma o caso {numero} na bancada antes de registrar a macroscopia.")
        return ocorrencia

    async def _gravar(
        self, caso: dict[str, Any], ocorrencia: dict[str, Any], versao: int, dados: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, dict[str, Any]]:
        """Cria (versão 0) ou atualiza com controle otimista; devolve (anterior, gravado)."""
        registros = self._exigir_registros()
        anterior = await registros.buscar_por_ocorrencia(ocorrencia["id"])
        if anterior is None:
            if versao != 0:
                raise HTTPException(status_code=409, detail="O registro informado não existe mais. Recarregue a página.")
            return None, await registros.criar(caso["numeroInterno"], ocorrencia["id"], dados)
        if anterior["situacao"] != "RASCUNHO":
            raise HTTPException(status_code=409, detail=f"A macroscopia do caso {caso['numeroInterno']} já foi concluída e não pode ser alterada.")
        gravado = await registros.atualizar(anterior["id"], versao, dados)
        if gravado is None:
            responsavel = anterior["responsavel"].get("nome", "outro usuário")
            raise HTTPException(
                status_code=409,
                detail=f"O registro foi alterado por {responsavel} (versão {anterior['versao']}). Recarregue para ver as alterações antes de salvar.",
            )
        return anterior, gravado

    async def salvar_rascunho(self, entrada: dict[str, Any], usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        """Grava o rascunho sem exigir completude (RF005); qualquer perfil autorizado retoma."""
        caso = await self._caso_existente(entrada["numeroInterno"])
        ocorrencia = await self._ocorrencia_editavel(caso)
        agora = agora_iso()
        recebimentos = await self._recebimentos(ocorrencia)
        mesclados, versao = await self._dados_mesclados(caso, ocorrencia, entrada, usuario, recebimentos)
        if recebimentos and not any(self._editavel_por(item, usuario) for item in recebimentos.values()):
            # M18: sem amostra a alterar, a gravação só trocaria a versão e o responsável do rascunho.
            raise HTTPException(status_code=409, detail=f"O caso {caso['numeroInterno']} não tem amostras sob a responsabilidade do usuário atual para alterar.")
        dados = {
            **mesclados,
            "situacao": "RASCUNHO",
            "responsavel": responsavel_autenticado(usuario),
            "atualizadoEm": agora,
        }
        anterior, gravado = await self._gravar(caso, ocorrencia, versao, dados)
        await _auditar(self.session, usuario, ip, "MACROSCOPIA_RASCUNHO", f"caso_ap:{caso['numeroInterno']}", anterior, gravado)
        return gravado

    async def concluir(self, entrada: dict[str, Any], usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        """Valida, grava o laudo, fecha a Macroscopia e abre a próxima etapa na mesma transação."""
        caso = await self._caso_existente(entrada["numeroInterno"])
        numero = caso["numeroInterno"]
        ocorrencia = await self._ocorrencia_editavel(caso)
        amostras = amostras_do_caso(caso)
        recebimentos = await self._recebimentos(ocorrencia)
        dados, versao = await self._dados_mesclados(caso, ocorrencia, entrada, usuario, recebimentos)
        cassetes = [item for item in await self._cassetes(numero) if item["ocorrenciaMacroscopiaId"] == ocorrencia["id"]]
        for amostra in dados["descricoesAmostras"]:
            # Retrato dos cassetes no registro concluído (imutáveis depois da conclusão).
            amostra["cassetes"] = [
                {chave: item.get(chave) for chave in (
                    "codigo", "rotulo", "quantidadeFragmentos", "fragmentosVarios", "descricao", "coloracoesEspeciais",
                )}
                for item in cassetes if item["codigoAmostra"] == amostra["codigoAmostra"]
            ]
            if amostra["cassetes"]:
                amostra["justificativaSemCassete"] = None
        # M18: com recebimento por amostra, cada pessoa conclui as suas; a última fecha o caso.
        minhas = [codigo for codigo, item in recebimentos.items() if self._editavel_por(item, usuario)]
        if recebimentos and not minhas:
            raise HTTPException(status_code=409, detail=f"O caso {numero} não tem amostras sob a responsabilidade do usuário atual para concluir.")
        avaliadas = [item for item in dados["descricoesAmostras"] if not recebimentos or item["codigoAmostra"] in minhas]
        pendencias = _pendencias_conclusao({"descricoesAmostras": avaliadas})
        if pendencias:
            raise HTTPException(status_code=422, detail=" ".join(pendencias))
        faltam = [
            item["codigoAmostra"] for item in amostras
            if recebimentos and item["codigoAmostra"] not in minhas
            and not (recebimentos.get(item["codigoAmostra"]) or {}).get("concluidaEm")
        ]
        if faltam:
            return await self._concluir_minhas_amostras(
                caso, ocorrencia, versao, dados, avaliadas, entrada, faltam, recebimentos, usuario, ip
            )
        if recebimentos:
            # Os textos das amostras já concluídas foram gravados na conclusão de cada pessoa.
            proprios = [item for item in entrada.get("textosLaudo") or [] if normalizar_codigo(str(item["codigoAmostra"])) in minhas]
            alheios = [
                {"codigoAmostra": item["codigoAmostra"], "texto": item["textoLaudo"]}
                for item in dados["descricoesAmostras"] if item["codigoAmostra"] not in minhas and item.get("textoLaudo")
            ]
            entrada = {**entrada, "textosLaudo": proprios + alheios, "textoLaudo": None}
        for item in dados["descricoesAmostras"]:
            item.pop("textoLaudo", None)
        destino = proxima_etapa(caso["tipoExame"], ETAPA)
        if destino is None:
            raise HTTPException(status_code=409, detail=f"O fluxo do exame {caso['tipoExame']} não passa pela Macroscopia.")

        agora = agora_iso()
        responsavel = responsavel_autenticado(usuario)
        nomes_coloracoes = await self._nomes_coloracoes()
        retrato, laudo = await self._textos_da_conclusao(numero, entrada, dados["descricoesAmostras"], nomes_coloracoes)
        dados.update({
            "situacao": "CONCLUIDO",
            "descricaoMacroscopica": laudo,
            "responsavel": responsavel,
            "atualizadoEm": agora,
            "registradoEm": agora,
        })
        anterior, gravado = await self._gravar(caso, ocorrencia, versao, dados)
        if recebimentos:
            await self._exigir_registros().concluir_recebimentos([recebimentos[codigo]["id"] for codigo in minhas], responsavel, agora)
        laudo = await self._registrar_laudo(numero, {
            "casoEtapaId": ocorrencia["id"], "registroMacroscopiaId": gravado["id"], "texto": laudo,
            "textosAmostras": retrato, "autor": responsavel, "registradoEm": agora,
        }, motivo_nova_execucao="Nova macroscopia após revisão da peça")
        if await self.etapas.concluir_ocorrencia(ocorrencia["id"], responsavel, agora) is None:
            raise HTTPException(status_code=409, detail=f"A macroscopia do caso {numero} já foi concluída por outro usuário.")
        proxima = await self.etapas.abrir_ocorrencia(numero, destino)

        status_anterior, etapa_anterior = caso["status"], caso.get("etapaAtual")
        caso.update({"status": STATUS_CASO_POR_ETAPA[destino], "etapaAtual": destino, "etapaAtualDesde": agora})
        await self.casos.salvar_caso(caso)
        await self.casos.adicionar_historico(numero, _evento_historico(
            responsavel, "MACROSCOPIA_CONCLUIDA", "Macroscopia concluída",
            f"Laudo da macroscopia registrado ({len(dados['descricoesAmostras'])} amostra{'s' if len(dados['descricoesAmostras']) != 1 else ''}, "
            f"{len(cassetes)} cassete{'s' if len(cassetes) != 1 else ''}). "
            f"Encaminhado para {ETAPAS[destino]}.",
            setor=SETOR_MACROSCOPIA, ocorrido_em=agora,
        ))
        await _auditar(
            self.session, usuario, ip, "MACROSCOPIA_CONCLUIDA", f"caso_ap:{numero}",
            {"status": status_anterior, "etapaAtual": etapa_anterior, "registro": anterior},
            {"status": caso["status"], "etapaAtual": destino, "registro": gravado, "laudo": laudo, "proximaOcorrencia": proxima},
        )
        return await self.obter_registro(numero, usuario)

    # --- Recebimento por amostra (M18, visita do HC de 23/12) ------------------------------

    async def _recebimentos(self, ocorrencia: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
        """Recebimentos da ocorrência por amostra; vazio se o caso foi recebido inteiro ou ainda não chegou."""
        if ocorrencia is None:
            return {}
        itens = await self._exigir_registros().listar_recebimentos([ocorrencia["id"]])
        return {item["codigoAmostra"]: item for item in itens}

    @staticmethod
    def _editavel_por(recebimento: dict[str, Any] | None, usuario: dict[str, Any] | None) -> bool:
        """A amostra é da pessoa e ainda não foi concluída."""
        if recebimento is None or usuario is None or recebimento.get("concluidaEm"):
            return False
        return recebimento["recebidaPor"].get("login") == responsavel_autenticado(usuario)["login"]

    def _exigir_amostra_editavel(
        self, recebimentos: dict[str, dict[str, Any]], codigo: str, amostras: list[dict[str, Any]], usuario: dict[str, Any]
    ) -> None:
        """Com o caso recebido em parte, cada pessoa só altera as próprias amostras ainda não concluídas."""
        if not recebimentos or self._editavel_por(recebimentos.get(codigo), usuario):
            return
        rotulo = f"A amostra {_numeros(amostras, [codigo]) or codigo}"
        recebimento = recebimentos.get(codigo)
        if recebimento is None:
            raise HTTPException(status_code=409, detail=f"{rotulo} ainda não foi recebida. Receba-a pela leitura do código na fila.")
        if recebimento["recebidaPor"].get("login") != responsavel_autenticado(usuario)["login"]:
            nome = recebimento["recebidaPor"].get("nome") or "outra pessoa"
            raise HTTPException(status_code=403, detail=f"{rotulo} foi recebida por {nome}; só essa pessoa pode alterá-la.")
        raise HTTPException(status_code=409, detail=f"{rotulo} já foi concluída e não pode ser alterada.")

    async def _exigir_amostra_da_pessoa(
        self, caso: dict[str, Any], ocorrencia: dict[str, Any], codigo: str, usuario: dict[str, Any]
    ) -> None:
        self._exigir_amostra_editavel(await self._recebimentos(ocorrencia), codigo, amostras_do_caso(caso), usuario)

    async def _dados_mesclados(
        self,
        caso: dict[str, Any],
        ocorrencia: dict[str, Any],
        entrada: dict[str, Any],
        usuario: dict[str, Any],
        recebimentos: dict[str, dict[str, Any]],
    ) -> tuple[dict[str, Any], int]:
        """Formulário normalizado e versão a gravar.

        Com recebimento por amostra, o rascunho é um só para várias pessoas: aplica do formulário
        só as amostras da pessoa e mantém as demais como gravadas, na versão atual. Uma amostra
        alheia alterada no formulário é recusada (403); igual à gravada ou ausente, fica como está.
        """
        amostras = amostras_do_caso(caso)
        if not recebimentos:
            return self._dados_registro(entrada, amostras), entrada["versao"]
        # Sem o material do caso como padrão: ele é o consolidado de amostras de outras pessoas.
        sem_padrao = {**entrada, **{campo: None for campo in CAMPOS_MATERIAL_AMOSTRA}}
        dados = self._dados_registro(sem_padrao, amostras)
        atual = material_por_amostra(await self._exigir_registros().buscar_por_ocorrencia(ocorrencia["id"]))
        gravadas = {item["codigoAmostra"]: item for item in (atual or {}).get("descricoesAmostras") or []}
        vazias = {item["codigoAmostra"]: item for item in self._dados_registro({}, amostras)["descricoesAmostras"]}
        enviadas = {normalizar_codigo(str(item["codigoAmostra"])) for item in entrada.get("descricoesAmostras") or []}
        descricoes = []
        for item in dados["descricoesAmostras"]:
            codigo = item["codigoAmostra"]
            if self._editavel_por(recebimentos.get(codigo), usuario):
                descricoes.append(item)
                continue
            gravada = gravadas.get(codigo) or vazias[codigo]
            if codigo in enviadas and any(_normal(item.get(campo)) != _normal(gravada.get(campo)) for campo in _CAMPOS_DA_AMOSTRA):
                self._exigir_amostra_editavel(recebimentos, codigo, amostras, usuario)
            descricoes.append(dict(gravada))
        return {"descricoesAmostras": descricoes, **material_consolidado(descricoes)}, (atual["versao"] if atual else 0)

    async def _concluir_minhas_amostras(
        self,
        caso: dict[str, Any],
        ocorrencia: dict[str, Any],
        versao: int,
        dados: dict[str, Any],
        avaliadas: list[dict[str, Any]],
        entrada: dict[str, Any],
        faltam: list[str],
        recebimentos: dict[str, dict[str, Any]],
        usuario: dict[str, Any],
        ip: str | None,
    ) -> dict[str, Any]:
        """Conclusão parcial: grava o texto das amostras da pessoa e as fecha; o caso fica na Macroscopia."""
        numero = caso["numeroInterno"]
        amostras = amostras_do_caso(caso)
        minhas = [item["codigoAmostra"] for item in avaliadas]
        editados = {
            normalizar_codigo(str(item["codigoAmostra"])): (item.get("texto") or "").strip()
            for item in entrada.get("textosLaudo") or []
        }
        nomes_coloracoes = await self._nomes_coloracoes()
        pendencias = []
        for item in avaliadas:
            texto = editados.get(item["codigoAmostra"]) or texto_amostra(item, nomes_coloracoes)
            if tem_lacuna_pendente(texto):
                pendencias.append(f"Preencha as lacunas da máscara no texto da a{rotulo_amostra(item)[1:]}.")
            item["textoLaudo"] = texto
        if pendencias:
            raise HTTPException(status_code=422, detail=" ".join(pendencias))
        for item in dados["descricoesAmostras"]:
            item.pop("cassetes", None)  # o retrato dos cassetes é feito na conclusão do caso
        responsavel, agora = responsavel_autenticado(usuario), agora_iso()
        dados.update({"situacao": "RASCUNHO", "responsavel": responsavel, "atualizadoEm": agora})
        anterior, gravado = await self._gravar(caso, ocorrencia, versao, dados)
        await self._exigir_registros().concluir_recebimentos([recebimentos[codigo]["id"] for codigo in minhas], responsavel, agora)
        await self.casos.adicionar_historico(numero, _evento_historico(
            responsavel, "MACROSCOPIA_AMOSTRAS_CONCLUIDAS", "Amostras concluídas na Macroscopia",
            f"Amostra{'s' if len(minhas) != 1 else ''} {_numeros(amostras, minhas)} concluída{'s' if len(minhas) != 1 else ''} "
            f"por {responsavel['nome']}. Falta{'m' if len(faltam) != 1 else ''} a{'s' if len(faltam) != 1 else ''} "
            f"{_numeros(amostras, faltam)}.",
            setor=SETOR_MACROSCOPIA, ocorrido_em=agora,
        ))
        await _auditar(
            self.session, usuario, ip, "MACROSCOPIA_AMOSTRAS_CONCLUIDAS", f"caso_ap:{numero}",
            {"registro": anterior}, {"registro": gravado, "amostras": minhas, "faltam": faltam},
        )
        return await self.obter_registro(numero, usuario)

    def _situacao_recebimento(
        self,
        amostras: list[dict[str, Any]],
        ocorrencia: dict[str, Any] | None,
        recebimentos: dict[str, dict[str, Any]],
        usuario: dict[str, Any] | None,
    ) -> dict[str, Any]:
        """Quem recebeu cada amostra: o caso inteiro (como antes do M18), por amostra ou ninguém ainda."""
        inteiro = ocorrencia is not None and ocorrencia["status"] != "PENDENTE" and not recebimentos
        itens = []
        for amostra in amostras:
            recebimento = recebimentos.get(amostra["codigoAmostra"])
            itens.append({
                **amostra,
                "recebidaPor": recebimento["recebidaPor"] if recebimento else (ocorrencia or {}).get("responsavelInicio") if inteiro else None,
                "recebidaEm": recebimento["recebidaEm"] if recebimento else (ocorrencia or {}).get("iniciadaEm") if inteiro else None,
                "concluidaEm": recebimento["concluidaEm"] if recebimento else None,
                "minha": inteiro or self._editavel_por(recebimento, usuario),
            })
        return {
            "modo": "INTEIRO" if inteiro else "POR_AMOSTRA" if recebimentos else "NAO_RECEBIDO",
            "total": len(amostras),
            "recebidas": len(amostras) if inteiro else len(recebimentos),
            "concluidas": sum(1 for item in recebimentos.values() if item.get("concluidaEm")),
            "amostras": itens,
        }

    @staticmethod
    def _amostra_lida(codigo: str, amostras: list[dict[str, Any]], numero_interno: str) -> str | None:
        """Amostra indicada pela leitura: código do item ou os 3 últimos dígitos da etiqueta de 10.

        O número interno é também o código do item da 1ª amostra; lido, indica o caso, não a amostra.
        """
        leitura = normalizar_codigo(codigo)
        if leitura == numero_interno:
            return None
        if any(item["codigoAmostra"] == leitura for item in amostras):
            return leitura
        _, numero = extrair_codigo_e_amostra(leitura)
        if numero and numero.isdigit():
            return next(
                (item["codigoAmostra"] for item in amostras
                 if str(item["numeroAmostra"]).isdigit() and int(item["numeroAmostra"]) == int(numero)),
                None,
            )
        return None

    async def consultar_recebimento(self, codigo: str, usuario: dict[str, Any]) -> dict[str, Any]:
        """Leitura do código: as amostras do caso, quem já as recebeu e a amostra da etiqueta lida."""
        caso, ocorrencia = await self._caso_para_chegada(codigo)
        amostras = amostras_do_caso(caso)
        solicitacao = caso.get("solicitacao") or {}
        return {
            "numeroInterno": caso["numeroInterno"],
            "tipoExame": caso["tipoExame"],
            "urgente": bool(caso.get("urgente")),
            "nomePaciente": solicitacao.get("nomePaciente"),
            "amostraLida": self._amostra_lida(codigo, amostras, caso["numeroInterno"]),
            **self._situacao_recebimento(amostras, ocorrencia, await self._recebimentos(ocorrencia), usuario),
        }

    async def receber_amostras(
        self, codigo: str, codigos_amostra: list[str] | None, usuario: dict[str, Any], ip: str | None
    ) -> dict[str, Any]:
        """Recebe as amostras marcadas (todas as livres sem lista); todas de uma vez é a chegada de sempre."""
        caso, ocorrencia = await self._caso_para_chegada(codigo)
        numero = caso["numeroInterno"]
        amostras = amostras_do_caso(caso)
        por_codigo = {item["codigoAmostra"]: item for item in amostras}
        recebimentos = await self._recebimentos(ocorrencia)
        if ocorrencia["status"] != "PENDENTE" and not recebimentos:
            quem = (ocorrencia.get("responsavelInicio") or {}).get("nome") or "outra pessoa"
            raise HTTPException(status_code=409, detail=f"O caso {numero} já foi recebido inteiro por {quem} na Macroscopia.")
        if codigos_amostra is None:
            selecionadas = [item for item in por_codigo if item not in recebimentos]
            if not selecionadas:
                raise HTTPException(status_code=409, detail=f"Todas as amostras do caso {numero} já foram recebidas.")
        else:
            selecionadas = []
            for bruto in codigos_amostra:
                codigo_amostra = normalizar_codigo(bruto)
                if codigo_amostra not in por_codigo:
                    raise HTTPException(status_code=422, detail=f"A amostra {codigo_amostra} não pertence a este caso.")
                if recebido := recebimentos.get(codigo_amostra):
                    nome = recebido["recebidaPor"].get("nome") or "outra pessoa"
                    raise HTTPException(
                        status_code=409,
                        detail=f"A amostra {por_codigo[codigo_amostra]['numeroAmostra']} já foi recebida por {nome}.",
                    )
                if codigo_amostra not in selecionadas:
                    selecionadas.append(codigo_amostra)
            if not selecionadas:
                raise HTTPException(status_code=422, detail="Marque ao menos uma amostra a receber.")
        if not recebimentos and len(selecionadas) == len(amostras):
            # Uma pessoa com todas as amostras: a chegada de antes do M18, sem restrição por amostra.
            chegada = await self.registrar_chegada(numero, usuario, ip)
            return {"registrada": chegada["registrada"], **await self.consultar_recebimento(numero, usuario)}

        responsavel, agora = responsavel_autenticado(usuario), agora_iso()
        status_anterior = caso["status"]
        primeiro = ocorrencia["status"] == "PENDENTE"
        if primeiro:
            iniciada = await self.etapas.iniciar_ocorrencia(ocorrencia["id"], responsavel, agora)
            if iniciada is None:
                raise HTTPException(status_code=409, detail=f"Outra pessoa acabou de receber o caso {numero}. Leia o código de novo.")
            ocorrencia = iniciada
            caso["status"] = STATUS_CASO_POR_ETAPA[ETAPA]
            await self.casos.salvar_caso(caso)
        try:
            gravados = await self._exigir_registros().registrar_recebimentos(numero, ocorrencia["id"], selecionadas, responsavel, agora)
        except IntegrityError as erro:  # outra pessoa marcou a mesma amostra ao mesmo tempo
            await self.session.rollback()
            raise HTTPException(
                status_code=409, detail="Outra pessoa acabou de receber uma das amostras marcadas. Leia o código de novo.",
            ) from erro
        plural = "s" if len(selecionadas) != 1 else ""
        await self.casos.adicionar_historico(numero, _evento_historico(
            responsavel,
            "ETAPA_RECEBIDA" if primeiro else "AMOSTRAS_RECEBIDAS",
            "Recebido na Macroscopia" if primeiro else "Amostras recebidas na Macroscopia",
            f"Amostra{plural} {_numeros(amostras, selecionadas)} recebida{plural} por {responsavel['nome']} "
            f"({len(recebimentos) + len(gravados)} de {len(amostras)}).",
            setor=SETOR_MACROSCOPIA, ocorrido_em=agora,
        ))
        await _auditar(
            self.session, usuario, ip, "MACROSCOPIA_RECEBIMENTO_AMOSTRAS", f"caso_ap:{numero}",
            {"status": status_anterior, "recebimentos": list(recebimentos.values())},
            {"status": caso["status"], "ocorrencia": ocorrencia, "recebidas": gravados},
        )
        return {"registrada": True, **await self.consultar_recebimento(numero, usuario)}

    async def listar_fila(self, situacao: SituacaoFila = "TODAS", com_nao_recebidas: bool = False) -> list[dict[str, Any]]:
        """Fila com a situação do recebimento por amostra: “Parcial (2 de 4)” e o filtro de não recebidas."""
        itens = await super().listar_fila(situacao)
        recebimentos = await self._exigir_registros().listar_recebimentos([item["ocorrenciaId"] for item in itens])
        por_ocorrencia: dict[int, list[dict[str, Any]]] = {}
        for recebimento in recebimentos:
            por_ocorrencia.setdefault(recebimento["casoEtapaId"], []).append(recebimento)
        for item in itens:
            linhas = por_ocorrencia.get(item["ocorrenciaId"], [])
            total = item["quantidadeAmostras"] or 0
            item["amostrasRecebidas"] = len(linhas) if linhas else 0 if item["situacao"] == "PENDENTE" else total
            item["amostrasConcluidas"] = sum(1 for linha in linhas if linha.get("concluidaEm"))
            item["recebimentoPorAmostra"] = bool(linhas)
            item["responsaveisAmostras"] = sorted({linha["recebidaPor"].get("nome") or "" for linha in linhas} - {""})
        if com_nao_recebidas:
            itens = [item for item in itens if item["amostrasRecebidas"] < (item["quantidadeAmostras"] or 0)]
        return itens


    # --- Clivagem em cassetes (M5, change add-macroscopy-grossing-materials) ---------------

    async def _cassetes(self, numero: str) -> list[dict[str, Any]]:
        cassetes = await self._exigir_registros().listar_cassetes(numero)
        return sorted(cassetes, key=lambda item: ordem_rotulo(item["rotulo"]))

    @staticmethod
    def _campos_cassete(
        entrada: dict[str, Any],
        codigos_ativos: set[str],
        codigos_preservados: set[str] | None = None,
    ) -> dict[str, Any]:
        """Valida fragmentos (1 a 99, ou “Vários” dos clientes antigos) e colorações ativas; a H&E é implícita."""
        quantidade, varios = entrada.get("quantidadeFragmentos"), bool(entrada.get("fragmentosVarios"))
        if quantidade and varios:
            raise HTTPException(status_code=422, detail="Informe a quantidade de fragmentos ou “Vários”, não os dois.")
        permitidos = codigos_ativos | (codigos_preservados or set())
        coloracoes: list[str] = []
        for bruto in entrada.get("coloracoesEspeciais") or []:
            codigo = str(bruto).strip().upper()
            if codigo == COLORACAO_IMPLICITA:
                raise HTTPException(status_code=422, detail="A H&E é feita em todo cassete e não precisa ser marcada.")
            if codigo not in permitidos:
                raise HTTPException(status_code=422, detail=f"A coloração {bruto} não está ativa no catálogo.")
            if codigo not in coloracoes:
                coloracoes.append(codigo)
        return {
            "quantidadeFragmentos": None if varios else quantidade,
            "fragmentosVarios": varios,
            "descricao": (entrada.get("descricao") or "").strip() or None,
            "coloracoesEspeciais": coloracoes,
        }

    @staticmethod
    def _validar_rotulo(
        bruto: str, codigo_amostra: str, cassetes: list[dict[str, Any]], codigo_atual: str | None = None
    ) -> str:
        """Rótulo único no caso; a letra pertence a uma só amostra; `B` e `B1` não convivem."""
        rotulo = normalizar_rotulo(bruto)
        if not ROTULO_CASSETE.match(rotulo):
            raise HTTPException(
                status_code=422,
                detail="Rótulo de cassete inválido: use a letra (A, B…) e, para subdividir, um número (B1, B2…).",
            )
        outros = [item for item in cassetes if item["codigo"] != codigo_atual]
        if any(item["rotulo"] == rotulo for item in outros):
            raise HTTPException(status_code=422, detail=f"O rótulo {rotulo} já existe neste caso.")
        base = base_do_rotulo(rotulo)
        mesma_letra = [item for item in outros if base_do_rotulo(item["rotulo"]) == base]
        if any(item["codigoAmostra"] != codigo_amostra for item in mesma_letra):
            raise HTTPException(status_code=422, detail=f"A letra {base} já está em cassete de outra amostra.")
        if rotulo == base and mesma_letra:
            raise HTTPException(status_code=422, detail=f"O cassete {base} está subdividido; use {base}1, {base}2…")
        if rotulo != base and any(item["rotulo"] == base for item in mesma_letra):
            raise HTTPException(status_code=422, detail=f"Renomeie o cassete {base} para {base}1 antes de criar outra subdivisão.")
        return rotulo

    async def _clivagem_editavel(self, numero: str) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
        """Clivagem só muda com a Macroscopia em andamento; depois da conclusão, 409."""
        caso = await self._caso_existente(numero)
        ocorrencia = await self._ocorrencia_editavel(caso)
        return caso, ocorrencia, await self._cassetes(caso["numeroInterno"])

    @staticmethod
    def _cassete_da_ocorrencia(
        codigo: str, cassetes: list[dict[str, Any]], ocorrencia: dict[str, Any], numero: str
    ) -> dict[str, Any]:
        cassete = next((item for item in cassetes if item["codigo"] == codigo.strip().upper()), None)
        if cassete is None:
            raise HTTPException(status_code=404, detail=f"Cassete {codigo} não encontrado no caso {numero}.")
        if cassete.get("ocorrenciaMacroscopiaId") != ocorrencia["id"]:
            raise HTTPException(
                status_code=409,
                detail=f"O cassete {cassete['rotulo']} é de uma macroscopia já concluída e não pode ser alterado.",
            )
        return cassete

    async def criar_cassete(self, entrada: dict[str, Any], usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        """Cria o cassete sob a amostra, com a próxima letra do caso quando o rótulo não vem."""
        return await self._com_codigo_unico(lambda: self._criar_cassete(entrada, usuario, ip))

    async def _criar_cassete(self, entrada: dict[str, Any], usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        caso, ocorrencia, cassetes = await self._clivagem_editavel(entrada["numeroInterno"])
        numero = caso["numeroInterno"]
        codigo_amostra = entrada["codigoAmostra"].strip().upper()
        amostra = next((item for item in amostras_do_caso(caso) if item["codigoAmostra"] == codigo_amostra), None)
        if amostra is None:
            raise HTTPException(status_code=422, detail=f"A amostra {codigo_amostra} não pertence a este caso.")
        await self._exigir_amostra_da_pessoa(caso, ocorrencia, codigo_amostra, usuario)
        rotulo = self._validar_rotulo(entrada.get("rotulo") or proximo_rotulo(cassetes), codigo_amostra, cassetes)
        codigos_ativos = {item["codigo"] for item in await self._coloracoes_ativas()}
        # M16: a descrição é da amostra; o cassete novo não herda nem pede descrição.
        campos = self._campos_cassete(entrada, codigos_ativos)
        registros = self._exigir_registros()
        criado = await registros.criar_cassete(numero, await registros.proximo_codigo_cassete(numero), codigo_amostra, {
            "tipoItem": "BLOCO",
            "rotulo": rotulo,
            **campos,
            "origem": "ROTINA",
            "status": "DISPONIVEL",
            "ocorrenciaMacroscopiaId": ocorrencia["id"],
            "criadoPor": responsavel_autenticado(usuario),
            "criadoEm": agora_iso(),
        })
        await _auditar(self.session, usuario, ip, "MACROSCOPIA_CASSETE_CRIADO", f"item_material:{criado['codigo']}", None, criado)
        return {"cassetes": await self._cassetes(numero)}

    async def alterar_cassete(self, entrada: dict[str, Any], usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        """Altera rótulo (subdivisão ou correção), fragmentos, descrição e colorações."""
        caso, ocorrencia, cassetes = await self._clivagem_editavel(entrada["numeroInterno"])
        numero = caso["numeroInterno"]
        anterior = self._cassete_da_ocorrencia(entrada["codigo"], cassetes, ocorrencia, numero)
        await self._exigir_amostra_da_pessoa(caso, ocorrencia, anterior["codigoAmostra"], usuario)
        rotulo = self._validar_rotulo(entrada["rotulo"], anterior["codigoAmostra"], cassetes, anterior["codigo"])
        codigos_ativos = {item["codigo"] for item in await self._coloracoes_ativas()}
        codigos_preservados = {str(c).strip().upper() for c in anterior.get("coloracoesEspeciais") or []}
        dados = {chave: valor for chave, valor in anterior.items() if chave not in ("codigo", "codigoAmostra")}
        campos = self._campos_cassete(entrada, codigos_ativos, codigos_preservados)
        if campos["descricao"] is None:
            campos["descricao"] = anterior.get("descricao")  # a tela não edita mais; preserva a dos antigos
        dados.update({
            "rotulo": rotulo,
            **campos,
            "atualizadoPor": responsavel_autenticado(usuario),
            "atualizadoEm": agora_iso(),
        })
        gravado = await self._exigir_registros().atualizar_cassete(anterior["codigo"], dados)
        await _auditar(self.session, usuario, ip, "MACROSCOPIA_CASSETE_ALTERADO", f"item_material:{anterior['codigo']}", anterior, gravado)
        return {"cassetes": await self._cassetes(numero)}

    async def remover_cassete(self, numero: str, codigo: str, usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        """Remoção lógica antes da conclusão (sem DELETE físico, 06-arquitetura.md)."""
        caso, ocorrencia, cassetes = await self._clivagem_editavel(numero)
        anterior = self._cassete_da_ocorrencia(codigo, cassetes, ocorrencia, caso["numeroInterno"])
        await self._exigir_amostra_da_pessoa(caso, ocorrencia, anterior["codigoAmostra"], usuario)
        dados = {chave: valor for chave, valor in anterior.items() if chave not in ("codigo", "codigoAmostra")}
        dados.update({"removidoPor": responsavel_autenticado(usuario), "removidoEm": agora_iso()})
        registros = self._exigir_registros()
        gravado = await registros.atualizar_cassete(anterior["codigo"], dados)
        await _auditar(self.session, usuario, ip, "MACROSCOPIA_CASSETE_REMOVIDO", f"item_material:{anterior['codigo']}", anterior, gravado)
        # M16: “Se eu tenho A1, é porque eu tenho A2”; a subdivisão que sobra sozinha volta à letra.
        base = base_do_rotulo(anterior["rotulo"])
        restantes = subdivisoes([item for item in cassetes if item["codigo"] != anterior["codigo"]], base)
        if len(restantes) == 1 and restantes[0]["rotulo"] != base:
            unico = restantes[0]
            dados_unico = {chave: valor for chave, valor in unico.items() if chave not in ("codigo", "codigoAmostra")}
            dados_unico.update({"rotulo": base, "atualizadoPor": responsavel_autenticado(usuario), "atualizadoEm": agora_iso()})
            regravado = await registros.atualizar_cassete(unico["codigo"], dados_unico)
            await _auditar(self.session, usuario, ip, "MACROSCOPIA_CASSETE_ALTERADO", f"item_material:{unico['codigo']}", unico, regravado)
        return {"cassetes": await self._cassetes(caso["numeroInterno"])}

    async def subdividir_cassete(self, entrada: dict[str, Any], usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        """“+ subdividir” (M16): `A` vira `A1` (mesmo código) e ganha `A2`; com `A1`…`An`, cria `An+1`."""
        return await self._com_codigo_unico(lambda: self._subdividir_cassete(entrada, usuario, ip))

    async def _subdividir_cassete(self, entrada: dict[str, Any], usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        caso, ocorrencia, cassetes = await self._clivagem_editavel(entrada["numeroInterno"])
        numero = caso["numeroInterno"]
        origem = self._cassete_da_ocorrencia(entrada["codigo"], cassetes, ocorrencia, numero)
        await self._exigir_amostra_da_pessoa(caso, ocorrencia, origem["codigoAmostra"], usuario)
        base = base_do_rotulo(origem["rotulo"])
        registros, responsavel, agora = self._exigir_registros(), responsavel_autenticado(usuario), agora_iso()
        antes = [dict(item) for item in subdivisoes(cassetes, base)]
        renomeado = None
        if origem["rotulo"] == base:
            dados = {chave: valor for chave, valor in origem.items() if chave not in ("codigo", "codigoAmostra")}
            dados.update({"rotulo": f"{base}1", "atualizadoPor": responsavel, "atualizadoEm": agora})
            renomeado = await registros.atualizar_cassete(origem["codigo"], dados)
            cassetes = [renomeado if item["codigo"] == origem["codigo"] else item for item in cassetes]
        rotulo = proxima_subdivisao(cassetes, base)
        if not ROTULO_CASSETE.match(rotulo):
            raise HTTPException(status_code=422, detail=f"O cassete {base} já tem o máximo de subdivisões.")
        criado = await registros.criar_cassete(numero, await registros.proximo_codigo_cassete(numero), origem["codigoAmostra"], {
            "tipoItem": "BLOCO",
            "rotulo": rotulo,
            "quantidadeFragmentos": None,
            "fragmentosVarios": False,
            "descricao": None,
            "coloracoesEspeciais": [],
            "origem": "ROTINA",
            "status": "DISPONIVEL",
            "ocorrenciaMacroscopiaId": ocorrencia["id"],
            "criadoPor": responsavel,
            "criadoEm": agora,
        })
        # Uma auditoria só para a operação: renomear e criar nunca aparecem separados.
        await _auditar(self.session, usuario, ip, "MACROSCOPIA_CASSETE_SUBDIVIDIDO", f"item_material:{origem['codigo']}",
                       {"cassetes": antes}, {"renomeado": renomeado, "criado": criado})
        return {"cassetes": await self._cassetes(numero)}

    async def _descartar_cassetes_da_ocorrencia(
        self, numero: str, ocorrencia: dict[str, Any], usuario: dict[str, Any], ip: str | None, agora: str
    ) -> list[str]:
        """Remoção lógica dos cassetes da ocorrência devolvida (sem DELETE físico, 06-arquitetura.md)."""
        registros, responsavel, rotulos = self._exigir_registros(), responsavel_autenticado(usuario), []
        for anterior in await self._cassetes(numero):
            if anterior.get("ocorrenciaMacroscopiaId") != ocorrencia["id"]:
                continue
            dados = {chave: valor for chave, valor in anterior.items() if chave not in ("codigo", "codigoAmostra")}
            dados.update({"removidoPor": responsavel, "removidoEm": agora, "motivoRemocao": "DEVOLVIDA_RECEPCAO"})
            gravado = await registros.atualizar_cassete(anterior["codigo"], dados)
            await _auditar(self.session, usuario, ip, "MACROSCOPIA_CASSETE_REMOVIDO", f"item_material:{anterior['codigo']}", anterior, gravado)
            rotulos.append(anterior["rotulo"])
        return rotulos

    async def um_cassete_por_amostra(self, numero: str, usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        """Atalho: um cassete para cada amostra que ainda não tem, com letras em sequência."""
        return await self._com_codigo_unico(lambda: self._um_cassete_por_amostra(numero, usuario, ip))

    async def _um_cassete_por_amostra(self, numero: str, usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        caso, ocorrencia, cassetes = await self._clivagem_editavel(numero)
        numero = caso["numeroInterno"]
        registros = self._exigir_registros()
        responsavel, agora = responsavel_autenticado(usuario), agora_iso()
        criados: list[dict[str, Any]] = []
        recebimentos = await self._recebimentos(ocorrencia)
        for amostra in amostras_do_caso(caso):
            if any(item["codigoAmostra"] == amostra["codigoAmostra"] for item in cassetes):
                continue
            if recebimentos and not self._editavel_por(recebimentos.get(amostra["codigoAmostra"]), usuario):
                continue  # M18: só as amostras da pessoa
            criado = await registros.criar_cassete(numero, await registros.proximo_codigo_cassete(numero), amostra["codigoAmostra"], {
                "tipoItem": "BLOCO",
                "rotulo": proximo_rotulo(cassetes),
                "quantidadeFragmentos": None,
                "fragmentosVarios": False,
                "descricao": None,  # M16: a descrição é da amostra
                "coloracoesEspeciais": [],
                "origem": "ROTINA",
                "status": "DISPONIVEL",
                "ocorrenciaMacroscopiaId": ocorrencia["id"],
                "criadoPor": responsavel,
                "criadoEm": agora,
            })
            cassetes.append(criado)
            criados.append(criado)
        if criados:
            await _auditar(self.session, usuario, ip, "MACROSCOPIA_CASSETES_POR_AMOSTRA", f"caso_ap:{numero}", None, {"cassetes": criados})
        return {"cassetes": await self._cassetes(numero), "criados": len(criados)}

    # --- Não conformidade e retornos (M6, change add-macroscopy-return-flow) ---------------

    async def registrar_nao_conformidade(self, entrada: dict[str, Any], usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        """Não conformidade na bancada com os dois desfechos do AGHU (18/11).

        Se a macro ainda não salvou no AGHU, o caso é devolvido à Recepção com a mesma
        solicitação; se já salvou, o exame é cancelado e a Recepção abre nova solicitação.
        Nos dois casos a ocorrência fica DISPENSADA e o rascunho ou registro é preservado.
        Na devolução, a amostra que volta é nova (decisão de 08/12): os cassetes desta
        ocorrência são removidos logicamente, e a nova macroscopia recomeça na letra A.
        """
        caso = await self._caso_existente(entrada["numeroInterno"])
        numero = caso["numeroInterno"]
        if caso["status"] in STATUS_CASO_BLOQUEADOS:
            rotulo = STATUS_CASO_BLOQUEADOS[caso["status"]]
            raise HTTPException(status_code=409, detail=f'O caso {numero} está "{rotulo}" e não aceita não conformidade.')
        ocorrencia = await self.etapas.buscar_ocorrencia_ativa(numero, ETAPA)
        if ocorrencia is None:
            raise HTTPException(status_code=409, detail=f"O caso {numero} não está na Macroscopia.")
        tipo = entrada["tipo"]
        if tipo not in MOTIVOS_NC_BANCADA:
            raise HTTPException(status_code=422, detail="Motivo de não conformidade não disponível na bancada.")
        descricao = (entrada.get("descricao") or "").strip()
        if tipo == "OUTROS" and not descricao:
            raise HTTPException(status_code=422, detail="Descreva a não conformidade no motivo “Outros”.")
        descricao = descricao or TIPOS_NAO_CONFORMIDADE[tipo]
        cancelar = bool(entrada["macroSalvaNoAghu"])
        if not cancelar and _laudo_vigente(await self._exigir_registros().listar_laudos(numero)):
            # Revisão da peça: a macro deste caso já foi concluída e registrada (D1), então a regra
            # de 18/11 só admite cancelar o exame; devolver a mesma solicitação não é possível.
            raise HTTPException(
                status_code=422,
                detail="A macroscopia deste caso já foi concluída antes: a não conformidade só pode cancelar o exame.",
            )
        desfecho = "CANCELAR_EXAME" if cancelar else "DEVOLVER_RECEPCAO"

        agora = agora_iso()
        responsavel = responsavel_autenticado(usuario)
        codigo_retorno = "EXAME_CANCELADO" if cancelar else "DEVOLVIDA_RECEPCAO"
        dispensada = await self.etapas.dispensar_ocorrencia(
            ocorrencia["id"], responsavel, agora, observacao_retorno(codigo_retorno, f"{TIPOS_NAO_CONFORMIDADE[tipo]} — {descricao}"),
        )
        if dispensada is None:
            raise HTTPException(status_code=409, detail=f"A macroscopia do caso {numero} já foi encerrada por outro usuário.")

        solicitacao = caso["solicitacao"]
        status_anterior = caso["status"]
        nao_conformidade = await self.casos.adicionar_nao_conformidade({
            "casoNumero": numero,
            "solicitacaoCodigo": solicitacao["codigoSolicitacao"],
            "solicitacaoIds": [solicitacao["id"]],
            "tipo": tipo,
            "descricao": descricao,
            "observacao": (entrada.get("observacao") or "").strip() or None,
            "setor": SETOR_MACROSCOPIA,
            "etapa": SETOR_MACROSCOPIA,
            "etapaCodigo": ETAPA,
            "unidadeOrigem": solicitacao.get("unidade"),
            "registradoPor": responsavel,
            "registradoEm": agora,
            "status": "RESOLVIDA" if cancelar else "ABERTA",
            # Ao regularizar, o caso volta a aguardar a chegada na Macroscopia (nova ocorrência).
            "statusCasoAnterior": "RECEBIDO",
            "desfecho": desfecho,
            "macroSalvaNoAghu": cancelar,
        })
        devolucao, cassetes_descartados = None, []
        if cancelar:
            caso["status"] = "CANCELADO"
            caso["cancelamento"] = {
                "motivo": f"Não conformidade na Macroscopia: {descricao}. Abrir nova solicitação no AGHU.",
                "canceladoPor": responsavel,
                "canceladoEm": agora,
            }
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
                "statusCasoAnterior": "RECEBIDO",
                "rejeicaoNaRecepcao": False,
            })
            caso["status"] = "DEVOLVIDO"
            cassetes_descartados = await self._descartar_cassetes_da_ocorrencia(numero, ocorrencia, usuario, ip, agora)
        await self.casos.salvar_caso(caso)
        await self.casos.adicionar_historico(numero, _evento_historico(
            responsavel, "NAO_CONFORMIDADE", "Não conformidade registrada",
            f"{TIPOS_NAO_CONFORMIDADE[tipo]} — {descricao} (identificada na Macroscopia).",
            setor=SETOR_MACROSCOPIA, ocorrido_em=agora,
        ))
        if cancelar:
            await self.casos.adicionar_historico(numero, _evento_historico(
                responsavel, "CASO_CANCELADO", "Exame cancelado",
                "A macro já havia salvo no AGHU: o exame foi cancelado e a Recepção deve abrir nova solicitação.",
                setor=SETOR_MACROSCOPIA, ocorrido_em=agora,
            ))
        else:
            await self.casos.adicionar_historico(numero, _evento_historico(
                responsavel, "DEVOLUCAO", "Devolvido à Recepção",
                "A macro ainda não havia salvo no AGHU: a Recepção cancela o recebimento e regulariza com a mesma solicitação."
                + (f" Cassetes descartados: {', '.join(cassetes_descartados)}." if cassetes_descartados else ""),
                setor=SETOR_MACROSCOPIA, ocorrido_em=agora,
            ))
        await _auditar(
            self.session, usuario, ip, "MACROSCOPIA_NAO_CONFORMIDADE", f"caso_ap:{numero}",
            {"status": status_anterior, "ocorrencia": ocorrencia},
            {
                "status": caso["status"], "ocorrencia": dispensada, "desfecho": desfecho, "macroSalvaNoAghu": cancelar,
                "naoConformidade": nao_conformidade["id"], "devolucao": devolucao["id"] if devolucao else None,
            },
        )
        return {
            "desfecho": desfecho,
            "naoConformidade": nao_conformidade,
            "devolucao": devolucao,
            "caso": await self.casos.buscar_caso(numero) or caso,
        }

    async def solicitar_revisao_peca(self, entrada: dict[str, Any], usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        """Retorno técnico da Microscopia (HC4): nova ocorrência de Macroscopia, sem alterar o registro anterior."""
        caso = await self._caso_existente(entrada["numeroInterno"])
        numero = caso["numeroInterno"]
        motivo = (entrada.get("motivo") or "").strip()
        if not motivo:
            raise HTTPException(status_code=422, detail="Informe o motivo da revisão da peça.")
        if caso["status"] in STATUS_CASO_BLOQUEADOS:
            rotulo = STATUS_CASO_BLOQUEADOS[caso["status"]]
            raise HTTPException(status_code=409, detail=f'O caso {numero} está "{rotulo}" e não aceita retorno.')
        if caso["tipoExame"] != "HP" or not await self._exigir_registros().buscar_ultimo_concluido(numero):
            raise HTTPException(status_code=409, detail=f"O caso {numero} não tem macroscopia concluída para revisar.")
        microscopia = await self.etapas.buscar_ocorrencia_ativa(numero, "MICROSCOPIA")
        if microscopia is None:
            raise HTTPException(status_code=409, detail=f"O caso {numero} não está na Microscopia.")

        agora = agora_iso()
        responsavel = responsavel_autenticado(usuario)
        dispensada = await self.etapas.dispensar_ocorrencia(
            microscopia["id"], responsavel, agora, observacao_retorno("RETORNO_MACROSCOPIA", motivo),
        )
        if dispensada is None:
            raise HTTPException(status_code=409, detail=f"A microscopia do caso {numero} já foi encerrada por outro usuário.")
        nova = await self.etapas.abrir_ocorrencia(
            numero, ETAPA, observacao_retorno("REVISAO_PECA", f"{motivo} (solicitada por {responsavel['nome']})"),
        )
        status_anterior, etapa_anterior = caso["status"], caso.get("etapaAtual")
        caso.update({"status": STATUS_CASO_POR_ETAPA[ETAPA], "etapaAtual": ETAPA, "etapaAtualDesde": agora})
        await self.casos.salvar_caso(caso)
        await self.casos.adicionar_historico(numero, _evento_historico(
            responsavel, "RETORNO_ETAPA", "Retorno para revisão da peça",
            f"{motivo}. O caso volta à fila da Macroscopia; o registro anterior é mantido.",
            setor="Microscopia", ocorrido_em=agora,
        ))
        await _auditar(
            self.session, usuario, ip, "MACROSCOPIA_REVISAO_PECA", f"caso_ap:{numero}",
            {"status": status_anterior, "etapaAtual": etapa_anterior, "ocorrencia": microscopia},
            {"status": caso["status"], "etapaAtual": ETAPA, "ocorrencia": dispensada, "novaOcorrencia": nova},
        )
        return {"ocorrencia": nova, "caso": await self.casos.buscar_caso(numero) or caso}

    # --- Laudo macroscópico versionado (M7, change add-macroscopy-report) -----------------

    async def _textos_da_conclusao(
        self, numero: str, entrada: dict[str, Any], descricoes: list[dict[str, Any]], nomes_coloracoes: dict[str, str]
    ) -> tuple[list[dict[str, Any]] | None, str]:
        """Retrato dos textos por amostra e texto do caso (M17).

        Cliente anterior ao M17 que manda só `textoLaudo` grava o texto único, como antes (retrato nulo).
        """
        editados = {
            str(item["codigoAmostra"]).strip().upper(): (item.get("texto") or "").strip()
            for item in entrada.get("textosLaudo") or []
        }
        texto_unico = (entrada.get("textoLaudo") or "").strip()
        if texto_unico and not editados:
            if tem_lacuna_pendente(texto_unico):
                raise HTTPException(status_code=422, detail="Preencha as lacunas da máscara no texto do laudo.")
            return None, texto_unico
        codigos = {item["codigoAmostra"] for item in descricoes}
        if desconhecidas := sorted(set(editados) - codigos):
            raise HTTPException(status_code=422, detail=f"A amostra {desconhecidas[0]} não pertence a este caso.")
        textos: dict[str, str] = {}
        pendencias: list[str] = []
        for item in descricoes:
            texto = editados.get(item["codigoAmostra"]) or texto_amostra(item, nomes_coloracoes)
            if tem_lacuna_pendente(texto):
                pendencias.append(f"Preencha as lacunas da máscara no texto da a{rotulo_amostra(item)[1:]}.")
            textos[item["codigoAmostra"]] = texto
        if pendencias:
            raise HTTPException(status_code=422, detail=" ".join(pendencias))
        retrato = retrato_textos(descricoes, textos)
        # Nova macroscopia após revisão da peça: a amostra continua a numeração das suas versões.
        anterior = _laudo_vigente(await self._exigir_registros().listar_laudos(numero))
        versoes = {item["codigoAmostra"]: item["versao"] for item in (anterior or {}).get("textosAmostras") or []}
        for item in retrato:
            item["versao"] = versoes.get(item["codigoAmostra"], 0) + 1
        return retrato, texto_do_caso(numero, retrato)

    async def _registrar_laudo(
        self, numero: str, dados: dict[str, Any], motivo_nova_execucao: str | None = None
    ) -> dict[str, Any]:
        """Grava a versão 1 ou, se já houver laudo (revisão da peça), uma nova versão ligada à vigente."""
        registros = self._exigir_registros()
        vigente = _laudo_vigente(await registros.listar_laudos(numero))
        if vigente is not None and not dados.get("motivoCorrecao"):
            dados = {**dados, "motivoCorrecao": motivo_nova_execucao}
        versao = await registros.registrar_versao_laudo(numero, dados, vigente["id"] if vigente else None)
        if versao is None:
            raise HTTPException(status_code=409, detail=f"O laudo do caso {numero} foi alterado por outro usuário. Recarregue a página.")
        return versao

    async def corrigir_laudo(self, entrada: dict[str, Any], usuario: dict[str, Any], ip: str | None) -> dict[str, Any]:
        """Correção do texto (residente, staff ou técnico, 04/12): nova versão com motivo; a anterior fica SUBSTITUIDO."""
        caso = await self._caso_existente(entrada["numeroInterno"])
        numero = caso["numeroInterno"]
        if caso["status"] in STATUS_CASO_BLOQUEADOS:
            rotulo = STATUS_CASO_BLOQUEADOS[caso["status"]]
            raise HTTPException(status_code=409, detail=f'O caso {numero} está "{rotulo}" e não aceita correção do laudo.')
        texto = (entrada.get("texto") or "").strip()
        motivo = (entrada.get("motivo") or "").strip()
        if not motivo:
            raise HTTPException(status_code=422, detail="Informe o motivo da correção.")
        if not texto:
            raise HTTPException(status_code=422, detail="O texto do laudo não pode ficar vazio.")
        vigente = _laudo_vigente(await self._exigir_registros().listar_laudos(numero))
        if vigente is None:
            raise HTTPException(status_code=409, detail=f"O caso {numero} ainda não tem laudo macroscópico.")
        if vigente.get("textosAmostras"):
            return await self._corrigir_texto_amostra(caso, vigente, entrada, texto, motivo, usuario, ip)
        if entrada.get("codigoAmostra"):
            raise HTTPException(
                status_code=422,
                detail="Este laudo está no formato anterior (texto único do caso): corrija o texto do caso, sem escolher amostra.",
            )
        if vigente["versao"] != entrada["versaoVigente"]:
            raise HTTPException(
                status_code=409,
                detail=f"O laudo do caso {numero} já está na versão {vigente['versao']}. Recarregue a página antes de corrigir.",
            )
        if texto == vigente["texto"].strip():
            raise HTTPException(status_code=422, detail="O texto corrigido é igual ao da versão vigente.")
        if tem_lacuna_pendente(texto):
            # Mesma regra da conclusão (add-macroscopy-text-masks): laudo não sai com lacuna vazia.
            raise HTTPException(status_code=422, detail="Preencha as lacunas da máscara no texto do laudo.")

        agora = agora_iso()
        responsavel = responsavel_autenticado(usuario)
        nova = await self._registrar_laudo(numero, {
            "casoEtapaId": vigente["casoEtapaId"], "registroMacroscopiaId": vigente["registroMacroscopiaId"],
            "texto": texto, "autor": responsavel, "registradoEm": agora, "motivoCorrecao": motivo,
        })
        await self.casos.adicionar_historico(numero, _evento_historico(
            responsavel, "LAUDO_MACROSCOPICO_CORRIGIDO", "Laudo macroscópico corrigido",
            f"Versão {nova['versao']} (substitui a versão {vigente['versao']}). Motivo: {motivo}",
            setor=SETOR_MACROSCOPIA, ocorrido_em=agora,
        ))
        await _auditar(
            self.session, usuario, ip, "MACROSCOPIA_LAUDO_CORRIGIDO", f"caso_ap:{numero}",
            {"laudo": vigente}, {"laudo": nova},
        )
        return {"vigente": nova, "versoes": await self._exigir_registros().listar_laudos(numero)}

    async def _corrigir_texto_amostra(
        self,
        caso: dict[str, Any],
        vigente: dict[str, Any],
        entrada: dict[str, Any],
        texto: str,
        motivo: str,
        usuario: dict[str, Any],
        ip: str | None,
    ) -> dict[str, Any]:
        """Correção de uma amostra (M17): só ela sobe de versão; o texto do caso é refeito."""
        numero = caso["numeroInterno"]
        codigo = str(entrada.get("codigoAmostra") or "").strip().upper()
        if not codigo:
            raise HTTPException(status_code=422, detail="Escolha a amostra cujo texto será corrigido.")
        retrato = [dict(item) for item in vigente["textosAmostras"]]
        alvo = next((item for item in retrato if item["codigoAmostra"] == codigo), None)
        if alvo is None:
            raise HTTPException(status_code=422, detail=f"A amostra {codigo} não pertence a este caso.")
        rotulo = rotulo_amostra(alvo)
        if alvo["versao"] != entrada["versaoVigente"]:
            raise HTTPException(
                status_code=409,
                detail=f"O texto da {rotulo[0].lower()}{rotulo[1:]} já está na versão {alvo['versao']}. Recarregue a página antes de corrigir.",
            )
        if texto == (alvo.get("texto") or "").strip():
            raise HTTPException(status_code=422, detail="O texto corrigido é igual ao da versão vigente.")
        if tem_lacuna_pendente(texto):
            raise HTTPException(status_code=422, detail="Preencha as lacunas da máscara no texto do laudo.")
        anterior = dict(alvo)
        alvo.update({"texto": texto, "versao": alvo["versao"] + 1})

        agora = agora_iso()
        responsavel = responsavel_autenticado(usuario)
        nova = await self._registrar_laudo(numero, {
            "casoEtapaId": vigente["casoEtapaId"], "registroMacroscopiaId": vigente["registroMacroscopiaId"],
            "texto": texto_do_caso(numero, retrato), "textosAmostras": retrato,
            "autor": responsavel, "registradoEm": agora, "motivoCorrecao": f"Amostra {alvo['numeroAmostra']}: {motivo}",
        })
        await self.casos.adicionar_historico(numero, _evento_historico(
            responsavel, "LAUDO_MACROSCOPICO_CORRIGIDO", "Laudo macroscópico corrigido",
            f"{rotulo}: versão {alvo['versao']} (substitui a versão {anterior['versao']}). Motivo: {motivo}",
            setor=SETOR_MACROSCOPIA, ocorrido_em=agora,
        ))
        await _auditar(
            self.session, usuario, ip, "MACROSCOPIA_LAUDO_CORRIGIDO", f"caso_ap:{numero}",
            {"laudo": vigente, "amostra": anterior}, {"laudo": nova, "amostra": alvo},
        )
        return {"vigente": nova, "versoes": await self._exigir_registros().listar_laudos(numero)}
