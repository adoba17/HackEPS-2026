# Especificació Unificada v2 — Cuina de Codi (HackEPS 2026 · Repte JetBrains)

> **Instrucció per als agents d'IA (JetBrains Air / Claude Code / Junie Lite):** Llegeix aquest document sencer abans d'escriure codi.
> 1. Respecta el contracte de la Secció 5 (BD, format de receptes, motor, formularis, endpoints, funcions públiques). Si creus que s'ha de canviar, **proposa-ho abans de fer-ho**.
> 2. Toca **només** els fitxers de la teva part (Secció 7).
> 3. No afegeixis dependències fora de la Secció 2 sense preguntar.
> 4. Mai llegeixis, mostris ni facis commit del fitxer `.env`.
> 5. Treballa en passos petits: una pantalla o una funció per tasca, i comprova-la abans de continuar.
> 6. Cap text que vegi l'alumne pot revelar la solució (Secció 1, regla 1).

---

## 0. Què ha canviat respecte a la v1

| Canvi | Motiu |
| :--- | :--- |
| Afegit el **format exacte de `recetas.json`**, la sortida de `motor.ejecutar()` (`frames`) i el format del formulari d'intents (Secció 5) | Era el major risc d'integració entre P1, P2 i P3. |
| Nova **Secció 5.7**: cookies, camps de formularis, variables de cada plantilla, ids HTMX, events SSE i classes CSS | Que backend i vistes es puguin fer en paral·lel sense inventar noms. |
| Filtre de pistes basat en una llista `prohibidas` per recepta, **sense bloquejar números de línia** | A la v1 el filtre descartava les pistes de nivell 2, que han d'assenyalar una línia. |
| Analogia de la pista 3 amb **un altre número** (5, no 3) | A la v1 l'exemple regalava la resposta. |
| `main.py` només munta rutes; cada persona té el seu fitxer de rutes | Evitar conflictes de Git entre P2 i P4. |
| Dashboard amb **polling com a pla B** si SSE falla | La demo no pot dependre d'SSE. |
| La funció `generar_pista` rep l'**historial de l'alumne** (memòria) | Demostra memòria per alumne (criteri tècnic del jurat). |
| Les assignacions es **llegeixen de la BD** en carregar l'inici de l'alumne | No es perden si l'alumne no tenia la pàgina oberta. |
| P1 passa a ajudar P3 a partir de l'hora 6 | Equilibrar càrrega. |
| Recepta de reforç anomenada `batuts_2b` (abans `crepes_2b`) | Evitar confusió amb Crepes. |
| **v2.1 · Sistema de classes**: taula `clases`, el professor crea i inicia classes, els alumnes s'hi uneixen (Secció 5.8) | Un professor té diverses classes; ja no s'accepta qualsevol codi. |
| **v2.2 · Lliçons, comptes i IA de final de classe** (Secció 5.9): 4 lliçons triables, funcions amb paràmetres, condicions, arrossegar blocs, comptes amb contrasenya, resum de classe, classes adaptades, tutorial i veu | Ensenyar més conceptes de programació; el professor tria les lliçons i decideix sobre les propostes de la IA. |

---

## 1. Visió General i Regles Pedagògiques

**Cuina de Codi** és una aplicació web educativa (*no-code / low-code*) on l'alumnat aprèn conceptes de programació "cuinant" receptes fetes amb blocs, sense escriure codi des de zero. El professorat supervisa l'aula en directe per detectar malentesos comuns i adaptar l'activitat del dia següent.

**Frase de pitch:** *"Sense l'eina, el professor veu 25 pantalles. Amb ella veu 3 conceptes erronis i sap què fer demà."*

### Regles d'or (criteris del jurat)

1. **Ensenyar, no resoldre.**
   - Els errors mostren la **conseqüència** a la cuina ("La massa té grums"), mai com arreglar-ho.
   - Les pistes guien, però **mai** diuen quin bloc posar, quin número triar ni quina opció és la correcta.
   - Les pistes poden assenyalar **una línia** perquè l'alumne hi miri (nivell 2 de completar), però no la línia errònia del nivell 3 (depurar), que és l'objectiu de l'exercici.
   - Les analogies fan servir **números diferents** dels de la recepta.
    - Els ids que veu l'alumne són opacs: `x1…` per als blocs (en ordre de visualització), `y1…` per a les peces i `z1…` per als arranjaments, barrejats per hash amb el id de l'alumne com a salt. El seu ordre numèric no és l'ordre de la solució ni assenyala l'opció correcta, i la posició d'una resposta no és la mateixa per a tothom. La traducció als ids del contingut es fa al servidor (`backend/ids_publicos.py`), abans de cridar el motor i de desar l'intent; els missatges d'error no enumeren ids canònics.
2. **Professor al bucle.** La IA agrega dades i **suggereix**; el professor decideix amb **Acceptar, Canviar o Descartar**. Mai decisions automàtiques.
3. **Aprendre > velocitat.** Sense rànquings de rapidesa ni temporitzadors que penalitzin. Es premia entendre el concepte, corregir errors i transferir-lo a una recepta de reforç.
4. **Ús d'API.** `OPENAI_API_KEY` només s'usa dins `backend/ai.py` en temps d'execució i viu a `.env`. Per **programar** s'usen agents de JetBrains Air; la clau d'OpenAI **no** es fa servir per generar codi.

---

## 2. Stack Tecnològic

Un sol servidor Python serveix l'API i les vistes HTML interactives (sense CORS, sense doble servidor, sense Node).

| Component | Tecnologia | Notes |
| :--- | :--- | :--- |
| Llenguatge | Python **≥ 3.12** (`.venv` local) | Tots l'equip amb la mateixa versió major si es pot. |
| Backend | FastAPI + Uvicorn | Pydantic v2. |
| Frontend | Jinja2 + HTMX (local a `static/htmx.min.js`) + CSS/SVG | Sense pas de compilació. |
| Temps real | Server-Sent Events (SSE) amb `asyncio.Queue` | **Un sol worker d'Uvicorn** (no usar `--workers`). Pla B: polling (Secció 8). |
| Base de dades | `sqlite3` (llibreria estàndard) | Un fitxer `cuina.db`, **no es puja a Git**. |
| IA | SDK `openai` (JSON estructurat) + *fallback* determinista | La demo funciona sense xarxa. |
| Tests | `pytest` | Motor i regles pedagògiques. |

**Prohibit:** React, npm, TypeScript, WebSockets, ORMs pesants i CDNs externs en execució. L'únic JS propi és `static/app.js` (~20 línies).

**Dependències (`pyproject.toml`):** `fastapi`, `uvicorn`, `jinja2`, `python-multipart`, `openai`, `pydantic`, `python-dotenv`, `pytest`.

**Arrencar:** `uvicorn backend.main:app --reload --port 8000`

---

## 3. Concepte Pedagògic i Contingut de l'MVP

El nucli implementa a fons **Dia 2: Bucles** amb la recepta **Crepes** (3 nivells) i el reforç **Batuts** (`batuts_2b`). Els dies 1 (Seqüència · Entrepà) i 3 (Condicions · Pasta) són visibles al llibre de receptes com a *"Properament"* (bloquejats).

### Nivells

| Id | Nivell | Tipus | Què fa l'alumne | Què aprèn |
| :--- | :--- | :--- | :--- | :--- |
| `crepes_n1` | 1 | `ordenar` | Posa en ordre 6 blocs desordenats. | Llegir la lògica d'un programa: l'ordre importa. |
| `crepes_n2` | 2 | `completar` | Tria el número del forat a `repetir [ ? ]` entre 1, 3 i 4. | Aplicar un bucle. |
| `crepes_n3` | 3 | `depurar` | La recepta surt salada: marca la línia errònia i tria l'arranjament. | Què va dins i què va fora del bucle. |
| `batuts_2b` | 2B | `completar` | Mateix concepte amb una altra recepta (reforç assignat pel professor). | Transferir el bucle a un altre context. |

Quan l'alumne encerta, veu el **concepte explicat en termes de programació** i l'equivalent en Python real (camp `explicacion_acierto` de la recepta).

### Progressió de l'alumne

- `crepes_n1` sempre desbloquejat; `crepes_n2` es desbloqueja en encertar `crepes_n1`; `crepes_n3` en encertar `crepes_n2`.
- `batuts_2b` només apareix si el professor l'ha assignat (taula `asignaciones`), com a **"Comanda especial del xef"** destacada en daurat.

### Catàleg de conceptes erronis (`core/contenido/catalogo.json`)

Tothom fa servir **exactament** aquests codis (en castellà, sense accents ni ñ; els textos visibles són en català):

| Codi | Nom humà (per al professor) | Reforç suggerit |
| :--- | :--- | :--- |
| `ORDEN_SECUENCIA` | No té clar que l'ordre dels passos importa | `crepes_n1` |
| `PASO_OLVIDADO` | Deixa la seqüència incompleta | `crepes_n1` |
| `BUCLE_DE_MAS` | Repeteix més vegades de les necessàries | `batuts_2b` |
| `BUCLE_DE_MENOS` | Repeteix menys vegades de les necessàries | `batuts_2b` |
| `DENTRO_FUERA_BUCLE` | No distingeix què va dins i què va fora del bucle | `batuts_2b` |
| `DESPISTE` | Error puntual sense patró clar | — |

Cada entrada de `catalogo.json` té: `nombre`, `descripcion_profesor`, `idea_pizarra` (analogia per explicar-ho a classe, **sense** els números de la recepta) i `receta_refuerzo`. El *fallback* de l'informe (Secció 6) es construeix només amb aquest fitxer.

Exemple d'entrada:

```json
{
  "BUCLE_DE_MAS": {
    "nombre": "Repeteix més vegades de les necessàries",
    "descripcion_profesor": "Probablement creu que 'repetir N' fa N+1 voltes, o compta el límit com a inclòs.",
    "idea_pizarra": "Si et dic que facis 5 salts, quants en fas? Compta'ls en veu alta amb la classe.",
    "receta_refuerzo": "batuts_2b"
  }
}
```

