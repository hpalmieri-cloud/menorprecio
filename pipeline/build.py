"""Genera el sitio estático a partir de los parquet normalizados."""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import time
import unicodedata
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote, quote_plus

import duckdb
from jinja2 import Environment, FileSystemLoader, select_autoescape

from config import (
    ADSENSE_CLIENT,
    DATA,
    DIST,
    ESTACIONES_SERVICIO,
    FICHAS_MVP,
    PRECIOS_CORTES_PARQUET,
    PRECIOS_PARQUET,
    PRODUCTOS_PARQUET,
    SITE,
)
from descuentos import generar_descuentos
from estadisticas import generar_estadisticas
from guias import GUIAS, TEXTOS_CATEGORIA
from ofertas import TIENDAS_ELECTRO, generar_ofertas
from ubicaciones import (
    PROVINCIAS,
    clave_localidad,
    iso_provincia,
    nombre_localidad,
    slug,
    slug_provincia,
    zona_localidad,
)

BASE_URL = "https://menorprecio.com.ar"
OFERTAS_POR_FICHA = 20
PRODUCTOS_POR_CATEGORIA = 100

NOMBRES_CATEGORIA = {
    "lacteos": "Lácteos",
    "bebidas": "Bebidas",
    "almacen": "Almacén",
    "carne_fresca": "Carne fresca (cortes)",
    "carnes": "Carnes envasadas y pescados",
    "frutas_verduras": "Frutas y verduras",
    "panificados": "Panificados",
    "congelados": "Congelados",
    "limpieza": "Limpieza",
    "higiene": "Higiene y perfumería",
    "bebes": "Bebés",
    "mascotas": "Mascotas",
    "textil": "Textil y hogar",
    "bazar": "Bazar y deco",
    "electro": "Electrodomésticos",
    "construccion": "Construcción",
    "otros": "Otros",
}

SEO_CATEGORIA = {
    "carne_fresca": {
        "titulo": "Precio del kilo de carne hoy en Argentina — Menor Precio",
        "descripcion": (
            "Precios actualizados hoy de carne fresca por kilo en Argentina: {n} cortes de vaca, "
            "cerdo y pollo comparados por cadena y sucursal."
        ),
        "h1": "Precios de carne fresca por kilo (cortes)",
        "cruce": {
            "texto": "¿Buscás hamburguesas, milanesas listas, fiambres o pescados envasados?",
            "enlace_texto": "Ver carnes envasadas y pescados",
            "url": "/precios/carnes/",
        },
    },
    "carnes": {
        "titulo": "Carnes envasadas, fiambres y pescados — Menor Precio",
        "descripcion": (
            "Precios actualizados de hamburguesas, salchichas, fiambres y pescados envasados: "
            "{n} productos comparados por supermercado en Argentina."
        ),
        "h1": "Precios de carnes envasadas, fiambres y pescados",
        "cruce": {
            "texto": "¿Buscás cortes de carnicería por kilo (asado, vacío, nalga, pollo, cerdo)?",
            "enlace_texto": "Ver precios de carne fresca por kilo",
            "url": "/precios/carne_fresca/",
        },
    },
}


# ---------- utilidades de formato ----------

def ars(v: float | None) -> str:
    if v is None:
        return "—"
    return "$" + f"{v:,.0f}".replace(",", ".")


def corto(texto: str, limite: int = 58) -> str:
    texto = re.sub(r"\s+", " ", texto).strip()
    if len(texto) <= limite:
        return texto.title()
    recorte = texto[:limite].rsplit(" ", 1)[0]
    return (recorte + "…").title()


def recortar(texto: str, limite: int) -> str:
    texto = re.sub(r"\s+", " ", texto).strip()
    if len(texto) <= limite:
        return texto
    recorte = texto[:limite - 1].rsplit(" ", 1)[0]
    return (recorte or texto[:limite - 1]) + "…"


def slug_letra(texto: str) -> str:
    base = unicodedata.normalize("NFD", texto)
    base = "".join(c for c in base if unicodedata.category(c) != "Mn").lower()
    m = re.match(r"[a-z]", base)
    return m.group(0) if m else "_"


UNIDADES = {
    "kg": "kg", "kgs": "kg", "kgm": "kg", "kgms": "kg", "kilo": "kg", "kilos": "kg",
    "g": "g", "gr": "g", "grs": "g", "grm": "g", "grms": "g",
    "l": "l", "lt": "l", "lts": "l", "ltr": "l", "ltrs": "l", "litro": "l", "litros": "l",
    "ml": "ml", "cc": "ml",
    "u": "u", "un": "u", "unid": "u", "unidades": "u",
}


def presentacion(nombre: str, ean: str = "") -> str:
    """Saca el tamaño del nombre: «500 GR» -> «500 g», «1,5 LT» -> «1.5 l»."""
    if ean.startswith("corte-"):
        return "1 kg"
    texto = (nombre or "").upper().replace(",", ".")
    medidas = re.findall(
        r"(\d+(?:\.\d+)?)[\s-]*"
        r"(KGMS?|KGS?|KILOS?|GRMS?|GRS?|GR|KG|ML|CC|LTRS?|LTS?|LT|LITROS?|UNIDADES|UNID|UN|U|G|L)\b",
        texto,
    )
    if not medidas:
        if re.search(r"\bX\s*KG\b", texto):
            return "1 kg"
        return ""
    cantidad, unidad = medidas[-1]
    if cantidad.endswith(".0"):
        cantidad = cantidad[:-2]
    return f"{cantidad} {UNIDADES.get(unidad.lower(), unidad.lower())}"


def direccion(texto: str) -> str:
    """Normaliza la dirección del local: sin «0» ni «S/N» y en formato título."""
    limpio = re.sub(r"\s+", " ", (texto or "").strip())
    if not limpio:
        return ""
    return limpio.title()


_SPECS_NO_MODELO = re.compile(
    r"^(?:\d+(?:GB|TB|MB|ML|CC|GR|GRS|KG|LTS?|LT|L|W|HZ|BTU|FG|PULG|CM|MM|MT|MTS|M|U|UN|CU|K|G|V|A)|[2345]G|[248]K|\d+/\d+)$",
    re.IGNORECASE,
)


