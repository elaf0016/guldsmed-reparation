"""Butikkens sider i Streamlit.

Streamlit kører hele filen igen, hver gang brugeren klikker eller skriver.
Det, der skal huskes imellem, ligger derfor i st.session_state.
"""

import hmac
import os
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import streamlit as st
from dotenv import load_dotenv

from reparation.klient import ApiFejl, Klient
from reparation.sager import (
    KAN_RETTE_PRIS,
    MAX_PRIS_KR,
    MAX_TEGN,
    NAESTE_STATUS,
    Status,
)
from reparation.visning import (
    DANSK_TID,
    TEKSTER,
    vis_dato,
    vis_pris,
    vis_status,
    vis_tidspunkt,
)

MIN_KODEORD = 12
CSS = Path(__file__).with_name("butik.css")

# Teksten på knappen, der flytter sagen til den nye status.
KNAPPER = {
    Status.AFVENTER: "Bed kunden godkende prisen",
    Status.I_GANG: "Start arbejdet",
    Status.KLAR: "Markér som klar",
    Status.UDLEVERET: "Markér som udleveret",
}

FARVER = {
    Status.MODTAGET: "gray",
    Status.AFVENTER: "orange",
    Status.I_GANG: "blue",
    Status.KLAR: "green",
    Status.UDLEVERET: "gray",
}

# Korte navne til linjen, der viser, hvor langt sagen er.
TRIN = {
    Status.MODTAGET: "Modtaget",
    Status.AFVENTER: "Godkendelse",
    Status.I_GANG: "I gang",
    Status.KLAR: "Klar",
    Status.UDLEVERET: "Udleveret",
}


def rens(tekst: str) -> str:
    """Gør brugerens tekst sikker at vise i Markdown, så * og # ikke får effekt."""
    return re.sub(r"([!-/:-@\[-`{-~])", r"\\\1", " ".join(tekst.split()))


def genindlaes_med(besked: str) -> None:
    """Gem en besked, og kør siden forfra, så den viser de nye data."""
    st.session_state["besked"] = besked
    st.rerun()


def skift_side(side: str) -> None:
    st.session_state["side"] = side


def vaelg_sag(sag_id: int) -> None:
    st.session_state["valgt_sag"] = sag_id


def vis_login(kodeord: str) -> None:
    _, midte, _ = st.columns([1, 1.3, 1])
    with midte:
        st.title("Reparationer")
        st.write("Log ind for at se og oprette sager.")
        with st.form("login"):
            indtastet = st.text_input("Kodeord", type="password", key="kodeord")
            sendt = st.form_submit_button("Log ind", type="primary", width="stretch")
        if sendt:
            if hmac.compare_digest(indtastet.encode(), kodeord.encode()):
                st.session_state["logget_ind"] = True
                st.rerun()
            st.error("Kodeordet er forkert.")


def vis_menu() -> str:
    """Vis menuen, og returnér den valgte side."""
    valgt = st.session_state.setdefault("side", "sager")
    with st.sidebar:
        st.header("Reparationer")
        for side, navn, ikon in (
            ("sager", "Sager", ":material/list_alt:"),
            ("ny_sag", "Ny sag", ":material/add:"),
        ):
            # on_click kører, før siden tegnes igen, så menuen straks er rigtig.
            st.button(
                navn,
                icon=ikon,
                type="primary" if side == valgt else "secondary",
                width="stretch",
                key=f"menu_{side}",
                on_click=skift_side,
                args=(side,),
            )
        st.divider()
        if st.button("Log ud", icon=":material/logout:", type="tertiary", key="log_ud"):
            st.session_state.clear()
            st.rerun()
    return valgt


