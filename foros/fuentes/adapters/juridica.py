"""API documentada en https://juridica.ar/api/v1/openapi.json"""

from __future__ import annotations

from datetime import date

import requests
from django.conf import settings

from .base import Adaptador
from .base import FuenteError
from .base import Resultado


def _fecha(valor: str | None) -> date | None:
    try:
        return date.fromisoformat((valor or "")[:10])
    except ValueError:
        return None


class JuridicaAdapter(Adaptador):
    clave = "juridica"
    URL = "https://juridica.ar/api/v1/search"

    def buscar(self, q: str, limite: int = 20) -> list[Resultado]:
        api_key = getattr(settings, "JURIDICA_API_KEY", "")
        if not api_key:
            msg = "Falta JURIDICA_API_KEY"
            raise FuenteError(msg)
        url = getattr(settings, "JURIDICA_API_URL", self.URL) or self.URL
        try:
            r = requests.get(
                url,
                params={"q": q, "tipo": "todo", "limit": min(limite, 25)},
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=15,
            )
            r.raise_for_status()
            items = r.json()["results"]
            return [
                Resultado(
                    id_externo=str(i["uuid"]),
                    tipo=i.get("type") or "",
                    titulo=i.get("caratula") or i.get("titulo") or "",
                    resumen=i.get("texto") or "",
                    organismo=i.get("tribunal") or "",
                    fecha=_fecha(i.get("fecha")),
                    url=i.get("url") or "",
                )
                for i in items
            ]
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            msg = f"Jurídica no disponible: {exc}"
            raise FuenteError(msg) from exc
