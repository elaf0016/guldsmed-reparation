"""Test af butikkens sider. Siderne kalder det rigtige API uden en server."""

from pathlib import Path

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from reparation import klient as klient_modul
from reparation.api import create_app
from reparation.klient import ApiFejl, Klient

BUTIK = str(Path(__file__).parents[1] / "src" / "reparation" / "butik.py")


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Klient:
    """Send alle kald fra httpx direkte til en Flask-app med tom database."""
    monkeypatch.setenv("API_KEY", "test-noegle")
    monkeypatch.setenv("BUTIK_KODEORD", "test-kodeord")
    monkeypatch.setenv("API_URL", "http://test")
    monkeypatch.setenv("OFFENTLIG_URL", "http://test")
    app = create_app({"DATABASE": str(tmp_path / "test.db")})
    rigtig_client = httpx.Client

    def flask_client(**valg: object) -> httpx.Client:
        return rigtig_client(**{**valg, "transport": httpx.WSGITransport(app=app)})

    monkeypatch.setattr(klient_modul.httpx, "Client", flask_client)
    return Klient("http://test", "test-noegle")


def log_ind(kodeord: str = "test-kodeord") -> AppTest:
    side = AppTest.from_file(BUTIK, default_timeout=20).run()
    side.text_input(key="kodeord").input(kodeord)
    side.button[0].click().run()
    assert not side.exception
    return side


def opret(api: Klient) -> dict:
    return api.opret_sag(
        {
            "kundenavn": "Åse Eksempel",
            "telefon": "00000000",
            "smykke": "Guldring",
            "skader": "Ingen",
            "arbejde": "Polering",
            "pris_kr": 1650,
            "forventet_dato": "2026-12-20",
        }
    )


def test_forkert_kodeord_giver_ikke_adgang(api: Klient) -> None:
    opret(api)
    side = log_ind("forkert")
    assert side.error[0].value == "Kodeordet er forkert."
    assert not side.sidebar.button
    assert "aabn_1" not in [knap.key for knap in side.button]


def test_log_ud(api: Klient) -> None:
    side = log_ind()
    side.button(key="log_ud").click().run()
    assert side.text_input(key="kodeord")
    assert not side.sidebar.button


