// Propietari: P3 — escolta SSE i dispara events HTMX; serialitza la resposta de la cuina.
// Cap resultat es calcula aquí: només es mou el que l'alumne ordena o arrossega i
// s'envia el que ha triat. L'animació dels frames és tota CSS (resultado.html).
(function () {
  "use strict";
  var body = document.body;

  // 1. SSE (Secció 5.7 i 5.8). Si falla, el pla B és el polling (POLLING=1).
  var classe = body.dataset.classCode;
  if (classe && window.EventSource) {
    var fonts = new EventSource("/api/stream?class_code=" + encodeURIComponent(classe));
    ["nuevo_intento", "alumno_unido"].forEach(function (nom) {
      fonts.addEventListener(nom, function () {
        if (body.dataset.role === "profesor") htmx.trigger(body, "refrescar-panel");
      });
    });
    ["clase_iniciada", "clase_cerrada"].forEach(function (nom) {
      fonts.addEventListener(nom, function () {
        if (body.dataset.role === "alumno") window.location.reload();
      });
    });
    fonts.addEventListener("lecciones_cambiadas", function () {
      if (body.dataset.role === "alumno") htmx.trigger(body, "refrescar-comandas");
    });
    fonts.addEventListener("nueva_asignacion", function (e) {
      var dades = {};
      try { dades = JSON.parse(e.data); } catch (err) { return; }
      var ids = (dades.alumno_ids || []).map(String);
      if (body.dataset.role === "alumno" && ids.indexOf(body.dataset.userId) !== -1) {
        htmx.trigger(body, "refrescar-comandas");
      }
    });
  }

  // 1b. Sala d'espera: l'animació d'entrada només per a qui acaba d'arribar (la llista
  // es torna a pintar sencera; sessionStorage recorda qui ja s'havia vist).
  function marcaEntrades() {
    var nous = document.querySelectorAll("[data-entrada]:not([data-vist])");
    if (!nous.length) return;
    var vistos = [];
    try { vistos = JSON.parse(sessionStorage.getItem("cuina-entrades-" + classe) || "[]"); } catch (err) {}
    Array.prototype.forEach.call(nous, function (n) {
      n.setAttribute("data-vist", "");
      if (vistos.indexOf(n.dataset.entrada) === -1) vistos.push(n.dataset.entrada);
      else n.classList.remove("entrada");
    });
    try { sessionStorage.setItem("cuina-entrades-" + classe, JSON.stringify(vistos)); } catch (err) {}
  }
  marcaEntrades();
  document.addEventListener("htmx:afterSwap", marcaEntrades);

  // 2. Ordenar: ▲/▼ mouen el bloc (amb els de dins) i la recepta i el Python el segueixen.
  function ordreBlocs() {
    return Array.prototype.map.call(
      document.querySelectorAll("#receta > .bloc--arrel"),
      function (b) { return b.dataset.bloqueId; });
  }
  function sincronitza(contenidor) {
    if (!contenidor) return;
    ordreBlocs().forEach(function (id) {
      contenidor.querySelectorAll('[data-grup="' + id + '"]').forEach(function (n) {
        contenidor.appendChild(n);
      });
    });
  }
  document.addEventListener("click", function (e) {
    var boto = e.target.closest("[data-moure]");
    if (!boto) return;
    var bloc = boto.closest(".bloc--arrel");
    if (boto.dataset.moure === "amunt" && bloc.previousElementSibling) {
      bloc.parentNode.insertBefore(bloc, bloc.previousElementSibling);
    } else if (boto.dataset.moure === "avall" && bloc.nextElementSibling) {
      bloc.parentNode.insertBefore(bloc.nextElementSibling, bloc);
    } else {
      return;
    }
    sincronitza(document.getElementById("llibreta"));
    sincronitza(document.getElementById("python-programa"));
    boto.focus();
  });

  // 3. Encaixar: arrossegar blocs als forats (o tocar un bloc i després el forat).
  var paleta = document.getElementById("peces");
  var triada = null;  // bloc seleccionat amb un toc o el teclat

  function mostraForat(forat) {
    var hueco = forat.dataset.hueco, peca = forat.querySelector(".peca");
    var linia = document.querySelector('[data-hueco-linia="' + hueco + '"]');
    var py = document.querySelector('[data-hueco-py="' + hueco + '"]');
    var li = linia && linia.closest("[data-bloque-id]");
    var spanPy = py && py.closest(".py");
    if (linia) linia.textContent = peca ? peca.querySelector(".bloc__text").textContent : "[ arrossega un bloc ]";
    if (py) py.textContent = peca ? peca.dataset.py : "# (forat)";
    // Perquè el bloc posat brilli a la recepta i al Python quan es cuina.
    var id = peca ? peca.dataset.pieza : forat.dataset.bloqueId;
    if (li) li.dataset.bloqueId = id;
    if (spanPy) spanPy.dataset.bloqueId = id;
    forat.classList.toggle("forat-drop--ple", !!peca);
  }
  function tornaAPaleta(peca) {
    var forat = peca.closest(".forat-drop");
    paleta.appendChild(peca);
    if (forat) mostraForat(forat);
  }
  function posa(peca, forat) {
    var anterior = forat.querySelector(".peca");
    if (anterior && anterior !== peca) tornaAPaleta(anterior);
    var origen = peca.closest(".forat-drop");
    forat.appendChild(peca);
    if (origen && origen !== forat) mostraForat(origen);
    mostraForat(forat);
    var avis = document.getElementById("avis-forats");
    if (avis) avis.hidden = true;
  }
  function selecciona(peca) {
    if (triada) triada.classList.remove("peca--triada");
    triada = peca && peca !== triada ? peca : null;
    if (triada) triada.classList.add("peca--triada");
  }
  if (paleta) {
    document.addEventListener("dragstart", function (e) {
      var peca = e.target.closest && e.target.closest(".peca");
      if (!peca) return;
      e.dataTransfer.setData("text/plain", peca.dataset.pieza);
      e.dataTransfer.effectAllowed = "move";
      peca.classList.add("peca--arrossegant");
    });
    document.addEventListener("dragend", function (e) {
      var peca = e.target.closest && e.target.closest(".peca");
      if (peca) peca.classList.remove("peca--arrossegant");
      document.querySelectorAll(".forat-drop--sobre").forEach(function (f) { f.classList.remove("forat-drop--sobre"); });
    });
    document.addEventListener("dragover", function (e) {
      var zona = e.target.closest && e.target.closest(".forat-drop, #peces");
      if (!zona) return;
      e.preventDefault();
      if (zona.classList.contains("forat-drop")) zona.classList.add("forat-drop--sobre");
    });
    document.addEventListener("dragleave", function (e) {
      var zona = e.target.closest && e.target.closest(".forat-drop");
      if (zona) zona.classList.remove("forat-drop--sobre");
    });
    document.addEventListener("drop", function (e) {
      var zona = e.target.closest && e.target.closest(".forat-drop, #peces");
      if (!zona) return;
      e.preventDefault();
      var peca = document.querySelector('.peca[data-pieza="' + e.dataTransfer.getData("text/plain") + '"]');
      if (!peca) return;
      if (zona.id === "peces") tornaAPaleta(peca); else posa(peca, zona);
      zona.classList.remove("forat-drop--sobre");
      selecciona(null);
    });
    function activa(e) {
      var peca = e.target.closest(".peca");
      var forat = e.target.closest(".forat-drop");
      if (peca && peca.closest(".forat-drop")) { tornaAPaleta(peca); selecciona(null); return; }
      if (peca) { selecciona(peca); return; }
      if (forat && triada) { posa(triada, forat); selecciona(null); }
    }
    document.addEventListener("click", function (e) {
      if (e.target.closest("#receta, #peces")) activa(e);
    });
    document.addEventListener("keydown", function (e) {
      if ((e.key === "Enter" || e.key === " ") && e.target.closest(".peca, .forat-drop")) {
        e.preventDefault();
        activa(e);
      }
    });
  }

  // 4. Velocitat 1x/2x: el CSS llegeix --pas; aquí només es recorda la preferència.
  var velocitat = document.getElementById("velocitat");
  if (velocitat) {
    try { velocitat.checked = localStorage.getItem("cuina-velocitat") === "2x"; } catch (err) {}
    velocitat.addEventListener("change", function () {
      try { localStorage.setItem("cuina-velocitat", velocitat.checked ? "2x" : "1x"); } catch (err) {}
    });
  }

  // 5. Abans d'enviar: respuesta_json i segundos (Secció 5.4).
  var inici = Date.now();
  document.addEventListener("htmx:beforeRequest", function (e) {
    var form = e.detail.elt;
    if (!form || form.id !== "form-cuinar" || form.dataset.tipo !== "encaixar") return;
    var buits = Array.prototype.some.call(document.querySelectorAll(".forat-drop"),
      function (f) { return !f.querySelector(".peca"); });
    if (buits) {
      e.preventDefault();
      var avis = document.getElementById("avis-forats");
      if (avis) avis.hidden = false;
    }
  });
  document.addEventListener("htmx:configRequest", function (e) {
    var form = e.detail.elt;
    if (!form || form.id !== "form-cuinar") return;
    var tipus = form.dataset.tipo, resposta = {};
    if (tipus === "ordenar") {
      resposta.orden = ordreBlocs();
    } else if (tipus === "completar") {
      resposta.huecos = {};
      form.querySelectorAll('input[name^="hueco-"]:checked').forEach(function (inp) {
        var v = inp.value;  // el servidor accepta "3" o 3; els textos (maduixa) van tal qual
        resposta.huecos[inp.name.slice(6)] = /^-?\d+$/.test(v) ? parseInt(v, 10) : v;
      });
    } else if (tipus === "encaixar") {
      resposta.encaixar = {};
      document.querySelectorAll(".forat-drop").forEach(function (f) {
        var peca = f.querySelector(".peca");
        if (peca) resposta.encaixar[f.dataset.hueco] = peca.dataset.pieza;
      });
    } else if (tipus === "depurar") {
      var linea = form.querySelector('input[name="linea"]:checked');
      var arreglo = form.querySelector('input[name="arreglo"]:checked');
      resposta.linea = linea ? linea.value : null;
      resposta.arreglo = arreglo ? arreglo.value : null;
    }
    e.detail.parameters.respuesta_json = JSON.stringify(resposta);
    e.detail.parameters.segundos = String(Math.round((Date.now() - inici) / 1000));
  });

  // 6. Veu del xef: ElevenLabs des del servidor; si no hi ha veu (204), la del navegador.
  var audio = null;
  function textBombolla(bombolla) {
    var final = bombolla.querySelector(".narracio__final");
    var font = final || bombolla;
    var copia = font.cloneNode(true);
    copia.querySelectorAll("button, .bombolla__titol").forEach(function (n) { n.remove(); });
    return copia.textContent.replace(/\s+/g, " ").trim();
  }
  function veuNavegador(text) {
    if (!window.speechSynthesis) return;
    window.speechSynthesis.cancel();
    var frase = new SpeechSynthesisUtterance(text);
    frase.lang = "ca-ES";
    var veus = window.speechSynthesis.getVoices();
    var catalana = veus.find(function (v) { return /^ca/i.test(v.lang); }) ||
                   veus.find(function (v) { return /^es/i.test(v.lang); });
    if (catalana) frase.voice = catalana;
    window.speechSynthesis.speak(frase);
  }
  document.addEventListener("click", function (e) {
    var boto = e.target.closest("[data-veu]");
    if (!boto) return;
    var bombolla = boto.closest(".bombolla");
    var text = bombolla ? textBombolla(bombolla) : "";
    if (!text) return;
    if (audio) audio.pause();
    fetch("/api/veu?text=" + encodeURIComponent(text), { credentials: "same-origin" })
      .then(function (r) { return r.status === 200 ? r.blob() : null; })
      .then(function (blob) {
        if (!blob) { veuNavegador(text); return; }
        audio = new Audio(URL.createObjectURL(blob));
        audio.play().catch(function () { veuNavegador(text); });
      })
      .catch(function () { veuNavegador(text); });
  });
})();
