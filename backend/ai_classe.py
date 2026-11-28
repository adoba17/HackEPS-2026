# Propietari: P2 — IA de final de classe i classes adaptades (v2.1, SPEC §5.9 i §6D/§6E).
"""Resum de final de classe (general i per alumne) i proposta de classe adaptada.

Regla de sempre: l'SQL compta, la IA interpreta i el professor decideix. Totes les
funcions tenen un pla B determinista construït amb estadístiques + catalogo.json,
i tot el que arriba de la IA es valida (noms de la classe, lliçons existents,
receptes muntades amb plantilles i comprovades amb el motor).
"""

from __future__ import annotations

import json

import core.motor as motor
from backend import ai, estadisticas, plantillas

_SISTEMA_RESUM = """Ets l'assistent d'un professor de programació d'alumnes de 12 a 16 anys. La classe ha acabat.
Amb NOMÉS les dades donades, escriu en català, frases curtes i to proper:
- un resum general de la classe i on s'ha fallat més;
- per a cada alumne: resum, punts forts, dificultats i una recomanació concreta.
Són suggeriments per ajudar el professor a DECIDIR; no inventis números ni alumnes.
Respon només JSON: {"general": {"resum": str, "recomanacions": [str]}, "alumnos": [{"nombre": str, "resum": str, "punts_forts": str, "dificultats": str, "recomanacio": str}]}"""

_SISTEMA_ADAPTADA = """Dissenyes una classe de reforç per a UN alumne de 12 a 16 anys que s'ha encallat.
Només pots triar paràmetres de les plantilles donades (valors permesos a la llista). No escriguis receptes.
Comença fàcil i després transfereix el concepte a un altre tema. Català, frases curtes.
Respon només JSON: {"titol": str, "motiu": str, "receptes": [{"plantilla": str, "tema": str, ...paràmetres permesos}]} amb 2 o 3 receptes."""


# --- Dades de la classe (SQL) ------------------------------------------------------

def _titol_recepta(receta_id: str) -> str:
    try:
        r = motor.obtener_receta(receta_id)
    except KeyError:
        return receta_id
    return f"{r['titulo']} · nivell {r['nivel']}"


def datos_clase(class_code: str, lecciones: list[str]) -> dict:
    """Agregats per alumne i de la classe (cap text lliure dels alumnes)."""
    catalogo = ai.cargar_catalogo()
    recetas_dia = []
    for leccion_id in lecciones:
        try:
            recetas_dia += motor.obtener_leccion(leccion_id)["recetas"]
        except KeyError:
            continue
    encallats = {a["alumno_id"] for a in estadisticas.atascados(class_code)}
    avancats = {a["alumno_id"] for a in estadisticas.avanzados(class_code)}

    alumnos, per_recepta = [], {}
    for fila in estadisticas.alumnos_tabla(class_code):
        historial = estadisticas.historial_alumno(fila["id"], limite=10000)
        conceptes: dict[str, int] = {}
        for h in historial:
            stats = per_recepta.setdefault(h["receta_id"], {"intents": 0, "errors": 0})
            stats["intents"] += 1
            stats["errors"] += 0 if h["correcto"] else 1
            if h["concepto_erroneo"]:
                conceptes[h["concepto_erroneo"]] = conceptes.get(h["concepto_erroneo"], 0) + 1
        fets = {h["receta_id"] for h in historial if h["correcto"]}
        top = max(conceptes, key=conceptes.get) if conceptes else None
        alumnos.append({
            "id": fila["id"], "nombre": fila["nombre"],
            "intents": fila["intentos"], "encerts": fila["aciertos"], "pistes": fila["pistas"],
            "nivells_superats": len(fets & set(recetas_dia)), "nivells_total": len(recetas_dia),
            "conceptes": {catalogo.get(c, {}).get("nombre", c): n for c, n in conceptes.items()},
            "concepto_top": top, "encallat": fila["id"] in encallats, "avancat": fila["id"] in avancats,
        })
    receptes = sorted(
        ({"receta_id": r, "titol": _titol_recepta(r), **s, "taxa_error": round(s["errors"] / s["intents"], 2)}
         for r, s in per_recepta.items() if s["intents"]),
        key=lambda x: -x["taxa_error"],
    )
    return {"alumnos": alumnos, "conceptos": estadisticas.conceptos_por_alumnos(class_code),
            "receptes": receptes, "lecciones": lecciones}


# --- Resum de final de classe ------------------------------------------------------

def _lliçons_seguents(datos: dict) -> list[str]:
    """La lliçó del concepte que més falla i la primera lliçó encara no feta."""
    totes = [l["id"] for l in motor.cargar_lecciones()["lecciones"]]
    catalogo = ai.cargar_catalogo()
    recomanades = []
    for c in datos["conceptos"][:2]:
        refuerzo = catalogo.get(c["concepto"], {}).get("receta_refuerzo")
        leccion = motor.leccion_de_receta(refuerzo) if refuerzo else None
        if leccion and leccion["id"] not in recomanades:
            recomanades.append(leccion["id"])
    seguent = next((l for l in totes if l not in datos["lecciones"]), None)
    if seguent and seguent not in recomanades:
        recomanades.append(seguent)
    return recomanades[:3]