def consulta_electro(nombre: str, marca: str) -> str:
    """Extrae una búsqueda limpia (marca + modelo o nombre depurado) para tiendas de electro."""
    marca_clean = re.sub(r"\b(ELEC|ARGENTINA|S\.?A\.?|S\.?R\.?L\.?)\b", "", (marca or "").upper()).strip()
    if marca_clean in ("SIN MARCA", "S/D", "GENERICO", "NO APLICA MARCA"):
        marca_clean = ""

    raw = re.sub(r",\s*\d+\s*CU\b.*", "", (nombre or "").upper())
    raw = re.sub(r"[.,]+(?=\s|$)", " ", raw)
    raw = re.sub(r"[\"']", " ", raw)
    raw = re.sub(r"\s+", " ", raw).strip()

    # 1. Si hay un código de modelo alfanumérico (ej. 43PFD6910/77, HDR280F50B, UN50U8000FGCZB),
    # buscar por marca + modelo devuelve coincidencias exactas en Frávega, Naldo y Cetrogar.
    for tok in raw.split():
        base = tok.split("/")[0]
        if (
            len(base) >= 5
            and re.search(r"[A-Z]", base)
            and re.search(r"\d", base)
            and not _SPECS_NO_MODELO.match(base)
        ):
            if marca_clean and marca_clean not in base:
                return f"{marca_clean.title()} {base}"
            return base

    # 2. Si no hay código de modelo claro (ej. celulares Motorola G06 / Samsung Galaxy A17),
    # limpiamos especificaciones ruidosas y tomamos marca + palabras clave.
    palabras = []
    for tok in raw.split():
        if tok in ("LIBRE", "NFC", "FHD", "UHD", "HD", "DIG", "DIGITAL", "CICLICA", "CICLICIA", "X", "DE", "CON", "PARA", "TI"):
            continue
        if _SPECS_NO_MODELO.match(tok):
            continue
        palabras.append(tok)
    if marca_clean and marca_clean not in " ".join(palabras):
        palabras.insert(0, marca_clean)
    return " ".join(palabras[:4]).title()


def enlaces_electro(nombre: str, marca: str) -> dict:
    """Arma consulta limpia y enlaces de búsqueda en Frávega, Naldo y Cetrogar."""
    q = consulta_electro(nombre, marca)
    q_plus = quote_plus(q)
    q_pct = quote(q, safe="")
    tiendas = [
        {
            "nombre": t["nombre"],
            "color": t["color"],
            "url": t["url_busqueda"].format(q_plus=q_plus, q_pct=q_pct),
        }
        for t in TIENDAS_ELECTRO
    ]
    return {"consulta": q, "tiendas": tiendas}


def fecha_larga(d: date) -> str:
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
             "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
    return f"{d.day} de {meses[d.month - 1]} de {d.year}"


def leer_fecha() -> date:
    f = DATA / "fecha.txt"
    if f.exists():
        try:
            return date.fromisoformat(f.read_text().strip())
        except ValueError:
            pass
    return date.today()


# ---------- carga de datos ----------

def cargar(con: duckdb.DuckDBPyConnection):
    fecha = leer_fecha()
    cols = [d[0] for d in con.execute(f"SELECT * FROM '{PRODUCTOS_PARQUET.as_posix()}' LIMIT 0").description]
    productos = [dict(zip(cols, r)) for r in con.execute(
        f"SELECT * FROM '{PRODUCTOS_PARQUET.as_posix()}'"
    ).fetchall()]

    # Regla de cadenas mínimas según categoría:
    # electro, bazar, textil, construcción y carne_fresca se comercializan en menos cadenas
    def min_cadenas(cat: str) -> int:
        if cat in ("electro", "bazar", "textil", "construccion", "carne_fresca"):
            return 2
        return 3

    validos = [
        p for p in productos
        if p["categoria"] != "otros"
        and (p["ean"].startswith("corte-") or not p["ean"].startswith(("0", "2")))
        and (p["n_cadenas"] or 0) >= min_cadenas(p["categoria"])
    ]

    # Agrupar por categoría ordenados por mayor presencia (sucursales)
    por_cat: dict[str, list[dict]] = {}
    for p in validos:
        por_cat.setdefault(p["categoria"], []).append(p)
    for cat in por_cat:
        por_cat[cat].sort(key=lambda p: (-(p["n_sucursales"] or 0), p["precio_min"] or 0))

    # 1. Asegurar que los productos más disponibles de cada categoría
    # (hasta PRODUCTOS_POR_CATEGORIA) tengan ficha generada y estén en el índice
    seleccion_set: set[str] = set()
    seleccion: list[dict] = []
    for cat, items in por_cat.items():
        for p in items[:PRODUCTOS_POR_CATEGORIA]:
            if p["ean"] not in seleccion_set:
                seleccion_set.add(p["ean"])
                seleccion.append(p)

    # 2. Completar hasta FICHAS_MVP de manera equitativa por categoría
    cuota_max = 2500
    restantes = [p for p in validos if p["ean"] not in seleccion_set]
    restantes.sort(key=lambda p: (-(p["n_sucursales"] or 0), p["precio_min"] or 0))

    cuota = {cat: len([p for p in seleccion if p["categoria"] == cat]) for cat in por_cat}
    for p in restantes:
        c = p["categoria"]
        if cuota.get(c, 0) >= cuota_max:
            continue
        cuota[c] = cuota.get(c, 0) + 1
        seleccion_set.add(p["ean"])
        seleccion.append(p)
        if len(seleccion) >= FICHAS_MVP:
            break

    return productos, seleccion, fecha


def cargar_ofertas(con) -> tuple[dict[str, list[dict]], dict[str, int], dict[str, list[dict]]]:
    """Carga las 20 ofertas más baratas, total de sucursales y resumen por cadena desde DuckDB."""
    filas = con.execute(f"""
        SELECT ean, bandera, sucursal, localidad, precio_lista,
               promo1, promo1_leyenda, promo2, promo2_leyenda
        FROM (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY ean ORDER BY precio_lista) as rn
            FROM precios_seleccion
            WHERE precio_lista > 0
        )
        WHERE rn <= {OFERTAS_POR_FICHA}
        ORDER BY ean, precio_lista
    """).fetchall()
    ofertas: dict[str, list[dict]] = {}
    for ean, bandera, sucursal, localidad, precio, promo1, ley1, promo2, ley2 in filas:
        promo = promo1 if promo1 is not None else promo2
        leyenda = ley1 if promo1 is not None else ley2
        ofertas.setdefault(ean, []).append({
            "bandera": (bandera or "—").strip(),
            "sucursal": (sucursal or "—").strip().title(),
            "localidad": (localidad or "—").strip().title(),
            "precio": precio,
            "precio_fmt": ars(precio),
            "promo_fmt": ars(promo) if promo else "",
            "promo_leyenda": leyenda or "",
        })

    conteos = dict(con.execute("""
        SELECT ean, COUNT(*)
        FROM precios_seleccion
        WHERE precio_lista > 0
        GROUP BY ean
    """).fetchall())

    cadenas_filas = con.execute("""
        SELECT ean, bandera, MIN(precio_lista), MAX(precio_lista), COUNT(*)
        FROM precios_seleccion
        WHERE precio_lista > 0
        GROUP BY ean, bandera
        ORDER BY ean, 3
    """).fetchall()
    resumen_cadenas: dict[str, list[dict]] = {}
    for ean, bandera, min_p, max_p, n in cadenas_filas:
        resumen_cadenas.setdefault(ean, []).append({
            "bandera": bandera,
            "min_fmt": ars(min_p),
            "max_fmt": ars(max_p),
            "n": n,
        })

    return ofertas, conteos, resumen_cadenas


