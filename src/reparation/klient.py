"""HTTP-klient, som butikkens sider bruger til at kalde API'et."""

from typing import Any

import httpx


class ApiFejl(Exception):
    """En fejl med en besked, der kan vises til brugeren."""


class Klient:
    def __init__(
        self, url: str, noegle: str, transport: httpx.BaseTransport | None = None
    ) -> None:
        self.url = url
        self.noegle = noegle
        # Test bruger transport til at kalde Flask direkte uden en server.
        self.transport = transport

    def _kald(self, metode: str, sti: str, **valg: Any) -> Any:
        """Send en request, og lav alle fejl om til ApiFejl."""
        try:
            with httpx.Client(
                base_url=self.url,
                headers={"Authorization": f"Bearer {self.noegle}"},
                timeout=5,
                transport=self.transport,
            ) as http:
                svar = http.request(metode, sti, **valg)
        except (httpx.RequestError, httpx.InvalidURL):
            raise ApiFejl(
                "Der er ingen forbindelse til serveren. Vent lidt, og prøv igen. "
                "Kontakt den, der driver systemet, hvis det fortsætter."
            ) from None

        if svar.status_code == 204:
            return None
        try:
            data = svar.json()
        except ValueError:
            raise ApiFejl("Serveren sendte et svar, der ikke kan læses.") from None
        if svar.is_success:
            return data
        besked = data.get("fejl") if isinstance(data, dict) else None
        raise ApiFejl(besked or "Der skete en fejl på serveren.")

    def opret_sag(self, felter: dict[str, Any]) -> dict[str, Any]:
        return self._kald("POST", "/api/sager", json=felter)

    def find_sager(self, soeg: str = "", status: str = "") -> list[dict[str, Any]]:
        return self._kald("GET", "/api/sager", params={"soeg": soeg, "status": status})

    def hent_sag(self, sag_id: int) -> dict[str, Any]:
        return self._kald("GET", f"/api/sager/{sag_id}")

    def skift_status(self, sag_id: int, status: str) -> dict[str, Any]:
        return self._kald(
            "PATCH", f"/api/sager/{sag_id}/status", json={"status": status}
        )

    def ret_pris(self, sag_id: int, pris_kr: int | None) -> dict[str, Any]:
        return self._kald(
            "PATCH", f"/api/sager/{sag_id}/pris", json={"pris_kr": pris_kr}
        )

    def slet_sag(self, sag_id: int) -> None:
        self._kald("DELETE", f"/api/sager/{sag_id}")
