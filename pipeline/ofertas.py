"""Genera el resumen de ofertas promocionales del SEPA y el directorio de folletos oficiales."""
from __future__ import annotations

import re
from datetime import date

import duckdb

from config import PRECIOS_CORTES_PARQUET, PRECIOS_PARQUET, PRODUCTOS_PARQUET

# Directorio de folletos y catálogos oficiales de las principales cadenas de Argentina.
# `banderas_sepa` vincula cada cadena con los nombres de bandera que informa al SEPA
# para mostrar cuántas promos vigentes registró hoy.
FOLLETOS_OFICIALES: list[dict] = [
    {
        "nombre": "Carrefour",
        "subtitulo": "Hiper, Market, Express y Maxi",
        "cobertura": "Nacional",
        "url": "https://www.carrefour.com.ar/folletos",
        "etiqueta_btn": "Ver folletos Carrefour",
        "color": "#004e9e",
        "banderas_sepa": ["Hipermercado Carrefour", "Market", "Express", "Maxi"],
    },
    {
        "nombre": "Supermercados DIA",
        "subtitulo": "Folletos semanales y ClubDIA",
        "cobertura": "AMBA, Bs. As. e interior",
        "url": "https://diaonline.supermercadosdia.com.ar/folletos",
        "etiqueta_btn": "Ver folletos DIA",
        "color": "#d52b1e",
        "banderas_sepa": ["Supermercados DIA"],
    },
    {
        "nombre": "COTO",
        "subtitulo": "Revistas de ofertas y Comunidad COTO",
        "cobertura": "AMBA, Rosario, Mendoza y más",
        "url": "https://www.coto.com.ar/ofertas/index.html",
        "etiqueta_btn": "Ver ofertas COTO",
        "color": "#c8102e",
        "banderas_sepa": ["COTO CICSA"],
    },
    {
        "nombre": "Jumbo",
        "subtitulo": "Catálogo online y promos bancarias",
        "cobertura": "AMBA e interior",
        "url": "https://www.jumbo.com.ar/",
        "etiqueta_btn": "Ir a ofertas Jumbo",
        "color": "#00843d",
        "banderas_sepa": ["Jumbo"],
    },
    {
        "nombre": "Disco",
        "subtitulo": "Ofertas semanales y descuentos",
        "cobertura": "AMBA, Córdoba y más",
        "url": "https://www.disco.com.ar/",
        "etiqueta_btn": "Ir a ofertas Disco",
        "color": "#d9232e",
        "banderas_sepa": ["Disco"],
    },
    {
        "nombre": "Vea",
        "subtitulo": "Ahorro semanal y Vea Ahorro",
        "cobertura": "Nacional",
        "url": "https://www.vea.com.ar/",
        "etiqueta_btn": "Ir a ofertas Vea",
        "color": "#c81e24",
        "banderas_sepa": ["Vea"],
    },
    {
        "nombre": "ChangoMâs",
        "subtitulo": "Revistas de ofertas y MasOnline",
        "cobertura": "Nacional",
        "url": "https://www.masonline.com.ar/",
        "etiqueta_btn": "Ir a ofertas ChangoMâs",
        "color": "#0072ce",
        "banderas_sepa": ["Changomas", "HiperChangomas", "SuperChangomas"],
    },
    {
        "nombre": "La Anónima",
        "subtitulo": "Ofertas por sucursal y descuentos",
        "cobertura": "Patagonia y centro-sur",
        "url": "https://www.laanonima.com.ar/",
        "etiqueta_btn": "Ir a La Anónima",
        "color": "#0055a5",
        "banderas_sepa": ["La Anonima"],
    },
    {
        "nombre": "Cooperativa Obrera",
        "subtitulo": "Folletos Imperdibles y ofertas",
        "cobertura": "Sur bonaerense y Patagonia",
        "url": "https://www.cooperativaobrera.coop/",
        "etiqueta_btn": "Ir a La Coope",
        "color": "#146b3a",
        "banderas_sepa": ["Cooperativa Obrera Limitada de Consumo y Vivienda"],
    },
    {
        "nombre": "Toledo",
        "subtitulo": "Promociones semanales vigentes",
        "cobertura": "Costa Atlántica y Bs. As.",
        "url": "https://www.toledodigital.com.ar/",
        "etiqueta_btn": "Ir a ofertas Toledo",
        "color": "#e05a00",
        "banderas_sepa": ["Toledo"],
    },
]