def cargar_ubicaciones(con) -> list[dict]:
    """Localidades con coordenadas y cantidad de sucursales, ya normalizadas."""
    filas = con.execute(f"""
        WITH suc AS (
            SELECT DISTINCT provincia, localidad, suc_key, lat, lng
            FROM '{PRECIOS_PARQUET.as_posix()}'
            WHERE localidad IS NOT NULL AND lat IS NOT NULL AND lng IS NOT NULL
        )
        SELECT provincia, localidad, COUNT(*) AS n, AVG(lat), AVG(lng)
        FROM suc GROUP BY 1, 2
    """).fetchall()

    acumulado: dict[tuple[str, str], dict] = {}
    for prov, loc, n, lat, lng in filas:
        zona = zona_localidad(prov, loc)
        if not zona:
            continue
        iso, clave_loc = zona
        clave = (iso, clave_loc)
        actual = acumulado.get(clave)
        if actual is None:
            acumulado[clave] = {
                "iso": iso,
                "nombre": nombre_localidad(loc),
                "n": n,
                "lat": [lat], "lng": [lng],
            }
        else:
            actual["n"] += n
            actual["lat"].append(lat)
            actual["lng"].append(lng)

    localidades = []
    usados: set[str] = set()
    for (iso, _), d in sorted(acumulado.items()):
        base = f"{slug_provincia(iso)}--{slug(d['nombre'])}"
        ident = base
        i = 2
        while ident in usados:
            ident = f"{base}-{i}"
            i += 1
        usados.add(ident)
        localidades.append({
            "nombre": d["nombre"],
            "iso": iso,
            "id": ident,
            "lat": sum(d["lat"]) / len(d["lat"]),
            "lng": sum(d["lng"]) / len(d["lng"]),
            "n": d["n"],
        })

    # Nombres repetidos en distintas provincias: hay que aclarar cuál es.
    conteo: dict[str, int] = {}
    for l in localidades:
        k = clave_localidad(l["nombre"])
        conteo[k] = conteo.get(k, 0) + 1
    for l in localidades:
        l["repetida"] = conteo[clave_localidad(l["nombre"])] > 1
        # Alias de búsqueda: la ciudad de Buenos Aires también se busca como CABA.
        l["alias"] = "CABA Capital Federal" if l["nombre"] == "Ciudad de Buenos Aires" else ""

    localidades.sort(key=lambda l: (PROVINCIAS[l["iso"]], l["nombre"]))
    return localidades


def cargar_zonas(con) -> dict[str, dict[str, list[dict]]]:
    """Precio mínimo por producto, provincia y cadena."""
    filas = con.execute("""
        SELECT ean, provincia, bandera,
               MIN(precio_lista) AS precio,
               arg_min(localidad, precio_lista) AS localidad,
               COUNT(DISTINCT suc_key) AS n
        FROM precios_seleccion
        WHERE precio_lista > 0 AND provincia IS NOT NULL
        GROUP BY 1, 2, 3
    """).fetchall()
    zonas: dict[str, dict[str, list[dict]]] = {}
    for ean, prov, bandera, precio, localidad, n in filas:
        iso = iso_provincia(prov)
        if not iso:
            continue
        zonas.setdefault(ean, {}).setdefault(iso, []).append({
            "bandera": (bandera or "—").strip(),
            "precio": precio,
            "localidad": nombre_localidad(localidad) if localidad else "",
            "n": n,
        })
    for por_iso in zonas.values():
        for filas_iso in por_iso.values():
            filas_iso.sort(key=lambda r: r["precio"])
    return zonas


def escribir_zonas_locales(con, destino: Path) -> int:
    """Un JSON por producto con el precio de cada cadena en cada localidad."""
    destino.mkdir(parents=True, exist_ok=True)
    cur = con.execute("""
        SELECT ean, provincia, localidad, bandera, MIN(precio_lista),
               COUNT(DISTINCT suc_key),
               arg_min(TRIM(COALESCE(calle, '') || ' ' ||
                       CASE WHEN numero IS NULL
                                 OR TRIM(numero) IN ('', '0', 'S/N', 'SN')
                            THEN '' ELSE TRIM(numero) END),
                       precio_lista)
        FROM precios_seleccion
        WHERE precio_lista > 0
          AND localidad IS NOT NULL AND provincia IS NOT NULL
        GROUP BY 1, 2, 3, 4
        ORDER BY 1, 2, 3, 4
    """)

    estado = {"ean": None, "cadenas": [], "por_prov": {}}
    escritos = 0

    def cerrar() -> None:
        nonlocal escritos
        idx = {c: i for i, c in enumerate(estado["cadenas"])}
        provincias = {}
        for iso, locales in estado["por_prov"].items():
            filas = []
            for clave in sorted(locales):
                entrada = locales[clave]
                plano: list = []
                for cadena, (precio, direccion) in sorted(
                    entrada["c"].items(), key=lambda kv: kv[1][0]
                ):
                    plano.extend((idx[cadena], round(precio), direccion))
                filas.append([entrada["n"], plano, entrada["suc"]])
            provincias[iso] = filas
        payload = {"b": estado["cadenas"], "z": provincias}
        (destino / f"{estado['ean']}.json").write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        escritos += 1

    while True:
        lote = cur.fetchmany(200_000)
        if not lote:
            break
        for ean, prov, loc, bandera, precio, sucursales, dir_local in lote:
            if ean != estado["ean"]:
                if estado["ean"] is not None:
                    cerrar()
                estado["ean"] = ean
                estado["cadenas"] = []
                estado["por_prov"] = {}
            zona = zona_localidad(prov, loc)
            if not zona:
                continue
            iso, clave_loc = zona
            cadena = (bandera or "—").strip()
            if cadena not in estado["cadenas"]:
                estado["cadenas"].append(cadena)
            entrada = estado["por_prov"].setdefault(iso, {}).setdefault(
                clave_loc, {"n": nombre_localidad(loc), "c": {}, "suc": 0}
            )
            entrada["suc"] += sucursales
            previo = entrada["c"].get(cadena)
            if previo is None or precio < previo[0]:
                entrada["c"][cadena] = (precio, direccion(dir_local))

    if estado["ean"] is not None:
        cerrar()
    return escritos


