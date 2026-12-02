"""Genera estadísticas públicas y archivos descargables (CSV, JSON y ZIP).

Todos los archivos se publican bajo licencia CC BY 4.0 con cita obligatoria a
Menor Precio (menorprecio.com.ar) y al SEPA — Precios Claros (Secretaría de
Comercio de la Nación).
"""
from __future__ import annotations

import csv
import io
import json
import zipfile
from datetime import date, datetime
from pathlib import Path

import duckdb

from config import PRECIOS_CORTES_PARQUET, PRECIOS_PARQUET, PRODUCTOS_PARQUET
from ubicaciones import PROVINCIAS, iso_provincia, slug_provincia

FUENTE_CORTO = (
    "Menor Precio (https://menorprecio.com.ar) sobre datos oficiales del "
    "SEPA - Precios Claros (Secretaria de Comercio de la Nacion)"
)
LICENCIA_URL = "https://creativecommons.org/licenses/by/4.0/deed.es"
SEPA_LICENCIA_URL = "https://www.preciosclaros.gob.ar/terminos_y_condiciones.html"

# Límite superior anti-outliers para estadísticas agregadas y ranking de brechas:
# descarta errores evidentes de carga en el SEPA (por ej. precio por bulto/caja).
RATIO_MAXIMO_MEDIANA = 3.0

CATEGORIAS_CANASTA = (
    "almacen",
    "lacteos",
    "bebidas",
    "carne_fresca",
    "carnes",
    "frutas_verduras",
    "panificados",
    "congelados",
    "limpieza",
    "higiene",
    "bebes",
    "mascotas",
)


def _fmt_entero(n: int | float) -> str:
    return f"{round(n):,}".replace(",", ".")


def _fmt_pct(v: float | None, decimales: int = 1) -> str:
    if v is None:
        return "—"
    return f"{v:.{decimales}f}".replace(".", ",") + "%"


def _fmt_num(v: float | None, decimales: int = 1) -> str:
    if v is None:
        return "—"
    return f"{v:.{decimales}f}".replace(".", ",")


def _fmt_ars(v: float | None) -> str:
    if v is None:
        return "—"
    return "$" + f"{v:,.0f}".replace(",", ".")


def _fmt_tamano(n_bytes: int) -> str:
    if n_bytes < 1024:
        return f"{n_bytes} B"
    if n_bytes < 1024 * 1024:
        return f"{n_bytes / 1024:.0f} KB"
    return f"{n_bytes / (1024 * 1024):.1f} MB".replace(".", ",")


def _escribir_csv(ruta: Path, columnas: list[str], filas: list[dict]) -> int:
    """Escribe un CSV en UTF-8 con BOM para abrir sin problemas en Excel."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=columnas, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(filas)
    data = buf.getvalue().encode("utf-8-sig")
    ruta.write_bytes(data)
    return len(data)


def _texto_leeme(fecha: date, fecha_larga: str, panorama: dict) -> str:
    return f"""ESTADISTICAS PUBLICAS DE MENOR PRECIO
======================================

Fecha del relevamiento SEPA: {fecha.isoformat()} ({fecha_larga})
Sitio web: https://menorprecio.com.ar/estadisticas/

DERECHO DE USO, DIFUSION Y LICENCIA
-----------------------------------
Estos archivos son de acceso publico y gratuito. Se autoriza su reproduccion,
analisis, visualizacion y difusion libre —en medios de comunicacion, redes
sociales, informes de ONGs, trabajos academicos o proyectos comerciales— bajo
licencia Creative Commons Atribucion 4.0 Internacional (CC BY 4.0):
  {LICENCIA_URL}