def _resum_fallback(datos: dict) -> dict:
    catalogo = ai.cargar_catalogo()
    total_intents = sum(a["intents"] for a in datos["alumnos"])
    total_encerts = sum(a["encerts"] for a in datos["alumnos"])
    encert = round(total_encerts / total_intents * 100) if total_intents else 0
    on_falla = []
    for c in datos["conceptos"][:4]:
        entrada = catalogo.get(c["concepto"], {})
        on_falla.append({"concepto": c["concepto"], "nombre": c["nombre"], "n_alumnos": c["n_alumnos"],
                         "explicacio": entrada.get("descripcion_profesor", ""),
                         "idea_pizarra": entrada.get("idea_pizarra", "")})
    recomanacions = [f"Repassar «{f['nombre']}» a la pissarra: {f['idea_pizarra']}" for f in on_falla[:2]]
    encallats = [a["nombre"] for a in datos["alumnos"] if a["encallat"]]
    if encallats:
        recomanacions.append("Proposar una classe adaptada a: " + ", ".join(encallats) + ".")
    general = {
        "resum": (f"{len(datos['alumnos'])} alumnes, {total_intents} intents i un {encert}% d'encert."
                  + (f" On més s'ha fallat: {on_falla[0]['nombre'].lower()}." if on_falla else " Gairebé no hi ha hagut errors.")),
        "encert": encert, "on_falla": on_falla, "receptes_dificils": datos["receptes"][:3],
        "recomanacions": recomanacions, "lliçons_seguents": _lliçons_seguents(datos),
    }
    alumnos = []
    for a in datos["alumnos"]:
        nom_top = catalogo.get(a["concepto_top"], {}).get("nombre") if a["concepto_top"] else None
        if a["encallat"]:
            recomanacio = f"Està encallat/da: proposa-li una classe adaptada sobre «{nom_top or 'el concepte del dia'}»."
        elif a["avancat"]:
            recomanacio = "Va molt bé: pot ajudar un company o avançar a la lliçó següent."
        elif nom_top:
            recomanacio = f"Practicar «{nom_top}» amb una recepta de reforç."
        elif a["intents"] == 0:
            recomanacio = "No ha cuinat cap recepta: comprova que pot entrar a la classe."
        else:
            recomanacio = "Continuar amb el ritme de la classe."
        alumnos.append({
            "id": a["id"], "nombre": a["nombre"], "encallat": a["encallat"], "avancat": a["avancat"],
            "concepto_top": a["concepto_top"],
            "resum": (f"{a['intents']} intents, {a['encerts']} encerts i {a['pistes']} pistes. "
                      f"Ha superat {a['nivells_superats']} de {a['nivells_total']} nivells."),
            "punts_forts": ("Ha superat tots els nivells del dia." if a["nivells_total"] and
                            a["nivells_superats"] == a["nivells_total"]
                            else ("Encerta sense demanar gaires pistes." if a["encerts"] and a["pistes"] <= 1 else "—")),
            "dificultats": ", ".join(a["conceptes"]) or "Cap error destacat.",
            "recomanacio": recomanacio,
        })
    return {"general": general, "alumnos": alumnos}


def _text(valor, maxim: int = 400) -> str | None:
    return valor.strip()[:maxim] if isinstance(valor, str) and valor.strip() else None


def generar_resumen_clase(class_code: str, lecciones: list[str]) -> tuple[dict, str]:
    """Resum de final de classe. Retorna (resum, origen 'ia'/'fallback')."""
    datos = datos_clase(class_code, lecciones)
    resum = _resum_fallback(datos)
    cliente = ai._cliente()
    if cliente is None or not datos["alumnos"]:
        return resum, "fallback"
    try:
        entrada = {"alumnos": [{k: a[k] for k in ("nombre", "intents", "encerts", "pistes", "nivells_superats",
                                                   "nivells_total", "conceptes", "encallat", "avancat")}
                               for a in datos["alumnos"]],
                   "conceptes_classe": [{"nom": c["nombre"], "n_alumnes": c["n_alumnos"]} for c in datos["conceptos"]],
                   "receptes_dificils": datos["receptes"][:5]}
        respuesta = ai._json_ia(cliente, _SISTEMA_RESUM, json.dumps(entrada, ensure_ascii=False))
    except Exception:
        return resum, "fallback"
    general = respuesta.get("general") if isinstance(respuesta.get("general"), dict) else {}
    if _text(general.get("resum")):
        resum["general"]["resum"] = _text(general["resum"], 600)
    recs = [r for r in (_text(x, 300) for x in general.get("recomanacions") or []) if r]
    if recs:
        resum["general"]["recomanacions"] = recs[:5]
    per_nom = {a["nombre"]: a for a in resum["alumnos"]}
    for item in respuesta.get("alumnos") or []:
        if isinstance(item, dict) and item.get("nombre") in per_nom:  # només alumnes de la classe
            for camp in ("resum", "punts_forts", "dificultats", "recomanacio"):
                if _text(item.get(camp)):
                    per_nom[item["nombre"]][camp] = _text(item[camp])
    return resum, "ia"


