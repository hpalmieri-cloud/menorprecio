"""Genera estadísticas públicas y archivos descargables (CSV, JSON y ZIP).

Todos los archivos se publican bajo licencia CC BY 4.0 con cita obligatoria a
Menor Precio (menorprecio.com.ar) y al SEPA — Precios Claros (Secretaría de
Comercio de la Nación).
"""
from __future__ import annotations

import csv
import io
import json
import shutil
import zipfile
from datetime import date, datetime
from pathlib import Path

import duckdb

from canasta_basica import (
    FACTOR_FAMILIA_TIPO,
    calcular_cba_diaria,
    svg_composicion_cba,
    svg_evolucion_cba,
)
from config import (
    ESTACIONES_SERVICIO,
    HISTORICO_DIR,
    PRECIOS_CORTES_PARQUET,
    PRECIOS_PARQUET,
    PRODUCTOS_PARQUET,
    RATIO_MAXIMO_MEDIANA,
    RATIO_MINIMO_MEDIANA,
)
from historico import (
    actualizar_historico,
    svg_brechas_categorias,
    svg_evolucion_mensual,
    svg_indice_provincias,
)
from ubicaciones import PROVINCIAS, iso_provincia, slug_provincia

FUENTE_CORTO = (
    "Menor Precio (https://menorprecio.com.ar) sobre datos oficiales del "
    "SEPA - Precios Claros (Secretaria de Comercio de la Nacion)"
)
LICENCIA_URL = "https://creativecommons.org/licenses/by/4.0/deed.es"
SEPA_LICENCIA_URL = "https://www.preciosclaros.gob.ar/terminos_y_condiciones.html"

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


def _fmt_ars_signed(v: float | None) -> str:
    if v is None:
        return "—"
    r = round(v)
    if r > 0:
        return "+$" + f"{r:,}".replace(",", ".")
    if r < 0:
        return "-$" + f"{abs(r):,}".replace(",", ".")
    return "$0"


def _fmt_cant(v: float, unidad: str) -> str:
    if abs(v - round(v)) < 1e-6:
        num = f"{round(v)}"
    elif abs(v * 10 - round(v * 10)) < 1e-6:
        num = f"{v:.1f}".replace(".", ",")
    else:
        num = f"{v:.2f}".replace(".", ",")
    return f"{num} {unidad}"


def _fmt_pct_signed(v: float | None, decimales: int = 2) -> str:
    if v is None:
        return "—"
    signo = "+" if v > 0 else ""
    return f"{signo}{v:.{decimales}f}".replace(".", ",") + "%"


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
    estaciones = ", ".join(ESTACIONES_SERVICIO)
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
    Indicadores por rubro (cantidad de productos, precios tipicos y brechas
    robustas P5-P95).
- estadisticas_provincias.csv
    Cobertura (sucursales, localidades, cadenas) e indice de precios relativo
    a la mediana nacional (base 100 = mediana nacional) en supermercados por
    jurisdiccion.
- estadisticas_cadenas.csv
    Cobertura, indice de precios relativo a la mediana nacional, porcentaje
    de productos por debajo de la mediana y porcentaje de ofertas con promo
    (con columna es_estacion_servicio para filtrar formatos).
- top_brechas_precios.csv
    Hasta 500 productos comparables de supermercados (presentes en >= 5
    banderas y >= 30 sucursales) ordenados por brecha robusta P5-P95 (descarta
    el 5% extremo en cada punta para evitar errores de sucursales aisladas).
- canasta_productos_mas_relevados.csv
    Hasta 1.000 productos de consumo masivo con mayor cobertura en sucursales
    del pais (P5, mediana, P95, minimo, maximo y brecha) para seguimiento.
- serie_mensual.csv / serie_mensual.json
    Serie historica de cierres mensuales: indice encadenado (Base 100),
    variacion mensual, acumulado ano calendario y acumulado 12 meses corridos.
- serie_categorias_mensual.csv
    Evolucion mensual por rubro (indice Base 100, variacion mensual y
    acumulados).
- canasta_basica_mensual.csv / canasta_basica.json
    Evolucion mensual en pesos ($) de la Canasta Basica de Alimentos en
    supermercados (valor mediana para 1 adulto equivalente y familia tipo x 3,09).
- canasta_basica_detalle.csv
    Desglose de los 31 rubros alimentarios de referencia con cantidades mensuales,
    precio mediana por kg/litro y subtotal en pesos.
- cierres/cierre_YYYY-MM.json
    Cierre mensual oficial congelado para cada mes cerrado.

METODOLOGIA RESUMIDA
--------------------
- Universo diario: {panorama['total_registros_fmt']} registros de precios,
  {panorama['total_productos_fmt']} productos relevados en
  {panorama['total_sucursales_fmt']} sucursales de {panorama['total_cadenas']}
  cadenas/banderas en {panorama['total_localidades_fmt']} localidades de las
  {panorama['total_provincias']} jurisdicciones del pais.
- Limpieza de atipicos por mediana entre cadenas: en productos presentes en
  >= 3 cadenas, se calcula primero la mediana de cada cadena y luego la
  mediana entre cadenas (para que una cadena con cientos de sucursales no
  arrastre la referencia si carga un precio desactualizado o por unidad vs.
  pack). Se descartan precios fuera de [0,5x ; 2,5x] de esa referencia.
- Exclusion de estaciones de servicio en indicadores de supermercados: para
  comparar exclusivamente supermercados, hipermercados y autoservicios, los
  rankings de brechas e indices provinciales excluyen tiendas de estaciones de
  servicio ({estaciones}).
- Brecha robusta P5-P95: mide la diferencia porcentual entre el percentil 5
  (tramo mas economico) y el percentil 95 (tramo mas caro) de las sucursales
  relevadas, evitando que un error de carga en 1 o 2 sucursales aisladas
  distorsione el ranking. Los CSV incluyen tambien minimo y maximo absolutos.
- Indice de precios relativo (base 100 = mediana nacional): para cada producto
  de la canasta de referencia nacional (>= 5 cadenas y >= 50 sucursales), se
  divide el precio mediano de la provincia o cadena por la mediana nacional del
  mismo producto, y se toma la mediana de esos cocientes multiplicada por 100.
- Promociones: el porcentaje de ofertas con promo refleja unicamente las filas
  donde el comercio informo precio promocional en el archivo oficial del SEPA.
