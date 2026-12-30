"""Texto do laudo da macroscopia e sua exibição no detalhe do caso (sem acesso a banco)."""

from typing import Any

from .clivagem_helper import resumo_clivagem_amostra, totais_clivagem


ROTULOS_ROTA = {"HISTOTECNICO": "Histotécnico", "MANUAL": "Manual"}


def rotulo_amostra(amostra: dict[str, Any]) -> str:
    """`Amostra 2 (LESÃO DE PELE – DORSO)`: número e descrição vindos do AGHU, para evitar troca."""
    descricao = (amostra.get("descricaoMaterial") or "").strip()
    return f"Amostra {amostra['numeroAmostra']}" + (f" ({descricao})" if descricao else "")


def _formatar_peso(peso: float | int) -> str:
    if isinstance(peso, float) and peso.is_integer():
        return str(int(peso))
    return str(peso)


def _formatar_bloco_material(
    *,
    tipo_material: str | None = None,
    peso_gramas: float | int | None = None,
    medidas: str | None = None,
    sobra_em_fixador: bool | None = None,
) -> str | None:
    linhas: list[str] = []
    tipo = (tipo_material or "").strip().rstrip(".")
    if tipo:
        linhas.append(f"Material: {tipo}.")

    partes_fisicas: list[str] = []
    if peso_gramas is not None and not isinstance(peso_gramas, bool):
        partes_fisicas.append(f"Peso: {_formatar_peso(peso_gramas)} g")
    med = (medidas or "").strip().rstrip(".")
    if med:
        partes_fisicas.append(f"Medidas: {med}")
    if partes_fisicas:
        linhas.append(f"{' · '.join(partes_fisicas)}.")

    if sobra_em_fixador is not None:
        linhas.append(f"Sobra em fixador: {'Sim' if sobra_em_fixador else 'Não'}.")
    return "\n".join(linhas) if linhas else None


# Dados do material registrados em cada amostra (M15, visita do HC de 23/12: "a lógica da
# macroscopia vai ser sempre por amostra"). As colunas do caso guardam só o valor consolidado.
CAMPOS_MATERIAL_AMOSTRA = ("tipoMaterial", "medidas", "pesoGramas", "sobraEmFixador", "rotaProcessamento")
_SEM_VALOR = object()


def _vazio(valor: Any) -> bool:
    return valor is None or (isinstance(valor, str) and not valor.strip())


def material_por_amostra(registro: dict[str, Any] | None) -> dict[str, Any] | None:
    """Registro com os campos do material em cada amostra, preenchendo os ausentes com os do caso.

    Registros anteriores ao M15 só têm os campos no caso: cada amostra passa a exibi-los (leitura
    tolerante). Um valor da amostra nunca é sobrescrito. Devolve cópia; `None` passa direto.
    """
    if registro is None:
        return None
    # Só o registro anterior ao M15 (amostras sem nenhum campo do material) herda o do caso: a
    # partir do M15 o campo do caso é o consolidado, e uma amostra vazia deve continuar vazia.
    legado = not any(campo in amostra for amostra in registro.get("descricoesAmostras") or [] for campo in CAMPOS_MATERIAL_AMOSTRA)
    amostras = []
    for amostra in registro.get("descricoesAmostras") or []:
        item = dict(amostra)
        for campo in CAMPOS_MATERIAL_AMOSTRA:
            if legado and _vazio(item.get(campo)) and not _vazio(registro.get(campo)):
                item[campo] = registro.get(campo)
            item.setdefault(campo, None)
        amostras.append(item)
    return {**registro, "descricoesAmostras": amostras}


def _valor_comum(amostras: list[dict[str, Any]], campo: str) -> Any:
    """O valor do campo quando todas as amostras têm o mesmo; `_SEM_VALOR` quando diferem."""
    valores = [amostra.get(campo) for amostra in amostras]
    if not valores:
        return None
    primeiro = valores[0]
    return primeiro if all(valor == primeiro for valor in valores) else _SEM_VALOR


def material_consolidado(amostras: list[dict[str, Any]]) -> dict[str, Any]:
    """Valores do material para as colunas do caso, lidas pelo Processamento, pela ficha e pelo detalhe.

    - tipo de material: os tipos distintos, na ordem das amostras, separados por "; ";
    - medidas, peso e rota: o valor comum a todas as amostras, ou `None` se diferem;
    - sobra em fixador: `True` se alguma amostra tem sobra; `False` se nenhuma; `None` se falta informar.
    """
    tipos: list[str] = []
    for amostra in amostras:
        tipo = (amostra.get("tipoMaterial") or "").strip()
        if tipo and tipo not in tipos:
            tipos.append(tipo)
    sobras = [amostra.get("sobraEmFixador") for amostra in amostras]
    if any(valor is True for valor in sobras):
        sobra: bool | None = True
    elif sobras and all(valor is False for valor in sobras):
        sobra = False
    else:
        sobra = None
    consolidado: dict[str, Any] = {"tipoMaterial": "; ".join(tipos)[:120] or None, "sobraEmFixador": sobra}
    for campo in ("medidas", "pesoGramas", "rotaProcessamento"):
        valor = _valor_comum(amostras, campo)
        consolidado[campo] = None if valor is _SEM_VALOR else valor
    return consolidado


