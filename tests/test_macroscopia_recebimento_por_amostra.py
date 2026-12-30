"""M18 (change add-macroscopy-partial-receipt): recebimento das amostras uma a uma na Macroscopia.

Visita do HC de 23/12: "o recebimento vai ter que ser por amostra"; a pistola lê os 7 dígitos
da solicitação e a pessoa marca as amostras que ficam com ela. O caso de teste 7712340:HP tem
as amostras 2 (item `numero`) e 3 (item `numero-F2`).
"""

from tests.test_macroscopia_api import CASSETES, CHEGADA, CONCLUSAO, FILA, REGISTRO, eventos, receber_hp
from tests.test_reception_api import token


RECEBIMENTO = "/api/ap/macroscopia/recebimento"


def amostra(codigo: str, texto: str, tipo: str = "Pele") -> dict:
    return {
        "codigoAmostra": codigo, "texto": texto, "tipoMaterial": tipo,
        "sobraEmFixador": False, "rotaProcessamento": "HISTOTECNICO",
    }


def formulario(numero: str, versao: int, *itens: dict) -> dict:
    return {"numeroInterno": numero, "versao": versao, "descricoesAmostras": list(itens)}


def receber(client, usuario: str, codigo: str, amostras: list[str] | None):
    return client.post(RECEBIMENTO, headers=token(client, usuario), json={"codigo": codigo, "amostras": amostras})


def dividido(client) -> str:
    """Amostra 2 com o técnico (`macroscopia`) e amostra 3 com a residente."""
    numero = receber_hp(client, "7712340:HP")
    assert receber(client, "macroscopia", "7712340", [numero]).status_code == 200
    assert receber(client, "residente", "7712340", [f"{numero}-F2"]).status_code == 200
    return numero


def cassete(client, usuario: str, numero: str, codigo_amostra: str):
    return client.post(CASSETES, headers=token(client, usuario), json={
        "numeroInterno": numero, "codigoAmostra": codigo_amostra, "quantidadeFragmentos": 1,
    })


def item_da_fila(client, numero: str, **params) -> dict | None:
    fila = client.get(FILA, headers=token(client, "macroscopia"), params=params).json()
    return next((item for item in fila if item["numeroInterno"] == numero), None)


def test_leitura_lista_as_amostras_e_marca_a_da_etiqueta(client):
    numero = receber_hp(client, "7712340:HP")
    solicitacao = client.get(RECEBIMENTO, headers=token(client, "macroscopia"), params={"codigo": "7712340"}).json()
    assert solicitacao["numeroInterno"] == numero and solicitacao["modo"] == "NAO_RECEBIDO"
    assert [item["numeroAmostra"] for item in solicitacao["amostras"]] == ["2", "3"]
    assert solicitacao["amostraLida"] is None  # 7 dígitos: só a solicitação

    etiqueta = client.get(RECEBIMENTO, headers=token(client, "macroscopia"), params={"codigo": "7712340003"}).json()
    assert etiqueta["amostraLida"] == f"{numero}-F2"  # 10 dígitos: os 3 últimos são a amostra
    # O número interno é também o código da 1ª amostra, mas lido indica o caso.
    caso = client.get(RECEBIMENTO, headers=token(client, "macroscopia"), params={"codigo": numero}).json()
    assert caso["amostraLida"] is None
    item = client.get(RECEBIMENTO, headers=token(client, "macroscopia"), params={"codigo": f"{numero}-F2"}).json()
    assert item["amostraLida"] == f"{numero}-F2"


def test_recebimento_parcial_mostra_quem_recebeu_e_barra_a_mesma_amostra(client):
    numero = receber_hp(client, "7712340:HP")
    recebido = receber(client, "macroscopia", "7712340", [numero])
    assert recebido.status_code == 200, recebido.text
    assert recebido.json()["registrada"] is True and recebido.json()["recebidas"] == 1

    fila = item_da_fila(client, numero)
    assert fila["situacao"] == "EM_ANDAMENTO" and fila["recebimentoPorAmostra"] is True
    assert (fila["amostrasRecebidas"], fila["quantidadeAmostras"]) == (1, 2)
    assert item_da_fila(client, numero, comNaoRecebidas=True) is not None

    visto = client.get(RECEBIMENTO, headers=token(client, "residente"), params={"codigo": "7712340"}).json()
    amostra2, amostra3 = visto["amostras"]
    assert amostra2["recebidaPor"]["login"] == "macroscopia" and amostra2["minha"] is False
    assert amostra3["recebidaPor"] is None

    repetida = receber(client, "residente", "7712340", [numero])
    assert repetida.status_code == 409 and "já foi recebida por" in repetida.json()["detail"]
    assert receber(client, "residente", "7712340", None).status_code == 200  # "receber as restantes"
    assert item_da_fila(client, numero, comNaoRecebidas=True) is None

    caso = client.get(f"/api/ap/casos/{numero}", headers=token(client, "macroscopia")).json()
    assert len(eventos(caso, "ETAPA_RECEBIDA")) == 1 and len(eventos(caso, "AMOSTRAS_RECEBIDAS")) == 1


