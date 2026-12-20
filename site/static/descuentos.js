// Filtros interactivos, vencimiento automático en cliente y selección de tarjetas
// en la página pública /descuentos/.
(function () {
  "use strict";

  const grid = document.getElementById("desc-grid");
  if (!grid || !window.MPTarjetas) return;

  const cards = Array.from(grid.querySelectorAll(".desc-card"));
  const diaBtns = Array.from(document.querySelectorAll(".desc-dia-btn"));
  const btnHoy = document.getElementById("desc-btn-hoy");
  const filtroCadena = document.getElementById("desc-filtro-cadena");
  const filtroMedio = document.getElementById("desc-filtro-medio");
  const soloMias = document.getElementById("desc-solo-mias");
  const contador = document.getElementById("desc-contador");
  const resumenPromos = document.getElementById("desc-resumen-promos");
  const vacio = document.getElementById("desc-vacio");
  const btnReset = document.getElementById("desc-btn-reset");
  const misContador = document.getElementById("desc-mis-contador");
  const btnLimpiarMias = document.getElementById("desc-btn-limpiar-mias");
  const medioBtns = Array.from(document.querySelectorAll("[data-medio-toggle]"));

  const hoy = new Date();
  const hoyISO = window.MPTarjetas.isoLocal(hoy);
  const hoyDia = hoy.getDay();
  const hoyNombre = window.MPTarjetas.DIAS_SEMANA[hoyDia];

  let diaActivo = "todos";

  function parseCard(card) {
    const desde = card.dataset.desde || "";
    const hasta = card.dataset.hasta || "";
    const fechas = (card.dataset.fechas || "").split(",").filter(Boolean);
    const dias = (card.dataset.dias || "").split(",").filter(Boolean).map(Number);
    const medios = (card.dataset.medios || "").split(",").filter(Boolean);
    const vigente = Boolean(desde && hasta && hoyISO >= desde && hoyISO <= hasta) &&
      (fechas.length === 0 || fechas.some((f) => f >= hoyISO));
    return {
      card,
      cadena: card.dataset.cadena || "",
      medios,
      dias,
      fechas,
      vigente,
    };
  }

  const parsedCards = cards.map(parseCard);
  const vigentes = parsedCards.filter((c) => c.vigente);

  // Ocultar definitivamente cualquier promo ya vencida
  for (const item of parsedCards) {
    if (!item.vigente) item.card.hidden = true;
  }
  if (resumenPromos) resumenPromos.textContent = String(vigentes.length);

  function aplicaDia(item, filtroDia) {
    if (filtroDia === "todos") return true;
    if (filtroDia === "hoy") {
      if (item.fechas.length > 0) return item.fechas.includes(hoyISO);
      return item.dias.includes(hoyDia);
    }
    const dNum = Number(filtroDia);
    if (item.fechas.length > 0) {
      // Para filtro por día de semana, mostrar si alguna fecha futura cae ese día
      return item.fechas.some((f) => {
        if (f < hoyISO) return false;
        const [y, m, d] = f.split("-").map(Number);
        return new Date(y, m - 1, d).getDay() === dNum;
      });
    }
    return item.dias.includes(dNum);
  }

  if (btnHoy) {
    const nHoy = vigentes.filter((it) => aplicaDia(it, "hoy")).length;
    btnHoy.textContent = `Hoy (${hoyNombre}, ${nHoy})`;
  }

  function syncMisTarjetasUI() {
    const medios = window.MPTarjetas.getMedios();
    const set = new Set(medios);
    for (const btn of medioBtns) {
      const activo = set.has(btn.dataset.medioToggle);
      btn.classList.toggle("is-active", activo);
      btn.setAttribute("aria-pressed", activo ? "true" : "false");
    }
    if (misContador) {
      misContador.textContent = medios.length === 1
        ? "1 elegida"
        : `${medios.length} elegidas`;
    }
    if (btnLimpiarMias) btnLimpiarMias.hidden = medios.length === 0;
  }

  function aplicarFiltros() {
    const cad = filtroCadena ? filtroCadena.value : "";
    const med = filtroMedio ? filtroMedio.value : "";
    const filtrarMias = Boolean(soloMias && soloMias.checked);
    const miasSet = new Set(window.MPTarjetas.getMedios());

    let visibles = 0;
    for (const item of vigentes) {
      let ok = aplicaDia(item, diaActivo);
      if (ok && cad && item.cadena !== cad) ok = false;
      if (ok && med && !item.medios.includes(med)) ok = false;
      if (ok && filtrarMias) {
        if (!miasSet.size || !item.medios.some((m) => miasSet.has(m))) ok = false;
      }
      item.card.hidden = !ok;
      if (ok) visibles += 1;
    }

    if (contador) {
      if (filtrarMias && !miasSet.size) {
        contador.textContent = "Todavía no elegiste ninguna tarjeta arriba.";
      } else {
        contador.textContent = visibles === 1
          ? "Mostrando 1 promoción vigente"
          : `Mostrando ${visibles} promociones vigentes`;
      }
    }
    if (vacio) vacio.hidden = visibles > 0;
  }

  for (const btn of diaBtns) {
    btn.addEventListener("click", () => {
      diaActivo = btn.dataset.dia || "todos";
      for (const b of diaBtns) b.classList.toggle("is-active", b === btn);
      aplicarFiltros();
    });
  }

  for (const btn of medioBtns) {
    btn.addEventListener("click", () => {
      window.MPTarjetas.toggleMedio(btn.dataset.medioToggle);
    });
  }

  if (btnLimpiarMias) {
    btnLimpiarMias.addEventListener("click", () => {
      window.MPTarjetas.setMedios([]);
      if (soloMias) soloMias.checked = false;
      aplicarFiltros();
    });
  }

  if (filtroCadena) filtroCadena.addEventListener("change", aplicarFiltros);
  if (filtroMedio) filtroMedio.addEventListener("change", aplicarFiltros);
  if (soloMias) soloMias.addEventListener("change", aplicarFiltros);

  if (btnReset) {
    btnReset.addEventListener("click", () => {
      diaActivo = "todos";
      for (const b of diaBtns) b.classList.toggle("is-active", b.dataset.dia === "todos");
      if (filtroCadena) filtroCadena.value = "";
      if (filtroMedio) filtroMedio.value = "";
      if (soloMias) soloMias.checked = false;
      aplicarFiltros();
    });
  }

  document.addEventListener("mp:tarjetas", () => {
    syncMisTarjetasUI();
    aplicarFiltros();
  });

  syncMisTarjetasUI();
  aplicarFiltros();
})();
