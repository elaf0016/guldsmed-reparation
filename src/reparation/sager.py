"""Regler for reparationssager. Filen kender ikke til HTTP."""

import secrets
import sqlite3
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any


class Status(StrEnum):
    MODTAGET = "modtaget"
    AFVENTER = "afventer_godkendelse"
    I_GANG = "i_gang"
    KLAR = "klar"
    UDLEVERET = "udleveret"


# Det næste trin, butikken må vælge fra hver status.
NAESTE_STATUS = {
    Status.MODTAGET: Status.AFVENTER,
    Status.AFVENTER: Status.I_GANG,
    Status.I_GANG: Status.KLAR,
    Status.KLAR: Status.UDLEVERET,
}

# Når smykket er klar, ligger prisen fast.
KAN_RETTE_PRIS = (Status.MODTAGET, Status.AFVENTER, Status.I_GANG)

TEKSTFELTER = ("kundenavn", "telefon", "smykke", "skader", "arbejde")
MAX_TEGN = 1000
MAX_PRIS_KR = 1_000_000


class UgyldigtInput(Exception):
    """Brugeren har sendt forkerte data."""


class IkkeFundet(Exception):
    """Sagen findes ikke."""


class RegelBrudt(Exception):
    """Handlingen er ikke tilladt i sagens nuværende tilstand."""


def valider_pris(pris: Any) -> int:
    # type() i stedet for isinstance(), fordi True også er en int i Python.
    if type(pris) is not int or not 0 <= pris <= MAX_PRIS_KR:
        raise UgyldigtInput(
            f"Prisen skal være et helt tal mellem 0 og {MAX_PRIS_KR} kr."
        )
    return pris


def valider_sag(data: dict[str, Any]) -> dict[str, Any]:
    """Returnér rensede felter, eller forklar, hvad der er galt."""
    renset: dict[str, Any] = {}
    for felt in TEKSTFELTER:
        vaerdi = data.get(felt)
        if not isinstance(vaerdi, str) or not vaerdi.strip():
            raise UgyldigtInput(f"Feltet '{felt}' skal udfyldes.")
        if len(vaerdi) > MAX_TEGN:
            raise UgyldigtInput(f"Feltet '{felt}' må højst være {MAX_TEGN} tegn.")
        renset[felt] = vaerdi.strip()

    renset["pris_kr"] = valider_pris(data.get("pris_kr"))
    try:
        renset["forventet_dato"] = date.fromisoformat(
            data.get("forventet_dato")
        ).isoformat()
    except (TypeError, ValueError):
        raise UgyldigtInput("Datoen skal skrives som ÅÅÅÅ-MM-DD.") from None
    return renset


def tilfoej_historik(
    db: sqlite3.Connection, sag_id: int, haendelse: str, pris_kr: int | None = None
) -> None:
    """Gem, hvad der skete. Prisen er med, når den har betydning for aftalen."""
    tidspunkt = datetime.now(UTC).isoformat(timespec="seconds")
    db.execute(
        """
        INSERT INTO historik (sag_id, haendelse, tidspunkt, pris_kr)
        VALUES (?, ?, ?, ?)
        """,
        (sag_id, haendelse, tidspunkt, pris_kr),
    )


def opret_sag(db: sqlite3.Connection, data: dict[str, Any]) -> dict[str, Any]:
    felter = valider_sag(data)
    felter["kode"] = secrets.token_urlsafe(32)
    felter["status"] = Status.MODTAGET.value
    # "with db" gemmer begge ændringer samlet eller ruller begge tilbage.
    with db:
        resultat = db.execute(
            """
            INSERT INTO sager (kode, kundenavn, telefon, smykke, skader, arbejde,
                               pris_kr, forventet_dato, status)
            VALUES (:kode, :kundenavn, :telefon, :smykke, :skader, :arbejde,
                    :pris_kr, :forventet_dato, :status)
            """,
            felter,
        )
        sag_id = resultat.lastrowid
        tilfoej_historik(db, sag_id, Status.MODTAGET, felter["pris_kr"])
    return hent_sag(db, sag_id)


def hent_sag(db: sqlite3.Connection, sag_id: int) -> dict[str, Any]:
    raekke = db.execute("SELECT * FROM sager WHERE id = ?", (sag_id,)).fetchone()
    if raekke is None:
        raise IkkeFundet("Sagen findes ikke.")
    historik = db.execute(
        """
        SELECT haendelse, tidspunkt, pris_kr FROM historik
        WHERE sag_id = ? ORDER BY id
        """,
        (sag_id,),
    ).fetchall()
    return {**dict(raekke), "historik": [dict(linje) for linje in historik]}


def find_sager(
    db: sqlite3.Connection, soeg: str = "", status: str = ""
) -> list[dict[str, Any]]:
    """Find sager, nyeste først. Tomme filtre giver alle sager."""
    if status and status not in list(Status):
        raise UgyldigtInput("Ukendt status.")
    raekker = db.execute(
        """
        SELECT * FROM sager
        WHERE (:status = '' OR status = :status)
          AND (instr(smaa_bogstaver(kundenavn), :soeg) > 0
               OR instr(telefon, :soeg) > 0
               OR instr(smaa_bogstaver(smykke), :soeg) > 0)
        ORDER BY id DESC
        """,
        {"status": status, "soeg": soeg.strip().lower()},
    ).fetchall()
    return [dict(raekke) for raekke in raekker]


