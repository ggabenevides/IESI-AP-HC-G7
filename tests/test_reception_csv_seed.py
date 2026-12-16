"""Carga da Recepção a partir do CSV do AGHU (`AP_REQUEST_FIXTURE=csv`).

Usa APENAS o CSV fictício de `tests/fixtures/solicitacoes_teste.csv`.
"""

import os
import sqlite3
from datetime import date

import pytest
from fastapi.testclient import TestClient

from src.config import Settings
from src.main import app
from src.providers.fixtures.reception_requests import carregar_estado_demo, solicitacoes_ficticias

FIXTURE_CSV = os.path.join(os.path.dirname(__file__), "fixtures", "solicitacoes_teste.csv")

GRUPOS_DO_CSV = {
    "900001:HP",
    "900001:IHQ",
    "900002:CG",
    "900003:CO",
    "900004:CCV",
    "900006:HP",
    "900007:CCV",
}


@pytest.fixture
def iniciar(tmp_path, monkeypatch):
    """Devolve uma função que sobe a aplicação com a carga CSV num APP_DB temporário."""
    db_path = tmp_path / "app.db"
    dsn = f"sqlite+aiosqlite:///{db_path.as_posix()}"
    monkeypatch.setenv("APP_DB_URL", dsn)
    monkeypatch.setenv("SQLITE_DSN", dsn)
    monkeypatch.setattr("src.config.settings.AP_REQUEST_FIXTURE", "csv")
    monkeypatch.setattr("src.config.settings.SOLICITACAO_CSV_PATH", FIXTURE_CSV)
    monkeypatch.setattr("src.config.settings.AP_CSV_SEED_LIMITE", 200)
    monkeypatch.setattr("src.config.settings.AP_CSV_SEED_DATA_INICIO", None)

    def _iniciar(**ajustes):
        for nome, valor in ajustes.items():
            monkeypatch.setattr(f"src.config.settings.{nome}", valor)
        return TestClient(app)

    _iniciar.db_path = db_path
    return _iniciar


def solicitacoes_no_banco(db_path) -> dict[str, str]:
    """Lê `id → situacao_recepcao` diretamente do APP_DB."""
    with sqlite3.connect(db_path) as conn:
        return dict(conn.execute("SELECT id, situacao_recepcao FROM ap_solicitacoes"))


def token(client: TestClient, username: str) -> dict[str, str]:
    """Faz login por uma identidade mock e retorna o cabeçalho bearer."""
    resposta = client.post("/api/login", data={"username": username, "password": "demo"})
    assert resposta.status_code == 200
    return {"Authorization": f"Bearer {resposta.json()['access_token']}"}


def test_semeia_grupos_do_csv_no_formato_da_recepcao(iniciar):
    """Itens viram grupos `<codigo>:<TIPO>` com amostras; siglas fora do mapa ficam de fora."""
    with iniciar() as client:
        headers = token(client, "recepcionista")
        resposta = client.get("/api/ap/solicitacoes/pendentes", headers=headers)
        assert resposta.status_code == 200
        grupos = {g["id"]: g for g in resposta.json()}

    assert set(grupos) == GRUPOS_DO_CSV
    assert not any(g["codigoSolicitacao"] == "900005" for g in grupos.values())

    ccv = grupos["900007:CCV"]
    assert [a["numeroAmostra"] for a in ccv["amostras"]] == ["1", "2"]
    assert [a["codStatusItem"] for a in ccv["amostras"]] == ["LI", "AC"]
    assert ccv["siglaExame"] == "CCVM"
    assert ccv["unidade"] == "UNIDADE TESTE G"  # caractere invisível removido
    assert ccv["situacaoRecepcao"] == "AGUARDANDO_RECEBIMENTO"

    cg = grupos["900002:CG"]
    assert cg["dataSolicitacao"] == "2026-02-20"
    assert cg["dataNascimento"] == "1975-07-01"
    assert cg["origem"] == "INTERNACAO"
    assert cg["informacoesClinicas"] == "Linha fictícia um\nlinha fictícia dois"
    assert cg["amostras"][0]["statusItemDescricao"] == "A EXECUTAR"


def test_reinicio_nao_duplica_nem_desfaz_recebimento(iniciar):
    """Subir de novo sobre o mesmo APP_DB mantém os grupos e o estado local."""
    with iniciar() as client:
        resposta = client.post(
            "/api/ap/recebimentos",
            headers=token(client, "recepcionista"),
            json={"solicitacaoId": "900006:HP", "tipoExame": "HP", "urgente": False, "procedimento": "Biópsia"},
        )
        assert resposta.status_code == 201, resposta.text
    antes = solicitacoes_no_banco(iniciar.db_path)

    with iniciar():
        pass
    depois = solicitacoes_no_banco(iniciar.db_path)

    assert depois == antes
    assert len(depois) == len(GRUPOS_DO_CSV)
    assert depois["900006:HP"] != "AGUARDANDO_RECEBIMENTO"


def test_respeita_limite_de_solicitacoes(iniciar):
    """`AP_CSV_SEED_LIMITE` conta solicitações distintas, as mais recentes primeiro."""
    with iniciar(AP_CSV_SEED_LIMITE=2):
        pass
    assert set(solicitacoes_no_banco(iniciar.db_path)) == {"900006:HP", "900004:CCV"}