def escribir_localidades(con, localidades: list[dict], destino: Path) -> int:
    """Un JSON por localidad con el precio de cada producto disponible.

    El precio es el mínimo de la zona, con la cadena y la dirección del local
    más barato. Lo usa el buscador para responder «cuánto sale X en mi
    localidad y dónde».
    """
    pares = con.execute("""
        SELECT DISTINCT provincia, localidad
        FROM precios_seleccion
        WHERE precio_lista > 0
          AND localidad IS NOT NULL AND provincia IS NOT NULL
    """).fetchall()
    con.execute("DROP TABLE IF EXISTS zona_mapa")
    con.execute("""
        CREATE TEMP TABLE zona_mapa (
            provincia VARCHAR, localidad VARCHAR, iso VARCHAR, clave VARCHAR
        )
    """)
    mapa_filas = []
    for prov, loc in pares:
        z = zona_localidad(prov, loc)
        if z:
            mapa_filas.append((prov, loc, z[0], z[1]))
    if mapa_filas:
        con.executemany("INSERT INTO zona_mapa VALUES (?, ?, ?, ?)", mapa_filas)

    cur = con.execute("""
        SELECT m.iso, m.clave, g.ean, g.precio, g.bandera, g.n, g.direccion
        FROM (
            SELECT provincia, localidad, ean,
                   MIN(precio_lista) AS precio,
                   arg_min(bandera, precio_lista) AS bandera,
                   COUNT(DISTINCT suc_key) AS n,
                   arg_min(TRIM(COALESCE(calle, '') || ' ' ||
                           CASE WHEN numero IS NULL
                                     OR TRIM(numero) IN ('', '0', 'S/N', 'SN')
                                THEN '' ELSE TRIM(numero) END),
                           precio_lista) AS direccion
            FROM precios_seleccion
            WHERE precio_lista > 0
              AND localidad IS NOT NULL AND provincia IS NOT NULL
            GROUP BY 1, 2, 3
        ) g
        JOIN zona_mapa m USING (provincia, localidad)
        ORDER BY 1, 2, 4, 3
    """)

    indice = {(l["iso"], clave_localidad(l["nombre"])): l for l in localidades}
    destino.mkdir(parents=True, exist_ok=True)

    estado = {"zona": None, "cadenas": [], "idx": {}, "filas": []}
    escritos = 0

    def cerrar() -> None:
        nonlocal escritos
        if estado["zona"] is None:
            return
        iso, clave_loc = estado["zona"]
        entrada = indice.get((iso, clave_loc))
        if not entrada:
            return
        # Al fusionar variantes de una misma localidad puede haber repetidos:
        # como vienen ordenados por precio, el primero es el más barato.
        filas: list[tuple] = []
        vistos: set[str] = set()
        for ean, precio, idx, n, dir_local in estado["filas"]:
            if ean in vistos:
                continue
            vistos.add(ean)
            filas.append((ean, precio, idx, n, dir_local))

        cadenas = estado["cadenas"]
        plano: list = []
        for ean, precio, idx, _, dir_local in filas:
            plano.extend((ean, precio, idx, dir_local))

        payload = {
            "n": entrada["nombre"],
            "iso": iso,
            "provincia": PROVINCIAS[iso],
            "c": cadenas,
            "t": plano,
        }
        (destino / f"{entrada['id']}.json").write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        escritos += 1

    while True:
        lote = cur.fetchmany(200_000)
        if not lote:
            break
        for iso, clave_loc, ean, precio, bandera, n, dir_local in lote:
            if (iso, clave_loc) != estado["zona"]:
                cerrar()
                estado["zona"] = (iso, clave_loc)
                estado["cadenas"] = []
                estado["idx"] = {}
                estado["filas"] = []
            cadena = (bandera or "—").strip()
            idx = estado["idx"].get(cadena)
            if idx is None:
                idx = len(estado["cadenas"])
                estado["cadenas"].append(cadena)
                estado["idx"][cadena] = idx
            estado["filas"].append((ean, round(precio), idx, n, direccion(dir_local)))

    cerrar()
    return escritos


# ---------- render ----------

def _limpiar_carpeta_segura(carpeta: Path) -> None:
    """Limpia archivos y subcarpetas tolerando bloqueos transitorios de nube."""
    for raiz, dirs, archivos in os.walk(carpeta, topdown=False):
        raiz_p = Path(raiz)
        for nombre in archivos:
            ruta = raiz_p / nombre
            try:
                ruta.unlink(missing_ok=True)
            except OSError:
                try:
                    os.chmod(ruta, stat.S_IWRITE)
                    time.sleep(0.05)
                    ruta.unlink(missing_ok=True)
                except OSError:
                    pass
        for nombre in dirs:
            ruta = raiz_p / nombre
            try:
                ruta.rmdir()
            except OSError:
                try:
                    os.chmod(ruta, stat.S_IWRITE)
                    time.sleep(0.05)
                    ruta.rmdir()
                except OSError:
                    pass