def test_receber_todas_de_uma_vez_e_a_chegada_de_antes(client):
    numero = receber_hp(client, "7712340:HP")
    recebido = receber(client, "macroscopia", "7712340", [numero, f"{numero}-F2"])
    assert recebido.status_code == 200 and recebido.json()["modo"] == "INTEIRO"
    # Sem divisão, qualquer perfil autorizado retoma o registro, como antes do M18.
    salvo = client.put(REGISTRO, headers=token(client, "residente"), json=formulario(numero, 0, amostra(numero, "Pele.")))
    assert salvo.status_code == 200, salvo.text
    outro = receber(client, "residente", "7712340", [f"{numero}-F2"])
    assert outro.status_code == 409 and "recebido inteiro" in outro.json()["detail"]


def test_cada_pessoa_so_altera_as_proprias_amostras(client):
    numero = dividido(client)
    proprio = client.put(REGISTRO, headers=token(client, "residente"), json=formulario(
        numero, 0, amostra(f"{numero}-F2", "Dois fragmentos.", "Biópsia"),
    ))
    assert proprio.status_code == 200, proprio.text

    alheio = client.put(REGISTRO, headers=token(client, "residente"), json=formulario(
        numero, proprio.json()["versao"], amostra(numero, "Texto da residente na amostra do técnico."),
    ))
    assert alheio.status_code == 403 and "recebida por" in alheio.json()["detail"]

    # O técnico grava sobre a versão que leu antes; a amostra da residente fica como ela deixou.
    tecnico = client.put(REGISTRO, headers=token(client, "macroscopia"), json=formulario(
        numero, 0, amostra(numero, "Fragmento elipsoide."), {"codigoAmostra": f"{numero}-F2", "texto": ""},
    ))
    assert tecnico.status_code == 403  # mandou a amostra 3 diferente da gravada
    tecnico = client.put(REGISTRO, headers=token(client, "macroscopia"), json=formulario(
        numero, 0, amostra(numero, "Fragmento elipsoide."),
    ))
    assert tecnico.status_code == 200, tecnico.text
    textos = {item["codigoAmostra"]: item["texto"] for item in tecnico.json()["descricoesAmostras"]}
    assert textos == {numero: "Fragmento elipsoide.", f"{numero}-F2": "Dois fragmentos."}

    bancada = client.get(REGISTRO, headers=token(client, "residente"), params={"numero": numero}).json()
    assert bancada["amostrasEditaveis"] == [f"{numero}-F2"]
    assert bancada["recebimento"]["modo"] == "POR_AMOSTRA"


def test_cassetes_so_nas_proprias_amostras(client):
    numero = dividido(client)
    assert cassete(client, "residente", numero, numero).status_code == 403
    criado = cassete(client, "macroscopia", numero, numero)
    assert criado.status_code == 200, criado.text
    codigo = criado.json()["cassetes"][0]["codigo"]
    removido = client.delete(CASSETES, headers=token(client, "residente"), params={"numero": numero, "codigo": codigo})
    assert removido.status_code == 403
    atalho = client.post(f"{CASSETES}/por-amostra", headers=token(client, "residente"), json={"numeroInterno": numero})
    assert atalho.status_code == 200 and atalho.json()["criados"] == 1
    donos = {item["codigoAmostra"] for item in atalho.json()["cassetes"]}
    assert donos == {numero, f"{numero}-F2"}


