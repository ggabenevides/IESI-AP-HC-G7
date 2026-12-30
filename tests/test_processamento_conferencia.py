"""PT-0013: conferência e recebimento dos cassetes na bancada do Processamento."""

import json
import sqlite3

from tests.test_processamento_api import (
    BANCADA, CHEGADA, CONCLUIR, CONFERENCIAS, LAMINAS, SUGERIDAS, assumido, bancada, rotulos,
)
from tests.test_reception_api import token

FALTA = f"{CONFERENCIAS}/falta"
NC = "/api/ap/processamento/nao-conformidades"


def _auditoria(client, acao: str) -> list[dict]:
    banco = client.app.state.app_db.engine.url.database
    with sqlite3.connect(banco) as conexao:
        linhas = conexao.execute(
            "SELECT recurso, dados_novos FROM audit_logs WHERE acao = ? ORDER BY id", (acao,)
        ).fetchall()
    return [{"recurso": recurso, "dadosNovos": json.loads(novos) if novos else None} for recurso, novos in linhas]


def _por_rotulo(dados: dict) -> dict[str, dict]:
    return {item["rotulo"]: item for item in dados["cassetes"]}


def test_bancada_assumida_comeca_sem_conferencia_e_bloqueia_laminas(client):
    numero = assumido(client, conferir=False)
    cabecalho = token(client, "processamento")
    cassetes = _por_rotulo(bancada(client, numero))
    assert all(item["conferencia"] is None and item["falta"] is None for item in cassetes.values())

    sugeridas = client.post(SUGERIDAS, headers=cabecalho, json={"numeroInterno": numero})
    assert sugeridas.status_code == 422 and "Confira os cassetes" in sugeridas.json()["detail"]
    avulsa = client.post(LAMINAS, headers=cabecalho, json={
        "numeroInterno": numero, "codigoCassete": cassetes["A"]["codigo"], "coloracao": "HE"})
    assert avulsa.status_code == 422 and "Confira o cassete A" in avulsa.json()["detail"]
    concluir = client.post(CONCLUIR, headers=cabecalho, json={"numeroInterno": numero})
    assert concluir.status_code == 422 and "Confira o cassete A" in concluir.json()["detail"]


def test_conferencia_por_leitura_gera_laminas_so_do_cassete_conferido(client):
    numero = assumido(client, conferir=False)
    cabecalho = token(client, "processamento")
    cassetes = _por_rotulo(bancada(client, numero))

    lida = client.post(CONFERENCIAS, headers=cabecalho, json={
        "numeroInterno": numero, "leitura": cassetes["B"]["codigo"].lower()})
    assert lida.status_code == 200, lida.text
    corpo = lida.json()
    assert corpo["conferidosAgora"] == ["B"]
    b = _por_rotulo(corpo)["B"]
    assert b["conferencia"]["conferidoPor"]["login"] == "processamento" and b["conferencia"]["implicita"] is False
    assert _por_rotulo(corpo)["A"]["conferencia"] is None

    sugeridas = client.post(SUGERIDAS, headers=cabecalho, json={"numeroInterno": numero}).json()
    assert rotulos(sugeridas["laminas"]) == [("B.1", "HE"), ("B.2", "GIEMSA")]
    assert sugeridas["criadas"] == 2 and sugeridas["pendentesConferencia"] == 1

    # Ler de novo o mesmo cassete não duplica nada; código de outro caso responde 422.
    repetida = client.post(CONFERENCIAS, headers=cabecalho, json={"numeroInterno": numero, "leitura": cassetes["B"]["codigo"]})
    assert repetida.status_code == 200 and repetida.json()["conferidosAgora"] == []
    alheio = client.post(CONFERENCIAS, headers=cabecalho, json={"numeroInterno": numero, "leitura": "HP-9999/26-C1"})
    assert alheio.status_code == 422 and "não é de um cassete deste caso" in alheio.json()["detail"]
    lista = client.post(CONFERENCIAS, headers=cabecalho, json={"numeroInterno": numero, "codigos": ["HP-9999/26-C1"]})
    assert lista.status_code == 422

    todos = client.post(CONFERENCIAS, headers=cabecalho, json={"numeroInterno": numero}).json()
    assert todos["conferidosAgora"] == ["A"]
    logs = _auditoria(client, "PROCESSAMENTO_CASSETES_CONFERIDOS")
    assert [len(item["dadosNovos"]["cassetes"]) for item in logs] == [1, 1]
    assert client.post(SUGERIDAS, headers=cabecalho, json={"numeroInterno": numero}).json()["criadas"] == 1
    assert client.post(CONCLUIR, headers=cabecalho, json={"numeroInterno": numero}).status_code == 200


