# Reparationsstyring til guldsmede

Et enkelt, dansk system til små guldsmede. Butikken registrerer reparationer,
og kunden følger sagen og godkender prisen via et hemmeligt link, før arbejdet
går i gang.

## Hvorfor?

**Problemet.** En guldsmed i min familie er træt af papirarbejde og oplever nogle
gange uenighed om prisen på reparationer. Appen samler sagerne ét sted og gemmer,
hvilken pris kunden har godkendt.

**Det findes i forvejen.** RepairDesk og RepairTracker findes som apps til
Shopify, og PrismaNote samler reparationer, kasse og lager i ét system. Denne app
er til den lille butik, der kun mangler reparationsdelen og ikke vil skifte
system. Den er på dansk, og prisen er det centrale: Arbejdet kan ikke sættes i
gang, før kunden har godkendt den, og en ny pris skal godkendes igen. Historikken
viser, hvad der blev aftalt og hvornår.

**Valg af teknologi**

| Valg | Hvorfor | Alternativ |
|---|---|---|
| Flask | Samler regler og data ét sted, som både butikken og kunden bruger | FastAPI |
| Streamlit | Butikkens sider kan skrives i Python uden JavaScript | React |
| HTML-skabeloner i Flask | Kunden får en enkel side til telefonen uden login | Endnu en Streamlit-app |
| SQLite | Én fil og ingen databaseserver. Det er nok til én butik | PostgreSQL, hvis mange skal skrive samtidig |
| Waitress | Flasks egen server er kun til udvikling | Gunicorn, som ikke kører på Windows |
| Docker Compose | Hele appen starter med én kommando og ens på alle maskiner | Installere og starte delene hver for sig |

**Valgt fra.** SMS, betaling, lager og flere butikker er ikke med. Butikken sender
selv linket til kunden. Det holder appen enkel og begrænser, hvor mange
persondata den gemmer.

## Kom i gang med Docker

Du skal have [Docker](https://docs.docker.com/get-started/get-docker/) installeret
og startet.

1. Kopiér `.env.example` til `.env`
2. Lav en nøgle, og indsæt den som `API_KEY` i `.env`:
   `docker run --rm python:3.12-slim python -c "import secrets; print(secrets.token_urlsafe(32))"`
3. Vælg et kodeord til butikken på mindst 12 tegn, og indsæt det som
   `BUTIK_KODEORD` i `.env`
4. Byg og start appen: `docker compose up -d --build --wait`
5. Åbn <http://localhost:8501>, og log ind med det kodeord, du skrev som
   `BUTIK_KODEORD` i `.env`

Åbn en sag for at finde linket til kunden. Linket begynder med `OFFENTLIG_URL`
fra `.env`. Som standard kan både butikkens og kundens side kun åbnes på den
computer, appen kører på. Skal kunder bruge linket, skal appen ligge på en server
bag en proxy med HTTPS.

| Kommando | Formål |
|---|---|
| `docker compose ps` | Se, om appen kører |
| `docker compose logs` | Se fejl |
| `docker compose down` | Stop appen. Sagerne bliver gemt |
| `docker compose down -v` | Stop appen, og **slet alle sager** |

## Udvikling uden Docker

Du skal have [uv](https://docs.astral.sh/uv/) installeret og have udfyldt `.env`
som ovenfor. Stop Docker-udgaven først, da den bruger de samme porte.

1. Hent pakkerne: `uv sync`
2. Start API'et: `uv run python -m flask --app reparation.api run`
3. Start butikkens sider i en ny terminal:
   `uv run python -m streamlit run src/reparation/butik.py`

Her ligger sagerne i `reparation.db`. Docker har sin egen database.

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
| `src/reparation/butik.css` | Finpudsning af butikkens udseende |
| `.streamlit/config.toml` | Farver og indstillinger til Streamlit |
| `tests/test_api.py` | Test af API'et og reglerne |
| `tests/test_butik.py` | Test af butikkens sider og klienten |
| `Dockerfile` | Opskriften på det image, begge containere bruger |
| `compose.yaml` | Starter API'et og butikkens sider sammen |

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