def texto_consolidado(
    numero_interno: str,
    descricoes: list[dict[str, Any]],
    nomes_coloracoes: dict[str, str] | None = None,
    *,
    tipo_material: str | None = None,
    peso_gramas: float | int | None = None,
    medidas: str | None = None,
    sobra_em_fixador: bool | None = None,
    material: dict[str, Any] | None = None,
) -> str:
    """Número interno no topo, resumo do material e um parágrafo por amostra.

    O material vem de cada amostra (M15). O campo com o mesmo valor em todas as amostras vai para
    o resumo do topo, como antes; o que difere entre elas vai para o parágrafo de cada amostra.
    Os argumentos do caso (`tipo_material`… ou `material`) completam amostras sem o campo.
    """
    caso: dict[str, Any] = dict(material or {})
    for campo, valor in (
        ("tipoMaterial", tipo_material), ("pesoGramas", peso_gramas),
        ("medidas", medidas), ("sobraEmFixador", sobra_em_fixador),
    ):
        if valor is not None:
            caso[campo] = valor
    amostras = (material_por_amostra({**caso, "descricoesAmostras": descricoes}) or {})["descricoesAmostras"]
    campos_texto = ("tipoMaterial", "pesoGramas", "medidas", "sobraEmFixador")
    comuns = {campo: _valor_comum(amostras, campo) for campo in campos_texto}

    def bloco(fonte: dict[str, Any], campos: list[str]) -> str | None:
        return _formatar_bloco_material(
            tipo_material=fonte.get("tipoMaterial") if "tipoMaterial" in campos else None,
            peso_gramas=fonte.get("pesoGramas") if "pesoGramas" in campos else None,
            medidas=fonte.get("medidas") if "medidas" in campos else None,
            sobra_em_fixador=fonte.get("sobraEmFixador") if "sobraEmFixador" in campos else None,
        )

    no_topo = [campo for campo in campos_texto if comuns[campo] is not _SEM_VALOR]
    por_amostra = [campo for campo in campos_texto if comuns[campo] is _SEM_VALOR]
    bloco_material = bloco({campo: comuns[campo] for campo in no_topo}, no_topo) if amostras else None
    paragrafos = []
    for item in amostras:
        paragrafo = f"{rotulo_amostra(item)}: {(item.get('texto') or '').strip()}"
        if por_amostra and (proprio := bloco(item, por_amostra)):
            paragrafo += f"\n{proprio}"
        if clivagem := resumo_clivagem_amostra(item, nomes_coloracoes):
            paragrafo += f"\n{clivagem}"
        paragrafos.append(paragrafo)
    blocos = [numero_interno]
    if bloco_material:
        blocos.append(bloco_material)
    blocos.extend(paragrafos)
    return "\n\n".join(blocos)


def _sim_nao(valor: bool | None) -> str:
    return "Não informado" if valor is None else ("Sim" if valor else "Não")


