# Cuina de Codi — instruccions per a Claude Code

App web (HackEPS 2026, repte JetBrains "No code / Low code"): l'alumnat aprèn programació cuinant receptes fetes amb blocs, i el professor veu en directe els errors de concepte de la classe i decideix què fer.

Pots modificar qualsevol fitxer del projecte. El que no es negocia són les regles de sota.

## Context: llegeix només el que calgui

`SPEC_UNIFICAT.md` és el contracte complet de l'equip. No el llegeixis sencer per defecte: obre només la secció que toca la tasca.

| Necessites | Secció del SPEC |
| :--- | :--- |
| Regles pedagògiques | 1 |
| Contingut, nivells, catàleg d'errors | 3 |
| Esquema de la BD | 5.1 (i 5.8 per a classes) |
| Format de `recetas.json` | 5.2 |
| Entrada i sortida de `ejecutar()` (frames) | 5.3 |
| Endpoints i rutes | 5.5 |
| Funcions públiques entre mòduls | 5.6 |
| Cookies, formularis, variables de plantilla, ids HTMX, SSE, CSS | 5.7 |
| IA: pistes, filtre, informe | 6 |

Si canvies un contracte (noms de rutes, camps, variables, events, codis del catàleg, esquema), **actualitza aquella secció del SPEC en el mateix canvi**.

## Ordres (Windows, PowerShell, des de l'arrel)

| Què | Ordre |
| :--- | :--- |
| Tests (ràpid) | `.venv\Scripts\python -m pytest -q -x` |
| Un fitxer de tests | `.venv\Scripts\python -m pytest -q tests/test_motor.py` |
| Servidor local | `.venv\Scripts\uvicorn backend.main:app --reload --port 8000` |
| Servidor a la xarxa | `.venv\Scripts\uvicorn backend.main:app --host 0.0.0.0 --port 8000` |
| BD de zero | aturar el servidor i esborrar `cuina.db` |
| Dades de demo | `POST /api/seed?class_code=3RB` |

Un sol worker d'Uvicorn (l'SSE és en memòria). Els tests HTTP fan servir `tests/asgi_client.py` (no hi ha `httpx`).

## Arquitectura

| Capa | On |
| :--- | :--- |
| Domini, lògica pura i determinista | `core/` (`motor.py`, `models.py`, `contenido/*.json`) |
| Aplicació | `backend/estadisticas.py`, `backend/ai.py`, `backend/seed.py` |
| Infraestructura | `backend/db.py`, `backend/bus.py` |
| Presentació | `backend/routes_*.py`, `templates/`, `static/` |

`core/` no importa res de `backend/`. L'SQL compta, la IA interpreta, el motor decideix.

## Regles que no es poden trencar

1. **Ensenyar, no resoldre.** Res del que arriba al navegador de l'alumne (HTML, CSS, atributs, JSON, ordre dels ids) pot revelar la solució. Les pistes i els missatges descriuen el que passa, mai com arreglar-ho.
2. **El servidor decideix.** Resultats de `core/motor.py`, pistes de `backend/ai.py`. El navegador només mostra i envia.
3. **El professor decideix.** La IA suggereix; tota proposta té Acceptar, Canviar i Descartar.
4. **IA amb pla B.** Tota crida a OpenAI té timeout i resposta sense xarxa. La demo ha de funcionar sense clau.
5. **`.env`:** mai el llegeixis ni el mostris. La clau només s'usa dins `backend/ai.py`.
6. **Stack:** Python ≥ 3.12, FastAPI, Jinja2, HTMX local, SQLite, `openai`. Res de React, npm ni CDNs. Dependències noves, només si ho demano.
7. **Git:** mai treballis a `main`. No facis commit, push ni merge si no t'ho demano.
8. Textos visibles en **català**.

## Flux de treball

1. **Entén:** llegeix el codi afectat i la secció del SPEC que toca. Per a tasques grans o que toquen diverses capes, fes servir el subagent `planificador`.
2. **Planifica:** si la tasca toca més de 2 fitxers, proposa un pla curt abans d'editar.
3. **Implementa en passos petits**, cada un amb el seu test.
4. **Verifica:** `pytest` en verd. Després llança **en paral·lel** `revisor` i `guardia-pedagogic` sobre el diff, i arregla el que trobin de gravetat alta.
5. **Informa:** què has canviat, què has provat, què no has pogut provar (per exemple, si no ho has vist al navegador) i què cal mirar.

Si un error no és evident, delega'l al subagent `depurador`. Si falten tests, al `tester`.

## Subagents (`.claude/agents/`)

| Subagent | Per a què | Edita? |
| :--- | :--- | :--- |
| `planificador` | Dissenyar canvis grans: quins fitxers, en quin ordre, riscos, tests | No |
| `revisor` | Revisar el diff: errors, contracte, seguretat, rendiment, simplicitat | No |
| `guardia-pedagogic` | Buscar fuites de la solució cap a l'alumne | No |
| `depurador` | Reproduir un error, trobar la causa arrel i arreglar-lo amb un test | Sí |
| `tester` | Escriure tests unitaris i de punta a punta | Només `tests/` |

Els que no editen es poden llançar en paral·lel. Dona'ls context concret (fitxers, objectiu, què s'ha canviat), perquè comencen sense la conversa.

## Bones pràctiques de codi

- Canvis mínims i llegibles. Reutilitza funcions existents abans de crear-ne de noves.
- Funcions petites, noms descriptius en castellà o català com la resta del codi.
- Consultes SQL parametritzades; res d'SQL amb f-strings.
- Res de `print` de depuració ni codi comentat al final.
- Si una cosa és difícil de fer bé, digues-ho abans de fer una solució fràgil.

## Coses que ja sabem

- Un hook executa `pytest` en acabar cada resposta si hi ha canvis; si falla, s'ha d'arreglar abans d'acabar.
- Per provar professor i alumne alhora: una finestra normal i una d'incògnit, o un altre dispositiu a la mateixa xarxa.
- `cuina.db`, `.venv/`, `.env`, `.idea/` i `*.egg-info/` són ignorats per Git.
