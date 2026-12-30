"""M15 (change evolve-macroscopy-per-sample): material, sobra em fixador e rota em cada amostra.

Visita do HC de 23/12: "a lógica da macroscopia vai ser sempre por amostra". O caso de teste
7712340:HP tem as amostras 2 e 3 (itens `numero` e `numero-F2`).
"""

from src.helpers.laudo_macroscopia_helper import material_consolidado, material_por_amostra, texto_consolidado
from tests.test_macroscopia_api import CONCLUSAO, REGISTRO, assumido, clivado
from tests.test_reception_api import token


def por_amostra(numero: str, versao: int = 0, amostra2: dict | None = None, amostra3: dict | None = None) -> dict:
    """Formulário no formato da tela nova: nada no caso, tudo nas amostras."""
    return {
        "numeroInterno": numero,
        "versao": versao,
        "descricoesAmostras": [
            {
                "codigoAmostra": numero, "texto": "Útero com colo.", "tipoMaterial": "Útero",
                "pesoGramas": 120.0, "sobraEmFixador": True, "rotaProcessamento": "HISTOTECNICO",
                **(amostra2 or {}),
            },
            {
                "codigoAmostra": f"{numero}-F2", "texto": "Fragmento milimétrico.", "tipoMaterial": "Biópsia de colo",
                "medidas": "0,2 x 0,1 cm", "sobraEmFixador": False, "rotaProcessamento": "MANUAL",
                **(amostra3 or {}),
            },
        ],
    }


def test_rascunho_guarda_o_material_de_cada_amostra(client):
    numero = assumido(client)
    resposta = client.put(REGISTRO, headers=token(client, "macroscopia"), json=por_amostra(numero))
    assert resposta.status_code == 200, resposta.text
    amostras = {item["codigoAmostra"]: item for item in resposta.json()["descricoesAmostras"]}
    assert amostras[numero]["tipoMaterial"] == "Útero" and amostras[numero]["pesoGramas"] == 120.0
    assert amostras[numero]["medidas"] is None
    assert amostras[f"{numero}-F2"]["medidas"] == "0,2 x 0,1 cm" and amostras[f"{numero}-F2"]["pesoGramas"] is None
    assert amostras[f"{numero}-F2"]["rotaProcessamento"] == "MANUAL"

    retomado = client.get(REGISTRO, headers=token(client, "residente"), params={"numero": numero}).json()["registro"]
    assert [item["tipoMaterial"] for item in retomado["descricoesAmostras"]] == ["Útero", "Biópsia de colo"]
    # As colunas do caso guardam o consolidado.
    assert retomado["tipoMaterial"] == "Útero; Biópsia de colo"
    assert retomado["sobraEmFixador"] is True
    assert retomado["rotaProcessamento"] is None and retomado["pesoGramas"] is None


def test_conclusao_lista_pendencias_por_amostra_e_aceita_medida_e_peso_vazios(client):
    numero = clivado(client)
    sem_dados = por_amostra(numero, amostra3={"tipoMaterial": None, "sobraEmFixador": None, "rotaProcessamento": None})
    resposta = client.post(CONCLUSAO, headers=token(client, "macroscopia"), json=sem_dados)
    assert resposta.status_code == 422
    detalhe = resposta.json()["detail"]
    assert "Informe o tipo de material da amostra 3" in detalhe
    assert "Informe se há sobra em fixador na amostra 3" in detalhe
    assert "Informe a rota de processamento da amostra 3" in detalhe
    assert "amostra 2" not in detalhe

    sem_medida_nem_peso = por_amostra(numero, amostra2={"pesoGramas": None}, amostra3={"medidas": None})
    concluida = client.post(CONCLUSAO, headers=token(client, "macroscopia"), json=sem_medida_nem_peso)
    assert concluida.status_code == 200, concluida.text


def test_texto_de_cada_amostra_traz_o_proprio_material(client):
    numero = clivado(client)
    concluida = client.post(
        CONCLUSAO, headers=token(client, "macroscopia"),
        json=por_amostra(numero, amostra3={"sobraEmFixador": True, "rotaProcessamento": "HISTOTECNICO"}),
    )
    assert concluida.status_code == 200, concluida.text
    amostra2, amostra3 = concluida.json()["laudos"][-1]["textosAmostras"]
    assert amostra2["texto"] == (
        "Material: Útero.\nPeso: 120 g.\nÚtero com colo.\nCassetes: A (1 fragmento).\nSobra em fixador: Sim."
    )
    assert amostra3["texto"].startswith("Material: Biópsia de colo.\nMedidas: 0,2 x 0,1 cm.\nFragmento milimétrico.")
    laudo = concluida.json()["registro"]["descricaoMacroscopica"]
    assert laudo == f"{numero}\n\nAmostra 2 ({amostra2['descricaoMaterial']}):\n{amostra2['texto']}\n\n" \
                    f"Amostra 3 ({amostra3['descricaoMaterial']}):\n{amostra3['texto']}"


def test_texto_ajustado_por_amostra_e_gravado_e_a_ausente_recebe_o_gerado(client):
    numero = clivado(client)
    corpo = {**por_amostra(numero), "textosLaudo": [{"codigoAmostra": f"{numero}-F2", "texto": "Fragmento único, 0,2 cm."}]}
    concluida = client.post(CONCLUSAO, headers=token(client, "macroscopia"), json=corpo)
    assert concluida.status_code == 200, concluida.text
    amostra2, amostra3 = concluida.json()["laudos"][-1]["textosAmostras"]
    assert amostra3["texto"] == "Fragmento único, 0,2 cm." and amostra2["texto"].startswith("Material: Útero.")
    assert {amostra2["versao"], amostra3["versao"]} == {1}