# Tiendas especializadas en electrodomésticos y tecnología (fuera del relevamiento SEPA).
TIENDAS_ELECTRO: list[dict] = [
    {
        "nombre": "Frávega",
        "subtitulo": "Ofertas en TV, heladeras, lavarropas, celulares y más",
        "cobertura": "Nacional · Online y sucursales",
        "url": "https://www.fravega.com/l/?promociones=ofertas",
        "url_busqueda": "https://www.fravega.com/l/?keyword={q_plus}",
        "etiqueta_btn": "Ver ofertas Frávega",
        "color": "#5a287f",
    },
    {
        "nombre": "Naldo",
        "subtitulo": "Promociones, cuotas y catálogo de electro y tecnología",
        "cobertura": "Interior y AMBA · Online y sucursales",
        "url": "https://www.naldo.com.ar/ofertas",
        "url_busqueda": "https://www.naldo.com.ar/{q_pct}?_q={q_pct}&map=ft",
        "etiqueta_btn": "Ver ofertas Naldo",
        "color": "#004b93",
    },
    {
        "nombre": "Cetrogar",
        "subtitulo": "Descuentos vigentes en electrodomésticos, clima y audio",
        "cobertura": "Nacional · Online y sucursales",
        "url": "https://www.cetrogar.com.ar/ofertas",
        "url_busqueda": "https://www.cetrogar.com.ar/s?q={q_plus}",
        "etiqueta_btn": "Ver ofertas Cetrogar",
        "color": "#d51920",
    },
]

# Etiqueta legible más corta para cadenas con razón social larga en SEPA.
ALIAS_BANDERA = {
    "Cooperativa Obrera Limitada de Consumo y Vivienda": "Cooperativa Obrera",
    "LA AGRICOLA REGIONAL COOPERATIVA LIMITADA": "La Agrícola Regional",
    "Hipermercado Carrefour": "Carrefour Hiper",
    "Market": "Carrefour Market",
    "Express": "Carrefour Express",
    "Maxi": "Carrefour Maxi",
    "Supermercados DIA": "Supermercados DIA",
    "COTO CICSA": "COTO",
    "La Anonima": "La Anónima",
}


def _ars(v: float | None) -> str:
    if v is None:
        return "—"
    return "$" + f"{v:,.0f}".replace(",", ".")


def _corto(texto: str, limite: int = 64) -> str:
    texto = re.sub(r"\s+", " ", (texto or "")).strip()
    if len(texto) <= limite:
        return texto.title()
    recorte = texto[:limite].rsplit(" ", 1)[0]
    return (recorte + "…").title()