def test_manglende_kodeord_i_env(api: Klient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BUTIK_KODEORD", "")
    side = AppTest.from_file(BUTIK, default_timeout=20).run()
    assert "BUTIK_KODEORD" in side.error[0].value


def test_for_kort_kodeord_i_env(api: Klient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BUTIK_KODEORD", "elleve-tegn")
    side = AppTest.from_file(BUTIK, default_timeout=20).run()
    assert "mindst 12 tegn" in side.error[0].value
    assert not side.text_input


def test_ret_pris(api: Klient) -> None:
    opret(api)
    side = log_ind()
    side.number_input(key="ny_pris_1_1650").set_value(2000)
    next(knap for knap in side.button if knap.label == "Gem ny pris").click().run()
    assert not side.exception
    assert side.toast[0].value == "Prisen på sag 1 er nu 2.000 kr."
    assert side.number_input(key="ny_pris_1_2000").value == 2000
    assert api.hent_sag(1)["pris_kr"] == 2000


def test_opret_sag(api: Klient) -> None:
    side = log_ind()
    assert side.info[0].value == "Der er ingen sager at vise."
    side.button(key="menu_ny_sag").click().run()
    side.text_input(key="ny_kundenavn").input("Åse Eksempel")
    opret_knap = next(knap for knap in side.button if knap.label == "Opret sag")
    opret_knap.click().run()
    assert side.error[0].value == "Udfyld alle felter."
    assert side.text_input(key="ny_kundenavn").value == "Åse Eksempel"

    side.text_input(key="ny_telefon").input("00000000")
    side.text_input(key="ny_smykke").input("Guldring")
    side.text_area(key="ny_skader").input("Ingen")
    side.text_area(key="ny_arbejde").input("Polering")
    side.number_input(key="ny_pris").set_value(300)
    next(knap for knap in side.button if knap.label == "Opret sag").click().run()
    assert not side.exception
    assert side.toast[0].value == "Sag 1 er oprettet."
    # Den nye sag åbnes, og formularen er tom næste gang.
    assert side.subheader[0].value == "Guldring"
    side.button(key="menu_ny_sag").click().run()
    assert side.text_input(key="ny_kundenavn").value == ""
    assert api.hent_sag(1)["pris_kr"] == 300


def test_hele_forloebet_og_sletning(api: Klient) -> None:
    sag = opret(api)
    side = log_ind()
    side.button(key="skift_1").click().run()
    assert "Venter på" in side.info[0].value
    assert "skift_1" not in [knap.key for knap in side.button]

    # Åbn det link, butikken ser, og godkend som kunden.
    link = side.code[0].value
    assert link == f"http://test/kunde/{sag['kode']}"
    with klient_modul.httpx.Client() as kunde:
        assert kunde.post(link, data={"svar": "ja", "pris_kr": 1650}).status_code == 303
    side.button(key="tjek_1").click().run()
    assert side.button(key="skift_1").label == "Start arbejdet"
    for _ in ("i_gang", "klar", "udleveret"):
        side.button(key="skift_1").click().run()
        assert not side.exception
    assert api.hent_sag(1)["status"] == "udleveret"

    # Udleverede sager er skjult, indtil man vælger at se dem.
    assert side.info[0].value == "Der er ingen sager at vise."
    side.selectbox(key="filter").set_value("udleveret").run()
    assert side.button(key="slet_1").disabled
    side.checkbox(key="sikker_1").check().run()
    side.button(key="slet_1").click().run()
    assert not side.exception
    assert side.toast[0].value == "Sag 1 er slettet."
    assert api.find_sager() == []


def test_vaelg_en_anden_sag(api: Klient) -> None:
    opret(api)
    api.opret_sag({**api.hent_sag(1), "smykke": "*Kæde* #2"})
    side = log_ind()
    # Den nyeste vises først, og specialtegn bliver vist som almindelig tekst.
    assert side.subheader[0].value == r"\*Kæde\* \#2"
    side.button(key="aabn_1").click().run()
    assert not side.exception
    assert side.subheader[0].value == "Guldring"


def test_afvist_sag_viser_ikke_godkendt(api: Klient) -> None:
    sag = opret(api)
    api.skift_status(1, "afventer_godkendelse")
    with klient_modul.httpx.Client() as kunde:
        kunde.post(
            f"http://test/kunde/{sag['kode']}", data={"svar": "nej", "pris_kr": 1650}
        )
    side = log_ind()
    tekster = " ".join(tekst.value for tekst in side.markdown)
    assert "Afvist" in tekster
    assert "Godkendelse" not in tekster


def test_overblik_taeller_sager(api: Klient) -> None:
    for _ in range(3):
        opret(api)
    api.skift_status(1, "afventer_godkendelse")
    side = log_ind()
    assert [tal.value for tal in side.metric[:4]] == ["2", "1", "0", "0"]


def test_soegning(api: Klient) -> None:
    opret(api)
    side = log_ind()
    assert side.button(key="aabn_1")
    side.text_input(key="soeg").input("findes ikke").run()
    assert side.info[0].value == "Der er ingen sager at vise."


def test_server_nede_giver_forstaaelig_besked() -> None:
    def nede(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("nede", request=request)

    klient = Klient("http://test", "x", httpx.MockTransport(nede))
    with pytest.raises(ApiFejl, match="ingen forbindelse"):
        klient.find_sager()


def test_ulaeseligt_svar_giver_forstaaelig_besked() -> None:
    svar = httpx.MockTransport(lambda _: httpx.Response(502, text="<html>"))
    with pytest.raises(ApiFejl, match="ikke kan læses"):
        Klient("http://test", "x", svar).find_sager()


def test_css_har_ingen_vinkelparenteser() -> None:
    """Streamlit fjerner hele CSS'en, hvis den ligner HTML."""
    assert "<" not in Path(BUTIK).with_name("butik.css").read_text(encoding="utf-8")
