"""Flask: butikkens API og kundens side."""

import hmac
import os
import sqlite3
from typing import Any

from dotenv import load_dotenv
from flask import (
    Flask,
    Response,
    abort,
    current_app,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from werkzeug.exceptions import HTTPException

from reparation import sager
from reparation.database import forbind, opret_tabeller
from reparation.visning import forklar_status, vis_dato, vis_pris, vis_status


def hent_db() -> sqlite3.Connection:
    """Genbrug den samme forbindelse gennem hele requesten."""
    if "db" not in g:
        g.db = forbind(current_app.config["DATABASE"])
    return g.db


def luk_db(_fejl: BaseException | None = None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def hent_json() -> dict[str, Any]:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise sager.UgyldigtInput("Send data som et JSON-objekt.")
    return data


def kraev_noegle() -> None:
    """Kør før hver request, og beskyt butikkens adresser."""
    if not request.path.startswith("/api/sager"):
        return
    forventet = f"Bearer {current_app.config['API_KEY']}"
    modtaget = request.headers.get("Authorization", "")
    # compare_digest tager lige lang tid, uanset hvor meget af nøglen der passer.
    if not hmac.compare_digest(modtaget.encode(), forventet.encode()):
        abort(401, "Forkert eller manglende API-nøgle.")


def lav_fejl(besked: str | None, kode: int) -> tuple[Response | str, int]:
    """Kunden får en HTML-side. Butikkens klient får JSON."""
    if request.path.startswith("/kunde/"):
        return render_template("fejl.html", besked=besked, kode=kode), kode
    return jsonify(fejl=besked), kode


def beskyt_kundens_side(svar: Response) -> Response:
    """Linket er hemmeligt, så det må ikke gemmes eller sendes videre."""
    if request.path.startswith("/kunde/"):
        svar.headers["Cache-Control"] = "no-store"
        svar.headers["Referrer-Policy"] = "no-referrer"
        # Tillad kun vores egen CSS, og forbyd scripts og visning i en ramme.
        svar.headers["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'self'; form-action 'self'; "
            "base-uri 'none'; frame-ancestors 'none'"
        )
    return svar


def create_app(config: dict[str, Any] | None = None) -> Flask:
    """Byg appen. Test sender deres egen config, ellers bruges .env."""
    load_dotenv()
    app = Flask(__name__)
    app.config["API_KEY"] = os.getenv("API_KEY", "")
    app.config["DATABASE"] = os.getenv("DATABASE", "reparation.db")
    app.config["MAX_CONTENT_LENGTH"] = 100_000
    app.config.update(config or {})
    if not app.config["API_KEY"]:
        raise RuntimeError("API_KEY mangler. Se .env.example.")

    opret_tabeller(app.config["DATABASE"])
    app.before_request(kraev_noegle)
    app.after_request(beskyt_kundens_side)
    app.teardown_appcontext(luk_db)

    @app.errorhandler(sager.UgyldigtInput)
    def ugyldigt_input(fejl: sager.UgyldigtInput) -> tuple[Response | str, int]:
        return lav_fejl(str(fejl), 400)

    @app.errorhandler(sager.IkkeFundet)
    def ikke_fundet(fejl: sager.IkkeFundet) -> tuple[Response | str, int]:
        return lav_fejl(str(fejl), 404)

    @app.errorhandler(sager.RegelBrudt)
    def regel_brudt(fejl: sager.RegelBrudt) -> tuple[Response | str, int]:
        return lav_fejl(str(fejl), 409)

    @app.errorhandler(HTTPException)
    def http_fejl(fejl: HTTPException) -> tuple[Response | str, int]:
        return lav_fejl(fejl.description, fejl.code or 500)

    @app.get("/health")
    def health() -> Response:
        return jsonify(status="ok")

    @app.post("/api/sager")
    def opret() -> tuple[Response, int]:
        return jsonify(sager.opret_sag(hent_db(), hent_json())), 201

    @app.get("/api/sager")
    def find() -> Response:
        soeg = request.args.get("soeg", "")
        status = request.args.get("status", "")
        return jsonify(sager.find_sager(hent_db(), soeg, status))

    @app.get("/api/sager/<int:sag_id>")
    def hent(sag_id: int) -> Response:
        return jsonify(sager.hent_sag(hent_db(), sag_id))

    @app.patch("/api/sager/<int:sag_id>/status")
    def skift(sag_id: int) -> Response:
        ny_status = hent_json().get("status")
        return jsonify(sager.skift_status(hent_db(), sag_id, ny_status))

    @app.patch("/api/sager/<int:sag_id>/pris")
    def ret_pris(sag_id: int) -> Response:
        return jsonify(sager.ret_pris(hent_db(), sag_id, hent_json().get("pris_kr")))

    @app.delete("/api/sager/<int:sag_id>")
    def slet(sag_id: int) -> tuple[str, int]:
        sager.slet_sag(hent_db(), sag_id)
        return "", 204

    @app.get("/kunde/<kode>")
    def kunde(kode: str) -> str:
        sag = sager.hent_til_kunde(hent_db(), kode)
        return render_template(
            "kunde.html",
            sag=sag,
            status=vis_status(sag["status"], sag["kundesvar"]),
            forklaring=forklar_status(sag["status"], sag["kundesvar"]),
            pris=vis_pris(sag["pris_kr"]),
            dato=vis_dato(sag["forventet_dato"]),
            kan_svare=sag["status"] == sager.Status.AFVENTER
            and sag["kundesvar"] is None,
        )

    @app.post("/kunde/<kode>")
    def kundesvar(kode: str) -> Response:
        godkendt = {"ja": True, "nej": False}.get(request.form.get("svar", ""))
        # Formularen sender den viste pris med. Den bliver None, hvis den mangler.
        set_pris = request.form.get("pris_kr", type=int)
        sager.gem_kundesvar(hent_db(), kode, godkendt, set_pris)
        # 303 får browseren til at hente siden igen med GET. Så sender en
        # genindlæsning ikke svaret en gang til.
        return redirect(url_for("kunde", kode=kode), code=303)

    return app