def vis_ny_sag(klient: Klient) -> None:
    st.title("Ny sag")
    i_dag = datetime.now(DANSK_TID).date()
    felter: dict[str, Any] = {}

    with st.form("ny_sag", border=False):
        venstre, hoejre = st.columns(2)
        with venstre.container(border=True, key="kort_kunde"):
            st.markdown("#### :material/person: Kunden")
            felter["kundenavn"] = st.text_input(
                "Navn", max_chars=MAX_TEGN, key="ny_kundenavn"
            )
            felter["telefon"] = st.text_input(
                "Telefon", max_chars=MAX_TEGN, key="ny_telefon"
            )
        with venstre.container(border=True, key="kort_smykke"):
            st.markdown("#### :material/diamond: Smykket")
            felter["smykke"] = st.text_input(
                "Smykke",
                max_chars=MAX_TEGN,
                placeholder="Guldring, 14 karat",
                key="ny_smykke",
            )
            felter["skader"] = st.text_area(
                "Synlige skader",
                max_chars=MAX_TEGN,
                placeholder="Skriv 'Ingen', hvis der ikke er nogen",
                key="ny_skader",
            )
        with hoejre.container(border=True, key="kort_reparation"):
            st.markdown("#### :material/construction: Reparationen")
            felter["arbejde"] = st.text_area(
                "Arbejde, der skal udføres",
                max_chars=MAX_TEGN,
                height=150,
                key="ny_arbejde",
            )
            felter["pris_kr"] = st.number_input(
                "Pris i kr. inkl. moms",
                min_value=0,
                max_value=MAX_PRIS_KR,
                value=None,
                step=50,
                key="ny_pris",
            )
            forventet = st.date_input(
                "Forventet færdig",
                value=i_dag + timedelta(days=7),
                min_value=i_dag,
                format="DD.MM.YYYY",
                key="ny_dato",
            )
        with hoejre:
            sendt = st.form_submit_button("Opret sag", type="primary", width="stretch")
            # Fejl vises lige under knappen, hvor brugeren kigger.
            fejlplads = st.empty()

    if sendt:
        felter["forventet_dato"] = forventet.isoformat() if forventet else None
        if felter["pris_kr"] is None or not all(
            str(vaerdi or "").strip()
            for felt, vaerdi in felter.items()
            if felt != "pris_kr"
        ):
            fejlplads.error("Udfyld alle felter.")
            return
        sag = klient.opret_sag(felter)
        # Gå direkte til den nye sag. Streamlit glemmer formularens felter,
        # når de ikke længere vises, så den er tom næste gang.
        skift_side("sager")
        vaelg_sag(sag["id"])
        genindlaes_med(f"Sag {sag['id']} er oprettet.")


def vis_overblik(sager: list[dict[str, Any]]) -> None:
    nye = venter = arbejde = klar = 0
    for sag in sager:
        if sag["status"] == Status.MODTAGET:
            nye += 1
        elif sag["status"] == Status.AFVENTER and sag["kundesvar"] is None:
            venter += 1
        elif sag["status"] in (Status.AFVENTER, Status.I_GANG):
            arbejde += 1
        elif sag["status"] == Status.KLAR:
            klar += 1
    tal = [
        ("Nye", nye),
        ("Venter på kunden", venter),
        ("Til værkstedet", arbejde),
        ("Klar til afhentning", klar),
    ]
    for kolonne, (navn, antal) in zip(st.columns(4), tal, strict=True):
        kolonne.metric(navn, antal, border=True)


def vis_sager(klient: Klient) -> None:
    st.title("Sager")
    vis_overblik(klient.find_sager())

    liste, detaljer = st.columns([2, 3], gap="medium")
    with liste:
        soegefelt, filterfelt = st.columns([3, 2])
        soeg = soegefelt.text_input(
            "Søg",
            placeholder="Navn, telefon eller smykke",
            icon=":material/search:",
            key="soeg",
        )
        valg = filterfelt.selectbox(
            "Vis",
            ["aktive", "alle", *Status],
            format_func=lambda v: TEKSTER.get(v, v.capitalize()),
            key="filter",
        )
        sager = klient.find_sager(soeg, "" if valg in ("aktive", "alle") else valg)
        if valg == "aktive":
            sager = [sag for sag in sager if sag["status"] != Status.UDLEVERET]
        if not sager:
            st.info("Der er ingen sager at vise.")
            return

        # Er den valgte sag ikke i listen, vises den nyeste.
        valgt = st.session_state.get("valgt_sag")
        if valgt not in [sag["id"] for sag in sager]:
            valgt = sager[0]["id"]
        for sag in sager:
            vis_kort(sag, sag["id"] == valgt)

    with detaljer.container(border=True, key="kort_detaljer"):
        vis_sag(klient, klient.hent_sag(valgt))


