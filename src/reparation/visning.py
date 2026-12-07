"""Tekster og formater, som både butikkens og kundens side bruger."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from reparation.sager import Status

DANSK_TID = ZoneInfo("Europe/Copenhagen")

TEKSTER = {
    Status.MODTAGET: "Modtaget",
    Status.AFVENTER: "Afventer godkendelse",
    Status.I_GANG: "I gang",
    Status.KLAR: "Klar til afhentning",
    Status.UDLEVERET: "Udleveret",
    "pris_aendret": "Prisen blev ændret",
    "pris_godkendt": "Kunden godkendte prisen",
    "pris_afvist": "Kunden afviste prisen",
}


def vis_status(status: str, kundesvar: str | None) -> str:
    """En godkendt sag venter på butikken og ikke længere på kunden."""
    if status == Status.AFVENTER and kundesvar == "godkendt":
        return "Pris godkendt"
    return TEKSTER[status]


def vis_pris(kroner: int) -> str:
    return f"{kroner:,} kr.".replace(",", ".")


def vis_dato(tekst: str) -> str:
    return date.fromisoformat(tekst).strftime("%d.%m.%Y")


def vis_tidspunkt(tekst: str) -> str:
    """Databasen gemmer UTC. Brugeren skal se dansk tid."""
    tidspunkt = datetime.fromisoformat(tekst).astimezone(DANSK_TID)
    return tidspunkt.strftime("%d.%m.%Y %H:%M")


def forklar_status(status: str, kundesvar: str | None) -> str:
    """Forklar kunden, hvad der sker nu."""
    if status == Status.AFVENTER:
        if kundesvar == "godkendt":
            return "Tak, du har godkendt prisen. Vi arbejder snart videre."
        return "Vi arbejder først videre, når du har godkendt prisen."
    if status == Status.KLAR and kundesvar == "afvist":
        return "Du har afvist prisen. Vi laver ikke mere, og smykket kan hentes."
    return {
        Status.MODTAGET: "Vi har modtaget dit smykke.",
        Status.I_GANG: "Vi arbejder på dit smykke.",
        Status.KLAR: "Dit smykke er færdigt og kan hentes.",
        Status.UDLEVERET: "Smykket er udleveret.",
    }[status]