def test_ler_o_codigo_do_cassete_na_chegada_assume_e_confere(client):
    from tests.test_processamento_api import no_processamento

    numero = no_processamento(client)
    cabecalho = token(client, "processamento")
    cassetes = _por_rotulo(bancada(client, numero))
    chegada = client.post(CHEGADA, headers=cabecalho, json={"codigo": cassetes["A"]["codigo"]})
    assert chegada.status_code == 200, chegada.text
    assert chegada.json()["registrada"] is True and chegada.json()["cassetesConferidos"] == ["A"]
    situacao = _por_rotulo(bancada(client, numero))
    assert situacao["A"]["conferencia"] is not None and situacao["B"]["conferencia"] is None

    # Caso já assumido: ler o cassete B pela chegada também o confere.
    segunda = client.post(CHEGADA, headers=cabecalho, json={"codigo": cassetes["B"]["codigo"]})
    assert segunda.json()["registrada"] is False and segunda.json()["cassetesConferidos"] == ["B"]


def test_falta_avisa_a_macroscopia_sem_rejeitar_e_recebimento_posterior(client):
    numero = assumido(client, conferir=False)
    cabecalho = token(client, "processamento")
    cassetes = _por_rotulo(bancada(client, numero))
    codigo_b = cassetes["B"]["codigo"]

    vazio = client.post(FALTA, headers=cabecalho, json={"numeroInterno": numero, "codigoCassete": ""})
    assert vazio.status_code == 400
    aviso = client.post(FALTA, headers=cabecalho, json={
        "numeroInterno": numero, "codigoCassete": codigo_b, "observacao": "  Não veio no rack.  "})
    assert aviso.status_code == 200, aviso.text
    b = _por_rotulo(aviso.json())["B"]
    assert b["falta"]["observacao"] == "Não veio no rack." and b["falta"]["avisadoPor"]["login"] == "processamento"
    assert aviso.json()["caso"]["status"] == "EM_PROCESSAMENTO" and aviso.json()["editavel"] is True
    repetido = client.post(FALTA, headers=cabecalho, json={"numeroInterno": numero, "codigoCassete": codigo_b})
    assert repetido.status_code == 409

    caso = client.get(f"/api/ap/casos/{numero}", headers=cabecalho).json()
    [evento] = [item for item in caso["historico"] if item["evento"] == "CASSETE_FALTANTE"]
    assert evento["setor"] == "Processamento" and "Macroscopia avisada" in evento["descricao"]
    assert _auditoria(client, "PROCESSAMENTO_CASSETE_FALTANTE")[0]["recurso"] == f"item_material:{codigo_b}"

    # A conclusão continua barrada até o cassete chegar; ao chegar, a falta fica registrada.
    client.post(CONFERENCIAS, headers=cabecalho, json={"numeroInterno": numero, "codigos": [cassetes["A"]["codigo"]]})
    client.post(SUGERIDAS, headers=cabecalho, json={"numeroInterno": numero})
    barrada = client.post(CONCLUIR, headers=cabecalho, json={"numeroInterno": numero})
    assert barrada.status_code == 422 and "Confira o cassete B" in barrada.json()["detail"]

    chegou = client.post(CONFERENCIAS, headers=cabecalho, json={"numeroInterno": numero, "leitura": codigo_b}).json()
    assert _por_rotulo(chegou)["B"]["conferencia"] and _por_rotulo(chegou)["B"]["falta"]
    caso = client.get(f"/api/ap/casos/{numero}", headers=cabecalho).json()
    assert any(item["evento"] == "CASSETE_RECEBIDO_APOS_FALTA" for item in caso["historico"])
    conferido = client.post(FALTA, headers=cabecalho, json={"numeroInterno": numero, "codigoCassete": codigo_b})
    assert conferido.status_code == 409 and "já foi conferido" in conferido.json()["detail"]
    client.post(SUGERIDAS, headers=cabecalho, json={"numeroInterno": numero})
    assert client.post(CONCLUIR, headers=cabecalho, json={"numeroInterno": numero}).status_code == 200