- Canasta Basica de Alimentos en supermercados (valor mediana): utiliza las
  cantidades mensuales de referencia de la CBA del INDEC (Metodologia N 22, GBA,
  1 adulto equivalente y factor 3,09 para familia tipo de 4 personas) valuadas
  al precio mediana por kg o litro informado en supermercados del SEPA. No
  incluye comercios de barrio ni descuentos bancarios, por lo que no reemplaza
  la linea de indigencia oficial del INDEC.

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
    historico_dir: Path = HISTORICO_DIR,
) -> dict:
    """Calcula estadísticas públicas, escribe CSV/JSON/ZIP y devuelve contexto HTML."""
    destino.mkdir(parents=True, exist_ok=True)
    fecha_iso = fecha.isoformat()
    prod_sql = PRODUCTOS_PARQUET.as_posix()
    prec_sql = PRECIOS_PARQUET.as_posix()
    estaciones_sql = ", ".join(f"'{e}'" for e in ESTACIONES_SERVICIO)

    if PRECIOS_CORTES_PARQUET.exists():
        cortes_sql = PRECIOS_CORTES_PARQUET.as_posix()
        n_cortes = con.execute(f"SELECT COUNT(*) FROM '{cortes_sql}'").fetchone()[0]
        fuente_super = (
            f"SELECT ean, TRIM(bandera) AS bandera, precio_lista, localidad, provincia, suc_key "
            f"FROM '{prec_sql}' "
            f"WHERE precio_lista > 0 AND bandera IS NOT NULL AND TRIM(bandera) != '' "
            f"  AND TRIM(bandera) NOT IN ({estaciones_sql}) "
            f"UNION ALL "
            f"SELECT ean, TRIM(bandera) AS bandera, precio_lista, localidad, provincia, suc_key "
            f"FROM '{cortes_sql}' "
            f"WHERE precio_lista > 0 AND bandera IS NOT NULL AND TRIM(bandera) != ''"
        )
    else:
        n_cortes = 0
        fuente_super = (
            f"SELECT ean, TRIM(bandera) AS bandera, precio_lista, localidad, provincia, suc_key "
            f"FROM '{prec_sql}' "
            f"WHERE precio_lista > 0 AND bandera IS NOT NULL AND TRIM(bandera) != '' "
            f"  AND TRIM(bandera) NOT IN ({estaciones_sql})"
        )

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

    # 2. Tabla temporal con distribución robusta P5-P95 por producto (solo supermercados, sin atípicos).
    # Se filtran previamente los productos comparables para mantener el uso de RAM muy por debajo de 1 GB.
    con.execute("SET preserve_insertion_order = false")
    con.execute("DROP TABLE IF EXISTS _stats_super_prod")
    con.execute(f"""
        CREATE TEMP TABLE _stats_super_prod AS
        WITH prod_ok AS (
            SELECT ean, nombre, COALESCE(marca_limpia, marca, '') AS marca,
                   categoria, precio_mediana AS ref_med
            FROM '{prod_sql}'
            WHERE categoria != 'otros'
              AND (ean LIKE 'corte-%' OR NOT (ean LIKE '0%' OR ean LIKE '2%'))
              AND precio_mediana > 0
              AND n_cadenas >= CASE
                  WHEN categoria IN ('electro', 'bazar', 'textil', 'construccion', 'carne_fresca')
                  THEN 2 ELSE 3 END
        )
        SELECT
            a.ean,
            ANY_VALUE(p.nombre) AS nombre,
            ANY_VALUE(p.marca) AS marca,
            ANY_VALUE(p.categoria) AS categoria,
            COUNT(DISTINCT a.bandera) AS n_banderas,
            COUNT(*) AS n_sucursales,
            ROUND(MIN(a.precio_lista), 2) AS precio_min,
            ROUND(QUANTILE_DISC(a.precio_lista, 0.05), 2) AS precio_p05,
            ROUND(QUANTILE_DISC(a.precio_lista, 0.50), 2) AS precio_mediana,
            ROUND(QUANTILE_DISC(a.precio_lista, 0.95), 2) AS precio_p95,
            ROUND(MAX(a.precio_lista), 2) AS precio_max,
            arg_min(a.bandera, a.precio_lista) AS mejor_bandera,
            arg_min(a.localidad, a.precio_lista) AS mejor_localidad,
            arg_max(a.bandera, a.precio_lista) AS max_bandera
        FROM ({fuente_super}) a
        JOIN prod_ok p ON a.ean = p.ean
        WHERE a.precio_lista >= p.ref_med * {RATIO_MINIMO_MEDIANA}
          AND a.precio_lista <= p.ref_med * {RATIO_MAXIMO_MEDIANA}
        GROUP BY a.ean
    """)

    # 2b. Métricas globales de brecha robusta (productos en >= 5 banderas y >= 30 sucursales)
    (
        n_comparables,
        brecha_mediana_pct,
        brecha_promedio_pct,
        ahorro_mediano_pct,
    ) = con.execute("""
        SELECT
            COUNT(*),
            ROUND(MEDIAN((precio_p95 - precio_p05) / NULLIF(precio_p05, 0) * 100), 1),
            ROUND(AVG((precio_p95 - precio_p05) / NULLIF(precio_p05, 0) * 100), 1),
            ROUND(MEDIAN((precio_mediana - precio_p05) / NULLIF(precio_mediana, 0) * 100), 1)
        FROM _stats_super_prod
        WHERE n_banderas >= 5 AND n_sucursales >= 30 AND precio_p05 > 0 AND precio_mediana > 0
    """).fetchone()

    # 3. Estadísticas por categoría (las 16 categorías clasificadas)
    cat_totales = dict(con.execute(f"""
        SELECT categoria, COUNT(*)
        FROM '{prod_sql}'
        WHERE categoria != 'otros'
        GROUP BY 1
    """).fetchall())

    cat_rows = con.execute("""
        SELECT
            categoria,
            COUNT(*) FILTER (
                WHERE n_banderas >= CASE
                    WHEN categoria IN ('electro', 'bazar', 'textil', 'construccion', 'carne_fresca')
                    THEN 2 ELSE 3 END
                  AND precio_p05 > 0
            ) AS productos_comparables,
            ROUND(MEDIAN(precio_p05) FILTER (
                WHERE n_banderas >= CASE
                    WHEN categoria IN ('electro', 'bazar', 'textil', 'construccion', 'carne_fresca')
                    THEN 2 ELSE 3 END
                  AND precio_p05 > 0
            ), 0) AS precio_p05_mediano,
            ROUND(MEDIAN(precio_mediana) FILTER (
                WHERE n_banderas >= CASE
                    WHEN categoria IN ('electro', 'bazar', 'textil', 'construccion', 'carne_fresca')
                    THEN 2 ELSE 3 END
                  AND precio_p05 > 0
            ), 0) AS precio_mediana_tipico,
            ROUND(MEDIAN((precio_p95 - precio_p05) / NULLIF(precio_p05, 0) * 100) FILTER (
                WHERE n_banderas >= CASE
                    WHEN categoria IN ('electro', 'bazar', 'textil', 'construccion', 'carne_fresca')
                    THEN 2 ELSE 3 END
                  AND precio_p05 > 0
            ), 1) AS brecha_mediana_pct,
            ROUND(AVG((precio_p95 - precio_p05) / NULLIF(precio_p05, 0) * 100) FILTER (
                WHERE n_banderas >= CASE
                    WHEN categoria IN ('electro', 'bazar', 'textil', 'construccion', 'carne_fresca')
                    THEN 2 ELSE 3 END
                  AND precio_p05 > 0
            ), 1) AS brecha_promedio_pct,
            ROUND(AVG(n_sucursales) FILTER (
                WHERE n_banderas >= CASE
                    WHEN categoria IN ('electro', 'bazar', 'textil', 'construccion', 'carne_fresca')
                    THEN 2 ELSE 3 END
                  AND precio_p05 > 0
            ), 1) AS suc_prom
        FROM _stats_super_prod
        GROUP BY categoria
    """).fetchall()
    cat_stats_map = {r[0]: r[1:] for r in cat_rows}

    por_categoria = []
    por_categoria_csv = []
    for cat_slug, n_rel in sorted(cat_totales.items(), key=lambda kv: -kv[1]):
        n_comp, p05_med, pmed_tip, b_med, b_prom, suc_prom = cat_stats_map.get(
            cat_slug, (0, None, None, None, None, None)
        )
        nombre = nombres_categoria.get(cat_slug, cat_slug.title())
        por_categoria.append({
            "slug": cat_slug,
            "nombre": nombre,
            "productos_relevados": int(n_rel or 0),
            "productos_relevados_fmt": _fmt_entero(n_rel or 0),
            "productos_comparables": int(n_comp or 0),
            "productos_comparables_fmt": _fmt_entero(n_comp or 0),
            "precio_min_mediano_ars": float(p05_med) if p05_med is not None else None,
            "precio_min_mediano_fmt": _fmt_ars(p05_med),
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
            "precio_p05_mediano_ars": round(p05_med) if p05_med is not None else "",
            "precio_mediana_tipico_ars": round(pmed_tip) if pmed_tip is not None else "",
            "brecha_p05_p95_mediana_pct": b_med if b_med is not None else "",
            "brecha_p05_p95_promedio_pct": b_prom if b_prom is not None else "",
            "sucursales_promedio_por_producto": suc_prom if suc_prom is not None else "",
            "fuente": FUENTE_CORTO,
        })

    # 4. Canasta de referencia nacional y mapa normalizado de provincias ISO
    con.execute("DROP TABLE IF EXISTS _stats_ref")
    con.execute("""
        CREATE TEMP TABLE _stats_ref AS
        SELECT ean, precio_mediana
        FROM _stats_super_prod
        WHERE NOT (ean LIKE 'corte-%')
          AND n_banderas >= 5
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

    # 4a. Estadísticas por provincia (cobertura e índice de supermercados)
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
        WHERE TRIM(p.bandera) NOT IN ({estaciones_sql})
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
              AND TRIM(p.bandera) NOT IN ({estaciones_sql})
              AND p.precio_lista >= r.precio_mediana * {RATIO_MINIMO_MEDIANA}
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

    prov_cov_map = {
        iso: {
            "sucursales": int(suc or 0),
            "cadenas": int(cad or 0),
            "productos_totales": int(prods or 0),
            "pct_promo": float(pct_p) if pct_p is not None else 0.0,
        }
        for iso, suc, cad, prods, pct_p in prov_cov
    }
    prov_idx_map = {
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

    por_provincia.sort(key=lambda r: (
        r["indice_precio_nacional"] if r["indice_precio_nacional"] is not None else 9999.0,
        r["provincia"],
    ))
    for r in por_provincia:
        por_provincia_csv.append({
            "fecha_relevamiento": fecha_iso,
            "provincia_iso": r["iso"],
            "provincia": r["provincia"],
            "sucursales_supermercados": r["sucursales"],
            "localidades": r["localidades"],
            "cadenas": r["cadenas"],
            "productos_totales": r["productos_totales"],
            "productos_comparados_canasta_nacional": r["productos_comparados"],
            "indice_precio_vs_mediana_nacional": r["indice_precio_nacional"] if r["indice_precio_nacional"] is not None else "",
            "diferencia_vs_nacional_pct": r["diferencia_vs_nacional_pct"] if r["diferencia_vs_nacional_pct"] is not None else "",
            "pct_ofertas_con_promo": r["pct_con_promo"],
            "fuente": FUENTE_CORTO,
        })

    # 4b. Estadísticas por cadena / bandera (CSV incluye todas + flag es_estacion_servicio)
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
              AND p.precio_lista >= r.precio_mediana * {RATIO_MINIMO_MEDIANA}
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

    estaciones_set = set(ESTACIONES_SERVICIO)
    por_cadena = []
    por_cadena_csv = []
    for bandera, razon, tipo, suc, provs, prods, pct_p in cad_cov:
        idx = cad_idx_map.get(bandera, {})
        n_comp = idx.get("productos_comparados", 0)
        indice = idx.get("indice_mediano")
        pct_bm = idx.get("pct_bajo_mediana")
        es_est = bandera in estaciones_set
        tipo_limpio = "Estación de servicio" if es_est else (tipo or "").strip().title()
        por_cadena.append({
            "bandera": bandera,
            "razon_social": (razon or "").strip(),
            "tipo": tipo_limpio,
            "es_estacion_servicio": es_est,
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
        1 if r["es_estacion_servicio"] else 0,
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
            "es_estacion_servicio": "si" if r["es_estacion_servicio"] else "no",
            "sucursales": r["sucursales"],
            "provincias": r["provincias"],
            "productos_totales": r["productos_totales"],
            "productos_comparados_canasta_nacional": r["productos_comparados"],
            "indice_precio_vs_mediana_nacional": r["indice_precio_nacional"] if r["indice_precio_nacional"] is not None else "",
            "pct_productos_bajo_mediana_nacional": r["pct_bajo_mediana"] if r["pct_bajo_mediana"] is not None else "",
            "pct_ofertas_con_promo": r["pct_con_promo"],
            "fuente": FUENTE_CORTO,
        })

    # 5. Top 500 brechas robustas P5-P95 (solo supermercados, >= 5 banderas, >= 30 sucursales)
    top_brechas_rows = con.execute("""
        SELECT
            ean,
            nombre,
            marca,
            categoria,
            n_banderas,
            n_sucursales,
            precio_min,
            precio_p05,
            precio_mediana,
            precio_p95,
            precio_max,
            ROUND(precio_p95 - precio_p05, 2) AS brecha_p05_p95_ars,
            ROUND((precio_p95 - precio_p05) / NULLIF(precio_p05, 0) * 100, 1) AS brecha_p05_p95_pct,
            ROUND((precio_max - precio_min) / NULLIF(precio_min, 0) * 100, 1) AS brecha_min_max_pct,
            ROUND((precio_mediana - precio_p05) / NULLIF(precio_mediana, 0) * 100, 1) AS ahorro_med_pct,
            COALESCE(mejor_bandera, '') AS mejor_bandera,
            COALESCE(mejor_localidad, '') AS mejor_localidad,
            COALESCE(max_bandera, '') AS max_bandera
        FROM _stats_super_prod
        WHERE n_banderas >= 5
          AND n_sucursales >= 30
          AND precio_p05 > 0
          AND precio_mediana > 0
        ORDER BY brecha_p05_p95_pct DESC, n_sucursales DESC
        LIMIT 500
    """).fetchall()

    top_brechas = []
    top_brechas_csv = []
    for (
        ean, nombre, marca, cat_slug, n_band, n_suc,
        pmin, p05, pmed, p95, pmax,
        brecha_ars, brecha_p5_95_pct, brecha_mm_pct, ahorro_pct,
        mejor_bandera, mejor_loc, max_bandera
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
            "n_banderas": int(n_band or 0),
            "n_sucursales": int(n_suc or 0),
            "precio_min_ars": float(pmin),
            "precio_p05_ars": float(p05),
            "precio_p05_fmt": _fmt_ars(p05),
            "precio_mediana_ars": float(pmed),
            "precio_mediana_fmt": _fmt_ars(pmed),
            "precio_p95_ars": float(p95),
            "precio_p95_fmt": _fmt_ars(p95),
            "precio_max_ars": float(pmax),
            "brecha_p05_p95_ars": float(brecha_ars),
            "brecha_p05_p95_pct": float(brecha_p5_95_pct),
            "brecha_pct_fmt": _fmt_pct(brecha_p5_95_pct),
            "brecha_min_max_pct": float(brecha_mm_pct),
            "ahorro_vs_mediana_pct": float(ahorro_pct),
            "ahorro_vs_mediana_fmt": _fmt_pct(ahorro_pct),
            "cadena_mas_barata": mejor_bandera.strip(),
            "localidad_mas_barata": mejor_loc.strip().title(),
            "cadena_mas_cara": max_bandera.strip(),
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
            "n_banderas": item["n_banderas"],
            "n_sucursales": item["n_sucursales"],
            "precio_min_ars": item["precio_min_ars"],
            "precio_p05_ars": item["precio_p05_ars"],
            "precio_mediana_ars": item["precio_mediana_ars"],
            "precio_p95_ars": item["precio_p95_ars"],
            "precio_max_ars": item["precio_max_ars"],
            "brecha_p05_p95_ars": item["brecha_p05_p95_ars"],
            "brecha_p05_p95_pct": item["brecha_p05_p95_pct"],
            "brecha_min_max_pct": item["brecha_min_max_pct"],
            "ahorro_p05_vs_mediana_pct": item["ahorro_vs_mediana_pct"],
            "cadena_mas_barata": item["cadena_mas_barata"],
            "localidad_mas_barata": item["localidad_mas_barata"],
            "cadena_mas_cara": item["cadena_mas_cara"],
            "url_menorprecio": url_abs,
            "fuente": FUENTE_CORTO,
        })

    # 6. Canasta de los 1.000 productos de consumo masivo con mayor cobertura en el país
    cats_sql = ", ".join(f"'{c}'" for c in CATEGORIAS_CANASTA)
    canasta_rows = con.execute(f"""
        SELECT
            ean,
            nombre,
            marca,
            categoria,
            n_banderas,
            n_sucursales,
            precio_min,
            precio_p05,
            precio_mediana,
            precio_p95,
            precio_max,
            ROUND((precio_p95 - precio_p05) / NULLIF(precio_p05, 0) * 100, 1) AS brecha_p05_p95_pct,
            COALESCE(mejor_bandera, '') AS mejor_bandera,
            COALESCE(mejor_localidad, '') AS mejor_localidad
        FROM _stats_super_prod
        WHERE categoria IN ({cats_sql})
          AND n_banderas >= 3
          AND precio_p05 > 0
          AND precio_mediana > 0
        ORDER BY n_sucursales DESC, n_banderas DESC, precio_p05 ASC
        LIMIT 1000
    """).fetchall()

    canasta_csv = []
    for (
        ean, nombre, marca, cat_slug, n_band, n_suc,
        pmin, p05, pmed, p95, pmax, brecha_p5_95_pct,
        mejor_bandera, mejor_loc
    ) in canasta_rows:
        cat_nombre = nombres_categoria.get(cat_slug, cat_slug.title())
        tiene_ficha = ean in seleccion_eans
        ruta_ficha = f"/precios/producto/{ean}/" if tiene_ficha else ""
        url_abs = f"{base_url}{ruta_ficha}" if tiene_ficha else f"{base_url}/precios/{cat_slug}/"
        canasta_csv.append({
            "fecha_relevamiento": fecha_iso,
            "ean": ean,
            "producto": nombre.strip().title(),
            "marca": marca.strip().title(),
            "categoria": cat_nombre,
            "n_banderas": int(n_band or 0),
            "n_sucursales": int(n_suc or 0),
            "precio_min_ars": float(pmin),
            "precio_p05_ars": float(p05),
            "precio_mediana_ars": float(pmed),
            "precio_p95_ars": float(p95),
            "precio_max_ars": float(pmax),
            "brecha_p05_p95_pct": float(brecha_p5_95_pct),
            "cadena_mas_barata": mejor_bandera.strip(),
            "localidad_mas_barata": mejor_loc.strip().title(),
            "url_menorprecio": url_abs,
            "fuente": FUENTE_CORTO,
        })

    # 7. Armar panorama, actualizar histórico mensual y liberar tablas temporales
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

    cba_diaria = calcular_cba_diaria(con=con, productos_source=PRODUCTOS_PARQUET)

    hist_raw = actualizar_historico(
        con=con,
        historico_dir=historico_dir,
        fecha=fecha,
        panorama=panorama,
        por_categoria=por_categoria,
        por_provincia=por_provincia,
        por_cadena=por_cadena,
        nombres_categoria=nombres_categoria,
        categorias_canasta=CATEGORIAS_CANASTA,
        canasta_basica=cba_diaria,
    )

    con.execute("DROP TABLE IF EXISTS _stats_ref")
    con.execute("DROP TABLE IF EXISTS _stats_prov_map")
    con.execute("DROP TABLE IF EXISTS _stats_super_prod")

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

    archivos_escritos: list[tuple[str, Path, int]] = []

    p_cat = destino / "estadisticas_categorias.csv"
    sz_cat = _escribir_csv(
        p_cat,
        [
            "fecha_relevamiento", "categoria_slug", "categoria",
            "productos_relevados", "productos_comparables",
            "precio_p05_mediano_ars", "precio_mediana_tipico_ars",
            "brecha_p05_p95_mediana_pct", "brecha_p05_p95_promedio_pct",
            "sucursales_promedio_por_producto", "fuente",
        ],
        por_categoria_csv,
    )
    archivos_escritos.append(("estadisticas_categorias.csv", p_cat, sz_cat))

    p_prov = destino / "estadisticas_provincias.csv"
    sz_prov = _escribir_csv(
        p_prov,
        [
            "fecha_relevamiento", "provincia_iso", "provincia",
            "sucursales_supermercados", "localidades", "cadenas",
            "productos_totales", "productos_comparados_canasta_nacional",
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
            "es_estacion_servicio", "sucursales", "provincias",
            "productos_totales", "productos_comparados_canasta_nacional",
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
            "n_banderas", "n_sucursales", "precio_min_ars", "precio_p05_ars",
            "precio_mediana_ars", "precio_p95_ars", "precio_max_ars",
            "brecha_p05_p95_ars", "brecha_p05_p95_pct", "brecha_min_max_pct",
            "ahorro_p05_vs_mediana_pct", "cadena_mas_barata",
            "localidad_mas_barata", "cadena_mas_cara",
            "url_menorprecio", "fuente",
        ],
        top_brechas_csv,
    )
    archivos_escritos.append(("top_brechas_precios.csv", p_brechas, sz_brechas))

    p_canasta = destino / "canasta_productos_mas_relevados.csv"
    sz_canasta = _escribir_csv(
        p_canasta,
        [
            "fecha_relevamiento", "ean", "producto", "marca", "categoria",
            "n_banderas", "n_sucursales", "precio_min_ars", "precio_p05_ars",
            "precio_mediana_ars", "precio_p95_ars", "precio_max_ars",
            "brecha_p05_p95_pct", "cadena_mas_barata",
            "localidad_mas_barata", "url_menorprecio", "fuente",
        ],
        canasta_csv,
    )
    archivos_escritos.append(("canasta_productos_mas_relevados.csv", p_canasta, sz_canasta))

    # 7b. Exportables históricos: serie mensual, serie por categoría, cierres mensuales y JSON
    serie_cerrada = hist_raw["serie_cerrada"]
    mes_en_curso = hist_raw["mes_en_curso"]
    ultimo_cierre = hist_raw["ultimo_cierre"]

    serie_mensual_csv = []
    serie_categorias_csv = []
    for c in serie_cerrada:
        ng = c["nivel_general"]
        pm = c["panorama_mes"]
        serie_mensual_csv.append({
            "periodo": c["periodo"],
            "anio": c["anio"],
            "mes": c["mes"],
            "estado": "cerrado",
            "dias_relevados": c["dias_relevados"],
            "fecha_desde": c["fecha_desde"],
            "fecha_hasta": c["fecha_hasta"],
            "productos_emparejados": ng["productos_emparejados"] if ng["productos_emparejados"] is not None else "",
            "indice_base_100": ng["indice_base_100"],
            "var_mensual_pct": ng["var_mensual_pct"] if ng["var_mensual_pct"] is not None else "",
            "acum_anio_calendario_pct": ng["acum_anio_calendario_pct"] if ng["acum_anio_calendario_pct"] is not None else "",
            "acum_12m_corridos_pct": ng["acum_12m_corridos_pct"] if ng["acum_12m_corridos_pct"] is not None else "",
            "acum_desde_inicio_pct": ng["acum_desde_inicio_pct"] if ng["acum_desde_inicio_pct"] is not None else "",
            "brecha_p05_p95_mediana_pct": pm.get("brecha_p05_p95_mediana_pct") if pm.get("brecha_p05_p95_mediana_pct") is not None else "",
            "ahorro_p05_vs_mediana_pct": pm.get("ahorro_p05_vs_mediana_pct") if pm.get("ahorro_p05_vs_mediana_pct") is not None else "",
            "pct_registros_con_promo": pm.get("pct_registros_con_promo") if pm.get("pct_registros_con_promo") is not None else "",
            "total_sucursales": pm.get("total_sucursales") or "",
            "total_productos": pm.get("total_productos") or "",
            "fuente": FUENTE_CORTO,
        })
        for cat in c["por_categoria"]:
            serie_categorias_csv.append({
                "periodo": c["periodo"],
                "anio": c["anio"],
                "mes": c["mes"],
                "categoria_slug": cat["slug"],
                "categoria": cat["nombre"],
                "productos_emparejados": cat["productos_emparejados"] if cat["productos_emparejados"] is not None else "",
                "indice_base_100": cat["indice_base_100"] if cat["indice_base_100"] is not None else "",
                "var_mensual_pct": cat["var_mensual_pct"] if cat["var_mensual_pct"] is not None else "",
                "acum_anio_calendario_pct": cat["acum_anio_calendario_pct"] if cat["acum_anio_calendario_pct"] is not None else "",
                "acum_12m_corridos_pct": cat["acum_12m_corridos_pct"] if cat["acum_12m_corridos_pct"] is not None else "",
                "brecha_p05_p95_mediana_pct": cat["brecha_p05_p95_mediana_pct"] if cat["brecha_p05_p95_mediana_pct"] is not None else "",
                "fuente": FUENTE_CORTO,
            })

    if mes_en_curso:
        serie_mensual_csv.append({
            "periodo": mes_en_curso["periodo"],
            "anio": mes_en_curso["anio"],
            "mes": mes_en_curso["mes"],
            "estado": "en_curso_provisorio",
            "dias_relevados": mes_en_curso["dias_relevados"],
            "fecha_desde": mes_en_curso["fecha_desde"],
            "fecha_hasta": mes_en_curso["fecha_hasta"],
            "productos_emparejados": mes_en_curso["productos_emparejados"] if mes_en_curso["productos_emparejados"] is not None else "",
            "indice_base_100": mes_en_curso["indice_base_100"] if mes_en_curso["indice_base_100"] is not None else "",
            "var_mensual_pct": mes_en_curso["var_mensual_pct"] if mes_en_curso["var_mensual_pct"] is not None else "",
            "acum_anio_calendario_pct": mes_en_curso["acum_anio_calendario_pct"] if mes_en_curso["acum_anio_calendario_pct"] is not None else "",
            "acum_12m_corridos_pct": mes_en_curso["acum_12m_corridos_pct"] if mes_en_curso["acum_12m_corridos_pct"] is not None else "",
            "acum_desde_inicio_pct": mes_en_curso["acum_desde_inicio_pct"] if mes_en_curso["acum_desde_inicio_pct"] is not None else "",
            "brecha_p05_p95_mediana_pct": mes_en_curso["brecha_mediana_pct"] if mes_en_curso["brecha_mediana_pct"] is not None else "",
            "ahorro_p05_vs_mediana_pct": mes_en_curso["ahorro_mediano_pct"] if mes_en_curso["ahorro_mediano_pct"] is not None else "",
            "pct_registros_con_promo": mes_en_curso["pct_con_promo"] if mes_en_curso["pct_con_promo"] is not None else "",
            "total_sucursales": mes_en_curso["total_sucursales"] or "",
            "total_productos": mes_en_curso["total_productos"] or "",
            "fuente": FUENTE_CORTO,
        })

    p_serie_csv = destino / "serie_mensual.csv"
    sz_serie_csv = _escribir_csv(
        p_serie_csv,
        [
            "periodo", "anio", "mes", "estado", "dias_relevados", "fecha_desde", "fecha_hasta",
            "productos_emparejados", "indice_base_100", "var_mensual_pct",
            "acum_anio_calendario_pct", "acum_12m_corridos_pct", "acum_desde_inicio_pct",
            "brecha_p05_p95_mediana_pct", "ahorro_p05_vs_mediana_pct", "pct_registros_con_promo",
            "total_sucursales", "total_productos", "fuente",
        ],
        serie_mensual_csv,
    )
    archivos_escritos.append(("serie_mensual.csv", p_serie_csv, sz_serie_csv))

    p_serie_cat_csv = destino / "serie_categorias_mensual.csv"
    sz_serie_cat_csv = _escribir_csv(
        p_serie_cat_csv,
        [
            "periodo", "anio", "mes", "categoria_slug", "categoria",
            "productos_emparejados", "indice_base_100", "var_mensual_pct",
            "acum_anio_calendario_pct", "acum_12m_corridos_pct",
            "brecha_p05_p95_mediana_pct", "fuente",
        ],
        serie_categorias_csv,
    )
    archivos_escritos.append(("serie_categorias_mensual.csv", p_serie_cat_csv, sz_serie_cat_csv))

    cierres_pub_dir = destino / "cierres"
    cierres_pub_dir.mkdir(parents=True, exist_ok=True)
    for viejo in cierres_pub_dir.glob("*.json"):
        try:
            viejo.unlink(missing_ok=True)
        except OSError:
            pass
    for c in serie_cerrada:
        src_c = historico_dir / "cierres" / f"{c['periodo']}.json"
        if src_c.exists():
            dst_c = cierres_pub_dir / f"cierre_{c['periodo']}.json"
            shutil.copyfile(src_c, dst_c)
            archivos_escritos.append((f"cierres/cierre_{c['periodo']}.json", dst_c, dst_c.stat().st_size))

    serie_json_payload = {
        "generado_en": datetime.now().isoformat(timespec="seconds"),
        "fecha_ultimo_relevamiento": fecha_iso,
        "fuente": FUENTE_CORTO,
        "licencia_url": LICENCIA_URL,
        "metodologia": {
            "indice": "Media geométrica recortada P5-P95 (índice de Jevons recortado) encadenada Base 100",
            "canasta_general": "12 rubros de consumo masivo de supermercados emparejados por EAN en meses consecutivos",
            "acum_anio_calendario": "Variación desde diciembre del año calendario anterior",
            "acum_12m_corridos": "Variación interanual frente al mismo mes del año anterior (12 meses corridos)",
            "periodo_base": hist_raw["periodo_base"],
        },
        "resumen_actual": {
            "meses_cerrados": hist_raw["meses_cerrados"],
            "meses_con_variacion": hist_raw["meses_con_variacion"],
            "ultimo_cierre": {
                "periodo": ultimo_cierre["periodo"],
                "etiqueta": ultimo_cierre["etiqueta"],
                **ultimo_cierre["nivel_general"],
            } if ultimo_cierre else None,
            "mes_en_curso": mes_en_curso,
        },
        "resumen_anual": hist_raw["resumen_anual"],
        "serie_mensual": [
            {
                "periodo": c["periodo"],
                "anio": c["anio"],
                "mes": c["mes"],
                "etiqueta": c["etiqueta"],
                "estado": c["estado"],
                "dias_relevados": c["dias_relevados"],
                "fecha_desde": c["fecha_desde"],
                "fecha_hasta": c["fecha_hasta"],
                **c["nivel_general"],
                "brecha_p05_p95_mediana_pct": c["panorama_mes"].get("brecha_p05_p95_mediana_pct"),
                "archivo_cierre": f"/datos/estadisticas/cierres/cierre_{c['periodo']}.json",
            }
            for c in serie_cerrada
        ],
        "por_categoria_actual": ultimo_cierre["por_categoria"] if ultimo_cierre else [],
    }
    p_serie_json = destino / "serie_mensual.json"
    serie_json_bytes = json.dumps(serie_json_payload, ensure_ascii=False, indent=2).encode("utf-8")
    p_serie_json.write_bytes(serie_json_bytes)
    archivos_escritos.append(("serie_mensual.json", p_serie_json, len(serie_json_bytes)))

    # 7c. Exportables de Canasta Básica de Alimentos en supermercados (valor mediana en $)
    serie_cba_cerrada = [
        c for c in serie_cerrada if isinstance(c.get("canasta_basica_mes"), dict)
    ]
    cba_mensual_csv = []
    for c in serie_cba_cerrada:
        cb = c["canasta_basica_mes"]
        cba_mensual_csv.append({
            "periodo": c["periodo"],
            "anio": c["anio"],
            "mes": c["mes"],
            "estado": "cerrado",
            "dias_con_cba": cb.get("dias_con_cba", c["dias_relevados"]),
            "fecha_desde": c["fecha_desde"],
            "fecha_hasta": c["fecha_hasta"],
            "items_relevados": cb["items_relevados"],
            "total_adulto_equivalente_ars": cb["total_adulto_equivalente_ars"],
            "total_familia_tipo_ars": cb["total_familia_tipo_ars"],
            "factor_familia_tipo": cb.get("factor_familia_tipo", FACTOR_FAMILIA_TIPO),
            "var_mensual_ars": cb["var_mensual_ars"] if cb.get("var_mensual_ars") is not None else "",
            "var_mensual_pct": cb["var_mensual_pct"] if cb.get("var_mensual_pct") is not None else "",
            "acum_anio_calendario_pct": cb["acum_anio_calendario_pct"] if cb.get("acum_anio_calendario_pct") is not None else "",
            "acum_12m_corridos_pct": cb["acum_12m_corridos_pct"] if cb.get("acum_12m_corridos_pct") is not None else "",
            "acum_desde_inicio_pct": cb["acum_desde_inicio_pct"] if cb.get("acum_desde_inicio_pct") is not None else "",
            "fuente": FUENTE_CORTO,
        })

    cba_mes_curso = (
        mes_en_curso.get("canasta_basica_mes")
        if mes_en_curso and isinstance(mes_en_curso.get("canasta_basica_mes"), dict)
        else None
    )
    if cba_mes_curso:
        cba_mensual_csv.append({
            "periodo": mes_en_curso["periodo"],
            "anio": mes_en_curso["anio"],
            "mes": mes_en_curso["mes"],
            "estado": "en_curso_provisorio",
            "dias_con_cba": cba_mes_curso.get("dias_con_cba", mes_en_curso["dias_relevados"]),
            "fecha_desde": mes_en_curso["fecha_desde"],
            "fecha_hasta": mes_en_curso["fecha_hasta"],
            "items_relevados": cba_mes_curso["items_relevados"],
            "total_adulto_equivalente_ars": cba_mes_curso["total_adulto_equivalente_ars"],
            "total_familia_tipo_ars": cba_mes_curso["total_familia_tipo_ars"],
            "factor_familia_tipo": cba_mes_curso.get("factor_familia_tipo", FACTOR_FAMILIA_TIPO),
            "var_mensual_ars": cba_mes_curso["var_mensual_ars"] if cba_mes_curso.get("var_mensual_ars") is not None else "",
            "var_mensual_pct": cba_mes_curso["var_mensual_pct"] if cba_mes_curso.get("var_mensual_pct") is not None else "",
            "acum_anio_calendario_pct": cba_mes_curso["acum_anio_calendario_pct"] if cba_mes_curso.get("acum_anio_calendario_pct") is not None else "",
            "acum_12m_corridos_pct": cba_mes_curso["acum_12m_corridos_pct"] if cba_mes_curso.get("acum_12m_corridos_pct") is not None else "",
            "acum_desde_inicio_pct": cba_mes_curso["acum_desde_inicio_pct"] if cba_mes_curso.get("acum_desde_inicio_pct") is not None else "",
            "fuente": FUENTE_CORTO,
        })

    p_cba_mensual_csv = destino / "canasta_basica_mensual.csv"
    sz_cba_mensual_csv = _escribir_csv(
        p_cba_mensual_csv,
        [
            "periodo", "anio", "mes", "estado", "dias_con_cba", "fecha_desde", "fecha_hasta",
            "items_relevados", "total_adulto_equivalente_ars", "total_familia_tipo_ars",
            "factor_familia_tipo", "var_mensual_ars", "var_mensual_pct",
            "acum_anio_calendario_pct", "acum_12m_corridos_pct", "acum_desde_inicio_pct",
            "fuente",
        ],
        cba_mensual_csv,
    )
    archivos_escritos.append(("canasta_basica_mensual.csv", p_cba_mensual_csv, sz_cba_mensual_csv))

    cba_items_ordenados = sorted(
        cba_diaria["items"],
        key=lambda it: (-float(it.get("subtotal_ars") or 0.0), it["nombre"]),
    )
    cba_detalle_csv = [
        {
            "fecha_relevamiento": fecha_iso,
            "slug": it["slug"],
            "alimento": it["nombre"],
            "grupo": it["grupo"],
            "cantidad_mensual": it["cantidad_mensual"],
            "unidad": it["unidad"],
            "precio_mediana_unit_ars": it["precio_mediana_unit_ars"] if it["precio_mediana_unit_ars"] is not None else "",
            "subtotal_adulto_equivalente_ars": it["subtotal_ars"],
            "participacion_pct": it["participacion_pct"],
            "productos_relevados": it["productos_relevados"],
            "fuente": FUENTE_CORTO,
        }
        for it in cba_items_ordenados
    ]
    p_cba_detalle_csv = destino / "canasta_basica_detalle.csv"
    sz_cba_detalle_csv = _escribir_csv(
        p_cba_detalle_csv,
        [
            "fecha_relevamiento", "slug", "alimento", "grupo", "cantidad_mensual", "unidad",
            "precio_mediana_unit_ars", "subtotal_adulto_equivalente_ars", "participacion_pct",
            "productos_relevados", "fuente",
        ],
        cba_detalle_csv,
    )
    archivos_escritos.append(("canasta_basica_detalle.csv", p_cba_detalle_csv, sz_cba_detalle_csv))

    cba_json_payload = {
        "generado_en": datetime.now().isoformat(timespec="seconds"),
        "fecha_ultimo_relevamiento": fecha_iso,
        "fuente": FUENTE_CORTO,
        "licencia_url": LICENCIA_URL,
        "metodologia": {
            "referencia_cantidades": cba_diaria["referencia"],
            "factor_familia_tipo": FACTOR_FAMILIA_TIPO,
            "valuacion": "Mediana del precio por kg o litro en supermercados del SEPA (sin comercios de cercanía ni descuentos bancarios)",
            "nota": "Este indicador mide el costo de la canasta en supermercados y no reemplaza ni replica la línea de indigencia oficial del INDEC.",
        },
        "actual": cba_diaria,
        "mes_en_curso": (
            {
                "periodo": mes_en_curso["periodo"],
                "etiqueta": mes_en_curso["etiqueta"],
                "estado": "en_curso",
                **cba_mes_curso,
            }
            if cba_mes_curso
            else None
        ),
        "serie_mensual": [
            {
                "periodo": c["periodo"],
                "anio": c["anio"],
                "mes": c["mes"],
                "etiqueta": c["etiqueta"],
                "estado": "cerrado",
                "fecha_desde": c["fecha_desde"],
                "fecha_hasta": c["fecha_hasta"],
                **c["canasta_basica_mes"],
            }
            for c in serie_cba_cerrada
        ],
    }
    p_cba_json = destino / "canasta_basica.json"
    cba_json_bytes = json.dumps(cba_json_payload, ensure_ascii=False, indent=2).encode("utf-8")
    p_cba_json.write_bytes(cba_json_bytes)
    archivos_escritos.append(("canasta_basica.json", p_cba_json, len(cba_json_bytes)))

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
            "filtro_atipicos_mediana_cadenas": [RATIO_MINIMO_MEDIANA, RATIO_MAXIMO_MEDIANA],
            "brecha_robusta": "percentil 5 vs percentil 95 en supermercados",
            "estaciones_servicio_excluidas_rankings": list(ESTACIONES_SERVICIO),
            "indice_relativo_base": 100.0,
            "canasta_referencia_criterio": "n_banderas >= 5 y n_sucursales >= 50 en supermercados",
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
            "brecha_p05_p95_mediana_pct": panorama["brecha_mediana_pct"],
            "brecha_p05_p95_promedio_pct": panorama["brecha_promedio_pct"],
            "ahorro_p05_vs_mediana_pct": panorama["ahorro_mediano_pct"],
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
        "evolucion_mensual": serie_json_payload["resumen_actual"] | {
            "resumen_anual": hist_raw["resumen_anual"],
            "serie_url": f"{base_url}/datos/estadisticas/serie_mensual.json",
        },
        "canasta_basica_alimentaria": {
            "total_adulto_equivalente_ars": cba_diaria["total_adulto_equivalente_ars"],
            "total_familia_tipo_ars": cba_diaria["total_familia_tipo_ars"],
            "factor_familia_tipo": FACTOR_FAMILIA_TIPO,
            "items_relevados": cba_diaria["items_relevados"],
            "items_totales": cba_diaria["items_totales"],
            "meses_cerrados": len(serie_cba_cerrada),
            "json_url": f"{base_url}/datos/estadisticas/canasta_basica.json",
        },
    }
    p_json = destino / "resumen.json"
    json_bytes = json.dumps(resumen_payload, ensure_ascii=False, indent=2).encode("utf-8")
    p_json.write_bytes(json_bytes)
    archivos_escritos.append(("resumen.json", p_json, len(json_bytes)))

    p_leeme = destino / "LEEME_LICENCIA_Y_FUENTES.txt"
    leeme_bytes = _texto_leeme(fecha, fecha_larga, panorama).encode("utf-8")
    p_leeme.write_bytes(leeme_bytes)
    archivos_escritos.append(("LEEME_LICENCIA_Y_FUENTES.txt", p_leeme, len(leeme_bytes)))

    p_zip = destino / "menorprecio_estadisticas_completo.zip"
    with zipfile.ZipFile(p_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for nombre_arc, ruta_arc, _ in archivos_escritos:
            zf.write(ruta_arc, arcname=nombre_arc)
    sz_zip = p_zip.stat().st_size

    descargas = [
        {
            "titulo": "Paquete completo (todos los CSV + JSON + cierres + metodología)",
            "descripcion": "Ideal para prensa, ONGs, economistas y centros de estudio. Incluye todos los datasets diarios, series mensuales, cierres y licencia.",
            "archivo": "menorprecio_estadisticas_completo.zip",
            "url": "/datos/estadisticas/menorprecio_estadisticas_completo.zip",
            "formato": "ZIP",
            "tamano": _fmt_tamano(sz_zip),
            "filas": f"{len(archivos_escritos)} archivos",
            "destacado": True,
        },
        {
            "titulo": "Serie histórica mensual (cierres y acumulados)",
            "descripcion": "Índice encadenado Base 100, variación mensual, acumulado año calendario y acumulado 12 meses corridos (incluye corte provisorio del mes en curso).",
            "archivo": "serie_mensual.csv",
            "url": "/datos/estadisticas/serie_mensual.csv",
            "formato": "CSV (Excel)",
            "tamano": _fmt_tamano(sz_serie_csv),
            "filas": f"{len(serie_mensual_csv)} períodos",
            "destacado": False,
        },
        {
            "titulo": "Evolución mensual por categoría",
            "descripcion": "Índice Base 100, variación mensual y acumulados año calendario y 12 meses corridos para cada rubro.",
            "archivo": "serie_categorias_mensual.csv",
            "url": "/datos/estadisticas/serie_categorias_mensual.csv",
            "formato": "CSV (Excel)",
            "tamano": _fmt_tamano(sz_serie_cat_csv),
            "filas": f"{len(serie_categorias_csv)} registros",
            "destacado": False,
        },
        {
            "titulo": "Canasta Básica de Alimentos — serie mensual",
            "descripcion": "Evolución mensual en pesos ($) a valor mediana para 1 adulto equivalente y familia tipo de 4 personas (× 3,09), con variaciones.",
            "archivo": "canasta_basica_mensual.csv",
            "url": "/datos/estadisticas/canasta_basica_mensual.csv",
            "formato": "CSV (Excel)",
            "tamano": _fmt_tamano(sz_cba_mensual_csv),
            "filas": f"{len(cba_mensual_csv)} períodos",
            "destacado": False,
        },
        {
            "titulo": "Canasta Básica — detalle de 31 alimentos",
            "descripcion": "Cantidades mensuales de referencia (INDEC), precio mediana actual por kg/L y subtotal en pesos de cada alimento en supermercados.",
            "archivo": "canasta_basica_detalle.csv",
            "url": "/datos/estadisticas/canasta_basica_detalle.csv",
            "formato": "CSV (Excel)",
            "tamano": _fmt_tamano(sz_cba_detalle_csv),
            "filas": f"{len(cba_detalle_csv)} alimentos",
            "destacado": False,
        },
        {
            "titulo": "Canasta Básica en JSON",
            "descripcion": "Valor actual, composición por rubro alimentario y serie mensual completa de la CBA en formato abierto.",
            "archivo": "canasta_basica.json",
            "url": "/datos/estadisticas/canasta_basica.json",
            "formato": "JSON",
            "tamano": _fmt_tamano(len(cba_json_bytes)),
            "filas": "API estática",
            "destacado": False,
        },
        {
            "titulo": "Resumen por categoría",
            "descripcion": "Cantidad de productos, precios típicos y brechas robustas P5–P95 para los 16 rubros.",
            "archivo": "estadisticas_categorias.csv",
            "url": "/datos/estadisticas/estadisticas_categorias.csv",
            "formato": "CSV (Excel)",
            "tamano": _fmt_tamano(sz_cat),
            "filas": f"{len(por_categoria_csv)} categorías",
            "destacado": False,
        },
        {
            "titulo": "Índice de precios por provincia",
            "descripcion": "Cobertura de supermercados e índice de precios relativo a la mediana nacional (base 100) en las 24 jurisdicciones.",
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
            "filas": f"{len(por_cadena_csv)} banderas",
            "destacado": False,
        },
        {
            "titulo": "Top 500 brechas de precios",
            "descripcion": "Productos de supermercados (≥ 5 banderas y ≥ 30 sucursales) ordenados por brecha robusta P5–P95, sin estaciones de servicio ni atípicos.",
            "archivo": "top_brechas_precios.csv",
            "url": "/datos/estadisticas/top_brechas_precios.csv",
            "formato": "CSV (Excel)",
            "tamano": _fmt_tamano(sz_brechas),
            "filas": f"{len(top_brechas_csv)} productos",
            "destacado": False,
        },
        {
            "titulo": "Canasta de los 1.000 productos más relevados",
            "descripcion": "Los 1.000 productos de consumo masivo con mayor cobertura nacional (P5, mediana, P95, mínimo y máximo) para seguimiento periódico.",
            "archivo": "canasta_productos_mas_relevados.csv",
            "url": "/datos/estadisticas/canasta_productos_mas_relevados.csv",
            "formato": "CSV (Excel)",
            "tamano": _fmt_tamano(sz_canasta),
            "filas": f"{len(canasta_csv)} productos",
            "destacado": False,
        },
        {
            "titulo": "Serie mensual en JSON",
            "descripcion": "Cierres mensuales, acumulados anuales e interanuales y resumen por categoría en formato abierto.",
            "archivo": "serie_mensual.json",
            "url": "/datos/estadisticas/serie_mensual.json",
            "formato": "JSON",
            "tamano": _fmt_tamano(len(serie_json_bytes)),
            "filas": "API estática",
            "destacado": False,
        },
        {
            "titulo": "Resumen estructurado para desarrolladores",
            "descripcion": "Métricas completas del relevamiento del día, metadatos de fuentes y rankings en formato abierto con acceso CORS habilitado.",
            "archivo": "resumen.json",
            "url": "/datos/estadisticas/resumen.json",
            "formato": "JSON",
            "tamano": _fmt_tamano(len(json_bytes)),
            "filas": "API estática",
            "destacado": False,
        },
    ]

    fecha_inicio_cov = serie_cerrada[0]["fecha_desde"] if serie_cerrada else (
        mes_en_curso["fecha_desde"] if mes_en_curso else fecha_iso
    )
    temporal_cov = f"{fecha_inicio_cov}/{fecha_iso}" if fecha_inicio_cov != fecha_iso else fecha_iso

    dataset_jsonld = json.dumps({
        "@context": "https://schema.org",
        "@type": "Dataset",
        "name": f"Estadísticas de precios de supermercados en Argentina — {fecha_larga}",
        "description": (
            f"Datos estadísticos abiertos y descargables sobre dispersión de precios, "
            f"cierres mensuales, acumulados, rubros, provincias y cadenas de supermercados en Argentina "
            f"({panorama['total_productos_fmt']} productos en {panorama['total_sucursales_fmt']} sucursales). "
            f"Elaboración propia de Menor Precio sobre datos oficiales del SEPA — Precios Claros."
        ),
        "url": f"{base_url}/estadisticas/",
        "license": LICENCIA_URL,
        "isAccessibleForFree": True,
        "inLanguage": "es-AR",
        "dateModified": fecha_iso,
        "temporalCoverage": temporal_cov,
        "spatialCoverage": {"@type": "Place", "name": "Argentina"},
        "creator": {"@type": "Organization", "name": "Menor Precio", "url": base_url},
        "isBasedOn": {
            "@type": "CreativeWork",
            "name": "SEPA — Precios Claros (Secretaría de Comercio de la Nación)",
            "url": "https://www.preciosclaros.gob.ar/",
            "license": SEPA_LICENCIA_URL,
        },
        "distribution": [
            {"@type": "DataDownload", "encodingFormat": "application/zip",
             "contentUrl": f"{base_url}/datos/estadisticas/menorprecio_estadisticas_completo.zip"},
            {"@type": "DataDownload", "encodingFormat": "text/csv",
             "contentUrl": f"{base_url}/datos/estadisticas/serie_mensual.csv"},
            {"@type": "DataDownload", "encodingFormat": "text/csv",
             "contentUrl": f"{base_url}/datos/estadisticas/serie_categorias_mensual.csv"},
            {"@type": "DataDownload", "encodingFormat": "application/json",
             "contentUrl": f"{base_url}/datos/estadisticas/serie_mensual.json"},
            {"@type": "DataDownload", "encodingFormat": "text/csv",
             "contentUrl": f"{base_url}/datos/estadisticas/canasta_basica_mensual.csv"},
            {"@type": "DataDownload", "encodingFormat": "text/csv",
             "contentUrl": f"{base_url}/datos/estadisticas/canasta_basica_detalle.csv"},
            {"@type": "DataDownload", "encodingFormat": "application/json",
             "contentUrl": f"{base_url}/datos/estadisticas/canasta_basica.json"},
            {"@type": "DataDownload", "encodingFormat": "text/csv",
             "contentUrl": f"{base_url}/datos/estadisticas/estadisticas_categorias.csv"},
            {"@type": "DataDownload", "encodingFormat": "text/csv",
             "contentUrl": f"{base_url}/datos/estadisticas/estadisticas_provincias.csv"},
            {"@type": "DataDownload", "encodingFormat": "text/csv",
             "contentUrl": f"{base_url}/datos/estadisticas/estadisticas_cadenas.csv"},
            {"@type": "DataDownload", "encodingFormat": "text/csv",
             "contentUrl": f"{base_url}/datos/estadisticas/top_brechas_precios.csv"},
            {"@type": "DataDownload", "encodingFormat": "text/csv",
             "contentUrl": f"{base_url}/datos/estadisticas/canasta_productos_mas_relevados.csv"},
            {"@type": "DataDownload", "encodingFormat": "application/json",
             "contentUrl": f"{base_url}/datos/estadisticas/resumen.json"},
        ],
    }, ensure_ascii=False)

    # En la tabla visible mostramos supermercados/autoservicios con >= 200 productos comparables
    cadenas_visibles = [
        c for c in por_cadena
        if not c["es_estacion_servicio"] and c["productos_comparados"] >= 200
    ]

    # 8. Contexto visual de evolución mensual, cierres y gráficos SVG
    filas_mensuales = []
    if mes_en_curso:
        filas_mensuales.append({
            "periodo": mes_en_curso["periodo"],
            "etiqueta": mes_en_curso["etiqueta"],
            "es_en_curso": True,
            "estado_label": "En curso · provisorio",
            "dias_relevados": mes_en_curso["dias_relevados"],
            "productos_emparejados_fmt": (
                _fmt_entero(mes_en_curso["productos_emparejados"])
                if mes_en_curso["productos_emparejados"] is not None else "—"
            ),
            "indice_fmt": _fmt_num(mes_en_curso["indice_base_100"], 2),
            "var_mensual": mes_en_curso["var_mensual_pct"],
            "var_mensual_fmt": _fmt_pct_signed(mes_en_curso["var_mensual_pct"], 2),
            "acum_anio_calendario": mes_en_curso["acum_anio_calendario_pct"],
            "acum_anio_calendario_fmt": _fmt_pct_signed(mes_en_curso["acum_anio_calendario_pct"], 2),
            "acum_12m_corridos": mes_en_curso["acum_12m_corridos_pct"],
            "acum_12m_corridos_fmt": _fmt_pct_signed(mes_en_curso["acum_12m_corridos_pct"], 2),
            "acum_desde_inicio_fmt": _fmt_pct_signed(mes_en_curso["acum_desde_inicio_pct"], 2),
            "brecha_fmt": _fmt_pct(mes_en_curso["brecha_mediana_pct"], 1),
            "url_cierre": "",
        })

    for c in reversed(serie_cerrada):
        ng = c["nivel_general"]
        pm = c["panorama_mes"]
        filas_mensuales.append({
            "periodo": c["periodo"],
            "etiqueta": c["etiqueta"],
            "es_en_curso": False,
            "estado_label": "Cerrado",
            "dias_relevados": c["dias_relevados"],
            "productos_emparejados_fmt": (
                _fmt_entero(ng["productos_emparejados"])
                if ng["productos_emparejados"] is not None else "—"
            ),
            "indice_fmt": _fmt_num(ng["indice_base_100"], 2),
            "var_mensual": ng["var_mensual_pct"],
            "var_mensual_fmt": _fmt_pct_signed(ng["var_mensual_pct"], 2),
            "acum_anio_calendario": ng["acum_anio_calendario_pct"],
            "acum_anio_calendario_fmt": _fmt_pct_signed(ng["acum_anio_calendario_pct"], 2),
            "acum_12m_corridos": ng["acum_12m_corridos_pct"],
            "acum_12m_corridos_fmt": _fmt_pct_signed(ng["acum_12m_corridos_pct"], 2),
            "acum_desde_inicio_fmt": _fmt_pct_signed(ng["acum_desde_inicio_pct"], 2),
            "brecha_fmt": _fmt_pct(pm.get("brecha_p05_p95_mediana_pct"), 1),
            "url_cierre": f"/datos/estadisticas/cierres/cierre_{c['periodo']}.json",
        })

    resumen_anual_fmt = [
        {
            "anio": a["anio"],
            "meses_cerrados": a["meses_cerrados"],
            "hasta_periodo": a["hasta_periodo"],
            "estado": a["estado"],
            "acum_anio_calendario": a["acum_anio_calendario_pct"],
            "acum_anio_calendario_fmt": _fmt_pct_signed(a["acum_anio_calendario_pct"], 2),
            "acum_desde_inicio_fmt": _fmt_pct_signed(a["acum_desde_inicio_pct"], 2),
            "brecha_fmt": _fmt_pct(a["brecha_mediana_pct"], 1),
        }
        for a in hist_raw["resumen_anual"]
    ]

    evolucion_categorias_fmt = []
    if ultimo_cierre and hist_raw["meses_con_variacion"] >= 1:
        for cat in ultimo_cierre["por_categoria"]:
            if cat.get("indice_base_100") is None and cat.get("var_mensual_pct") is None:
                continue
            evolucion_categorias_fmt.append({
                "slug": cat["slug"],
                "nombre": cat["nombre"],
                "productos_emparejados_fmt": (
                    _fmt_entero(cat["productos_emparejados"])
                    if cat["productos_emparejados"] is not None else "—"
                ),
                "indice_fmt": _fmt_num(cat["indice_base_100"], 2),
                "var_mensual": cat["var_mensual_pct"],
                "var_mensual_fmt": _fmt_pct_signed(cat["var_mensual_pct"], 2),
                "acum_anio_calendario": cat["acum_anio_calendario_pct"],
                "acum_anio_calendario_fmt": _fmt_pct_signed(cat["acum_anio_calendario_pct"], 2),
                "acum_12m_corridos": cat["acum_12m_corridos_pct"],
                "acum_12m_corridos_fmt": _fmt_pct_signed(cat["acum_12m_corridos_pct"], 2),
                "brecha_fmt": _fmt_pct(cat["brecha_p05_p95_mediana_pct"], 1),
            })
        evolucion_categorias_fmt.sort(
            key=lambda r: (
                -(r["var_mensual"] if r["var_mensual"] is not None else -9999.0),
                r["nombre"],
            )
        )

    # Tarjetas KPI de evolución
    if ultimo_cierre:
        ng_u = ultimo_cierre["nivel_general"]
        if ng_u["var_mensual_pct"] is not None:
            kpi_ultimo = {
                "valor": _fmt_pct_signed(ng_u["var_mensual_pct"], 2),
                "detalle": f"{ultimo_cierre['etiqueta']} · Índice {_fmt_num(ng_u['indice_base_100'], 2)}",
                "clase": "var-sube" if ng_u["var_mensual_pct"] > 0 else ("var-baja" if ng_u["var_mensual_pct"] < 0 else ""),
            }
        else:
            kpi_ultimo = {
                "valor": "Base 100",
                "detalle": f"{ultimo_cierre['etiqueta']} ({ultimo_cierre['dias_relevados']} días cerrados)",
                "clase": "",
            }

        if ng_u["acum_anio_calendario_pct"] is not None:
            kpi_anio = {
                "valor": _fmt_pct_signed(ng_u["acum_anio_calendario_pct"], 2),
                "detalle": f"Año {ultimo_cierre['anio']} (desde dic. {ultimo_cierre['anio'] - 1})",
                "clase": "var-sube" if ng_u["acum_anio_calendario_pct"] > 0 else ("var-baja" if ng_u["acum_anio_calendario_pct"] < 0 else ""),
            }
        else:
            kpi_anio = {
                "valor": "—",
                "detalle": f"Arranca en enero {ultimo_cierre['anio'] + 1} (contra cierre dic. {ultimo_cierre['anio']})",
                "clase": "",
            }

        if ng_u["acum_12m_corridos_pct"] is not None:
            kpi_12m = {
                "valor": _fmt_pct_signed(ng_u["acum_12m_corridos_pct"], 2),
                "detalle": f"Interanual a {ultimo_cierre['etiqueta']}",
                "clase": "var-sube" if ng_u["acum_12m_corridos_pct"] > 0 else ("var-baja" if ng_u["acum_12m_corridos_pct"] < 0 else ""),
            }
        else:
            kpi_12m = {
                "valor": "—",
                "detalle": f"Completa a los 12 meses ({hist_raw['meses_con_variacion']}/12 con variación)",
                "clase": "",
            }
    else:
        kpi_ultimo = {
            "valor": "Mes base",
            "detalle": f"{mes_en_curso['etiqueta']} fijará Base 100 al cierre del mes",
            "clase": "",
        }
        kpi_anio = {
            "valor": "—",
            "detalle": f"Comienza en enero {fecha.year + 1} contra cierre de diciembre {fecha.year}",
            "clase": "",
        }
        kpi_12m = {
            "valor": "—",
            "detalle": "Disponible al completar 12 meses cerrados (0/12)",
            "clase": "",
        }

    if mes_en_curso:
        d_txt = "día" if mes_en_curso["dias_relevados"] == 1 else "días"
        if mes_en_curso["var_mensual_pct"] is not None:
            kpi_curso = {
                "valor": _fmt_pct_signed(mes_en_curso["var_mensual_pct"], 2),
                "detalle": f"{mes_en_curso['etiqueta']} ({mes_en_curso['dias_relevados']} {d_txt}) vs. cierre previo",
                "clase": "var-sube" if mes_en_curso["var_mensual_pct"] > 0 else ("var-baja" if mes_en_curso["var_mensual_pct"] < 0 else ""),
            }
        else:
            kpi_curso = {
                "valor": f"{mes_en_curso['dias_relevados']} {d_txt}",
                "detalle": f"{mes_en_curso['etiqueta']} · brecha actual {_fmt_pct(mes_en_curso['brecha_mediana_pct'], 1)}",
                "clase": "",
            }
    else:
        kpi_curso = {
            "valor": "Cerrado",
            "detalle": f"{ultimo_cierre['etiqueta']} cerró hoy con {ultimo_cierre['dias_relevados']} días" if ultimo_cierre else "Al día",
            "clase": "",
        }

    historico_ctx = {
        "meses_cerrados": hist_raw["meses_cerrados"],
        "meses_con_variacion": hist_raw["meses_con_variacion"],
        "periodo_base": hist_raw["periodo_base"],
        "etiqueta_base": hist_raw["etiqueta_base"],
        "etiqueta_ultimo_cierre": ultimo_cierre["etiqueta"] if ultimo_cierre else None,
        "serie_completa_12m": hist_raw["meses_con_variacion"] >= 12,
        "kpi_ultimo": kpi_ultimo,
        "kpi_anio": kpi_anio,
        "kpi_12m": kpi_12m,
        "kpi_curso": kpi_curso,
        "filas_mensuales": filas_mensuales,
        "resumen_anual": resumen_anual_fmt,
        "evolucion_categorias": evolucion_categorias_fmt,
    }

    svg_evolucion = svg_evolucion_mensual(serie_cerrada)
    svg_brechas_cat = svg_brechas_categorias(por_categoria)
    svg_indice_prov = svg_indice_provincias(por_provincia)

    # 9. Contexto HTML de Canasta Básica de Alimentos (valor mediana en $)
    cba_filas_mensuales = []
    if cba_mes_curso:
        cba_filas_mensuales.append({
            "periodo": mes_en_curso["periodo"],
            "etiqueta": mes_en_curso["etiqueta"],
            "es_en_curso": True,
            "estado_label": "En curso · provisorio",
            "dias_con_cba": cba_mes_curso.get("dias_con_cba", mes_en_curso["dias_relevados"]),
            "total_ae_fmt": _fmt_ars(cba_mes_curso["total_adulto_equivalente_ars"]),
            "total_familia_fmt": _fmt_ars(cba_mes_curso["total_familia_tipo_ars"]),
            "var_mensual": cba_mes_curso.get("var_mensual_pct"),
            "var_mensual_fmt": _fmt_pct_signed(cba_mes_curso.get("var_mensual_pct"), 2),
            "var_mensual_ars_fmt": _fmt_ars_signed(cba_mes_curso.get("var_mensual_ars")),
            "acum_anio_calendario": cba_mes_curso.get("acum_anio_calendario_pct"),
            "acum_anio_calendario_fmt": _fmt_pct_signed(cba_mes_curso.get("acum_anio_calendario_pct"), 2),
            "acum_12m_corridos": cba_mes_curso.get("acum_12m_corridos_pct"),
            "acum_12m_corridos_fmt": _fmt_pct_signed(cba_mes_curso.get("acum_12m_corridos_pct"), 2),
        })

    for c in reversed(serie_cba_cerrada):
        cb = c["canasta_basica_mes"]
        cba_filas_mensuales.append({
            "periodo": c["periodo"],
            "etiqueta": c["etiqueta"],
            "es_en_curso": False,
            "estado_label": "Cerrado",
            "dias_con_cba": cb.get("dias_con_cba", c["dias_relevados"]),
            "total_ae_fmt": _fmt_ars(cb["total_adulto_equivalente_ars"]),
            "total_familia_fmt": _fmt_ars(cb["total_familia_tipo_ars"]),
            "var_mensual": cb.get("var_mensual_pct"),
            "var_mensual_fmt": _fmt_pct_signed(cb.get("var_mensual_pct"), 2),
            "var_mensual_ars_fmt": _fmt_ars_signed(cb.get("var_mensual_ars")),
            "acum_anio_calendario": cb.get("acum_anio_calendario_pct"),
            "acum_anio_calendario_fmt": _fmt_pct_signed(cb.get("acum_anio_calendario_pct"), 2),
            "acum_12m_corridos": cb.get("acum_12m_corridos_pct"),
            "acum_12m_corridos_fmt": _fmt_pct_signed(cb.get("acum_12m_corridos_pct"), 2),
        })

    ultimo_cierre_cba = serie_cba_cerrada[-1] if serie_cba_cerrada else None
    kpi_cba_ae = {
        "valor": _fmt_ars(cba_diaria["total_adulto_equivalente_ars"]),
        "detalle": f"1 Adulto Equivalente · {cba_diaria['items_relevados']}/{cba_diaria['items_totales']} alimentos",
        "clase": "",
    }
    kpi_cba_familia = {
        "valor": _fmt_ars(cba_diaria["total_familia_tipo_ars"]),
        "detalle": "Familia tipo de 4 integrantes (× 3,09)",
        "clase": "",
    }
    if ultimo_cierre_cba:
        uc_cb = ultimo_cierre_cba["canasta_basica_mes"]
        if uc_cb.get("var_mensual_pct") is not None:
            kpi_cba_var = {
                "valor": _fmt_pct_signed(uc_cb["var_mensual_pct"], 2),
                "detalle": f"{ultimo_cierre_cba['etiqueta']} ({_fmt_ars_signed(uc_cb.get('var_mensual_ars'))})",
                "clase": "var-sube" if uc_cb["var_mensual_pct"] > 0 else ("var-baja" if uc_cb["var_mensual_pct"] < 0 else ""),
            }
        else:
            kpi_cba_var = {
                "valor": "Mes base",
                "detalle": f"{ultimo_cierre_cba['etiqueta']} (primer cierre con CBA)",
                "clase": "",
            }

        if uc_cb.get("acum_12m_corridos_pct") is not None:
            kpi_cba_acum = {
                "valor": _fmt_pct_signed(uc_cb["acum_12m_corridos_pct"], 2),
                "detalle": f"12 meses corridos a {ultimo_cierre_cba['etiqueta']}",
                "clase": "var-sube" if uc_cb["acum_12m_corridos_pct"] > 0 else ("var-baja" if uc_cb["acum_12m_corridos_pct"] < 0 else ""),
            }
        elif uc_cb.get("acum_anio_calendario_pct") is not None:
            kpi_cba_acum = {
                "valor": _fmt_pct_signed(uc_cb["acum_anio_calendario_pct"], 2),
                "detalle": f"Año {ultimo_cierre_cba['anio']} a {ultimo_cierre_cba['etiqueta']}",
                "clase": "var-sube" if uc_cb["acum_anio_calendario_pct"] > 0 else ("var-baja" if uc_cb["acum_anio_calendario_pct"] < 0 else ""),
            }
        else:
            kpi_cba_acum = {
                "valor": "—",
                "detalle": "Arranca al sumar el segundo mes cerrado con CBA",
                "clase": "",
            }
    else:
        d_cba = cba_mes_curso.get("dias_con_cba", 1) if cba_mes_curso else 1
        d_cba_txt = "día" if d_cba == 1 else "días"
        et_curso = mes_en_curso["etiqueta"] if mes_en_curso else fecha_larga
        kpi_cba_var = {
            "valor": "Mes base",
            "detalle": f"{et_curso} ({d_cba} {d_cba_txt} con CBA en curso)",
            "clase": "",
        }
        kpi_cba_acum = {
            "valor": "—",
            "detalle": f"Comienza en enero {fecha.year + 1} contra cierre dic. {fecha.year}",
            "clase": "",
        }

    cba_items_fmt = [
        {
            "slug": it["slug"],
            "nombre": it["nombre"],
            "grupo": it["grupo"],
            "cantidad_fmt": _fmt_cant(it["cantidad_mensual"], it["unidad"]),
            "unidad": it["unidad"],
            "precio_unit_fmt": (
                f"{_fmt_ars(it['precio_mediana_unit_ars'])}/{it['unidad']}"
                if it["precio_mediana_unit_ars"] is not None
                else "—"
            ),
            "subtotal_fmt": _fmt_ars(it["subtotal_ars"]),
            "participacion_fmt": _fmt_pct(it["participacion_pct"], 1),
            "productos_relevados": _fmt_entero(it["productos_relevados"]),
        }
        for it in cba_items_ordenados
    ]

    cba_ctx = {
        "actual": {
            "total_ae_fmt": _fmt_ars(cba_diaria["total_adulto_equivalente_ars"]),
            "total_familia_fmt": _fmt_ars(cba_diaria["total_familia_tipo_ars"]),
            "items_relevados": cba_diaria["items_relevados"],
            "items_totales": cba_diaria["items_totales"],
            "factor_familia_fmt": _fmt_num(FACTOR_FAMILIA_TIPO, 2),
        },
        "kpi_ae": kpi_cba_ae,
        "kpi_familia": kpi_cba_familia,
        "kpi_var_mensual": kpi_cba_var,
        "kpi_acum": kpi_cba_acum,
        "filas_mensuales": cba_filas_mensuales,
        "items_detalle": cba_items_fmt,
        "grupos": cba_diaria["grupos"],
        "meses_cerrados_cba": len(serie_cba_cerrada),
    }

    svg_cba_evolucion = svg_evolucion_cba(serie_cba_cerrada)
    svg_cba_composicion = svg_composicion_cba(
        cba_diaria["grupos"], cba_diaria["total_adulto_equivalente_ars"]
    )

    return {
        "panorama": panorama,
        "historico": historico_ctx,
        "cba": cba_ctx,
        "svg_evolucion": svg_evolucion,
        "svg_cba_evolucion": svg_cba_evolucion,
        "svg_cba_composicion": svg_cba_composicion,
        "svg_brechas_cat": svg_brechas_cat,
        "svg_indice_prov": svg_indice_prov,
        "descargas": descargas,
        "por_categoria": por_categoria,
        "por_provincia": por_provincia,
        "por_cadena": cadenas_visibles,
        "total_cadenas_csv": len(por_cadena),
        "top_brechas": top_brechas[:25],
        "cita_prensa": cita_prensa,
        "cita_academica": cita_academica,
        "licencia_url": LICENCIA_URL,
        "sepa_licencia_url": SEPA_LICENCIA_URL,
        "dataset_jsonld": dataset_jsonld,
    }
