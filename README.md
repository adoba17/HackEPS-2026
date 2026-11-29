# Cuina de Codi

**HackEPS 2026 · repte JetBrains “No code / Low code”**

L'alumnat aprèn programació “cuinant” receptes fetes amb blocs: ordena passos,
completa forats, troba errors i arrossega blocs, sense escriure codi des de zero.
Mentrestant, el professor veu en directe quins conceptes fallen a la classe i
decideix què fer demà. La IA agrupa els errors i proposa; **no decideix mai**
(resum, pistes i reforços amb Acceptar, Canviar o Descartar).

> *Sense l'eina, el professor veu 25 pantalles. Amb ella veu 3 conceptes erronis i sap què fer demà.*

## Requisits

- Python **3.12 o superior**.
- Cap Node, ni npm, ni CDNs: HTMX, el CSS i el JavaScript són fitxers locals a `static/`.

## Arrencar l'aplicació

Des de l'arrel del repositori:

**Linux / macOS**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
uvicorn backend.main:app --reload --port 8000
```

**Windows (PowerShell)**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
.\.venv\Scripts\uvicorn backend.main:app --reload --port 8000
```

Obre <http://127.0.0.1:8000>. La base de dades SQLite (`cuina.db`) es crea sola
a l'arrencada i no es puja a Git.

## Preparar la demo (dades de la classe 3RB)

Amb el servidor en marxa, carrega els 12 alumnes, els intents i els comptes de demo:

```bash
curl -X POST "http://127.0.0.1:8000/api/seed?class_code=3RB"
```

És idempotent: es pot cridar tantes vegades com calgui. Després entra amb un
compte de demo (contrasenya **`cuina`** per a tothom):

| Rol | Usuari | Contrasenya | Codi de classe |
| :--- | :--- | :--- | :--- |
| Professor/a | `professor` | `cuina` | `3RB` |
| Alumne/a | `marc` | `cuina` | `3RB` |

Altres alumnes del seed: `julia`, `pol`, `aina`, `emma`, `sara`, `laia`, `pau`…
(la llista completa és a `backend/seed.py`). També es poden crear comptes nous
des de `/registre`.

**Guió per al jurat:** obre una finestra normal amb el compte de professor i una
d'incògnit amb el de `marc`. Al tauler del professor apareixen els errors agregats
de la classe; l'alumne pot cuinar, demanar pistes i veure el resultat animat. Les
novetats (intents, pistes, alumnes que s'uneixen) arriben per SSE; si falla, hi
ha polling com a pla B. **Uvicorn ha de córrer amb un sol worker** (l'SSE és en
memòria): no passis `--workers`.

## IA i claus (opcional)

La demo funciona **sense clau**. `OPENAI_API_KEY` i `ELEVENLABS_API_KEY` es
llegeixen de l'entorn (fitxer `.env` local, mai versionat) i només s'usen dins
`backend/ai.py` i `backend/routes_extra.py`. Si no hi ha xarxa o clau, les pistes
i l'informe de classe venen d'una resposta determinista i la veu del xef es desa
sense so. No cal configurar res per a la demo.

## Proves

```bash
.venv/bin/python -m pytest -q
```

A Windows: `.venv\Scripts\python -m pytest -q`.

Estat actual: **176 tests en verd**. També passen `python -m compileall -q
backend core tests` i `node --check static/app.js`.

Per reiniciar la demo del tot: atura el servidor, esborra `cuina.db` i torna a
arrencar; després crida un altre cop `POST /api/seed?class_code=3RB`.

## Estructura del projecte

| Directori | Contingut |
| :--- | :--- |
| `core/` | Motor determinista, models i contingut (`recetas.json`, `catalogo.json`, `lecciones.json`). No importa res de `backend/`. |
| `backend/` | Base de dades, routers HTTP/SSE, IA amb pla B, estadístiques i seed. |
| `templates/` | Vistes Jinja2 (alumne, professor, login) i macros SVG compartides. |
| `static/` | CSS, `app.js`, HTMX local i imatges opcionals. |
| `tests/` | Proves unitàries i de punta a punta amb client ASGI propi. |

El contracte complet (BD, endpoints, variables de plantilla, events SSE i regles
pedagògiques) és a `SPEC_UNIFICAT.md`; el registre de decisions de l'equip és a
`PROCESO.md`.

## Regles que es compleixen

- **Ensenyar, no resoldre:** cap missatge, pista ni atribut de l'HTML de l'alumne
  revela la solució; els errors mostren la conseqüència, no l'arreglament.
- **El servidor decideix:** el navegador només mostra i envia; el resultat ve de
  `core.motor.ejecutar()` i les pistes de `backend/ai.py`.
- **El professor decideix:** tota proposta de la IA es pot acceptar, canviar o
  descartar.
- Textos visibles en català.
