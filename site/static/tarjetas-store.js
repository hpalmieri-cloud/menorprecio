// Almacén local (solo navegador) para tarjetas/billeteras y motor de cálculo
// de descuentos bancarios con topes de reintegro, mínimos y vencimiento automático.
(function () {
  "use strict";

  const CLAVE = "menorprecio.tarjetas";
  const DIAS_SEMANA = ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"];
  const meta = document.querySelector('meta[name="mp-version"]');
  const sufijo = meta && meta.content ? `?v=${encodeURIComponent(meta.content)}` : "";

  let catalogoPromesa = null;
  let catalogoCache = null;

  const norm = (s) => (s || "")
    .normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();

  function isoLocal(d) {
    const dt = d instanceof Date ? d : new Date();
    const y = dt.getFullYear();
    const m = String(dt.getMonth() + 1).padStart(2, "0");
    const day = String(dt.getDate()).padStart(2, "0");
    return `${y}-${m}-${day}`;
  }

  function estadoVacio() {
    return {
      medios: [],
      manual: { activo: false, cadenaId: "", porcentaje: 0, tope: 0, etiqueta: "Descuento propio" },
    };
  }

  function sanitizarManual(raw) {
    if (!raw || typeof raw !== "object") {
      return { activo: false, cadenaId: "", porcentaje: 0, tope: 0, etiqueta: "Descuento propio" };
    }
    const pct = Math.min(80, Math.max(0, Number(raw.porcentaje) || 0));
    const tope = Math.max(0, Math.round(Number(raw.tope) || 0));
    const cadenaId = String(raw.cadenaId || "").trim().slice(0, 40);
    const etiqueta = String(raw.etiqueta || "Descuento propio").trim().slice(0, 48) || "Descuento propio";
    return {
      activo: Boolean(raw.activo) && pct > 0,
      cadenaId,
      porcentaje: pct,
      tope,
      etiqueta,
    };
  }

  function leer() {
    try {
      const raw = JSON.parse(localStorage.getItem(CLAVE) || "null");
      if (!raw || typeof raw !== "object") return estadoVacio();
      const vistos = new Set();
      const medios = [];
      if (Array.isArray(raw.medios)) {
        for (const id of raw.medios) {
          const k = String(id || "").trim();
          if (!k || vistos.has(k) || !/^[a-z0-9_-]{2,40}$/.test(k)) continue;
          vistos.add(k);
          medios.push(k);
        }
      }
      return {
        medios,
        manual: sanitizarManual(raw.manual),
      };
    } catch (e) {
      return estadoVacio();
    }
  }

  function guardar(estado) {
    try {
      localStorage.setItem(CLAVE, JSON.stringify(estado));
    } catch (e) { /* modo privado o cuota llena */ }
    document.dispatchEvent(new CustomEvent("mp:tarjetas", { detail: estado }));
  }

  function estaVigente(promo, hoyDate) {
    if (!promo || !promo.desde || !promo.hasta) return false;
    const hoyISO = typeof hoyDate === "string" ? hoyDate : isoLocal(hoyDate);
    if (hoyISO < promo.desde || hoyISO > promo.hasta) return false;
    if (Array.isArray(promo.fechas_puntuales) && promo.fechas_puntuales.length > 0) {
      return promo.fechas_puntuales.some((fp) => fp >= hoyISO);
    }
    return true;
  }

  function aplicaEnFecha(promo, fechaDate) {
    const fechaISO = isoLocal(fechaDate);
    if (!promo || !promo.desde || !promo.hasta) return false;
    if (fechaISO < promo.desde || fechaISO > promo.hasta) return false;
    if (Array.isArray(promo.fechas_puntuales) && promo.fechas_puntuales.length > 0) {
      return promo.fechas_puntuales.includes(fechaISO);
    }
    return Array.isArray(promo.dias) && promo.dias.includes(fechaDate.getDay());
  }

  function calcularAhorro(totalBruto, promo) {
    const bruto = Math.max(0, Number(totalBruto) || 0);
    if (!promo || bruto <= 0) {
      return { aplica: false, descuento: 0, totalFinal: bruto, pctEfectivo: 0, tocoTope: false, faltaParaMinimo: 0 };
    }
    const minimo = Math.max(0, Number(promo.compra_minima) || 0);
    if (minimo > 0 && bruto < minimo) {
      return {
        aplica: false,
        descuento: 0,
        totalFinal: bruto,
        pctEfectivo: 0,
        tocoTope: false,
        faltaParaMinimo: Math.ceil(minimo - bruto),
      };
    }
    const pct = Math.max(0, Math.min(80, Number(promo.porcentaje) || 0));
    if (pct <= 0) {
      return { aplica: false, descuento: 0, totalFinal: bruto, pctEfectivo: 0, tocoTope: false, faltaParaMinimo: 0 };
    }
    let descuento = Math.round((bruto * pct) / 100);
    const tope = Math.max(0, Number(promo.tope) || 0);
    let tocoTope = false;
    if (tope > 0 && descuento > tope) {
      descuento = tope;
      tocoTope = true;
    }
    if (descuento > bruto) descuento = bruto;
    const totalFinal = Math.max(0, bruto - descuento);
    const pctEfectivo = bruto > 0 ? Math.round((descuento / bruto) * 100) : 0;
    return {
      aplica: descuento > 0,
      descuento,
      totalFinal,
      pctEfectivo,
      tocoTope,
      faltaParaMinimo: 0,
    };
  }

  function resolverCadenaId(banderaSepa, catalogo) {
    if (!catalogo || !Array.isArray(catalogo.cadenas)) return "";
    const clave = norm(banderaSepa);
    if (!clave) return "";
    for (const c of catalogo.cadenas) {
      if (norm(c.id) === clave || norm(c.nombre) === clave) return c.id;
      if (Array.isArray(c.banderas_sepa)) {
        for (const b of c.banderas_sepa) {
          if (norm(b) === clave) return c.id;
        }
      }
    }
    return "";
  }

  function nombreMedio(medioId, catalogo) {
    if (catalogo && Array.isArray(catalogo.medios)) {
      const m = catalogo.medios.find((x) => x.id === medioId);
      if (m) return m.corto || m.nombre;
    }
    return medioId;
  }

  function medioCoincide(promo, mediosSet) {
    if (!promo || !mediosSet.size) return null;
    if (mediosSet.has(promo.medio_id)) return promo.medio_id;
    if (Array.isArray(promo.medios_compatibles)) {
      for (const mc of promo.medios_compatibles) {
        if (mediosSet.has(mc)) return mc;
      }
    }
    return null;
  }

  function cargarCatalogo() {
    if (catalogoCache) return Promise.resolve(catalogoCache);
    if (!catalogoPromesa) {
      catalogoPromesa = fetch(`/datos/descuentos.json${sufijo}`)
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => {
          catalogoCache = d && Array.isArray(d.promos) ? d : null;
          return catalogoCache;
        })
        .catch(() => null);
    }
    return catalogoPromesa;
  }

  function evaluarCadena(banderaSepa, totalBruto, catalogo, hoyDate) {
    const estado = leer();
    const mediosSet = new Set(estado.medios);
    const hoy = hoyDate instanceof Date ? new Date(hoyDate.getFullYear(), hoyDate.getMonth(), hoyDate.getDate()) : (() => {
      const now = new Date();
      return new Date(now.getFullYear(), now.getMonth(), now.getDate());
    })();

    const cadenaId = resolverCadenaId(banderaSepa, catalogo);
    let mejorHoy = null;
    let casiHoy = null;
    let mejorSemana = null;

    // 1. Descuento manual del usuario (aplica todos los días si está activo)
    const manual = estado.manual;
    if (manual && manual.activo && (!manual.cadenaId || manual.cadenaId === cadenaId)) {
      const promoManual = {
        id: "manual",
        porcentaje: manual.porcentaje,
        tope: manual.tope,
        compra_minima: 0,
        tope_periodo: manual.tope > 0 ? "transaccion" : "sin_tope",
        condicion: "Descuento cargado manualmente por vos.",
      };
      const calc = calcularAhorro(totalBruto, promoManual);
      if (calc.aplica) {
        mejorHoy = {
          promo: promoManual,
          medioNombre: manual.etiqueta || "Descuento propio",
          descuento: calc.descuento,
          totalFinal: calc.totalFinal,
          pctEfectivo: calc.pctEfectivo,
          tocoTope: calc.tocoTope,
          esManual: true,
        };
        mejorSemana = {
          ...mejorHoy,
          diaNombre: "hoy",
          fechaISO: isoLocal(hoy),
          esHoy: true,
        };
      }
    }

    // 2. Promociones vigentes del catálogo para las tarjetas/billeteras seleccionadas
    if (catalogo && Array.isArray(catalogo.promos) && cadenaId && mediosSet.size > 0) {
      const candidatas = catalogo.promos.filter((p) => p.cadena_id === cadenaId && estaVigente(p, hoy));
      for (const p of candidatas) {
        const matchId = medioCoincide(p, mediosSet);
        if (!matchId) continue;
        // Mostrar el nombre del medio principal si el usuario lo tiene, si no el que coincidió
        const mNombre = matchId === p.medio_id
          ? nombreMedio(p.medio_id, catalogo)
          : `${nombreMedio(matchId, catalogo)} vía ${nombreMedio(p.medio_id, catalogo)}`;

        for (let offset = 0; offset < 7; offset += 1) {
          const fechaEval = new Date(hoy.getFullYear(), hoy.getMonth(), hoy.getDate() + offset);
          if (!aplicaEnFecha(p, fechaEval)) continue;
          const calc = calcularAhorro(totalBruto, p);

          if (offset === 0 && !calc.aplica && calc.faltaParaMinimo > 0) {
            if (!casiHoy || calc.faltaParaMinimo < casiHoy.faltaParaMinimo) {
              casiHoy = { promo: p, medioNombre: mNombre, faltaParaMinimo: calc.faltaParaMinimo };
            }
          }

          if (!calc.aplica) continue;

          if (offset === 0) {
            if (!mejorHoy || calc.descuento > mejorHoy.descuento) {
              mejorHoy = {
                promo: p,
                medioNombre: mNombre,
                descuento: calc.descuento,
                totalFinal: calc.totalFinal,
                pctEfectivo: calc.pctEfectivo,
                tocoTope: calc.tocoTope,
                esManual: false,
              };
            }
          }

          const diaNombre = offset === 0
            ? "hoy"
            : (offset === 1 ? "mañana" : DIAS_SEMANA[fechaEval.getDay()]);
          if (!mejorSemana || calc.descuento > mejorSemana.descuento || (calc.descuento === mejorSemana.descuento && offset === 0 && !mejorSemana.esHoy)) {
            mejorSemana = {
              promo: p,
              medioNombre: mNombre,
              descuento: calc.descuento,
              totalFinal: calc.totalFinal,
              pctEfectivo: calc.pctEfectivo,
              tocoTope: calc.tocoTope,
              esManual: false,
              diaNombre,
              fechaISO: isoLocal(fechaEval),
              esHoy: offset === 0,
            };
          }
        }
      }
    }

    // Solo mostrar casiHoy si realmente mejoraría lo de hoy o no hay nada hoy
    if (casiHoy && mejorHoy) {
      const potencial = calcularAhorro(totalBruto + casiHoy.faltaParaMinimo, casiHoy.promo);
      if (potencial.descuento <= mejorHoy.descuento) {
        casiHoy = null;
      }
    }

    return {
      cadenaId,
      hoy: mejorHoy,
      casiHoy,
      mejorSemana,
    };
  }

  const API = {
    CLAVE,
    DIAS_SEMANA,
    isoLocal,
    get() {
      return leer();
    },
    getMedios() {
      return leer().medios;
    },
    hasMedio(id) {
      return leer().medios.includes(String(id || "").trim());
    },
    toggleMedio(id) {
      const key = String(id || "").trim();
      if (!key) return false;
      const estado = leer();
      const idx = estado.medios.indexOf(key);
      let activo = false;
      if (idx >= 0) {
        estado.medios.splice(idx, 1);
      } else {
        estado.medios.push(key);
        activo = true;
      }
      guardar(estado);
      return activo;
    },
    setMedios(ids) {
      const estado = leer();
      const vistos = new Set();
      estado.medios = [];
      for (const id of (ids || [])) {
        const k = String(id || "").trim();
        if (!k || vistos.has(k) || !/^[a-z0-9_-]{2,40}$/.test(k)) continue;
        vistos.add(k);
        estado.medios.push(k);
      }
      guardar(estado);
      return estado;
    },
    setManual(obj) {
      const estado = leer();
      estado.manual = sanitizarManual(obj);
      guardar(estado);
      return estado;
    },
    clear() {
      guardar(estadoVacio());
      return estadoVacio();
    },
    countActivos() {
      const estado = leer();
      return estado.medios.length + (estado.manual && estado.manual.activo ? 1 : 0);
    },
    cargarCatalogo,
    estaVigente,
    aplicaEnFecha,
    calcularAhorro,
    resolverCadenaId,
    evaluarCadena,
  };

  window.MPTarjetas = API;

  window.addEventListener("storage", (e) => {
    if (e.key === CLAVE) {
      document.dispatchEvent(new CustomEvent("mp:tarjetas", { detail: leer() }));
    }
  });
})();
