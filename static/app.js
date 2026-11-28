// Propietari: P3 — SSE, polling opcional i interacció dels blocs (sense React).
(function () {
  const body = document.body;
  const profesor = body.dataset.role === "profesor";
  const alumno = body.dataset.role === "alumno";

  // Pla B (SPEC §8): POLLING=1 refresca cada 5 s, sense tocar l'informe obert.
  function activarPolling() {
    if (body.dataset.polling !== "1" || !window.htmx) return;
    setInterval(() => {
      const panel = document.getElementById("panel");
      if (panel && profesor && body.dataset.tabActiva !== "informe") {
        htmx.trigger(panel, "refrescar-panel");
      }
      const comandas = document.getElementById("comandas");
      if (comandas && alumno) htmx.trigger(body, "refrescar-comandas");
    }, 5000);
  }

  // SSE: el professor refresca el panell; l'alumne refresca les comandes.
  function activarStream() {
    if (!body.dataset.role || !body.dataset.classCode || !window.EventSource) return;
    const url = "/api/stream?class_code=" + encodeURIComponent(body.dataset.classCode);
    const source = new EventSource(url);
    source.addEventListener("nuevo_intento", () => {
      const panel = document.getElementById("panel");
      if (profesor && panel && window.htmx && body.dataset.tabActiva !== "informe") {
        htmx.trigger(panel, "refrescar-panel");
      }
    });
    source.addEventListener("nueva_asignacion", (event) => {
      if (!alumno || !window.htmx) return;
      try {
        const data = JSON.parse(event.data);
        if ((data.alumno_ids || []).map(String).includes(body.dataset.userId)) {
          htmx.trigger(body, "refrescar-comandas");
          toast("Nova comanda del professor: " + (data.titulo || "recepta de reforç"));
        }
      } catch (e) { /* event ignorat */ }
    });
    // Estat de la lliçó (pausa, represa i final) envoyat pel professor.
    source.addEventListener("estado_licion", (event) => {
      if (!alumno) return;
      try {
        const data = JSON.parse(event.data);
        const banner = document.getElementById("estat-llicio");
        if (banner) {
          banner.textContent = data.mensaje || "Canvi d'estat de la lliçó.";
          banner.hidden = false;
        }
        body.dataset.llicio = data.estado || "";
        toast(data.mensaje || "La lliçó ha canviat d'estat.");
      } catch (e) { /* event ignorat */ }
    });
  }

  function avisar(form, text) {
    const aviso = form.querySelector(".aviso-js");
    if (aviso) { aviso.textContent = text; aviso.hidden = false; }
  }

  // So local (Web Audio), sense fitxers ni xarxa; es pot silenciar.
  function playSound(tipo) {
    if (body.dataset.sonido === "silenciat") return;
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      const ctx = new Ctx();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      const ahora = ctx.currentTime;
      osc.connect(gain); gain.connect(ctx.destination);
      osc.type = tipo === "fail" ? "sawtooth" : "sine";
      osc.frequency.setValueAtTime(tipo === "fail" ? 220 : 520, ahora);
      if (tipo === "win") osc.frequency.exponentialRampToValueAtTime(880, ahora + 0.22);
      gain.gain.setValueAtTime(0.08, ahora);
      gain.gain.exponentialRampToValueAtTime(0.001, ahora + 0.24);
      osc.start(ahora); osc.stop(ahora + 0.25);
    } catch (e) { /* so opcional */ }
  }

  function marcar(boton, grupo) {
    const form = boton.closest("form");
    if (!form) return;
    form.querySelectorAll('[data-grupo="' + grupo + '"]').forEach((b) => {
      b.setAttribute("aria-pressed", String(b === boton));
    });
  }

  // --- Professor: cronòmetre, avisos i accions locals -----------------------
  function iniciarRelotge() {
    const rellotge = document.querySelector("[data-cronometre]");
    if (!rellotge || !profesor) return;
    const inici = Date.now();
    let pausat = false;
    let acabat = false;
    let segons = 0;
    const pintar = () => {
      rellotge.textContent = String(Math.floor(segons / 60)).padStart(2, "0") + ":" +
        String(segons % 60).padStart(2, "0");
    };
    setInterval(() => {
      if (pausat || acabat) return;
      segons = Math.floor((Date.now() - inici) / 1000);
      pintar();
    }, 1000);
    body.dataset.relotge = "en_curs";
    body.addEventListener("accio-professor", (event) => {
      const accio = event.detail;
      if (accio === "pausa") {
        if (acabat) return;
        pausat = !pausat;
        body.dataset.relotge = pausat ? "pausat" : "en_curs";
        toast(pausat ? "Lliçó en pausa" : "Lliçó represa");
      } else if (accio === "acabar") {
        acabat = true;
        body.dataset.relotge = "acabat";
        toast("Lliçó acabada. Bon treball!");
      }
    });
  }

  function filtrarAvisos() {
    const mode = body.dataset.avisos || "pendents";
    document.querySelectorAll(".aviso").forEach((aviso) => {
      aviso.hidden = mode === "pendents" && aviso.dataset.visto === "1";
    });
  }

  function actualizarContadorAvisos() {
    const contador = document.querySelector("[data-avisos-pendents]");
    if (contador) contador.textContent = String(
      document.querySelectorAll('.aviso[data-visto="0"]').length
    );
  }

  function toast(text) {
    const desti = document.getElementById("toast");
    if (desti) desti.textContent = text;
  }

  // --- Alumne: paleta i programa -------------------------------------------
  function icono(accion) {
    return accion === "anadir" ? "🥣" : accion === "calentar" ? "🔥" :
      accion === "servir" ? "🍽️" : "🔁";
  }

  function nuevoBloque(tile) {
    const bloque = document.createElement("div");
    bloque.className = "bloque bloque--" + (tile.dataset.accion || "paso");
    bloque.dataset.bloque = tile.dataset.paletteBloque || "";
    bloque.dataset.texto = tile.dataset.texto || "";
    bloque.dataset.accion = tile.dataset.accion || "";
    bloque.innerHTML = '<span class="bloque__icono" aria-hidden="true">' + icono(bloque.dataset.accion) +
      '</span><span class="bloque__texto"></span><span class="bloque__actions">' +
      '<button type="button" class="icon-btn" data-action="mover" data-dir="up" aria-label="Pujar">↑</button>' +
      '<button type="button" class="icon-btn" data-action="mover" data-dir="down" aria-label="Baixar">↓</button>' +
      '<button type="button" class="icon-btn" data-action="quitar" aria-label="Treure">✕</button></span>';
    bloque.querySelector(".bloque__texto").textContent = bloque.dataset.texto;
    return bloque;
  }

  function anadirBloque(form, tile) {
    const programa = form.querySelector("#programa");
    if (!programa) return;
    const id = tile.dataset.paletteBloque;
    if (id && programa.querySelector('[data-bloque="' + id + '"]')) {
      avisar(form, "Aquest bloc ja és al teu programa.");
      return;
    }
    programa.appendChild(nuevoBloque(tile));
    playSound("add");
    const aviso = form.querySelector(".aviso-js");
    if (aviso) aviso.hidden = true;
  }

  function responder(form) {
    const tipo = form.dataset.tipo;
    if (tipo === "ordenar") {
      const orden = Array.from(form.querySelectorAll("#programa .bloque[data-bloque]"))
        .map((n) => n.dataset.bloque);
      if (orden.length !== Number(form.dataset.numBloques || orden.length) ||
          new Set(orden).size !== orden.length) {
        avisar(form, "Posa tots els passos al programa, sense repetir-ne cap.");
        return null;
      }
      return { orden: orden };
    }
    if (tipo === "completar") {
      const hueco = form.querySelector("#programa .bloque--hueco[data-hueco]");
      if (!hueco) { avisar(form, "No trobo el bucle per completar."); return null; }
      const valor = Number(hueco.dataset.valor);
      if (!Number.isFinite(valor)) { avisar(form, "Tria un número per al bucle abans de cuinar."); return null; }
      const huecos = {};
      huecos[hueco.dataset.hueco] = valor;
      return { huecos: huecos };
    }
    const linea = form.querySelector('[data-grupo="linea"][aria-pressed="true"]');
    const arreglo = form.querySelector('[data-grupo="arreglo"][aria-pressed="true"]');
    if (!linea || !arreglo) { avisar(form, "Tria la línia i com arreglar-la abans de cuinar."); return null; }
    return { linea: linea.dataset.linea, arreglo: arreglo.dataset.arreglo };
  }

  function cambiarValor(boton) {
    const hueco = boton.closest(".bloque--hueco");
    if (!hueco) return;
    let opciones = [];
    try { opciones = JSON.parse(hueco.dataset.opciones || "[]"); } catch (e) { opciones = []; }
    if (!opciones.length) return;
    const actual = opciones.indexOf(Number(hueco.dataset.valor));
    const siguiente = (actual + (boton.dataset.dir === "up" ? 1 : opciones.length - 1)) % opciones.length;
    hueco.dataset.valor = String(opciones[siguiente]);
    const texto = hueco.querySelector("[data-valor-texto]");
    if (texto) texto.textContent = String(opciones[siguiente]);
  }

  function moverBloque(boton) {
    const bloque = boton.closest(".bloque");
    const contenedor = bloque && bloque.parentElement;
    const otra = boton.dataset.dir === "up" ? bloque.previousElementSibling : bloque.nextElementSibling;
    if (contenedor && otra && otra.classList.contains("bloque")) {
      if (boton.dataset.dir === "up") contenedor.insertBefore(bloque, otra);
      else contenedor.insertBefore(otra, bloque);
    }
  }

  document.addEventListener("click", (event) => {
    // Pestanyes del professor (i acció ràpida des d'un avís).
    const pestanya = event.target.closest("[data-tab]");
    if (pestanya && window.htmx) {
      document.querySelectorAll("[data-tab]").forEach((b) => {
        b.classList.toggle("is-on", b === pestanya);
      });
      body.dataset.tabActiva = pestanya.dataset.tab;
      const panel = document.getElementById("panel");
      if (panel) {
        panel.setAttribute("hx-get", "/profesor/fragmento/" + pestanya.dataset.tab);
        htmx.trigger(panel, "refrescar-panel");
      }
      const idAlumne = pestanya.dataset.obrirAlumne;
      if (idAlumne) {
        const fila = document.querySelector('[data-alumno-id="' + idAlumne + '"]');
        if (fila) fila.scrollIntoView({ block: "center", behavior: "smooth" });
      }
      return;
    }

    const filtre = event.target.closest("[data-aviso-tab]");
    if (filtre) {
      body.dataset.avisos = filtre.dataset.avisoTab;
      document.querySelectorAll("[data-aviso-tab]").forEach((b) => {
        b.classList.toggle("is-on", b === filtre);
      });
      filtrarAvisos();
      return;
    }

    const boton = event.target.closest("[data-action]");
    if (!boton) return;
    const accion = boton.dataset.action;
    const aviso = boton.closest(".aviso");
    const form = boton.closest("form");

    if (accion === "modo") {
      if (boton.dataset.href) window.location.href = boton.dataset.href;
      return;
    }
    if (accion === "sonido") {
      const silenciado = body.dataset.sonido === "silenciat";
      body.dataset.sonido = silenciado ? "actiu" : "silenciat";
      boton.textContent = silenciado ? "🔊" : "🔇";
      boton.setAttribute("title", silenciado ? "Silencia el so" : "Activa el so");
      return;
    }
    if (accion === "pista") {
      const destino = boton.getAttribute("hx-post");
      if (destino && window.htmx) htmx.trigger(boton, "click");
      else toast("Cuina primer per demanar una pista.");
      return;
    }

    if (accion === "pausa" || accion === "acabar") {
      body.dispatchEvent(new CustomEvent("accio-professor", { detail: accion }));
      const icono = accion === "pausa" ? (body.dataset.relotge === "pausat" ? "▶ Continuar" : "⏸ Pausa") : "⏹ Acabar lliçó";
      boton.textContent = icono;

      const formLlicio = document.getElementById("form-llicio");
      const accionInput = document.getElementById("accion-llicio");
      if (formLlicio && accionInput && window.htmx) {
        accionInput.value = accion === "acabar"
          ? "acabar"
          : (body.dataset.relotge === "pausat" ? "pausa" : "reanudar");
        if (accion === "acabar") {
          const panel = document.getElementById("panel");
          document.querySelectorAll("[data-tab]").forEach((b) => {
            b.classList.toggle("is-on", b.dataset.tab === "informe");
          });
          body.dataset.tabActiva = "informe";
          if (panel) panel.setAttribute("hx-get", "/profesor/fragmento/informe");
          formLlicio.setAttribute("hx-target", "#panel");
          toast("Acabant la lliçó…");
        } else {
          formLlicio.setAttribute("hx-target", "#estat-professor");
        }
        htmx.trigger(formLlicio, "submit");
      }
      return;
    }
    if (accion === "vist" && aviso) {
      aviso.dataset.visto = aviso.dataset.visto === "1" ? "0" : "1";
      actualizarContadorAvisos();
      filtrarAvisos();
      return;
    }
    if (accion === "idea-pizarra" && aviso) {
      const idea = aviso.querySelector(".idea");
      if (idea) idea.hidden = !idea.hidden;
      return;
    }
    if (!form) return;

    if (accion === "mover") moverBloque(boton);
    else if (accion === "quitar") {
      const bloque = boton.closest(".bloque");
      if (bloque) bloque.remove();
    } else if (accion === "valor") cambiarValor(boton);
    else if (accion === "elegir") marcar(boton, boton.dataset.grupo);
    else if (accion === "descartar") {
      const contenedor = document.getElementById("informe");
      if (contenedor) {
        contenedor.innerHTML = '<div class="speech speech--pista"><div class="speech__title">Proposta descartada</div>' +
          '<div class="speech__text">Tothom segueix el pla normal. Pots generar un altre informe quan vulguis.</div></div>';
      }
    } else if (accion === "velocidad") {
      const velocidades = ["1", "1.5", "2", "0.5"];
      const i = velocidades.indexOf(form.dataset.velocidad || "1");
      form.dataset.velocidad = velocidades[(i + 1) % velocidades.length];
      boton.textContent = form.dataset.velocidad + "x";
    } else if (accion === "reiniciar") {
      if (form.dataset.ordenInicial) {
        const programa = form.querySelector("#programa");
        if (programa) programa.innerHTML = form.dataset.ordenInicial;
        form.querySelectorAll('[data-grupo]').forEach((b) => b.setAttribute("aria-pressed", "false"));
        form.querySelectorAll(".bloque--hueco").forEach((h) => {
          const opciones = JSON.parse(h.dataset.opciones || "[]");
          if (opciones.length) {
            h.dataset.valor = String(opciones[0]);
            const t = h.querySelector("[data-valor-texto]");
            if (t) t.textContent = String(opciones[0]);
          }
        });
      }
      const aviso = form.querySelector(".aviso-js");
      if (aviso) aviso.hidden = true;
    } else if (accion === "buidar") {
      const programa = form.querySelector("#programa");
      if (programa) programa.innerHTML = "";
      form.querySelectorAll('[data-grupo]').forEach((b) => b.setAttribute("aria-pressed", "false"));
    } else if (accion === "cuinar") {
      iniciar(form);
      const respuesta = responder(form);
      if (!respuesta) return;
      const avisoError = form.querySelector(".aviso-js");
      if (avisoError) avisoError.hidden = true;
      form.querySelector('[name="respuesta_json"]').value = JSON.stringify(respuesta);
      const duracion = Math.max(1, Math.round((Date.now() - Number(form.dataset.inici)) / 1000));
      form.querySelector('[name="segundos"]').value = String(duracion);
      if (window.htmx) htmx.trigger(form, "submit");
      else form.submit();
    }
  });

  // Paleta de blocs: pestanyes, clic i arrossegament.
  document.addEventListener("click", (event) => {
    const tab = event.target.closest("[data-palette-tab]");
    if (tab) {
      document.querySelectorAll("[data-palette-tab]").forEach((b) => b.classList.toggle("is-on", b === tab));
      document.querySelectorAll(".palette-tile").forEach((tile) => {
        tile.hidden = tile.dataset.categoria !== tab.dataset.paletteTab;
      });
      return;
    }
    const tile = event.target.closest("[data-palette-bloque]");
    if (tile) {
      const form = tile.closest("form");
      if (form) anadirBloque(form, tile);
    }
  });

  document.addEventListener("dragstart", (event) => {
    const tile = event.target.closest("[data-palette-bloque]");
    if (tile && event.dataTransfer) event.dataTransfer.setData("text/plain", tile.dataset.paletteBloque);
  });
  document.addEventListener("dragover", (event) => {
    if (event.target.closest("#programa")) event.preventDefault();
  });
  document.addEventListener("drop", (event) => {
    const programa = event.target.closest("#programa");
    if (!programa || !event.dataTransfer) return;
    event.preventDefault();
    const id = event.dataTransfer.getData("text/plain");
    const tile = document.querySelector('[data-palette-bloque="' + id + '"]');
    const form = programa.closest("form");
    if (tile && form) anadirBloque(form, tile);
  });

  // Animació de l'olla i il·luminació dels passos, seguint els frames del resultat.
  let temporitzador = null;
  function lineaDe(id) {
    return Array.from(document.querySelectorAll("#receta .linea[data-bloque]"))
      .find((n) => n.dataset.bloque === id);
  }
  function netejaActives() {
    document.querySelectorAll(".linea--activa").forEach((n) => n.classList.remove("linea--activa"));
  }
  function netejaLinees() {
    netejaActives();
    document.querySelectorAll(".linea--error").forEach((n) => n.classList.remove("linea--error"));
  }
  document.addEventListener("htmx:afterSwap", (event) => {
    if (event.target && event.target.id === "panel") {
      actualizarContadorAvisos();
      filtrarAvisos();
      return;
    }
    if (event.target && event.target.id === "pista") {
      const burbuja = event.target.querySelector(".burbuja[data-quedan]");
      if (burbuja) {
        const restants = document.querySelector("[data-pistes-restants]");
        if (restants) restants.textContent = burbuja.dataset.quedan;
      }
      return;
    }
    if (!event.target || event.target.id !== "resultado") return;
    const olla = document.getElementById("olla");
    const frames = Array.from(event.target.querySelectorAll(".frame[data-olla]"));
    const cap = event.target.firstElementChild;
    const acierto = !!event.target.querySelector(".speech--ok");
    const verPython = document.querySelector("[data-ver-python]");
    if (verPython) {
      verPython.disabled = !acierto;
      verPython.title = acierto ? "Mostra el codi Python de la recepta" : "Disponible quan acabis la recepta";
    }
    document.querySelectorAll(".python-box").forEach((caja) => { caja.hidden = true; });
    const botonPista = document.getElementById("btn-pista");
    const accionPista = event.target.querySelector('[hx-post$="/pista"]');
    if (botonPista) {
      if (accionPista) {
        botonPista.setAttribute("hx-post", accionPista.getAttribute("hx-post"));
        botonPista.setAttribute("hx-target", "#pista");
        botonPista.setAttribute("hx-swap", "innerHTML");
        botonPista.disabled = false;
        if (window.htmx) htmx.process(botonPista);
      } else {
        botonPista.removeAttribute("hx-post");
        botonPista.disabled = true;
      }
    }
    if (acierto) playSound("win");
    const restants = document.querySelector("[data-pistes-restants]");
    if (restants) restants.textContent = "3";
    if (temporitzador) clearInterval(temporitzador);
    netejaLinees();
    if (cap && cap.dataset.tipo !== "depurar" && cap.dataset.lineaError) {
      const culpable = lineaDe(cap.dataset.lineaError);
      if (culpable) culpable.classList.add("linea--error");
    }
    if (!olla || !frames.length) return;
    const form = document.getElementById("formulario-cuina");
    const velocidad = Number((form && form.dataset.velocidad) || 1) || 1;
    let i = 0;
    const pintar = () => {
      const frame = frames[i];
      olla.className = "olla olla--" + frame.dataset.olla;
      if (cap && cap.dataset.tipo !== "depurar") {
        netejaActives();
        const actual = frame.dataset.bloque && lineaDe(frame.dataset.bloque);
        if (actual) actual.classList.add("linea--activa");
      }
    };
    pintar();
    temporitzador = setInterval(() => {
      i += 1;
      if (i >= frames.length) { clearInterval(temporitzador); temporitzador = null; return; }
      pintar();
    }, 600 / velocidad);
  });

  document.addEventListener("htmx:beforeRequest", (event) => {
    if (event.target && event.target.id === "formulario-cuina") {
      if (temporitzador) { clearInterval(temporitzador); temporitzador = null; }
      netejaLinees();
      const olla = document.getElementById("olla");
      if (olla) olla.className = "olla olla--vacia";
    }
  });

  document.addEventListener("click", (event) => {
    const boton = event.target.closest("[data-ver-python]");
    if (!boton || boton.disabled) return;
    const cajas = document.querySelectorAll(".python-box");
    if (!cajas.length) return;
    const visible = Array.from(cajas).some((caja) => !caja.hidden);
    cajas.forEach((caja) => { caja.hidden = visible; });
    if (!visible) cajas[0].scrollIntoView({ block: "center", behavior: "smooth" });
  });

  function iniciar(form) {
    if (form && !form.dataset.inici) {
      form.dataset.inici = String(Date.now());
      const programa = form.querySelector("#programa");
      if (programa) form.dataset.ordenInicial = programa.innerHTML;
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    const pestanyaInicial = document.querySelector(".tab-btn.is-on[data-palette-tab]");
    if (pestanyaInicial) {
      document.querySelectorAll(".palette-tile").forEach((tile) => {
        tile.hidden = tile.dataset.categoria !== pestanyaInicial.dataset.paletteTab;
      });
    }
    iniciar(document.getElementById("formulario-cuina"));
    if (profesor && !body.dataset.tabActiva) body.dataset.tabActiva = "clase";
    if (profesor) { iniciarRelotge(); actualizarContadorAvisos(); filtrarAvisos(); }
    activarPolling();
    activarStream();
  });
})();
