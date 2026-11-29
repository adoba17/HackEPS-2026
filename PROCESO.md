<!-- Propietari: P4 -->
# PROCESO — Registre d'ús d'agents a Air i decisions

## Decisió de stack

L'equip va lliurar dos prototips HTML: un joc de blocs en React + Babel + Google
Fonts via CDN, i un dashboard del professor amb dades simulades. S'han **rebutjat
com a codi final** i s'han portat a la stack acordada a `SPEC_UNIFICAT.md` §2:

- **Acceptat:** Jinja2 + HTMX local (`static/htmx.min.js`, v2.0.4) + CSS/SVG propis.
- **Rebutjat:** React, Babel i CDNs en execució (§2 ho prohibeix i trenca el
  contracte de desplegament d'un sol servidor sense Node).
- **Rebutjat:** xifres simulades al dashboard: ara tot ve de `estadisticas.py`.

La lògica del prototip d'alumne estava tallada a `runSinglePass`, així que s'ha
reescrit amb JS vainilla a `static/app.js` només per a la interacció dels blocs,
els controls locals, l'SSE i el polling; el simulador real continua sent
`core.motor.ejecutar()`.

Els fitxers HTML dels prototips s'han eliminat del repositori; la interfície
definitiva és la que serveixen les plantilles de `templates/`.

## Fitxers completats amb autorització de l'equip

- P3: `templates/base.html`, `login.html`, `alumno/inicio.html`,
  `alumno/cocina.html`, `alumno/fragmentos/resultado.html`,
  `alumno/fragmentos/burbuja_pista.html`, `backend/routes_alumno.py`,
  `static/style.css` (base), `static/app.js`.
- P4: `templates/profesor/*` (el fragment `#informe` va dins
  `panel_informe.html` per evitar niar-lo), `backend/routes_profesor.py`,
  `PROCESO.md`.
- Integració: `backend/main.py` munta els routers; `tests/test_integracion_alumno.py`
  i `tests/test_integracion_profesor.py` proven el flux amb motor, BD i plantilles reals.
- En aquesta sessió s'han reescrit `alumno/cocina.html`, `alumno/inicio.html`,
  `static/style.css` i `static/app.js` amb autorització explícita de l'usuari
  per replicar la interfície del prototip lliurat.

## Criteri pedagògic aplicat

- El fragment de resultat mostra la conseqüència (`mensaje`) i anima les `frames`,
  però **no** mostra la línia culpable a l'exercici de depurar (§1): a `crepes_n3`
  la línia `b4s` és precisament el que l'alumne ha de trobar. Per a `ordenar` i
  `completar`, sí que es ressalta la línia amb `linea--error` / `linea--activa`.
- Les opcions de `huecos` i `arreglos` que arriben a la plantilla són les de
  `receta_publica()`: sense `correcto`, `concepto_erroneo` ni `reglas`.
- El professor veu els noms humans de `catalogo.json`, mai els codis interns.
- Els blocs, les peces i els arranjaments que rep l'alumne tenen ids opacs
  (`x1…` en ordre de visualització, `y1…` i `z1…` barrejats per hash amb l'id de
  l'alumne) segons `backend/ids_publicos.py`. La resposta es tradueix als ids del contingut abans
  de cridar el motor i de desar l'intent, així l'ordre numèric dels ids de la
  pantalla no revela la solució ni l'opció correcta, i l'informe del professor
  continua mostrant els textos de les receptes. Els errors de validació del
  motor són genèrics perquè alguns enumeraven ids en ordre de solució.

## Interfície lliurada

- Tauler del professor: estat de la classe (`preparada` / `activa` / `cerrada`)
  amb «Iniciar la classe» i «Acabar la classe», indicador `EN DIRECTE` i
  polling cada 5 s com a pla B. Les pestanyes mostren la sala d'espera, els
  avisos (encallats, conceptes que fallen a molts alumnes, qui va bé), les
  dades de la classe i l'informe. Avisos, fitxes i barres venen de
  `estadisticas` + `db`; només s'han afegit claus noves als contexts, sense
  canviar els noms del contracte §5.7.
- L'informe es genera des de la BD amb `POST /api/profesor/informe` i mostra els
  conceptes amb patró detectat i qui necessita suport o pot avançar. Tota
  proposta de la IA es pot Acceptar, Canviar o Descartar des del mateix fragment.
- Workspace de l'alumne: capçalera amb `Lliçons i Exercicis`, `Cuina Lliure
  (Comandes)`, `★ 0/8` i perfil; barra de lliçons; enunciat/xef/pista,
  `La teva recepta` (full pautat) i `El teu programa` amb paleta de blocs,
  `1x`, `Reinicia`, `Buida` i `Cuinar`.
- El cronòmetre, `Vist ✓` i les estrelles són controls locals del navegador:
  no tenen contracte ni es desan a la BD. La pausa/represa de la lliçó i
  l'esdeveniment `estado_licion` es van contemplar durant el disseny, però
  **no s'han implementat** i no formen part del lliurament. L'inici i la fi de
  la classe usen l'endpoint existent `POST /profesor/clases/{codigo}/estado`
  i emeten `clase_iniciada` / `clase_cerrada` per SSE.
- `Veure Python` resta desactivat fins que el motor respon `ok`; llavors només
  desplaça la vista al codi que ja ha arribat a `resultado.html`.

## Verificació de la neteja final

- `pytest -q`: **176 passed**.
- `compileall -q backend core tests` i `node --check static/app.js`: nets.
- Smoke amb `uvicorn` real i BD temporal: `/`, `/api/seed`, login del professor
  i de l'alumne amb els comptes del seed, `/profesor`, `/api/profesor/informe` i
  `/alumno`: tot 200/303, sense errors. S'han cuinat `crepes_n1` i `crepes_n2`
  llegint la pantalla i `crepes_n3` amb ids opacs (`x7` i el `z` de cada alumne):
  encert, sense
  ids interns (`b3s`, `a1`, `b4s`) al fragment, descripció llegible a l'informe
  del professor i 422 genèric sense ids de la solució. No s'ha fet una revisió
  visual al navegador; la guia de `README.md` explica com provar la demo.

## Pendent de l'equip (no inventat aquí)

- Captures de les sessions d'Air i el vídeo de la demo (§11) s'han de gravar amb
  les eines de l'equip; aquest registre documenta les decisions, no les captura.
