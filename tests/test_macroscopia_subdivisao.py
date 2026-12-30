"""M16 (change evolve-macroscopy-per-sample): “+ subdividir” por região e volta à letra simples.

Visita do HC de 23/12: “Se eu subdivido, obrigatoriamente eu tenho que ter A1, A2. […] Se eu
tenho A1, é porque eu tenho A2.” e “o número do cassete não [é] obrigatório, porque pode ser só A”.
"""

import sqlite3

from tests.test_macroscopia_api import CASSETES, alterar, assumido, novo_cassete
from tests.test_reception_api import token

SUBDIVISAO = f"{CASSETES}/subdivisao"


def subdividir(client, numero: str, cassete: dict):
    return client.post(SUBDIVISAO, headers=token(client, "macroscopia"),
                       json={"numeroInterno": numero, "codigo": cassete["codigo"]})


def rotulos(resposta) -> list[str]:
    return [item["rotulo"] for item in resposta.json()["cassetes"]]


def remover(client, numero: str, cassete: dict):
    return client.delete(CASSETES, headers=token(client, "macroscopia"),
                         params={"numero": numero, "codigo": cassete["codigo"]})


def test_subdividir_a_gera_a1_e_a2_mantendo_codigo_e_coloracoes(client):
    numero = assumido(client)
    a = novo_cassete(client, numero, numero, quantidadeFragmentos=2, coloracoesEspeciais=["GIEMSA"]).json()["cassetes"][0]
    resposta = subdividir(client, numero, a)
    assert resposta.status_code == 200, resposta.text
    assert rotulos(resposta) == ["A1", "A2"]
    a1, a2 = resposta.json()["cassetes"]
    assert a1["codigo"] == a["codigo"] and a1["coloracoesEspeciais"] == ["GIEMSA"] and a1["quantidadeFragmentos"] == 2
    assert a2["codigo"] != a["codigo"] and a2["codigoAmostra"] == numero
    assert a2["quantidadeFragmentos"] is None and a2["coloracoesEspeciais"] == []

    # Uma auditoria só para a operação.
    banco = client.app.state.app_db.engine.url.database
    with sqlite3.connect(banco) as conexao:
        acoes = [linha[0] for linha in conexao.execute("SELECT acao FROM audit_logs ORDER BY id")]
    assert acoes.count("MACROSCOPIA_CASSETE_SUBDIVIDIDO") == 1
    assert "MACROSCOPIA_CASSETE_ALTERADO" not in acoes


def test_subdividir_de_novo_acrescenta_o_proximo_numero(client):
    numero = assumido(client)
    a = novo_cassete(client, numero, numero).json()["cassetes"][0]
    b = novo_cassete(client, numero, numero).json()["cassetes"][1]
    subdividir(client, numero, b)
    b1 = next(item for item in client.get("/api/ap/macroscopia/registro", headers=token(client, "macroscopia"),
                                          params={"numero": numero}).json()["cassetes"] if item["rotulo"] == "B1")
    resposta = subdividir(client, numero, b1)
    assert rotulos(resposta) == ["A", "B1", "B2", "B3"]
    # A próxima letra do caso continua depois de B.
    assert novo_cassete(client, numero, f"{numero}-F2").json()["cassetes"][-1]["rotulo"] == "C"
    assert a["rotulo"] == "A"


def test_remover_ate_sobrar_uma_subdivisao_volta_a_letra(client):
    numero = assumido(client)
    a = novo_cassete(client, numero, numero, quantidadeFragmentos=3).json()["cassetes"][0]
    a1, a2 = subdividir(client, numero, a).json()["cassetes"]
    resposta = remover(client, numero, a2)
    assert resposta.status_code == 200, resposta.text
    assert rotulos(resposta) == ["A"]
    unico = resposta.json()["cassetes"][0]
    assert unico["codigo"] == a["codigo"] and unico["quantidadeFragmentos"] == 3

    # Com três subdivisões, remover uma mantém os números das outras.
    a1, a2 = subdividir(client, numero, unico).json()["cassetes"]
    a3 = subdividir(client, numero, a2).json()["cassetes"][-1]
    assert rotulos(remover(client, numero, a2)) == ["A1", "A3"]
    assert a3["rotulo"] == "A3"


def test_subdivisao_exige_macroscopia_em_andamento_e_permissao(client):
    numero = assumido(client)
    a = novo_cassete(client, numero, numero).json()["cassetes"][0]
    sem_permissao = client.post(SUBDIVISAO, headers=token(client, "recepcionista"),
                                json={"numeroInterno": numero, "codigo": a["codigo"]})
    assert sem_permissao.status_code == 403
    inexistente = client.post(SUBDIVISAO, headers=token(client, "macroscopia"),
                              json={"numeroInterno": numero, "codigo": f"{numero}-C99"})
    assert inexistente.status_code == 404


def test_subdivisao_manual_pelo_rotulo_continua_valendo_para_correcao(client):
    numero = assumido(client)
    a = novo_cassete(client, numero, numero).json()["cassetes"][0]
    assert alterar(client, numero, a, rotulo="A1").status_code == 200
    item = client.get("/api/ap/macroscopia/registro", headers=token(client, "macroscopia"),
                      params={"numero": numero}).json()["cassetes"][0]
    assert item["rotulo"] == "A1"
