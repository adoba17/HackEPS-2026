# Propietari: P2 — cues SSE per classe: publicar(), suscribir() (SPEC §5.6).
"""Bus en memòria d'events SSE, un per classe.

`publicar` es crida des d'endpoints síncrons (fil del threadpool) i `suscribir`
des d'un endpoint async (fil de l'esdeveniment). Per això cada cua recorda el
seu loop i s'hi escriu amb `call_soon_threadsafe`.
"""

from __future__ import annotations

import asyncio
import json
import threading
from dataclasses import dataclass, field

from typing import AsyncIterator


@dataclass(eq=False)
class _Suscriptor:
    queue: asyncio.Queue[str] = field(default_factory=asyncio.Queue)
    loop: asyncio.AbstractEventLoop = field(default_factory=asyncio.get_running_loop)


_SUSCRIPTORES: dict[str, set[_Suscriptor]] = {}
_LOCK = threading.Lock()


def publicar(class_code: str, evento: str, datos: dict) -> None:
    """Publica un event SSE per a tots els subscriptors d'una classe.

    Si no hi ha ningú escoltant, no fa res (la demo no depèn d'SSE).
    """
    mensaje = (
        f"event: {evento}\n"
        f"data: {json.dumps(datos, ensure_ascii=False)}\n\n"
    )
    with _LOCK:
        subscriptors = tuple(_SUSCRIPTORES.get(class_code, ()))
    for suscriptor in subscriptors:
        suscriptor.loop.call_soon_threadsafe(suscriptor.queue.put_nowait, mensaje)


async def suscribir(class_code: str) -> AsyncIterator[str]:
    """Generador de missatges SSE per a una classe (Secció 5.6)."""
    suscriptor = _Suscriptor()
    with _LOCK:
        _SUSCRIPTORES.setdefault(class_code, set()).add(suscriptor)
    try:
        while True:
            yield await suscriptor.queue.get()
    finally:
        with _LOCK:
            _SUSCRIPTORES.get(class_code, set()).discard(suscriptor)