### Idioma

- **Textos visibles per l'alumne i el professor: català.**
- Codis, identificadors, noms de camps i de fitxers: castellà o anglès sense accents (com a l'especificació).

---

## 4. Estructura de Carpetes del Repositori

```text
HackEPS-2026/
├─ SPEC_UNIFICAT.md              # Aquest document (contracte de l'equip)
├─ CLAUDE.md                     # Només: "@SPEC_UNIFICAT.md" + regles curtes
├─ PROCESO.md                    # Registre d'ús d'agents a Air i decisions (P4)
├─ pyproject.toml
├─ .gitignore                    # .idea/ .env .venv/ __pycache__/ *.db node_modules/ dist/
├─ .env.example                  # OPENAI_API_KEY=
├─ core/                         # Lògica pura (sense FastAPI ni SQLite) — P1
│  ├─ __init__.py
│  ├─ models.py                  # Pydantic: Bloque, Receta, Regla, Frame, Resultado
│  ├─ motor.py                   # ejecutar() — simulador pas a pas i regles
│  └─ contenido/
│     ├─ catalogo.json
│     └─ recetas.json
├─ backend/
│  ├─ __init__.py
│  ├─ main.py                    # NOMÉS crea l'app, munta routers i /static. Congelat a l'hora 2. — P2
│  ├─ db.py                      # sqlite3 + creació de taules — P2
│  ├─ bus.py                     # cues SSE per classe — P2
│  ├─ estadisticas.py            # consultes SQL agregades — P2
│  ├─ ai.py                      # pistes, diagnòstic, informe — P2
│  ├─ seed.py                    # 12 alumnes simulats — P2
│  ├─ routes_auth.py             # /, /login — P2
│  ├─ routes_api.py              # /api/intentos, /api/intentos/{id}/pista, /api/stream, /api/seed — P2
│  ├─ routes_alumno.py           # /alumno, /alumno/cocina/{receta_id} — P3
│  └─ routes_profesor.py         # /profesor, /profesor/fragmento/{tab}, /api/profesor/* — P4
├─ templates/
│  ├─ base.html                  # P3
│  ├─ login.html                 # P3
│  ├─ alumno/                    # P3
│  │  ├─ inicio.html
│  │  ├─ cocina.html
│  │  └─ fragmentos/             # resultado.html, burbuja_pista.html
│  └─ profesor/                  # P4
│     ├─ dashboard.html
│     └─ fragmentos/             # panel_clase.html, panel_alumnos.html, panel_informe.html
├─ static/
│  ├─ htmx.min.js
│  ├─ style.css                  # P3 (base) i P4 (afegeix les seves seccions al final)
│  └─ app.js                     # P3: escolta SSE i dispara events HTMX
└─ tests/
   └─ test_motor.py              # P1
```

---

## 5. Contractes (intocables sense avisar l'equip)

### 5.1 Esquema SQLite (`backend/db.py`)

```sql
CREATE TABLE usuarios (
  id INTEGER PRIMARY KEY, nombre TEXT NOT NULL,
  rol TEXT NOT NULL CHECK (rol IN ('alumno','profesor')),
  class_code TEXT NOT NULL,
  avatar TEXT                          -- alumnes: 'alumne_1'…'alumne_8' (db.AVATARES); professor: NULL
);                                     -- una cuina.db antiga l'obté amb ALTER TABLE a crear_tablas()
CREATE TABLE intentos (
  id INTEGER PRIMARY KEY, alumno_id INTEGER NOT NULL REFERENCES usuarios(id),
  receta_id TEXT NOT NULL, nivel INTEGER NOT NULL,
  respuesta_json TEXT NOT NULL,        -- la resposta de l'alumne tal com s'ha enviat
  correcto INTEGER NOT NULL,           -- 0 o 1
  resultado TEXT NOT NULL,             -- perfecto, grumos, aguado, salado, crudo, incompleto
  concepto_erroneo TEXT,               -- codi del catàleg o NULL
  linea_error TEXT,                    -- id de bloc o NULL
  pistas_usadas INTEGER NOT NULL DEFAULT 0,
  segundos INTEGER,
  creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  prediccion TEXT                      -- v2.3: perfecto, grumos, aguado, salado, crudo (db.PREDICCIONES) o NULL
);                                     -- una cuina.db antiga l'obté amb ALTER TABLE a crear_tablas()
CREATE TABLE pistas (
  id INTEGER PRIMARY KEY, intento_id INTEGER NOT NULL REFERENCES intentos(id),
  nivel INTEGER NOT NULL, texto TEXT NOT NULL, origen TEXT NOT NULL,   -- 'ia' o 'fallback'
  creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE asignaciones (
  id INTEGER PRIMARY KEY, alumno_id INTEGER NOT NULL REFERENCES usuarios(id),
  receta_id TEXT NOT NULL,
  origen TEXT NOT NULL CHECK (origen IN ('ia_aceptada','profesor')),
  activa INTEGER NOT NULL DEFAULT 1,   -- passa a 0 quan l'alumne encerta aquesta recepta
  creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- v2.1 (Secció 5.8)
CREATE TABLE clases (
  id INTEGER PRIMARY KEY,
  codigo TEXT NOT NULL UNIQUE,          -- el que escriuen els alumnes (majúscules)
  nombre TEXT NOT NULL,                 -- p. ex. "3r ESO B"
  profesor_id INTEGER REFERENCES usuarios(id),   -- NULL = classe sense propietari (seed antic / tests)
  estado TEXT NOT NULL DEFAULT 'preparada' CHECK (estado IN ('preparada','activa','cerrada')),
  creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
```

`usuarios.class_code` d'un **professor** és la classe que té oberta ara (pot ser `''` si encara no en té cap).

### 5.2 Format de `recetas.json`

Fitxer: `{"version": 1, "recetas": [ ... ], "proximos_dias": [ ... ]}`.

**Camps d'una recepta**

| Camp | Tipus | Descripció |
| :--- | :--- | :--- |
| `id` | str | `crepes_n1`, `crepes_n2`, `crepes_n3`, `batuts_2b` |
| `dia`, `nivel` | int | |
| `concepto` | str | `bucles` |
| `titulo`, `enunciado` | str | Català. L'enunciat **no** revela la solució. |
| `tipo` | str | `ordenar`, `completar` o `depurar` |
| `ingredientes_requeridos` | obj | `{ingredient: quantitat}`; si falten a la fi → `incompleto` |
| `programa` | list[Bloque] | El programa mostrat a l'alumne (els forats són `"@H1"`) |
| `huecos` | obj | Només `completar`: `{"H1": {"opciones": [{"valor", "correcto"?, "concepto_erroneo"?}]}}` |
| `orden_inicial` | list[id] | Només `ordenar`: ordre en què es mostren els blocs de primer nivell |
| `depurar` | obj | Només `depurar`: `linea_erronea`, `arreglos`, `programa_corregido` |
| `reglas` | list[Regla] | Es comproven en ordre; **la primera que es compleix atura l'execució** |
| `mensajes` | obj | Text català per `resultado` (descriu la conseqüència, **mai** com arreglar-ho) |
| `pistas_fallback` | list[str] | 3 pistes escrites a mà (nivells 1, 2, 3) |
| `prohibidas` | list[str] | Frases que una pista **no pot contenir** (filtre de la Secció 6) |
| `explicacion_acierto` | obj | `{"concepto": str, "python": str}` mostrat en encertar |
| `plato` | str | v2.2: el plat que es dibuixa. Un de `motor.PLATOS`: `crepes`, `batut`, `entrepa`, `torrades`, `pasta`, `sopa`, `pa`, `galetes`, `pizza`, `amanida`, `gelat`. Sense camp (o desconegut): `generic` (mai un altre plat). |

**Bloque:** `{"id": "b1", "accion": "anadir", "args": {...}, "texto": "Afegir 1 farina", "hijos": [...]}`

| `accion` | `args` | Efecte sobre l'estat |
| :--- | :--- | :--- |
| `anadir` | `{"ingrediente": str, "cantidad": int}` | `ing:<ingrediente> += cantidad` |
| `remover` | `{}` | `vueltas += 1` |
| `calentar` | `{"grados": int}` | `temperatura = grados` |
| `repetir` | `{"veces": int \| "@H1"}` + `hijos` | Executa `hijos` `veces` cops (**màxim 10**, per evitar bucles llargs) |
| `servir` | `{}` | `servido = true` i avalua les regles `final` |

**Regla:** `{"cuando": "paso"|"final", "accion"?: str, "si": {"campo", "op", "valor"}, "resultado": str, "concepto_erroneo": str, "culpable"?: id_de_bloc}`

- `cuando: "paso"`: s'avalua **just abans** d'executar l'acció indicada a `accion`. Si es compleix, l'acció no s'executa i la simulació s'atura. El culpable per defecte és el bloc actual.
- `cuando: "final"`: s'avalua després d'executar `servir`. Cal indicar `culpable` (el bloc que s'ha de ressaltar).
- `op`: `<`, `<=`, `>`, `>=`, `==`, `!=`.
- `campo`: `vueltas`, `temperatura`, `servido`, `ing:<nom>` (p. ex. `ing:sal`), i dos camps calculats pel motor: `pasos_restantes` (accions de fulla encara no executades) i `ingredientes_faltan` (suma del que falta segons `ingredientes_requeridos`).
- Si el programa acaba sense `servir`, el resultat és `incompleto` / `PASO_OLVIDADO`.

**Resultats possibles (`resultado`):** `perfecto`, `grumos`, `aguado`, `salado`, `crudo`, `incompleto`.

#### Exemple complet: `crepes_n2` (completar)

```json
{
  "id": "crepes_n2",
  "dia": 2,
  "concepto": "bucles",
  "titulo": "Crepes",
  "nivel": 2,
  "tipo": "completar",
  "enunciado": "La recepta diu: remena la massa 3 vegades. Completa el programa perquè la massa quedi fina.",
  "ingredientes_requeridos": {"harina": 1, "huevo": 2, "leche": 1},
  "programa": [
    {"id": "b1", "accion": "anadir", "args": {"ingrediente": "harina", "cantidad": 1}, "texto": "Afegir 1 farina"},
    {"id": "b2", "accion": "anadir", "args": {"ingrediente": "huevo", "cantidad": 2}, "texto": "Afegir 2 ous"},
    {"id": "b3", "accion": "anadir", "args": {"ingrediente": "leche", "cantidad": 1}, "texto": "Afegir 1 llet"},
    {"id": "b4", "accion": "repetir", "args": {"veces": "@H1"}, "texto": "Repetir [ ? ] vegades",
     "hijos": [{"id": "b4a", "accion": "remover", "args": {}, "texto": "Remenar la massa"}]},
    {"id": "b5", "accion": "calentar", "args": {"grados": 180}, "texto": "Escalfar a 180 graus"},
    {"id": "b6", "accion": "servir", "args": {}, "texto": "Servir"}
  ],
  "huecos": {
    "H1": {"opciones": [
      {"valor": 1, "concepto_erroneo": "BUCLE_DE_MENOS"},
      {"valor": 3, "correcto": true},
      {"valor": 4, "concepto_erroneo": "BUCLE_DE_MAS"}
    ]}
  },
  "reglas": [
    {"cuando": "paso", "accion": "servir", "si": {"campo": "pasos_restantes", "op": ">", "valor": 0}, "resultado": "crudo", "concepto_erroneo": "ORDEN_SECUENCIA"},
    {"cuando": "paso", "accion": "calentar", "si": {"campo": "ingredientes_faltan", "op": ">", "valor": 0}, "resultado": "crudo", "concepto_erroneo": "ORDEN_SECUENCIA"},
    {"cuando": "paso", "accion": "calentar", "si": {"campo": "vueltas", "op": "==", "valor": 0}, "resultado": "crudo", "concepto_erroneo": "ORDEN_SECUENCIA"},
    {"cuando": "final", "si": {"campo": "ingredientes_faltan", "op": ">", "valor": 0}, "resultado": "incompleto", "concepto_erroneo": "PASO_OLVIDADO", "culpable": "b6"},
    {"cuando": "final", "si": {"campo": "vueltas", "op": "<", "valor": 3}, "resultado": "grumos", "concepto_erroneo": "BUCLE_DE_MENOS", "culpable": "b4"},
    {"cuando": "final", "si": {"campo": "vueltas", "op": ">", "valor": 3}, "resultado": "aguado", "concepto_erroneo": "BUCLE_DE_MAS", "culpable": "b4"},
    {"cuando": "final", "si": {"campo": "ing:sal", "op": ">", "valor": 1}, "resultado": "salado", "concepto_erroneo": "DENTRO_FUERA_BUCLE", "culpable": "b6"}
  ],
  "mensajes": {
    "perfecto": "Crepes perfectes!",
    "grumos": "Ui! La massa té grums...",
    "aguado": "Uf! La massa ha quedat aigualida.",
    "salado": "Puaj! Les crepes estan salades!",
    "crudo": "Ep! Has escalfat o servit massa aviat: encara estan crues.",
    "incompleto": "Les crepes no han sortit bé... Falta alguna cosa?"
  },
  "pistas_fallback": [
    "Mira la massa: què ha passat? Quantes vegades l'has remenat comparat amb el que demana la recepta?",
    "Fixa't en la línia 4: el número que hi poses decideix quantes vegades es repeteix el que hi ha a sota.",
    "Si et demanen fer 5 salts, en fas exactament 5: ni 4 ni 6. Un bucle fa el mateix amb el que té a dins."
  ],
  "prohibidas": ["repetir 3", "repeteix 3", "repetir tres", "tria el 3", "posa el 3", "opcio 3", "la resposta es 3"],
  "explicacion_acierto": {
    "concepto": "Has fet servir un bucle: en lloc d'escriure 'remenar' tres cops, escrius 'repetir 3'. Els programadors ho fan per no repetir codi.",
    "python": "for i in range(3):\n    remenar()"
  }
}
```

#### `crepes_n1` (ordenar). Camps que canvien respecte a `crepes_n2`

```json
{
  "id": "crepes_n1",
  "dia": 2,
  "concepto": "bucles",
  "titulo": "Crepes",
  "nivel": 1,
  "tipo": "ordenar",
  "enunciado": "Els passos de la recepta s'han barrejat. Posa'ls en l'ordre que té sentit.",
  "ingredientes_requeridos": {"harina": 1, "huevo": 2, "leche": 1},
  "programa": [
    {"id": "b1", "accion": "anadir", "args": {"ingrediente": "harina", "cantidad": 1}, "texto": "Afegir 1 farina"},
    {"id": "b2", "accion": "anadir", "args": {"ingrediente": "huevo", "cantidad": 2}, "texto": "Afegir 2 ous"},
    {"id": "b3", "accion": "anadir", "args": {"ingrediente": "leche", "cantidad": 1}, "texto": "Afegir 1 llet"},
    {"id": "b4", "accion": "repetir", "args": {"veces": 3}, "texto": "Repetir 3 vegades",
     "hijos": [{"id": "b4a", "accion": "remover", "args": {}, "texto": "Remenar la massa"}]},
    {"id": "b5", "accion": "calentar", "args": {"grados": 180}, "texto": "Escalfar a 180 graus"},
    {"id": "b6", "accion": "servir", "args": {}, "texto": "Servir"}
  ],
  "orden_inicial": ["b5", "b2", "b6", "b4", "b1", "b3"],
  "reglas": "<les mateixes set regles que crepes_n2>",
  "mensajes": "<els mateixos que crepes_n2>",
  "pistas_fallback": [
    "Pensa com ho faries a la cuina real: què cal tenir abans de poder escalfar?",
    "Mira on has posat 'servir': et sembla el moment de servir?",
    "Una recepta es llegeix de dalt a baix, com un llibre: cada pas depèn dels anteriors."
  ],
  "prohibidas": ["l'ordre correcte es", "el primer pas es", "servir va l'ultim"],
  "explicacion_acierto": {
    "concepto": "Has ordenat una seqüència: un programa s'executa de dalt a baix i l'ordre canvia el resultat.",
    "python": "afegir(farina)\nafegir(ous)\nafegir(llet)\nfor i in range(3):\n    remenar()\nescalfar(180)\nservir()"
  }
}
```

> En el fitxer real, `reglas` i `mensajes` s'escriuen complets en cada recepta (copiats de `crepes_n2`). El marcador `<...>` és només per abreujar aquest document.

#### `crepes_n3` (depurar). Camps que canvien

```json
{
  "id": "crepes_n3",
  "dia": 2,
  "concepto": "bucles",
  "titulo": "Crepes",
  "nivel": 3,
  "tipo": "depurar",
  "enunciado": "Aquest programa fa les crepes massa salades. Troba la línia que falla i tria com arreglar-la.",
  "ingredientes_requeridos": {"harina": 1, "huevo": 2, "leche": 1},
  "programa": [
    {"id": "b1", "accion": "anadir", "args": {"ingrediente": "harina", "cantidad": 1}, "texto": "Afegir 1 farina"},
    {"id": "b2", "accion": "anadir", "args": {"ingrediente": "huevo", "cantidad": 2}, "texto": "Afegir 2 ous"},
    {"id": "b3", "accion": "anadir", "args": {"ingrediente": "leche", "cantidad": 1}, "texto": "Afegir 1 llet"},
    {"id": "b4", "accion": "repetir", "args": {"veces": 3}, "texto": "Repetir 3 vegades",
     "hijos": [
       {"id": "b4s", "accion": "anadir", "args": {"ingrediente": "sal", "cantidad": 1}, "texto": "Afegir 1 sal"},
       {"id": "b4a", "accion": "remover", "args": {}, "texto": "Remenar la massa"}
     ]},
    {"id": "b5", "accion": "calentar", "args": {"grados": 180}, "texto": "Escalfar a 180 graus"},
    {"id": "b6", "accion": "servir", "args": {}, "texto": "Servir"}
  ],
  "depurar": {
    "linea_erronea": "b4s",
    "arreglos": [
      {"id": "a1", "texto": "Moure 'afegir sal' fora del bucle, abans de remenar", "correcto": true},
      {"id": "a2", "texto": "Canviar el 3 del bucle per un 1", "concepto_erroneo": "BUCLE_DE_MENOS"},
      {"id": "a3", "texto": "Treure 'remenar' del bucle", "concepto_erroneo": "DESPISTE"}
    ],
    "programa_corregido": [
      {"id": "b1", "accion": "anadir", "args": {"ingrediente": "harina", "cantidad": 1}, "texto": "Afegir 1 farina"},
      {"id": "b2", "accion": "anadir", "args": {"ingrediente": "huevo", "cantidad": 2}, "texto": "Afegir 2 ous"},
      {"id": "b3", "accion": "anadir", "args": {"ingrediente": "leche", "cantidad": 1}, "texto": "Afegir 1 llet"},
      {"id": "b3s", "accion": "anadir", "args": {"ingrediente": "sal", "cantidad": 1}, "texto": "Afegir 1 sal"},
      {"id": "b4", "accion": "repetir", "args": {"veces": 3}, "texto": "Repetir 3 vegades",
       "hijos": [{"id": "b4a", "accion": "remover", "args": {}, "texto": "Remenar la massa"}]},
      {"id": "b5", "accion": "calentar", "args": {"grados": 180}, "texto": "Escalfar a 180 graus"},
      {"id": "b6", "accion": "servir", "args": {}, "texto": "Servir"}
    ]
  },
  "reglas": "<les mateixes set regles que crepes_n2, però amb culpable 'b4s' a la regla de 'salado'>",
  "pistas_fallback": [
    "Les crepes surten salades. Quantes vegades creus que s'ha afegit la sal?",
    "Observa què es repeteix a cada volta del bucle: tot el que hi ha a dins es fa cada cop.",
    "Si cada cop que remenes una sopa hi tires sal, al final serà salada. La sal només cal posar-la un cop."
  ],
  "prohibidas": ["linia 5", "linea 5", "la linia de la sal", "opcio a1", "treu la sal del bucle"],
  "explicacion_acierto": {
    "concepto": "Tot el que va dins d'un bucle es repeteix a cada volta. El que només s'ha de fer un cop va fora.",
    "python": "sal = 1\nfor i in range(3):\n    remenar()"
  }
}
```

#### `batuts_2b` (reforç, completar)

```json
{
  "id": "batuts_2b",
  "dia": 2,
  "concepto": "bucles",
  "titulo": "Batuts",
  "nivel": 2,
  "tipo": "completar",
  "enunciado": "El batut s'ha de batre 4 vegades a la batedora. Completa el programa.",
  "ingredientes_requeridos": {"leche": 1, "fruta": 2},
  "programa": [
    {"id": "b1", "accion": "anadir", "args": {"ingrediente": "leche", "cantidad": 1}, "texto": "Afegir 1 got de llet"},
    {"id": "b2", "accion": "anadir", "args": {"ingrediente": "fruta", "cantidad": 2}, "texto": "Afegir 2 peces de fruita"},
    {"id": "b3", "accion": "repetir", "args": {"veces": "@H1"}, "texto": "Repetir [ ? ] vegades",
     "hijos": [{"id": "b3a", "accion": "remover", "args": {}, "texto": "Batre"}]},
    {"id": "b4", "accion": "servir", "args": {}, "texto": "Servir"}
  ],
  "huecos": {
    "H1": {"opciones": [
      {"valor": 2, "concepto_erroneo": "BUCLE_DE_MENOS"},
      {"valor": 4, "correcto": true},
      {"valor": 5, "concepto_erroneo": "BUCLE_DE_MAS"}
    ]}
  },
  "reglas": [
    {"cuando": "final", "si": {"campo": "ingredientes_faltan", "op": ">", "valor": 0}, "resultado": "incompleto", "concepto_erroneo": "PASO_OLVIDADO", "culpable": "b4"},
    {"cuando": "final", "si": {"campo": "vueltas", "op": "<", "valor": 4}, "resultado": "grumos", "concepto_erroneo": "BUCLE_DE_MENOS", "culpable": "b3"},
    {"cuando": "final", "si": {"campo": "vueltas", "op": ">", "valor": 4}, "resultado": "aguado", "concepto_erroneo": "BUCLE_DE_MAS", "culpable": "b3"}
  ],
  "mensajes": {
    "perfecto": "Batut perfecte!",
    "grumos": "El batut encara té trossos...",
    "aguado": "El batut ha quedat massa líquid.",
    "incompleto": "Al batut li falta alguna cosa..."
  },
  "pistas_fallback": [
    "Compara quantes vegades has batut amb el que demana la recepta.",
    "Fixa't en la línia 3: el número decideix quantes vegades es repeteix el que hi ha a sota.",
    "Si et diuen que piquis de mans 6 cops, en piques 6, ni més ni menys. El bucle funciona igual."
  ],
  "prohibidas": ["repetir 4", "repeteix 4", "repetir quatre", "tria el 4", "posa el 4", "opcio 4", "la resposta es 4"],
  "explicacion_acierto": {
    "concepto": "Has aplicat el bucle a una recepta nova: el número del bucle és el nombre de voltes, sigui quina sigui la recepta.",
    "python": "for i in range(4):\n    batre()"
  }
}
```

**`proximos_dias`:** `[{"dia": 1, "titulo": "Entrepà", "concepto": "seqüència", "bloqueada": true}, {"dia": 3, "titulo": "Pasta", "concepto": "condicions", "bloqueada": true}]`.

### 5.3 Contracte del motor (`core/motor.py`)

```python
def ejecutar(receta: dict, respuesta: dict) -> dict: ...
```

**Entrada `respuesta`**, segons `receta["tipo"]`:

| `tipo` | `respuesta` |
| :--- | :--- |
| `ordenar` | `{"orden": ["b1", "b2", "b3", "b4", "b5", "b6"]}` (ids de blocs de primer nivell) |
| `completar` | `{"huecos": {"H1": 3}}` |
| `depurar` | `{"linea": "b4s", "arreglo": "a1"}` |

Aquests són els ids **canònics** del contingut, els que rep `core.motor.ejecutar`. El navegador envia ids opacs (`x…` per als blocs, `y…` per a les peces, `z…` per als arranjaments); `backend/ids_publicos.py` els tradueix als canònics abans de la crida i de desar l'intent. La sortida `linea_error` es tradueix al id visible abans de pintar el fragment (§5.7). Els errors de validació del motor són genèrics: mai enumeren ids canònics en ordre de la solució.

**Comportament per tipus**

- `ordenar`: construeix el programa amb els blocs en l'ordre rebut i el simula.
- `completar`: substitueix `@H1` pel valor triat i simula. Si el valor no és una de les opcions → error de validació (`ValueError`).
- `depurar`: si `linea == linea_erronea` **i** l'arranjament és `correcto`, simula `programa_corregido` (resultat `perfecto`). Si no, simula `programa` (el que té l'error) i `concepto_erroneo` és el de l'arranjament triat; si la línia és incorrecta, és `DENTRO_FUERA_BUCLE`.

**Sortida**

```json
{
  "ok": false,
  "resultado": "grumos",
  "concepto_erroneo": "BUCLE_DE_MENOS",
  "linea_error": "b4",
  "mensaje": "Ui! La massa té grums...",
  "frames": [
    {"i": 0, "bloque_id": "b1", "texto": "Afegir 1 farina", "iteracion": null,
     "estado": {"ing": {"harina": 1, "huevo": 0, "leche": 0, "sal": 0}, "vueltas": 0, "temperatura": 0, "servido": false},
     "olla": "ingredientes"},
    {"i": 3, "bloque_id": "b4a", "texto": "Remenar la massa", "iteracion": 1,
     "estado": {"ing": {"harina": 1, "huevo": 2, "leche": 1, "sal": 0}, "vueltas": 1, "temperatura": 0, "servido": false},
     "olla": "mezclando"}
  ],
  "explicacion_acierto": null
}
```

- `frames`: un per cada acció de fulla executada (`repetir` no genera frame propi; les accions de dins porten `iteracion` 1..N, i les de fora `null`). L'últim frame té `olla` igual al `resultado` final (`perfecto`, `grumos`, `aguado`, `salado`, `crudo`, `incompleto`).
- `olla` (estat visual per a l'SVG): `vacia`, `ingredientes` (hi ha ingredients, `vueltas == 0`), `mezclando` (`vueltas > 0` i `temperatura == 0`), `cocinando` (`temperatura > 0`), i els resultats finals.
- Si una regla `paso` atura l'execució, l'últim frame és el de l'acció **anterior** i `linea_error` és el bloc que ha provocat l'aturada; `olla` = `resultado`.
- A les receptes `depurar`, `linea_error` es desa a la BD però `POST /api/intentos` passa `null` a la plantilla: seria la resposta del repte.
- `linea_error`: id de bloc a ressaltar en vermell a la interfície. L'UI el converteix en número de línia aplanant el programa (`b1=1, b2=2, b3=3, b4=4, b4a=5...`).
- `explicacion_acierto`: només si `ok` és `true`; és el camp `explicacion_acierto` de la recepta.
- El motor **no** toca BD ni xarxa i és determinista.

### 5.4 Formulari d'intents (HTMX → `POST /api/intentos`)

Camps `application/x-www-form-urlencoded`:

| Camp | Valor |
| :--- | :--- |
| `receta_id` | `crepes_n2` |
| `respuesta_json` | JSON de la resposta (taula 5.3) com a text |
| `segundos` | enter (temps que l'alumne ha trigat) |
| `prediccion` (v2.3, opcional) | `perfecto`, `grumos`, `aguado`, `salado`, `crudo` o buit (no ha predit). Un altre valor dona 422 |

L'`alumno_id` surt de la cookie. La resposta és un **fragment HTML** (`alumno/fragmentos/resultado.html`) que inclou: les `frames` perquè el navegador les animi pas a pas (≈ 600 ms per pas, amb CSS), el `mensaje`, el botó "Necessito una pista" amb l'`intento_id`, i, si ha encertat, `explicacion_acierto` i el botó "Següent nivell".

### 5.5 Endpoints i rutes

| Mètode | Ruta | Fitxer / responsable | Descripció |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | `routes_auth.py` (P2) | Redirigeix segons cookie (`user_id`, `role`, `class_code`). |
| `POST` | `/login` | `routes_auth.py` (P2) | Crea l'usuari si no existeix, desa les cookies, redirigeix a `/alumno` o `/profesor`. v2.1: regles de la Secció 5.8. |
| `GET` | `/logout` | `routes_auth.py` (P2) | Esborra les 4 cookies i redirigeix a `/`. |
| `GET` | `/alumno` | `routes_alumno.py` (P3) | Comandes: nivells desbloquejats + assignacions actives (de la BD). |
| `GET` | `/alumno/cocina/{receta_id}` | `routes_alumno.py` (P3) | Joc d'una recepta. **No envia** `correcto`, `reglas` ni `prohibidas` al navegador; els ids són opacs (§1). |
| `POST` | `/api/intentos` | `routes_api.py` (P2) | Tradueix els ids opacs als canònics, crida `motor.ejecutar`, desa l'intent, desactiva l'assignació si encerta, emet SSE `nuevo_intento`. Els errors de validació (422) són genèrics, sense ids de la solució. |
| `POST` | `/api/intentos/{id}/pista` | `routes_api.py` (P2) | Crida `ai.generar_pista` (nivell = pistes ja donades + 1, màxim 3), desa a `pistas`. Retorna fragment `burbuja_pista.html`. |
| `GET` | `/api/stream?class_code=` | `routes_api.py` (P2) | SSE. Events: `nuevo_intento`, `nueva_asignacion`, i (v2.1) `alumno_unido`, `clase_iniciada`, `clase_cerrada`. |
| `POST` | `/api/seed?class_code=3RB` | `routes_api.py` (P2) | Crea el seed de la Secció 8. JSON `{"ok": true}`. |
| `GET` | `/profesor` | `routes_profesor.py` (P4) | Dashboard amb 3 pestanyes. |
| `GET` | `/profesor/fragmento/{tab}` | `routes_profesor.py` (P4) | `clase`, `alumnos` o `informe`. Refrescable per SSE **o** polling. |
| `POST` | `/api/profesor/informe` | `routes_profesor.py` (P4) | Crida `ai.generar_informe_clase`. Retorna fragment amb propostes i botons. |
| `POST` | `/api/profesor/asignaciones` | `routes_profesor.py` (P4) | Camps: `alumno_ids` (múltiples), `receta_id`, `origen`. Desa i emet SSE `nueva_asignacion`. |
| `POST` | `/api/profesor/buidar` | `routes_profesor.py` (P4) | Esborra intents, pistes i assignacions de la classe oberta (`db.borrar_datos_clase`). |
| `POST` | `/api/profesor/demo` | `routes_profesor.py` (P4) | Carrega el seed a la classe oberta si és buida (només per a la demo). |
| `GET` | `/profesor/clases` | `routes_profesor.py` (P4) | v2.1: "Les meves classes" i formulari per crear-ne. |
| `POST` | `/profesor/clases` | `routes_profesor.py` (P4) | v2.1: camp `nombre`. Crea la classe (codi automàtic), l'obre i redirigeix a `/profesor`. |
| `POST` | `/profesor/clases/{codigo}/obrir` | `routes_profesor.py` (P4) | v2.1: obre una classe pròpia (la desa a `usuarios.class_code`). |
| `POST` | `/profesor/clases/{codigo}/estado` | `routes_profesor.py` (P4) | v2.1: camp `estado` (`activa`/`cerrada`). Emet `clase_iniciada` o `clase_cerrada`. |

Seguretat mínima de demo: cookies sense signar. `/profesor*` exigeix `role=profesor` i `/alumno*` exigeix `role=alumno`; si no, redirecció a `/`.

### 5.6 Funcions públiques entre mòduls (contractes per fer mocks)

**`backend/estadisticas.py`** (P2; P4 les consumeix)

```python
resumen_platos(class_code) -> {"perfecto": 12, "grumos": 5, "aguado": 3, "salado": 2, "crudo": 1, "incompleto": 0}   # intents d'avui
predicciones_clase(class_code) -> {"total": 3, "encerts": 2, "percentatge": 67}   # v2.3: intents d'avui amb predicció; encert = prediccion == resultado; percentatge None si total 0
conceptos_por_alumnos(class_code) -> [{"concepto": "BUCLE_DE_MAS", "nombre": "...", "n_alumnos": 7,
    "alumnos": [{"id": 3, "nombre": "Marc"}],
    "ejemplos": [{"alumno": "Marc", "receta_id": "crepes_n2", "respuesta": {"huecos": {"H1": 4}}, "resultado": "aguado"}]}]  # màx. 3 exemples
atascados(class_code) -> [{"alumno_id": 3, "nombre": "Marc", "fallos_seguidos": 3, "receta_id": "crepes_n2"}]   # >= 3 fallades seguides
avanzados(class_code) -> [{"alumno_id": 8, "nombre": "Laia"}]    # últims 2 intents correctes i sense pistes
alumnos_tabla(class_code) -> [{"id": 3, "nombre": "Marc", "intentos": 9, "aciertos": 4, "pistas": 6, "concepto_top": "BUCLE_DE_MAS", "ultimo_acceso": "..."}]
historial_alumno(alumno_id, limite=20) -> [ {fila d'intentos} ]
```

**`backend/bus.py`** (P2): `publicar(class_code: str, evento: str, datos: dict)` i `async def suscribir(class_code)` (generador d'strings SSE).

**`backend/ai.py`** (P2): vegeu la Secció 6.

**`core/motor.py`** (P1): `ejecutar(receta, respuesta)` (Secció 5.3) i `cargar_recetas()`, `cargar_catalogo()`, `obtener_receta(id)`, més els dos ajudants de vista de la Secció 5.7: `receta_publica(receta)` i `aplanar(programa)`.

### 5.7 Contracte entre backend i vistes (noms exactes)

Amb Jinja2 + HTMX, el contracte entre "backend" i "frontend" són **les variables que rep cada plantilla, els ids HTMX, els camps dels formularis i els events SSE**. Ningú no inventa noms fora d'aquesta secció. Qui consumeix una dada que encara no existeix treballa amb **dades falses amb aquesta mateixa forma**.

#### Cookies (les escriu `POST /login`)

| Cookie | Valor |
| :--- | :--- |
| `user_id` | id de `usuarios` |
| `nombre` | nom de l'usuari |
| `role` | `alumno` o `profesor` |
| `class_code` | p. ex. `3RB` (sempre en majúscules) |

L'avatar **no** va en cap cookie: és a `usuarios.avatar` i arriba a les plantilles dins `usuario`. S'assigna en crear l'alumne (el menys repetit de la classe; un compte conserva el de la classe anterior) i l'alumne el pot triar amb el camp opcional `avatar` (`alumne_1`…`alumne_8`; buit o desconegut no canvia res) a `POST /login`, `POST /registre` i `POST /unir`.

#### Formularis (`name` exacte dels camps)

| Formulari | Mètode i ruta | Camps |
| :--- | :--- | :--- |
| Login | `POST /login` | `nombre`, `class_code`, `rol` (`alumno`/`profesor`) |
| Cuinar | `POST /api/intentos` | `receta_id`, `respuesta_json`, `segundos`, `prediccion` (ràdios `name="prediccion"`, opcional; Secció 5.4) |
| Pista | `POST /api/intentos/{intento_id}/pista` | cap |
| Generar informe | `POST /api/profesor/informe` | cap (la classe surt de la cookie) |
| Assignar reforç | `POST /api/profesor/asignaciones` | `alumno_ids` (repetit, un per alumne marcat), `receta_id`, `origen` (`ia_aceptada`/`profesor`) |

#### Ajudants de vista (P1, a `core/motor.py`)

- `receta_publica(receta) -> dict`: còpia de la recepta **sense** `reglas`, `prohibidas`, `pistas_fallback`, `explicacion_acierto`, `mensajes` ni (v2.2) `ingredientes_requeridos` (a `encaixar` diria quines peces sobren); a `huecos` cada opció només té `valor`; a `depurar` només queda `arreglos` amb `id` i `texto` (sense `correcto`, `concepto_erroneo`, `linea_erronea` ni `programa_corregido`). **És l'única versió de la recepta que arriba a una plantilla d'alumne.**
- `aplanar(programa) -> list[Linea]`: el programa en línies per pintar-lo i per traduir `bloque_id` a número de línia.

```json
[
  {"numero": 1, "bloque_id": "b1", "texto": "Afegir 1 farina", "sangria": 0, "hueco": null},
  {"numero": 4, "bloque_id": "b4", "texto": "Repetir [ ? ] vegades", "sangria": 0, "hueco": "H1"},
  {"numero": 5, "bloque_id": "b4a", "texto": "Remenar la massa", "sangria": 1, "hueco": null}
]
```

#### Variables de cada plantilla

| Plantilla | La pinta | Variables (nom exacte i forma) |
| :--- | :--- | :--- |
| `base.html` | tothom | `usuario` (opcional): `{"id", "nombre", "role", "class_code", "avatar"}` (el professor es pinta amb `professor.png`). Al `<body>`: `data-user-id`, `data-role`, `data-class-code`. |
| `login.html` | `GET /` sense cookie | `error`: str o `null` |
| `alumno/inicio.html` | `GET /alumno` | `usuario`; `comandas`: `[{"receta_id", "titulo", "nivel", "tipo", "estado": "bloqueada"\|"disponible"\|"completada", "especial": bool}]` (`especial` = assignació activa del professor); `proximos_dias` (de `recetas.json`) |
| `alumno/cocina.html` | `GET /alumno/cocina/{receta_id}` | `usuario`; `receta` = `receta_publica(...)`; `lineas` = `aplanar(...)` (per a `ordenar`, en l'ordre de `orden_inicial`). Tots dos porten ids opacs: `x1…` per als blocs en ordre de visualització (els fills numerats després dels arrels, sufix `__sino` inclòs, i els blocs de `programa_corregido` al final), `y1…` per a les peces i `z1…` per als arranjaments de `depurar`, barrejats per hash amb l'id de l'alumne; mai `b1…`/`p1…`/`a1`. El mapa es calcula igual a la `GET` i al `POST` d'aquest alumne. |
| `alumno/fragmentos/resultado.html` | `POST /api/intentos` | `intento_id`; `resultado` = sortida de `ejecutar` (Secció 5.3) amb `linea_error` en id opac; `linea_error_num`: int o `null` calculat sobre el programa visible; `siguiente_receta_id`: str o `null` (només si `ok`); `plato` (v2.2): `motor.plato_de(receta)`; `prediccion` (v2.3): valor enviat o `null`; `resum_leccion` (v2.3): `leccion.resum` si `ok` i la recepta és d'una lliçó, si no `null` |
| `alumno/fragmentos/burbuja_pista.html` | `POST /api/intentos/{id}/pista` | `intento_id`; `texto`; `nivel_pista` (1–3); `quedan` (pistes que encara pot demanar, 0–2) |
| `profesor/dashboard.html` | `GET /profesor` | `usuario`; `tab` = `"clase"` |
| `profesor/fragmentos/panel_clase.html` | `GET /profesor/fragmento/clase` | `resumen` = `resumen_platos()`; `conceptos` = `conceptos_por_alumnos()`; `atascados` = `atascados()`; `predicciones` (v2.3) = `predicciones_clase()` |
| `profesor/fragmentos/panel_alumnos.html` | `GET /profesor/fragmento/alumnos` | `alumnos` = `alumnos_tabla()`; `historiales`: `{alumno_id: historial_alumno(id)}` |
| `profesor/fragmentos/panel_informe.html` | `GET /profesor/fragmento/informe` i `POST /api/profesor/informe` | `informe`: dict de la Secció 6C o `null` (encara no generat); `origen`: `"ia"`/`"fallback"`; `alumnos_clase`: `[{"id", "nombre"}]`; `recetas_refuerzo`: `[{"id", "titulo"}]`; `mensaje_ok`: str o `null` (després d'assignar) |

Avatars (`templates/_avatar.html`: `avatar`, `avatar_client`, `selector_avatar`; sense fitxer a `static/img/persones/`, el cercle `.av` amb la lletra): `alumno/espera.html` rep `companys`: `[{"id", "nombre", "avatar"}]`; els fragments `panel_clase`, `panel_alumnos` i `panel_resum` reben `avatares`: `{alumno_id: avatar}` (`db.avatares_clase`). Clients de les condicions: `Anna` = `alumne_6`, `Pau` = `alumne_5` (altres noms, per ordre: `alumne_2`, `alumne_3`); surten a `.pissarra__clients`, a cada frame (`.client--frame`) i a `ul.clients` del resultat (el plat de cada client). L'animació d'entrada és `.entrada[data-entrada]` (`app.js` la treu a qui ja s'havia vist).

Els noms de concepte es mostren sempre amb el `nombre` de `catalogo.json`, mai amb el codi.

#### Ids HTMX (destinacions fixes)

| Pantalla | Id | Contingut |
| :--- | :--- | :--- |
| Inici alumne | `#comandas` | llista de tiquets; es refresca amb l'event `refrescar-comandas` |
| Cuina | `#receta` | les línies del programa (blocs, forats, selecció de línia) |
| Cuina | `#olla` | l'olla SVG |
| Cuina | `#resultado` | destinació de `POST /api/intentos` |
| Cuina | `#pista` | destinació de `POST /api/intentos/{id}/pista` |
| Dashboard | `#panel` | contingut de la pestanya activa; es refresca amb l'event `refrescar-panel` |
| Dashboard | `#informe` | destinació de `POST /api/profesor/informe` i `POST /api/profesor/asignaciones` |

#### Events SSE (`/api/stream?class_code=...`)

| Event | `data` (JSON) | Què fa `static/app.js` |
| :--- | :--- | :--- |
| `nuevo_intento` | `{"alumno_id", "nombre", "receta_id", "correcto", "resultado", "concepto_erroneo"}` | Si `data-role="profesor"`: `htmx.trigger(document.body, "refrescar-panel")` |
| `nueva_asignacion` | `{"alumno_ids": [...], "receta_id", "titulo"}` | Si `data-role="alumno"` i el seu `data-user-id` hi és: `htmx.trigger(document.body, "refrescar-comandas")` |
| `alumno_unido` (v2.1) | `{"alumno_id", "nombre"}` | Si `data-role="profesor"`: `refrescar-panel` (sala d'espera) |
| `clase_iniciada` (v2.1) | `{"codigo"}` | Si `data-role="alumno"`: recarrega la pàgina (surt de la sala d'espera) |
| `clase_cerrada` (v2.1) | `{"codigo"}` | Si `data-role="alumno"`: recarrega la pàgina (pantalla de classe acabada) |

Exemple: `<div id="panel" hx-get="/profesor/fragmento/clase" hx-trigger="refrescar-panel from:body">`. Amb `POLLING=1`, el trigger passa a ser `refrescar-panel from:body, every 5s` (pla B de la Secció 8).

#### Classes CSS compartides

- Olla: `olla olla--<estat>`, on `<estat>` és un dels valors de `olla` de la Secció 5.3 (`vacia`, `ingredientes`, `mezclando`, `cocinando`, `perfecto`, `grumos`, `aguado`, `salado`, `crudo`, `incompleto`, `equivocado`).
- Plat (v2.2): el mateix SVG porta `plat plat--<plato>` i `data-plato="<plato>"` (macro `escena` de `templates/alumno/_plats.html`). En els estats de procés es dibuixa l'estri del plat i només els ingredients que l'alumne ha posat (de `frame.estado.ing`); en els estats finals, el plat acabat i la marca de l'estat. A la cuina, abans de cuinar, només hi ha l'estri buit: el plat acabat no surt mai a l'HTML de `cocina.html`.
- Imatges opcionals (`static/img`): el global `img("carpeta/nom.png")` de `backend/imagenes.py` (registrat a `main.py`) torna l'URL local o `None`; sense fitxer es mantenen el dibuix SVG, l'emoji o el fons CSS. S'usen per al xef (`img.xef.xef--<humor>` i, a la cuina, `span.xef-capes` amb `xef-capa--normal|cuina|celebra|preocupat`), els avatars (`img.av--img`), els ingredients de `div.al-plat` (ordre alfabètic), les icones de guix (`img.guix`), els blocs d'afegir (`img.bloc__img`), el logo (`img.marca__logo`) i els fons (`body.amb-fons`). En els estats finals, `escena` afegeix `image.pl-capa.pl-capa--<estat>` de `estats/` i, si l'estat és de fallada, `image.pl-imatge` de `plats/plat_fallit.png`; en `perfecto` el plat és SVG. Els PNG d'estats i plats no surten mai a l'HTML abans de cuinar.
- Línies: `linea`, `linea--activa` (pas que s'està executant), `linea--error` (`linea_error`), `linea--hueco`.
- Concepte de la lliçó (v2.3): `concepte`, `concepte__titol`, `concepte__text`, `concepte__codi`, `concepte__explicacio` (a `cocina.html`); `concepte-fora`, `concepte-fora__frase`, `concepte-fora__codi` (a `resultado.html`, en encertar).
- Predicció (v2.3): a `cocina.html`, `fieldset.prediccio` amb `prediccio__opcio` (opcions fixes i en el mateix ordre a totes les receptes, «No ho sé» per defecte). A `resultado.html`, dins `#resultado` (apareix en acabar l'animació), `prediccio-resultat prediccio-resultat--be|malament` i, si falla, `prediccio-resultat__xef` amb una frase que fa pensar sense dir com arreglar-ho.
- Animació sense JS: `resultado.html` pinta cada frame com a `<li class="frame olla--{{ f.olla }}" style="--i: {{ loop.index0 }}">` i el CSS el mostra amb `animation-delay: calc(var(--i) * 0.6s)`.
- Taula de variables: dins `#olla`, sota els frames de l'olla, `<ol class="frames variables">` amb un `<li class="frame" style="--i: …">` per frame (mateixa animació). Cada `<li>` porta una `table.variables__taula` amb files `variables__fila` per a `voltes`, `temperatura` i cada ingredient amb quantitat > 0 a `frame.estado.ing` (nom visible de `NOM_ING` de `_plats.html`, en ordre alfabètic). La fila que ha canviat respecte del frame anterior porta `variables__fila--canvi`. Els ingredients a 0 no surten mai, perquè revelarien els que la recepta espera.
- Dashboard: P4 posa els seus estils al final de `style.css`, dins d'un bloc comentat `/* === Dashboard (P4) === */`.

### 5.8 Classes (v2.1)

- **Estats:** `preparada` (creada, sala d'espera) → `activa` (el professor l'ha iniciada: es pot cuinar) → `cerrada` (acabada; el professor la pot reobrir, i torna a `activa`).
- **Codi:** automàtic, 4 caràcters sense ambigus (`ABCDEFGHJKLMNPQRSTUVWXYZ23456789`), únic. El professor només posa el nom.
- **Login d'alumne:** la classe ha d'existir i no estar `cerrada`; si no, error en català al login. Si és `preparada`, `/alumno` mostra la sala d'espera i `/alumno/cocina/*` hi redirigeix. Cada login d'alumne emet `alumno_unido`.
- **Login de professor:** només amb el nom (seguretat de demo). El codi de classe és opcional: si és d'una classe seva (o sense propietari) l'obre; si està lliure, crea aquella classe; si és d'un altre professor, error. Sense classe oberta, `/profesor` redirigeix a `/profesor/clases`.
- **Funcions de `db.py` (P2):** `obtener_o_crear_profesor(nombre)`, `crear_clase(profesor_id, nombre, codigo=None, estado="preparada")`, `obtener_clase(codigo)`, `clases_de_profesor(profesor_id)` (amb `n_alumnos`), `cambiar_estado_clase(codigo, estado)`, `abrir_clase_profesor(profesor_id, codigo)`, `asegurar_clase(codigo, ...)` (seed i tests), `borrar_datos_clase(codigo)`.
- **Seed:** crea la classe `3RB` (activa) del professor `Professor`.

### 5.9 Lliçons, comptes, resum i classes adaptades (v2.2)

**Lliçons (`core/contenido/lecciones.json`, generat amb `core/contenido/generar_lecciones.py`).** `{"version", "lecciones": [{"id", "titulo", "concepto", "icona", "descripcion", "recetas": [ids], "intro", "resum"}], "recetas": [...]}`. v2.3: `intro = {"titol", "text", "exemple", "explicacio"}` és la targeta del concepte amb un exemple de Python fora de la cuina (`details.concepte` a `cocina.html`, oberta al primer nivell de la lliçó i plegada als altres); no pot contenir números de les opcions ni ingredients, farcits o noms de clients de les receptes de la lliçó. `resum = {"frase", "exemple"}` és el mateix concepte fora de la cuina, que `resultado.html` mostra només en encertar (`resum_leccion`). `recetas.json` no canvia (4 receptes). Lliçons: `seq_entrepa` (entrepa_n1 ordenar, entrepa_n2 **encaixar**), `bucles_crepes` (crepes_n1..n3), `funcions_esmorzar` (esmorzar_n1 completar, n2 encaixar, n3 depurar), `condicions_pasta` (pasta_n1 completar, n2 depurar). Dins una lliçó, cada nivell es desbloqueja en encertar l'anterior.

**Motor (ampliació compatible: les 4 receptes antigues donen exactament la mateixa sortida).**
- Accions noves: `funcion` (`args: {nombre, parametros}`, `hijos` = cos; defineix, no genera frame), `llamar` (`args: {funcion, <param>: valor}`; executa el cos substituint `@param` als args i `{param}` als textos), `emplatar` (`args: {plat, amb?, per?}` → `platos["per:plat_amb"] += 1`), `si` (`args: {condicion: {campo, op, valor}}`, `hijos` = llavors, `sino` = si no), `hueco` (`args: {hueco: "H1"}`, forat de `encaixar`).
- Tipus nou `encaixar`: la recepta porta `piezas` (blocs per arrossegar, alguns sobren); resposta `{"encaixar": {"H1": "p1", ...}}` (cada peça un cop, tots els forats plens; si no, `ValueError`).
- `clientes: [{nom, vol, espera}]`: el programa es cuina un cop per client (s'atura al primer que falla); camps `cliente:<attr>`, `plat_esperado`, `platos_total`, `plat:<clau>`.
- `Regla.bloque` (regla `paso` només per a aquell bloc), `Opcion.valor` pot ser text, `depurar.concepto_linea` (concepte si la línia marcada és equivocada; per defecte `DENTRO_FUERA_BUCLE`).
- Frames: `cliente` i `estado.platos` només apareixen si la recepta els fa servir. Resultat nou: **`equivocado`** (plat equivocat).
- Funcions noves: `cargar_lecciones`, `obtener_leccion`, `leccion_de_receta`, `siguiente_receta`, `todas_las_recetas`, `registrar_proveedor` (fonts externes de receptes; el backend hi registra les classes adaptades).
- Conceptes nous al catàleg: `PARAMETRO_EQUIVOCADO`, `FUNCION_NO_REUTILIZADA`, `VALOR_FIJO_EN_FUNCION`, `CONDICION_INVERTIDA`.

**Comptes (`backend/cuentas.py`).** Taules noves `cuentas` (usuari únic, nom, rol, `password_hash` PBKDF2, `tutoriales`) i `cuentas_usuarios`. El rol es tria **només en registrar-se**. Un compte d'alumne té una fila d'`usuarios` per classe; un de professor, una sola. Cookie nova `cuenta_id`. L'entrada antiga (nom + rol) només funciona amb `CUINA_LOGIN_DEMO=1` (tests). El seed crea comptes de demo amb contrasenya `cuina` (`professor`, `marc`, `julia`...).

**Taules noves:** `clase_lecciones` (lliçons del dia; per defecte `bucles_crepes`), `resumenes_clase`, `clases_adaptadas` (`estado`: `propuesta`/`aceptada`/`descartada`).

**Rutes noves.** `GET/POST /registre`, `GET/POST /unir` (alumne amb compte s'uneix amb un codi), `POST /profesor/clases` amb camp múltiple `lecciones`, `POST /profesor/clases/{codigo}/lecciones` (emet SSE `lecciones_cambiadas` → l'alumne refresca les comandes), `POST /api/profesor/comptes` (camp `noms`, un per línia), `GET /profesor/fragmento/resum`, `POST /api/profesor/resum`, `POST /api/profesor/adaptada` (camp `alumno_id`), `POST /api/profesor/adaptada/{id}/{acceptar|descartar|regenerar}`, `POST /api/tutorial/{clau}`, `GET /api/veu?text=`.

**IA (§6D i §6E, `backend/ai_classe.py`).** *Resum de final de classe*: l'SQL compta (per alumne i per recepta) i la IA només redacta textos; noms que no són de la classe es descarten; pla B amb estadístiques + catàleg. *Classe adaptada*: la IA només tria **paràmetres** de plantilles tancades (`backend/plantillas.py`: `bucle_completar`, `sequencia_ordenar`, `funcio_completar`, `condicio_completar`); el backend munta les receptes i el motor comprova que la solució surt perfecta i que totes les opcions equivocades fallen; si no, pla B per a aquella recepta. El professor la revisa (amb solució i pistes) i l'accepta; aleshores l'alumne la veu com a «Comanda especial del xef» en aquesta classe o la propera on entri (segueix el compte). `_solucion` no arriba mai a l'alumne.

**Veu (ElevenLabs).** `ELEVENLABS_API_KEY` (i opcionals `ELEVENLABS_VOICE_ID`, `ELEVENLABS_MODEL`) a `.env`, carregat en temps d'execució per `load_dotenv()` a `main.py`. Sense clau o amb error, `/api/veu` respon 204 i el navegador fa servir Web Speech (`ca-ES`).

**Tutorial.** Plantilla `_tutorial.html` (només CSS); claus `alumno_inicio`, `alumno_cocina`, `profesor_dashboard`, `profesor_clases`; es mostra fins que el compte el marca com a vist; `?tutorial=1` el torna a obrir.

---

## 6. Especificació de la IA (`backend/ai.py`)

Totes les crides usen `openai.OpenAI(api_key=os.environ.get("OPENAI_API_KEY"), timeout=8.0)`. Si no hi ha clau, falla la xarxa o es supera el temps, **retorna immediatament el pla B determinista**. El model és el que permeti la clau de l'esdeveniment (confirmar-ho amb l'organització), temperatura 0.3 i sortida JSON estructurada en B i C.

### A. `generar_pista(receta, respuesta, resultado, concepto_erroneo, nivel_pista, pistas_previas, historial) -> {"texto": str, "origen": "ia" | "fallback"}`

- `nivel_pista` 1, 2 o 3.
- `historial`: els **últims 5 intents** de l'alumne (recepta, resultat, concepte erroni). **Aquesta és la memòria per alumne.** Si repeteix el mateix error, la pista ha de plantejar-lo d'una manera diferent de les `pistas_previas`.

**Prompt de sistema (resum):**

```text
Ets un xef amable que ensenya programació a alumnes de 12 a 16 anys. Les receptes són programes.
Escriu en català, màxim 2 frases, to proper.
- Nivell 1: fes una pregunta que faci pensar en el que ha passat a la cuina.
- Nivell 2: digues en quin pas o línia s'ha de fixar, sense dir què canviar.
- Nivell 3: explica el concepte amb una analogia de la vida real amb UN NÚMERO DIFERENT del de la recepta.
Mai diguis quin bloc posar, quin número triar ni quina opció és la correcta.
Mai repeteixis una pista anterior. Si l'alumne repeteix el mateix error (historial), planteja-ho d'una altra manera.
```

**Filtre anti-fuites (obligatori, es passa sempre):**

1. Normalitza el text de la pista: minúscules i sense accents.
2. Si conté **qualsevol** frase de `receta["prohibidas"]`, o supera 280 caràcters, o té més de 2 frases → **descarta-la** i retorna `receta["pistas_fallback"][nivel_pista - 1]` amb `origen: "fallback"`.
3. El filtre **no** bloqueja números de línia en general (el nivell 2 de `completar` ha de poder dir "fixa't en la línia 4"). La línia errònia del nivell 3 (`depurar`) sí que va a `prohibidas`.
4. Les `prohibidas` s'escriuen **sense accents i en minúscules**, en català i castellà si cal.

**Test obligatori (`tests/test_ai_filtro.py`, P2):** cada `pistas_fallback` de cada recepta ha de **passar** el filtre; i frases com "tria el 3" o "repetir 3" han de ser rebutjades.

### B. `diagnosticar_con_historial(intentos_recientes, catalogo) -> {"concepto_erroneo", "confianza", "es_patron", "explicacion_profesor"}` (P1 / opcional)

- Només s'activa si l'alumne acumula ≥ 2 errors seguits del mateix concepte.
- Ha d'escollir **només** de la llista del catàleg. Sortida JSON estructurada.
- Si no hi ha IA, retorna `{"concepto_erroneo": <el de les regles>, "confianza": 1.0, "es_patron": <comptant els intents>}`.

### C. `generar_informe_clase(estadisticas, atascados, avanzados, recetas_disponibles) -> dict`

L'**SQL** compta; la IA només interpreta. Només se li envien dades agregades i com a màxim 3 exemples per concepte.

**Prompt de sistema (resum):**

```text
Ets l'assistent d'un professor de programació. Ajuda'l a DECIDIR, no decideixis per ell.
Escriu suggeriments, mai ordres. Fes servir només les dades donades, no inventis números. Català, frases curtes.
Per a cada problema: per què probablement passa i una idea per explicar-ho a la pissarra.
Les idees de pissarra no han de fer servir els números de les receptes.
```

**Sortida JSON:**

```json
{
  "problemas": [
    {"concepto_erroneo": "BUCLE_DE_MAS", "alumnos": ["Marc", "Júlia"],
     "explicacion_probable": "Probablement creuen que 'repetir N' fa N+1 voltes.",
     "idea_pizarra": "Si et dic que facis 5 salts, quants en fas?"}
  ],
  "necesitan_apoyo": ["Marc", "Júlia"],
  "pueden_avanzar": ["Laia", "Pau"],
  "propuesta_refuerzo": {"grupo": ["Marc", "Júlia"], "receta_id": "batuts_2b", "motivo": "Practicar el bucle en un altre context."}
}
```

- El backend **valida** que cada nom és de la classe i que `receta_id` existeix a `recetas.json` abans de pintar-ho. Si no, descarta aquest element.
- **Pla B sense IA:** es construeix amb `estadisticas` i `catalogo.json` (`nombre`, `descripcion_profesor`, `idea_pizarra`, `receta_refuerzo`). Ha de ser **igual de vàlid per a la demo**.
- Resultat en memòria cau 60 segons per classe.

---

## 7. Repartiment entre els 4 programadors

Cadascú treballa a la **seva branca** (`p1-core`, `p2-backend`, `p3-alumno`, `p4-profesor`) amb el seu agent de Air. Fusions petites i freqüents a `main`.

### P1: Core, motor i tests (`core/`, `tests/test_motor.py`)

- **Primers 30 minuts (desbloqueja l'equip):** `recetas.json` complet (Secció 5.2), `catalogo.json`, `receta_publica()` i `aplanar()` (Secció 5.7), i un `ejecutar()` **provisional** que retorni una sortida fixa amb la forma de la Secció 5.3. Push a `main`.
- **Hora 0–6:** `models.py`, `motor.ejecutar()` real per als 3 tipus, i `tests/test_motor.py` en verd.
- **Tests mínims (han de passar):**

| Cas | Resposta | Resultat esperat |
| :--- | :--- | :--- |
| `crepes_n1` ordre correcte | `b1..b6` | `perfecto` |
| `crepes_n1` ordre correcte amb ingredients intercanviats | `b2,b1,b3,b4,b5,b6` | `perfecto` |
| `crepes_n1` escalfar abans | `b5` primer | `crudo` / `ORDEN_SECUENCIA` |
| `crepes_n1` servir abans d'acabar | `b6` abans de `b5` | `crudo` / `ORDEN_SECUENCIA` |
| `crepes_n2` valor 3 | `H1=3` | `perfecto` |
| `crepes_n2` valor 1 | `H1=1` | `grumos` / `BUCLE_DE_MENOS`, `linea_error = b4` |
| `crepes_n2` valor 4 | `H1=4` | `aguado` / `BUCLE_DE_MAS` |
| `crepes_n3` sense arreglar | línia `b4s`, arranjament `a2` | `salado` / `BUCLE_DE_MENOS` |
| `crepes_n3` correcte | línia `b4s`, arranjament `a1` | `perfecto` |
| `crepes_n3` línia equivocada | línia `b1` | no `ok` / `DENTRO_FUERA_BUCLE` |
| `batuts_2b` valor 4 | `H1=4` | `perfecto` |
| `batuts_2b` valor 5 | `H1=5` | `aguado` / `BUCLE_DE_MAS` |
| Valor fora de les opcions | `H1=7` | `ValueError` |

- **Des de l'hora 6:** ajuda P3 amb els nivells 1 (ordenar) i 3 (depurar) de la interfície.

### P2: Backend, BD, SSE i IA (`backend/db.py`, `bus.py`, `estadisticas.py`, `ai.py`, `seed.py`, `routes_auth.py`, `routes_api.py`, `main.py`)

- **Hora 0–2:** `main.py` (munta routers i `/static`; **després queda congelat**), `db.py` amb les 4 taules, `/login`, i `.env`.
- **Hora 2–6:** `POST /api/intentos`, `seed.py`, `estadisticas.py` amb les funcions de la Secció 5.6.
- **Hora 6–10:** `ai.py` (A i C amb *fallback* i filtre), `bus.py` i `/api/stream`.
- **Tests:** `tests/test_ai_filtro.py`.

### P3: Experiència de l'alumne (`templates/base.html`, `login.html`, `alumno/*`, `routes_alumno.py`, `static/style.css`, `static/app.js`)

- **Hora 0–2:** `base.html`, `login.html`, `style.css` bàsic, `htmx.min.js` local.
- **Hora 2–6:** `inicio.html` (tiquets de comanda estil Overcooked **sense estrès**, "Comanda especial del xef" en daurat) i `cocina.html` amb el nivell 2 (completar) i l'olla SVG animada amb els `frames`.
- **Hora 6–10:** bombolla del xef amb el botó "Necessito una pista", i els nivells 1 i 3 (amb ajuda de P1).
- **Hora 10–14:** equivalent en Python real en encertar, pulir animacions.

### P4: Dashboard del professor, demo i `PROCESO.md` (`templates/profesor/*`, `routes_profesor.py`, `PROCESO.md`)

- **Hora 0–6:** `dashboard.html` amb 3 pestanyes i **dades falses** que respectin la Secció 5.6 (mentre P2 acaba).
- **Hora 6–10:** connecta les 3 pestanyes a `estadisticas.py` i `ai.py`. Pestanya **Classe** (resum de plats d'avui, barres CSS de conceptes erronis en llenguatge humà, exemples reals, alumnes encallats). Pestanya **Alumnes**. Pestanya **Informe i pla de demà** amb **Acceptar / Canviar (caselles d'alumnes) / Descartar**.
- **Hora 10–14:** `PROCESO.md` (captures d'Air, canvis rebutjats i per què, comparació entre agents), vídeo de seguretat de la demo, assaig del guió.

---

## 8. Fases, seed i pla B

### Fases (control al final de cada fase; si no es compleix, es retalla l'abast de la següent)

| Fase | Hores | Control |
| :--- | :--- | :--- |
| 1. Esquelet | 0–2 | Tothom fa login i veu la seva vista. `main.py` congelat. |
| 2. Flux alumne | 2–6 | Un alumne falla `crepes_n2`, veu "grums", demana una pista i després encerta. |
| 3. Flux professor + IA | 6–10 | El professor veu el patró de la classe i assigna `batuts_2b`; l'alumne el veu a l'inici. |
| 4. Nivells 1 i 3 + polir | 10–14 | Els 3 nivells funcionen; assaig de la demo 3 cops. |
| 5. Congelat | **2 hores abans de lliurar** | Només es corregeixen errors. |

### Seed (`backend/seed.py`, classe `3RB`, 12 alumnes)

| Grup | Alumnes | Historial |
| :--- | :--- | :--- |
| `BUCLE_DE_MAS` | Marc, Júlia, Pol, Aina, Biel, Carla, Dani (7) | Falles a `crepes_n2` amb `H1=4`; Marc i Júlia amb **3 fallades seguides** (encallats) |
| `BUCLE_DE_MENOS` | Emma, Nil (2) | Falles a `crepes_n2` amb `H1=1` |
| `DENTRO_FUERA_BUCLE` | Sara (1) | Falla a `crepes_n3` |
| Avançats | Laia, Pau (2) | Tot correcte, sense pistes |

Hi ha també un usuari professor per a la classe (`Professor`, `3RB`).

### Pla B (la demo no pot dependre de la xarxa ni d'SSE)

- **IA:** si falla, pistes escrites a mà i informe construït amb `catalogo.json`.
- **SSE:** cada fragment del dashboard i de l'inici de l'alumne ha de poder refrescar-se també amb `hx-trigger="every 5s"`. S'activa amb una variable (`POLLING=1`) si SSE dona problemes.
- **Vídeo:** gravar la demo completa abans del lliurament.

---

## 9. Convencions d'equip

- **Git:** una branca per persona, commits petits i missatges clars (`Afegeix motor.ejecutar per a completar`). Fer `git pull` abans de començar cada bloc de feina. Revisar els canvis a **Code Review** d'Air abans de fer commit.
- **`.gitignore`:** `.idea/`, `.env`, `.venv/`, `__pycache__/`, `*.db`, `node_modules/`, `dist/`.
- **Fitxers dels altres:** no es toquen. Si cal un canvi, es demana a qui n'és responsable.
- **Contracte:** qualsevol canvi a la Secció 5 s'avisa al grup i s'actualitza aquest document **primer**.
- **Dades falses:** mentre una part no estigui feta, qui la consumeix treballa amb dades falses amb la mateixa forma que la Secció 5.
- **JetBrains Air (criteri 5):** cada persona usa el seu agent sobre la seva part. Almenys una vegada, dos agents diferents fan la mateixa tasca (per exemple, `motor.ejecutar`) i es comparen. Tot es documenta a `PROCESO.md`: què ha fet cada agent, què hem rebutjat i per què.
- **Seguretat:** `OPENAI_API_KEY` només a `.env`. Cap agent no ha de llegir ni mostrar `.env`.

---

## 10. Guió de demo (4 minuts)

1. **Context (30 s):** "Un professor no pot veure 25 pantalles. Els xats li treuen el professor de l'equació. Nosaltres, al revés."
2. **Alumne (90 s):** la Laia obre Crepes nivell 2 i tria `repetir 1`. Cuina: la massa té grums, la línia 4 es posa en vermell. Demana una pista: *"Compara quantes vegades has remenat amb el que demana la recepta."* Ho arregla, crepes perfectes i explicació del bucle amb Python real.
3. **Professor (90 s):** dashboard amb els 12 alumnes del seed. *"7 alumnes repeteixen més vegades de les necessàries"*, amb exemples reals. Genera l'informe: idea per a la pissarra. **Accepta** el reforç `batuts_2b` per a aquests 7.
4. **Tancar el cicle (20 s):** entrem com a Marc: a l'inici té la **Comanda especial del xef**.
5. **Com ho hem fet (20 s):** captures d'Air amb diversos agents i un canvi que vam rebutjar.

### Preguntes que farà el jurat

- **"Això ensenya o només completa la tasca?"** L'error mostra la conseqüència, no l'arranjament; les pistes no revelen la solució i hi ha un filtre amb tests que ho garanteix.
- **"La IA decideix pel professor?"** No: suggereix i el professor accepta, canvia o descarta, amb exemples reals per jutjar.
- **"Per què no un RAG simple?"** Memòria per alumne (historial a les pistes), detecció de patrons de tota la classe i informe en diversos passos.

---

## 11. Criteris d'acceptació de l'MVP

- [ ] Login funciona per a alumne i professor, amb codi de classe.
- [ ] `crepes_n1`, `crepes_n2`, `crepes_n3` es poden jugar de punta a punta.
- [ ] Tots els errors mostren la conseqüència a la cuina i ressalten la línia culpable.
- [ ] Les pistes (3 nivells) funcionen amb IA **i** sense (*fallback*), i passen el filtre.
- [ ] Cada intent queda guardat amb el seu `concepto_erroneo`.
- [ ] El dashboard mostra errors agrupats per concepte, encallats i exemples reals.
- [ ] L'informe de la IA funciona amb IA i sense.
- [ ] El professor pot Acceptar, Canviar i Descartar; l'alumne veu `batuts_2b` a l'inici (també en recarregar).
- [ ] `pytest` en verd.
- [ ] `PROCESO.md` amb captures d'Air i canvis rebutjats.
- [ ] Vídeo de la demo gravat.
