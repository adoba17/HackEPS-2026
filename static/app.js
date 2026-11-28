// Propietari: P3 — escolta SSE i dispara events HTMX; serialitza la resposta de la cuina.
// Cap resultat es calcula aquí: només s'envia el que ha triat l'alumne.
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
    fonts.addEventListener("nueva_asignacion", function (e) {
      var dades = {};
      try { dades = JSON.parse(e.data); } catch (err) { return; }
      var ids = (dades.alumno_ids || []).map(String);
      if (body.dataset.role === "alumno" && ids.indexOf(body.dataset.userId) !== -1) {
        htmx.trigger(body, "refrescar-comandas");
      }
    });
  }

  // 2. Ordenar: cada pas de primer nivell es mou amb els seus fills.
  function grup(linea) {
    var nodes = [linea], seg = linea.nextElementSibling;
    while (seg && seg.dataset.sangria !== "0") { nodes.push(seg); seg = seg.nextElementSibling; }
    return nodes;
  }
  function anterior(linea) {
    var prev = linea.previousElementSibling;
    while (prev && prev.dataset.sangria !== "0") prev = prev.previousElementSibling;
    return prev;
  }
  document.addEventListener("click", function (e) {
    var boto = e.target.closest("[data-moure]");
    if (!boto) return;
    var linea = boto.closest(".linea"), llista = linea.parentNode, meu = grup(linea);
    if (boto.dataset.moure === "amunt") {
      var prev = anterior(linea);
      if (prev) meu.forEach(function (n) { llista.insertBefore(n, prev); });
    } else {
      var seguent = meu[meu.length - 1].nextElementSibling;
      if (!seguent) return;
      var altre = grup(seguent), despres = altre[altre.length - 1].nextElementSibling;
      meu.forEach(function (n) { llista.insertBefore(n, despres); });
    }
    boto.focus();
  });

  // 3. Abans d'enviar el formulari de cuina: respuesta_json i segundos (Secció 5.4).
  var inici = Date.now();
  document.addEventListener("htmx:configRequest", function (e) {
    var form = e.detail.elt;
    if (!form || form.id !== "form-cuinar") return;
    var tipus = form.dataset.tipo, resposta = {};
    if (tipus === "ordenar") {
      resposta.orden = Array.prototype.map.call(
        document.querySelectorAll('#receta .linea[data-sangria="0"]'),
        function (l) { return l.dataset.bloqueId; });
    } else if (tipus === "completar") {
      resposta.huecos = {};
      document.querySelectorAll('input[name^="hueco-"]:checked').forEach(function (inp) {
        resposta.huecos[inp.name.slice(6)] = parseInt(inp.value, 10);
      });
    } else if (tipus === "depurar") {
      var linea = document.querySelector('input[name="linea"]:checked');
      var arreglo = form.querySelector('input[name="arreglo"]:checked');
      resposta.linea = linea ? linea.value : null;
      resposta.arreglo = arreglo ? arreglo.value : null;
    }
    e.detail.parameters.respuesta_json = JSON.stringify(resposta);
    e.detail.parameters.segundos = String(Math.round((Date.now() - inici) / 1000));
  });
})();
