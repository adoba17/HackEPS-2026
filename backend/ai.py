# Propietari: P2 — pistes, diagnòstic i informe amb fallback (SPEC §6).
"""IA opcional: si no hi ha clau, xarxa o temps, retorna el pla B determinista.

La clau OPENAI_API_KEY només es llegeix de l'entorn en temps d'execució; aquest
mòdul mai obre el fitxer .env. Cap pista enviada a l'alumne pot revelar la
solució: tot passa pel filtre de la Secció 6.A.
"""

from __future__ import annotations

import json
import os
import re
import time
import unicodedata
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
CATALOGO_PATH = BASE_DIR / "core" / "contenido" / "catalogo.json"
MODELO = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
TIMEOUT = 8.0
TTL_INFORME = 60.0

_CACHE_INFORME: dict[str, tuple[float, dict]] = {}

_SISTEMA_PISTA = """Ets un xef amable que ensenya programació a alumnes de 12 a 16 anys. Les receptes són programes. Escriu en català, màxim 2 frases, to proper.
- Nivell 1: fes una pregunta que faci pensar en el que ha passat a la cuina.
- Nivell 2: digues en quin pas o línia s'ha de fixar, sense dir què canviar.
- Nivell 3: explica el concepte amb una analogia de la vida real amb UN NÚMERO DIFERENT del de la recepta.
Mai diguis quin bloc posar, quin número triar ni quina opció és la correcta. Mai repeteixis una pista anterior. Si l'alumne repeteix el mateix error (historial), planteja-ho d'una altra manera.
Respon només amb JSON: {"texto": "..."}."""

_SISTEMA_INFORME = """Ets l'assistent d'un professor de programació. Ajuda'l a DECIDIR, no decideixis per ell. Escriu suggeriments, mai ordres. Fes servir només les dades donades, no inventis números. Català, frases curtes. Per a cada problema: per què probablement passa i una idea per explicar-ho a la pissarra. Les idees de pissarra no han de fer servir els números de les receptes.
Respon només amb JSON amb les claus problema, necesitan_apoyo, pueden_avanzar i propuesta_refuerzo."""


def normalizar(texto: str) -> str:
    """Minúscules i sense accents: normalització del filtre de la Secció 6.A."""
    descompuesto = unicodedata.normalize("NFKD", str(texto or ""))
    sin_acentos = "".join(c for c in descompuesto if not unicodedata.combining(c))
    return sin_acentos.lower().strip()


def pasa_filtro(texto: str, receta: dict) -> bool:
    """Filtre anti-fuites obligatori per a qualsevol pista (IA o fallback)."""
    normalizado = normalizar(texto)
    if not normalizado or len(normalizado) > 280:
        return False
    frases = [parte for parte in re.split(r"[.!?]+", normalizado) if parte.strip()]
    if len(frases) > 2:
        return False
    return not any(
        normalizar(prohibida) in normalizado
        for prohibida in receta.get("prohibidas", [])
    )


def _fallback_pista(receta: dict, nivel_pista: int) -> dict:
    pistas = receta.get("pistas_fallback", [])
    indice = max(0, min(nivel_pista - 1, len(pistas) - 1))
    texto = pistas[indice] if pistas else "Fixa't en la recepta i torna-ho a mirar amb calma."
    return {"texto": texto, "origen": "fallback"}


def _cliente():
    """Crea el client d'OpenAI només si hi ha clau; falla en silenci."""
    try:
        import openai
    except ImportError:
        return None
    if not os.environ.get("OPENAI_API_KEY"):
        return None
    try:
        return openai.OpenAI(api_key=os.environ["OPENAI_API_KEY"], timeout=TIMEOUT)
    except Exception:
        return None


def _json_ia(cliente, sistema: str, usuario: str) -> dict:
    respuesta = cliente.chat.completions.create(
        model=MODELO,
        temperature=0.3,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": sistema},
            {"role": "user", "content": usuario},
        ],
    )
    contenido = respuesta.choices[0].message.content
    datos = json.loads(contenido)
    if not isinstance(datos, dict):
        raise ValueError("La IA no ha retornat un objecte JSON.")
    return datos


def _contexto_receta(receta: dict) -> dict:
    """Dades de la recepta sense respostes correctes ni regles (§1, regla 1)."""
    return {
        "id": receta.get("id"),
        "titulo": receta.get("titulo"),
        "nivel": receta.get("nivel"),
        "tipo": receta.get("tipo"),
        "enunciado": receta.get("enunciado"),
        "programa": [
            {"texto": bloque.get("texto", "")}
            for bloque in receta.get("programa", [])
        ],
    }


def generar_pista(
    receta: dict,
    respuesta: dict,
    resultado: Any,
    concepto_erroneo: str | None,
    nivel_pista: int,
    pistas_previas: list[str],
    historial: list[dict],
) -> dict:
    """Pista d'IA filtrada, o pista escrita a mà si la IA falla / filtra."""
    if nivel_pista not in (1, 2, 3):
        raise ValueError("El nivell de pista ha de ser 1, 2 o 3.")

    cliente = _cliente()
    if cliente is not None:
        try:
            datos = _json_ia(
                cliente,
                _SISTEMA_PISTA,
                json.dumps(
                    {
                        "receta": _contexto_receta(receta),
                        "respuesta": respuesta,
                        "resultado": resultado,
                        "concepto_erroneo": concepto_erroneo,
                        "nivel_pista": nivel_pista,
                        "pistas_previas": pistas_previas,
                        "historial_ultimos_5": historial[-5:],
                    },
                    ensure_ascii=False,
                ),
            )
            texto = str(datos.get("texto", "")).strip()
            if (
                pasa_filtro(texto, receta)
                and all(
                    normalizar(texto) != normalizar(anterior)
                    for anterior in pistas_previas
                )
            ):
                return {"texto": texto, "origen": "ia"}
        except Exception:
            pass
    return _fallback_pista(receta, nivel_pista)