def registro_etapa(
    registro: dict[str, Any],
    texto_laudo: str | None = None,
    nomes_coloracoes: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Converte um registro concluído no formato `RegistroEtapa` já exibido pelo detalhe do caso.

    Quando `texto_efetivo` está preenchido, mantém em `campos` apenas os metadados estruturados,
    evitando repetir descrições e clivagem por amostra que já constam no laudo macroscópico.
    """
    texto_efetivo = texto_laudo if texto_laudo is not None else registro.get("descricaoMacroscopica")
    amostras = (material_por_amostra(registro) or {}).get("descricoesAmostras", [])
    campos: list[dict[str, Any]] = []
    # M15: o campo igual em todas as amostras aparece uma vez; o que difere, por amostra.
    formatos = (
        ("tipoMaterial", "Tipo de material", lambda valor: valor or "Não informado", True),
        ("medidas", "Medidas", lambda valor: valor, False),
        ("pesoGramas", "Peso", lambda valor: f"{valor:g} g", False),
        ("sobraEmFixador", "Sobra em fixador", _sim_nao, True),
        ("rotaProcessamento", "Rota de processamento", lambda valor: ROTULOS_ROTA.get(valor or "", "Não informada"), True),
    )
    for campo, rotulo, formatar, sempre in formatos:
        comum = _valor_comum(amostras, campo) if amostras else registro.get(campo)
        if comum is _SEM_VALOR:
            for item in amostras:
                valor = item.get(campo)
                if sempre or not _vazio(valor):
                    campos.append({"rotulo": f"{rotulo} (amostra {item['numeroAmostra']})", "valor": formatar(valor)})
        elif sempre or not _vazio(comum):
            campos.append({"rotulo": rotulo, "valor": formatar(comum)})
    cassetes = [cassete for item in amostras for cassete in item.get("cassetes") or []]
    if cassetes:
        campos.append({"rotulo": "Clivagem", "valor": totais_clivagem(cassetes)})
    if not (texto_efetivo or "").strip():
        for item in amostras:
            campos.append({"rotulo": rotulo_amostra(item), "valor": (item.get("texto") or "").strip()})
            if clivagem := resumo_clivagem_amostra(item, nomes_coloracoes):
                campos.append({"rotulo": f"Clivagem da amostra {item['numeroAmostra']}", "valor": clivagem})
    return {
        "etapa": "MACROSCOPIA",
        "titulo": "Descrição macroscópica",
        "campos": campos,
        "texto": texto_efetivo,
        "responsavel": registro.get("responsavel"),
        "registradoEm": registro.get("registradoEm"),
        "registroMacroscopiaId": registro["id"],
    }


_ROTAS_LEGADAS = {rotulo.lower(): codigo for codigo, rotulo in ROTULOS_ROTA.items()}


def registro_legado(numero_interno: str, registro: dict[str, Any], amostras: list[dict[str, Any]]) -> dict[str, Any]:
    """Registro concluído a partir do `RegistroEtapa` de macroscopia da carga de demonstração.

    Os casos da demonstração anteriores ao M4 guardam a macro só no payload do caso; sem o
    registro, a revisão da peça e a bancada do Processamento não reconhecem a macro concluída.
    O texto original vai para a primeira amostra e para o laudo, com o número interno no topo,
    sem reescrever o conteúdo. `amostras` traz código, número e descrição AGHU de cada amostra.
    """
    campos = {item.get("rotulo"): str(item.get("valor") or "").strip() for item in registro.get("campos") or []}
    texto = (registro.get("texto") or "").strip()
    sobra = campos.get("Sobra em fixador", "").lower()
    return {
        "situacao": "CONCLUIDO",
        "tipoMaterial": campos.get("Tipo de material") or None,
        "descricoesAmostras": [
            {**amostra, "texto": texto if indice == 0 else "", "justificativaSemCassete": None, "mascaraTextoId": None}
            for indice, amostra in enumerate(amostras)
        ],
        "descricaoMacroscopica": f"{numero_interno}\n\n{texto}" if texto else numero_interno,
        "sobraEmFixador": True if sobra == "sim" else False if sobra in ("não", "nao") else None,
        "rotaProcessamento": _ROTAS_LEGADAS.get(campos.get("Rota de processamento", "").lower()),
        "responsavel": registro.get("responsavel") or {"login": "", "nome": "Não informado"},
        "registradoEm": registro.get("registradoEm"),
    }


# --- Texto do laudo por amostra (M17) ----------------------------------------------------
# Visita de 23/12: "o laudo é por amostra"; no AGHU há um campo de laudo por amostra, e o
# macroscopista só copia e cola. O texto do caso junta as amostras para quem lê o caso inteiro.


def texto_amostra(item: dict[str, Any], nomes_coloracoes: dict[str, str] | None = None) -> str:
    """Texto do campo da amostra no AGHU, na ordem da bancada: material, descrição, clivagem e sobra.

    Sem número interno nem rótulo da amostra: o macroscopista cola no campo daquela amostra.
    """
    linhas: list[str] = []
    tipo = (item.get("tipoMaterial") or "").strip().rstrip(".")
    if tipo:
        linhas.append(f"Material: {tipo}.")
    fisicas = []
    medidas = (item.get("medidas") or "").strip().rstrip(".")
    if medidas:
        fisicas.append(f"Medidas: {medidas}")
    if item.get("pesoGramas") is not None:
        fisicas.append(f"Peso: {_formatar_peso(item['pesoGramas'])} g")
    if fisicas:
        linhas.append(" · ".join(fisicas) + ".")
    descricao = (item.get("texto") or "").strip()
    if descricao:
        linhas.append(descricao)
    if clivagem := resumo_clivagem_amostra(item, nomes_coloracoes):
        linhas.append(clivagem)
    if item.get("sobraEmFixador") is not None:
        linhas.append(f"Sobra em fixador: {'Sim' if item['sobraEmFixador'] else 'Não'}.")
    return "\n".join(linhas)


def texto_do_caso(numero_interno: str, textos: list[dict[str, Any]]) -> str:
    """Número interno no topo e, por amostra (ordem do AGHU), o rótulo e o texto vigente."""
    blocos = [numero_interno]
    for item in sorted(textos, key=_ordem_amostra):
        blocos.append(f"{rotulo_amostra(item)}:\n{(item.get('texto') or '').strip()}")
    return "\n\n".join(blocos)


def _ordem_amostra(item: dict[str, Any]) -> tuple[int, str]:
    numero = str(item.get("numeroAmostra") or "")
    return (int(numero), "") if numero.isdigit() else (10**6, numero)


def retrato_textos(descricoes: list[dict[str, Any]], textos: dict[str, str]) -> list[dict[str, Any]]:
    """Retrato da versão 1: um texto por amostra, cada um na versão 1."""
    return [
        {
            "codigoAmostra": item["codigoAmostra"],
            "numeroAmostra": item.get("numeroAmostra"),
            "descricaoMaterial": item.get("descricaoMaterial") or "",
            "texto": textos[item["codigoAmostra"]],
            "versao": 1,
        }
        for item in sorted(descricoes, key=_ordem_amostra)
    ]