def main() -> None:
    if DIST.exists():
        _limpiar_carpeta_segura(DIST)
    DIST.mkdir(parents=True, exist_ok=True)

    env = Environment(
        loader=FileSystemLoader(SITE / "templates"),
        autoescape=select_autoescape(["html"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.globals["adsense"] = ADSENSE_CLIENT

    con = duckdb.connect()
    con.execute("PRAGMA memory_limit = '1GB'")
    con.execute("PRAGMA threads = 2")
    productos, seleccion, fecha = cargar(con)
    eans = [p["ean"] for p in seleccion]

    con.execute("CREATE TEMP TABLE seleccion_eans (ean VARCHAR PRIMARY KEY)")
    con.executemany("INSERT INTO seleccion_eans VALUES (?)", [(e,) for e in eans])
    if PRECIOS_CORTES_PARQUET.exists():
        fuente_precios = (
            f"SELECT * FROM '{PRECIOS_PARQUET.as_posix()}' "
            f"UNION ALL "
            f"SELECT * FROM '{PRECIOS_CORTES_PARQUET.as_posix()}'"
        )
    else:
        fuente_precios = f"SELECT * FROM '{PRECIOS_PARQUET.as_posix()}'"
    con.execute(f"""
        CREATE TEMP TABLE precios_seleccion AS
        SELECT p.*
        FROM ({fuente_precios}) p
        JOIN seleccion_eans s ON p.ean = s.ean
    """)

    ofertas, total_ofertas, resumen_cadenas = cargar_ofertas(con)
    localidades = cargar_ubicaciones(con)
    zonas = cargar_zonas(con)

    total_sucursales = con.execute(
        f"SELECT COUNT(DISTINCT suc_key) FROM '{PRECIOS_PARQUET.as_posix()}'"
    ).fetchone()[0]

    ctx_base = {
        "fecha_larga": fecha_larga(fecha),
        "fecha_iso": fecha.isoformat(),
        "version": datetime.now().strftime("%Y%m%d%H%M"),
        "total_productos": f"{len(productos):,}".replace(",", "."),
        "total_sucursales": f"{total_sucursales:,}".replace(",", "."),
    }

    por_categoria: dict[str, list[dict]] = {}
    for p in productos:
        por_categoria.setdefault(p["categoria"], []).append(p)
    for lst in por_categoria.values():
        lst.sort(key=lambda p: (-(p["n_sucursales"] or 0), p["precio_min"] or 0))

    categorias_ctx = []
    for slug, lista in por_categoria.items():
        if slug == "otros":
            continue
        precios = [p["precio_min"] for p in lista if p["precio_min"]]
        categorias_ctx.append({
            "slug": slug,
            "nombre": NOMBRES_CATEGORIA.get(slug, slug.title()),
            "n_productos": f"{len(lista):,}".replace(",", "."),
            "unidad_conteo": "cortes" if slug == "carne_fresca" else "productos",
            "precio_desde": ars(min(precios)) if precios else "—",
        })
    categorias_ctx.sort(key=lambda c: -int(c["n_productos"].replace(".", "")))
    # Colocar "Carne fresca (cortes)" justo antes de "Carnes y pescados" para que sea bien visible.
    idx_cf = next((i for i, c in enumerate(categorias_ctx) if c["slug"] == "carne_fresca"), None)
    idx_ca = next((i for i, c in enumerate(categorias_ctx) if c["slug"] == "carnes"), None)
    if idx_cf is not None and idx_ca is not None and idx_cf != idx_ca:
        cf = categorias_ctx.pop(idx_cf)
        idx_ca = next(i for i, c in enumerate(categorias_ctx) if c["slug"] == "carnes")
        categorias_ctx.insert(idx_ca, cf)

    # --- portada ---
    destacados = []
    for p in seleccion[:12]:
        destacados.append({
            "ean": p["ean"],
            "nombre_corto": corto(p["nombre"]),
            "marca": (p["marca_limpia"] or p["marca"] or "").title(),
            "precio_min_fmt": ars(p["precio_min"]),
            "n_sucursales": p["n_sucursales"],
        })

    est_sql = ", ".join(f"'{e}'" for e in ESTACIONES_SERVICIO)
    brecha_cadenas, brecha_robusta, n_brecha_50 = con.execute(f"""
        WITH super AS (
            SELECT ean, bandera, precio_lista
            FROM '{PRECIOS_PARQUET.as_posix()}'
            WHERE bandera NOT IN ({est_sql})
              AND NOT (ean LIKE '0%' OR ean LIKE '2%' OR ean LIKE 'corte-%')
              AND precio_lista > 0
        ),
        por_cad AS (
            SELECT ean, bandera, MEDIAN(precio_lista) AS med_cad
            FROM super
            GROUP BY ean, bandera
        ),
        inter_cad AS (
            SELECT ean,
                   MIN(med_cad) AS min_cad,
                   MAX(med_cad) AS max_cad,
                   COUNT(*) AS n_cad
            FROM por_cad
            GROUP BY ean
            HAVING n_cad >= 5 AND min_cad > 0
        ),
        p05_p95 AS (
            SELECT ean,
                   QUANTILE_CONT(precio_lista, 0.05) AS p05,
                   QUANTILE_CONT(precio_lista, 0.95) AS p95
            FROM super
            WHERE ean IN (SELECT ean FROM inter_cad)
            GROUP BY ean
        )
        SELECT
            AVG((i.max_cad - i.min_cad) / i.min_cad) * 100.0 AS brecha_cadenas,
            AVG((p.p95 - p.p05) / NULLIF(p.p05, 0)) * 100.0 AS brecha_robusta,
            SUM(CASE WHEN (i.max_cad - i.min_cad) / i.min_cad >= 0.50 THEN 1 ELSE 0 END) AS n_brecha_50
        FROM inter_cad i
        JOIN p05_p95 p ON p.ean = i.ean
    """).fetchone()
    brecha_cadenas = brecha_cadenas or 0
    brecha_robusta = brecha_robusta or 0
    n_brecha_50 = int(n_brecha_50 or 0)

    (DIST / "index.html").write_text(env.get_template("index.html").render(
        **ctx_base,
        ruta="/",
        titulo="Menor Precio — Precios de supermercados en Argentina",
        descripcion=("Precios oficiales de supermercados de Argentina, actualizados "
                     "todos los días. Encontrá el mejor precio por producto, cadena y sucursal."),
        categorias=categorias_ctx,
        destacados=destacados,
        brecha_promedio=f"{brecha_cadenas:.0f}",
        brecha_robusta=f"{brecha_robusta:.0f}",
        productos_brecha_50=f"{n_brecha_50:,}".replace(",", "."),
        guias_destacadas=GUIAS[:4],
        total_guias=len(GUIAS),
        total_localidades=len(localidades),
        total_categorias=len(categorias_ctx),
    ), encoding="utf-8")

    # --- categorías ---
    por_categoria_seleccion: dict[str, list[dict]] = {}
    for p in seleccion:
        por_categoria_seleccion.setdefault(p["categoria"], []).append(p)
    for lst in por_categoria_seleccion.values():
        lst.sort(key=lambda p: (-(p["n_sucursales"] or 0), p["precio_min"] or 0))

    cat_dir = DIST / "precios"
    for c in categorias_ctx:
        es_cf = c["slug"] == "carne_fresca"
        lista = por_categoria_seleccion.get(c["slug"], [])[:PRODUCTOS_POR_CATEGORIA]
        filas = [{
            "ean": p["ean"],
            "nombre_corto": corto(p["nombre"], 70),
            "marca": ((p["marca_limpia"] or "").replace("CARNE FRESCA · ", "") if es_cf else (p["marca_limpia"] or "")).title(),
            "precio_min_fmt": ars(p["precio_min"]),
            "precio_mediana_fmt": ars(p["precio_mediana"]),
            "n_sucursales": p["n_sucursales"],
        } for p in lista]
        destino = cat_dir / c["slug"]
        destino.mkdir(parents=True, exist_ok=True)
        seo_cat = SEO_CATEGORIA.get(c["slug"], {})
        titulo_cat = seo_cat.get("titulo") or f"Precios de {c['nombre'].lower()} — Menor Precio"
        desc_cat = (
            seo_cat["descripcion"].format(n=c["n_productos"])
            if "descripcion" in seo_cat
            else (f"Precios actualizados de {c['nombre'].lower()}: "
                  f"{c['n_productos']} {c['unidad_conteo']} comparados por cadena y sucursal en Argentina.")
        )
        h1_cat = seo_cat.get("h1") or f"Precios de {c['nombre'].lower()}"
        (destino / "index.html").write_text(env.get_template("categoria.html").render(
            **ctx_base,
            ruta=f"/precios/{c['slug']}/",
            titulo=titulo_cat,
            descripcion=desc_cat,
            h1_titulo=h1_cat,
            cruce_categoria=seo_cat.get("cruce"),
            nombre=c["nombre"],
            n_productos=c["n_productos"],
            unidad_conteo=c["unidad_conteo"],
            es_carne_fresca=es_cf,
            tiendas_electro=TIENDAS_ELECTRO if c["slug"] == "electro" else [],
            guia_rubro=TEXTOS_CATEGORIA.get(c["slug"]),
            productos=filas,
        ), encoding="utf-8")

    # --- hub de precios y páginas fijas ---
    cat_dir.mkdir(parents=True, exist_ok=True)
    (cat_dir / "index.html").write_text(env.get_template("precios.html").render(
        **ctx_base,
        ruta="/precios/",
        titulo="Precios por categoría — Menor Precio",
        descripcion="Precios oficiales de supermercados de Argentina por rubro, "
                    "comparados por cadena y sucursal.",
        categorias=categorias_ctx,
    ), encoding="utf-8")

    (cat_dir / "como-funciona").mkdir(exist_ok=True)
    (cat_dir / "como-funciona" / "index.html").write_text(
        env.get_template("como-funciona.html").render(
            **ctx_base, ruta="/precios/como-funciona/",
            titulo="Cómo funciona — Menor Precio",
            descripcion="De dónde salen los precios, cómo se calculan los rangos y "
                        "qué no podemos garantizar.",
        ), encoding="utf-8")

    # --- guías editoriales (/guias/ y /guias/<slug>/) ---
    guias_dir = DIST / "guias"
    guias_dir.mkdir(parents=True, exist_ok=True)
    (guias_dir / "index.html").write_text(env.get_template("guias.html").render(
        **ctx_base,
        ruta="/guias/",
        titulo="Guías para ahorrar en el supermercado — Menor Precio",
        descripcion=(
            "Guías prácticas para ahorrar en Argentina: promos 2do al 50% y 3x2, "
            "cortes de carne por kilo, reclamos en caja, reduflación y SEPA."
        ),
        guias=GUIAS,
    ), encoding="utf-8")

    for i, g in enumerate(GUIAS):
        g_dir = guias_dir / g["slug"]
        g_dir.mkdir(parents=True, exist_ok=True)
        relacionadas = [GUIAS[(i + offset) % len(GUIAS)] for offset in (1, 2, 3)]
        (g_dir / "index.html").write_text(env.get_template("guia.html").render(
            **ctx_base,
            ruta=f"/guias/{g['slug']}/",
            titulo=f"{g.get('seo_titulo') or recortar(g['titulo'], 45)} — Menor Precio",
            descripcion=g.get("seo_descripcion") or recortar(g["descripcion"], 158),
            guia=g,
            relacionadas=relacionadas,
        ), encoding="utf-8")

    for nombre, archivo, ruta, titulo, desc, extra in [
        ("privacidad", "privacidad.html", "/privacidad", "Política de privacidad — Menor Precio",
         "Qué datos usa Menor Precio y cómo se gestionan cookies, analítica y publicidad.", {}),
        ("terminos", "terminos.html", "/terminos", "Términos y condiciones — Menor Precio",
         "Condiciones de uso, origen de los datos SEPA, licencias y alcance informativo de Menor Precio.", {}),
        ("contacto", "contacto.html", "/contacto", "Contacto y reportes de precios — Menor Precio",
         "Escribinos por precios mal informados, productos faltantes o cadenas ausentes.", {}),
        ("baja", "baja.html", "/baja", "Baja de correos — Menor Precio",
         "Solicitá la baja de correos y comunicaciones de Menor Precio.", {"sin_adsense": True, "noindex": True}),
        ("404", "404.html", "/404", "Página no encontrada — Menor Precio",
         "El producto o página solicitada no existe.", {"sin_adsense": True, "noindex": True}),
    ]:
        (DIST / archivo).write_text(env.get_template(f"{nombre}.html").render(
            **ctx_base, ruta=ruta, titulo=titulo, descripcion=desc, **extra,
        ), encoding="utf-8")

    # --- fichas de producto ---
    prod_dir = DIST / "precios" / "producto"
    prod_dir.mkdir(parents=True, exist_ok=True)
    por_ean = {p["ean"]: p for p in productos}
    eans_escritos: list[str] = []

    for p in seleccion:
        ops = ofertas.get(p["ean"], [])
        if not ops:
            continue
        eans_escritos.append(p["ean"])

        # Las 20 sucursales más baratas ya vienen seleccionadas por DuckDB
        mostrar = ops
        cadena_ctx = resumen_cadenas.get(p["ean"], [])
        tot_ops = total_ofertas.get(p["ean"], len(ops))

        prov_ctx = []
        for iso, filas_iso in zonas.get(p["ean"], {}).items():
            barato = filas_iso[0]
            prov_ctx.append({
                "iso": iso,
                "nombre": PROVINCIAS[iso],
                "slug": slug_provincia(iso),
                "precio_fmt": ars(barato["precio"]),
                "bandera": barato["bandera"],
                "localidad": barato["localidad"],
                "n": sum(r["n"] for r in filas_iso),
            })
        prov_ctx.sort(key=lambda r: r["nombre"])

        pmin, pmax = p["precio_min"], p["precio_max"]
        dif = (pmax or 0) - (pmin or 0)
        pct = (dif / pmin * 100) if pmin else 0

        parrafo = (
            f"En el relevamiento del {fecha_larga(fecha)}, {corto(p['nombre'], 90).lower()} "
            f"aparece en {p['n_sucursales']} sucursales de {p['n_cadenas']} cadenas. "
            f"El precio más bajo se registró en {p['mejor_bandera'] or 'una cadena'} "
            f"({(p['mejor_localidad'] or 'sin localidad').title()}) a {ars(pmin)}, y el más alto "
            f"llegó a {ars(pmax)}: una diferencia de {ars(dif)} ({pct:.0f}% sobre el mínimo). "
            f"La mediana del mercado es {ars(p['precio_mediana'])}. "
            f"Si la promo exige tarjeta o programa de fidelidad, conviene compararla contra "
            f"el precio de lista antes de decidir."
        )

        es_corte = p["ean"].startswith("corte-")
        jsonld_obj = {
            "@context": "https://schema.org",
            "@type": "Product",
            "name": corto(p["nombre"], 90).title(),
            "brand": {"@type": "Brand", "name": (p["marca_limpia"] or "Sin marca").title()},
            "offers": {
                "@type": "AggregateOffer",
                "priceCurrency": "ARS",
                "lowPrice": round(pmin or 0, 2),
                "highPrice": round(pmax or 0, 2),
                "offerCount": p["n_sucursales"],
            },
        }
        if not es_corte:
            jsonld_obj["gtin13"] = p["ean"]
        jsonld = json.dumps(jsonld_obj, ensure_ascii=False)

        destino = prod_dir / p["ean"]
        destino.mkdir(exist_ok=True)
        (destino / "index.html").write_text(env.get_template("producto.html").render(
            **ctx_base,
            ruta=f"/precios/producto/{p['ean']}/",
            titulo=f"{corto(p['nombre'], 38)} — Menor Precio",
            descripcion=(f"Precio de {corto(p['nombre'], 46).lower()} desde {ars(pmin)} en supermercados de "
                         f"Argentina. Compará por cadena y zona ({fecha_larga(fecha)})."),
            ean=p["ean"],
            es_corte=es_corte,
            nombre=corto(p["nombre"], 90),
            marca=p["marca_limpia"] or p["marca"] or "",
            categoria_slug=p["categoria"],
            categoria_nombre=NOMBRES_CATEGORIA.get(p["categoria"], "Otros"),
            n_sucursales=p["n_sucursales"],
            n_cadenas=p["n_cadenas"],
            precio_min_fmt=ars(pmin),
            precio_min_num=round(pmin),
            precio_mediana_fmt=ars(p["precio_mediana"]),
            precio_max_fmt=ars(pmax),
            diferencia_fmt=ars(dif),
            diferencia_pct=f"{pct:.0f}",
            presentacion_txt=presentacion(p["nombre"], p["ean"]),
            ofertas=mostrar,
            ofertas_restantes=tot_ops > len(mostrar),
            por_cadena=cadena_ctx,
            provincias=prov_ctx,
            electro_comparar=enlaces_electro(p["nombre"], p["marca_limpia"] or p["marca"] or "") if p["categoria"] == "electro" else None,
            parrafo=parrafo,
            jsonld=jsonld,
        ), encoding="utf-8")

    # --- zonas: precios por provincia y por localidad ---
    zona_dir = DIST / "precios" / "zona"
    zona_dir.mkdir(parents=True, exist_ok=True)

    stats_prov: dict[str, dict] = {}
    for l in localidades:
        s = stats_prov.setdefault(l["iso"], {"n_sucursales": 0, "localidades": []})
        s["n_sucursales"] += l["n"]
        s["localidades"].append(l)

    por_provincia: dict[str, list[tuple]] = {}
    for ean, por_iso in zonas.items():
        for iso, filas_iso in por_iso.items():
            total_n = sum(r["n"] for r in filas_iso)
            por_provincia.setdefault(iso, []).append((total_n, filas_iso[0]["precio"], ean))
    for lista in por_provincia.values():
        # de menor a mayor precio; a igual precio, el que está en más sucursales
        lista.sort(key=lambda t: (t[1], -t[0], t[2]))

    prov_ctx = []
    for iso, nombre in PROVINCIAS.items():
        s = stats_prov.get(iso)
        if not s:
            continue
        s["localidades"].sort(key=lambda l: (-l["n"], l["nombre"]))
        prov_ctx.append({
            "iso": iso,
            "nombre": nombre,
            "slug": slug_provincia(iso),
            "n_sucursales": s["n_sucursales"],
            "n_localidades": len(s["localidades"]),
            "n_productos": len(por_provincia.get(iso, [])),
            "localidades": s["localidades"],
        })
    prov_ctx.sort(key=lambda p: p["nombre"])

    (zona_dir / "index.html").write_text(env.get_template("zona.html").render(
        **ctx_base,
        ruta="/precios/zona/",
        titulo="Precios por zona — Menor Precio",
        descripcion=("Precios de supermercados en cada provincia y localidad de "
                     "Argentina, con las cadenas y sucursales más baratas."),
        provincias=prov_ctx,
    ), encoding="utf-8")

    for prov in prov_ctx:
        top = []
        for _, precio, ean in por_provincia.get(prov["iso"], [])[:30]:
            p = por_ean.get(ean)
            if not p:
                continue
            top.append({
                "ean": ean,
                "nombre_corto": corto(p["nombre"], 70),
                "marca": (p["marca_limpia"] or "").title(),
                "precio_fmt": ars(precio),
                "categoria": NOMBRES_CATEGORIA.get(p["categoria"], "Otros"),
            })
        destino = zona_dir / prov["slug"]
        destino.mkdir(parents=True, exist_ok=True)
        (destino / "index.html").write_text(env.get_template("provincia.html").render(
            **ctx_base,
            ruta=f"/precios/zona/{prov['slug']}/",
            titulo=f"Precios en {prov['nombre']} — Menor Precio",
            descripcion=(f"Los 30 precios más bajos de supermercados en {prov['nombre']}: "
                         f"{prov['n_sucursales']} sucursales en {prov['n_localidades']} localidades."),
            provincia=prov,
            productos=top,
        ), encoding="utf-8")

    datos_dir = DIST / "datos"
    datos_dir.mkdir(parents=True, exist_ok=True)
    (datos_dir / "localidades.json").write_text(json.dumps({
        "provincias": PROVINCIAS,
        "slugs": {iso: slug_provincia(iso) for iso in PROVINCIAS},
        "localidades": [
            [l["nombre"], l["iso"], l["id"], round(l["lat"], 4), round(l["lng"], 4),
             1 if l["repetida"] else 0, l["alias"]]
            for l in localidades
        ],
    }, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    n_zonas = escribir_zonas_locales(con, datos_dir / "zona")
    n_loc = escribir_localidades(con, localidades, datos_dir / "localidad")

    # --- buscador ---
    indices: dict[str, list] = {}
    for p in seleccion:
        letra = slug_letra(p["nombre"])
        indices.setdefault(letra, []).append([
            p["ean"],
            corto(p["nombre"], 60),
            (p["marca_limpia"] or "").title(),
            round(p["precio_min"] or 0),
            p["categoria"],
            presentacion(p["nombre"], p["ean"]),
            (p["mejor_bandera"] or "").strip(),
        ])
    idx_dir = DIST / "datos" / "indice"
    idx_dir.mkdir(parents=True, exist_ok=True)
    for letra, arr in indices.items():
        (idx_dir / f"{letra}.json").write_text(
            json.dumps(arr, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
        )

    # --- estadísticas públicas y archivos descargables ---
    stats_ctx = generar_estadisticas(
        con=con,
        productos=productos,
        localidades=localidades,
        seleccion_eans=set(eans),
        fecha=fecha,
        fecha_larga=fecha_larga(fecha),
        nombres_categoria=NOMBRES_CATEGORIA,
        base_url=BASE_URL,
        destino=datos_dir / "estadisticas",
    )
    stats_dir = DIST / "estadisticas"
    stats_dir.mkdir(parents=True, exist_ok=True)
    (stats_dir / "index.html").write_text(env.get_template("estadisticas.html").render(
        **ctx_base,
        **stats_ctx,
        ruta="/estadisticas/",
        titulo="Estadísticas y datos abiertos de precios — Menor Precio",
        descripcion=(
            f"Estadísticas abiertas (CSV y JSON) sobre brechas de precios por cadena, "
            f"rubro y provincia en Argentina. Relevamiento SEPA del {fecha_larga(fecha)}."
        ),
    ), encoding="utf-8")

    # --- ofertas y folletos ---
    ofertas_ctx = generar_ofertas(
        con=con,
        seleccion_eans=set(eans),
        nombres_categoria=NOMBRES_CATEGORIA,
        fecha=fecha,
    )
    ofertas_dir = DIST / "ofertas"
    ofertas_dir.mkdir(parents=True, exist_ok=True)
    (ofertas_dir / "index.html").write_text(env.get_template("ofertas.html").render(
        **ctx_base,
        **ofertas_ctx,
        ruta="/ofertas/",
        titulo="Ofertas y folletos de supermercados hoy — Menor Precio",
        descripcion=(
            f"Promociones vigentes del SEPA ({ofertas_ctx['ofertas_resumen']['total_productos_promo_fmt']} productos) "
            f"y folletos oficiales de supermercados en Argentina ({fecha_larga(fecha)})."
        ),
    ), encoding="utf-8")

    lista_dir = DIST / "lista"
    lista_dir.mkdir(parents=True, exist_ok=True)
    (lista_dir / "index.html").write_text(env.get_template("lista.html").render(
        **ctx_base,
        ruta="/lista/",
        titulo="Lista de compra y comparador de supermercados — Menor Precio",
        descripcion=(
            f"Armá tu lista del súper, compará en qué supermercado cercano te sale más barata "
            f"la compra total con precios SEPA del {fecha_larga(fecha)} y compartila por WhatsApp."
        ),
    ), encoding="utf-8")

    # --- descuentos bancarios, tarjetas y billeteras ---
    descuentos_ctx = generar_descuentos(
        fecha=fecha,
        destino_json=datos_dir / "descuentos.json",
    )
    descuentos_dir = DIST / "descuentos"
    descuentos_dir.mkdir(parents=True, exist_ok=True)
    (descuentos_dir / "index.html").write_text(env.get_template("descuentos.html").render(
        **ctx_base,
        **descuentos_ctx,
        ruta="/descuentos/",
        titulo="Descuentos en supermercados por día y tarjeta hoy — Menor Precio",
        descripcion=(
            f"Calendario gratuito de descuentos con tarjetas, bancos y billeteras en Carrefour, COTO, DIA, "
            f"Jumbo, Disco, Vea, ChangoMâs y más ({descuentos_ctx['descuentos_resumen']['total_promos']} promos vigentes). "
            f"Combinalos con tu lista de compra."
        ),
    ), encoding="utf-8")

    # --- assets y páginas fijas ---
    shutil.copytree(SITE / "static", DIST / "assets", dirs_exist_ok=True)

    (DIST / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nDisallow: /cdn-cgi/\nSitemap: {BASE_URL}/sitemap.xml\n",
        encoding="utf-8",
    )

    llms_lines = [
        "# Menor Precio",
        "",
        (f"> Comparador diario de precios oficiales de supermercados en Argentina (SEPA — Precios Claros): "
         f"{ctx_base['total_productos']} productos en {ctx_base['total_sucursales']} sucursales. "
         f"Actualizado al {fecha_larga(fecha)}."),
        "",
        f"Sitio oficial: {BASE_URL}/",
        "",
        "## Secciones principales",
        "",
        f"- [Buscador de precios y escáner]({BASE_URL}/): Buscá productos por nombre o código de barras y filtrá por localidad.",
        f"- [Precios por categoría]({BASE_URL}/precios/): Índices de productos agrupados por rubro.",
        f"- [Precios por provincia y zona]({BASE_URL}/precios/zona/): Rankings de precios más bajos por provincia y localidad.",
        f"- [Ofertas y folletos de hoy]({BASE_URL}/ofertas/): Promociones vigentes y catálogos oficiales de supermercados.",
        f"- [Lista de compra]({BASE_URL}/lista/): Armá tu lista y compará el total de compra por supermercado cercano.",
        f"- [Descuentos con tarjetas y billeteras]({BASE_URL}/descuentos/): Calendario de promociones bancarias vigentes por día y supermercado.",
        f"- [Estadísticas y datos abiertos]({BASE_URL}/estadisticas/): Brechas de precios y descargas en CSV y JSON (CC BY 4.0).",
        f"- [Cómo funciona y metodología]({BASE_URL}/precios/como-funciona/): Origen de datos SEPA y criterio de limpieza.",
        "",
        "## Categorías de precios",
        "",
    ]
    for c in categorias_ctx:
        llms_lines.append(
            f"- [{c['nombre']}]({BASE_URL}/precios/{c['slug']}/): {c['n_productos']} {c['unidad_conteo']} relevados."
        )
    llms_lines += ["", "## Guías para ahorrar", "", f"- [Todas las guías]({BASE_URL}/guias/): Índice general de guías prácticas."]
    for g in GUIAS:
        llms_lines.append(f"- [{g['titulo']}]({BASE_URL}/guias/{g['slug']}/): {g['resumen']}")
    llms_lines += [
        "",
        "## Institucional",
        "",
        f"- [Contacto]({BASE_URL}/contacto): Reportes de precios y consultas.",
        f"- [Política de privacidad]({BASE_URL}/privacidad): Uso de datos y cookies.",
        f"- [Términos y condiciones]({BASE_URL}/terminos): Licencia de datos SEPA y alcance informativo.",
        "",
    ]
    (DIST / "llms.txt").write_text("\n".join(llms_lines), encoding="utf-8")

    if ADSENSE_CLIENT:
        pub = ADSENSE_CLIENT.replace("ca-", "")
        (DIST / "ads.txt").write_text(
            f"google.com, {pub}, DIRECT, f08c47fec0942fa0\n", encoding="utf-8"
        )

    (DIST / "_headers").write_text(
        "/assets/*\n  Cache-Control: public, max-age=31536000, immutable\n\n"
        "/datos/estadisticas/*\n  Cache-Control: public, max-age=3600\n  Access-Control-Allow-Origin: *\n\n"
        "/datos/*\n  Cache-Control: public, max-age=3600\n  X-Robots-Tag: noindex\n\n"
        "/*\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: strict-origin-when-cross-origin\n  Strict-Transport-Security: max-age=31536000; includeSubDomains\n",
        encoding="utf-8",
    )

    urls = ["/", "/precios/", "/ofertas/", "/descuentos/", "/lista/", "/estadisticas/", "/guias/", "/precios/zona/",
            "/precios/como-funciona/", "/privacidad", "/terminos", "/contacto"]
    urls += [f"/guias/{g['slug']}/" for g in GUIAS]
    urls += [f"/precios/{c['slug']}/" for c in categorias_ctx]
    urls += [f"/precios/zona/{p['slug']}/" for p in prov_ctx]
    urls += [f"/precios/producto/{e}/" for e in eans_escritos]
    sitemap = ['<?xml version="1.0" encoding="UTF-8"?>',
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        sitemap.append(f"  <url><loc>{BASE_URL}{u}</loc><lastmod>{fecha.isoformat()}</lastmod></url>")
    sitemap.append("</urlset>")
    (DIST / "sitemap.xml").write_text("\n".join(sitemap), encoding="utf-8")

    print(f"Portada, {len(categorias_ctx)} categorías, {len(eans)} fichas, "
          f"{len(indices)} índices de búsqueda")
    print(f"{len(prov_ctx)} provincias, {n_loc} zonas con precios, {n_zonas} fichas con datos locales")
    print("Estadísticas públicas: /estadisticas/ y /datos/estadisticas/ (CSV, JSON, ZIP)")
    print(f"Salida: {DIST}")


if __name__ == "__main__":
    main()