def test_lacuna_no_texto_de_uma_amostra_impede_a_conclusao(client):
    numero = clivado(client)
    corpo = {**por_amostra(numero), "textosLaudo": [{"codigoAmostra": numero, "texto": "Medindo {{tamanho}}."}]}
    resposta = client.post(CONCLUSAO, headers=token(client, "macroscopia"), json=corpo)
    assert resposta.status_code == 422 and "texto da amostra 2" in resposta.json()["detail"]
    estranha = {**por_amostra(numero), "textosLaudo": [{"codigoAmostra": "HP-9999/99", "texto": "x"}]}
    assert client.post(CONCLUSAO, headers=token(client, "macroscopia"), json=estranha).status_code == 422


def test_processamento_recebe_a_rota_de_cada_amostra(client):
    numero = clivado(client)
    assert client.post(CONCLUSAO, headers=token(client, "macroscopia"), json=por_amostra(numero)).status_code == 200
    bancada = client.get("/api/ap/processamento/bancada", headers=token(client, "processamento"), params={"numero": numero})
    assert bancada.status_code == 200, bancada.text
    macro = bancada.json()["macroscopia"]
    # Rotas diferentes: sem rota única sugerida; o técnico vê a de cada amostra.
    assert macro["rotaProcessamento"] is None
    assert [(item["numeroAmostra"], item["rotaProcessamento"]) for item in macro["rotasAmostras"]] == [
        ("2", "HISTOTECNICO"), ("3", "MANUAL"),
    ]
    detalhe = client.get(f"/api/ap/casos/{numero}", headers=token(client, "recepcionista")).json()
    registro = next(item for item in detalhe["registros"] if item["etapa"] == "MACROSCOPIA")
    rotulos = [campo["rotulo"] for campo in registro["campos"]]
    assert "Rota de processamento (amostra 2)" in rotulos and "Rota de processamento (amostra 3)" in rotulos
    assert "Sobra em fixador" not in rotulos and "Sobra em fixador (amostra 3)" in rotulos


def test_cliente_antigo_com_material_no_caso_continua_valendo_para_todas_as_amostras(client):
    numero = assumido(client)
    antigo = {
        "numeroInterno": numero, "versao": 0, "tipoMaterial": "Pele", "sobraEmFixador": False,
        "rotaProcessamento": "HISTOTECNICO", "pesoGramas": 2.0,
        "descricoesAmostras": [{"codigoAmostra": numero, "texto": "A."}, {"codigoAmostra": f"{numero}-F2", "texto": "B."}],
    }
    resposta = client.put(REGISTRO, headers=token(client, "macroscopia"), json=antigo)
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert {item["tipoMaterial"] for item in corpo["descricoesAmostras"]} == {"Pele"}
    assert corpo["tipoMaterial"] == "Pele" and corpo["rotaProcessamento"] == "HISTOTECNICO" and corpo["pesoGramas"] == 2.0


def test_registro_anterior_ao_m15_mostra_o_material_do_caso_em_cada_amostra():
    antigo = {
        "tipoMaterial": "Pele", "pesoGramas": None, "medidas": "1 cm", "sobraEmFixador": False,
        "rotaProcessamento": "MANUAL",
        "descricoesAmostras": [{"codigoAmostra": "HP-1", "numeroAmostra": "1", "texto": "A."}],
    }
    convertido = material_por_amostra(antigo)
    assert convertido["descricoesAmostras"][0] | {} == {
        "codigoAmostra": "HP-1", "numeroAmostra": "1", "texto": "A.", "tipoMaterial": "Pele", "medidas": "1 cm",
        "pesoGramas": None, "sobraEmFixador": False, "rotaProcessamento": "MANUAL",
    }
    assert "tipoMaterial" not in antigo["descricoesAmostras"][0], "não altera o registro original"


def test_consolidado_e_texto_do_laudo_com_material_igual_mantem_o_formato_anterior():
    amostras = [
        {"numeroAmostra": "1", "descricaoMaterial": "", "texto": "A.", "tipoMaterial": "Pele", "sobraEmFixador": False},
        {"numeroAmostra": "2", "descricaoMaterial": "", "texto": "B.", "tipoMaterial": "Pele", "sobraEmFixador": False},
    ]
    assert material_consolidado(amostras) == {
        "tipoMaterial": "Pele", "sobraEmFixador": False, "medidas": None, "pesoGramas": None, "rotaProcessamento": None,
    }
    assert texto_consolidado("HP-0001/26", amostras) == (
        "HP-0001/26\n\nMaterial: Pele.\nSobra em fixador: Não.\n\nAmostra 1: A.\n\nAmostra 2: B."
    )


def test_amostra_sem_material_nao_herda_o_consolidado_das_outras(client):
    """Teste no navegador (29/12): a amostra vazia exibia o tipo da outra, vindo do consolidado do caso."""
    numero = assumido(client)
    rascunho = por_amostra(numero, amostra3={"tipoMaterial": None, "sobraEmFixador": None, "rotaProcessamento": None})
    assert client.put(REGISTRO, headers=token(client, "macroscopia"), json=rascunho).status_code == 200
    retomado = client.get(REGISTRO, headers=token(client, "macroscopia"), params={"numero": numero}).json()["registro"]
    assert retomado["tipoMaterial"] == "Útero"  # o consolidado do caso continua
    amostra3 = retomado["descricoesAmostras"][1]
    assert amostra3["tipoMaterial"] is None and amostra3["sobraEmFixador"] is None and amostra3["rotaProcessamento"] is None
    assert material_por_amostra({"tipoMaterial": "Pele", "descricoesAmostras": [{"codigoAmostra": "X", "texto": ""}]})[
        "descricoesAmostras"][0]["tipoMaterial"] == "Pele"  # registro anterior ao M15 continua herdando
