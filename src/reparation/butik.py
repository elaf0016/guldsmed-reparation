"""Butikkens sider i Streamlit.

Streamlit kører hele filen igen, hver gang brugeren klikker eller skriver.
Det, der skal huskes imellem, ligger derfor i st.session_state.
"""

import hmac
import os
from datetime import datetime, timedelta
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

# Teksten på knappen, der flytter sagen til den nye status.
KNAPPER = {
    Status.AFVENTER: "Bed kunden godkende prisen",
    Status.I_GANG: "Start arbejdet",
    Status.KLAR: "Markér som klar",
    Status.UDLEVERET: "Markér som udleveret",
}


def genindlaes_med(besked: str) -> None:
    """Gem en besked, og kør siden forfra, så den viser de nye data."""
    st.session_state["besked"] = besked
    st.rerun()


def vis_login(kodeord: str) -> None:
    st.title("Reparationer")
    with st.form("login"):
        indtastet = st.text_input("Kodeord", type="password", key="kodeord")
        sendt = st.form_submit_button("Log ind", type="primary")
    if sendt:
        if hmac.compare_digest(indtastet.encode(), kodeord.encode()):
            st.session_state["logget_ind"] = True
            st.rerun()
        st.error("Kodeordet er forkert.")


def vis_ny_sag(klient: Klient) -> None:
    st.title("Ny sag")
    # Et nyt nummer giver felterne nye nøgler og tømmer dem, når sagen er gemt.
    # Ved en fejl er nummeret det samme, så det indtastede ikke går tabt.
    nr = st.session_state.setdefault("formular_nr", 0)
    i_dag = datetime.now(DANSK_TID).date()

    with st.form("ny_sag"):
        felter: dict[str, Any] = {
            "kundenavn": st.text_input(
                "Kundens navn", max_chars=MAX_TEGN, key=f"kundenavn_{nr}"
            ),
            "telefon": st.text_input(
                "Telefon", max_chars=MAX_TEGN, key=f"telefon_{nr}"
            ),
            "smykke": st.text_input(
                "Smykke",
                max_chars=MAX_TEGN,
                placeholder="Guldring, 14 karat",
                key=f"smykke_{nr}",
            ),
            "skader": st.text_area(
                "Synlige skader",
                max_chars=MAX_TEGN,
                help="Skriv 'Ingen', hvis smykket ikke har synlige skader.",
                key=f"skader_{nr}",
            ),
            "arbejde": st.text_area(
                "Arbejde, der skal udføres", max_chars=MAX_TEGN, key=f"arbejde_{nr}"
            ),
            "pris_kr": st.number_input(
                "Pris i kr. inkl. moms",
                min_value=0,
                max_value=MAX_PRIS_KR,
                value=None,
                step=50,
                key=f"pris_{nr}",
            ),
        }
        forventet = st.date_input(
            "Forventet færdig",
            value=i_dag + timedelta(days=7),
            min_value=i_dag,
            format="DD.MM.YYYY",
            key=f"dato_{nr}",
        )
        sendt = st.form_submit_button("Opret sag", type="primary")

    if sendt:
        felter["forventet_dato"] = forventet.isoformat() if forventet else None
        if felter["pris_kr"] is None or not all(
            str(vaerdi or "").strip()
            for felt, vaerdi in felter.items()
            if felt != "pris_kr"
        ):
            st.error("Udfyld alle felter.")
            return
        sag = klient.opret_sag(felter)
        st.session_state["formular_nr"] += 1
        genindlaes_med(f"Sag {sag['id']} er oprettet.")


