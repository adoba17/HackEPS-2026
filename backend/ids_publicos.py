"""Ids opacs per a l'alumne: l'ordre dels ids no pot revelar la solució (§1).

Els blocs que rep el navegador s'anomenen `x1…` en l'ordre en què es mostren, les
peces `y1…` i els arranjaments `z1…` barrejats per hash: cap prefix no assenyala
la resposta correcta. Abans de cridar el motor es tradueix la resposta de l'alumne
als ids originals, així el motor, la BD i l'informe del professor continuen
fent servir els ids del contingut.
"""

from __future__ import annotations

import hashlib


def _descendents(blocs: list[dict]):
    for bloc in blocs:
        yield bloc
        yield from _descendents(bloc.get("hijos") or [])
        yield from _descendents(bloc.get("sino") or [])


def mapa_ids(receta: dict, alumno_id: int | str | None = None) -> dict[str, str]:
    """Mapa id original -> id visible, assignat en l'ordre de visualització.

    El salt de l'alumne fa que les peces i els arranjaments barrejats no tinguin
    la mateixa posició per a tothom: apuntar la resposta d'un company no serveix.
    """
    sal = f"{alumno_id}:" if alumno_id is not None else ""
    programa = receta.get("programa") or []
    if receta.get("tipo") == "ordenar" and receta.get("orden_inicial"):
        por_id = {b["id"]: b for b in programa}
        visibles = [por_id[i] for i in receta["orden_inicial"] if i in por_id]
    else:
        visibles = programa

    mapa: dict[str, str] = {}
    numero = 0

    def asignar(ident: str) -> None:
        nonlocal numero
        if ident not in mapa:
            numero += 1
            mapa[ident] = f"x{numero}"

    for bloc in visibles:
        asignar(bloc["id"])
    for bloc in _descendents(visibles):
        asignar(bloc["id"])
    # La recepta corregida de `depurar` té blocs que no surten al programa mostrat
    # (p. ex. b3s): també han de tenir id opac als frames del resultat.
    depurar = receta.get("depurar") or {}
    for bloc in _descendents(depurar.get("programa_corregido") or []):
        asignar(bloc["id"])

    piezas = receta.get("piezas") or []
    ordenadas = sorted(
        piezas,
        key=lambda p: hashlib.md5(f"{sal}{receta['id']}:{p['id']}".encode()).hexdigest(),
    )
    for numero, pieza in enumerate(ordenadas, 1):
        mapa[pieza["id"]] = f"y{numero}"

    # L'opció correcta dels arranjaments és sempre a1 al contingut: s'ha de
    # barrejar perquè triar la primera opció no sigui encertar automàticament.
    arreglos = sorted(
        depurar.get("arreglos") or [],
        key=lambda a: hashlib.md5(f"{sal}arreglo:{receta['id']}:{a['id']}".encode()).hexdigest(),
    )
    for numero, arreglo in enumerate(arreglos, 1):
        mapa[arreglo["id"]] = f"z{numero}"
    return mapa


def traducir(valor, mapa: dict[str, str]):
    """Substitueix recursivament els strings que siguin clau del mapa."""
    if isinstance(valor, dict):
        return {clave: traducir(contenido, mapa) for clave, contenido in valor.items()}
    if isinstance(valor, list):
        return [traducir(contenido, mapa) for contenido in valor]
    if isinstance(valor, str):
        return mapa.get(valor, valor)
    return valor


def visible(valor, mapa: dict[str, str]):
    """Original -> visible: el que rep el navegador."""
    return traducir(valor, mapa)


def originales(valor, mapa: dict[str, str]):
    """Visible -> original: el que reben el motor, la BD i el professor."""
    return traducir(valor, {v: k for k, v in mapa.items()})