def test_limite_mantem_todas_as_amostras_e_tipos_da_solicitacao(iniciar):
    """O corte por solicitação nunca separa grupos ou amostras de uma mesma solicitação."""
    # As 5 solicitações mais recentes; a 5ª (900001) tem dois tipos e ambos entram.
    with iniciar(AP_CSV_SEED_LIMITE=5):
        pass
    assert set(solicitacoes_no_banco(iniciar.db_path)) == GRUPOS_DO_CSV - {"900007:CCV"}


def test_respeita_data_inicial(iniciar):
    """`AP_CSV_SEED_DATA_INICIO` descarta solicitações anteriores à data."""
    with iniciar(AP_CSV_SEED_DATA_INICIO=date(2026, 3, 10)):
        pass
    assert set(solicitacoes_no_banco(iniciar.db_path)) == {"900003:CO", "900004:CCV", "900006:HP"}


def test_arquivo_ausente_falha_o_startup(iniciar, tmp_path):
    """Sem o arquivo, a aplicação não sobe e não cai para a fixture fictícia."""
    ausente = tmp_path / "nao_existe.csv"
    with pytest.raises(RuntimeError, match="não encontrado"):
        with iniciar(SOLICITACAO_CSV_PATH=str(ausente)):
            pass
    assert solicitacoes_no_banco(iniciar.db_path) == {}


def test_arquivo_ilegivel_falha_o_startup(iniciar, tmp_path):
    """Arquivo que não é UTF-8 falha com mensagem que identifica o caminho."""
    ilegivel = tmp_path / "ilegivel.csv"
    ilegivel.write_bytes("codigo_solicitacao,nome\n1,JOS\xc9\n".encode("latin-1"))
    with pytest.raises(RuntimeError, match="Não foi possível ler o CSV") as erro:
        with iniciar(SOLICITACAO_CSV_PATH=str(ilegivel)):
            pass
    assert str(ilegivel) in str(erro.value)
    assert solicitacoes_no_banco(iniciar.db_path) == {}


def test_minimal_continua_semeando_a_fixture_ficticia(client):
    """Com `minimal`, o APP_DB recebe exatamente os grupos de `solicitacoes_ficticias()`."""
    headers = token(client, "recepcionista")
    ids = {g["id"] for g in client.get("/api/ap/solicitacoes/pendentes", headers=headers).json()}
    assert ids == {g["id"].upper() for g in solicitacoes_ficticias()}


def test_demo_continua_semeando_a_carga_de_demonstracao(demo_client, tmp_path):
    """Com `demo`, o APP_DB recebe exatamente as solicitações de `carregar_estado_demo()`."""
    esperado = {
        str(s.get("id") or f"{s['codigoSolicitacao']}:{s['tipoExameSugerido']}").strip().upper()
        for s in carregar_estado_demo()["solicitacoes"]
    }
    assert set(solicitacoes_no_banco(tmp_path / "demo.db")) == esperado


@pytest.mark.parametrize(
    "ajustes, mensagem",
    [
        ({"AP_REQUEST_FIXTURE": "outro"}, "AP_REQUEST_FIXTURE"),
        ({"AP_CSV_SEED_LIMITE_RAW": "0"}, "AP_CSV_SEED_LIMITE"),
        ({"AP_CSV_SEED_LIMITE_RAW": "abc"}, "AP_CSV_SEED_LIMITE"),
        ({"AP_CSV_SEED_DATA_INICIO_RAW": "10/03/2026"}, "AP_CSV_SEED_DATA_INICIO"),
    ],
)
def test_validate_config_recusa_valores_invalidos(monkeypatch, ajustes, mensagem):
    """Valores inválidos da carga CSV falham na validação de configuração."""
    _preparar_settings(monkeypatch, ajustes)
    with pytest.raises(RuntimeError, match=mensagem):
        Settings.validate_config()


def test_validate_config_aceita_csv_com_limite_e_data(monkeypatch):
    """`csv`, limite e data válidos são convertidos para os tipos usados no startup."""
    _preparar_settings(monkeypatch, {
        "AP_REQUEST_FIXTURE": "csv",
        "AP_CSV_SEED_LIMITE_RAW": "50",
        "AP_CSV_SEED_DATA_INICIO_RAW": "2026-03-10",
    })
    Settings.validate_config()
    assert Settings.AP_CSV_SEED_LIMITE == 50
    assert Settings.AP_CSV_SEED_DATA_INICIO == date(2026, 3, 10)


def _preparar_settings(monkeypatch, ajustes: dict) -> None:
    """Aplica ajustes na classe Settings, restaurando tudo (inclusive valores derivados) ao fim."""
    monkeypatch.setattr(Settings, "ENV", "development")
    monkeypatch.setattr(Settings, "AP_REQUEST_PROVIDER", "mock")
    monkeypatch.setattr(Settings, "AP_REQUEST_FIXTURE", "demo")
    monkeypatch.setattr(Settings, "AP_CSV_SEED_LIMITE_RAW", "200")
    monkeypatch.setattr(Settings, "AP_CSV_SEED_DATA_INICIO_RAW", "")
    monkeypatch.setattr(Settings, "AP_CSV_SEED_LIMITE", Settings.AP_CSV_SEED_LIMITE)
    monkeypatch.setattr(Settings, "AP_CSV_SEED_DATA_INICIO", Settings.AP_CSV_SEED_DATA_INICIO)
    for nome, valor in ajustes.items():
        monkeypatch.setattr(Settings, nome, valor)
