"""Test af API'et. Hver test får sin egen tomme database."""

from pathlib import Path
from typing import Any

import pytest
from flask.testing import FlaskClient

from reparation.api import create_app
from reparation.database import forbind

BUTIK = {"Authorization": "Bearer test-noegle"}
SAG = {
    "kundenavn": "Åse Eksempel",
    "telefon": "00000000",
    "smykke": "Guldring, 14 karat",
    "skader": "Ridse på indersiden",
    "arbejde": "Gør ringen én størrelse mindre",
    "pris_kr": 650,
    "forventet_dato": "2026-12-20",
}


@pytest.fixture
def client(tmp_path: Path) -> FlaskClient:
    app = create_app({"API_KEY": "test-noegle", "DATABASE": str(tmp_path / "test.db")})
    return app.test_client()


def opret(client: FlaskClient) -> dict[str, Any]:
    svar = client.post("/api/sager", json=SAG, headers=BUTIK)
    assert svar.status_code == 201
    return svar.get_json()


def skift(client: FlaskClient, sag_id: int, status: Any) -> int:
    svar = client.patch(
        f"/api/sager/{sag_id}/status", json={"status": status}, headers=BUTIK
    )
    return svar.status_code


def svar_paa_pris(client: FlaskClient, kode: str, svar: str, pris: Any = 650) -> int:
    data = {"svar": svar, "pris_kr": pris}
    return client.post(f"/kunde/{kode}", data=data).status_code


def ret_pris(client: FlaskClient, sag_id: int, pris: Any) -> int:
    svar = client.patch(
        f"/api/sager/{sag_id}/pris", json={"pris_kr": pris}, headers=BUTIK
    )
    return svar.status_code


def test_hele_forloebet(client: FlaskClient) -> None:
    sag = opret(client)
    assert skift(client, sag["id"], "afventer_godkendelse") == 200
    assert svar_paa_pris(client, sag["kode"], "ja") == 303
    for status in ("i_gang", "klar", "udleveret"):
        assert skift(client, sag["id"], status) == 200

    gemt = client.get(f"/api/sager/{sag['id']}", headers=BUTIK).get_json()
    assert [linje["haendelse"] for linje in gemt["historik"]] == [
        "modtaget",
        "afventer_godkendelse",
        "pris_godkendt",
        "i_gang",
        "klar",
        "udleveret",
    ]


def test_arbejdet_kraever_godkendelse(client: FlaskClient) -> None:
    sag = opret(client)
    assert skift(client, sag["id"], "i_gang") == 409
    skift(client, sag["id"], "afventer_godkendelse")
    assert skift(client, sag["id"], "i_gang") == 409


def test_afvist_sag_er_klar_til_afhentning(client: FlaskClient) -> None:
    sag = opret(client)
    skift(client, sag["id"], "afventer_godkendelse")
    assert svar_paa_pris(client, sag["kode"], "nej") == 303
    assert (
        "Vi laver ikke mere, og smykket kan hentes"
        in client.get(f"/kunde/{sag['kode']}").text
    )
    gemt = client.get(f"/api/sager/{sag['id']}", headers=BUTIK).get_json()
    assert gemt["status"] == "klar"


def test_kunden_kan_kun_svare_en_gang_og_paa_rette_tid(client: FlaskClient) -> None:
    sag = opret(client)
    assert svar_paa_pris(client, sag["kode"], "ja") == 409
    skift(client, sag["id"], "afventer_godkendelse")
    assert svar_paa_pris(client, sag["kode"], "måske") == 400
    assert svar_paa_pris(client, sag["kode"], "ja") == 303
    assert svar_paa_pris(client, sag["kode"], "nej") == 409


@pytest.mark.parametrize("noegle", [None, "Bearer forkert", "Bearer æøå"])
def test_butikken_kraever_noegle(client: FlaskClient, noegle: str | None) -> None:
    headers = {"Authorization": noegle} if noegle else {}
    assert client.get("/api/sager", headers=headers).status_code == 401
    assert client.get("/api/sager/1", headers=headers).status_code == 401


def test_kunden_ser_ikke_persondata_eller_andres_sag(client: FlaskClient) -> None:
    sag = opret(client)
    side = client.get(f"/kunde/{sag['kode']}")
    assert SAG["smykke"] in side.text
    assert SAG["telefon"] not in side.text
    assert SAG["kundenavn"] not in side.text
    assert side.headers["Cache-Control"] == "no-store"
    assert side.headers["Referrer-Policy"] == "no-referrer"

    ukendt = client.get("/kunde/1")
    assert ukendt.status_code == 404
    assert "Sagen findes ikke" in ukendt.text


def test_knapper_vises_kun_naar_kunden_kan_svare(client: FlaskClient) -> None:
    sag = opret(client)
    adresse = f"/kunde/{sag['kode']}"
    assert "<button" not in client.get(adresse).text
    skift(client, sag["id"], "afventer_godkendelse")
    assert "Godkend 650 kr." in client.get(adresse).text
    svar_paa_pris(client, sag["kode"], "ja")
    side = client.get(adresse).text
    assert "<button" not in side
    assert "Pris godkendt" in side
    assert "Afventer godkendelse" not in side


def test_kundens_side_viser_html_som_tekst(client: FlaskClient) -> None:
    data = {**SAG, "smykke": "<script>alert(1)</script>"}
    sag = client.post("/api/sager", json=data, headers=BUTIK).get_json()
    side = client.get(f"/kunde/{sag['kode']}").text
    assert "<script>" not in side
    assert "&lt;script&gt;" in side


