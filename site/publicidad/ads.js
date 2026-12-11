// Publicidad geolocalizada para Menor Precio (silenciosa si no hay anuncios activos).
(function () {
  "use strict";

  var SLUGS_PROVINCIA = {
    "salta": "AR-A",
    "buenos-aires": "AR-B",
    "ciudad-de-buenos-aires": "AR-C",
    "san-luis": "AR-D",
    "entre-rios": "AR-E",
    "la-rioja": "AR-F",
    "santiago-del-estero": "AR-G",
    "chaco": "AR-H",
    "san-juan": "AR-J",
    "catamarca": "AR-K",
    "la-pampa": "AR-L",
    "mendoza": "AR-M",
    "misiones": "AR-N",
    "formosa": "AR-P",
    "neuquen": "AR-Q",
    "rio-negro": "AR-R",
    "santa-fe": "AR-S",
    "tucuman": "AR-T",
    "chubut": "AR-U",
    "tierra-del-fuego": "AR-V",
    "corrientes": "AR-W",
    "cordoba": "AR-X",
    "jujuy": "AR-Y",
    "santa-cruz": "AR-Z"
  };

  var NOMBRES_PROVINCIA = {
    "AR-A": "Salta",
    "AR-B": "Buenos Aires",
    "AR-C": "CABA",
    "AR-D": "San Luis",
    "AR-E": "Entre Ríos",
    "AR-F": "La Rioja",
    "AR-G": "Santiago del Estero",
    "AR-H": "Chaco",
    "AR-J": "San Juan",
    "AR-K": "Catamarca",
    "AR-L": "La Pampa",
    "AR-M": "Mendoza",
    "AR-N": "Misiones",
    "AR-P": "Formosa",
    "AR-Q": "Neuquén",
    "AR-R": "Río Negro",
    "AR-S": "Santa Fe",
    "AR-T": "Tucumán",
    "AR-U": "Chubut",
    "AR-V": "Tierra del Fuego",
    "AR-W": "Corrientes",
    "AR-X": "Córdoba",
    "AR-Y": "Jujuy",
    "AR-Z": "Santa Cruz"
  };

  function norm(s) {
    return String(s || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .trim();
  }

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    });
  }

  function hoyArgentina(nowMs) {
    var ms = typeof nowMs === "number" ? nowMs : Date.now();
    return new Date(ms - 10800000).toISOString().slice(0, 10);
  }

  function estaVencido(anuncio, hoyAr) {
    if (!anuncio || !anuncio.fecha_baja) return false;
    var v = String(anuncio.fecha_baja).trim();
    if (!/^\d{4}-\d{2}-\d{2}$/.test(v)) return false;
    return (hoyAr || hoyArgentina()) > v;
  }

  function inferirIsoDesdeRuta(pathname) {
    var m = String(pathname || "").match(/^\/precios\/zona\/([^/]+)\/?/);
    if (!m) return null;
    return SLUGS_PROVINCIA[m[1]] || null;
  }

  function coincideLocalidad(anuncio, zona) {
    if (!zona || (!zona.id && !zona.nombre)) return false;
    var locs = Array.isArray(anuncio.localidades) ? anuncio.localidades : [];
    var zNombre = norm(zona.nombre);
    var zIso = zona.iso || "";
    for (var i = 0; i < locs.length; i++) {
      var l = locs[i];
      if (!l) continue;
      if (l.id && zona.id && l.id === zona.id) return true;
      if (l.nombre && zNombre && norm(l.nombre) === zNombre) {
        if (!l.iso || !zIso || l.iso === zIso) return true;
      }
    }
    return false;
  }

  function seleccionarAnuncio(anuncios, zona, pathname, rng, hoyAr) {
    var hoy = hoyAr || hoyArgentina();
    var lista = Array.isArray(anuncios) ? anuncios.filter(function (a) {
      return a && a.activo !== false && !estaVencido(a, hoy);
    }) : [];
    if (!lista.length) return null;

    var iso = (zona && zona.iso) || inferirIsoDesdeRuta(pathname);

    var porLocalidad = [];
    if (zona && (zona.id || zona.nombre)) {
      porLocalidad = lista.filter(function (a) {
        return a.alcance === "localidad" && coincideLocalidad(a, zona);
      });
    }

    var porProvincia = [];
    if (!porLocalidad.length && iso) {
      porProvincia = lista.filter(function (a) {
        return a.alcance === "provincia" &&
          Array.isArray(a.provincias) &&
          a.provincias.indexOf(iso) !== -1;
      });
    }

    var nacionales = [];
    if (!porLocalidad.length && !porProvincia.length) {
      nacionales = lista.filter(function (a) {
        return !a.alcance || a.alcance === "nacional";
      });
    }

    var candidatos = porLocalidad.length
      ? porLocalidad
      : (porProvincia.length ? porProvincia : nacionales);

    if (!candidatos.length) return null;
    var rand = typeof rng === "function" ? rng : Math.random;
    var idx = Math.floor(rand() * candidatos.length);
    if (idx >= candidatos.length) idx = candidatos.length - 1;
    return {
      anuncio: candidatos[idx],
      nivel: porLocalidad.length ? "localidad" : (porProvincia.length ? "provincia" : "nacional"),
      iso: iso || null
    };
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = {
      SLUGS_PROVINCIA: SLUGS_PROVINCIA,
      norm: norm,
      inferirIsoDesdeRuta: inferirIsoDesdeRuta,
      hoyArgentina: hoyArgentina,
      estaVencido: estaVencido,
      seleccionarAnuncio: seleccionarAnuncio
    };
  }

  if (typeof document === "undefined" || typeof window === "undefined") {
    return;
  }

  function inyectarEstilos() {
    if (document.getElementById("mp-ad-styles")) return;
    var st = document.createElement("style");
    st.id = "mp-ad-styles";
    st.textContent =
      ".mp-ad-slot{margin:14px auto;padding:0 16px;max-width:760px;box-sizing:border-box}" +
      ".mp-ad-slot[hidden]{display:none!important}" +
      ".mp-ad-wrap{display:flex;flex-direction:column;align-items:center;gap:4px}" +
      ".mp-ad-label{font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:#64748b;font-weight:600;line-height:1.2}" +
      ".mp-ad-link{display:block;border-radius:10px;overflow:hidden;border:1px solid rgba(15,23,42,.12);background:#fff;box-shadow:0 2px 8px rgba(15,23,42,.06);transition:transform .15s ease,box-shadow .15s ease}" +
      ".mp-ad-link:hover,.mp-ad-link:focus-visible{transform:translateY(-1px);box-shadow:0 6px 16px rgba(15,23,42,.1)}" +
      ".mp-ad-link img{display:block;width:100%;max-width:728px;height:auto}" +
      "@media(max-width:680px){.mp-ad-slot{max-width:332px}.mp-ad-link img{max-width:300px}}";
    document.head.appendChild(st);
  }

  function leerZonaGuardada() {
    try {
      var raw = localStorage.getItem("menorprecio.zona");
      return raw ? JSON.parse(raw) : null;
    } catch (e) {
      return null;
    }
  }

  function iniciar() {
    var slot = document.getElementById("mp-ad-slot");
    if (!slot) return;

    inyectarEstilos();
    var anuncios = null;
    var trackingUrl = "";
    var zonaActual = leerZonaGuardada();

    function registrarClic(adId) {
      if (!trackingUrl || !adId) return;
      var u = trackingUrl + "/c?ad=" + encodeURIComponent(adId) + "&site=menorprecio";
      if (navigator.sendBeacon) {
        navigator.sendBeacon(u);
      } else if (window.fetch) {
        fetch(u, { method: "POST", mode: "no-cors", keepalive: true }).catch(function () {});
      }
    }

    function render(zona) {
      if (zona !== undefined) zonaActual = zona;
      if (!anuncios || !anuncios.length) {
        slot.hidden = true;
        slot.innerHTML = "";
        return;
      }

      var pathname = window.location ? window.location.pathname : "/";
      var sel = seleccionarAnuncio(anuncios, zonaActual, pathname);
      if (!sel || !sel.anuncio) {
        slot.hidden = true;
        slot.innerHTML = "";
        return;
      }

      var ad = sel.anuncio;
      var etiqueta = "Publicidad";
      if (sel.nivel === "localidad" && zonaActual && zonaActual.nombre) {
        etiqueta = "Publicidad \u00b7 " + zonaActual.nombre;
      } else if (sel.nivel === "provincia" && sel.iso && NOMBRES_PROVINCIA[sel.iso]) {
        etiqueta = "Publicidad \u00b7 " + NOMBRES_PROVINCIA[sel.iso];
      }

      var desktopSrc = ad.imagen_desktop || "";
      var mobileSrc = ad.imagen_mobile || desktopSrc;
      var href = ad.url || "#";
      var alt = ad.alt || ad.titulo || "Publicidad";

      slot.innerHTML =
        '<aside class="mp-ad-wrap" aria-label="Publicidad">' +
          '<span class="mp-ad-label">' + esc(etiqueta) + "</span>" +
          '<a href="' + esc(href) + '" target="_blank" rel="noopener noreferrer sponsored" class="mp-ad-link">' +
            "<picture>" +
              '<source media="(max-width: 680px)" srcset="' + esc(mobileSrc) + '" width="300" height="250">' +
              '<img src="' + esc(desktopSrc) + '" alt="' + esc(alt) + '" width="728" height="90" loading="lazy" decoding="async">' +
            "</picture>" +
          "</a>" +
        "</aside>";
      var linkEl = slot.querySelector("a.mp-ad-link");
      if (linkEl && ad.id) {
        linkEl.addEventListener("click", function () {
          registrarClic(ad.id);
        });
      }
      slot.hidden = false;
    }

    document.addEventListener("mp:zona", function (ev) {
      render(ev && ev.detail ? ev.detail : null);
    });

    var cacheBust = Math.floor(Date.now() / 60000);
    var liveUrl = "https://publicador-total.pages.dev/live/ads/menorprecio.json?b=" + cacheBust;
    var localFallbackUrl = "/publicidad/anuncios.json?b=" + Math.floor(Date.now() / 300000);

    function applyFeed(data) {
      if (!data) {
        slot.hidden = true;
        slot.innerHTML = "";
        return;
      }
      anuncios = Array.isArray(data.anuncios) ? data.anuncios : [];
      trackingUrl = typeof data.tracking_url === "string"
        ? data.tracking_url.replace(/\/+$/, "")
        : "";
      render();
    }

    fetch(liveUrl)
      .then(function (r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.json();
      })
      .then(applyFeed)
      .catch(function () {
        fetch(localFallbackUrl)
          .then(function (r) { return r.ok ? r.json() : null; })
          .then(applyFeed)
          .catch(function () {
            slot.hidden = true;
            slot.innerHTML = "";
          });
      });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", iniciar);
  } else {
    iniciar();
  }
})();
