// Almacén persistente en localStorage para la lista de compra de Menor Precio.
(function () {
  "use strict";

  const CLAVE = "menorprecio.lista";
  const CLAVE_PROBE = "menorprecio.__probe";
  const MAX_ITEMS = 80;

  function probeStorage() {
    try {
      localStorage.setItem(CLAVE_PROBE, "1");
      localStorage.removeItem(CLAVE_PROBE);
      return true;
    } catch (e) {
      return false;
    }
  }

  let storageDisponible = probeStorage();
  let memoriaItems = [];

  function clonarItems(items) {
    return items.map((it) => ({ ...it }));
  }

  function normalizarQty(q) {
    const n = parseInt(q, 10);
    if (!Number.isFinite(n) || n < 1) return 1;
    return Math.min(99, n);
  }

  function sanitizarItem(raw) {
    if (!raw || typeof raw !== "object") return null;
    const ean = String(raw.ean || "").trim();
    if (!/^[A-Za-z0-9_-]{4,64}$/.test(ean)) return null;
    const nombre = String(raw.nombre || "").trim().slice(0, 140);
    if (!nombre) return null;
    const presentacion = String(raw.presentacion || "").trim().slice(0, 60);
    const precioNum = Number(raw.precioRef);
    return {
      ean,
      nombre,
      presentacion,
      qty: normalizarQty(raw.qty),
      checked: Boolean(raw.checked),
      precioRef: Number.isFinite(precioNum) && precioNum > 0 ? Math.round(precioNum) : 0,
    };
  }

  function leer() {
    if (!storageDisponible) {
      return clonarItems(memoriaItems);
    }
    try {
      const raw = JSON.parse(localStorage.getItem(CLAVE) || "[]");
      if (!Array.isArray(raw)) {
        memoriaItems = [];
        return [];
      }
      const vistos = new Set();
      const salida = [];
      for (const it of raw) {
        const clean = sanitizarItem(it);
        if (!clean || vistos.has(clean.ean)) continue;
        vistos.add(clean.ean);
        salida.push(clean);
        if (salida.length >= MAX_ITEMS) break;
      }
      memoriaItems = clonarItems(salida);
      return salida;
    } catch (e) {
      storageDisponible = false;
      return clonarItems(memoriaItems);
    }
  }

  function guardar(items) {
    memoriaItems = clonarItems(items);
    if (storageDisponible) {
      try {
        localStorage.setItem(CLAVE, JSON.stringify(items));
      } catch (e) {
        storageDisponible = false;
      }
    }
    document.dispatchEvent(new CustomEvent("mp:lista", {
      detail: { items, count: items.length },
    }));
    syncUI(items);
  }

  function syncUI(itemsArg) {
    const items = Array.isArray(itemsArg) ? itemsArg : leer();
    const mapa = new Set(items.map((it) => it.ean));
    const count = items.length;

    document.querySelectorAll("[data-lista-contador]").forEach((el) => {
      el.textContent = count > 0 ? String(count) : "";
      el.hidden = count === 0;
    });

    document.querySelectorAll("[data-lista-estado]").forEach((el) => {
      if (count === 0) {
        el.textContent = "Armá tu changuito";
      } else if (count === 1) {
        el.textContent = "1 producto guardado";
      } else {
        el.textContent = `${count} productos guardados`;
      }
    });

    document.querySelectorAll("[data-lista-toggle][data-ean]").forEach((btn) => {
      const ean = btn.dataset.ean || "";
      const enLista = mapa.has(ean);
      btn.classList.toggle("en-lista", enLista);
      btn.setAttribute("aria-pressed", enLista ? "true" : "false");
      if (btn.classList.contains("btn-agregar-lista")) {
        btn.textContent = enLista ? "✓ En tu lista" : "+ Agregar a mi lista";
      } else {
        btn.textContent = enLista ? "✓ En lista" : "+ Lista";
      }
    });
  }

  const API = {
    getAll() {
      return leer();
    },
    count() {
      return leer().length;
    },
    totalUnits() {
      return leer().reduce((acc, it) => acc + normalizarQty(it.qty), 0);
    },
    has(ean) {
      const key = String(ean || "").trim();
      return leer().some((it) => it.ean === key);
    },
    add(item) {
      const clean = sanitizarItem(item);
      if (!clean) return leer();
      const items = leer();
      const idx = items.findIndex((it) => it.ean === clean.ean);
      if (idx >= 0) {
        items[idx] = {
          ...items[idx],
          qty: normalizarQty(items[idx].qty + clean.qty),
          nombre: clean.nombre || items[idx].nombre,
          presentacion: clean.presentacion || items[idx].presentacion,
          precioRef: clean.precioRef || items[idx].precioRef,
        };
      } else {
        if (items.length >= MAX_ITEMS) return items;
        items.push(clean);
      }
      guardar(items);
      return items;
    },
    toggle(item) {
      const ean = item && String(item.ean || "").trim();
      if (!ean) return false;
      const items = leer();
      const idx = items.findIndex((it) => it.ean === ean);
      if (idx >= 0) {
        items.splice(idx, 1);
        guardar(items);
        return false;
      }
      const clean = sanitizarItem(item);
      if (!clean || items.length >= MAX_ITEMS) return false;
      items.push(clean);
      guardar(items);
      return true;
    },
    remove(ean) {
      const key = String(ean || "").trim();
      const items = leer().filter((it) => it.ean !== key);
      guardar(items);
      return items;
    },
    setQty(ean, qty) {
      const key = String(ean || "").trim();
      const items = leer();
      const idx = items.findIndex((it) => it.ean === key);
      if (idx < 0) return items;
      items[idx].qty = normalizarQty(qty);
      guardar(items);
      return items;
    },
    toggleCheck(ean) {
      const key = String(ean || "").trim();
      const items = leer();
      const idx = items.findIndex((it) => it.ean === key);
      if (idx < 0) return items;
      items[idx].checked = !items[idx].checked;
      guardar(items);
      return items;
    },
    mergeItems(nuevos) {
      const items = leer();
      const porEan = new Map(items.map((it, idx) => [it.ean, idx]));
      for (const raw of (nuevos || [])) {
        const clean = sanitizarItem(raw);
        if (!clean) continue;
        const idx = porEan.get(clean.ean);
        if (idx !== undefined) {
          items[idx].qty = normalizarQty(items[idx].qty + clean.qty);
        } else if (items.length < MAX_ITEMS) {
          porEan.set(clean.ean, items.length);
          items.push(clean);
        }
      }
      guardar(items);
      return items;
    },
    replaceAll(nuevos) {
      const vistos = new Set();
      const items = [];
      for (const raw of (nuevos || [])) {
        const clean = sanitizarItem(raw);
        if (!clean || vistos.has(clean.ean)) continue;
        vistos.add(clean.ean);
        items.push(clean);
        if (items.length >= MAX_ITEMS) break;
      }
      guardar(items);
      return items;
    },
    clear() {
      guardar([]);
      return [];
    },
    storageOk() {
      return storageDisponible;
    },
    syncUI() {
      syncUI();
    },
  };

  window.MPLista = API;

  document.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-lista-toggle][data-ean]");
    if (!btn) return;
    e.preventDefault();
    API.toggle({
      ean: btn.dataset.ean,
      nombre: btn.dataset.nombre,
      presentacion: btn.dataset.presentacion || "",
      qty: 1,
      checked: false,
      precioRef: Number(btn.dataset.precio) || 0,
    });
  });

  window.addEventListener("storage", (e) => {
    if (e.key === CLAVE) {
      const items = leer();
      document.dispatchEvent(new CustomEvent("mp:lista", {
        detail: { items, count: items.length },
      }));
      syncUI(items);
    }
  });

  function resyncLista() {
    const items = leer();
    syncUI(items);
    document.dispatchEvent(new CustomEvent("mp:lista", {
      detail: { items, count: items.length },
    }));
  }

  window.addEventListener("pageshow", resyncLista);

  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") resyncLista();
  });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => syncUI());
  } else {
    syncUI();
  }
})();
