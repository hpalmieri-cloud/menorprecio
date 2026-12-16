// Buscador de productos sobre índices por letra.
// Los resultados se muestran como una tabla independiente debajo del buscador,
// ordenada de menor a mayor precio. Con una localidad elegida, cada fila trae
// el proveedor y la dirección del local más barato de esa zona.
(function () {
  "use strict";

  const input = document.getElementById("q");
  const form = document.getElementById("form-buscador") || (input && input.closest("form"));
  const cuerpo = document.getElementById("resultados");
  const seccion = document.getElementById("resultados-seccion");
  const titulo = document.getElementById("resultados-titulo");
  const nota = document.getElementById("resultados-nota");
  const tabla = document.getElementById("resultados-tabla");
  const masWrap = document.getElementById("resultados-mas-wrap");
  const masBtn = document.getElementById("resultados-mas");
  const vacio = document.getElementById("resultados-vacio");
  const empresas = document.getElementById("resultados-empresas");
  const empresasTitulo = document.getElementById("resultados-empresas-titulo");
  const empresasLista = document.getElementById("resultados-empresas-lista");
  if (!input || !cuerpo || !seccion) return;

  const CLAVE = "menorprecio.zona";
  const MAX = 20;
  const PASO = 30;

  // El índice y los precios se regeneran con cada volcado; el sufijo evita la
  // copia vieja que deja el CDN con cache inmutable.
  const meta = document.querySelector('meta[name="mp-version"]');
  const sufijo = meta && meta.content ? `?v=${encodeURIComponent(meta.content)}` : "";

  const cache = new Map();
  let turno = 0;
  let zona = null;
  let local = null;
  let cargandoLocal = null;
  let todoElPais = false;
  let ultimoEstado = null;

  const LETRAS = "abcdefghijklmnopqrstuvwxyz_".split("");

  const norm = (s) => (s || "")
    .normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

  const pesos = (n) => "$" + Math.round(n).toLocaleString("es-AR");

  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]
  ));

  function leerZona() {
    try {
      return JSON.parse(localStorage.getItem(CLAVE) || "null");
    } catch (e) {
      return null;
    }
  }

  async function cargarLetra(inicial) {
    if (cache.has(inicial)) return cache.get(inicial);
    try {
      const r = await fetch(`/datos/indice/${inicial}.json${sufijo}`);
      if (!r.ok) return [];
      const datos = await r.json();
      cache.set(inicial, datos);
      return datos;
    } catch (e) {
      return [];
    }
  }

  // Todos los índices juntos pesan poco (~200 KB) y quedan en memoria.
  async function cargarTodo() {
    await Promise.all(LETRAS.map(cargarLetra));
    return LETRAS.reduce((acc, l) => acc.concat(cache.get(l) || []), []);
  }

  // Precio de cada producto en la localidad elegida:
  // ean -> [precio, cadena, dirección del local más barato].
  function cargarLocal(z) {
    if (!z || !z.id) return Promise.resolve(null);
    if (local && local.id === z.id) return Promise.resolve(local.mapa);
    if (cargandoLocal && cargandoLocal.id === z.id) return cargandoLocal.p;

    const p = fetch(`/datos/localidad/${encodeURIComponent(z.id)}.json${sufijo}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (!d) return null;
        const cadenas = d.c || [];
        const mapa = new Map();
        const t = d.t || [];
        for (let i = 0; i + 3 < t.length; i += 4) {
          mapa.set(t[i], [t[i + 1], cadenas[t[i + 2]] || "", t[i + 3] || ""]);
        }
        local = { id: z.id, mapa };
        return mapa;
      })
      .catch(() => null)
      .then((mapa) => {
        cargandoLocal = null;
        return mapa;
      });

    cargandoLocal = { id: z.id, p };
    return p;
  }

  function ocultar() {
    seccion.hidden = true;
    cuerpo.innerHTML = "";
    tabla.hidden = true;
    if (masWrap) masWrap.hidden = true;
    ultimoEstado = null;
    vacio.hidden = true;
    vacio.innerHTML = "";
    empresas.hidden = true;
    empresasLista.innerHTML = "";
  }

  const SINONIMOS = {
    televisor: ["televisor", "smart tv", "led tv", "tv"],
    televisores: ["televisor", "smart tv", "led tv", "tv"],
    tele: ["tv", "smart tv", "led tv"],
    tvs: ["tv", "smart tv", "led tv"],
    heladeras: ["heladera"],
    lavarropa: ["lavarropas"],
    microonda: ["microondas"],
    celulares: ["celular"],
    // Cortes de carne fresca y sinónimos usuales
    bifes: ["bife"],
    anchos: ["ancho"],
    angostos: ["angosto"],
    molida: ["picada", "molida"],
    picadas: ["picada"],
    asados: ["asado"],
    costilla: ["asado", "costillar", "costillitas"],
    costillas: ["asado", "costillar", "costillitas"],
    costillita: ["costillitas", "asado"],
    tira: ["asado", "tira"],
    rosbif: ["roast beef", "rosbif"],
    roast: ["roast beef", "rosbif"],
    picanha: ["tapa de cuadril", "picana"],
    picana: ["tapa de cuadril", "picana"],
    chingolo: ["palomita", "chingolo"],
    palomitas: ["palomita"],
    supremas: ["suprema", "pechuga"],
    pechugas: ["pechuga", "suprema"],
    pechuga: ["pechuga", "suprema"],
    suprema: ["suprema", "pechuga"],
    muslos: ["muslo"],
    patas: ["pata"],
    vacuna: ["vacuno"],
    vaca: ["vacuno"],
    carnes: ["carne"],
    carniceria: ["carne fresca"],
  };

  const RE_ACCESORIO_DERIVADO = /\b(sabor|sab\.|para carne|p\/carne|para pollo|p\/pollo|caldo|aderezo|saborizador|sazonador|cuchillo|tabla|bandeja|funda|bolsa|papel|repuesto|snack|snacks|tasty bites|dentastix|whiskas|pedigree)\b/;
  const CATS_SECUNDARIAS = new Set(["mascotas", "bazar", "textil", "limpieza", "higiene", "construccion"]);
  const TERMINOS_SECUNDARIOS = new Set([
    "perro", "perros", "gato", "gatos", "mascota", "mascotas", "whiskas", "pedigree",
    "cuchillo", "cuchillos", "tabla", "bandeja", "bolsa", "bolsas", "funda", "papel",
    "caldo", "caldos", "aderezo", "saborizador", "sazonador", "condimento", "repuesto",
    "jabon", "detergente", "lavandina", "shampoo", "desodorante", "crema", "tupper", "olla", "sarten"
  ]);

  const metaCache = new WeakMap();

  function normalizarMedida(valorNum, unidadRaw) {
    if (!Number.isFinite(valorNum) || valorNum <= 0) return null;
    const u = (unidadRaw || "").toLowerCase();
    let tipo = null;
    let factor = 1;
    if (/^(kgms?|kgs?|kilos?|k)$/.test(u)) {
      tipo = "peso";
      factor = 1000;
    } else if (/^(grms?|grs?|gramos?|gr|g)$/.test(u)) {
      tipo = "peso";
      factor = 1;
    } else if (/^(ltrs?|lts?|litros?|lt|l)$/.test(u)) {
      tipo = "vol";
      factor = 1000;
    } else if (u === "ml" || u === "cc") {
      tipo = "vol";
      factor = 1;
    }
    if (!tipo) return null;
    const valor = Math.round(valorNum * factor * 100) / 100;
    return { tipo, valor };
  }

  function extraerMedidasProducto(texto) {
    const limpio = (texto || "").replace(/(\d),(\d)/g, "$1.$2");
    const medidas = [];
    const vistas = new Set();
    const agregar = (m) => {
      if (!m) return;
      const clave = `${m.tipo}:${m.valor}`;
      if (!vistas.has(clave)) {
        vistas.add(clave);
        medidas.push(m);
      }
    };

    const re = /(\d+(?:\.\d+)?)[\s-]*(kgms?|kgs?|kilos?|grms?|grs?|gramos?|gr|kg|ml|cc|ltrs?|lts?|litros?|lt|g|l)(?![a-z0-9])/g;
    let match;
    while ((match = re.exec(limpio)) !== null) {
      agregar(normalizarMedida(parseFloat(match[1]), match[2]));
    }
    if (/\bx\s*kg\b/.test(limpio)) {
      agregar({ tipo: "peso", valor: 1000 });
    }
    return medidas;
  }

  function obtenerMeta(item) {
    let meta = metaCache.get(item);
    if (meta) return meta;
    const nom = norm(item[1]);
    const mrc = norm(item[2]);
    const pres = norm(item[5]);
    const ean = item[0];
    meta = {
      nom,
      textoCompleto: `${nom} ${mrc} ${pres} ${ean}`,
      medidas: extraerMedidasProducto(`${pres} ${nom}`),
    };
    metaCache.set(item, meta);
    return meta;
  }

  function parsearConsulta(q) {
    let resto = (q || "").replace(/(\d),(\d)/g, "$1.$2");
    const medidasReq = [];

    // 1. Fracciones mixtas: "1 1/2 kg", "1 1/2 l"
    resto = resto.replace(
      /(^|[\s,(])(?:(?:de|por)\s+|x\s*)?(\d+)\s+1\/2[\s-]*(kgms?|kgs?|kilos?|k|ltrs?|lts?|litros?|lt|l)(?=$|[\s.,;)\/-])/g,
      (_, sep, ent, uni) => {
        const m = normalizarMedida(parseInt(ent, 10) + 0.5, uni);
        if (m) medidasReq.push(m);
        return sep || " ";
      }
    );

    // 2. Fracciones simples: "1/2 kg", "1/4 kg", "3/4 l"
    resto = resto.replace(
      /(^|[\s,(])(?:(?:de|por)\s+|x\s*)?(1\/2|1\/4|3\/4)[\s-]*(kgms?|kgs?|kilos?|k|ltrs?|lts?|litros?|lt|l)(?=$|[\s.,;)\/-])/g,
      (_, sep, frac, uni) => {
        const num = frac === "1/2" ? 0.5 : frac === "1/4" ? 0.25 : 0.75;
        const m = normalizarMedida(num, uni);
        if (m) medidasReq.push(m);
        return sep || " ";
      }
    );

    // 3. Expresiones verbales: "un kilo", "medio kilo", "un cuarto de kilo", "medio litro"
    resto = resto.replace(
      /(^|[\s,(])(?:(?:de|por)\s+|x\s*)?(?:(un|una)\s+)?(cuarto|medio|media|un|una)\s+(?:de\s+)?(kgms?|kgs?|kilos?|ltrs?|lts?|litros?|lt|l)(?=$|[\s.,;)\/-])/g,
      (_, sep, _art, cant, uni) => {
        const num = cant === "cuarto" ? 0.25 : (cant === "medio" || cant === "media") ? 0.5 : 1;
        const m = normalizarMedida(num, uni);
        if (m) medidasReq.push(m);
        return sep || " ";
      }
    );

    // 4. Expresiones numéricas: "1k", "1 kg", "1000 gr", "500g", "1.5 l", "1000 ml", "1000 cc"
    resto = resto.replace(
      /(^|[\s,(])(?:(?:de|por)\s+|x\s*)?(\d+(?:\.\d+)?)[\s-]*(kgms?|kgs?|kilos?|k|grms?|grs?|gramos?|gr|g|ltrs?|lts?|litros?|lt|l|ml|cc)(?=$|[\s.,;)\/-])/g,
      (_, sep, numStr, uni) => {
        const m = normalizarMedida(parseFloat(numStr), uni);
        if (m) {
          if (uni === "k") m.fallbackToken = `${numStr}k`;
          medidasReq.push(m);
        }
        return sep || " ";
      }
    );

    const textTokens = resto
      .replace(/[.,;()]+/g, " ")
      .trim()
      .split(/\s+/)
      .filter((t) => /[a-z0-9]/.test(t));

    return { textTokens, medidasReq };
  }

  function coincideMedida(medidasProd, req, textoCompleto) {
    const tol = Math.max(1, req.valor * 0.005);
    if (medidasProd.some((m) => m.tipo === req.tipo && Math.abs(m.valor - req.valor) <= tol)) {
      return true;
    }
    if (req.fallbackToken) {
      const escaped = req.fallbackToken.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      return new RegExp(`\\b${escaped}\\b`).test(textoCompleto);
    }
    return false;
  }

  function procesarHits(seleccion, mapa) {
    const hits = [];
    let fuera = 0;
    for (const { item, tier = 0 } of seleccion) {
      if (mapa) {
        const enZona = mapa.get(item[0]);
        if (!enZona) {
          fuera += 1;
          continue;
        }
        hits.push({
          item,
          tier,
          precio: enZona[0],
          cadena: enZona[1],
          direccion: enZona[2],
          local: true,
        });
      } else {
        hits.push({
          item,
          tier,
          precio: item[3],
          cadena: item[6] || "",
          direccion: "",
          local: false,
        });
      }
    }
    // Si hay coincidencias directas (tier 0 o 1), excluimos accesorios/mascotas/condimentos (tier 2)
    // para que productos mucho más baratos de otro rubro no desplacen lo que busca el usuario.
    const tienePrimarios = hits.some((h) => h.tier <= 1);
    const filtrados = tienePrimarios ? hits.filter((h) => h.tier <= 1) : hits;

    filtrados.sort((a, b) =>
      (a.tier - b.tier) ||
      (a.precio || Infinity) - (b.precio || Infinity) ||
      a.item[1].localeCompare(b.item[1], "es")
    );
    const empresas = Array.from(
      new Set(filtrados.map((h) => h.cadena).filter(Boolean))
    ).sort((a, b) => a.localeCompare(b, "es"));
    return { hits: filtrados, empresas, fuera };
  }

  function filtrar(indices, q, mapa) {
    const rawQ = q.trim();
    if (!rawQ) return { hits: [], empresas: [], fuera: 0 };

    // Si es un código numérico (escaneado o tipeado)
    if (/^\d{6,14}$/.test(rawQ)) {
      const qSinCero = rawQ.replace(/^0+/, "");
      const candidatosNum = [];
      for (const item of indices) {
        const eanItem = item[0];
        const eanSinCero = eanItem.replace(/^0+/, "");
        if (eanItem === rawQ || eanSinCero === qSinCero || eanItem.includes(rawQ)) {
          candidatosNum.push({ item, esPrefijo: true, tier: 0 });
        }
      }
      if (candidatosNum.length > 0) {
        return procesarHits(candidatosNum, mapa);
      }
    }

    const { textTokens, medidasReq } = parsearConsulta(rawQ);
    if (!textTokens.length && !medidasReq.length) {
      return { hits: [], empresas: [], fuera: 0 };
    }

    // Expandir tokens con sinónimos (ej: "televisor" busca "smart tv", "led tv", "tv", "televisor")
    const tokensGrupos = textTokens.map((t) => {
      const syns = SINONIMOS[t] || [t];
      return syns.map(norm);
    });

    const primerGrupo = tokensGrupos[0] || null;
    const textoSinMedida = textTokens.join(" ");
    const buscaSecundario = textTokens.some((t) => TERMINOS_SECUNDARIOS.has(t));

    // 1. Encontrar todos los productos que contienen las palabras y medidas buscadas
    const candidatos = [];
    for (const item of indices) {
      const meta = obtenerMeta(item);
      const cat = item[4] || "";

      // Cada token de texto (o alguno de sus sinónimos) debe figurar en el producto
      const coincideTexto = tokensGrupos.every((grupo) =>
        grupo.some((syn) => meta.textoCompleto.includes(syn))
      );
      if (!coincideTexto) continue;

      // Cada medida solicitada (peso/volumen) debe coincidir por equivalencia
      const coincideMedidas = medidasReq.every((req) =>
        coincideMedida(meta.medidas, req, meta.textoCompleto)
      );
      if (!coincideMedidas) continue;

      // Es prefijo si el nombre comienza con el término principal/sinónimo
      const esPrefijo = Boolean(
        primerGrupo && (
          meta.nom.startsWith(textoSinMedida) ||
          primerGrupo.some((syn) =>
            meta.nom.startsWith(syn + " ") || meta.nom.startsWith(syn) || meta.nom === syn
          )
        )
      );

      const esDerivado = !buscaSecundario && (RE_ACCESORIO_DERIVADO.test(meta.nom) || (CATS_SECUNDARIAS.has(cat) && !esPrefijo));
      let tier = 1;
      if (esDerivado) {
        tier = 2;
      } else if (esPrefijo || cat === "carne_fresca") {
        tier = 0;
      }

      candidatos.push({ item, esPrefijo, tier });
    }

    // 2. Si hay coincidencias donde el nombre del producto empieza con el término buscado
    // (ej: "leche", "arroz", "aceite", "yerba playadito", "dulce de leche", "heladera", "televisor"), filtramos estrictamente
    // para excluir productos derivados que solo contienen la palabra en el medio (alfajores, flanes, aderezos, etc.).
    // Los cortes de carne fresca coincidentes se preservan siempre para que aparezcan todos los cortes relacionados.
    const prefijos = candidatos.filter((c) => c.tier === 0);
    const hayCortePrefijo = candidatos.some((c) => c.esPrefijo && c.item[4] === "carne_fresca");
    const usarEstricto =
      prefijos.length >= 3 ||
      hayCortePrefijo ||
      (prefijos.length > 0 && prefijos.length === candidatos.length);

    const seleccion = usarEstricto ? prefijos : candidatos;
    return procesarHits(seleccion, mapa);
  }

  function pintarVacio(texto, ctx) {
    titulo.textContent = ctx.conZona
      ? `Precios en ${zona.nombre}`
      : `Resultados para “${texto}”`;
    nota.textContent = "";
    tabla.hidden = true;
    if (masWrap) masWrap.hidden = true;
    ultimoEstado = null;
    empresas.hidden = true;
    empresasLista.innerHTML = "";

    let aviso = `Sin resultados para “${esc(texto)}”.`;
    if (ctx.conZona && ctx.fuera) {
      aviso = `No encontramos “${esc(texto)}” en ${esc(zona.nombre)}.`;
    } else if (ctx.conZona) {
      aviso = `“${esc(texto)}” no figura en el relevamiento de ${esc(zona.nombre)}.`;
    }
    const boton = ctx.conZona
      ? '<p><button type="button" class="zona-boton" id="r-pais">Ver precios en todo el país</button></p>'
      : "";
    vacio.innerHTML = `<p>${aviso}</p>${boton}`;
    vacio.hidden = false;
    seccion.hidden = false;

    const b = document.getElementById("r-pais");
    if (b) {
      b.addEventListener("click", () => {
        todoElPais = true;
        buscar();
      });
    }
  }

  function renderFila(h) {
    const ean = h.item[0];
    const nombre = h.item[1];
    const presentacion = h.item[5] || "";
    const precio = h.precio
      ? (h.local ? pesos(h.precio) : `desde ${pesos(h.precio)}`)
      : "—";
    const url = `/precios/producto/${encodeURIComponent(ean)}/`;
    const subDetalles = [presentacion, h.cadena, h.direccion].filter(Boolean).map(esc).join(" · ");
    const precioRef = h.precio ? Math.round(h.precio) : 0;
    return `<tr>
      <td class="col-prod">
        <a class="prod-nombre" href="${url}">${esc(nombre)}</a>
        ${subDetalles ? `<span class="prod-sub-movil">${subDetalles}</span>` : ""}
      </td>
      <td class="col-pres">${esc(presentacion || "—")}</td>
      <td class="col-cadena">${esc(h.cadena || "—")}</td>
      <td class="col-dir">${esc(h.direccion || "—")}</td>
      <td class="num col-precio">
        <div class="celda-precio-lista">
          <a class="precio-lista" href="${url}">${precio}</a>
          <button type="button" class="btn-lista-mini"
                  data-lista-toggle
                  data-ean="${esc(ean)}"
                  data-nombre="${esc(nombre)}"
                  data-presentacion="${esc(presentacion)}"
                  data-precio="${precioRef}"
                  title="Agregar o quitar de tu lista de compra">+ Lista</button>
        </div>
      </td>
    </tr>`;
  }

  function actualizarVistaResultados() {
    if (!ultimoEstado) return;
    const { texto, hits, ctx, mostrados } = ultimoEstado;
    const displayTexto = (/^\d{6,14}$/.test(texto) && hits.length === 1) ? hits[0].item[1] : texto;
    titulo.textContent = ctx.conZona
      ? `“${displayTexto}” en ${zona.nombre}`
      : `“${displayTexto}” en todo el país`;

    const total = hits.length;
    const prefijoConteo = total > mostrados
      ? `Mostrando ${mostrados} de ${total} resultados.`
      : `${total} ${total === 1 ? "resultado" : "resultados"}.`;
    nota.textContent = ctx.conZona
      ? `${prefijoConteo} Proveedor y dirección del local más barato de tu zona. Ordenado de menor a mayor precio.`
      : `${prefijoConteo} Proveedor del precio mínimo nacional. Elegí tu localidad para ver también la dirección. Ordenado de menor a mayor precio.`;

    cuerpo.innerHTML = hits.slice(0, mostrados).map(renderFila).join("");
    if (window.MPLista) window.MPLista.syncUI();

    tabla.hidden = false;
    vacio.hidden = true;
    vacio.innerHTML = "";

    if (masWrap && masBtn) {
      const restantes = total - mostrados;
      if (restantes > 0) {
        masBtn.textContent = `Ver más resultados (quedan ${restantes})`;
        masWrap.hidden = false;
      } else {
        masWrap.hidden = true;
      }
    }

    // Desplegable con las empresas de la búsqueda: solo el nombre, y la
    // cantidad en la cabecera.
    const lista = ctx.empresas || [];
    if (lista.length) {
      empresasTitulo.textContent = `Empresas incluidas (${lista.length})`;
      empresasLista.innerHTML = lista.map((n) => `<li>${esc(n)}</li>`).join("");
      empresas.hidden = false;
    } else {
      empresas.hidden = true;
      empresasLista.innerHTML = "";
    }

    seccion.hidden = false;
  }

  function pintar(texto, hits, ctx) {
    if (!hits.length) {
      pintarVacio(texto, ctx);
      return;
    }
    ultimoEstado = {
      texto,
      hits,
      ctx,
      mostrados: Math.min(MAX, hits.length),
    };
    actualizarVistaResultados();
  }

  if (masBtn) {
    masBtn.addEventListener("click", () => {
      if (!ultimoEstado) return;
      ultimoEstado.mostrados = Math.min(ultimoEstado.hits.length, ultimoEstado.mostrados + PASO);
      actualizarVistaResultados();
    });
  }

  async function buscar(opciones = {}) {
    const { desplazar = false } = opciones;
    const texto = input.value.trim();
    const q = norm(texto);
    if (q.length < 2) {
      ocultar();
      return;
    }

    const mio = ++turno;
    const conZona = Boolean(zona && !todoElPais);

    const indices = await cargarTodo();
    const mapa = conZona ? await cargarLocal(zona) : null;
    if (mio !== turno) return; // llegó una búsqueda más nueva

    const r = filtrar(indices, q, mapa);
    // Si la zona guardada ya no existe, se muestran los precios del país.
    pintar(texto, r.hits, {
      conZona: Boolean(conZona && mapa),
      fuera: r.fuera,
      empresas: r.empresas,
    });

    if (desplazar && !seccion.hidden) {
      requestAnimationFrame(() => {
        seccion.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    }
  }

  function ejecutarBusquedaManual() {
    todoElPais = false;
    if (input.value.trim().length < 2) {
      ocultar();
      return;
    }
    if (window.matchMedia && window.matchMedia("(pointer: coarse)").matches) {
      input.blur();
    }
    buscar({ desplazar: true });
  }

  // Precargar índices en silencio al enfocar para que el Enter responda al instante.
  input.addEventListener("focus", () => {
    cargarTodo();
  }, { once: true });

  // No buscar mientras se tipea: esperar Enter o el botón Buscar; solo limpiar si se vacía.
  input.addEventListener("input", () => {
    if (!input.value.trim()) {
      ocultar();
    }
  });

  if (form) {
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      ejecutarBusquedaManual();
    });
  } else {
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        ejecutarBusquedaManual();
      }
    });
  }

  // La zona se elige en la cabecera: si ya hay resultados visibles, se actualizan.
  document.addEventListener("mp:zona", (e) => {
    zona = e.detail || leerZona();
    local = null;
    cargandoLocal = null;
    todoElPais = false;
    if (!seccion.hidden && input.value.trim().length >= 2) {
      buscar({ desplazar: false });
    }
  });

  // ---------- Lector de código de barras con Quagga2 (Cámara) ----------
  const btnEscanear = document.getElementById("btn-escanear");
  const modalEscaner = document.getElementById("modal-escaner");
  const btnCerrarEscaner = document.getElementById("btn-cerrar-escaner");
  const fondoEscaner = document.getElementById("modal-escaner-fondo");
  const escanerMensaje = document.getElementById("escaner-mensaje");
  const escanerManualForm = document.getElementById("escaner-manual-form");
  const escanerManualInput = document.getElementById("escaner-manual-input");
  const escanerManualBtn = document.getElementById("escaner-manual-btn");

  let escaneando = false;
  let ultimoCodigo = null;
  let conteoLecturas = 0;

  function validarChecksumEAN(ean) {
    if (!/^\d{12,14}$/.test(ean)) return false;
    const digits = ean.split("").map(Number);
    const check = digits.pop();
    let sum = 0;
    for (let i = 0; i < digits.length; i++) {
      const d = digits[digits.length - 1 - i];
      sum += d * (i % 2 === 0 ? 3 : 1);
    }
    const calc = (10 - (sum % 10)) % 10;
    return calc === check;
  }

  async function cargarLibreriaEscaner() {
    if (window.Quagga) return true;
    return new Promise((resolve) => {
      const s = document.createElement("script");
      s.src = "/assets/quagga.min.js" + sufijo;
      s.onload = () => resolve(true);
      s.onerror = () => resolve(false);
      document.head.appendChild(s);
    });
  }

  let timerDetectorNativo = null;
  function iniciarDetectorNativo(video) {
    detenerDetectorNativo();
    if (!video || !("BarcodeDetector" in window)) return;
    try {
      const detector = new BarcodeDetector({ formats: ["ean_13", "upc_a"] });
      let procesandoFrame = false;

      timerDetectorNativo = setInterval(async () => {
        if (!escaneando || procesandoFrame || video.readyState < 2) return;
        procesandoFrame = true;
        try {
          const barcodes = await detector.detect(video);
          if (barcodes && barcodes.length > 0) {
            const raw = String(barcodes[0].rawValue || "").replace(/\D/g, "");
            if (raw && raw.length >= 12 && validarChecksumEAN(raw)) {
              detenerDetectorNativo();
              procesarCodigoDetectado(raw);
            }
          }
        } catch (e) {
        } finally {
          procesandoFrame = false;
        }
      }, 100);
    } catch (e) {}
  }

  function detenerDetectorNativo() {
    if (timerDetectorNativo) {
      clearInterval(timerDetectorNativo);
      timerDetectorNativo = null;
    }
  }

  function detenerEscaner() {
    detenerDetectorNativo();
    if (window.Quagga && escaneando) {
      try {
        Quagga.stop();
      } catch (e) {}
    }
    escaneando = false;
    const lector = document.getElementById("escaner-lector");
    if (lector) lector.innerHTML = "";
  }

  function cerrarModalEscaner() {
    procesandoCodigo = false;
    detenerEscaner();
    if (modalEscaner) modalEscaner.hidden = true;
  }

  let procesandoCodigo = false;

  async function procesarCodigoDetectado(codigo) {
    if (procesandoCodigo) return;
    const rawEan = String(codigo || "").replace(/\D/g, "").trim();
    if (!rawEan || rawEan.length < 6) return;

    procesandoCodigo = true;

    // Normalizar a 13 dígitos si es un UPC de 12 dígitos
    const ean = rawEan.length === 12 ? "0" + rawEan : rawEan;

    if (navigator.vibrate) {
      try { navigator.vibrate(120); } catch (e) {}
    }

    // 1. Apagar el escáner y cerrar el modal inmediatamente
    cerrarModalEscaner();

    // 2. Colocar el código en la barra de búsqueda principal
    input.value = ean;

    // 3. Ejecutar la búsqueda con el mismo motor de resultados que el ingreso manual
    todoElPais = false;
    await buscar();

    // 4. Si encontramos el producto, reemplazar el input por el nombre para mayor claridad
    const indices = await cargarTodo();
    const eanSinCero = ean.replace(/^0+/, "");
    const hit = indices.find((it) => it[0] === ean || it[0].replace(/^0+/, "") === eanSinCero);
    if (hit) {
      input.value = hit[1];
    }

    // 5. Desplazar la vista suavemente a la tabla de resultados
    const sec = document.getElementById("resultados-seccion");
    if (sec && !sec.hidden) {
      sec.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  async function abrirEscaner() {
    procesandoCodigo = false;
    if (!modalEscaner) return;
    modalEscaner.hidden = false;
    if (escanerManualInput) escanerManualInput.value = "";
    if (escanerMensaje) {
      escanerMensaje.className = "escaner-mensaje";
      escanerMensaje.textContent = "Iniciando cámara...";
    }

    // Pre-cargar índices en segundo plano mientras enciende la cámara
    cargarTodo();

    const ok = await cargarLibreriaEscaner();
    if (!ok || !window.Quagga) {
      if (escanerMensaje) {
        escanerMensaje.className = "escaner-mensaje error";
        escanerMensaje.textContent = "No se pudo cargar el lector de cámara. Verificá tu conexión.";
      }
      return;
    }

    detenerEscaner();
    ultimoCodigo = null;
    conteoLecturas = 0;

    const lector = document.getElementById("escaner-lector");
    if (!lector) return;
    lector.innerHTML = '<div class="escaner-mira-guia"></div>';

    Quagga.init({
      inputStream: {
        name: "Live",
        type: "LiveStream",
        target: lector,
        constraints: {
          facingMode: "environment",
          width: { ideal: 1280 },
          height: { ideal: 720 },
        },
      },
      locator: {
        patchSize: "large",
        halfSample: false,
      },
      numOfWorkers: 0,
      frequency: 15,
      decoder: {
        readers: [
          "ean_reader",
          "upc_reader",
        ],
      },
      locate: true,
    }, function(err) {
      if (err) {
        console.error("Error Quagga:", err);
        escaneando = false;
        if (escanerMensaje) {
          escanerMensaje.className = "escaner-mensaje error";
          escanerMensaje.textContent = "No se pudo iniciar la cámara. Podés ingresar los números del código abajo.";
        }
        return;
      }
      Quagga.start();
      escaneando = true;
      if (escanerMensaje) {
        escanerMensaje.textContent = "Apuntá la barra roja al código (a unos 15-20 cm)";
      }

      // Detector nativo por hardware (ultra-rápido en Android Chrome)
      const v = lector.querySelector("video");
      if (v) iniciarDetectorNativo(v);
    });

    Quagga.offDetected();
    Quagga.onDetected((result) => {
      if (!result || !result.codeResult || !result.codeResult.code) return;
      const code = String(result.codeResult.code).replace(/\D/g, "");
      if (!code || code.length < 12) return;

      // Descartar lecturas de ruido que no cumplan el checksum EAN oficial
      if (!validarChecksumEAN(code)) {
        return;
      }

      // Si pasa checksum oficial, procesarlo directamente
      procesarCodigoDetectado(code);
    });
  }

  function buscarManual() {
    if (!escanerManualInput) return;
    const val = escanerManualInput.value.trim();
    if (val) {
      procesarCodigoDetectado(val);
    }
  }

  if (btnEscanear) {
    btnEscanear.addEventListener("click", abrirEscaner);
  }
  const btnEscanearPista = document.getElementById("btn-escanear-pista");
  if (btnEscanearPista) {
    btnEscanearPista.addEventListener("click", abrirEscaner);
  }
  if (btnCerrarEscaner) {
    btnCerrarEscaner.addEventListener("click", cerrarModalEscaner);
  }
  if (fondoEscaner) {
    fondoEscaner.addEventListener("click", cerrarModalEscaner);
  }
  if (escanerManualBtn) {
    escanerManualBtn.addEventListener("click", buscarManual);
  }
  if (escanerManualForm) {
    escanerManualForm.addEventListener("submit", (e) => {
      e.preventDefault();
      buscarManual();
    });
  }

  zona = leerZona();
})();
