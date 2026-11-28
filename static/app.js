// Propietari: P3 — escolta SSE i dispara events HTMX; serialitza la resposta de la cuina.
// Cap resultat es calcula aquí: només es mou el que l'alumne ordena i s'envia el que ha triat.
// L'animació dels frames és tota CSS (fragment resultado.html).
(function () {
  "use strict";
  var body = document.body;

  // 1. SSE (Secció 5.7). Si falla, el pla B és el polling (POLLING=1).
  var classe = body.dataset.classCode;
  if (classe && window.EventSource) {
    var fonts = new EventSource("/api/stream?class_code=" + encodeURIComponent(classe));
    fonts.addEventListener("nuevo_intento", function () {
      if (body.dataset.role === "profesor") htmx.trigger(body, "refrescar-panel");
    });
    // v2.1 (Secció 5.8): sala d'espera en directe i inici/final de la classe.
    fonts.addEventListener("alumno_unido", function () {
      if (body.dataset.role === "profesor") htmx.trigger(body, "refrescar-panel");
    });
    ["clase_iniciada", "clase_cerrada"].forEach(function (nom) {
      fonts.addEventListener(nom, function () {
        if (body.dataset.role === "alumno") window.location.reload();
      });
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

  // 3. Velocitat 1x/2x: el CSS llegeix --pas; aquí només es recorda la preferència.
  var velocitat = document.getElementById("velocitat");
  if (velocitat) {
    try { velocitat.checked = localStorage.getItem("cuina-velocitat") === "2x"; } catch (err) {}
    velocitat.addEventListener("change", function () {
      try { localStorage.setItem("cuina-velocitat", velocitat.checked ? "2x" : "1x"); } catch (err) {}
    });
  }

  // 4. Abans d'enviar: respuesta_json i segundos (Secció 5.4).
  var inici = Date.now();
  document.addEventListener("htmx:configRequest", function (e) {
    var form = e.detail.elt;
    if (!form || form.id !== "form-cuinar") return;
    var tipus = form.dataset.tipo, resposta = {};
    if (tipus === "ordenar") {
      resposta.orden = ordreBlocs();
    } else if (tipus === "completar") {
      resposta.huecos = {};
      form.querySelectorAll('input[name^="hueco-"]:checked').forEach(function (inp) {
        resposta.huecos[inp.name.slice(6)] = parseInt(inp.value, 10);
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
})();
