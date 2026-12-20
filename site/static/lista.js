// Controlador de /lista/: búsqueda de productos, lista persistente en localStorage,
// comparación bajo demanda por supermercado cercano y envío por WhatsApp.
(function () {
  "use strict";

  const formBuscar = document.getElementById("lista-form-buscar");
  const inputBuscar = document.getElementById("lista-q");
  const busqWrap = document.getElementById("lista-busq-resultados");
  const importarWrap = document.getElementById("lista-importar");
  const itemsWrap = document.getElementById("lista-items");
  const vacioWrap = document.getElementById("lista-vacio");
  const resumenLista = document.getElementById("lista-resumen");
  const btnVaciar = document.getElementById("lista-btn-vaciar");
  const zonaTexto = document.getElementById("lista-zona-texto");
  const btnZonaCambiar = document.getElementById("lista-btn-zona-cambiar");
  const zonaPicker = document.getElementById("lista-zona-picker");
  const zonaInput = document.getElementById("lista-zona-input");
  const zonaGpsBtn = document.getElementById("lista-zona-gps");
  const zonaSugerencias = document.getElementById("lista-zona-sugerencias");
  const zonaPickerEstado = document.getElementById("lista-zona-picker-estado");
  const zonaQuitarBtn = document.getElementById("lista-zona-quitar");
  const zonaCerrarBtn = document.getElementById("lista-zona-cerrar");
  const btnComparar = document.getElementById("lista-btn-comparar");
  const hintVacio = document.getElementById("lista-hint-vacio");
  const tarjetasResumen = document.getElementById("lista-tarjetas-resumen");
  const btnTarjetas = document.getElementById("lista-btn-tarjetas");
  const tarjetasPanel = document.getElementById("lista-tarjetas-panel");
  const tarjetasGrupos = document.getElementById("lista-tarjetas-grupos");
  const manualBox = document.getElementById("lista-manual-box");
  const manualCadena = document.getElementById("lista-manual-cadena");
  const manualPct = document.getElementById("lista-manual-pct");
  const manualTope = document.getElementById("lista-manual-tope");
  const manualAplicar = document.getElementById("lista-manual-aplicar");
  const manualQuitar = document.getElementById("lista-manual-quitar");
  const tarjetasLimpiar = document.getElementById("lista-tarjetas-limpiar");
  const tarjetasCerrar = document.getElementById("lista-tarjetas-cerrar");
  const estadoActualizacion = document.getElementById("lista-estado-actualizacion");
  const avisoCambios = document.getElementById("lista-aviso-cambios");
  const btnWhatsapp = document.getElementById("lista-btn-whatsapp");
  const btnCopiar = document.getElementById("lista-btn-copiar");
  const resultadosWrap = document.getElementById("lista-resultados");
  if (!itemsWrap || !window.MPLista) return;

  const CLAVE_ZONA = "menorprecio.zona";
  const LETRAS = "abcdefghijklmnopqrstuvwxyz_".split("");
  const meta = document.querySelector('meta[name="mp-version"]');
  const sufijo = meta && meta.content ? `?v=${encodeURIComponent(meta.content)}` : "";
  const fechaTexto = (resultadosWrap && resultadosWrap.dataset.fecha) || "";

  const cacheIndices = new Map();
  const cacheZonas = new Map();
  let todoCargado = null;
  let ultimaComparacion = null;
  let comparacionDesactualizada = false;
  let comparando = false;
  let pickerMeta = null;
  let pickerMetaPromesa = null;
  let pickerSugerencias = [];
  let pickerActivo = -1;
  let pickerTimer = null;
  let pickerUltimoPointer = 0;
  let catalogoDescuentos = null;
  let tarjetasRenderizadas = false;
  let modoDiaDescuento = "hoy";

  const norm = (s) => (s || "")
    .normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();

  const pesos = (n) => "$" + Math.round(n).toLocaleString("es-AR");

  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]
  ));

  function leerZona() {
    try {
      return JSON.parse(localStorage.getItem(CLAVE_ZONA) || "null");
    } catch (e) {
      return null;
    }
  }

  let zona = leerZona();

  function actualizarZonaUI() {
    if (!zonaTexto) return;
    if (zona && zona.nombre) {
      zonaTexto.innerHTML = `Localidad activa: <strong>${esc(zona.nombre)}</strong>`;
    } else {
      zonaTexto.textContent = "Sin localidad elegida (comparación con mínimos nacionales)";
    }
  }

  async function cargarLetra(inicial) {
    if (cacheIndices.has(inicial)) return cacheIndices.get(inicial);
    try {
      const r = await fetch(`/datos/indice/${inicial}.json${sufijo}`);
      if (!r.ok) return [];
      const datos = await r.json();
      cacheIndices.set(inicial, datos);
      return datos;
    } catch (e) {
      return [];
    }
  }

  function cargarTodo() {
    if (!todoCargado) {
      todoCargado = Promise.all(LETRAS.map(cargarLetra)).then(() =>
        LETRAS.reduce((acc, l) => acc.concat(cacheIndices.get(l) || []), [])
      );
    }
    return todoCargado;
  }

  async function cargarMetaLocalidades() {
    if (pickerMeta) return pickerMeta;
    if (!pickerMetaPromesa) {
      if (window.MPZona && typeof window.MPZona.cargar === "function") {
        pickerMetaPromesa = window.MPZona.cargar().then((m) => {
          pickerMeta = m;
          return m;
        }).catch(() => ({ localidades: [], provincias: {}, slugs: {}, repetidas: new Set() }));
      } else {
        pickerMetaPromesa = fetch(`/datos/localidades.json${sufijo}`)
          .then((r) => (r.ok ? r.json() : { localidades: [] }))
          .then((d) => {
            const localidades = d.localidades || [];
            const cuenta = new Map();
            for (const l of localidades) {
              const k = norm(l[0]);
              cuenta.set(k, (cuenta.get(k) || 0) + 1);
            }
            const repetidas = new Set([...cuenta].filter(([, n]) => n > 1).map(([k]) => k));
            pickerMeta = { localidades, provincias: d.provincias || {}, slugs: d.slugs || {}, repetidas };
            return pickerMeta;
          })
          .catch(() => ({ localidades: [], provincias: {}, slugs: {}, repetidas: new Set() }));
      }
    }
    return pickerMetaPromesa;
  }

  function filtrarLocalidadesFallback(texto, minLen) {
    const q = norm(texto);
    if (q.length < minLen || !pickerMeta) return [];
    const empiezan = [];
    const contienen = [];
    for (const l of pickerMeta.localidades || []) {
      const n = norm(l[0]);
      const hay = l[6] ? `${n} ${norm(l[6])}` : n;
      if (n.startsWith(q)) {
        empiezan.push(l);
        if (empiezan.length >= 8) break;
      } else if (hay.includes(q) && contienen.length < 8) {
        contienen.push(l);
      }
    }
    return empiezan.concat(contienen).slice(0, 8);
  }

  function mostrarEstadoPicker(msg) {
    if (!zonaPickerEstado) return;
    if (!msg) {
      zonaPickerEstado.hidden = true;
      zonaPickerEstado.textContent = "";
      return;
    }
    zonaPickerEstado.textContent = msg;
    zonaPickerEstado.hidden = false;
  }

  function ocultarSugerenciasPicker() {
    if (!zonaSugerencias) return;
    zonaSugerencias.hidden = true;
    zonaSugerencias.innerHTML = "";
    pickerActivo = -1;
    if (zonaInput) zonaInput.setAttribute("aria-expanded", "false");
  }

  function pintarSugerenciasPicker(items) {
    if (!zonaSugerencias) return;
    if (!items.length) {
      zonaSugerencias.innerHTML = '<li class="zona-vacio">Sin coincidencias</li>';
      zonaSugerencias.hidden = false;
      if (zonaInput) zonaInput.setAttribute("aria-expanded", "true");
      return;
    }
    const provincias = (pickerMeta && pickerMeta.provincias) || {};
    const repetidas = (pickerMeta && pickerMeta.repetidas) || new Set();
    zonaSugerencias.innerHTML = items.map((l, i) => {
      const prov = provincias[l[1]] || "";
      const aclarar = repetidas.has(norm(l[0]));
      return `<li role="option" data-i="${i}" id="lista-zona-op-${i}"${i === pickerActivo ? ' aria-selected="true"' : ""}>` +
        `<span>${esc(l[0])}</span>${aclarar && prov ? `<small>${esc(prov)}</small>` : ""}</li>`;
    }).join("");
    zonaSugerencias.hidden = false;
    if (zonaInput) zonaInput.setAttribute("aria-expanded", "true");
  }

  function abrirPickerZona() {
    if (!zonaPicker) {
      if (window.MPZona && typeof window.MPZona.enfocar === "function") window.MPZona.enfocar();
      return;
    }
    zona = leerZona();
    zonaPicker.hidden = false;
    if (btnZonaCambiar) btnZonaCambiar.setAttribute("aria-expanded", "true");
    if (zonaInput) {
      zonaInput.value = "";
      zonaInput.placeholder = zona && zona.nombre
        ? `Actual: ${zona.nombre}. Escribí otra localidad…`
        : "Escribí tu localidad (ej.: Rosario, Palermo…)";
    }
    ocultarSugerenciasPicker();
    mostrarEstadoPicker("");
    zonaPicker.scrollIntoView({ behavior: "smooth", block: "nearest" });
    cargarMetaLocalidades();
    if (zonaInput) {
      requestAnimationFrame(() => {
        try {
          zonaInput.focus({ preventScroll: true });
        } catch (e) {
          zonaInput.focus();
        }
      });
    }
  }

  function cerrarPickerZona() {
    if (!zonaPicker) return;
    zonaPicker.hidden = true;
    ocultarSugerenciasPicker();
    mostrarEstadoPicker("");
    if (btnZonaCambiar) btnZonaCambiar.setAttribute("aria-expanded", "false");
  }

  function elegirLocalidadPicker(loc) {
    if (!loc) return;
    const habiaComparacion = Boolean(ultimaComparacion);
    if (window.MPZona && typeof window.MPZona.elegir === "function") {
      window.MPZona.elegir(loc);
    } else {
      const nueva = { id: loc[2], nombre: loc[0], iso: loc[1] };
      try { localStorage.setItem(CLAVE_ZONA, JSON.stringify(nueva)); } catch (e) {}
      zona = nueva;
      actualizarZonaUI();
      document.dispatchEvent(new CustomEvent("mp:zona", { detail: nueva }));
    }
    cerrarPickerZona();
    if (habiaComparacion && window.MPLista.count() > 0 && !comparando) {
      compararLista({ forceRefresh: false });
    }
  }

  document.addEventListener("click", (e) => {
    const trigger = e.target.closest("[data-lista-zona-cambiar]");
    if (!trigger) return;
    e.preventDefault();
    if (trigger === btnZonaCambiar && zonaPicker && !zonaPicker.hidden) {
      cerrarPickerZona();
      return;
    }
    abrirPickerZona();
  });

  if (zonaInput) {
    zonaInput.addEventListener("input", () => {
      clearTimeout(pickerTimer);
      const val = zonaInput.value;
      if (norm(val).length < 2) {
        ocultarSugerenciasPicker();
        return;
      }
      pickerTimer = setTimeout(async () => {
        await cargarMetaLocalidades();
        const hits = (window.MPZona && typeof window.MPZona.buscar === "function")
          ? window.MPZona.buscar(val, 2)
          : filtrarLocalidadesFallback(val, 2);
        pickerSugerencias = hits;
        pickerActivo = -1;
        pintarSugerenciasPicker(pickerSugerencias);
      }, 100);
    });

    zonaInput.addEventListener("keydown", (e) => {
      if (!zonaSugerencias || zonaSugerencias.hidden || !pickerSugerencias.length) {
        if (e.key === "Escape") cerrarPickerZona();
        return;
      }
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        pickerActivo = (pickerActivo + (e.key === "ArrowDown" ? 1 : -1) + pickerSugerencias.length) % pickerSugerencias.length;
        pintarSugerenciasPicker(pickerSugerencias);
        zonaInput.setAttribute("aria-activedescendant", `lista-zona-op-${pickerActivo}`);
        const op = document.getElementById(`lista-zona-op-${pickerActivo}`);
        if (op) op.scrollIntoView({ block: "nearest" });
      } else if (e.key === "Enter") {
        e.preventDefault();
        elegirLocalidadPicker(pickerSugerencias[pickerActivo >= 0 ? pickerActivo : 0]);
      } else if (e.key === "Escape") {
        e.preventDefault();
        cerrarPickerZona();
      }
    });
  }

  if (zonaSugerencias) {
    const manejarSeleccion = (e, esPointer) => {
      const li = e.target.closest("li[data-i]");
      if (!li) return;
      if (esPointer) {
        e.preventDefault();
        pickerUltimoPointer = Date.now();
      } else if (Date.now() - pickerUltimoPointer < 400) {
        return;
      }
      elegirLocalidadPicker(pickerSugerencias[Number(li.dataset.i)]);
    };
    zonaSugerencias.addEventListener("pointerdown", (e) => manejarSeleccion(e, true));
    zonaSugerencias.addEventListener("click", (e) => manejarSeleccion(e, false));
  }

  if (zonaGpsBtn) {
    zonaGpsBtn.addEventListener("click", () => {
      if (window.MPZona && typeof window.MPZona.detectarGPS === "function") {
        window.MPZona.detectarGPS((msg) => mostrarEstadoPicker(msg));
      } else {
        mostrarEstadoPicker("Geolocalización no disponible en este momento.");
      }
    });
  }

  if (zonaQuitarBtn) {
    zonaQuitarBtn.addEventListener("click", () => {
      if (window.MPZona && typeof window.MPZona.quitar === "function") {
        window.MPZona.quitar();
      } else {
        try { localStorage.removeItem(CLAVE_ZONA); } catch (e) {}
        zona = null;
        actualizarZonaUI();
        document.dispatchEvent(new CustomEvent("mp:zona", { detail: null }));
      }
      cerrarPickerZona();
    });
  }

  if (zonaCerrarBtn) {
    zonaCerrarBtn.addEventListener("click", cerrarPickerZona);
  }

  async function cargarZonaProducto(ean, forceRefresh) {
    if (!forceRefresh && cacheZonas.has(ean)) return cacheZonas.get(ean);
    const fetchOpts = forceRefresh ? { cache: "no-cache" } : {};
    const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
    const timer = controller ? setTimeout(() => controller.abort(), 15000) : null;
    if (controller) fetchOpts.signal = controller.signal;
    try {
      const r = await fetch(`/datos/zona/${encodeURIComponent(ean)}.json${sufijo}`, fetchOpts);
      if (!r.ok) {
        if (r.status === 404) return null;
        throw new Error(`HTTP ${r.status}`);
      }
      const d = await r.json();
      cacheZonas.set(ean, d);
      return d;
    } catch (e) {
      throw e;
    } finally {
      if (timer) clearTimeout(timer);
    }
  }

  const SINONIMOS = {
    televisor: ["televisor", "smart tv", "led tv", "tv"],
    tele: ["tv", "smart tv", "led tv"],
    molida: ["picada", "molida"],
    costilla: ["asado", "costillar", "costillitas"],
    pechuga: ["pechuga", "suprema"],
    suprema: ["suprema", "pechuga"],
    leches: ["leche"],
    yerbas: ["yerba"],
    aceites: ["aceite"],
    arroces: ["arroz"],
    fideos: ["fideo", "fideos", "tallarin", "spaghetti"],
    fideo: ["fideo", "fideos", "tallarin", "spaghetti"],
  };

  function buscarEnIndices(indices, qRaw) {
    const raw = qRaw.trim();
    const q = norm(raw);
    if (q.length < 2) return [];

    if (/^\d{6,14}$/.test(raw)) {
      const qSinCero = raw.replace(/^0+/, "");
      return indices.filter((it) => {
        const ean = it[0];
        return ean === raw || ean.replace(/^0+/, "") === qSinCero || ean.includes(raw);
      }).slice(0, 15);
    }

    const tokens = q.split(/\s+/).filter((t) => /[a-z0-9]/.test(t));
    if (!tokens.length) return [];
    const grupos = tokens.map((t) => (SINONIMOS[t] || [t]).map(norm));

    const prefijos = [];
    const resto = [];
    for (const item of indices) {
      const nom = norm(item[1]);
      const mrc = norm(item[2]);
      const pres = norm(item[5]);
      const texto = `${nom} ${mrc} ${pres} ${item[0]}`;
      const ok = grupos.every((g) => g.some((syn) => texto.includes(syn)));
      if (!ok) continue;
      const esPref = grupos[0].some((syn) => nom.startsWith(syn));
      if (esPref) prefijos.push(item);
      else resto.push(item);
    }

    const orden = (a, b) => (a[3] || Infinity) - (b[3] || Infinity) || a[1].localeCompare(b[1], "es");
    prefijos.sort(orden);
    resto.sort(orden);
    return (prefijos.length >= 3 ? prefijos : prefijos.concat(resto)).slice(0, 15);
  }

  function pintarResultadosBusqueda(qRaw, hits) {
    if (!busqWrap) return;
    if (!hits.length) {
      busqWrap.innerHTML = `<p class="nota-campo">No encontramos productos para “${esc(qRaw)}”. Probá con otro nombre o palabra más corta.</p>`;
      busqWrap.hidden = false;
      return;
    }

    busqWrap.innerHTML = `
      <div class="lista-busq-head">
        <span>Resultados para “${esc(qRaw)}” (${hits.length}) · tocá <strong>+ Lista</strong> para sumarlos</span>
        <button type="button" id="lista-busq-cerrar" class="lista-link-btn">Ocultar</button>
      </div>
      <ul class="lista-busq-lista">
        ${hits.map((it) => {
          const ean = it[0];
          const nombre = it[1];
          const pres = it[5] || "";
          const precio = Number(it[3]) || 0;
          const cadena = it[6] || "";
          const url = `/precios/producto/${encodeURIComponent(ean)}/`;
          const metaTxt = [pres, cadena, precio ? `desde ${pesos(precio)}` : ""].filter(Boolean).join(" · ");
          return `<li class="lista-busq-item">
            <div class="lista-busq-info">
              <a href="${url}" class="lista-busq-nombre">${esc(nombre)}</a>
              ${metaTxt ? `<span class="lista-busq-meta">${esc(metaTxt)}</span>` : ""}
            </div>
            <button type="button" class="btn-lista-mini"
                    data-lista-toggle
                    data-ean="${esc(ean)}"
                    data-nombre="${esc(nombre)}"
                    data-presentacion="${esc(pres)}"
                    data-precio="${precio}">+ Lista</button>
          </li>`;
        }).join("")}
      </ul>`;
    busqWrap.hidden = false;
    window.MPLista.syncUI();

    const cerrar = document.getElementById("lista-busq-cerrar");
    if (cerrar) {
      cerrar.addEventListener("click", () => {
        busqWrap.hidden = true;
        busqWrap.innerHTML = "";
      });
    }
  }

  async function ejecutarBusqueda(qOverride) {
    if (!inputBuscar) return;
    if (typeof qOverride === "string") inputBuscar.value = qOverride;
    const raw = inputBuscar.value.trim();
    if (raw.length < 2) {
      if (busqWrap) {
        busqWrap.hidden = true;
        busqWrap.innerHTML = "";
      }
      return;
    }
    if (window.matchMedia && window.matchMedia("(pointer: coarse)").matches) {
      inputBuscar.blur();
    }
    if (busqWrap) {
      busqWrap.hidden = false;
      busqWrap.innerHTML = '<p class="nota-campo">Buscando productos…</p>';
    }
    const indices = await cargarTodo();
    const hits = buscarEnIndices(indices, raw);
    pintarResultadosBusqueda(raw, hits);
  }

  if (inputBuscar) {
    inputBuscar.addEventListener("focus", () => { cargarTodo(); }, { once: true });
    inputBuscar.addEventListener("input", () => {
      if (!inputBuscar.value.trim() && busqWrap) {
        busqWrap.hidden = true;
        busqWrap.innerHTML = "";
      }
    });
  }

  if (formBuscar) {
    formBuscar.addEventListener("submit", (e) => {
      e.preventDefault();
      ejecutarBusqueda();
    });
  }

  function marcarDesactualizada() {
    if (!ultimaComparacion) return;
    comparacionDesactualizada = true;
    if (avisoCambios) avisoCambios.hidden = false;
  }

  function precioGanadorParaItem(ean) {
    if (!ultimaComparacion || !ultimaComparacion.ganador) return null;
    return ultimaComparacion.ganador.detalle.get(ean) || null;
  }

  function renderLista() {
    const items = window.MPLista.getAll();
    const totalProds = items.length;
    const totalUnid = items.reduce((acc, it) => acc + (it.qty || 1), 0);

    if (resumenLista) {
      if (totalProds === 0) {
        resumenLista.textContent = "Todavía no agregaste productos";
      } else {
        resumenLista.textContent = `${totalProds} ${totalProds === 1 ? "producto" : "productos"} (${totalUnid} ${totalUnid === 1 ? "unidad" : "unidades"})`;
      }
    }

    if (btnVaciar) btnVaciar.hidden = totalProds === 0;
    if (btnComparar) btnComparar.disabled = comparando || totalProds === 0;
    if (btnWhatsapp) btnWhatsapp.disabled = totalProds === 0;
    if (btnCopiar) btnCopiar.disabled = totalProds === 0;
    if (hintVacio) hintVacio.hidden = totalProds > 0;

    if (totalProds === 0) {
      itemsWrap.innerHTML = "";
      itemsWrap.hidden = true;
      if (vacioWrap) vacioWrap.hidden = false;
      if (resultadosWrap) {
        resultadosWrap.hidden = true;
        resultadosWrap.innerHTML = "";
      }
      if (avisoCambios) avisoCambios.hidden = true;
      ultimaComparacion = null;
      comparacionDesactualizada = false;
      return;
    }

    if (vacioWrap) vacioWrap.hidden = true;
    itemsWrap.hidden = false;

    itemsWrap.innerHTML = items.map((it) => {
      const url = `/precios/producto/${encodeURIComponent(it.ean)}/`;
      const enGanador = precioGanadorParaItem(it.ean);
      let precioHtml = "";
      if (enGanador) {
        precioHtml = `<span class="lista-item-precio">${pesos(enGanador.precio * it.qty)} · <small>${it.qty > 1 ? `${pesos(enGanador.precio)} c/u · ` : ""}${esc(ultimaComparacion.ganador.cadena)}</small></span>`;
      } else if (ultimaComparacion && ultimaComparacion.ganador) {
        precioHtml = `<span class="lista-item-precio lista-item-falta">Sin stock en ${esc(ultimaComparacion.ganador.cadena)}</span>`;
      } else if (it.precioRef) {
        precioHtml = `<span class="lista-item-precio lista-item-ref">desde ${pesos(it.precioRef)} c/u</span>`;
      }

      return `<li class="lista-item${it.checked ? " is-checked" : ""}" data-ean="${esc(it.ean)}">
        <label class="lista-check" title="Marcar producto como comprado">
          <input type="checkbox" class="lista-check-input" ${it.checked ? "checked" : ""} aria-label="Marcar ${esc(it.nombre)}">
        </label>
        <div class="lista-item-info">
          <a href="${url}" class="lista-item-nombre">${esc(it.nombre)}</a>
          ${it.presentacion ? `<span class="lista-item-pres">${esc(it.presentacion)}</span>` : ""}
          ${precioHtml}
        </div>
        <div class="lista-item-controles">
          <div class="lista-stepper" role="group" aria-label="Cantidad de ${esc(it.nombre)}">
            <button type="button" class="lista-qty-btn" data-qty-delta="-1" aria-label="Quitar una unidad">−</button>
            <span class="lista-qty-val">${it.qty}</span>
            <button type="button" class="lista-qty-btn" data-qty-delta="1" aria-label="Sumar una unidad">+</button>
          </div>
          <button type="button" class="lista-quitar-btn" data-quitar aria-label="Eliminar ${esc(it.nombre)}" title="Eliminar de la lista">×</button>
        </div>
      </li>`;
    }).join("");
  }

  itemsWrap.addEventListener("change", (e) => {
    const chk = e.target.closest(".lista-check-input");
    if (!chk) return;
    const li = chk.closest("[data-ean]");
    if (li) window.MPLista.toggleCheck(li.dataset.ean);
  });

  itemsWrap.addEventListener("click", (e) => {
    const li = e.target.closest("[data-ean]");
    if (!li) return;
    const ean = li.dataset.ean;
    const deltaBtn = e.target.closest("[data-qty-delta]");
    if (deltaBtn) {
      const items = window.MPLista.getAll();
      const actual = items.find((it) => it.ean === ean);
      if (!actual) return;
      const nueva = actual.qty + parseInt(deltaBtn.dataset.qtyDelta, 10);
      if (nueva < 1) return;
      marcarDesactualizada();
      window.MPLista.setQty(ean, nueva);
      return;
    }
    if (e.target.closest("[data-quitar]")) {
      marcarDesactualizada();
      window.MPLista.remove(ean);
    }
  });

  if (vacioWrap) {
    vacioWrap.addEventListener("click", (e) => {
      const chip = e.target.closest("[data-lista-ejemplo]");
      if (!chip) return;
      ejecutarBusqueda(chip.dataset.listaEjemplo || "");
    });
  }

  if (btnVaciar) {
    btnVaciar.addEventListener("click", () => {
      if (!window.MPLista.count()) return;
      if (window.confirm("¿Vaciar toda tu lista de compra?")) {
        window.MPLista.clear();
      }
    });
  }

  function preciosPorCadenaEnZona(d, z) {
    const res = new Map();
    if (!d || !Array.isArray(d.b) || !d.z) return res;
    const cadenas = d.b;

    if (z && z.iso && z.nombre && Array.isArray(d.z[z.iso])) {
      const clave = norm(z.nombre);
      const fila = d.z[z.iso].find((f) => norm(f[0]) === clave);
      if (!fila || !Array.isArray(fila[1])) return res;
      const plano = fila[1];
      for (let i = 0; i + 2 < plano.length; i += 3) {
        const cadena = cadenas[plano[i]];
        const precio = Number(plano[i + 1]);
        const dir = plano[i + 2] || "";
        if (!cadena || !(precio > 0)) continue;
        const prev = res.get(cadena);
        if (!prev || precio < prev.precio) {
          res.set(cadena, { precio, direccion: dir });
        }
      }
      return res;
    }

    // Sin localidad seleccionada: mínimo nacional por cadena across todas las provincias
    for (const iso of Object.keys(d.z)) {
      const filas = d.z[iso];
      if (!Array.isArray(filas)) continue;
      for (const f of filas) {
        const plano = f && f[1];
        if (!Array.isArray(plano)) continue;
        for (let i = 0; i + 2 < plano.length; i += 3) {
          const cadena = cadenas[plano[i]];
          const precio = Number(plano[i + 1]);
          if (!cadena || !(precio > 0)) continue;
          const prev = res.get(cadena);
          if (!prev || precio < prev.precio) {
            res.set(cadena, { precio, direccion: "" });
          }
        }
      }
    }
    return res;
  }

  function sucursalPrincipal(dirMap) {
    let bestDir = "";
    let bestCount = 0;
    for (const [dir, count] of dirMap.entries()) {
      if (!dir) continue;
      if (count > bestCount) {
        bestCount = count;
        bestDir = dir;
      }
    }
    return bestDir;
  }

  function mostrarEstadoActualizacion(texto, tipo) {
    if (!estadoActualizacion) return;
    estadoActualizacion.textContent = texto;
    estadoActualizacion.classList.remove("is-error", "is-flash");
    estadoActualizacion.hidden = false;
    if (tipo === "error") {
      estadoActualizacion.classList.add("is-error");
    } else if (tipo === "ok") {
      void estadoActualizacion.offsetWidth;
      estadoActualizacion.classList.add("is-flash");
    }
  }

  function resultadosVisiblesEnPantalla() {
    if (!resultadosWrap || resultadosWrap.hidden) return false;
    const rect = resultadosWrap.getBoundingClientRect();
    const vh = window.innerHeight || document.documentElement.clientHeight || 0;
    return rect.top >= 0 && rect.top <= vh * 0.75;
  }

  function actualizarResumenTarjetas() {
    if (!tarjetasResumen) return;
    if (!window.MPTarjetas) {
      tarjetasResumen.textContent = "💳 Sin tarjetas elegidas";
      if (tarjetasLimpiar) tarjetasLimpiar.hidden = true;
      return;
    }
    const estado = window.MPTarjetas.get();
    const nMedios = estado.medios.length;
    const tieneManual = Boolean(estado.manual && estado.manual.activo);
    const total = nMedios + (tieneManual ? 1 : 0);

    if (total === 0) {
      tarjetasResumen.innerHTML = "💳 <span>Sin tarjetas elegidas</span>";
    } else {
      const nombres = estado.medios.slice(0, 2).map((id) => {
        if (catalogoDescuentos && Array.isArray(catalogoDescuentos.medios)) {
          const hit = catalogoDescuentos.medios.find((m) => m.id === id);
          if (hit) return hit.corto || hit.nombre;
        }
        return id;
      });
      if (tieneManual) nombres.push(`${estado.manual.porcentaje}% propio`);
      const extra = total > nombres.length ? ` +${total - nombres.length}` : "";
      tarjetasResumen.innerHTML = `💳 <strong>${total === 1 ? "1 tarjeta/beneficio" : `${total} activos`}</strong> <small class="lista-tarjetas-preview">${esc(nombres.join(", ") + extra)}</small>`;
    }

    if (btnTarjetas) {
      btnTarjetas.textContent = tarjetasPanel && !tarjetasPanel.hidden
        ? "Ocultar"
        : (total > 0 ? "Cambiar" : "Elegir");
    }
    if (tarjetasLimpiar) tarjetasLimpiar.hidden = total === 0;
    if (manualQuitar) manualQuitar.hidden = !tieneManual;

    if (tarjetasGrupos) {
      const set = new Set(estado.medios);
      tarjetasGrupos.querySelectorAll("[data-lista-medio]").forEach((btn) => {
        const on = set.has(btn.dataset.listaMedio);
        btn.classList.toggle("is-active", on);
        btn.setAttribute("aria-pressed", on ? "true" : "false");
      });
    }
  }

  function poblarInputsManual() {
    if (!window.MPTarjetas) return;
    const manual = window.MPTarjetas.get().manual;
    if (manualCadena && catalogoDescuentos && Array.isArray(catalogoDescuentos.cadenas)) {
      const prev = manualCadena.value;
      if (manualCadena.options.length <= 1) {
        for (const c of catalogoDescuentos.cadenas) {
          const opt = document.createElement("option");
          opt.value = c.id;
          opt.textContent = c.nombre;
          manualCadena.appendChild(opt);
        }
      }
      manualCadena.value = (manual && manual.activo ? manual.cadenaId : prev) || "";
    }
    if (manual && manual.activo) {
      if (manualPct) manualPct.value = String(manual.porcentaje);
      if (manualTope) manualTope.value = manual.tope > 0 ? String(manual.tope) : "";
    }
  }

  async function asegurarPanelTarjetas() {
    if (!window.MPTarjetas) return;
    if (!catalogoDescuentos) {
      catalogoDescuentos = await window.MPTarjetas.cargarCatalogo();
    }
    if (tarjetasGrupos && !tarjetasRenderizadas) {
      if (catalogoDescuentos && Array.isArray(catalogoDescuentos.medios) && catalogoDescuentos.medios.length) {
        const gruposMap = new Map();
        for (const m of catalogoDescuentos.medios) {
          if (!gruposMap.has(m.grupo)) gruposMap.set(m.grupo, []);
          gruposMap.get(m.grupo).push(m);
        }
        tarjetasGrupos.innerHTML = Array.from(gruposMap.entries()).map(([grupo, items]) => `
          <div class="lista-tarjeta-grupo">
            <span class="lista-tarjeta-grupo-titulo">${esc(grupo)}</span>
            <div class="lista-tarjeta-chips">
              ${items.map((m) => `<button type="button" class="tarjetas-chip" data-lista-medio="${esc(m.id)}" aria-pressed="false">${esc(m.corto || m.nombre)}</button>`).join("")}
            </div>
          </div>`).join("");
        tarjetasRenderizadas = true;
      } else {
        tarjetasGrupos.innerHTML = '<p class="nota-campo">No pudimos cargar el listado de bancos ahora. Podés usar el descuento propio de abajo.</p>';
      }
    }
    poblarInputsManual();
    actualizarResumenTarjetas();
  }

  async function abrirPanelTarjetas() {
    if (!tarjetasPanel) return;
    tarjetasPanel.hidden = false;
    if (btnTarjetas) {
      btnTarjetas.setAttribute("aria-expanded", "true");
      btnTarjetas.textContent = "Ocultar";
    }
    await asegurarPanelTarjetas();
  }

  function cerrarPanelTarjetas() {
    if (!tarjetasPanel) return;
    tarjetasPanel.hidden = true;
    if (btnTarjetas) {
      btnTarjetas.setAttribute("aria-expanded", "false");
    }
    actualizarResumenTarjetas();
  }

  if (btnTarjetas) {
    btnTarjetas.addEventListener("click", () => {
      if (tarjetasPanel && !tarjetasPanel.hidden) cerrarPanelTarjetas();
      else abrirPanelTarjetas();
    });
  }

  if (tarjetasCerrar) {
    tarjetasCerrar.addEventListener("click", cerrarPanelTarjetas);
  }

  if (tarjetasLimpiar) {
    tarjetasLimpiar.addEventListener("click", () => {
      if (window.MPTarjetas) window.MPTarjetas.clear();
      if (manualPct) manualPct.value = "";
      if (manualTope) manualTope.value = "";
      if (manualCadena) manualCadena.value = "";
    });
  }

  if (tarjetasGrupos) {
    tarjetasGrupos.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-lista-medio]");
      if (!btn || !window.MPTarjetas) return;
      window.MPTarjetas.toggleMedio(btn.dataset.listaMedio);
    });
  }

  if (manualAplicar) {
    manualAplicar.addEventListener("click", () => {
      if (!window.MPTarjetas) return;
      const pct = parseFloat((manualPct && manualPct.value) || "0");
      if (!Number.isFinite(pct) || pct < 1 || pct > 80) {
        if (manualPct) manualPct.focus();
        return;
      }
      const tope = Math.max(0, Math.round(parseFloat((manualTope && manualTope.value) || "0") || 0));
      const cadenaId = (manualCadena && manualCadena.value) || "";
      window.MPTarjetas.setManual({
        activo: true,
        cadenaId,
        porcentaje: pct,
        tope,
        etiqueta: `${pct}% propio`,
      });
      if (manualBox) manualBox.open = false;
    });
  }

  if (manualQuitar) {
    manualQuitar.addEventListener("click", () => {
      if (!window.MPTarjetas) return;
      window.MPTarjetas.setManual({ activo: false, cadenaId: "", porcentaje: 0, tope: 0, etiqueta: "Descuento propio" });
      if (manualPct) manualPct.value = "";
      if (manualTope) manualTope.value = "";
      if (manualCadena) manualCadena.value = "";
    });
  }

  if (resultadosWrap) {
    resultadosWrap.addEventListener("click", (e) => {
      const modoBtn = e.target.closest("[data-modo-desc]");
      if (modoBtn) {
        const nuevo = modoBtn.dataset.modoDesc === "semana" ? "semana" : "hoy";
        if (nuevo !== modoDiaDescuento) {
          modoDiaDescuento = nuevo;
          compararLista({ forceRefresh: false });
        }
        return;
      }
      if (e.target.closest("[data-abrir-tarjetas]")) {
        e.preventDefault();
        abrirPanelTarjetas().then(() => {
          if (tarjetasPanel) tarjetasPanel.scrollIntoView({ behavior: "smooth", block: "nearest" });
        });
      }
    });
  }

  async function compararLista(opts) {
    if (comparando) return;
    const forceRefresh = Boolean(opts && opts.forceRefresh);
    const items = window.MPLista.getAll();
    if (!items.length || !resultadosWrap) return;

    zona = leerZona();
    actualizarZonaUI();

    const estabaOculto = resultadosWrap.hidden;
    comparando = true;
    if (btnComparar) {
      btnComparar.disabled = true;
      btnComparar.setAttribute("aria-busy", "true");
      btnComparar.textContent = "Actualizando precios…";
    }
    mostrarEstadoActualizacion("Consultando precios vigentes…", "loading");
    if (forceRefresh) {
      cacheZonas.clear();
    }
    resultadosWrap.hidden = false;
    if (estabaOculto) {
      resultadosWrap.innerHTML = '<p class="nota-campo">Consultando precios vigentes para tu lista…</p>';
    }

    await new Promise((resolve) => requestAnimationFrame(resolve));

    try {
      const [datosItems, catDesc] = await Promise.all([
        Promise.all(items.map((it) => cargarZonaProducto(it.ean, forceRefresh))),
        window.MPTarjetas ? window.MPTarjetas.cargarCatalogo() : Promise.resolve(null),
      ]);
      if (catDesc) catalogoDescuentos = catDesc;
      const tieneTarjetas = Boolean(window.MPTarjetas && window.MPTarjetas.countActivos() > 0);
      const ahora = new Date();
      const hoyNombre = window.MPTarjetas ? window.MPTarjetas.DIAS_SEMANA[ahora.getDay()] : "hoy";

      const porCadena = new Map();
      const combinada = [];
      let totalCombinado = 0;
      let encontradosCombinado = 0;

      items.forEach((it, idx) => {
        const mapa = preciosPorCadenaEnZona(datosItems[idx], zona);
        let mejorProd = null;

        for (const [cadena, info] of mapa.entries()) {
          if (!porCadena.has(cadena)) {
            porCadena.set(cadena, {
              cadena,
              total: 0,
              totalBruto: 0,
              totalFinal: 0,
              ahorroTarjeta: 0,
              descHoy: null,
              casiHoy: null,
              descSemana: null,
              descActivo: null,
              encontrados: 0,
              faltantes: [],
              direcciones: new Map(),
              detalle: new Map(),
            });
          }
          const agg = porCadena.get(cadena);
          agg.total += info.precio * it.qty;
          agg.encontrados += 1;
          agg.detalle.set(it.ean, info);
          if (info.direccion) {
            agg.direcciones.set(info.direccion, (agg.direcciones.get(info.direccion) || 0) + 1);
          }

          if (!mejorProd || info.precio < mejorProd.precio) {
            mejorProd = { cadena, precio: info.precio, direccion: info.direccion };
          }
        }

        if (mejorProd) {
          totalCombinado += mejorProd.precio * it.qty;
          encontradosCombinado += 1;
        }
        combinada.push({ item: it, mejor: mejorProd });
      });

      // Agregar faltantes por cadena y evaluar descuentos bancarios / billeteras
      for (const agg of porCadena.values()) {
        for (const it of items) {
          if (!agg.detalle.has(it.ean)) {
            agg.faltantes.push(it.nombre);
          }
        }
        agg.sucursal = sucursalPrincipal(agg.direcciones);
        agg.totalBruto = agg.total;
        if (tieneTarjetas && window.MPTarjetas) {
          const ev = window.MPTarjetas.evaluarCadena(agg.cadena, agg.totalBruto, catalogoDescuentos, ahora);
          agg.descHoy = ev.hoy;
          agg.casiHoy = ev.casiHoy;
          agg.descSemana = ev.mejorSemana;
          agg.descActivo = modoDiaDescuento === "semana" ? agg.descSemana : agg.descHoy;
          agg.totalFinal = agg.descActivo ? agg.descActivo.totalFinal : agg.totalBruto;
          agg.ahorroTarjeta = agg.descActivo ? agg.descActivo.descuento : 0;
        } else {
          agg.totalFinal = agg.totalBruto;
          agg.ahorroTarjeta = 0;
        }
      }

      const ranking = Array.from(porCadena.values()).sort((a, b) =>
        (b.encontrados - a.encontrados) ||
        (a.totalFinal - b.totalFinal) ||
        (a.totalBruto - b.totalBruto) ||
        a.cadena.localeCompare(b.cadena, "es")
      );

      const hora = ahora.toLocaleTimeString("es-AR", { hour: "2-digit", minute: "2-digit" });

      if (!ranking.length) {
        ultimaComparacion = null;
        comparacionDesactualizada = false;
        if (avisoCambios) avisoCambios.hidden = true;
        resultadosWrap.innerHTML = zona && zona.nombre
          ? `<div class="lista-sin-datos">Ninguno de los productos de tu lista apareció hoy en <strong>${esc(zona.nombre)}</strong>. Probá elegir otra localidad cercana arriba o quitá la localidad para ver mínimos del país.</div>`
          : '<div class="lista-sin-datos">No encontramos datos vigentes para comparar estos productos hoy.</div>';
        mostrarEstadoActualizacion(`✓ Precios actualizados a las ${hora}`, "ok");
        resultadosWrap.classList.remove("is-updated");
        void resultadosWrap.offsetWidth;
        resultadosWrap.classList.add("is-updated");
        return;
      }

      const ganador = ranking[0];
      const mismaCobertura = ranking.filter((r) => r.encontrados === ganador.encontrados);
      const masCaroMismaCob = mismaCobertura.length > 1 ? mismaCobertura[mismaCobertura.length - 1] : null;
      const ahorro = masCaroMismaCob ? Math.max(0, masCaroMismaCob.totalFinal - ganador.totalFinal) : 0;
      const ahorroPct = (masCaroMismaCob && masCaroMismaCob.totalFinal > 0)
        ? Math.round((ahorro / masCaroMismaCob.totalFinal) * 100)
        : 0;

      ultimaComparacion = {
        ganador,
        ranking,
        totalItems: items.length,
        totalCombinado,
        encontradosCombinado,
        conZona: Boolean(zona && zona.nombre),
        zonaNombre: zona && zona.nombre ? zona.nombre : "",
        conTarjetas: tieneTarjetas,
        modoDiaDescuento,
      };
      comparacionDesactualizada = false;
      if (avisoCambios) avisoCambios.hidden = true;

      const avisoLocal = !(zona && zona.nombre)
        ? `<p class="lista-aviso-local">Estás viendo <strong>mínimos nacionales</strong>. Elegí tu localidad arriba (o <button type="button" class="lista-link-btn" data-lista-zona-cambiar>tocá acá</button>) para ver qué sucursal cercana te conviene.</p>`
        : "";

      const modoToggleHtml = tieneTarjetas
        ? `<div class="lista-modo-desc" role="group" aria-label="Elegir momento de compra">
            <button type="button" class="lista-modo-btn${modoDiaDescuento === "hoy" ? " is-active" : ""}" data-modo-desc="hoy">Comprando hoy (${esc(hoyNombre)})</button>
            <button type="button" class="lista-modo-btn${modoDiaDescuento === "semana" ? " is-active" : ""}" data-modo-desc="semana">Mejor día de la semana</button>
          </div>`
        : "";

      const precioGanadorHtml = (tieneTarjetas && ganador.ahorroTarjeta > 0)
        ? `<div class="lista-ganador-precios">
            <s class="lista-precio-tachado">${pesos(ganador.totalBruto)}</s>
            <span class="lista-ganador-total">${pesos(ganador.totalFinal)}</span>
          </div>`
        : `<span class="lista-ganador-total">${pesos(ganador.totalFinal)}</span>`;

      let descGanadorHtml = "";
      if (tieneTarjetas && ganador.descActivo && ganador.ahorroTarjeta > 0) {
        const diaTxt = (modoDiaDescuento === "semana" && ganador.descActivo.diaNombre)
          ? ` · día: <strong>${esc(ganador.descActivo.diaNombre)}</strong>`
          : "";
        const topeTxt = ganador.descActivo.tocoTope ? " (tope alcanzado)" : "";
        descGanadorHtml = `<p class="lista-desc-pill">Ahorrás <strong>${pesos(ganador.ahorroTarjeta)} (${ganador.descActivo.pctEfectivo}% real)</strong> con ${esc(ganador.descActivo.medioNombre)}${diaTxt}${topeTxt}</p>`;
      } else if (tieneTarjetas) {
        descGanadorHtml = `<p class="lista-desc-nota">Sin reintegro aplicable ${modoDiaDescuento === "hoy" ? "hoy" : "esta semana"} en ${esc(ganador.cadena)} con tus tarjetas elegidas.</p>`;
      }

      let tipSemanaHtml = "";
      if (tieneTarjetas && modoDiaDescuento === "hoy") {
        let mejorOpSemana = null;
        for (const r of mismaCobertura) {
          if (!r.descSemana) continue;
          if (!mejorOpSemana || r.descSemana.totalFinal < mejorOpSemana.descSemana.totalFinal) {
            mejorOpSemana = r;
          }
        }
        if (mejorOpSemana && mejorOpSemana.descSemana && mejorOpSemana.descSemana.totalFinal < ganador.totalFinal) {
          const difSem = ganador.totalFinal - mejorOpSemana.descSemana.totalFinal;
          tipSemanaHtml = `<p class="lista-tip-semana">📅 <strong>Mejor día esta semana:</strong> el <strong>${esc(mejorOpSemana.descSemana.diaNombre)}</strong> en <strong>${esc(mejorOpSemana.cadena)}</strong> con ${esc(mejorOpSemana.descSemana.medioNombre)} pagarías <strong>${pesos(mejorOpSemana.descSemana.totalFinal)}</strong> (${pesos(difSem)} menos que hoy). <button type="button" class="lista-link-btn" data-modo-desc="semana">Ver comparativa semanal</button></p>`;
        } else if (ganador.casiHoy) {
          tipSemanaHtml = `<p class="lista-tip-semana">💡 Sumando <strong>${pesos(ganador.casiHoy.faltaParaMinimo)}</strong> llegás al mínimo para <strong>${ganador.casiHoy.promo.porcentaje}%</strong> con ${esc(ganador.casiHoy.medioNombre)} hoy en ${esc(ganador.cadena)}.</p>`;
        }
      }

      const tipTarjetasHtml = !tieneTarjetas
        ? `<p class="lista-tip-semana">💳 ¿Usás MODO, Cuenta DNI o tarjetas bancarias? <button type="button" class="lista-link-btn" data-abrir-tarjetas>Elegilas gratis acá</button> para ver cuánto ahorrás.</p>`
        : "";

      const ahorroHtml = ahorro > 0
        ? `<p class="lista-ganador-ahorro">Ahorrás <strong>${pesos(ahorro)} (${ahorroPct}%)</strong> frente a ${esc(masCaroMismaCob.cadena)}.</p>`
        : "";

      const sucursalHtml = ganador.sucursal
        ? `<p class="lista-ganador-dir">Sucursal más barata estimada: <strong>${esc(ganador.sucursal)}</strong></p>`
        : "";

      const cobHtml = ganador.encontrados < items.length
        ? `Cubre <strong>${ganador.encontrados} de ${items.length}</strong> productos`
        : `Tiene los <strong>${items.length} productos</strong> de tu lista`;

      const combinadaHtml = (!tieneTarjetas && encontradosCombinado === ganador.encontrados && totalCombinado < ganador.totalBruto)
        ? `<p class="lista-combinada">💡 Si combinás lo más barato de cada cadena pagarías <strong>${pesos(totalCombinado)}</strong> (${pesos(ganador.totalBruto - totalCombinado)} menos).</p>`
        : "";

      const tablaHtml = `
        <div class="tabla-scroll">
          <table class="tabla tabla-compacta">
            <thead>
              <tr>
                <th>Cadena</th>
                <th class="num">Productos</th>
                <th class="num">${tieneTarjetas ? "Con desc." : "Total"}</th>
                <th class="num">Diferencia</th>
              </tr>
            </thead>
            <tbody>
              ${ranking.map((r, i) => {
                const dif = r.encontrados === ganador.encontrados
                  ? (i === 0 ? "Más barato" : `+${pesos(r.totalFinal - ganador.totalFinal)}`)
                  : `Faltan ${items.length - r.encontrados}`;
                const faltaTitle = r.faltantes.length
                  ? ` title="No encontrado: ${esc(r.faltantes.join(", "))}"`
                  : "";
                const subDesc = (tieneTarjetas && r.descActivo && r.ahorroTarjeta > 0)
                  ? `<span class="lista-td-desc">${esc(r.descActivo.medioNombre)}${modoDiaDescuento === "semana" && r.descActivo.diaNombre ? ` (${esc(r.descActivo.diaNombre)})` : ""} · -${pesos(r.ahorroTarjeta)}</span>`
                  : "";
                const totalCelda = (tieneTarjetas && r.ahorroTarjeta > 0)
                  ? `<s class="lista-td-tachado">${pesos(r.totalBruto)}</s> <strong>${pesos(r.totalFinal)}</strong>`
                  : `<strong>${pesos(r.totalFinal)}</strong>`;
                return `<tr${i === 0 ? ' class="fila-ganadora"' : ""}${faltaTitle}>
                  <td><strong>${esc(r.cadena)}</strong>${r.sucursal ? `<span class="lista-td-dir">${esc(r.sucursal)}</span>` : ""}${subDesc}</td>
                  <td class="num">${r.encontrados}/${items.length}</td>
                  <td class="num">${totalCelda}</td>
                  <td class="num">${esc(dif)}</td>
                </tr>`;
              }).join("")}
            </tbody>
          </table>
        </div>`;

      const detalleHtml = `
        <details class="lista-detalle">
          <summary>Ver mejor precio producto por producto (lista)</summary>
          <ul class="lista-detalle-ul">
            ${combinada.map(({ item, mejor }) => {
              if (!mejor) {
                return `<li><span>${item.qty}× ${esc(item.nombre)}</span><em>Sin datos</em></li>`;
              }
              return `<li><span>${item.qty}× ${esc(item.nombre)}</span><strong>${pesos(mejor.precio * item.qty)} <small>(${esc(mejor.cadena)})</small></strong></li>`;
            }).join("")}
          </ul>
        </details>`;

      const avisoDescHtml = tieneTarjetas
        ? `<p class="nota-campo lista-desc-aviso">Los descuentos con tarjeta son una estimación orientativa: verificá exclusiones (carnicería, electro, bebidas) y topes antes de pagar. <a href="/contacto?motivo=Actualizaci%C3%B3n+de+descuento+bancario">¿Cambió una promo? Avisanos</a>.</p>`
        : "";

      resultadosWrap.innerHTML = `
        ${avisoLocal}
        ${modoToggleHtml}
        <div class="lista-ganador">
          <div class="lista-ganador-top">
            <span class="lista-ganador-badge">${zona && zona.nombre ? `Más barato en ${esc(zona.nombre)}` : "Más barato del país"}</span>
            <span class="lista-ganador-cob">${cobHtml}</span>
          </div>
          <div class="lista-ganador-main">
            <strong class="lista-ganador-cadena">${esc(ganador.cadena)}</strong>
            ${precioGanadorHtml}
          </div>
          ${descGanadorHtml}
          ${sucursalHtml}
          ${ahorroHtml}
          ${combinadaHtml}
        </div>
        ${tipSemanaHtml}
        ${tipTarjetasHtml}
        ${tablaHtml}
        ${detalleHtml}
        ${fechaTexto ? `<p class="nota-campo">Precios oficiales SEPA relevados el ${esc(fechaTexto)}.</p>` : ""}
        ${avisoDescHtml}`;

      mostrarEstadoActualizacion(`✓ Precios actualizados a las ${hora}`, "ok");
      resultadosWrap.classList.remove("is-updated");
      void resultadosWrap.offsetWidth;
      resultadosWrap.classList.add("is-updated");

      renderLista();
      if (estabaOculto || !resultadosVisiblesEnPantalla()) {
        requestAnimationFrame(() => {
          resultadosWrap.scrollIntoView({ behavior: "smooth", block: "start" });
        });
      }
    } catch (err) {
      resultadosWrap.innerHTML = '<div class="lista-sin-datos">No pudimos actualizar los precios en este momento. Revisá tu conexión y volvé a intentar.</div>';
      mostrarEstadoActualizacion("No pudimos actualizar los precios ahora. Revisá tu conexión y volvé a intentar.", "error");
    } finally {
      comparando = false;
      if (btnComparar) {
        btnComparar.disabled = window.MPLista.count() === 0;
        btnComparar.removeAttribute("aria-busy");
        btnComparar.textContent = "Actualizar precios y comparar";
      }
    }
  }

  if (btnComparar) {
    btnComparar.addEventListener("click", () => compararLista({ forceRefresh: true }));
  }

  function construirTextoCompartir() {
    const items = window.MPLista.getAll();
    const lines = [];
    const subtitulo = zona && zona.nombre
      ? `en ${zona.nombre}`
      : "en Argentina";
    lines.push(`🛒 *Mi lista de compra (${subtitulo}) — Menor Precio*`);
    if (fechaTexto) lines.push(`Datos SEPA del ${fechaTexto}`);
    lines.push("");

    for (const it of items) {
      const enGanador = precioGanadorParaItem(it.ean);
      const precioTxt = enGanador
        ? ` (${pesos(enGanador.precio)} c/u)`
        : (it.precioRef ? ` (desde ${pesos(it.precioRef)})` : "");
      lines.push(`• ${it.qty}× ${it.nombre}${precioTxt}`);
    }

    if (ultimaComparacion && ultimaComparacion.ganador && !comparacionDesactualizada) {
      const g = ultimaComparacion.ganador;
      lines.push("");
      if (ultimaComparacion.conTarjetas && g.ahorroTarjeta > 0 && g.descActivo) {
        const diaTxt = (ultimaComparacion.modoDiaDescuento === "semana" && g.descActivo.diaNombre)
          ? `, ${g.descActivo.diaNombre}`
          : "";
        lines.push(`🏆 *Súper más barato:* ${g.cadena} — *${pesos(g.totalFinal)}* (lista ${pesos(g.totalBruto)}, ahorrás ${pesos(g.ahorroTarjeta)} con ${g.descActivo.medioNombre}${diaTxt})`);
      } else {
        lines.push(`🏆 *Súper más barato:* ${g.cadena} — *${pesos(g.totalFinal || g.total)}* (${g.encontrados}/${ultimaComparacion.totalItems} productos)`);
      }
      if (g.sucursal) {
        lines.push(`📍 Sucursal: ${g.sucursal}`);
      }
    }

    const codificados = items.slice(0, 60).map((it) => `${encodeURIComponent(it.ean)}:${it.qty}`).join(",");
    if (codificados) {
      lines.push("");
      lines.push(`👉 Abrila y comparala acá: https://menorprecio.com.ar/lista/?items=${codificados}`);
    }
    return lines.join("\n");
  }

  if (btnWhatsapp) {
    btnWhatsapp.addEventListener("click", () => {
      if (!window.MPLista.count()) return;
      const texto = construirTextoCompartir();
      const url = "https://api.whatsapp.com/send?text=" + encodeURIComponent(texto);
      window.open(url, "_blank", "noopener,noreferrer");
    });
  }

  if (btnCopiar) {
    btnCopiar.addEventListener("click", async () => {
      if (!window.MPLista.count()) return;
      const texto = construirTextoCompartir();
      let ok = false;
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          await navigator.clipboard.writeText(texto);
          ok = true;
        }
      } catch (e) {}
      if (!ok) {
        const ta = document.createElement("textarea");
        ta.value = texto;
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        try { ok = document.execCommand("copy"); } catch (e) {}
        document.body.removeChild(ta);
      }
      if (ok) {
        const prev = btnCopiar.textContent;
        btnCopiar.textContent = "¡Copiado!";
        setTimeout(() => { btnCopiar.textContent = prev; }, 2000);
      }
    });
  }

  async function revisarImportacionURL() {
    if (!importarWrap || !window.location.search) return;
    const params = new URLSearchParams(window.location.search);
    const rawItems = params.get("items");
    if (!rawItems) return;

    const pares = [];
    const vistos = new Set();
    for (const parte of rawItems.split(",").slice(0, 60)) {
      const [rawEan, rawQty] = parte.split(":");
      const ean = (rawEan || "").trim();
      if (!/^[A-Za-z0-9_-]{4,64}$/.test(ean) || vistos.has(ean)) continue;
      vistos.add(ean);
      const qNum = parseInt(rawQty || "1", 10);
      const qty = Number.isFinite(qNum) && qNum >= 1 ? Math.min(99, qNum) : 1;
      pares.push({ ean, qty });
    }
    if (!pares.length) return;

    importarWrap.hidden = false;
    importarWrap.innerHTML = '<p class="nota-campo">Cargando lista compartida…</p>';

    let indices = [];
    try {
      indices = await cargarTodo();
    } catch (e) {
      indices = [];
    }
    const mapaIndices = new Map(indices.map((it) => [it[0], it]));
    const resueltos = pares.map((p) => {
      const hit = mapaIndices.get(p.ean);
      return {
        ean: p.ean,
        nombre: hit ? hit[1] : `Producto ${p.ean}`,
        presentacion: hit ? (hit[5] || "") : "",
        qty: p.qty,
        checked: false,
        precioRef: hit ? (Number(hit[3]) || 0) : 0,
      };
    });

    function limpiarURL() {
      try {
        const cleanUrl = window.location.pathname + window.location.hash;
        window.history.replaceState(null, "", cleanUrl);
      } catch (e) {}
    }

    const actuales = window.MPLista.getAll();
    const tienePrevios = actuales.length > 0;

    if (!tienePrevios) {
      window.MPLista.replaceAll(resueltos);
      limpiarURL();
      importarWrap.innerHTML = `
        <div class="lista-importar-texto">
          <strong>Cargamos tu lista con ${resueltos.length} ${resueltos.length === 1 ? "producto" : "productos"}.</strong>
          <span>Ya podés actualizar precios, comparar y compartir.</span>
        </div>
        <div class="lista-importar-acciones">
          <button type="button" id="imp-ok" class="btn-primario">Entendido</button>
          <button type="button" id="imp-deshacer" class="lista-link-btn">Deshacer</button>
        </div>`;
      const btnImpOk = document.getElementById("imp-ok");
      const btnImpUndo = document.getElementById("imp-deshacer");
      if (btnImpOk) {
        btnImpOk.addEventListener("click", () => {
          importarWrap.hidden = true;
          importarWrap.innerHTML = "";
        });
      }
      if (btnImpUndo) {
        btnImpUndo.addEventListener("click", () => {
          window.MPLista.clear();
          importarWrap.hidden = true;
          importarWrap.innerHTML = "";
        });
      }
      return;
    }

    const mapaActuales = new Map(actuales.map((it) => [it.ean, it.qty]));
    const esIdentica = actuales.length === resueltos.length &&
      resueltos.every((r) => mapaActuales.get(r.ean) === r.qty);
    if (esIdentica) {
      limpiarURL();
      importarWrap.innerHTML = `
        <div class="lista-importar-texto">
          <strong>Esta lista ya estaba cargada en tu navegador.</strong>
        </div>
        <div class="lista-importar-acciones">
          <button type="button" id="imp-ok" class="btn-secundario">Cerrar</button>
        </div>`;
      const btnImpOk = document.getElementById("imp-ok");
      if (btnImpOk) {
        btnImpOk.addEventListener("click", () => {
          importarWrap.hidden = true;
          importarWrap.innerHTML = "";
        });
      }
      return;
    }

    importarWrap.innerHTML = `
      <div class="lista-importar-texto">
        <strong>Te compartieron una lista con ${resueltos.length} ${resueltos.length === 1 ? "producto" : "productos"}.</strong>
        <span>Elegí si querés sumarlos a los tuyos o reemplazar tu lista actual.</span>
      </div>
      <div class="lista-importar-acciones">
        <button type="button" id="imp-agregar" class="btn-primario">Agregar a mi lista</button>
        <button type="button" id="imp-reemplazar" class="btn-secundario">Reemplazar mi lista</button>
        <button type="button" id="imp-descartar" class="lista-link-btn">Descartar</button>
      </div>`;

    const btnImpAdd = document.getElementById("imp-agregar");
    const btnImpRep = document.getElementById("imp-reemplazar");
    const btnImpDesc = document.getElementById("imp-descartar");

    if (btnImpAdd) {
      btnImpAdd.addEventListener("click", () => {
        window.MPLista.mergeItems(resueltos);
        importarWrap.hidden = true;
        importarWrap.innerHTML = "";
        limpiarURL();
      });
    }
    if (btnImpRep) {
      btnImpRep.addEventListener("click", () => {
        window.MPLista.replaceAll(resueltos);
        importarWrap.hidden = true;
        importarWrap.innerHTML = "";
        limpiarURL();
      });
    }
    if (btnImpDesc) {
      btnImpDesc.addEventListener("click", () => {
        importarWrap.hidden = true;
        importarWrap.innerHTML = "";
        limpiarURL();
      });
    }
  }

  document.addEventListener("mp:lista", () => {
    renderLista();
  });

  document.addEventListener("mp:zona", (e) => {
    zona = (e && "detail" in e) ? e.detail : leerZona();
    actualizarZonaUI();
    if (zonaPicker && !zonaPicker.hidden) {
      cerrarPickerZona();
    }
    if (ultimaComparacion && window.MPLista.count() > 0 && !comparando) {
      compararLista({ forceRefresh: false });
    } else {
      marcarDesactualizada();
    }
  });

  document.addEventListener("mp:tarjetas", () => {
    actualizarResumenTarjetas();
    if (ultimaComparacion && window.MPLista.count() > 0 && !comparando) {
      compararLista({ forceRefresh: false });
    }
  });

  function revisarAvisoStorage() {
    if (!importarWrap || !importarWrap.hidden) return;
    if (window.MPLista && typeof window.MPLista.storageOk === "function" && !window.MPLista.storageOk()) {
      importarWrap.hidden = false;
      importarWrap.innerHTML = `
        <div class="lista-importar-texto">
          <strong>Tu navegador está bloqueando el guardado local.</strong>
          <span>Podés armar y comparar tu lista durante esta visita, pero no se guardará al cerrar la pestaña (modo privado o cookies bloqueadas).</span>
        </div>
        <div class="lista-importar-acciones">
          <button type="button" id="imp-storage-cerrar" class="lista-link-btn">Entendido</button>
        </div>`;
      const btnCerrar = document.getElementById("imp-storage-cerrar");
      if (btnCerrar) {
        btnCerrar.addEventListener("click", () => {
          importarWrap.hidden = true;
          importarWrap.innerHTML = "";
        });
      }
    }
  }

  function refrescarVistaLista(resetComparando) {
    if (resetComparando && comparando) {
      comparando = false;
      if (btnComparar) {
        btnComparar.removeAttribute("aria-busy");
        btnComparar.textContent = "Actualizar precios y comparar";
      }
    }
    try {
      zona = leerZona();
      actualizarZonaUI();
    } catch (e) {}
    try {
      actualizarResumenTarjetas();
    } catch (e) {}
    try {
      renderLista();
    } catch (e) {}
  }

  window.addEventListener("pageshow", () => {
    refrescarVistaLista(true);
  });

  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") {
      refrescarVistaLista(false);
    }
  });

  try {
    renderLista();
  } catch (e) {}
  try {
    actualizarZonaUI();
  } catch (e) {}
  try {
    actualizarResumenTarjetas();
  } catch (e) {}
  try {
    if (window.MPTarjetas && window.MPTarjetas.countActivos() > 0) {
      window.MPTarjetas.cargarCatalogo().then((cat) => {
        if (cat) {
          catalogoDescuentos = cat;
          actualizarResumenTarjetas();
        }
      }).catch(() => {});
    }
  } catch (e) {}
  try {
    revisarAvisoStorage();
  } catch (e) {}
  try {
    Promise.resolve(revisarImportacionURL()).catch(() => {});
  } catch (e) {}
})();
