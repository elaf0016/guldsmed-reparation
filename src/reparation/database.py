"""Tabeller og forbindelse til SQLite."""

import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS sager (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kode TEXT NOT NULL UNIQUE,
    kundenavn TEXT NOT NULL,
    telefon TEXT NOT NULL,
    smykke TEXT NOT NULL,
    skader TEXT NOT NULL,
    arbejde TEXT NOT NULL,
    pris_kr INTEGER NOT NULL,
    forventet_dato TEXT NOT NULL,
    status TEXT NOT NULL,
    kundesvar TEXT
);

CREATE TABLE IF NOT EXISTS historik (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sag_id INTEGER NOT NULL REFERENCES sager(id) ON DELETE CASCADE,
    haendelse TEXT NOT NULL,
    tidspunkt TEXT NOT NULL,
    pris_kr INTEGER
);
"""


def forbind(sti: str) -> sqlite3.Connection:
    """Åbn databasen. Rækker kan læses med kolonnenavne."""
    db = sqlite3.connect(sti)
    db.row_factory = sqlite3.Row
    # SQLite håndhæver kun fremmednøgler, når det slås til per forbindelse.
    db.execute("PRAGMA foreign_keys = ON")
    # SQLites egen LOWER() kender ikke æ, ø og å, så vi bruger Pythons.
    db.create_function("smaa_bogstaver", 1, str.lower, deterministic=True)
    return db


def opret_tabeller(sti: str) -> None:
    """Opret tabellerne, og opdatér databaser fra den første version."""
    db = forbind(sti)
    try:
        db.executescript(SCHEMA)
        # CREATE TABLE IF NOT EXISTS ændrer ikke en tabel, der allerede findes.
        kolonner = [k["name"] for k in db.execute("PRAGMA table_info(historik)")]
        if "pris_kr" not in kolonner:
            db.execute("ALTER TABLE historik ADD COLUMN pris_kr INTEGER")
    finally:
        db.close()