def vis_sager(klient: Klient) -> None:
    st.title("Sager")
    venstre, hoejre = st.columns([2, 1])
    soeg = venstre.text_input("Søg efter navn, telefon eller smykke", key="soeg")
    valg = hoejre.selectbox(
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

    st.dataframe(
        [
            {
                "Sag": sag["id"],
                "Kunde": sag["kundenavn"],
                "Smykke": sag["smykke"],
                "Status": vis_status(sag["status"], sag["kundesvar"]),
                "Færdig": vis_dato(sag["forventet_dato"]),
                "Pris": vis_pris(sag["pris_kr"]),
            }
            for sag in sager
        ],
        hide_index=True,
    )

    navne = {
        sag["id"]: f"{sag['id']}: {sag['kundenavn']}, {sag['smykke']}" for sag in sager
    }
    sag_id = st.selectbox(
        "Åbn sag",
        list(navne),
        format_func=lambda i: navne.get(i, str(i)),
        key="valgt_sag",
    )
    vis_sag(klient, klient.hent_sag(sag_id))


def vis_sag(klient: Klient, sag: dict[str, Any]) -> None:
    st.subheader(f"Sag {sag['id']}: {vis_status(sag['status'], sag['kundesvar'])}")
    venstre, hoejre = st.columns(2)
    oplysninger = [
        (venstre, "Kunde", sag["kundenavn"]),
        (hoejre, "Telefon", sag["telefon"]),
        (venstre, "Smykke", sag["smykke"]),
        (hoejre, "Synlige skader", sag["skader"]),
        (venstre, "Arbejde", sag["arbejde"]),
        (hoejre, "Pris", vis_pris(sag["pris_kr"])),
        (venstre, "Forventet færdig", vis_dato(sag["forventet_dato"])),
    ]
    for kolonne, navn, vaerdi in oplysninger:
        kolonne.caption(navn)
        # st.text viser teksten, som den er. st.write ville tolke den som Markdown.
        kolonne.text(vaerdi)

    naeste = NAESTE_STATUS.get(sag["status"])
    if sag["status"] == Status.AFVENTER and sag["kundesvar"] is None:
        st.info("Venter på, at kunden svarer på prisen. Send linket herunder.")
        # Et klik kører filen igen og henter derfor sagen på ny.
        st.button("Tjek for svar", key=f"tjek_{sag['id']}")
    elif naeste:
        if st.button(KNAPPER[naeste], type="primary", key=f"skift_{sag['id']}"):
            klient.skift_status(sag["id"], naeste)
            genindlaes_med(f"Sag {sag['id']} er nu: {TEKSTER[naeste]}.")
    else:
        vis_sletning(klient, sag["id"])

    if sag["status"] in KAN_RETTE_PRIS:
        vis_prisaendring(klient, sag)

    st.markdown("**Link til kunden**")
    offentlig_url = os.getenv("OFFENTLIG_URL", "http://127.0.0.1:5000").rstrip("/")
    # st.code har en indbygget knap til at kopiere.
    st.code(f"{offentlig_url}/kunde/{sag['kode']}", language=None, wrap_lines=True)

    st.markdown("**Historik**")
    for linje in sag["historik"]:
        tekst = f"{vis_tidspunkt(linje['tidspunkt'])}  {TEKSTER[linje['haendelse']]}"
        if linje["pris_kr"] is not None:
            tekst += f" ({vis_pris(linje['pris_kr'])})"
        st.text(tekst)


def vis_prisaendring(klient: Klient, sag: dict[str, Any]) -> None:
    with st.expander("Ret prisen"), st.form(f"ret_pris_{sag['id']}"):
        st.caption("Kunden skal godkende den nye pris, før du kan arbejde videre.")
        ny_pris = st.number_input(
            "Ny pris i kr. inkl. moms",
            min_value=0,
            max_value=MAX_PRIS_KR,
            value=sag["pris_kr"],
            step=50,
            # Prisen er med i nøglen, så feltet følger med, når prisen ændres.
            key=f"ny_pris_{sag['id']}_{sag['pris_kr']}",
        )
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
    st.set_page_config(page_title="Reparationer", page_icon="💍")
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

    side = st.sidebar.radio("Menu", ["Sager", "Ny sag"], key="menu")
    if st.sidebar.button("Log ud", key="log_ud"):
        st.session_state.clear()
        st.rerun()
    if besked := st.session_state.pop("besked", None):
        # En toast er synlig, selvom brugeren har scrollet ned.
        st.toast(besked, icon="✅")

    klient = Klient(os.getenv("API_URL", "http://127.0.0.1:5000"), noegle)
    try:
        if side == "Sager":
            vis_sager(klient)
        else:
            vis_ny_sag(klient)
    except ApiFejl as fejl:
        st.error(str(fejl))


if __name__ == "__main__":
    main()