def test_amostra_nao_recebida_nao_e_registrada(client):
    numero = receber_hp(client, "7712340:HP")
    assert receber(client, "macroscopia", "7712340", [numero]).status_code == 200
    resposta = client.put(REGISTRO, headers=token(client, "macroscopia"), json=formulario(
        numero, 0, amostra(f"{numero}-F2", "Sem receber."),
    ))
    assert resposta.status_code == 409 and "ainda não foi recebida" in resposta.json()["detail"]


def test_cada_pessoa_conclui_as_suas_e_a_ultima_encaminha_o_caso(client):
    numero = dividido(client)
    assert cassete(client, "macroscopia", numero, numero).status_code == 200
    assert cassete(client, "residente", numero, f"{numero}-F2").status_code == 200

    parcial = client.post(CONCLUSAO, headers=token(client, "macroscopia"), json={
        **formulario(numero, 0, amostra(numero, "Fragmento elipsoide.")),
        "textosLaudo": [{"codigoAmostra": numero, "texto": "Texto ajustado pelo técnico."}],
    })
    assert parcial.status_code == 200, parcial.text
    assert parcial.json()["caso"]["etapaAtual"] == "MACROSCOPIA"
    assert parcial.json()["registro"]["situacao"] == "RASCUNHO"
    assert parcial.json()["recebimento"]["concluidas"] == 1 and parcial.json()["amostrasEditaveis"] == []
    depois = client.put(REGISTRO, headers=token(client, "macroscopia"), json=formulario(
        numero, parcial.json()["registro"]["versao"], amostra(numero, "Mudança depois de concluir."),
    ))
    assert depois.status_code == 409 and "já foi concluída" in depois.json()["detail"]
    sem_mudanca = client.put(REGISTRO, headers=token(client, "macroscopia"), json=formulario(numero, 0))
    assert sem_mudanca.status_code == 409 and "não tem amostras sob a responsabilidade do usuário atual" in sem_mudanca.json()["detail"]
    sem_amostras = client.post(CONCLUSAO, headers=token(client, "macroscopia"), json=formulario(numero, 0))
    assert sem_amostras.status_code == 409

    # A residente esquece a rota: só as pendências dela aparecem.
    incompleto = amostra(f"{numero}-F2", "Dois fragmentos.", "Biópsia") | {"rotaProcessamento": None}
    pendente = client.post(CONCLUSAO, headers=token(client, "residente"), json=formulario(numero, 0, incompleto))
    assert pendente.status_code == 422
    assert "amostra 3" in pendente.json()["detail"] and "amostra 2" not in pendente.json()["detail"]

    final = client.post(CONCLUSAO, headers=token(client, "residente"), json=formulario(
        numero, 0, amostra(f"{numero}-F2", "Dois fragmentos.", "Biópsia"),
    ))
    assert final.status_code == 200, final.text
    assert final.json()["caso"]["etapaAtual"] == "PROCESSAMENTO"
    assert final.json()["registro"]["situacao"] == "CONCLUIDO"
    amostra2, amostra3 = final.json()["laudos"][-1]["textosAmostras"]
    assert amostra2["texto"] == "Texto ajustado pelo técnico."
    assert amostra3["texto"].startswith("Material: Biópsia.\nDois fragmentos.")
    assert all("textoLaudo" not in item for item in final.json()["registro"]["descricoesAmostras"])
    assert [len(item["cassetes"]) for item in final.json()["registro"]["descricoesAmostras"]] == [1, 1]

    caso = client.get(f"/api/ap/casos/{numero}", headers=token(client, "macroscopia")).json()
    assert len(eventos(caso, "MACROSCOPIA_AMOSTRAS_CONCLUIDAS")) == 1
    assert len(eventos(caso, "MACROSCOPIA_CONCLUIDA")) == 1


def test_chegada_antiga_continua_assumindo_o_caso_inteiro(client):
    numero = receber_hp(client, "7712340:HP")
    assert client.post(CHEGADA, headers=token(client, "macroscopia"), json={"codigo": numero}).status_code == 200
    fila = item_da_fila(client, numero)
    assert fila["recebimentoPorAmostra"] is False and fila["amostrasRecebidas"] == 2
    bancada = client.get(REGISTRO, headers=token(client, "residente"), params={"numero": numero}).json()
    assert bancada["recebimento"]["modo"] == "INTEIRO"
    assert bancada["amostrasEditaveis"] == [numero, f"{numero}-F2"]