def skift_status(db: sqlite3.Connection, sag_id: int, ny_status: Any) -> dict[str, Any]:
    if ny_status not in list(Status):
        raise UgyldigtInput("Ukendt status.")
    sag = hent_sag(db, sag_id)
    if NAESTE_STATUS.get(sag["status"]) != ny_status:
        raise RegelBrudt(f"Sagen kan ikke gå fra '{sag['status']}' til '{ny_status}'.")
    if ny_status == Status.I_GANG and sag["kundesvar"] != "godkendt":
        raise RegelBrudt("Kunden skal godkende prisen, før arbejdet går i gang.")
    with db:
        # Den gamle tilstand står i WHERE, så to samtidige klik ikke begge lykkes.
        # IS bruges, fordi kundesvar kan være NULL, og NULL = NULL ikke er sandt.
        resultat = db.execute(
            """
            UPDATE sager SET status = ?
            WHERE id = ? AND status = ? AND kundesvar IS ?
            """,
            (ny_status, sag_id, sag["status"], sag["kundesvar"]),
        )
        if resultat.rowcount == 0:
            raise RegelBrudt("Sagen er lige blevet ændret. Prøv igen.")
        tilfoej_historik(db, sag_id, ny_status)
    return hent_sag(db, sag_id)


def ret_pris(db: sqlite3.Connection, sag_id: int, ny_pris: Any) -> dict[str, Any]:
    """Ret prisen. Kunden skal godkende den nye pris, før arbejdet kan fortsætte."""
    pris = valider_pris(ny_pris)
    sag = hent_sag(db, sag_id)
    if sag["status"] not in KAN_RETTE_PRIS:
        raise RegelBrudt("Prisen kan ikke ændres, når smykket er klar.")
    if pris == sag["pris_kr"]:
        raise UgyldigtInput("Den nye pris er den samme som den gamle.")
    # Er arbejdet i gang, sættes det på pause, til kunden har svaret.
    ny_status = Status.AFVENTER if sag["status"] == Status.I_GANG else sag["status"]
    with db:
        resultat = db.execute(
            """
            UPDATE sager SET pris_kr = ?, status = ?, kundesvar = NULL
            WHERE id = ? AND status = ? AND pris_kr = ?
            """,
            (pris, ny_status, sag_id, sag["status"], sag["pris_kr"]),
        )
        if resultat.rowcount == 0:
            raise RegelBrudt("Sagen er lige blevet ændret. Prøv igen.")
        tilfoej_historik(db, sag_id, "pris_aendret", pris)
        if ny_status != sag["status"]:
            tilfoej_historik(db, sag_id, ny_status)
    return hent_sag(db, sag_id)


def slet_sag(db: sqlite3.Connection, sag_id: int) -> None:
    """Slet sagen og dens historik. Kun udleverede sager må slettes."""
    if hent_sag(db, sag_id)["status"] != Status.UDLEVERET:
        raise RegelBrudt("Kun udleverede sager kan slettes.")
    with db:
        db.execute("DELETE FROM sager WHERE id = ?", (sag_id,))


def hent_til_kunde(db: sqlite3.Connection, kode: str) -> dict[str, Any]:
    """Returnér kun det, kunden skal se. Navn og telefon er ikke med."""
    raekke = db.execute(
        """
        SELECT id, smykke, skader, arbejde, pris_kr, forventet_dato, status, kundesvar
        FROM sager WHERE kode = ?
        """,
        (kode,),
    ).fetchone()
    if raekke is None:
        raise IkkeFundet("Sagen findes ikke.")
    return dict(raekke)


def gem_kundesvar(
    db: sqlite3.Connection, kode: str, godkendt: bool | None, set_pris: int | None
) -> None:
    """Gem kundens svar på den pris, kunden så. Hver pris kan besvares én gang."""
    if godkendt is None:
        raise UgyldigtInput("Vælg, om du vil godkende eller afvise prisen.")
    sag = hent_til_kunde(db, kode)
    svar = "godkendt" if godkendt else "afvist"
    if set_pris != sag["pris_kr"]:
        raise RegelBrudt("Prisen er ændret. Se den nye pris, før du svarer.")
    # Ved et nej stopper arbejdet, og smykket er derfor klar til afhentning.
    ny_status = Status.AFVENTER if godkendt else Status.KLAR
    with db:
        resultat = db.execute(
            """
            UPDATE sager SET kundesvar = ?, status = ?
            WHERE id = ? AND status = ? AND kundesvar IS NULL AND pris_kr = ?
            """,
            (svar, ny_status, sag["id"], Status.AFVENTER, set_pris),
        )
        if resultat.rowcount == 0:
            raise RegelBrudt("Prisen kan ikke besvares nu.")
        tilfoej_historik(db, sag["id"], f"pris_{svar}", set_pris)
        if not godkendt:
            tilfoej_historik(db, sag["id"], Status.KLAR)