def cargar_catalogo() -> dict:
    """Llegeix catalogo.json (fallback de l'informe)."""
    try:
        with CATALOGO_PATH.open(encoding="utf-8") as archivo:
            datos = json.load(archivo)
        return datos if isinstance(datos, dict) else {}
    except (OSError, ValueError):
        return {}


def _nombres(items: list[dict]) -> list[str]:
    nombres = []
    for item in items or []:
        nombre = item.get("nombre") if isinstance(item, dict) else str(item)
        if nombre and nombre not in nombres:
            nombres.append(nombre)
    return nombres


def _fallback_informe(
    estadisticas: list[dict],
    atascados: list[dict],
    avanzados: list[dict],
    recetas_disponibles: list[dict],
) -> dict:
    catalogo = cargar_catalogo()
    problemas = []
    for item in estadisticas or []:
        codigo = item.get("concepto")
        if not codigo:
            continue
        entrada = catalogo.get(codigo, {})
        problemas.append(
            {
                "concepto_erroneo": codigo,
                "alumnos": _nombres(item.get("alumnos", [])),
                "explicacion_probable": entrada.get("descripcion_profesor", ""),
                "idea_pizarra": entrada.get("idea_pizarra", ""),
            }
        )

    refuerzo = None
    ids_recetas = {
        r.get("id") if isinstance(r, dict) else r for r in recetas_disponibles or []
    }
    for item in estadisticas or []:
        candidato = catalogo.get(item.get("concepto"), {}).get("receta_refuerzo")
        if candidato and candidato in ids_recetas:
            refuerzo = {
                "grupo": _nombres(item.get("alumnos", [])),
                "receta_id": candidato,
                "motivo": "Practicar el concepte en una altra recepta.",
            }
            break

    return {
        "problemas": problemas,
        "necesitan_apoyo": _nombres(atascados),
        "pueden_avanzar": _nombres(avanzados),
        "propuesta_refuerzo": refuerzo,
    }


def _validar_informe(informe: dict, recetas_disponibles: list[dict], alumnos_clase: list[str]) -> dict:
    """Descarta noms que no són de la classe i receptes inexistents (§6.C)."""
    ids_recetas = {
        r.get("id") if isinstance(r, dict) else r for r in recetas_disponibles or []
    }
    permitidos = set(alumnos_clase)
    problemas = []
    for problema in informe.get("problemas", []):
        if not isinstance(problema, dict) or not problema.get("concepto_erroneo"):
            continue
        nombre_legitimos = [n for n in problema.get("alumnos", []) if n in permitidos]
        problemas.append({**problema, "alumnos": nombre_legitimos})

    propuesta = informe.get("propuesta_refuerzo")
    if not isinstance(propuesta, dict) or propuesta.get("receta_id") not in ids_recetas:
        propuesta = None
    else:
        propuesta = {
            **propuesta,
            "grupo": [n for n in propuesta.get("grupo", []) if n in permitidos],
        }
    return {
        "problemas": problemas,
        "necesitan_apoyo": [n for n in informe.get("necesitan_apoyo", []) if n in permitidos],
        "pueden_avanzar": [n for n in informe.get("pueden_avanzar", []) if n in permitidos],
        "propuesta_refuerzo": propuesta,
    }


def generar_informe_clase(
    estadisticas: list[dict],
    atascados: list[dict],
    avanzados: list[dict],
    recetas_disponibles: list[dict],
    *,
    class_code: str | None = None,
    alumnos_clase: list[str] | None = None,
) -> dict:
    """Informe per al professor: només interpreta dades agregades, 60 s en cau."""
    alumnos_permitidos = alumnos_clase or (
        _nombres(atascados) + _nombres(avanzados)
        + [n for item in estadisticas or [] for n in _nombres(item.get("alumnos", []))]
    )
    clave_cache = normalizar(class_code or json.dumps(
        [estadisticas, atascados, avanzados], ensure_ascii=False, sort_keys=True
    ))
    ahora = time.monotonic()
    guardado = _CACHE_INFORME.get(clave_cache)
    if guardado and ahora - guardado[0] < TTL_INFORME:
        return guardado[1]

    informe = None
    cliente = _cliente()
    if cliente is not None:
        try:
            datos = _json_ia(
                cliente,
                _SISTEMA_INFORME,
                json.dumps(
                    {
                        "estadisticas": estadisticas,
                        "atascados": atascados,
                        "avanzados": avanzados,
                        "recetas_disponibles": recetas_disponibles,
                    },
                    ensure_ascii=False,
                ),
            )
            informe = _validar_informe(datos, recetas_disponibles, alumnos_permitidos)
        except Exception:
            informe = None
    if informe is None:
        informe = _validar_informe(
            _fallback_informe(estadisticas, atascados, avanzados, recetas_disponibles),
            recetas_disponibles,
            alumnos_permitidos,
        )

    _CACHE_INFORME[clave_cache] = (ahora, informe)
    return informe
