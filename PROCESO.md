<!-- Propietari: P4 -->
# PROCESO — Registre d'ús d'agents a Air i decisions

## Decisió de stack (aquesta sessió)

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

## Fitxers completats amb autorització de l'equip

- P3: `templates/base.html`, `login.html`, `alumno/inicio.html`,
  `alumno/cocina.html`, `alumno/fragmentos/resultado.html`,
  `alumno/fragmentos/burbuja_pista.html`, `backend/routes_alumno.py`,
  `static/style.css` (base), `static/app.js`.
- P4: `templates/profesor/*` (inclòs el parcial intern `informe_contenido.html`
  per evitar niar `#informe`), `backend/routes_profesor.py`, `PROCESO.md`.
- Integració: `backend/main.py` munta els 4 routers; `tests/test_app_funcional.py`
  i `tests/test_integracion_p1p2.py` proven el flux amb motor i plantilles reals.

## Criteri pedagògic aplicat

- El fragment de resultat mostra la conseqüència (`mensaje`) i anima les `frames`,
  però **no** mostra la línia culpable a l'exercici de depurar (§1): a `crepes_n3`
  la línia `b4s` és precisament el que l'alumne ha de trobar. Per a `ordenar` i
  `completar`, sí que es ressalta la línia amb `linea--error` / `linea--activa`.
- Les opcions de `huecos` i `arreglos` que arriben a la plantilla són les de
  `receta_publica()`: sense `correcto`, `concepto_erroneo` ni `reglas`.
- El professor veu els noms humans de `catalogo.json`, mai els codis interns.

## Interfície final (revisió de poder)

- Tauler del professor: capçalera `EN DIRECTE` amb cronòmetre, `Pausa` i
  `Acabar lliçó`; columnes `Avisos` (Pendents/Tots), `La classe` (4 mètriques i
  12 fitxes), `Què falla ara` i `Per exercici`. Avisos, fitxes i barres venen de
  `estadisticas` + `db`; només s'han afegit claus noves als contexts, sense
  canviar els noms del contracte §5.7.
- Workspace de l'alumne: capçalera amb `Lliçons i Exercicis`, `Cuina Lliure
  (Comandes)`, `★ 0/8` i perfil; barra de lliçons; enunciat/xef/pista,
  `La teva recepta` (full pautat) i `El teu programa` amb paleta de blocs,
  `1x`, `Reinicia`, `Buida` i `Cuinar`.
- El cronòmetre, `Pausa`, `Acabar lliçó`, `Vist ✓` i les estrelles són controls
  locals del navegador: no s'han inventat endpoints nous. SSE i `POLLING=1`
  continuen refrescant `#panel` i `#comandas`.
- `Veure Python` resta desactivat fins que el motor respon `ok`; llavors només
  desplaça la vista al codi que ja ha arribat a `resultado.html`.

## Verificació

- `pytest -q`: **105 passed**.
- `compileall -q backend core tests` i `node --check static/app.js`: nets.
- Smoke amb `uvicorn` real: login, static (CSS/JS/HTMX), seed, dashboard,
  panels, informe, inici/cuina de l'alumne, intent fallit amb missatge i SSE
  `: connectat`. Cap 500.

## Pendent de l'equip (no inventat aquí)

- Captures de les sessions d'Air i el vídeo de la demo (§11) s'han de gravar amb
  les eines de l'equip; aquest registre documenta les decisions, no les captura.