def _limpiar_leyenda(leyenda: str | None) -> str:
    if not leyenda:
        return ""
    s = re.sub(r"\s+", " ", leyenda).strip()
    s = re.sub(r"\s*-\s*Stock:.*$", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*Precio Promocional Exclusivo DIA.*$", "", s, flags=re.IGNORECASE)
    s = s.strip(" .-/")
    if len(s) > 90:
        s = s[:88].rsplit(" ", 1)[0] + "…"
    return s


def generar_ofertas(
    con: duckdb.DuckDBPyConnection,
    seleccion_eans: set[str],
    nombres_categoria: dict[str, str],
    fecha: date,
) -> dict:
    """Extrae las mejores promociones vigentes del SEPA y arma el contexto de /ofertas/."""

    # 1. Conteo general de promos por bandera en todo el relevamiento
    resumen_banderas = con.execute(f"""
        SELECT
            trim(bandera) AS bandera,
            COUNT(DISTINCT ean) AS n_productos,
            COUNT(DISTINCT suc_key) AS n_sucursales,
            COUNT(*) AS n_registros
        FROM '{PRECIOS_PARQUET.as_posix()}'
        WHERE (promo1 IS NOT NULL AND promo1 > 0 AND promo1 < precio_lista)
           OR (promo2 IS NOT NULL AND promo2 > 0 AND promo2 < precio_lista)
        GROUP BY 1
    """).fetchall()

    promos_por_bandera: dict[str, dict] = {}
    for band, n_prods, n_sucs, n_regs in resumen_banderas:
        promos_por_bandera[band] = {
            "n_productos": n_prods,
            "n_sucursales": n_sucs,
            "n_registros": n_regs,
        }

    total_prods_promo, total_regs_promo, total_banderas_promo = con.execute(f"""
        SELECT
            COUNT(DISTINCT ean),
            COUNT(*),
            COUNT(DISTINCT trim(bandera))
        FROM '{PRECIOS_PARQUET.as_posix()}'
        WHERE (promo1 IS NOT NULL AND promo1 > 0 AND promo1 < precio_lista)
           OR (promo2 IS NOT NULL AND promo2 > 0 AND promo2 < precio_lista)
    """).fetchone()

    # 2. Top ofertas limpias y balanceadas por bandera (hasta 35 por bandera, 10% a 65% off)
    # + todas las promociones vigentes de cortes de carne fresca (desde 8% off).
    sql_cortes_union = ""
    if PRECIOS_CORTES_PARQUET.exists():
        sql_cortes_union = f"""
            UNION ALL
            SELECT
                c.ean,
                c.nombre,
                'carne_fresca' AS categoria,
                trim(c.bandera) AS bandera,
                c.precio_lista,
                CASE
                    WHEN c.promo1 IS NOT NULL AND c.promo1 > 0 AND c.promo1 < c.precio_lista
                         AND (c.promo2 IS NULL OR c.promo2 <= 0 OR c.promo1 <= c.promo2)
                    THEN c.promo1
                    ELSE c.promo2
                END AS precio_promo,
                CASE
                    WHEN c.promo1 IS NOT NULL AND c.promo1 > 0 AND c.promo1 < c.precio_lista
                         AND (c.promo2 IS NULL OR c.promo2 <= 0 OR c.promo1 <= c.promo2)
                    THEN c.promo1_leyenda
                    ELSE c.promo2_leyenda
                END AS leyenda,
                c.suc_key
            FROM '{PRECIOS_CORTES_PARQUET.as_posix()}' c
            WHERE (c.promo1 IS NOT NULL AND c.promo1 > 0 AND c.promo1 < c.precio_lista)
               OR (c.promo2 IS NOT NULL AND c.promo2 > 0 AND c.promo2 < c.precio_lista)
        """

    filas = con.execute(f"""
        WITH promos AS (
            SELECT
                p.ean,
                pr.nombre,
                pr.categoria,
                trim(p.bandera) AS bandera,
                p.precio_lista,
                CASE
                    WHEN p.promo1 IS NOT NULL AND p.promo1 > 0 AND p.promo1 < p.precio_lista
                         AND (p.promo2 IS NULL OR p.promo2 <= 0 OR p.promo1 <= p.promo2)
                    THEN p.promo1
                    ELSE p.promo2
                END AS precio_promo,
                CASE
                    WHEN p.promo1 IS NOT NULL AND p.promo1 > 0 AND p.promo1 < p.precio_lista
                         AND (p.promo2 IS NULL OR p.promo2 <= 0 OR p.promo1 <= p.promo2)
                    THEN p.promo1_leyenda
                    ELSE p.promo2_leyenda
                END AS leyenda,
                p.suc_key
            FROM '{PRECIOS_PARQUET.as_posix()}' p
            JOIN '{PRODUCTOS_PARQUET.as_posix()}' pr ON p.ean = pr.ean
            WHERE pr.categoria != 'otros'
              AND NOT (p.ean LIKE '0%' OR p.ean LIKE '2%')
              AND pr.n_cadenas >= 3
              AND (
                  (p.promo1 IS NOT NULL AND p.promo1 > 0 AND p.promo1 < p.precio_lista)
                  OR (p.promo2 IS NOT NULL AND p.promo2 > 0 AND p.promo2 < p.precio_lista)
              )
            {sql_cortes_union}
        ),
        agrupado AS (
            SELECT
                ean,
                any_value(nombre) AS nombre,
                any_value(categoria) AS categoria,
                bandera,
                MEDIAN(precio_lista) AS precio_lista,
                MEDIAN(precio_promo) AS precio_promo,
                ROUND((1.0 - MEDIAN(precio_promo) / NULLIF(MEDIAN(precio_lista), 0)) * 100.0) AS descuento_pct,
                arg_min(leyenda, precio_promo) AS leyenda,
                COUNT(DISTINCT suc_key) AS n_sucursales
            FROM promos
            WHERE precio_promo IS NOT NULL AND precio_promo > 0
            GROUP BY ean, bandera
            HAVING (
                (categoria = 'carne_fresca' AND descuento_pct BETWEEN 8 AND 65 AND n_sucursales >= 3)
                OR (
                    categoria != 'carne_fresca'
                    AND descuento_pct BETWEEN 10 AND 65
                    AND (n_sucursales >= 3 OR bandera = 'LA AGRICOLA REGIONAL COOPERATIVA LIMITADA')
                )
            )
        ),
        ranqueado AS (
            SELECT
                *,
                ROW_NUMBER() OVER (
                    PARTITION BY bandera, (categoria = 'carne_fresca')
                    ORDER BY descuento_pct DESC, n_sucursales DESC, precio_promo ASC
                ) AS rn
            FROM agrupado
        )
        SELECT
            ean, nombre, categoria, bandera,
            precio_lista, precio_promo, descuento_pct, leyenda, n_sucursales
        FROM ranqueado
        WHERE rn <= 35
        ORDER BY descuento_pct DESC, n_sucursales DESC, precio_promo ASC
    """).fetchall()

    ofertas_destacadas: list[dict] = []
    cadenas_set: set[str] = set()
    categorias_set: dict[str, str] = {}
    descuentos: list[float] = []

    for ean, nombre, cat, bandera, lista_p, promo_p, pct, leyenda, n_suc in filas:
        cadena_vis = ALIAS_BANDERA.get(bandera, bandera)
        cat_nom = nombres_categoria.get(cat, cat.title())
        cadenas_set.add(cadena_vis)
        categorias_set[cat] = cat_nom
        descuentos.append(float(pct))
        ofertas_destacadas.append({
            "ean": ean,
            "ruta": f"/precios/producto/{ean}/" if ean in seleccion_eans else "",
            "nombre": _corto(nombre, 66),
            "categoria_slug": cat,
            "categoria_nombre": cat_nom,
            "cadena": cadena_vis,
            "precio_lista_fmt": _ars(lista_p),
            "precio_promo": round(float(promo_p)),
            "precio_promo_fmt": _ars(promo_p),
            "descuento_pct": int(pct),
            "leyenda": _limpiar_leyenda(leyenda),
            "n_sucursales": int(n_suc),
        })

    descuentos.sort()
    desc_mediano = int(descuentos[len(descuentos) // 2]) if descuentos else 0

    # 3. Enriquecer tarjetas de folletos oficiales con el conteo real de promos SEPA de hoy
    folletos_ctx: list[dict] = []
    for f in FOLLETOS_OFICIALES:
        n_prods = sum(
            promos_por_bandera.get(b, {}).get("n_productos", 0)
            for b in f["banderas_sepa"]
        )
        n_sucs = sum(
            promos_por_bandera.get(b, {}).get("n_sucursales", 0)
            for b in f["banderas_sepa"]
        )
        folletos_ctx.append({
            "nombre": f["nombre"],
            "subtitulo": f["subtitulo"],
            "cobertura": f["cobertura"],
            "url": f["url"],
            "etiqueta_btn": f["etiqueta_btn"],
            "color": f["color"],
            "n_promos": n_prods,
            "n_promos_fmt": f"{n_prods:,}".replace(",", ".") if n_prods else "",
            "n_sucursales": n_sucs,
        })

    print(
        f"Ofertas: {len(ofertas_destacadas)} destacadas · "
        f"{total_prods_promo:,} productos con promo en {total_banderas_promo} banderas"
    )

    return {
        "ofertas_resumen": {
            "total_productos_promo_fmt": f"{total_prods_promo:,}".replace(",", "."),
            "total_registros_promo_fmt": f"{total_regs_promo:,}".replace(",", "."),
            "total_banderas_promo": total_banderas_promo,
            "descuento_mediano_fmt": f"{desc_mediano}%",
            "total_folletos": len(folletos_ctx) + len(TIENDAS_ELECTRO),
            "total_destacadas": len(ofertas_destacadas),
        },
        "folletos": folletos_ctx,
        "tiendas_electro": TIENDAS_ELECTRO,
        "ofertas": ofertas_destacadas,
        "filtro_cadenas": sorted(cadenas_set),
        "filtro_categorias": sorted(categorias_set.items(), key=lambda kv: kv[1]),
    }
