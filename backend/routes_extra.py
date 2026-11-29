# Propietari: P3 — tutorial i veu del xef (v2.1, SPEC §5.9).
"""POST /api/tutorial/{clau} i GET /api/veu?text=...

Veu: proxy cap a ElevenLabs amb ELEVENLABS_API_KEY (només de l'entorn, en temps
d'execució; mai es llegeix .env des d'aquí). Sense clau, sense xarxa o amb error
respon 204 i el navegador fa servir la seva pròpia veu (Web Speech) com a pla B.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from collections import OrderedDict

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response

from backend import cuentas
from backend.routes_auth import cuenta_desde_cookies, usuario_desde_cookies

router = APIRouter()

TUTORIALS = ("alumno_inicio", "alumno_cocina", "profesor_dashboard", "profesor_clases")
MAX_TEXT = 400
_CACHE: OrderedDict[str, bytes] = OrderedDict()
_CACHE_MAX = 200
_PETICIONS: dict[int, list[float]] = {}
_LIMIT_PER_MINUT = 20


@router.post("/api/tutorial/{clau}")
def tutorial_vist(clau: str, request: Request) -> Response:
    """Marca el tutorial com a vist per al compte (sense compte no es desa res)."""
    if clau not in TUTORIALS:
        raise HTTPException(status_code=404, detail="Tutorial desconegut.")
    cuenta = cuenta_desde_cookies(request)
    if cuenta is not None:
        cuentas.marcar_tutorial(cuenta["id"], clau)
    return Response(status_code=200, content="")


def _massa_peticions(usuario_id: int) -> bool:
    ara = time.monotonic()
    recents = [t for t in _PETICIONS.get(usuario_id, []) if ara - t < 60]
    recents.append(ara)
    _PETICIONS[usuario_id] = recents
    return len(recents) > _LIMIT_PER_MINUT


def _elevenlabs(text: str) -> bytes | None:
    clau = os.environ.get("ELEVENLABS_API_KEY")
    if not clau:
        return None
    veu = os.environ.get("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM")
    model = os.environ.get("ELEVENLABS_MODEL", "eleven_multilingual_v2")
    peticio = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{veu}?output_format=mp3_44100_128",
        data=json.dumps({"text": text, "model_id": model}).encode(),
        headers={"xi-api-key": clau, "Content-Type": "application/json", "Accept": "audio/mpeg"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(peticio, timeout=8) as resposta:  # noqa: S310 (URL fixa)
            return resposta.read()
    except (urllib.error.URLError, TimeoutError, OSError):
        return None


@router.get("/api/veu")
def veu(request: Request, text: str = Query("", max_length=1000)) -> Response:
    """Àudio MP3 amb la veu del xef, o 204 perquè el navegador faci servir la seva veu."""
    usuario = usuario_desde_cookies(request)
    if usuario is None:
        raise HTTPException(status_code=403, detail="Cal iniciar sessió.")
    text = " ".join(text.split())[:MAX_TEXT]
    if not text:
        return Response(status_code=204)
    if text in _CACHE:
        _CACHE.move_to_end(text)
        return Response(content=_CACHE[text], media_type="audio/mpeg")
    if _massa_peticions(usuario["id"]):
        return Response(status_code=204)
    audio = _elevenlabs(text)
    if not audio:
        return Response(status_code=204)
    _CACHE[text] = audio
    if len(_CACHE) > _CACHE_MAX:
        _CACHE.popitem(last=False)
    return Response(content=audio, media_type="audio/mpeg")
