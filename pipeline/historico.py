"""Histórico diario, cierres mensuales, índices encadenados y gráficos SVG.

Mantiene una base histórica compacta en `data/historico/`:
- `diario/YYYY-MM-DD.parquet` + `.meta.json`: snapshot diario liviano por producto.
- `mensual/YYYY-MM.parquet`: mediana mensual por producto sobre los días relevados.
- `cierres/YYYY-MM.json`: cierre oficial congelado de cada mes calendario.

A partir de los meses cerrados calcula un índice encadenado (Base 100 en el
primer mes cerrado) mediante media geométrica recortada P5-P95 (índice de
Jevons recortado) sobre canasta emparejada por EAN en meses consecutivos, más:
- Variación mensual (%).
- Acumulado año calendario (% vs. diciembre del año anterior).
- Acumulado 12 meses corridos / interanual (% vs. mismo mes del año anterior).
"""
from __future__ import annotations

import html
import json
import math
from datetime import date, timedelta
from pathlib import Path
from statistics import median

import duckdb

from canasta_basica import FACTOR_FAMILIA_TIPO, consolidar_cba_mensual

CATEGORIAS_CANASTA_DEFAULT = (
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

MESES_ES = (
    "Enero",
    "Febrero",
    "Marzo",
    "Abril",
    "Mayo",
    "Junio",
    "Julio",
    "Agosto",
    "Septiembre",
    "Octubre",
    "Noviembre",
    "Diciembre",
)

DIAS_RETENCION_DIARIO = 65
MIN_PROD_GENERAL = 20
MIN_PROD_CATEGORIA = 10
MIN_SUCURSALES_EMPAREJADO = 15


def etiqueta_periodo(periodo: str) -> str:
    """Convierte '2026-12' en 'Diciembre 2026'."""
    anio_s, mes_s = periodo.split("-")
    mes = int(mes_s)
    return f"{MESES_ES[mes - 1]} {anio_s}"


def es_ultimo_dia_mes(fecha: date) -> bool:
    """Devuelve True si `fecha` es el último día calendario de su mes."""
    return (fecha + timedelta(days=1)).month != fecha.month


def _fmt_pct_signed(v: float | None, decimales: int = 2) -> str:
    if v is None:
        return "—"
    signo = "+" if v > 0 else ""
    return f"{signo}{v:.{decimales}f}".replace(".", ",") + "%"


def _fmt_num(v: float | None, decimales: int = 2) -> str:
    if v is None:
        return "—"
    return f"{v:.{decimales}f}".replace(".", ",")


def _mediana_lista(vals: list[float | int | None]) -> float | None:
    limpios = [float(v) for v in vals if v is not None]
    if not limpios:
        return None
    return float(median(limpios))


def _guardar_snapshot_diario(
    con: duckdb.DuckDBPyConnection,
    diario_dir: Path,
    fecha: date,
    panorama: dict,
    por_categoria: list[dict],
    por_provincia: list[dict],
    por_cadena: list[dict],
    canasta_basica: dict | None = None,
) -> Path:
    """Guarda el snapshot compacto del día en Parquet + metadatos JSON."""
    diario_dir.mkdir(parents=True, exist_ok=True)
    fecha_iso = fecha.isoformat()
    parquet_path = diario_dir / f"{fecha_iso}.parquet"
    meta_path = diario_dir / f"{fecha_iso}.meta.json"

    con.execute(f"""
        COPY (
            SELECT
                DATE '{fecha_iso}' AS fecha,
                ean,
                categoria,
                n_banderas,
                n_sucursales,
                precio_p05,
                precio_mediana,
                precio_p95
            FROM _stats_super_prod
            WHERE precio_mediana > 0 AND precio_p05 > 0
        ) TO '{parquet_path.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)
    """)

    meta = {
        "fecha": fecha_iso,
        "panorama": {
            "total_registros": panorama.get("total_registros", 0),
            "total_productos": panorama.get("total_productos", 0),
            "productos_comparables": panorama.get("productos_comparables", 0),
            "productos_canasta_referencia": panorama.get("productos_canasta_referencia", 0),
            "total_sucursales": panorama.get("total_sucursales", 0),
            "total_cadenas": panorama.get("total_cadenas", 0),
            "total_localidades": panorama.get("total_localidades", 0),
            "total_provincias": panorama.get("total_provincias", 0),
            "brecha_mediana_pct": panorama.get("brecha_mediana_pct"),
            "brecha_promedio_pct": panorama.get("brecha_promedio_pct"),
            "ahorro_mediano_pct": panorama.get("ahorro_mediano_pct"),
            "pct_registros_con_promo": panorama.get("pct_registros_con_promo"),
        },
        "por_categoria": [
            {
                "slug": c["slug"],
                "nombre": c["nombre"],
                "productos_comparables": c.get("productos_comparables", 0),
                "precio_mediana_tipico_ars": c.get("precio_mediana_tipico_ars"),
                "brecha_mediana_pct": c.get("brecha_mediana_pct"),
            }
            for c in por_categoria
        ],
        "por_provincia": [
            {
                "iso": p["iso"],
                "provincia": p["provincia"],
                "indice_precio_nacional": p.get("indice_precio_nacional"),
            }
            for p in por_provincia
        ],
        "por_cadena": [
            {
                "bandera": c["bandera"],
                "es_estacion_servicio": bool(c.get("es_estacion_servicio", False)),
                "productos_comparados": c.get("productos_comparados", 0),
                "indice_precio_nacional": c.get("indice_precio_nacional"),
            }
            for c in por_cadena
        ],
    }
    if canasta_basica is not None:
        meta["canasta_basica"] = canasta_basica
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return parquet_path


def _consolidar_mes(
    con: duckdb.DuckDBPyConnection,
    periodo: str,
    diarios_mes: list[Path],
    mensual_parquet: Path,
) -> None:
    """Consolida los snapshots diarios de un mes en un Parquet mensual por EAN."""
    mensual_parquet.parent.mkdir(parents=True, exist_ok=True)
    rutas_sql = ", ".join(f"'{p.as_posix()}'" for p in sorted(diarios_mes))
    con.execute(f"""
        COPY (
            SELECT
                ean,
                ANY_VALUE(categoria) AS categoria,
                COUNT(*) AS dias_presente,
                ROUND(MEDIAN(n_banderas), 1) AS n_banderas_med,
                ROUND(MEDIAN(n_sucursales), 1) AS n_sucursales_med,
                ROUND(MEDIAN(precio_p05), 2) AS precio_p05_mes,
                ROUND(MEDIAN(precio_mediana), 2) AS precio_mediana_mes,
                ROUND(MEDIAN(precio_p95), 2) AS precio_p95_mes
            FROM read_parquet([{rutas_sql}])
            WHERE precio_mediana > 0 AND precio_p05 > 0
            GROUP BY ean
        ) TO '{mensual_parquet.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)
    """)


def _resumir_metas_mes(
    con: duckdb.DuckDBPyConnection,
    periodo: str,
    diarios_mes: list[Path],
    mensual_parquet: Path,
    nombres_categoria: dict[str, str],
) -> dict:
    """Agrega metadatos diarios del mes (o desde parquet si faltan metas)."""
    metas = []
    fechas = []
    for p in sorted(diarios_mes):
        fechas.append(p.stem)
        mp = p.with_suffix(".meta.json")
        if mp.exists():
            try:
                metas.append(json.loads(mp.read_text(encoding="utf-8")))
            except (json.JSONDecodeError, OSError):
                pass

    fecha_desde = min(fechas) if fechas else f"{periodo}-01"
    fecha_hasta = max(fechas) if fechas else f"{periodo}-01"

    # Brechas de respaldo desde mensual.parquet por si faltaran meta.json
    cat_parquet_rows = con.execute(f"""
        SELECT
            categoria,
            COUNT(*) FILTER (
                WHERE n_banderas_med >= CASE
                    WHEN categoria IN ('electro', 'bazar', 'textil', 'construccion', 'carne_fresca')
                    THEN 2 ELSE 3 END
                  AND precio_p05_mes > 0
            ) AS comparables,
            ROUND(MEDIAN((precio_p95_mes - precio_p05_mes) / NULLIF(precio_p05_mes, 0) * 100) FILTER (
                WHERE n_banderas_med >= CASE
                    WHEN categoria IN ('electro', 'bazar', 'textil', 'construccion', 'carne_fresca')
                    THEN 2 ELSE 3 END
                  AND precio_p05_mes > 0
            ), 1) AS brecha_med
        FROM '{mensual_parquet.as_posix()}'
        GROUP BY categoria
    """).fetchall()
    cat_parquet_map = {r[0]: (int(r[1] or 0), float(r[2]) if r[2] is not None else None) for r in cat_parquet_rows}

    if metas:
        panorama_mes = {
            "total_registros": round(_mediana_lista([m["panorama"].get("total_registros") for m in metas]) or 0),
            "total_productos": round(_mediana_lista([m["panorama"].get("total_productos") for m in metas]) or 0),
            "productos_comparables": round(_mediana_lista([m["panorama"].get("productos_comparables") for m in metas]) or 0),
            "total_sucursales": round(_mediana_lista([m["panorama"].get("total_sucursales") for m in metas]) or 0),
            "brecha_p05_p95_mediana_pct": round(
                _mediana_lista([m["panorama"].get("brecha_mediana_pct") for m in metas]) or 0.0, 1
            ),
            "ahorro_p05_vs_mediana_pct": round(
                _mediana_lista([m["panorama"].get("ahorro_mediano_pct") for m in metas]) or 0.0, 1
            ),
            "pct_registros_con_promo": round(
                _mediana_lista([m["panorama"].get("pct_registros_con_promo") for m in metas]) or 0.0, 1
            ),
        }

        cat_brechas_hist: dict[str, list[float]] = {}
        cat_comp_hist: dict[str, list[int]] = {}
        cat_precio_hist: dict[str, list[float]] = {}
        for m in metas:
            for c in m.get("por_categoria", []):
                slug = c["slug"]
                if c.get("brecha_mediana_pct") is not None:
                    cat_brechas_hist.setdefault(slug, []).append(c["brecha_mediana_pct"])
                if c.get("productos_comparables") is not None:
                    cat_comp_hist.setdefault(slug, []).append(c["productos_comparables"])
                if c.get("precio_mediana_tipico_ars") is not None:
                    cat_precio_hist.setdefault(slug, []).append(c["precio_mediana_tipico_ars"])

        cats_base = {}
        for slug in set(cat_parquet_map) | set(cat_brechas_hist):
            b_med = _mediana_lista(cat_brechas_hist.get(slug, []))
            if b_med is None:
                b_med = cat_parquet_map.get(slug, (0, None))[1]
            n_comp = _mediana_lista(cat_comp_hist.get(slug, []))
            if n_comp is None:
                n_comp = cat_parquet_map.get(slug, (0, None))[0]
            p_tip = _mediana_lista(cat_precio_hist.get(slug, []))
            cats_base[slug] = {
                "slug": slug,
                "nombre": nombres_categoria.get(slug, slug.title()),
                "productos_comparables_mes": round(n_comp or 0),
                "precio_mediana_tipico_ars": round(p_tip) if p_tip is not None else None,
                "brecha_p05_p95_mediana_pct": round(b_med, 1) if b_med is not None else None,
            }

        prov_hist: dict[str, dict] = {}
        for m in metas:
            for p in m.get("por_provincia", []):
                iso = p["iso"]
                slot = prov_hist.setdefault(iso, {"iso": iso, "provincia": p["provincia"], "vals": []})
                if p.get("indice_precio_nacional") is not None:
                    slot["vals"].append(p["indice_precio_nacional"])
        por_provincia_cierre = [
            {
                "iso": iso,
                "provincia": d["provincia"],
                "indice_precio_nacional": round(_mediana_lista(d["vals"]), 1) if d["vals"] else None,
            }
            for iso, d in sorted(prov_hist.items(), key=lambda kv: kv[1]["provincia"])
        ]

        cad_hist: dict[str, dict] = {}
        for m in metas:
            for c in m.get("por_cadena", []):
                b = c["bandera"]
                slot = cad_hist.setdefault(
                    b,
                    {
                        "bandera": b,
                        "es_estacion_servicio": bool(c.get("es_estacion_servicio", False)),
                        "vals": [],
                        "prods": [],
                    },
                )
                if c.get("indice_precio_nacional") is not None:
                    slot["vals"].append(c["indice_precio_nacional"])
                if c.get("productos_comparados") is not None:
                    slot["prods"].append(c["productos_comparados"])
        por_cadena_cierre = [
            {
                "bandera": b,
                "es_estacion_servicio": d["es_estacion_servicio"],
                "productos_comparados_med": round(_mediana_lista(d["prods"]) or 0),
                "indice_precio_nacional": round(_mediana_lista(d["vals"]), 1) if d["vals"] else None,
            }
            for b, d in cad_hist.items()
            if d["vals"] and not d["es_estacion_servicio"] and (_mediana_lista(d["prods"]) or 0) >= 200
        ]
        por_cadena_cierre.sort(key=lambda r: (r["indice_precio_nacional"] or 9999.0, r["bandera"]))
        canasta_basica_mes = consolidar_cba_mensual(
            [m["canasta_basica"] for m in metas if isinstance(m.get("canasta_basica"), dict)]
        )
    else:
        brecha_global = con.execute(f"""
            SELECT
                COUNT(*),
                ROUND(MEDIAN((precio_p95_mes - precio_p05_mes) / NULLIF(precio_p05_mes, 0) * 100), 1),
                ROUND(MEDIAN((precio_mediana_mes - precio_p05_mes) / NULLIF(precio_mediana_mes, 0) * 100), 1)
            FROM '{mensual_parquet.as_posix()}'
            WHERE n_banderas_med >= 5 AND n_sucursales_med >= 30 AND precio_p05_mes > 0 AND precio_mediana_mes > 0
        """).fetchone()
        panorama_mes = {
            "total_registros": 0,
            "total_productos": int(con.execute(f"SELECT COUNT(*) FROM '{mensual_parquet.as_posix()}'").fetchone()[0] or 0),
            "productos_comparables": int(brecha_global[0] or 0),
            "total_sucursales": 0,
            "brecha_p05_p95_mediana_pct": float(brecha_global[1]) if brecha_global[1] is not None else None,
            "ahorro_p05_vs_mediana_pct": float(brecha_global[2]) if brecha_global[2] is not None else None,
            "pct_registros_con_promo": None,
        }
        cats_base = {
            slug: {
                "slug": slug,
                "nombre": nombres_categoria.get(slug, slug.title()),
                "productos_comparables_mes": comp,
                "precio_mediana_tipico_ars": None,
                "brecha_p05_p95_mediana_pct": b_med,
            }
            for slug, (comp, b_med) in cat_parquet_map.items()
        }
        por_provincia_cierre = []
        por_cadena_cierre = []
        canasta_basica_mes = None

    return {
        "dias_relevados": len(diarios_mes),
        "fecha_desde": fecha_desde,
        "fecha_hasta": fecha_hasta,
        "panorama_mes": panorama_mes,
        "cats_base": cats_base,
        "por_provincia_cierre": por_provincia_cierre,
        "por_cadena_cierre": por_cadena_cierre,
        "canasta_basica_mes": canasta_basica_mes,
    }


def _calcular_variacion_emparejada(
    con: duckdb.DuckDBPyConnection,
    prev_source_sql: str,
    curr_source_sql: str,
    categorias_canasta: tuple[str, ...],
) -> tuple[dict, dict[str, dict]]:
    """Calcula la variación Jevons recortada P5-P95 entre dos períodos emparejados por EAN."""
    cats_sql = ", ".join(f"'{c}'" for c in categorias_canasta)
    con.execute("DROP TABLE IF EXISTS _hist_emparejados")
    con.execute(f"""
        CREATE TEMP TABLE _hist_emparejados AS
        SELECT
            c.ean,
            c.categoria,
            (c.precio_mediana_mes / p.precio_mediana_mes) AS ratio
        FROM {curr_source_sql} c
        JOIN {prev_source_sql} p ON c.ean = p.ean
        WHERE p.precio_mediana_mes > 0
          AND c.precio_mediana_mes > 0
          AND p.n_sucursales_med >= {MIN_SUCURSALES_EMPAREJADO}
          AND c.n_sucursales_med >= {MIN_SUCURSALES_EMPAREJADO}
          AND p.n_banderas_med >= CASE
              WHEN p.categoria IN ('electro', 'bazar', 'textil', 'construccion', 'carne_fresca')
              THEN 2 ELSE 3 END
          AND c.n_banderas_med >= CASE
              WHEN c.categoria IN ('electro', 'bazar', 'textil', 'construccion', 'carne_fresca')
              THEN 2 ELSE 3 END
          AND (c.precio_mediana_mes / p.precio_mediana_mes) BETWEEN 0.50 AND 2.00
    """)

    gen_row = con.execute(f"""
        WITH base AS (
            SELECT ratio
            FROM _hist_emparejados
            WHERE categoria IN ({cats_sql})
        ),
        limites AS (
            SELECT
                COUNT(*) AS n_total,
                QUANTILE_CONT(ratio, 0.05) AS p05,
                QUANTILE_CONT(ratio, 0.95) AS p95,
                MEDIAN(ratio) AS med_ratio
            FROM base
        )
        SELECT
            l.n_total,
            EXP(AVG(LN(b.ratio))) AS jevons_ratio,
            l.med_ratio
        FROM base b, limites l
        WHERE l.n_total >= {MIN_PROD_GENERAL}
          AND b.ratio BETWEEN l.p05 AND l.p95
        GROUP BY l.n_total, l.med_ratio
    """).fetchone()

    if gen_row and gen_row[1] is not None:
        nivel_general = {
            "productos_emparejados": int(gen_row[0]),
            "ratio": float(gen_row[1]),
            "var_mensual_pct": round((float(gen_row[1]) - 1.0) * 100.0, 2),
            "var_mediana_pct": round((float(gen_row[2]) - 1.0) * 100.0, 2),
        }
    else:
        nivel_general = {
            "productos_emparejados": 0,
            "ratio": None,
            "var_mensual_pct": None,
            "var_mediana_pct": None,
        }

    cat_rows = con.execute(f"""
        WITH limites AS (
            SELECT
                categoria,
                COUNT(*) AS n_total,
                QUANTILE_CONT(ratio, 0.05) AS p05,
                QUANTILE_CONT(ratio, 0.95) AS p95,
                MEDIAN(ratio) AS med_ratio
            FROM _hist_emparejados
            GROUP BY categoria
        )
        SELECT
            e.categoria,
            l.n_total,
            EXP(AVG(LN(e.ratio))) AS jevons_ratio,
            l.med_ratio
        FROM _hist_emparejados e
        JOIN limites l ON e.categoria = l.categoria
        WHERE l.n_total >= {MIN_PROD_CATEGORIA}
          AND e.ratio BETWEEN l.p05 AND l.p95
        GROUP BY e.categoria, l.n_total, l.med_ratio
    """).fetchall()

    por_cat_var = {}
    for cat_slug, n_tot, jev, med in cat_rows:
        if jev is not None:
            por_cat_var[cat_slug] = {
                "productos_emparejados": int(n_tot),
                "ratio": float(jev),
                "var_mensual_pct": round((float(jev) - 1.0) * 100.0, 2),
                "var_mediana_pct": round((float(med) - 1.0) * 100.0, 2),
            }

    con.execute("DROP TABLE IF EXISTS _hist_emparejados")
    return nivel_general, por_cat_var


def _enriquecer_cba_variaciones(
    cba_base: dict | None,
    prev_cba_total: float | None,
    anio: int,
    mes: int,
    cba_totales_exactos: dict[str, float],
    primer_periodo_cba: str | None,
    es_inicio_serie: bool = False,
) -> dict | None:
    """Agrega variaciones mensual, año calendario, 12m corridos y desde inicio a la CBA."""
    if not isinstance(cba_base, dict):
        return None
    total_ae = float(cba_base.get("total_adulto_equivalente_ars") or 0.0)
    if total_ae <= 0:
        return None

    cba_doc = dict(cba_base)
    if prev_cba_total is not None and prev_cba_total > 0:
        cba_doc["var_mensual_ars"] = round(total_ae - prev_cba_total)
        cba_doc["var_mensual_pct"] = round((total_ae / prev_cba_total - 1.0) * 100.0, 2)
    else:
        cba_doc["var_mensual_ars"] = None
        cba_doc["var_mensual_pct"] = None

    dic_ant = f"{anio - 1}-12"
    if dic_ant in cba_totales_exactos and cba_totales_exactos[dic_ant] > 0:
        cba_doc["acum_anio_calendario_pct"] = round(
            (total_ae / cba_totales_exactos[dic_ant] - 1.0) * 100.0, 2
        )
    else:
        cba_doc["acum_anio_calendario_pct"] = None

    mismo_ant = f"{anio - 1}-{mes:02d}"
    if mismo_ant in cba_totales_exactos and cba_totales_exactos[mismo_ant] > 0:
        cba_doc["acum_12m_corridos_pct"] = round(
            (total_ae / cba_totales_exactos[mismo_ant] - 1.0) * 100.0, 2
        )
    else:
        cba_doc["acum_12m_corridos_pct"] = None

    if es_inicio_serie:
        cba_doc["acum_desde_inicio_pct"] = 0.0
    elif primer_periodo_cba and primer_periodo_cba in cba_totales_exactos and cba_totales_exactos[primer_periodo_cba] > 0:
        cba_doc["acum_desde_inicio_pct"] = round(
            (total_ae / cba_totales_exactos[primer_periodo_cba] - 1.0) * 100.0, 2
        )
    else:
        cba_doc["acum_desde_inicio_pct"] = None

    return cba_doc


def _reconstruir_serie_mensual(
    con: duckdb.DuckDBPyConnection,
    periodos_cerrados: list[str],
    mensual_dir: Path,
    cierres_dir: Path,
    resumenes_por_mes: dict[str, dict],
    categorias_canasta: tuple[str, ...],
    nombres_categoria: dict[str, str],
) -> tuple[list[dict], dict[str, dict[str, float]]]:
    """Recalcula el encadenamiento Base 100 y los acumulados de toda la serie cerrada."""
    cierres_dir.mkdir(parents=True, exist_ok=True)
    periodos_ordenados = sorted(periodos_cerrados)
    indices_gen_exactos: dict[str, float] = {}
    indices_cat_exactos: dict[str, dict[str, float]] = {}
    cba_totales_exactos: dict[str, float] = {}
    primer_periodo_cba: str | None = None
    serie_cerrada: list[dict] = []

    for i, periodo in enumerate(periodos_ordenados):
        anio = int(periodo[:4])
        mes = int(periodo[5:7])
        curr_parquet = mensual_dir / f"{periodo}.parquet"
        res_mes = resumenes_por_mes[periodo]

        if i == 0:
            indice_gen = 100.0
            indices_gen_exactos[periodo] = indice_gen
            nivel_general = {
                "canasta": "Consumo masivo (12 rubros de supermercados)",
                "productos_emparejados": None,
                "indice_base_100": 100.0,
                "var_mensual_pct": None,
                "var_mediana_pct": None,
                "acum_anio_calendario_pct": None,
                "anio_calendario_completo_desde_enero": False,
                "acum_12m_corridos_pct": None,
                "acum_desde_inicio_pct": 0.0,
            }
            por_cat_var: dict[str, dict] = {}
        else:
            prev_periodo = periodos_ordenados[i - 1]
            prev_parquet = mensual_dir / f"{prev_periodo}.parquet"
            ng_calc, por_cat_var = _calcular_variacion_emparejada(
                con,
                f"'{prev_parquet.as_posix()}'",
                f"'{curr_parquet.as_posix()}'",
                categorias_canasta,
            )

            prev_idx = indices_gen_exactos[prev_periodo]
            if ng_calc["ratio"] is not None:
                indice_gen = prev_idx * ng_calc["ratio"]
                indices_gen_exactos[periodo] = indice_gen
            else:
                indice_gen = prev_idx
                indices_gen_exactos[periodo] = indice_gen

            dic_anterior = f"{anio - 1}-12"
            if dic_anterior in indices_gen_exactos and indices_gen_exactos[dic_anterior] > 0:
                acum_cal = round((indice_gen / indices_gen_exactos[dic_anterior] - 1.0) * 100.0, 2)
                cal_completo = True
            else:
                acum_cal = None
                cal_completo = False

            mismo_mes_ant = f"{anio - 1}-{mes:02d}"
            if mismo_mes_ant in indices_gen_exactos and indices_gen_exactos[mismo_mes_ant] > 0:
                acum_12m = round((indice_gen / indices_gen_exactos[mismo_mes_ant] - 1.0) * 100.0, 2)
            else:
                acum_12m = None

            acum_inicio = round((indice_gen / 100.0 - 1.0) * 100.0, 2)

            nivel_general = {
                "canasta": "Consumo masivo (12 rubros de supermercados)",
                "productos_emparejados": ng_calc["productos_emparejados"],
                "indice_base_100": round(indice_gen, 2),
                "var_mensual_pct": ng_calc["var_mensual_pct"],
                "var_mediana_pct": ng_calc["var_mediana_pct"],
                "acum_anio_calendario_pct": acum_cal,
                "anio_calendario_completo_desde_enero": cal_completo,
                "acum_12m_corridos_pct": acum_12m,
                "acum_desde_inicio_pct": acum_inicio,
            }

        # Categorías
        cats_cierre = []
        all_slugs = sorted(set(res_mes["cats_base"]) | set(por_cat_var) | set(indices_cat_exactos))
        for slug in all_slugs:
            base_cat = res_mes["cats_base"].get(slug, {
                "slug": slug,
                "nombre": nombres_categoria.get(slug, slug.title()),
                "productos_comparables_mes": 0,
                "precio_mediana_tipico_ars": None,
                "brecha_p05_p95_mediana_pct": None,
            })
            cat_hist = indices_cat_exactos.setdefault(slug, {})

            if i == 0:
                if base_cat.get("productos_comparables_mes", 0) >= MIN_PROD_CATEGORIA:
                    cat_hist[periodo] = 100.0
                    idx_cat = 100.0
                else:
                    idx_cat = None
                var_cat = None
                n_emp_cat = None
                acum_cat_cal = None
                acum_cat_12m = None
                acum_cat_inicio = 0.0 if idx_cat is not None else None
            else:
                prev_periodo = periodos_ordenados[i - 1]
                v_info = por_cat_var.get(slug)
                if v_info and v_info["ratio"] is not None:
                    prev_cat_idx = cat_hist.get(prev_periodo, 100.0)
                    idx_cat = prev_cat_idx * v_info["ratio"]
                    cat_hist[periodo] = idx_cat
                    var_cat = v_info["var_mensual_pct"]
                    n_emp_cat = v_info["productos_emparejados"]
                elif prev_periodo in cat_hist:
                    idx_cat = cat_hist[prev_periodo]
                    cat_hist[periodo] = idx_cat
                    var_cat = None
                    n_emp_cat = 0
                else:
                    idx_cat = None
                    var_cat = None
                    n_emp_cat = 0

                if idx_cat is not None:
                    dic_ant = f"{anio - 1}-12"
                    acum_cat_cal = (
                        round((idx_cat / cat_hist[dic_ant] - 1.0) * 100.0, 2)
                        if dic_ant in cat_hist and cat_hist[dic_ant] > 0
                        else None
                    )
                    mismo_ant = f"{anio - 1}-{mes:02d}"
                    acum_cat_12m = (
                        round((idx_cat / cat_hist[mismo_ant] - 1.0) * 100.0, 2)
                        if mismo_ant in cat_hist and cat_hist[mismo_ant] > 0
                        else None
                    )
                    acum_cat_inicio = round((idx_cat / 100.0 - 1.0) * 100.0, 2)
                else:
                    acum_cat_cal = None
                    acum_cat_12m = None
                    acum_cat_inicio = None

            cats_cierre.append({
                "slug": slug,
                "nombre": base_cat["nombre"],
                "productos_comparables_mes": base_cat.get("productos_comparables_mes", 0),
                "productos_emparejados": n_emp_cat,
                "precio_mediana_tipico_ars": base_cat.get("precio_mediana_tipico_ars"),
                "brecha_p05_p95_mediana_pct": base_cat.get("brecha_p05_p95_mediana_pct"),
                "indice_base_100": round(idx_cat, 2) if idx_cat is not None else None,
                "var_mensual_pct": var_cat,
                "acum_anio_calendario_pct": acum_cat_cal,
                "acum_12m_corridos_pct": acum_cat_12m,
                "acum_desde_inicio_pct": acum_cat_inicio,
            })

        prev_cba_total = None
        if i > 0:
            prev_per_cba = periodos_ordenados[i - 1]
            prev_cba_total = cba_totales_exactos.get(prev_per_cba)
        cba_base = res_mes.get("canasta_basica_mes")
        es_inicio_cba = (
            primer_periodo_cba is None
            and isinstance(cba_base, dict)
            and float(cba_base.get("total_adulto_equivalente_ars") or 0.0) > 0
        )
        cba_cierre = _enriquecer_cba_variaciones(
            cba_base=cba_base,
            prev_cba_total=prev_cba_total,
            anio=anio,
            mes=mes,
            cba_totales_exactos=cba_totales_exactos,
            primer_periodo_cba=primer_periodo_cba,
            es_inicio_serie=es_inicio_cba,
        )
        if cba_cierre is not None:
            if primer_periodo_cba is None:
                primer_periodo_cba = periodo
            cba_totales_exactos[periodo] = float(cba_cierre["total_adulto_equivalente_ars"])

        cierre_doc = {
            "periodo": periodo,
            "anio": anio,
            "mes": mes,
            "etiqueta": etiqueta_periodo(periodo),
            "estado": "cerrado",
            "dias_relevados": res_mes["dias_relevados"],
            "fecha_desde": res_mes["fecha_desde"],
            "fecha_hasta": res_mes["fecha_hasta"],
            "panorama_mes": res_mes["panorama_mes"],
            "nivel_general": nivel_general,
            "por_categoria": cats_cierre,
            "por_provincia_cierre": res_mes["por_provincia_cierre"],
            "por_cadena_cierre": res_mes["por_cadena_cierre"],
            "canasta_basica_mes": cba_cierre,
            "metodologia": {
                "formula": "Media geométrica recortada P5-P95 (índice de Jevons recortado)",
                "emparejamiento": "Mismos códigos EAN presentes en ambos meses consecutivos",
                "cobertura_minima": f">= 3 cadenas (>= 2 en rubros específicos) y >= {MIN_SUCURSALES_EMPAREJADO} sucursales",
                "filtro_cambio_envase_ratio": [0.50, 2.00],
                "base_100": periodos_ordenados[0],
                "canasta_basica_factor_familia": FACTOR_FAMILIA_TIPO,
            },
        }
        (cierres_dir / f"{periodo}.json").write_text(
            json.dumps(cierre_doc, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        serie_cerrada.append(cierre_doc)

    return serie_cerrada, {
        "general": indices_gen_exactos,
        "categorias": indices_cat_exactos,
        "cba": cba_totales_exactos,
    }


def _calcular_mes_en_curso(
    con: duckdb.DuckDBPyConnection,
    periodo_actual: str,
    diarios_actuales: list[Path],
    serie_cerrada: list[dict],
    indices_exactos: dict,
    mensual_dir: Path,
    categorias_canasta: tuple[str, ...],
    nombres_categoria: dict[str, str],
) -> dict | None:
    """Arma el resumen provisorio del mes en curso sin congelarlo como cierre."""
    if not diarios_actuales:
        return None
    rutas_sql = ", ".join(f"'{p.as_posix()}'" for p in sorted(diarios_actuales))
    curr_sql = f"""(
        SELECT
            ean,
            ANY_VALUE(categoria) AS categoria,
            ROUND(MEDIAN(n_banderas), 1) AS n_banderas_med,
            ROUND(MEDIAN(n_sucursales), 1) AS n_sucursales_med,
            ROUND(MEDIAN(precio_p05), 2) AS precio_p05_mes,
            ROUND(MEDIAN(precio_mediana), 2) AS precio_mediana_mes,
            ROUND(MEDIAN(precio_p95), 2) AS precio_p95_mes
        FROM read_parquet([{rutas_sql}])
        WHERE precio_mediana > 0 AND precio_p05 > 0
        GROUP BY ean
    )"""

    fechas = sorted(p.stem for p in diarios_actuales)
    metas = []
    for p in sorted(diarios_actuales):
        mp = p.with_suffix(".meta.json")
        if mp.exists():
            try:
                metas.append(json.loads(mp.read_text(encoding="utf-8")))
            except (json.JSONDecodeError, OSError):
                pass

    brecha_curso = _mediana_lista([m["panorama"].get("brecha_mediana_pct") for m in metas]) if metas else None
    promo_curso = _mediana_lista([m["panorama"].get("pct_registros_con_promo") for m in metas]) if metas else None
    suc_curso = _mediana_lista([m["panorama"].get("total_sucursales") for m in metas]) if metas else None
    prod_curso = _mediana_lista([m["panorama"].get("total_productos") for m in metas]) if metas else None
    ahorro_curso = _mediana_lista([m["panorama"].get("ahorro_mediano_pct") for m in metas]) if metas else None

    cba_curso_base = consolidar_cba_mensual(
        [m["canasta_basica"] for m in metas if isinstance(m.get("canasta_basica"), dict)]
    )
    cba_indices = indices_exactos.get("cba", {})
    primer_cba_per = min(cba_indices) if cba_indices else None

    anio = int(periodo_actual[:4])
    mes = int(periodo_actual[5:7])
    res_provisorio = {
        "periodo": periodo_actual,
        "anio": anio,
        "mes": mes,
        "etiqueta": etiqueta_periodo(periodo_actual),
        "estado": "en_curso",
        "dias_relevados": len(diarios_actuales),
        "fecha_desde": fechas[0],
        "fecha_hasta": fechas[-1],
        "brecha_mediana_pct": round(brecha_curso, 1) if brecha_curso is not None else None,
        "ahorro_mediano_pct": round(ahorro_curso, 1) if ahorro_curso is not None else None,
        "pct_con_promo": round(promo_curso, 1) if promo_curso is not None else None,
        "total_sucursales": round(suc_curso) if suc_curso is not None else None,
        "total_productos": round(prod_curso) if prod_curso is not None else None,
        "productos_emparejados": None,
        "indice_base_100": None,
        "var_mensual_pct": None,
        "acum_anio_calendario_pct": None,
        "acum_12m_corridos_pct": None,
        "acum_desde_inicio_pct": None,
        "canasta_basica_mes": _enriquecer_cba_variaciones(
            cba_base=cba_curso_base,
            prev_cba_total=None,
            anio=anio,
            mes=mes,
            cba_totales_exactos=cba_indices,
            primer_periodo_cba=primer_cba_per,
        ),
        "nota": "",
    }

    if not serie_cerrada:
        res_provisorio["nota"] = (
            f"Primer mes de relevamiento histórico. Fijará Base 100 al cierre de {etiqueta_periodo(periodo_actual)}."
        )
        return res_provisorio

    ultimo_cierre = serie_cerrada[-1]
    prev_periodo = ultimo_cierre["periodo"]
    res_provisorio["canasta_basica_mes"] = _enriquecer_cba_variaciones(
        cba_base=cba_curso_base,
        prev_cba_total=cba_indices.get(prev_periodo),
        anio=anio,
        mes=mes,
        cba_totales_exactos=cba_indices,
        primer_periodo_cba=primer_cba_per,
    )
    prev_parquet = mensual_dir / f"{prev_periodo}.parquet"
    ng_calc, _ = _calcular_variacion_emparejada(
        con,
        f"'{prev_parquet.as_posix()}'",
        curr_sql,
        categorias_canasta,
    )
    gen_indices = indices_exactos["general"]
    prev_idx = gen_indices[prev_periodo]
    if ng_calc["ratio"] is not None:
        idx_prov = prev_idx * ng_calc["ratio"]
        dic_ant = f"{anio - 1}-12"
        mismo_ant = f"{anio - 1}-{mes:02d}"
        res_provisorio["productos_emparejados"] = ng_calc["productos_emparejados"]
        res_provisorio["indice_base_100"] = round(idx_prov, 2)
        res_provisorio["var_mensual_pct"] = ng_calc["var_mensual_pct"]
        res_provisorio["acum_anio_calendario_pct"] = (
            round((idx_prov / gen_indices[dic_ant] - 1.0) * 100.0, 2)
            if dic_ant in gen_indices and gen_indices[dic_ant] > 0
            else None
        )
        res_provisorio["acum_12m_corridos_pct"] = (
            round((idx_prov / gen_indices[mismo_ant] - 1.0) * 100.0, 2)
            if mismo_ant in gen_indices and gen_indices[mismo_ant] > 0
            else None
        )
        res_provisorio["acum_desde_inicio_pct"] = round((idx_prov / 100.0 - 1.0) * 100.0, 2)
        res_provisorio["nota"] = (
            f"Dato provisorio vs. cierre de {ultimo_cierre['etiqueta']} ({len(diarios_actuales)} "
            f"{'día' if len(diarios_actuales) == 1 else 'días'} relevados)."
        )
    else:
        res_provisorio["nota"] = (
            f"Mes en curso ({len(diarios_actuales)} días relevados; aún sin suficientes productos comparables)."
        )
    return res_provisorio


def _podar_diarios_antiguos(
    diario_dir: Path,
    mensual_dir: Path,
    cierres_dir: Path,
    fecha_actual: date,
    retencion_dias: int = DIAS_RETENCION_DIARIO,
) -> int:
    """Elimina diarios con más de `retencion_dias` solo si su mes ya está cerrado."""
    borrados = 0
    for p in sorted(diario_dir.glob("*.parquet")):
        try:
            f_archivo = date.fromisoformat(p.stem)
        except ValueError:
            continue
        if (fecha_actual - f_archivo).days <= retencion_dias:
            continue
        ym = p.stem[:7]
        if (mensual_dir / f"{ym}.parquet").exists() and (cierres_dir / f"{ym}.json").exists():
            p.unlink(missing_ok=True)
            p.with_suffix(".meta.json").unlink(missing_ok=True)
            borrados += 1
    return borrados


def _armar_resumen_anual(serie_cerrada: list[dict], mes_en_curso: dict | None) -> list[dict]:
    """Resume los acumulados por año calendario."""
    por_anio: dict[int, list[dict]] = {}
    for c in serie_cerrada:
        por_anio.setdefault(c["anio"], []).append(c)

    anios_resumen = []
    for anio in sorted(por_anio):
        meses = por_anio[anio]
        ultimo = meses[-1]
        ng = ultimo["nivel_general"]
        es_completo = len(meses) == 12 and ultimo["mes"] == 12 and ng["acum_anio_calendario_pct"] is not None
        brecha_anual = _mediana_lista([m["panorama_mes"].get("brecha_p05_p95_mediana_pct") for m in meses])
        if es_completo:
            estado = "Año completo (12 meses)"
        elif len(meses) == 1 and ng["acum_anio_calendario_pct"] is None:
            estado = "Mes base (sin variación previa)"
        else:
            estado = f"Parcial ({len(meses)} {'mes cerrado' if len(meses) == 1 else 'meses cerrados'})"
        anios_resumen.append({
            "anio": anio,
            "meses_cerrados": len(meses),
            "hasta_periodo": ultimo["etiqueta"],
            "estado": estado,
            "es_completo": es_completo,
            "acum_anio_calendario_pct": ng["acum_anio_calendario_pct"],
            "acum_desde_inicio_pct": ng["acum_desde_inicio_pct"],
            "brecha_mediana_pct": round(brecha_anual, 1) if brecha_anual is not None else None,
        })

    if mes_en_curso and mes_en_curso["anio"] not in por_anio:
        anios_resumen.append({
            "anio": mes_en_curso["anio"],
            "meses_cerrados": 0,
            "hasta_periodo": f"{mes_en_curso['etiqueta']} (en curso)",
            "estado": f"En curso ({mes_en_curso['dias_relevados']} {'día' if mes_en_curso['dias_relevados'] == 1 else 'días'})",
            "es_completo": False,
            "acum_anio_calendario_pct": mes_en_curso.get("acum_anio_calendario_pct"),
            "acum_desde_inicio_pct": mes_en_curso.get("acum_desde_inicio_pct"),
            "brecha_mediana_pct": mes_en_curso.get("brecha_mediana_pct"),
        })

    anios_resumen.sort(key=lambda r: -r["anio"])
    return anios_resumen


def actualizar_historico(
    con: duckdb.DuckDBPyConnection,
    historico_dir: Path,
    fecha: date,
    panorama: dict,
    por_categoria: list[dict],
    por_provincia: list[dict],
    por_cadena: list[dict],
    nombres_categoria: dict[str, str],
    categorias_canasta: tuple[str, ...] = CATEGORIAS_CANASTA_DEFAULT,
    canasta_basica: dict | None = None,
) -> dict:
    """Guarda el snapshot del día, ejecuta cierres mensuales y devuelve toda la serie."""
    diario_dir = historico_dir / "diario"
    mensual_dir = historico_dir / "mensual"
    cierres_dir = historico_dir / "cierres"
    diario_dir.mkdir(parents=True, exist_ok=True)
    mensual_dir.mkdir(parents=True, exist_ok=True)
    cierres_dir.mkdir(parents=True, exist_ok=True)

    _guardar_snapshot_diario(
        con=con,
        diario_dir=diario_dir,
        fecha=fecha,
        panorama=panorama,
        por_categoria=por_categoria,
        por_provincia=por_provincia,
        por_cadena=por_cadena,
        canasta_basica=canasta_basica,
    )

    periodo_actual = fecha.strftime("%Y-%m")
    ultimo_dia = es_ultimo_dia_mes(fecha)

    diarios_por_mes: dict[str, list[Path]] = {}
    for p in sorted(diario_dir.glob("*.parquet")):
        try:
            date.fromisoformat(p.stem)
        except ValueError:
            continue
        ym = p.stem[:7]
        diarios_por_mes.setdefault(ym, []).append(p)

    # Identificar meses cerrados: pasados (< mes actual) o el actual si hoy es último día
    periodos_cerrados_set: set[str] = set()
    for p_m in mensual_dir.glob("*.parquet"):
        ym = p_m.stem
        if ym < periodo_actual or (ym == periodo_actual and ultimo_dia):
            periodos_cerrados_set.add(ym)

    for ym, lista_diarios in sorted(diarios_por_mes.items()):
        debe_cerrar = (ym < periodo_actual) or (ym == periodo_actual and ultimo_dia)
        if not debe_cerrar:
            continue
        periodos_cerrados_set.add(ym)
        m_parquet = mensual_dir / f"{ym}.parquet"
        c_json = cierres_dir / f"{ym}.json"
        if not m_parquet.exists() or not c_json.exists() or (ym == periodo_actual and ultimo_dia):
            _consolidar_mes(con, ym, lista_diarios, m_parquet)

    periodos_cerrados = sorted(periodos_cerrados_set)
    resumenes_por_mes: dict[str, dict] = {}
    for ym in periodos_cerrados:
        m_parquet = mensual_dir / f"{ym}.parquet"
        c_json = cierres_dir / f"{ym}.json"
        if ym in diarios_por_mes and (not c_json.exists() or (ym == periodo_actual and ultimo_dia)):
            resumenes_por_mes[ym] = _resumir_metas_mes(
                con, ym, diarios_por_mes[ym], m_parquet, nombres_categoria
            )
        elif c_json.exists():
            prev_c = json.loads(c_json.read_text(encoding="utf-8"))
            resumenes_por_mes[ym] = {
                "dias_relevados": prev_c.get("dias_relevados", 0),
                "fecha_desde": prev_c.get("fecha_desde", f"{ym}-01"),
                "fecha_hasta": prev_c.get("fecha_hasta", f"{ym}-01"),
                "panorama_mes": prev_c.get("panorama_mes", {}),
                "cats_base": {
                    c["slug"]: {
                        "slug": c["slug"],
                        "nombre": c["nombre"],
                        "productos_comparables_mes": c.get("productos_comparables_mes", 0),
                        "precio_mediana_tipico_ars": c.get("precio_mediana_tipico_ars"),
                        "brecha_p05_p95_mediana_pct": c.get("brecha_p05_p95_mediana_pct"),
                    }
                    for c in prev_c.get("por_categoria", [])
                },
                "por_provincia_cierre": prev_c.get("por_provincia_cierre", []),
                "por_cadena_cierre": prev_c.get("por_cadena_cierre", []),
                "canasta_basica_mes": prev_c.get("canasta_basica_mes"),
            }
        else:
            resumenes_por_mes[ym] = _resumir_metas_mes(con, ym, [], m_parquet, nombres_categoria)

    serie_cerrada, indices_exactos = _reconstruir_serie_mensual(
        con=con,
        periodos_cerrados=periodos_cerrados,
        mensual_dir=mensual_dir,
        cierres_dir=cierres_dir,
        resumenes_por_mes=resumenes_por_mes,
        categorias_canasta=categorias_canasta,
        nombres_categoria=nombres_categoria,
    )

    mes_en_curso = None
    if periodo_actual not in periodos_cerrados_set and periodo_actual in diarios_por_mes:
        mes_en_curso = _calcular_mes_en_curso(
            con=con,
            periodo_actual=periodo_actual,
            diarios_actuales=diarios_por_mes[periodo_actual],
            serie_cerrada=serie_cerrada,
            indices_exactos=indices_exactos,
            mensual_dir=mensual_dir,
            categorias_canasta=categorias_canasta,
            nombres_categoria=nombres_categoria,
        )

    _podar_diarios_antiguos(diario_dir, mensual_dir, cierres_dir, fecha)

    ultimo_cierre = serie_cerrada[-1] if serie_cerrada else None
    meses_con_variacion = sum(
        1 for c in serie_cerrada if c["nivel_general"].get("var_mensual_pct") is not None
    )
    resumen_anual = _armar_resumen_anual(serie_cerrada, mes_en_curso)

    return {
        "serie_cerrada": serie_cerrada,
        "ultimo_cierre": ultimo_cierre,
        "mes_en_curso": mes_en_curso,
        "resumen_anual": resumen_anual,
        "meses_cerrados": len(serie_cerrada),
        "meses_con_variacion": meses_con_variacion,
        "periodo_base": serie_cerrada[0]["periodo"] if serie_cerrada else None,
        "etiqueta_base": serie_cerrada[0]["etiqueta"] if serie_cerrada else None,
    }


# ---------- Generación de gráficos SVG inline livianos ----------


def svg_evolucion_mensual(serie_cerrada: list[dict]) -> str:
    """Genera un gráfico SVG combinado: barras de variación mensual (%) + línea Base 100."""
    if len(serie_cerrada) < 2:
        return ""

    datos = serie_cerrada[-14:]
    n = len(datos)
    w, h = 760, 290
    pad_l, pad_r, pad_t, pad_b = 56, 56, 36, 54
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b

    vars_m = [d["nivel_general"].get("var_mensual_pct") for d in datos]
    vars_num = [v for v in vars_m if v is not None]
    min_v = min(0.0, *(vars_num or [0.0]))
    max_v = max(2.0, *(vars_num or [2.0]))
    span_v = max(max_v - min_v, 1.0)
    min_v_pad = min_v - span_v * 0.12 if min_v < 0 else 0.0
    max_v_pad = max_v + span_v * 0.22
    v_range = max(max_v_pad - min_v_pad, 1.0)

    idxs = [float(d["nivel_general"].get("indice_base_100") or 100.0) for d in datos]
    min_i = min(idxs)
    max_i = max(idxs)
    span_i = max(max_i - min_i, 4.0)
    min_i_pad = min_i - span_i * 0.15
    max_i_pad = max_i + span_i * 0.20
    i_range = max(max_i_pad - min_i_pad, 1.0)

    def y_var(val: float) -> float:
        return pad_t + plot_h * (1.0 - (val - min_v_pad) / v_range)

    def y_idx(val: float) -> float:
        return pad_t + plot_h * (1.0 - (val - min_i_pad) / i_range)

    zero_y = y_var(0.0)
    step = plot_w / n
    bar_w = min(28.0, max(10.0, step * 0.44))

    partes = [
        f'<svg viewBox="0 0 {w} {h}" class="svg-grafico" role="img" '
        f'aria-label="Evolución mensual de variación e Índice Base 100">',
        "<title>Evolución mensual: variación (%) e Índice Base 100</title>",
    ]

    # Leyenda superior
    partes.append(
        f'<rect x="{pad_l}" y="10" width="12" height="10" rx="2" fill="#7aa6c2"/>'
        f'<text x="{pad_l + 17}" y="19" font-size="11" fill="#445666">Variación mensual (%) — eje izq.</text>'
        f'<line x1="{pad_l + 245}" y1="15" x2="{pad_l + 267}" y2="15" stroke="#12496b" stroke-width="2.5"/>'
        f'<circle cx="{pad_l + 256}" cy="15" r="3.5" fill="#12496b"/>'
        f'<text x="{pad_l + 273}" y="19" font-size="11" fill="#12496b" font-weight="600">Índice Base 100 — eje der.</text>'
    )

    # Grilla horizontal (4 pasos)
    for k in range(5):
        frac = k / 4.0
        yy = pad_t + plot_h * (1.0 - frac)
        val_v = min_v_pad + v_range * frac
        val_i = min_i_pad + i_range * frac
        partes.append(
            f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{w - pad_r}" y2="{yy:.1f}" '
            f'stroke="#e6edf3" stroke-width="1"/>'
        )
        partes.append(
            f'<text x="{pad_l - 8}" y="{yy + 4:.1f}" text-anchor="end" font-size="10.5" fill="#5e6f80">'
            f'{val_v:.1f}%</text>'.replace(".", ",")
        )
        partes.append(
            f'<text x="{w - pad_r + 8}" y="{yy + 4:.1f}" text-anchor="start" font-size="10.5" fill="#12496b">'
            f'{val_i:.1f}</text>'.replace(".", ",")
        )

    if min_v_pad < 0 < max_v_pad:
        partes.append(
            f'<line x1="{pad_l}" y1="{zero_y:.1f}" x2="{w - pad_r}" y2="{zero_y:.1f}" '
            f'stroke="#9fb3c4" stroke-width="1" stroke-dasharray="3 3"/>'
        )

    puntos_linea = []
    for idx_pos, d in enumerate(datos):
        cx = pad_l + step * (idx_pos + 0.5)
        v_m = d["nivel_general"].get("var_mensual_pct")
        ind = float(d["nivel_general"].get("indice_base_100") or 100.0)

        if v_m is not None:
            yv = y_var(v_m)
            y_top = min(yv, zero_y)
            bh = max(abs(zero_y - yv), 1.5)
            color_bar = "#7aa6c2" if v_m >= 0 else "#4a9c6d"
            partes.append(
                f'<rect x="{cx - bar_w / 2:.1f}" y="{y_top:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" '
                f'rx="3" fill="{color_bar}" opacity="0.88"/>'
            )
            lbl_y = y_top - 4 if v_m >= 0 else y_top + bh + 11
            partes.append(
                f'<text x="{cx:.1f}" y="{lbl_y:.1f}" text-anchor="middle" font-size="10" fill="#445666">'
                f'{_fmt_pct_signed(v_m, 1)}</text>'
            )

        yi = y_idx(ind)
        puntos_linea.append((cx, yi, ind))

        # Etiqueta eje X (MM/AA)
        per = d["periodo"]
        lbl_x = f"{per[5:7]}/{per[2:4]}"
        partes.append(
            f'<text x="{cx:.1f}" y="{h - pad_b + 16}" text-anchor="middle" font-size="10.5" fill="#445666">'
            f'{lbl_x}</text>'
        )

    # Línea de índice
    pts_str = " ".join(f"{cx:.1f},{yi:.1f}" for cx, yi, _ in puntos_linea)
    partes.append(
        f'<polyline fill="none" stroke="#12496b" stroke-width="2.5" points="{pts_str}"/>'
    )
    for idx_pos, (cx, yi, ind) in enumerate(puntos_linea):
        partes.append(
            f'<circle cx="{cx:.1f}" cy="{yi:.1f}" r="3.8" fill="#12496b" stroke="#fff" stroke-width="1.5"/>'
        )
        if idx_pos == 0 or idx_pos == len(puntos_linea) - 1 or len(puntos_linea) <= 7:
            partes.append(
                f'<text x="{cx:.1f}" y="{yi - 8:.1f}" text-anchor="middle" font-size="10.5" '
                f'font-weight="700" fill="#12496b">{_fmt_num(ind, 1)}</text>'
            )

    partes.append("</svg>")
    return "\n".join(partes)


def svg_brechas_categorias(por_categoria: list[dict]) -> str:
    """Gráfico SVG de barras horizontales con la brecha mediana P5-P95 por rubro."""
    filas = [c for c in por_categoria if c.get("brecha_mediana_pct") is not None]
    if not filas:
        return ""
    filas.sort(key=lambda c: -float(c["brecha_mediana_pct"]))

    max_v = max(float(c["brecha_mediana_pct"]) for c in filas)
    escala_max = max(math.ceil(max_v / 10.0) * 10.0, 20.0)

    row_h = 25
    pad_l, pad_r, pad_t, pad_b = 175, 58, 16, 28
    w = 740
    h = pad_t + pad_b + row_h * len(filas)
    plot_w = w - pad_l - pad_r

    partes = [
        f'<svg viewBox="0 0 {w} {h}" class="svg-grafico" role="img" '
        f'aria-label="Brecha porcentual mediana P5-P95 por categoría">',
        "<title>Brecha porcentual mediana P5–P95 por rubro en supermercados</title>",
    ]

    # Líneas verticales guía
    paso = 10 if escala_max <= 60 else 20
    tick = 0
    while tick <= escala_max:
        xx = pad_l + (tick / escala_max) * plot_w
        partes.append(
            f'<line x1="{xx:.1f}" y1="{pad_t}" x2="{xx:.1f}" y2="{h - pad_b}" '
            f'stroke="#e6edf3" stroke-width="1"/>'
        )
        partes.append(
            f'<text x="{xx:.1f}" y="{h - 10}" text-anchor="middle" font-size="10.5" fill="#5e6f80">'
            f'{int(tick)}%</text>'
        )
        tick += paso

    for i, c in enumerate(filas):
        val = float(c["brecha_mediana_pct"])
        cy = pad_t + i * row_h + 4
        bar_h = 16
        bw = max((val / escala_max) * plot_w, 2.0)
        color = "#12496b" if i < 3 else "#2a6f97"
        nombre = html.escape(c["nombre"])
        val_txt = f"{val:.1f}%".replace(".", ",")
        partes.append(
            f'<text x="{pad_l - 10}" y="{cy + 12}" text-anchor="end" font-size="11.5" fill="#1e2b37">'
            f'{nombre}</text>'
        )
        partes.append(
            f'<rect x="{pad_l}" y="{cy}" width="{bw:.1f}" height="{bar_h}" rx="3" fill="{color}"/>'
        )
        partes.append(
            f'<text x="{pad_l + bw + 6:.1f}" y="{cy + 12}" text-anchor="start" font-size="11" '
            f'font-weight="600" fill="#12496b">{val_txt}</text>'
        )

    partes.append("</svg>")
    return "\n".join(partes)


def svg_indice_provincias(por_provincia: list[dict]) -> str:
    """Gráfico SVG de barras centradas en Base 100 (Ref. Nacional) por provincia."""
    con_indice = [p for p in por_provincia if p.get("indice_precio_nacional") is not None]
    if not con_indice:
        return ""

    en_100 = [p for p in con_indice if abs(float(p["indice_precio_nacional"]) - 100.0) < 0.05]
    con_desvio = [p for p in con_indice if abs(float(p["indice_precio_nacional"]) - 100.0) >= 0.05]

    filas_plot = []
    for p in sorted(con_desvio, key=lambda r: -float(r["indice_precio_nacional"])):
        val = float(p["indice_precio_nacional"])
        dif = val - 100.0
        signo = "+" if dif > 0 else ""
        filas_plot.append({
            "label": f"{p['provincia']} ({signo}{dif:.1f}%)".replace(".", ","),
            "val": val,
            "es_grupo": False,
        })

    if len(en_100) > 5:
        filas_plot.append({
            "label": f"{len(en_100)} provincias en referencia nacional",
            "val": 100.0,
            "es_grupo": True,
        })
        filas_plot.sort(key=lambda r: -r["val"])
    else:
        for p in sorted(en_100, key=lambda r: r["provincia"]):
            filas_plot.append({"label": p["provincia"], "val": 100.0, "es_grupo": False})
        filas_plot.sort(key=lambda r: -r["val"])

    vals = [r["val"] for r in filas_plot]
    min_v = min(94.0, math.floor(min(vals)) - 1.0)
    max_v = max(106.0, math.ceil(max(vals)) + 1.0)
    span = max(max_v - min_v, 6.0)

    row_h = 25
    pad_l, pad_r, pad_t, pad_b = 245, 58, 22, 30
    w = 740
    h = pad_t + pad_b + row_h * len(filas_plot)
    plot_w = w - pad_l - pad_r

    def x_pos(val: float) -> float:
        return pad_l + ((val - min_v) / span) * plot_w

    x100 = x_pos(100.0)

    partes = [
        f'<svg viewBox="0 0 {w} {h}" class="svg-grafico" role="img" '
        f'aria-label="Índice de precios Base 100 por provincia">',
        "<title>Índice de precios Base 100 por jurisdicción frente a la mediana nacional</title>",
    ]

    # Ticks cada 5 puntos alrededor de 100
    for tick in range(int(math.ceil(min_v / 5.0) * 5), int(max_v) + 1, 5):
        xx = x_pos(float(tick))
        if tick == 100:
            continue
        partes.append(
            f'<line x1="{xx:.1f}" y1="{pad_t}" x2="{xx:.1f}" y2="{h - pad_b}" '
            f'stroke="#e6edf3" stroke-width="1"/>'
        )
        partes.append(
            f'<text x="{xx:.1f}" y="{h - 10}" text-anchor="middle" font-size="10.5" fill="#5e6f80">'
            f'{tick}</text>'
        )

    for i, r in enumerate(filas_plot):
        val = r["val"]
        cy = pad_t + i * row_h + 4
        bar_h = 16
        xv = x_pos(val)
        x_start = pad_l
        bw = max(xv - x_start, 2.0)
        if r["es_grupo"]:
            color = "#7aa6c2"
        elif val >= 103.0:
            color = "#12496b"
        elif val < 100.0:
            color = "#2f855a"
        else:
            color = "#2a6f97"

        lbl = html.escape(r["label"])
        val_txt = f"{val:.1f}".replace(".", ",")
        partes.append(
            f'<text x="{pad_l - 10}" y="{cy + 12}" text-anchor="end" font-size="11.2" fill="#1e2b37">'
            f'{lbl}</text>'
        )
        partes.append(
            f'<rect x="{x_start:.1f}" y="{cy}" width="{bw:.1f}" height="{bar_h}" rx="3" fill="{color}"/>'
        )
        partes.append(
            f'<text x="{x_start + bw + 6:.1f}" y="{cy + 12}" text-anchor="start" font-size="11" '
            f'font-weight="600" fill="#12496b">{val_txt}</text>'
        )

    # Línea de referencia nacional Base 100
    partes.append(
        f'<line x1="{x100:.1f}" y1="{pad_t - 4}" x2="{x100:.1f}" y2="{h - pad_b}" '
        f'stroke="#b45309" stroke-width="1.6" stroke-dasharray="4 3"/>'
    )
    partes.append(
        f'<text x="{x100:.1f}" y="{h - 10}" text-anchor="middle" font-size="10.5" '
        f'font-weight="700" fill="#b45309">100,0 (País)</text>'
    )

    partes.append("</svg>")
    return "\n".join(partes)