def vis_maerke(sag: dict[str, Any]) -> None:
    """Vis sagens status som et farvet mærke."""
    st.badge(vis_status(sag["status"], sag["kundesvar"]), color=FARVER[sag["status"]])


def vis_kort(sag: dict[str, Any], er_valgt: bool) -> None:
    # Nøglen bruges i butik.css til at fremhæve den valgte sag.
    noegle = "kort_valgt" if er_valgt else f"kort_{sag['id']}"
    with st.container(border=True, key=noegle):
        tekst, knap = st.columns([3, 1], vertical_alignment="center")
        with tekst.container(gap="xsmall"):
            st.markdown(f"**{rens(sag['kundenavn'])}**  \n{rens(sag['smykke'])}")
            vis_maerke(sag)
        knap.button(
            "Åbn",
            type="primary" if er_valgt else "secondary",
            width="stretch",
            key=f"aabn_{sag['id']}",
            on_click=vaelg_sag,
            args=(sag["id"],),
        )


def vis_trin(sag: dict[str, Any]) -> None:
    """Vis, hvor langt sagen er: grøn er færdig, orange er nu, grå mangler."""
    raekkefoelge = list(Status)
    nu = raekkefoelge.index(sag["status"])
    with st.container(horizontal=True, gap="small"):
        for nummer, status in enumerate(raekkefoelge):
            if sag["kundesvar"] == "afvist" and status == Status.AFVENTER:
                st.badge("Afvist", icon=":material/close:", color="red")
            elif sag["kundesvar"] == "afvist" and status == Status.I_GANG:
                continue  # Arbejdet stoppede, så trinnet er ikke relevant.
            elif nummer < nu or sag["status"] == Status.UDLEVERET:
                st.badge(TRIN[status], icon=":material/check:", color="green")
            elif nummer == nu:
                st.badge(TRIN[status], color="orange")
            else:
                st.badge(TRIN[status], color="gray")


def vis_sag(klient: Klient, sag: dict[str, Any]) -> None:
    st.subheader(rens(sag["smykke"]))
    st.caption(f"Sag {sag['id']} · {rens(sag['kundenavn'])}")
    vis_trin(sag)

    venter = sag["status"] == Status.AFVENTER and sag["kundesvar"] is None
    naeste = NAESTE_STATUS.get(sag["status"])
    if venter:
        st.info("Venter på, at kunden svarer på prisen. Send linket herunder.")
        vis_link(sag)
        # Et klik kører filen igen og henter derfor sagen på ny.
        st.button("Tjek for svar", icon=":material/refresh:", key=f"tjek_{sag['id']}")
    elif naeste and st.button(
        KNAPPER[naeste], type="primary", width="stretch", key=f"skift_{sag['id']}"
    ):
        klient.skift_status(sag["id"], naeste)
        genindlaes_med(f"Sag {sag['id']} er nu: {TEKSTER[naeste]}.")

    oplysninger, pris, historik = st.tabs(["Oplysninger", "Pris", "Historik"])
    with oplysninger:
        vis_oplysninger(sag)
        if not venter:
            vis_link(sag)
        if sag["status"] == Status.UDLEVERET:
            vis_sletning(klient, sag["id"])
    with pris:
        st.metric("Pris inkl. moms", vis_pris(sag["pris_kr"]))
        if sag["status"] in KAN_RETTE_PRIS:
            vis_prisaendring(klient, sag)
        else:
            st.caption("Prisen kan ikke ændres, når smykket er klar.")
    with historik:
        for linje in sag["historik"]:
            tekst = TEKSTER[linje["haendelse"]]
            if linje["pris_kr"] is not None:
                tekst += f" ({vis_pris(linje['pris_kr'])})"
            st.markdown(f"**{tekst}**  \n{vis_tidspunkt(linje['tidspunkt'])}")