CONDICION UNICA: CITAR SIEMPRE AMBAS FUENTES
  1. Menor Precio (https://menorprecio.com.ar) — procesamiento, clasificacion
     por rubros, depuracion de valores atipicos y elaboracion estadistica.
  2. SEPA — Precios Claros, Secretaria de Comercio de la Nacion — fuente
     primaria oficial de los precios informados diariamente por los comercios
     (licencia CC BY 2.5 AR: {SEPA_LICENCIA_URL}).

CITA SUGERIDA PARA PRENSA Y REDES:
  "Fuente: Menor Precio (menorprecio.com.ar) sobre datos oficiales del
   SEPA — Precios Claros (Secretaria de Comercio de la Nacion),
   relevamiento del {fecha_larga}."

CITA SUGERIDA PARA INFORMES Y TRABAJOS ACADEMICOS:
  Menor Precio ({fecha.year}). Estadisticas de precios de supermercados en
  Argentina — Relevamiento del {fecha_larga}. Elaboracion propia sobre datos
  abiertos del SEPA (Precios Claros, Secretaria de Comercio de la Nacion).
  Disponible en https://menorprecio.com.ar/estadisticas/

ARCHIVOS INCLUIDOS EN ESTE PAQUETE
----------------------------------
- resumen.json
    Resumen completo estructurado en JSON (panorama, categorias, provincias,
    cadenas y rankings) listo para aplicaciones, graficos o scripts.
- estadisticas_categorias.csv
    Indicadores por rubro (cantidad de productos, precios tipicos y brechas).
- estadisticas_provincias.csv
    Cobertura (sucursales, localidades, cadenas) e indice de precios relativo
    a la mediana nacional (base 100 = mediana nacional) por jurisdiccion.
- estadisticas_cadenas.csv
    Cobertura, indice de precios relativo a la mediana nacional, porcentaje
    de productos por debajo de la mediana y porcentaje de ofertas con promo.
- top_brechas_precios.csv
    Hasta 500 productos comparables (presentes en >= 5 cadenas y >= 20
    sucursales) con mayor dispersion porcentual entre minimo y maximo.
- canasta_productos_mas_relevados.csv
    Hasta 1.000 productos de consumo masivo con mayor cobertura en sucursales
    del pais (minimo, mediana, maximo y brecha) para seguimiento periodico.

METODOLOGIA RESUMIDA
--------------------
- Universo diario: {panorama['total_registros_fmt']} registros de precios,
  {panorama['total_productos_fmt']} productos relevados en
  {panorama['total_sucursales_fmt']} sucursales de {panorama['total_cadenas']}
  cadenas/banderas en {panorama['total_localidades_fmt']} localidades de las
  {panorama['total_provincias']} jurisdicciones del pais.
- Limpieza de atipicos: se descartan precios fuera del rango $50-$5.000.000 y
  precios menores al 50% de la mediana del producto (en productos con >= 3
  cadenas). Para indicadores agregados de brecha e indices relativos, se
  excluyen ademas precios superiores a 3 veces la mediana del producto
  (tipicos errores de carga por bulto/caja en el volcado original).
- Indice de precios relativo (base 100 = mediana nacional): para cada producto
  de la canasta de referencia nacional (>= 5 cadenas y >= 50 sucursales), se
  divide el precio mediano de la provincia o cadena por la mediana nacional del
  mismo producto, y se toma la mediana de esos cocientes multiplicada por 100.
  Un valor de 105,0 indica precios tipicamente 5% por encima de la mediana
  nacional; un valor de 95,0 indica precios 5% por debajo.
- Promociones: el porcentaje de ofertas con promo refleja unicamente las filas
  donde el comercio informo precio promocional en el archivo oficial del SEPA.

AVISO IMPORTANTE
----------------
Los precios son los informados por los comercios al SEPA y pueden diferir en
gondola por demoras de actualizacion, errores de carga o disponibilidad de
stock. Menor Precio es un proyecto independiente sin vinculo con el Estado
nacional ni con las cadenas comerciales.
"""


def generar_estadisticas(
    con: duckdb.DuckDBPyConnection,
    productos: list[dict],
    localidades: list[dict],
    seleccion_eans: set[str],
    fecha: date,
    fecha_larga: str,
    nombres_categoria: dict[str, str],
    base_url: str,
    destino: Path,
) -> dict:
    """Calcula estadísticas públicas, escribe CSV/JSON/ZIP y devuelve contexto HTML."""
    destino.mkdir(parents=True, exist_ok=True)
    fecha_iso = fecha.isoformat()
    prod_sql = PRODUCTOS_PARQUET.as_posix()
    prec_sql = PRECIOS_PARQUET.as_posix()

    if PRECIOS_CORTES_PARQUET.exists():
        cortes_sql = PRECIOS_CORTES_PARQUET.as_posix()
        n_cortes = con.execute(f"SELECT COUNT(*) FROM '{cortes_sql}'").fetchone()[0]
    else:
        n_cortes = 0

    # 1. Panorama general sobre precios.parquet
    (
        n_reg_precios,
        total_sucursales,
        total_cadenas,
        pct_promo_global,
    ) = con.execute(f"""
        SELECT
            COUNT(*),
            COUNT(DISTINCT suc_key),
            COUNT(DISTINCT TRIM(bandera)) FILTER (WHERE bandera IS NOT NULL AND TRIM(bandera) != ''),
            ROUND(AVG(CASE WHEN promo1 IS NOT NULL OR promo2 IS NOT NULL THEN 1.0 ELSE 0.0 END) * 100, 1)
        FROM '{prec_sql}'
    """).fetchone()

    total_registros = (n_reg_precios or 0) + (n_cortes or 0)

    # 2. Métricas globales de brecha sobre productos bien comparables (sin outliers extremos)
    (
        n_comparables,
        brecha_mediana_pct,
        brecha_promedio_pct,
        ahorro_mediano_pct,
    ) = con.execute(f"""
        SELECT
            COUNT(*),
            ROUND(MEDIAN((precio_max - precio_min) / precio_min * 100), 1),
            ROUND(AVG((precio_max - precio_min) / precio_min * 100), 1),
            ROUND(MEDIAN((precio_mediana - precio_min) / precio_mediana * 100), 1)
        FROM '{prod_sql}'
        WHERE categoria != 'otros'
          AND (ean LIKE 'corte-%' OR NOT (ean LIKE '0%' OR ean LIKE '2%'))
          AND n_cadenas >= 5
          AND n_sucursales >= 20
          AND precio_min > 0
          AND precio_mediana > 0
          AND precio_max <= precio_mediana * {RATIO_MAXIMO_MEDIANA}
    """).fetchone()

    # 3. Estadísticas por categoría (las 16 categorías clasificadas)
    cat_rows = con.execute(f"""
        WITH base AS (
            SELECT
                categoria,
                ean,
                n_cadenas,
                n_sucursales,
                precio_min,
                precio_mediana,
                precio_max,
                CASE
                    WHEN (ean LIKE 'corte-%' OR NOT (ean LIKE '0%' OR ean LIKE '2%'))
                     AND n_cadenas >= CASE
                         WHEN categoria IN ('electro', 'bazar', 'textil', 'construccion', 'carne_fresca')
                         THEN 2 ELSE 3 END
                     AND precio_min > 0
                     AND precio_mediana > 0
                     AND precio_max <= precio_mediana * {RATIO_MAXIMO_MEDIANA}
                    THEN 1 ELSE 0
                END AS comparable
            FROM '{prod_sql}'
            WHERE categoria != 'otros'
        )
        SELECT
            categoria,
            COUNT(*) AS productos_relevados,
            SUM(comparable) AS productos_comparables,
            ROUND(MEDIAN(precio_min) FILTER (WHERE comparable = 1), 0) AS precio_min_mediano,
            ROUND(MEDIAN(precio_mediana) FILTER (WHERE comparable = 1), 0) AS precio_mediana_tipico,
            ROUND(MEDIAN((precio_max - precio_min) / precio_min * 100) FILTER (WHERE comparable = 1), 1) AS brecha_mediana_pct,
            ROUND(AVG((precio_max - precio_min) / precio_min * 100) FILTER (WHERE comparable = 1), 1) AS brecha_promedio_pct,
            ROUND(AVG(n_sucursales) FILTER (WHERE comparable = 1), 1) AS suc_prom
        FROM base
        GROUP BY categoria
        ORDER BY productos_relevados DESC
    """).fetchall()

    por_categoria = []
    por_categoria_csv = []
    for (
        cat_slug, n_rel, n_comp, pmin_med, pmed_tip, b_med, b_prom, suc_prom
    ) in cat_rows:
        nombre = nombres_categoria.get(cat_slug, cat_slug.title())
        por_categoria.append({
            "slug": cat_slug,
            "nombre": nombre,
            "productos_relevados": int(n_rel or 0),
            "productos_relevados_fmt": _fmt_entero(n_rel or 0),
            "productos_comparables": int(n_comp or 0),
            "productos_comparables_fmt": _fmt_entero(n_comp or 0),
            "precio_min_mediano_ars": float(pmin_med) if pmin_med is not None else None,
            "precio_min_mediano_fmt": _fmt_ars(pmin_med),
            "precio_mediana_tipico_ars": float(pmed_tip) if pmed_tip is not None else None,
            "precio_mediana_tipico_fmt": _fmt_ars(pmed_tip),
            "brecha_mediana_pct": float(b_med) if b_med is not None else None,
            "brecha_mediana_fmt": _fmt_pct(b_med),
            "brecha_promedio_pct": float(b_prom) if b_prom is not None else None,
            "brecha_promedio_fmt": _fmt_pct(b_prom),
            "sucursales_promedio": float(suc_prom) if suc_prom is not None else None,
            "url": f"/precios/{cat_slug}/",
        })
        por_categoria_csv.append({
            "fecha_relevamiento": fecha_iso,
            "categoria_slug": cat_slug,
            "categoria": nombre,
            "productos_relevados": int(n_rel or 0),
            "productos_comparables": int(n_comp or 0),
            "precio_min_mediano_ars": round(pmin_med) if pmin_med is not None else "",
            "precio_mediana_tipico_ars": round(pmed_tip) if pmed_tip is not None else "",
            "brecha_mediana_pct": b_med if b_med is not None else "",
            "brecha_promedio_pct": b_prom if b_prom is not None else "",
            "sucursales_promedio_por_producto": suc_prom if suc_prom is not None else "",
            "fuente": FUENTE_CORTO,
        })

    # 4. Canasta de referencia nacional y mapa normalizado de provincias ISO
    con.execute("DROP TABLE IF EXISTS _stats_ref")
    con.execute("DROP TABLE IF EXISTS _stats_prov_map")
    con.execute(f"""
        CREATE TEMP TABLE _stats_ref AS
        SELECT ean, precio_mediana
        FROM '{prod_sql}'
        WHERE categoria != 'otros'
          AND NOT (ean LIKE '0%' OR ean LIKE '2%')
          AND n_cadenas >= 5
          AND n_sucursales >= 50
          AND precio_mediana > 0
    """)
    n_canasta_ref = con.execute("SELECT COUNT(*) FROM _stats_ref").fetchone()[0]

    con.execute("DROP TABLE IF EXISTS _stats_prov_map")
    con.execute("CREATE TEMP TABLE _stats_prov_map (provincia VARCHAR, iso VARCHAR)")
    prov_raw_vals = con.execute(
        f"SELECT DISTINCT provincia FROM '{prec_sql}' WHERE provincia IS NOT NULL"
    ).fetchall()
    prov_map_rows = []
    for (prov_raw,) in prov_raw_vals:
        iso = iso_provincia(prov_raw)
        if iso:
            prov_map_rows.append((prov_raw, iso))
    if prov_map_rows:
        con.executemany("INSERT INTO _stats_prov_map VALUES (?, ?)", prov_map_rows)

    # 4a. Estadísticas por provincia (cobertura + índice relativo a mediana nacional)
    loc_por_prov: dict[str, int] = {}
    for loc in localidades:
        loc_por_prov[loc["iso"]] = loc_por_prov.get(loc["iso"], 0) + 1

    prov_cov = con.execute(f"""
        SELECT
            m.iso,
            COUNT(DISTINCT p.suc_key) AS sucursales,
            COUNT(DISTINCT TRIM(p.bandera)) FILTER (WHERE p.bandera IS NOT NULL AND TRIM(p.bandera) != '') AS cadenas,
            COUNT(DISTINCT p.ean) AS productos_totales,
            ROUND(AVG(CASE WHEN p.promo1 IS NOT NULL OR p.promo2 IS NOT NULL THEN 1.0 ELSE 0.0 END) * 100, 1) AS pct_promo
        FROM '{prec_sql}' p
        JOIN _stats_prov_map m ON p.provincia = m.provincia
        GROUP BY 1
    """).fetchall()

    prov_idx_rows = con.execute(f"""
        WITH prov_prod AS (
            SELECT
                m.iso,
                p.ean,
                MEDIAN(p.precio_lista) AS p_med,
                r.precio_mediana AS nac_med
            FROM '{prec_sql}' p
            JOIN _stats_prov_map m ON p.provincia = m.provincia
            JOIN _stats_ref r ON p.ean = r.ean
            WHERE p.precio_lista > 0
              AND p.precio_lista >= r.precio_mediana * 0.5
              AND p.precio_lista <= r.precio_mediana * {RATIO_MAXIMO_MEDIANA}
            GROUP BY 1, 2, 4
        )
        SELECT
            iso,
            COUNT(*) AS productos_comparados,
            ROUND(MEDIAN(p_med / nac_med) * 100, 1) AS indice_mediano,
            ROUND(AVG(p_med / nac_med) * 100, 1) AS indice_promedio
        FROM prov_prod
        GROUP BY 1
    """).fetchall()

    prov_cov_map: dict[str, dict] = {
        iso: {
            "sucursales": int(suc or 0),
            "cadenas": int(cad or 0),
            "productos_totales": int(prods or 0),
            "pct_promo": float(pct_p) if pct_p is not None else 0.0,
        }
        for iso, suc, cad, prods, pct_p in prov_cov
    }

    prov_idx_map: dict[str, dict] = {
        iso: {
            "productos_comparados": int(n_comp or 0),
            "indice_mediano": float(idx_med) if idx_med is not None else None,
            "indice_promedio": float(idx_avg) if idx_avg is not None else None,
        }
        for iso, n_comp, idx_med, idx_avg in prov_idx_rows
    }

    por_provincia = []
    por_provincia_csv = []
    for iso, nombre in PROVINCIAS.items():
        cov = prov_cov_map.get(iso)
        if not cov:
            continue
        idx = prov_idx_map.get(iso, {})
        indice = idx.get("indice_mediano")
        dif = round(indice - 100.0, 1) if indice is not None else None
        if dif is None:
            dif_fmt = "—"
        elif dif > 0:
            dif_fmt = "+" + _fmt_num(dif) + "%"
        else:
            dif_fmt = _fmt_num(dif) + "%"
        n_loc = loc_por_prov.get(iso, 0)
        por_provincia.append({
            "iso": iso,
            "provincia": nombre,
            "slug": slug_provincia(iso),
            "sucursales": cov["sucursales"],
            "sucursales_fmt": _fmt_entero(cov["sucursales"]),
            "localidades": n_loc,
            "cadenas": cov["cadenas"],
            "productos_totales": cov["productos_totales"],
            "productos_comparados": idx.get("productos_comparados", 0),
            "productos_comparados_fmt": _fmt_entero(idx.get("productos_comparados", 0)),
            "indice_precio_nacional": indice,
            "indice_fmt": _fmt_num(indice),
            "diferencia_vs_nacional_pct": dif,
            "diferencia_fmt": dif_fmt,
            "pct_con_promo": cov["pct_promo"],
            "pct_con_promo_fmt": _fmt_pct(cov["pct_promo"]),
            "url": f"/precios/zona/{slug_provincia(iso)}/",
        })

    # Ordenar por índice de menor a mayor (las provincias más económicas primero)
    por_provincia.sort(key=lambda r: (
        r["indice_precio_nacional"] if r["indice_precio_nacional"] is not None else 9999.0,
        r["provincia"],
    ))
    for r in por_provincia:
        por_provincia_csv.append({
            "fecha_relevamiento": fecha_iso,
            "provincia_iso": r["iso"],
            "provincia": r["provincia"],
            "sucursales": r["sucursales"],
            "localidades": r["localidades"],
            "cadenas": r["cadenas"],
            "productos_totales": r["productos_totales"],
            "productos_comparados_canasta_nacional": r["productos_comparados"],
            "indice_precio_vs_mediana_nacional": r["indice_precio_nacional"] if r["indice_precio_nacional"] is not None else "",
            "diferencia_vs_nacional_pct": r["diferencia_vs_nacional_pct"] if r["diferencia_vs_nacional_pct"] is not None else "",
            "pct_ofertas_con_promo": r["pct_con_promo"],
            "fuente": FUENTE_CORTO,
        })

    # 4b. Estadísticas por cadena / bandera
    cad_cov = con.execute(f"""
        SELECT
            TRIM(p.bandera) AS bandera,
            ANY_VALUE(TRIM(p.razon_social)) AS razon_social,
            ANY_VALUE(TRIM(p.tipo)) AS tipo,
            COUNT(DISTINCT p.suc_key) AS sucursales,
            COUNT(DISTINCT m.iso) AS provincias,
            COUNT(DISTINCT p.ean) AS productos_totales,
            ROUND(AVG(CASE WHEN p.promo1 IS NOT NULL OR p.promo2 IS NOT NULL THEN 1.0 ELSE 0.0 END) * 100, 1) AS pct_promo
        FROM '{prec_sql}' p
        LEFT JOIN _stats_prov_map m ON p.provincia = m.provincia
        WHERE p.bandera IS NOT NULL AND TRIM(p.bandera) != ''
        GROUP BY 1
    """).fetchall()

    cad_idx_rows = con.execute(f"""
        WITH cad_prod AS (
            SELECT
                TRIM(p.bandera) AS bandera,
                p.ean,
                MEDIAN(p.precio_lista) AS c_med,
                r.precio_mediana AS nac_med
            FROM '{prec_sql}' p
            JOIN _stats_ref r ON p.ean = r.ean
            WHERE p.precio_lista > 0
              AND p.bandera IS NOT NULL
              AND TRIM(p.bandera) != ''
              AND p.precio_lista >= r.precio_mediana * 0.5
              AND p.precio_lista <= r.precio_mediana * {RATIO_MAXIMO_MEDIANA}
            GROUP BY 1, 2, 4
        )
        SELECT
            bandera,
            COUNT(*) AS productos_comparados,
            ROUND(MEDIAN(c_med / nac_med) * 100, 1) AS indice_mediano,
            ROUND(AVG(CASE WHEN c_med < nac_med THEN 1.0 ELSE 0.0 END) * 100, 1) AS pct_bajo_mediana
        FROM cad_prod
        GROUP BY 1
    """).fetchall()

    cad_idx_map = {
        bandera: {
            "productos_comparados": int(n_comp or 0),
            "indice_mediano": float(idx_med) if idx_med is not None else None,
            "pct_bajo_mediana": float(pct_bm) if pct_bm is not None else None,
        }
        for bandera, n_comp, idx_med, pct_bm in cad_idx_rows
    }

    por_cadena = []
    por_cadena_csv = []
    for bandera, razon, tipo, suc, provs, prods, pct_p in cad_cov:
        idx = cad_idx_map.get(bandera, {})
        n_comp = idx.get("productos_comparados", 0)
        indice = idx.get("indice_mediano")
        pct_bm = idx.get("pct_bajo_mediana")
        tipo_limpio = (tipo or "").strip().title()
        por_cadena.append({
            "bandera": bandera,
            "razon_social": (razon or "").strip(),
            "tipo": tipo_limpio,
            "sucursales": int(suc or 0),
            "sucursales_fmt": _fmt_entero(suc or 0),
            "provincias": int(provs or 0),
            "productos_totales": int(prods or 0),
            "productos_totales_fmt": _fmt_entero(prods or 0),
            "productos_comparados": n_comp,
            "productos_comparados_fmt": _fmt_entero(n_comp),
            "indice_precio_nacional": indice,
            "indice_fmt": _fmt_num(indice),
            "pct_bajo_mediana": pct_bm,
            "pct_bajo_mediana_fmt": _fmt_pct(pct_bm),
            "pct_con_promo": float(pct_p) if pct_p is not None else 0.0,
            "pct_con_promo_fmt": _fmt_pct(pct_p),
        })

    por_cadena.sort(key=lambda r: (
        0 if r["productos_comparados"] >= 200 else 1,
        r["indice_precio_nacional"] if r["indice_precio_nacional"] is not None else 9999.0,
        -r["sucursales"],
    ))
    for r in por_cadena:
        por_cadena_csv.append({
            "fecha_relevamiento": fecha_iso,
            "bandera": r["bandera"],
            "razon_social": r["razon_social"],
            "tipo_comercio": r["tipo"],
            "sucursales": r["sucursales"],
            "provincias": r["provincias"],
            "productos_totales": r["productos_totales"],
            "productos_comparados_canasta_nacional": r["productos_comparados"],
            "indice_precio_vs_mediana_nacional": r["indice_precio_nacional"] if r["indice_precio_nacional"] is not None else "",
            "pct_productos_bajo_mediana_nacional": r["pct_bajo_mediana"] if r["pct_bajo_mediana"] is not None else "",
            "pct_ofertas_con_promo": r["pct_con_promo"],
            "fuente": FUENTE_CORTO,
        })

    con.execute("DROP TABLE IF EXISTS _stats_ref")
    con.execute("DROP TABLE IF EXISTS _stats_prov_map")

    # 5. Top 500 brechas de precios (productos ampliamente comparables y sin outliers extremos)
    top_brechas_rows = con.execute(f"""
        SELECT
            ean,
            nombre,
            COALESCE(marca_limpia, marca, '') AS marca,
            categoria,
            n_cadenas,
            n_sucursales,
            precio_min,
            precio_mediana,
            precio_max,
            (precio_max - precio_min) AS brecha_ars,
            ROUND((precio_max - precio_min) / precio_min * 100, 1) AS brecha_pct,
            ROUND((precio_mediana - precio_min) / precio_mediana * 100, 1) AS ahorro_med_pct,
            COALESCE(mejor_bandera, '') AS mejor_bandera,
            COALESCE(mejor_localidad, '') AS mejor_localidad
        FROM '{prod_sql}'
        WHERE categoria != 'otros'
          AND (ean LIKE 'corte-%' OR NOT (ean LIKE '0%' OR ean LIKE '2%'))
          AND n_cadenas >= 5
          AND n_sucursales >= 20
          AND precio_min > 0
          AND precio_mediana > 0
          AND precio_max <= precio_mediana * {RATIO_MAXIMO_MEDIANA}
        ORDER BY brecha_pct DESC, n_sucursales DESC
        LIMIT 500
    """).fetchall()

    top_brechas = []
    top_brechas_csv = []
    for (
        ean, nombre, marca, cat_slug, n_cad, n_suc,
        pmin, pmed, pmax, brecha_ars, brecha_pct, ahorro_pct,
        mejor_bandera, mejor_loc
    ) in top_brechas_rows:
        cat_nombre = nombres_categoria.get(cat_slug, cat_slug.title())
        tiene_ficha = ean in seleccion_eans
        ruta_ficha = f"/precios/producto/{ean}/" if tiene_ficha else ""
        url_abs = f"{base_url}{ruta_ficha}" if tiene_ficha else f"{base_url}/precios/{cat_slug}/"
        item = {
            "ean": ean,
            "producto": nombre.strip().title(),
            "marca": marca.strip().title(),
            "categoria_slug": cat_slug,
            "categoria": cat_nombre,
            "n_cadenas": int(n_cad or 0),
            "n_sucursales": int(n_suc or 0),
            "precio_min_ars": round(pmin, 2),
            "precio_min_fmt": _fmt_ars(pmin),
            "precio_mediana_ars": round(pmed, 2),
            "precio_mediana_fmt": _fmt_ars(pmed),
            "precio_max_ars": round(pmax, 2),
            "precio_max_fmt": _fmt_ars(pmax),
            "brecha_ars": round(brecha_ars, 2),
            "brecha_ars_fmt": _fmt_ars(brecha_ars),
            "brecha_pct": float(brecha_pct),
            "brecha_pct_fmt": _fmt_pct(brecha_pct),
            "ahorro_vs_mediana_pct": float(ahorro_pct),
            "ahorro_vs_mediana_fmt": _fmt_pct(ahorro_pct),
            "cadena_mas_barata": mejor_bandera.strip(),
            "localidad_mas_barata": mejor_loc.strip().title(),
            "ruta": ruta_ficha,
            "url": url_abs,
        }
        top_brechas.append(item)
        top_brechas_csv.append({
            "fecha_relevamiento": fecha_iso,
            "ean": ean,
            "producto": item["producto"],
            "marca": item["marca"],
            "categoria": cat_nombre,
            "n_cadenas": item["n_cadenas"],
            "n_sucursales": item["n_sucursales"],
            "precio_min_ars": item["precio_min_ars"],
            "precio_mediana_ars": item["precio_mediana_ars"],
            "precio_max_ars": item["precio_max_ars"],
            "brecha_ars": item["brecha_ars"],
            "brecha_min_max_pct": item["brecha_pct"],
            "ahorro_vs_mediana_pct": item["ahorro_vs_mediana_pct"],
            "cadena_mas_barata": item["cadena_mas_barata"],
            "localidad_mas_barata": item["localidad_mas_barata"],
            "url_menorprecio": url_abs,
            "fuente": FUENTE_CORTO,
        })

    # 6. Canasta de los 1.000 productos de consumo masivo con mayor cobertura en el país
    cats_sql = ", ".join(f"'{c}'" for c in CATEGORIAS_CANASTA)
    canasta_rows = con.execute(f"""
        SELECT
            ean,
            nombre,
            COALESCE(marca_limpia, marca, '') AS marca,
            categoria,
            n_cadenas,
            n_sucursales,
            precio_min,
            precio_mediana,
            precio_max,
            ROUND((precio_max - precio_min) / precio_min * 100, 1) AS brecha_pct,
            COALESCE(mejor_bandera, '') AS mejor_bandera,
            COALESCE(mejor_localidad, '') AS mejor_localidad
        FROM '{prod_sql}'
        WHERE categoria IN ({cats_sql})
          AND (ean LIKE 'corte-%' OR NOT (ean LIKE '0%' OR ean LIKE '2%'))
          AND n_cadenas >= 3
          AND precio_min > 0
          AND precio_mediana > 0
          AND precio_max <= precio_mediana * {RATIO_MAXIMO_MEDIANA}
        ORDER BY n_sucursales DESC, n_cadenas DESC, precio_min ASC
        LIMIT 1000
    """).fetchall()

    canasta_csv = []
    canasta_preview = []
    for (
        ean, nombre, marca, cat_slug, n_cad, n_suc,
        pmin, pmed, pmax, brecha_pct, mejor_bandera, mejor_loc
    ) in canasta_rows:
        cat_nombre = nombres_categoria.get(cat_slug, cat_slug.title())
        tiene_ficha = ean in seleccion_eans
        ruta_ficha = f"/precios/producto/{ean}/" if tiene_ficha else ""
        url_abs = f"{base_url}{ruta_ficha}" if tiene_ficha else f"{base_url}/precios/{cat_slug}/"
        row_csv = {
            "fecha_relevamiento": fecha_iso,
            "ean": ean,
            "producto": nombre.strip().title(),
            "marca": marca.strip().title(),
            "categoria": cat_nombre,
            "n_cadenas": int(n_cad or 0),
            "n_sucursales": int(n_suc or 0),
            "precio_min_ars": round(pmin, 2),
            "precio_mediana_ars": round(pmed, 2),
            "precio_max_ars": round(pmax, 2),
            "brecha_min_max_pct": float(brecha_pct),
            "cadena_mas_barata": mejor_bandera.strip(),
            "localidad_mas_barata": mejor_loc.strip().title(),
            "url_menorprecio": url_abs,
            "fuente": FUENTE_CORTO,
        }
        canasta_csv.append(row_csv)
        if len(canasta_preview) < 15:
            canasta_preview.append({
                "ean": ean,
                "producto": row_csv["producto"],
                "marca": row_csv["marca"],
                "categoria": cat_nombre,
                "n_cadenas": row_csv["n_cadenas"],
                "n_sucursales": row_csv["n_sucursales"],
                "precio_min_fmt": _fmt_ars(pmin),
                "precio_mediana_fmt": _fmt_ars(pmed),
                "precio_max_fmt": _fmt_ars(pmax),
                "brecha_pct_fmt": _fmt_pct(brecha_pct),
                "ruta": ruta_ficha,
            })

    # 7. Armar panorama y escribir archivos públicos descargables
    panorama = {
        "fecha_relevamiento": fecha_iso,
        "fecha_larga": fecha_larga,
        "anio": fecha.year,
        "total_registros": int(total_registros),
        "total_registros_fmt": _fmt_entero(total_registros),
        "total_productos": len(productos),
        "total_productos_fmt": _fmt_entero(len(productos)),
        "productos_comparables": int(n_comparables or 0),
        "productos_comparables_fmt": _fmt_entero(n_comparables or 0),
        "productos_canasta_referencia": int(n_canasta_ref or 0),
        "productos_canasta_referencia_fmt": _fmt_entero(n_canasta_ref or 0),
        "total_sucursales": int(total_sucursales or 0),
        "total_sucursales_fmt": _fmt_entero(total_sucursales or 0),
        "total_cadenas": int(total_cadenas or 0),
        "total_localidades": len(localidades),
        "total_localidades_fmt": _fmt_entero(len(localidades)),
        "total_provincias": len(por_provincia),
        "brecha_mediana_pct": float(brecha_mediana_pct or 0),
        "brecha_mediana_fmt": _fmt_pct(brecha_mediana_pct),
        "brecha_promedio_pct": float(brecha_promedio_pct or 0),
        "brecha_promedio_fmt": _fmt_pct(brecha_promedio_pct),
        "ahorro_mediano_pct": float(ahorro_mediano_pct or 0),
        "ahorro_mediano_fmt": _fmt_pct(ahorro_mediano_pct),
        "pct_registros_con_promo": float(pct_promo_global or 0),
        "pct_registros_con_promo_fmt": _fmt_pct(pct_promo_global),
    }

    cita_prensa = (
        f"Fuente: Menor Precio (menorprecio.com.ar) sobre datos oficiales del "
        f"SEPA — Precios Claros (Secretaría de Comercio de la Nación), "
        f"relevamiento del {fecha_larga}."
    )
    cita_academica = (
        f"Menor Precio ({fecha.year}). Estadísticas de precios de supermercados "
        f"en Argentina — Relevamiento del {fecha_larga}. Elaboración propia sobre "
        f"datos abiertos del SEPA (Precios Claros, Secretaría de Comercio de la "
        f"Nación). Disponible en {base_url}/estadisticas/"
    )

    # Escribir CSVs
    archivos_escritos: list[tuple[str, Path, int]] = []

    p_cat = destino / "estadisticas_categorias.csv"
    sz_cat = _escribir_csv(
        p_cat,
        [
            "fecha_relevamiento", "categoria_slug", "categoria",
            "productos_relevados", "productos_comparables",
            "precio_min_mediano_ars", "precio_mediana_tipico_ars",
            "brecha_mediana_pct", "brecha_promedio_pct",
            "sucursales_promedio_por_producto", "fuente",
        ],
        por_categoria_csv,
    )
    archivos_escritos.append(("estadisticas_categorias.csv", p_cat, sz_cat))

    p_prov = destino / "estadisticas_provincias.csv"
    sz_prov = _escribir_csv(
        p_prov,
        [
            "fecha_relevamiento", "provincia_iso", "provincia", "sucursales",
            "localidades", "cadenas", "productos_totales",
            "productos_comparados_canasta_nacional",
            "indice_precio_vs_mediana_nacional", "diferencia_vs_nacional_pct",
            "pct_ofertas_con_promo", "fuente",
        ],
        por_provincia_csv,
    )
    archivos_escritos.append(("estadisticas_provincias.csv", p_prov, sz_prov))

    p_cad = destino / "estadisticas_cadenas.csv"
    sz_cad = _escribir_csv(
        p_cad,
        [
            "fecha_relevamiento", "bandera", "razon_social", "tipo_comercio",
            "sucursales", "provincias", "productos_totales",
            "productos_comparados_canasta_nacional",
            "indice_precio_vs_mediana_nacional",
            "pct_productos_bajo_mediana_nacional",
            "pct_ofertas_con_promo", "fuente",
        ],
        por_cadena_csv,
    )
    archivos_escritos.append(("estadisticas_cadenas.csv", p_cad, sz_cad))

    p_brechas = destino / "top_brechas_precios.csv"
    sz_brechas = _escribir_csv(
        p_brechas,
        [
            "fecha_relevamiento", "ean", "producto", "marca", "categoria",
            "n_cadenas", "n_sucursales", "precio_min_ars", "precio_mediana_ars",
            "precio_max_ars", "brecha_ars", "brecha_min_max_pct",
            "ahorro_vs_mediana_pct", "cadena_mas_barata",
            "localidad_mas_barata", "url_menorprecio", "fuente",
        ],
        top_brechas_csv,
    )
    archivos_escritos.append(("top_brechas_precios.csv", p_brechas, sz_brechas))

    p_canasta = destino / "canasta_productos_mas_relevados.csv"
    sz_canasta = _escribir_csv(
        p_canasta,
        [
            "fecha_relevamiento", "ean", "producto", "marca", "categoria",
            "n_cadenas", "n_sucursales", "precio_min_ars", "precio_mediana_ars",
            "precio_max_ars", "brecha_min_max_pct", "cadena_mas_barata",
            "localidad_mas_barata", "url_menorprecio", "fuente",
        ],
        canasta_csv,
    )
    archivos_escritos.append(("canasta_productos_mas_relevados.csv", p_canasta, sz_canasta))

    # Escribir resumen.json estructurado
    resumen_payload = {
        "fecha_relevamiento": fecha_iso,
        "fecha_larga": fecha_larga,
        "generado_en": datetime.now().isoformat(timespec="seconds"),
        "fuentes": {
            "elaboracion": {
                "nombre": "Menor Precio",
                "url": base_url,
                "pagina_estadisticas": f"{base_url}/estadisticas/",
                "licencia": "CC BY 4.0",
                "licencia_url": LICENCIA_URL,
            },
            "datos_primarios": {
                "nombre": "SEPA — Precios Claros (Secretaría de Comercio de la Nación)",
                "url": "https://www.preciosclaros.gob.ar/",
                "licencia": "CC BY 2.5 AR",
                "licencia_url": SEPA_LICENCIA_URL,
            },
        },
        "cita_sugerida": {
            "prensa": cita_prensa,
            "academica": cita_academica,
        },
        "metodologia": {
            "rango_sanidad_ars": [50, 5000000],
            "filtro_piso_mediana": 0.5,
            "filtro_techo_mediana_estadisticas": RATIO_MAXIMO_MEDIANA,
            "indice_relativo_base": 100.0,
            "canasta_referencia_criterio": "n_cadenas >= 5 y n_sucursales >= 50",
        },
        "panorama": {
            "total_registros_precios": panorama["total_registros"],
            "total_productos": panorama["total_productos"],
            "productos_comparables": panorama["productos_comparables"],
            "productos_canasta_referencia": panorama["productos_canasta_referencia"],
            "total_sucursales": panorama["total_sucursales"],
            "total_cadenas": panorama["total_cadenas"],
            "total_localidades": panorama["total_localidades"],
            "total_provincias": panorama["total_provincias"],
            "brecha_mediana_pct": panorama["brecha_mediana_pct"],
            "brecha_promedio_pct": panorama["brecha_promedio_pct"],
            "ahorro_mediano_vs_mediana_pct": panorama["ahorro_mediano_pct"],
            "pct_registros_con_promo": panorama["pct_registros_con_promo"],
        },
        "por_categoria": [
            {k: v for k, v in c.items() if not k.endswith("_fmt")}
            for c in por_categoria
        ],
        "por_provincia": [
            {k: v for k, v in p.items() if not k.endswith("_fmt")}
            for p in por_provincia
        ],
        "por_cadena": [
            {k: v for k, v in c.items() if not k.endswith("_fmt")}
            for c in por_cadena
        ],
        "top_brechas_50": [
            {k: v for k, v in b.items() if not k.endswith("_fmt") and k != "ruta"}
            for b in top_brechas[:50]
        ],
    }
    p_json = destino / "resumen.json"
    json_bytes = json.dumps(resumen_payload, ensure_ascii=False, indent=2).encode("utf-8")
    p_json.write_bytes(json_bytes)
    archivos_escritos.append(("resumen.json", p_json, len(json_bytes)))

    # Escribir LEEME con licencia y fuentes
    p_leeme = destino / "LEEME_LICENCIA_Y_FUENTES.txt"
    leeme_bytes = _texto_leeme(fecha, fecha_larga, panorama).encode("utf-8")
    p_leeme.write_bytes(leeme_bytes)
    archivos_escritos.append(("LEEME_LICENCIA_Y_FUENTES.txt", p_leeme, len(leeme_bytes)))

    # Empaquetar todo en un único ZIP listo para prensa, ONGs e investigadores
    p_zip = destino / "menorprecio_estadisticas_completo.zip"
    with zipfile.ZipFile(p_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for nombre_arc, ruta_arc, _ in archivos_escritos:
            zf.write(ruta_arc, arcname=nombre_arc)
    sz_zip = p_zip.stat().st_size

    descargas = [
        {
            "titulo": "Paquete completo (todos los CSV + JSON + metodología)",
            "descripcion": "Ideal para prensa, ONGs, economistas y centros de estudio. Incluye todos los datasets y el archivo de licencia y fuentes.",
            "archivo": "menorprecio_estadisticas_completo.zip",
            "url": "/datos/estadisticas/menorprecio_estadisticas_completo.zip",
            "formato": "ZIP",
            "tamano": _fmt_tamano(sz_zip),
            "filas": "6 archivos",
            "destacado": True,
        },
        {
            "titulo": "Resumen por categoría",
            "descripcion": "Cantidad de productos, precios típicos y brechas mediana y promedio para los 16 rubros.",
            "archivo": "estadisticas_categorias.csv",
            "url": "/datos/estadisticas/estadisticas_categorias.csv",
            "formato": "CSV (Excel)",
            "tamano": _fmt_tamano(sz_cat),
            "filas": f"{len(por_categoria_csv)} categorías",
            "destacado": False,
        },
        {
            "titulo": "Índice de precios por provincia",
            "descripcion": "Cobertura de sucursales/localidades e índice de precios relativo a la mediana nacional (base 100) en las 24 jurisdicciones.",
            "archivo": "estadisticas_provincias.csv",
            "url": "/datos/estadisticas/estadisticas_provincias.csv",
            "formato": "CSV (Excel)",
            "tamano": _fmt_tamano(sz_prov),
            "filas": f"{len(por_provincia_csv)} provincias",
            "destacado": False,
        },
        {
            "titulo": "Comparativa objetiva por cadena",
            "descripcion": "Sucursales, provincias, índice relativo vs. mediana nacional, % de productos por debajo de la mediana y % con promo informada.",
            "archivo": "estadisticas_cadenas.csv",
            "url": "/datos/estadisticas/estadisticas_cadenas.csv",
            "formato": "CSV (Excel)",
            "tamano": _fmt_tamano(sz_cad),
            "filas": f"{len(por_cadena_csv)} cadenas",
            "destacado": False,
        },
        {
            "titulo": "Top 500 brechas de precios",
            "descripcion": "Productos presentes en al menos 5 cadenas y 20 sucursales ordenados de mayor a menor dispersión porcentual.",
            "archivo": "top_brechas_precios.csv",
            "url": "/datos/estadisticas/top_brechas_precios.csv",
            "formato": "CSV (Excel)",
            "tamano": _fmt_tamano(sz_brechas),
            "filas": f"{len(top_brechas_csv)} productos",
            "destacado": False,
        },
        {
            "titulo": "Canasta de los 1.000 productos más relevados",
            "descripcion": "Los 1.000 productos de consumo masivo con mayor cobertura nacional (mínimo, mediana, máximo y brecha) para seguimiento periódico.",
            "archivo": "canasta_productos_mas_relevados.csv",
            "url": "/datos/estadisticas/canasta_productos_mas_relevados.csv",
            "formato": "CSV (Excel)",
            "tamano": _fmt_tamano(sz_canasta),
            "filas": f"{len(canasta_csv)} productos",
            "destacado": False,
        },
        {
            "titulo": "Resumen estructurado para desarrolladores",
            "descripcion": "Métricas completas, metadatos de fuentes y rankings en formato abierto con acceso CORS habilitado.",
            "archivo": "resumen.json",
            "url": "/datos/estadisticas/resumen.json",
            "formato": "JSON",
            "tamano": _fmt_tamano(len(json_bytes)),
            "filas": "API estática",
            "destacado": False,
        },
    ]

    # Schema.org Dataset JSON-LD para Google Dataset Search
    dataset_jsonld = json.dumps({
        "@context": "https://schema.org",
        "@type": "Dataset",
        "name": f"Estadísticas de precios de supermercados en Argentina — {fecha_larga}",
        "description": (
            f"Datos estadísticos abiertos y descargables sobre dispersión de precios, "
            f"rubros, provincias y cadenas de supermercados en Argentina ({panorama['total_productos_fmt']} "
            f"productos en {panorama['total_sucursales_fmt']} sucursales). Elaboración propia de "
            f"Menor Precio sobre datos oficiales del SEPA — Precios Claros."
        ),
        "url": f"{base_url}/estadisticas/",
        "license": LICENCIA_URL,
        "isAccessibleForFree": True,
        "inLanguage": "es-AR",
        "dateModified": fecha_iso,
        "temporalCoverage": fecha_iso,
        "spatialCoverage": {
            "@type": "Place",
            "name": "Argentina",
        },
        "creator": {
            "@type": "Organization",
            "name": "Menor Precio",
            "url": base_url,
        },
        "isBasedOn": {
            "@type": "Dataset",
            "name": "SEPA — Precios Claros (Secretaría de Comercio de la Nación)",
            "url": "https://www.preciosclaros.gob.ar/",
            "license": SEPA_LICENCIA_URL,
        },
        "distribution": [
            {
                "@type": "DataDownload",
                "encodingFormat": "application/zip",
                "contentUrl": f"{base_url}/datos/estadisticas/menorprecio_estadisticas_completo.zip",
            },
            {
                "@type": "DataDownload",
                "encodingFormat": "text/csv",
                "contentUrl": f"{base_url}/datos/estadisticas/estadisticas_categorias.csv",
            },
            {
                "@type": "DataDownload",
                "encodingFormat": "text/csv",
                "contentUrl": f"{base_url}/datos/estadisticas/estadisticas_provincias.csv",
            },
            {
                "@type": "DataDownload",
                "encodingFormat": "text/csv",
                "contentUrl": f"{base_url}/datos/estadisticas/estadisticas_cadenas.csv",
            },
            {
                "@type": "DataDownload",
                "encodingFormat": "text/csv",
                "contentUrl": f"{base_url}/datos/estadisticas/top_brechas_precios.csv",
            },
            {
                "@type": "DataDownload",
                "encodingFormat": "text/csv",
                "contentUrl": f"{base_url}/datos/estadisticas/canasta_productos_mas_relevados.csv",
            },
            {
                "@type": "DataDownload",
                "encodingFormat": "application/json",
                "contentUrl": f"{base_url}/datos/estadisticas/resumen.json",
            },
        ],
    }, ensure_ascii=False)

    # Cadenas con muestra representativa (>= 200 productos comparables) para la tabla visible
    cadenas_visibles = [c for c in por_cadena if c["productos_comparados"] >= 200]

    return {
        "panorama": panorama,
        "descargas": descargas,
        "por_categoria": por_categoria,
        "por_provincia": por_provincia,
        "por_cadena": cadenas_visibles,
        "total_cadenas_csv": len(por_cadena),
        "top_brechas": top_brechas[:25],
        "canasta_preview": canasta_preview,
        "cita_prensa": cita_prensa,
        "cita_academica": cita_academica,
        "licencia_url": LICENCIA_URL,
        "sepa_licencia_url": SEPA_LICENCIA_URL,
        "dataset_jsonld": dataset_jsonld,
    }
