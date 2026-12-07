# Reparationsstyring til guldsmede

Et enkelt, dansk system til små guldsmede. Butikken registrerer reparationer,
og kunden følger sagen og godkender prisen via et hemmeligt link, før arbejdet
går i gang.

**Status:** Butikkens og kundens sider virker på egen computer. Docker og en
production-server mangler endnu.

## Kom i gang

Du skal have [uv](https://docs.astral.sh/uv/) installeret.

1. Hent pakkerne: `uv sync`
2. Kopiér `.env.example` til `.env`
3. Lav en nøgle, og indsæt den som `API_KEY` i `.env`:
   `uv run python -c "import secrets; print(secrets.token_urlsafe(32))"`
4. Vælg et kodeord til butikken på mindst 12 tegn, og indsæt det som `BUTIK_KODEORD` i `.env`
5. Start API'et: `uv run python -m flask --app reparation.api run`
6. Start butikkens sider i en ny terminal:
   `uv run python -m streamlit run src/reparation/butik.py`
7. Åbn <http://localhost:8501>, og log ind med kodeordet

Åbn en sag for at finde linket til kunden. Linket begynder med `OFFENTLIG_URL`
fra `.env` og virker kun på din egen computer, indtil appen ligger på en server.

## Opbygning

| Fil | Ansvar |
|---|---|
| `src/reparation/database.py` | Tabeller og forbindelse til SQLite |
| `src/reparation/sager.py` | Regler: validering, status og godkendelse |
| `src/reparation/api.py` | HTTP: butikkens API, kundens side og adgang |
| `src/reparation/visning.py` | Fælles tekster og formater |
| `src/reparation/templates/` | HTML til kundens side |
| `src/reparation/static/` | CSS til kundens side |
| `src/reparation/klient.py` | Kalder API'et med httpx og oversætter fejl |
| `src/reparation/butik.py` | Butikkens sider i Streamlit |
| `tests/test_api.py` | Test af API'et og reglerne |
| `tests/test_butik.py` | Test af butikkens sider og klienten |

Butikkens sider taler kun med API'et og aldrig direkte med databasen.

## Adresser

Butikkens adresser kræver headeren `Authorization: Bearer <API_KEY>`.

| Metode | Adresse | Hvem | Formål |
|---|---|---|---|
| GET | `/health` | Alle | Kører serveren? |
| POST | `/api/sager` | Butik | Opret sag |
| GET | `/api/sager?soeg=&status=` | Butik | Find sager |
| GET | `/api/sager/<id>` | Butik | Én sag med historik |
| PATCH | `/api/sager/<id>/status` | Butik | Skift status |
| PATCH | `/api/sager/<id>/pris` | Butik | Ret prisen |
| DELETE | `/api/sager/<id>` | Butik | Slet en udleveret sag og dens persondata |
| GET | `/kunde/<kode>` | Kunde | Se sagen |
| POST | `/kunde/<kode>` | Kunde | Godkend eller afvis prisen |

## Statusforløb

`modtaget → afventer_godkendelse → i_gang → klar → udleveret`

- En sag kan først komme `i_gang`, når kunden har godkendt prisen.
- Prisen kan rettes, indtil smykket er klar. Så skal kunden godkende igen, og er
  arbejdet i gang, går sagen tilbage til `afventer_godkendelse`.
- Kundens svar gælder kun den pris, kunden så på siden.
- Afviser kunden, går sagen direkte til `klar`, så smykket kan hentes.

## Test

```
uv run python -m pytest
uv run python -m ruff check
uv run python -m ruff format --check
```