def test_desfazer_conferencia_so_sem_lamina(client):
    numero = assumido(client)
    cabecalho = token(client, "processamento")
    cassetes = _por_rotulo(bancada(client, numero))
    desfeita = client.delete(CONFERENCIAS, headers=cabecalho, params={"numero": numero, "codigo": cassetes["A"]["codigo"]})
    assert desfeita.status_code == 200 and _por_rotulo(desfeita.json())["A"]["conferencia"] is None
    de_novo = client.delete(CONFERENCIAS, headers=cabecalho, params={"numero": numero, "codigo": cassetes["A"]["codigo"]})
    assert de_novo.status_code == 409
    inexistente = client.delete(CONFERENCIAS, headers=cabecalho, params={"numero": numero, "codigo": "HP-9999/26-C9"})
    assert inexistente.status_code == 404

    client.post(SUGERIDAS, headers=cabecalho, json={"numeroInterno": numero})
    com_lamina = client.delete(CONFERENCIAS, headers=cabecalho, params={"numero": numero, "codigo": cassetes["B"]["codigo"]})
    assert com_lamina.status_code == 409 and "já tem lâmina" in com_lamina.json()["detail"]


def test_conferencia_exige_permissao_e_caso_assumido(client):
    from tests.test_processamento_api import no_processamento

    numero = no_processamento(client)
    corpo = {"numeroInterno": numero}
    assert client.post(CONFERENCIAS, headers=token(client, "macroscopia"), json=corpo).status_code == 403
    assert client.post(FALTA, headers=token(client, "recepcionista"), json={**corpo, "codigoCassete": "x"}).status_code == 403
    nao_assumido = client.post(CONFERENCIAS, headers=token(client, "processamento"), json=corpo)
    assert nao_assumido.status_code == 409 and "Assuma o caso" in nao_assumido.json()["detail"]


def test_retorno_a_macroscopia_zera_a_conferencia_da_passagem(client):
    numero = assumido(client)
    cabecalho = token(client, "processamento")
    assert all(item["conferencia"] for item in bancada(client, numero)["cassetes"])
    retorno = client.post(NC, headers=cabecalho, json={
        "numeroInterno": numero, "motivo": "DIVERGENCIA_CASSETES",
        "justificativa": "Clivagem diverge da descrição.", "desfecho": "RETORNO_MACROSCOPIA"})
    assert retorno.status_code == 200, retorno.text
    dados = client.get(BANCADA, headers=cabecalho, params={"numero": numero}).json()
    assert all(item["conferencia"] is None for item in dados["cassetes"])


def test_lamina_legada_da_demo_conta_como_conferencia_implicita(demo_client):
    """Casos com lâmina gerada antes do PT-0013 não exigem nova conferência."""
    cabecalho = token(demo_client, "processamento")
    fila = demo_client.get("/api/ap/processamento/fila", headers=cabecalho).json()
    for item in fila:
        dados = demo_client.get(BANCADA, headers=cabecalho, params={"numero": item["numeroInterno"]}).json()
        com_lamina = {lamina["codigoCassete"] for lamina in dados["laminas"]}
        for cassete in dados["cassetes"]:
            if cassete["codigo"] in com_lamina and dados["ocorrencia"]:
                assert cassete["conferencia"] and cassete["conferencia"]["implicita"] is True