@pytest.mark.parametrize(
    ("felt", "vaerdi"),
    [
        ("kundenavn", "   "),
        ("telefon", None),
        ("smykke", "x" * 1001),
        ("pris_kr", -1),
        ("pris_kr", "650"),
        ("pris_kr", True),
        ("forventet_dato", "20/12-2026"),
        ("forventet_dato", None),
    ],
)
def test_forkert_input_giver_400(client: FlaskClient, felt: str, vaerdi: Any) -> None:
    svar = client.post("/api/sager", json={**SAG, felt: vaerdi}, headers=BUTIK)
    assert svar.status_code == 400
    assert svar.get_json()["fejl"]


def test_data_skal_vaere_et_json_objekt(client: FlaskClient) -> None:
    assert client.post("/api/sager", json=[], headers=BUTIK).status_code == 400
    assert client.post("/api/sager", data="hej", headers=BUTIK).status_code == 400


@pytest.mark.parametrize("status", ["ukendt", None, 1, [], {}])
def test_ukendt_status_giver_400(client: FlaskClient, status: Any) -> None:
    assert skift(client, opret(client)["id"], status) == 400


def test_soegning(client: FlaskClient) -> None:
    opret(client)

    def antal(**filtre: str) -> int:
        svar = client.get("/api/sager", query_string=filtre, headers=BUTIK)
        return len(svar.get_json())

    assert antal() == 1
    assert antal(soeg="åse") == 1
    assert antal(soeg="GULDRING") == 1
    assert antal(soeg="%") == 0
    assert antal(status="klar") == 0


def test_kun_udleveret_sag_kan_slettes(client: FlaskClient) -> None:
    sag = opret(client)
    adresse = f"/api/sager/{sag['id']}"
    assert client.delete(adresse, headers=BUTIK).status_code == 409
    skift(client, sag["id"], "afventer_godkendelse")
    svar_paa_pris(client, sag["kode"], "nej")
    skift(client, sag["id"], "udleveret")
    assert client.delete(adresse, headers=BUTIK).status_code == 204
    assert client.get(adresse, headers=BUTIK).status_code == 404


def test_ny_pris_saetter_arbejdet_paa_pause(client: FlaskClient) -> None:
    sag = opret(client)
    skift(client, sag["id"], "afventer_godkendelse")
    svar_paa_pris(client, sag["kode"], "ja")
    skift(client, sag["id"], "i_gang")
    assert ret_pris(client, sag["id"], 900) == 200
    assert skift(client, sag["id"], "i_gang") == 409

    assert svar_paa_pris(client, sag["kode"], "ja", 900) == 303
    assert skift(client, sag["id"], "i_gang") == 200
    gemt = client.get(f"/api/sager/{sag['id']}", headers=BUTIK).get_json()
    assert [(linje["haendelse"], linje["pris_kr"]) for linje in gemt["historik"]] == [
        ("modtaget", 650),
        ("afventer_godkendelse", None),
        ("pris_godkendt", 650),
        ("i_gang", None),
        ("pris_aendret", 900),
        ("afventer_godkendelse", None),
        ("pris_godkendt", 900),
        ("i_gang", None),
    ]


def test_ny_pris_nulstiller_godkendelse_foer_arbejdet(client: FlaskClient) -> None:
    sag = opret(client)
    skift(client, sag["id"], "afventer_godkendelse")
    svar_paa_pris(client, sag["kode"], "ja")
    assert ret_pris(client, sag["id"], 900) == 200
    assert skift(client, sag["id"], "i_gang") == 409


@pytest.mark.parametrize("set_pris", [650, "", "abc"])
def test_kunden_kan_ikke_svare_paa_en_gammel_pris(
    client: FlaskClient, set_pris: Any
) -> None:
    sag = opret(client)
    skift(client, sag["id"], "afventer_godkendelse")
    ret_pris(client, sag["id"], 900)
    assert svar_paa_pris(client, sag["kode"], "ja", set_pris) == 409
    assert "Godkend 900 kr." in client.get(f"/kunde/{sag['kode']}").text


def test_ugyldig_prisaendring(client: FlaskClient) -> None:
    sag = opret(client)
    for pris in (650, -1, None, "900", True):
        assert ret_pris(client, sag["id"], pris) == 400
    assert ret_pris(client, 999, 900) == 404
    skift(client, sag["id"], "afventer_godkendelse")
    svar_paa_pris(client, sag["kode"], "nej")
    assert ret_pris(client, sag["id"], 900) == 409


def test_gammel_database_bliver_opdateret(tmp_path: Path) -> None:
    sti = str(tmp_path / "gammel.db")
    config = {"API_KEY": "test-noegle", "DATABASE": sti}
    sag = opret(create_app(config).test_client())
    db = forbind(sti)
    db.execute("ALTER TABLE historik DROP COLUMN pris_kr")
    db.close()

    client = create_app(config).test_client()
    gemt = client.get(f"/api/sager/{sag['id']}", headers=BUTIK).get_json()
    assert gemt["kundenavn"] == SAG["kundenavn"]
    assert gemt["historik"][0]["pris_kr"] is None
    assert ret_pris(client, sag["id"], 900) == 200


def test_appen_starter_ikke_uden_noegle(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="API_KEY"):
        create_app({"API_KEY": "", "DATABASE": str(tmp_path / "test.db")})