# --- Classe adaptada ---------------------------------------------------------------

def _params_fallback(plantilla: str, concepto: str | None, i: int) -> dict:
    temas = {"bucle_completar": list(plantillas.TEMAS_BUCLE), "sequencia_ordenar": list(plantillas.TEMAS_SECUENCIA),
             "funcio_completar": list(plantillas.TEMAS_FUNCION),
             "condicio_completar": list(plantillas.TEMAS_CONDICION)}[plantilla]
    params = {"tema": temas[i % len(temas)]}
    if plantilla == "bucle_completar":
        params["veces"] = [2, 5, 3][i % 3] if concepto == "BUCLE_DE_MAS" else [3, 4, 6][i % 3]
    return params


def _concepto_principal(alumno_id: int) -> str | None:
    conta: dict[str, int] = {}
    for h in estadisticas.historial_alumno(alumno_id, limite=10000):
        if h["concepto_erroneo"]:
            conta[h["concepto_erroneo"]] = conta.get(h["concepto_erroneo"], 0) + 1
    return max(conta, key=conta.get) if conta else None


def proponer_clase_adaptada(alumno: dict, prefijo_id: str) -> tuple[dict, str]:
    """Proposta de classe adaptada per a un alumne. Retorna (proposta, origen).

    proposta = {"titol", "motiu", "concepto", "receptes": [recepta validada, ...]}
    Els ids de les receptes són f"{prefijo_id}_{n}".
    """
    catalogo = ai.cargar_catalogo()
    concepto = _concepto_principal(alumno["id"])
    plantilla = plantillas.PLANTILLA_PER_CONCEPTE.get(concepto, "bucle_completar")
    nom_concepte = catalogo.get(concepto, {}).get("nombre", "el concepte del dia")

    pedidos: list[dict] = []
    titol = f"Classe per a {alumno['nombre']}: {nom_concepte.lower()}"
    motiu = (f"{alumno['nombre']} falla sobretot en «{nom_concepte}». Tres receptes curtes del mateix concepte "
             f"en temes diferents, de més fàcil a transferir-ho.")
    origen = "fallback"

    cliente = ai._cliente()
    if cliente is not None:
        try:
            entrada = {
                "alumne": alumno["nombre"], "concepte": nom_concepte, "plantilla_recomanada": plantilla,
                "plantilles": {
                    "bucle_completar": {"tema": list(plantillas.TEMAS_BUCLE), "veces": "enter de 2 a 6"},
                    "sequencia_ordenar": {"tema": list(plantillas.TEMAS_SECUENCIA)},
                    "funcio_completar": {"tema": list(plantillas.TEMAS_FUNCION),
                                         "farcits": "2 valors de la llista del tema", "noms": plantillas.NOMS},
                    "condicio_completar": {"tema": list(plantillas.TEMAS_CONDICION), "noms": plantillas.NOMS},
                },
                "farcits_per_tema": {k: v["farcits"] for k, v in plantillas.TEMAS_FUNCION.items()},
            }
            respuesta = ai._json_ia(cliente, _SISTEMA_ADAPTADA, json.dumps(entrada, ensure_ascii=False))
            pedidos = [r for r in respuesta.get("receptes") or [] if isinstance(r, dict)][:3]
            titol = _text(respuesta.get("titol"), 80) or titol
            motiu = _text(respuesta.get("motiu"), 400) or motiu
            origen = "ia"
        except Exception:
            pedidos, origen = [], "fallback"

    receptes = []
    for i in range(3):
        pedido = pedidos[i] if i < len(pedidos) else None
        construida = None
        if pedido is not None:
            construida = plantillas.construir(pedido.get("plantilla"), pedido, f"{prefijo_id}_{i + 1}", nivel=i + 1)
        if construida is None:  # pla B per a aquesta recepta
            if pedido is not None:
                origen = "fallback" if not receptes else origen
            construida = plantillas.construir(plantilla, _params_fallback(plantilla, concepto, i),
                                              f"{prefijo_id}_{i + 1}", nivel=i + 1)
        if construida is not None:
            receta, correcta = construida
            receta["titulo"] = f"{receta['titulo']} (per a {alumno['nombre']})"
            receptes.append({**receta, "_solucion": correcta})
    return {"titol": titol, "motiu": motiu, "concepto": concepto, "plantilla": plantilla, "receptes": receptes}, origen
