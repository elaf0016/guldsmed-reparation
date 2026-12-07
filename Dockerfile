FROM python:3.12-slim

# Hent uv fra det officielle image. Versionen er låst, så alle bygger ens.
COPY --from=ghcr.io/astral-sh/uv:0.12.7 /uv /bin/uv

# Brug imagets egen Python, og kopiér pakkerne i stedet for at linke til cachen.
ENV UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Pakkerne installeres før koden. Så genbruger Docker laget, når kun koden ændres.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-cache

COPY README.md ./
COPY .streamlit ./.streamlit
COPY src ./src
RUN uv sync --locked --no-dev --no-cache

# Appen kører som en almindelig bruger, der kun må skrive i sin egen mappe og /data.
RUN useradd --create-home app && mkdir /data && chown app /data
USER app

EXPOSE 5000 8501
CMD ["waitress-serve", "--listen=0.0.0.0:5000", "--call", "reparation.api:create_app"]