def vis_oplysninger(sag: dict[str, Any]) -> None:
    venstre, hoejre = st.columns(2)
    for kolonne, navn, vaerdi in (
        (venstre, "Kunde", sag["kundenavn"]),
        (hoejre, "Telefon", sag["telefon"]),
        (venstre, "Forventet færdig", vis_dato(sag["forventet_dato"])),
        (hoejre, "Pris", vis_pris(sag["pris_kr"])),
        (venstre, "Arbejde", sag["arbejde"]),
        (hoejre, "Synlige skader", sag["skader"]),
    ):
        with kolonne.container(gap=None):
            st.caption(navn)
            # st.text viser teksten, som den er, og beholder linjeskift.
            st.text(vaerdi)


def vis_link(sag: dict[str, Any]) -> None:
    offentlig_url = os.getenv("OFFENTLIG_URL", "http://127.0.0.1:5000").rstrip("/")
    st.caption("Link til kunden")
    # st.code har en indbygget knap til at kopiere.
    st.code(f"{offentlig_url}/kunde/{sag['kode']}", language=None, wrap_lines=True)


def vis_prisaendring(klient: Klient, sag: dict[str, Any]) -> None:
    with st.form(f"ret_pris_{sag['id']}", border=False):
        ny_pris = st.number_input(
            "Ny pris i kr. inkl. moms",
            min_value=0,
            max_value=MAX_PRIS_KR,
            value=sag["pris_kr"],
            step=50,
            # Prisen er med i nøglen, så feltet følger med, når prisen ændres.
            key=f"ny_pris_{sag['id']}_{sag['pris_kr']}",
        )
        st.caption("Kunden skal godkende den nye pris, før du kan arbejde videre.")
        if st.form_submit_button("Gem ny pris"):
            klient.ret_pris(sag["id"], ny_pris)
            genindlaes_med(f"Prisen på sag {sag['id']} er nu {vis_pris(ny_pris)}")


def vis_sletning(klient: Klient, sag_id: int) -> None:
    sikker = st.checkbox(
        "Slet sagen og kundens oplysninger permanent", key=f"sikker_{sag_id}"
    )
    if st.button("Slet sag", disabled=not sikker, key=f"slet_{sag_id}"):
        klient.slet_sag(sag_id)
        genindlaes_med(f"Sag {sag_id} er slettet.")


def main() -> None:
    load_dotenv()
    st.set_page_config(page_title="Reparationer", page_icon="💍", layout="wide")
    st.html(CSS)
    kodeord = os.getenv("BUTIK_KODEORD", "")
    noegle = os.getenv("API_KEY", "")
    if not kodeord or not noegle:
        st.error("BUTIK_KODEORD eller API_KEY mangler i .env. Se .env.example.")
        return
    if len(kodeord) < MIN_KODEORD:
        st.error(f"BUTIK_KODEORD i .env skal være på mindst {MIN_KODEORD} tegn.")
        return
    if not st.session_state.get("logget_ind"):
        vis_login(kodeord)
        return

    side = vis_menu()
    if besked := st.session_state.pop("besked", None):
        # En toast er synlig, selvom brugeren har scrollet ned.
        st.toast(besked, icon="✅")

    klient = Klient(os.getenv("API_URL", "http://127.0.0.1:5000"), noegle)
    try:
        if side == "sager":
            vis_sager(klient)
        else:
            vis_ny_sag(klient)
    except ApiFejl as fejl:
        st.error(str(fejl))


if __name__ == "__main__":
    main()
