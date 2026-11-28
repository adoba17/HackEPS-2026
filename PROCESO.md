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
- El cronòmetre, `Vist ✓` i les estrelles són controls locals del navegador.
  `Pausa` i `Acabar lliçó` ja **no** ho són: criden `POST /api/profesor/llicio`
  amb `accion=pausa|reanudar|acabar`, i l'estat arriba a l'alumne per SSE.
- `Acabar lliçó` obre la pestanya d'informe i torna el fragment real generat
  des de la BD, amb el desglossament «Què ha de millorar cada alumne».
- `Veure Python` resta desactivat fins que el motor respon `ok`; llavors només
  desplaça la vista al codi que ja ha arribat a `resultado.html`.

## Extensió acordada de §5.7 (aquesta sessió)

L'equip ha aprovat ampliar el contracte amb tres noms nous, perquè §5.7 només
preveia `nuevo_intento` i `nueva_asignacion` i no permetia dir a l'alumne que
la lliçó s'ha pausat o acabat:

| Afegitó | Forma | Ús |
| :--- | :--- | :--- |
| `POST /api/profesor/llicio` | camp `accion` = `pausa` / `reanudar` / `acabar` | publica l'estat i, en acabar, retorna el fragment `#informe` |
| Event SSE `estado_licion` | `{"estado": "pausada"\|"en_curs"\|"acabada", "mensaje": str}` | `app.js` mostra `#estat-llicio` a l'alumne |
| Variable `informe_alumnos` | `[{"id", "nombre", "intentos", "aciertos", "pistas", "temas", "mejora"}]` | taula de millores per alumne a `informe_contenido.html` |

És additiu: no es canvia cap nom ni forma dels elements existents de §5.7.
**Pendent de l'equip:** reflectir aquestes tres línies a `SPEC_UNIFICAT.md` §5.5,
§5.7 (variables i events SSE) perquè backend i vistes hi treballin amb el
mateix contracte; aquí només s'ha documentat la decisió.

## Verificació

- `pytest -q`: **106 passed**.
- `compileall -q backend core tests` i `node --check static/app.js`: nets.
- Smoke amb `uvicorn` real: login, static (CSS/JS/HTMX), seed, dashboard,
  panels, informe, inici/cuina de l'alumne, intent fallit amb missatge, SSE
  `: connectat` i recepció de `estado_licion` amb `estado=acabada` després de
  `POST /api/profesor/llicio`. Cap 500.

## Pendent de l'equip (no inventat aquí)

- Captures de les sessions d'Air i el vídeo de la demo (§11) s'han de gravar amb
  les eines de l'equip; aquest registre documenta les decisions, no les captura.
