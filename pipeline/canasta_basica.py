"""Canasta Básica de Alimentos (CBA) en supermercados a valor mediana.

Toma las cantidades mensuales de referencia de la Canasta Básica Alimentaria
del INDEC (Metodología N° 22, Adulto Equivalente GBA, 31 rubros alimentarios)
y las valúa utilizando el precio mediana por kilogramo o litro relevado en
supermercados del SEPA (`productos.parquet`, que incluye productos envasados,
frescos por kg y cortes de carne fresca).

Nota metodológica: el SEPA informa únicamente precios de lista en cadenas de
supermercados (no releva comercios de cercanía, ferias ni descuentos bancarios),
por lo que este indicador mide el costo de la CBA en supermercados y no
reemplaza ni replica la línea de indigencia oficial del INDEC.
"""
from __future__ import annotations

import html
import math
import re
from pathlib import Path
from statistics import median

import duckdb

from config import PRODUCTOS_PARQUET

FACTOR_FAMILIA_TIPO = 3.09
PESO_HUEVO_KG = 0.060  # 10 huevos = 600 g; 1 docena = 720 g (0,72 kg)

CORTES_VACUNO = frozenset({
    "corte-asado",
    "corte-paleta",
    "corte-carnaza",
    "corte-carne-picada-comun",
    "corte-nalga",
    "corte-cuadril",
    "corte-roast-beef",
    "corte-osobuco",
})

CORTES_POLLO = frozenset({
    "corte-pollo-entero",
    "corte-pata-muslo",
    "corte-muslo-de-pollo",
})

# (slug, nombre, grupo, cantidad_mensual, unidad_ref, modo, cats_ok, min_cadenas, inc_regex, exc_regex, cortes_set)
ITEMS_CBA: tuple[tuple, ...] = (
    (
        "pan",
        "Pan (francés / flauta / mignon)",
        "Pan y cereales",
        6.750,
        "kg",
        "kg_exacto",
        ("panificados",),
        1,
        r"PAN\s+(FRANCES|FLAUTA|MIGNON|FELIPE|BAGUETTE|CASERO|CRIOLLO)",
        r"RALLAD|PREMEZCLA|CONGELAD|X\s*8\s*KG|LACTAL|MOLDE",
        None,
    ),
    (
        "galletitas_agua",
        "Galletitas de agua",
        "Pan y cereales",
        0.420,
        "kg",
        "peso",
        ("almacen",),
        3,
        r"(GALLET|CRACKER|CRIOLLIT|TRAVIAT|EXPRESS|MEDIA TARDE).*(AGUA|CRACKER|CRIOLLIT|TRAVIAT|EXPRESS|MEDIA TARDE)",
        r"DULCE|CHOCOL|RELLEN|SIN TACC|QUESO|KESITAS|SALVADO|CEREAL|SEMILLA|INTEGRAL|CHIA|LINO|REX",
        None,
    ),
    (
        "galletitas_dulces",
        "Galletitas dulces",
        "Pan y cereales",
        0.210,
        "kg",
        "peso",
        ("almacen",),
        4,
        r"GALLET.*(DULCE|VAINILLA|MARIA|VOCACION|LINCOLN|MANON|CHOCOL|SURTID|OPERA|MELBA|RUMBA|SONRISAS)",
        r"SIN TACC|PROTEIN|ARROZ|INTEGRAL|AVENA|SIN AZUCAR",
        None,
    ),
    (
        "arroz",
        "Arroz blanco",
        "Pan y cereales",
        1.200,
        "kg",
        "peso",
        ("almacen",),
        4,
        r"\bARROZ\b",
        r"GALLET|TOSTAD|BEBIDA|LECHE|HARINA|POSTRE|ALFAJOR|SNACK|BARRA|RISOTTO|PREPARADO|INTEGRAL|CARNAROLI|YAMANI|BASMATI|ARBORIO|SUSHI|CON\s+POLLO|CON\s+QUESO|SABORIZ",
        None,
    ),
    (
        "harina_trigo",
        "Harina de trigo",
        "Pan y cereales",
        1.080,
        "kg",
        "peso",
        ("almacen",),
        4,
        r"HARINA.*(000|0000|TRIGO|LEUDANTE)",
        r"MAIZ|GARBANZO|ALMENDRA|INTEGRAL|PREMEZCLA|PIZZA|SIN TACC|AVENA|ARROZ|CENTENO|SOJA|TARTA|EMPANAD",
        None,
    ),
    (
        "otras_harinas",
        "Harina de maíz / polenta",
        "Pan y cereales",
        0.210,
        "kg",
        "peso",
        ("almacen",),
        3,
        r"POLENTA|HARINA.*MAIZ",
        r"SIN TACC|AREPA|PAN|SAB\.|SABOR|ESPIN|VEGETAL|QUESO|PANCETA",
        None,
    ),
    (
        "fideos",
        "Fideos secos",
        "Pan y cereales",
        1.740,
        "kg",
        "peso",
        ("almacen",),
        4,
        r"\bFIDEOS?\b",
        r"SOPA|INSTANT|RAMEN|MARUCHAN|ORIENTAL|SIN TACC|ARROZ|LEGUMBRE|INTEGRAL|FRESCO|RELLEN|CHINO|UDON|SOBAS?",
        None,
    ),
    (
        "papa",
        "Papa",
        "Tubérculos",
        6.510,
        "kg",
        "kg_exacto",
        ("frutas_verduras",),
        1,
        r"\bPAPA\b",
        r"FRITA|CONGELAD|NOISETTE|BASTON|PURE|SNACK|BATATA",
        None,
    ),
    (
        "batata",
        "Batata",
        "Tubérculos",
        0.510,
        "kg",
        "kg_exacto",
        ("frutas_verduras",),
        1,
        r"\bBATATA\b",
        r"DULCE|\bDCE\b|\bD\s+BATATA|EMMETH|ARCOR|ESNAOLA|ORIETA|FRITA|CONGELAD|CHIPS|SNACK",
        None,
    ),
    (
        "azucar",
        "Azúcar",
        "Azúcar y dulces",
        1.230,
        "kg",
        "peso",
        ("almacen",),
        3,
        r"\bAZUCAR\b",
        r"IMPALPABLE|MASCABO|ORGANICA|EDULCORANTE|SIN AZUCAR|CON AZUCAR|RUBIA|NEGRA|SOBRE|LIGHT|HILERET|COPOS|BIZCOCH|GALLET|MERMELADA|YOGUR|LECHE|CEREAL|ALFAJOR|CHOCOL|DULCE|GASEOSA|JUGO|POLVO",
        None,
    ),
    (
        "dulces",
        "Dulces y mermeladas",
        "Azúcar y dulces",
        0.330,
        "kg",
        "peso",
        ("almacen", "lacteos"),
        4,
        r"MERMELADA|DULCE DE (BATATA|MEMBRILLO|LECHE)",
        r"SIN TACC|DIET|LIGHT|SIN AZUCAR|BC\b|ALFAJOR|GALLET|HELAD|YOGUR|POSTRE|CARAM|BOMB|TORTA|FACTUR|MEDIALUN|BUDIN|REPOST",
        None,
    ),
    (
        "legumbres",
        "Legumbres secas (lentejas/arvejas/porotos)",
        "Legumbres y verduras",
        0.240,
        "kg",
        "peso",
        ("almacen",),
        2,
        r"\b(LENTEJAS?|ARVEJAS? SECAS?|POROTOS?|GARBANZOS?)\b",
        r"LATA|TETRA|CONSERVA|REMOJAD|HUMMUS|HARINA|FIDEO|SNACK|HAMBURG|MEDALLON|CHOCOL|CONFIT|BLOCK|COFLER|SOPA|GUISO|ENSALADA|BRK|LAT\b",
        None,
    ),
    (
        "hortalizas",
        "Hortalizas (cebolla, tomate, zanahoria, zapallo, acelga, puré)",
        "Legumbres y verduras",
        5.730,
        "kg",
        "peso",
        ("frutas_verduras", "almacen"),
        1,
        r"(\b(CEBOLLA|TOMATE|ZANAHORIA|ZAPALLO|ZAPALLITO|LECHUGA|ACELGA)\b.*(KG|KGM|KGR|GRANEL|1°ELEGID)|PURE DE TOMATE|TOMATE TRITURAD)",
        r"DESHID|POLVO|SOPA|AROS|SNACK|CARAMEL|CREMA|GALLET|QUESO|SABOR|CONDIM|TARTA|EMPANAD|PIZZA|SALSA|KETCHUP|CHERRY|SECO|EXTRACTO|RALLAD|CONGELAD|BABY|JUGO|HELAD|LATA|CUBETEAD",
        None,
    ),
    (
        "frutas",
        "Frutas (manzana, banana, naranja, mandarina, pera)",
        "Frutas",
        4.950,
        "kg",
        "kg_exacto",
        ("frutas_verduras",),
        1,
        r"\b(MANZANA|BANANA|NARANJA|MANDARINA|PERA)\b",
        r"JUGO|SIDRA|VINAGRE|PURE|MERMELADA|COMPOTA|TE\b|INFUSION|AROMA|DESOD|YOGUR|POSTRE|GALLET|ALFAJOR|CEREAL|BARRA|TARTA|AGUA|GASEOSA|BEBIDA|POLVO|BUDIN|CHIP|HELAD|BANANITA|DULCE|MEDIA|LIMPIAD",
        None,
    ),
    (
        "carne_vacuna",
        "Carne vacuna (cortes frescos)",
        "Carnes y huevos",
        4.400,
        "kg",
        "peso",
        None,
        3,
        r"",
        r"",
        CORTES_VACUNO,
    ),
    (
        "pollo",
        "Pollo fresco",
        "Carnes y huevos",
        1.870,
        "kg",
        "peso",
        None,
        3,
        r"",
        r"",
        CORTES_POLLO,
    ),
    (
        "menudencias",
        "Menudencias (hígado / mondongo)",
        "Carnes y huevos",
        0.270,
        "kg",
        "kg_exacto",
        None,
        1,
        r"\bHIGADO\b|\bMONDONGO\b",
        r"PERRO|GATO|MASCOTA|PATE|PASTA|CERDO|CONGELAD",
        None,
    ),
    (
        "fiambres",
        "Fiambres (paleta/jamón cocido, salame)",
        "Carnes y huevos",
        0.060,
        "kg",
        "kg_exacto",
        None,
        1,
        r"(PALETA\s+COCIDA|JAMON\s+COCIDO|SALAME)",
        r"SNACK|PIZZA|EMPANAD|SANDWICH|QUESO|SOPA|RAVIOL",
        None,
    ),
    (
        "huevos",
        "Huevos",
        "Carnes y huevos",
        0.600,
        "kg",
        "docena",
        None,
        1,
        r"\bHUEVOS?\b",
        r"PASCUA|CHOCOL|KINDER|FIDEO|PASTA|MAYONESA|SHAMP|MOLD|PORTA|CORTA|SORPRESA|GALL|BIZCOCH|NOQUI|RAVIOL|TAPA|TARTA|SIN HUEVO|FLAN|CODORNIZ",
        None,
    ),
    (
        "leche",
        "Leche fluida",
        "Lácteos",
        9.270,
        "L",
        "vol",
        ("lacteos",),
        4,
        r"\bLECHE\b.*(ENTERA|PARC|DESC|LIVIANA|CLASICA|UAT|LARGA VIDA|SACHET|FLUIDA|TETRA|TTB|BOT)",
        r"POLVO|CONDENS|DULCE|CHOCOLAT|VEGETAL|ALMENDRA|SOJA|COCO|AVENA|INFANTIL|CREMA|POSTRE|PROTEIN|FERM|ACTIMEL|PROB|CHOC|C/CALCIO|ZERO LACT|DESLACTOS|FORMULA|ETAPA|NIDO",
        None,
    ),
    (
        "queso",
        "Queso (cremoso / cuartirolo)",
        "Lácteos",
        0.330,
        "kg",
        "kg_exacto",
        ("lacteos",),
        1,
        r"QUESO.*(CREMOSO|CUARTIROLO|PORT SALUT|POR SALUT)",
        r"RALLAD|UNTABLE|CREMA|SNACK|GALLET|PIZZA|EMPANAD|RAVIOL|CAPELETTI|TARTA|PALITO|SIN SAL|LIGHT|MAGRO|DESCREM",
        None,
    ),
    (
        "yogur",
        "Yogur (sachet / botella ~1 L)",
        "Lácteos",
        0.570,
        "kg",
        "peso",
        ("lacteos",),
        4,
        r"\bYOGUR.*(900|1000|1\s*LT|1\s*L|1\s*KG|SACHET|SCH|BEBIBLE)",
        r"SIN TACC|GRIEGO|PROTEIN|COLAGENO|ACTIMEL|185|190|120|100|80\s*G",
        None,
    ),
    (
        "manteca",
        "Manteca",
        "Lácteos",
        0.060,
        "kg",
        "peso",
        ("lacteos",),
        4,
        r"\bMANTECA\b",
        r"GALLETIT|CACAO|MANI|KARITE|VEGETAL|BIZCOCH|PAN|FACTURA|MEDIALUNA|BUDIN|ALFAJOR|TOSTAD|SIN LACTOSA",
        None,
    ),
    (
        "aceite",
        "Aceite (girasol / mezcla)",
        "Aceites y condimentos",
        1.200,
        "L",
        "vol",
        ("almacen",),
        4,
        r"ACEITE.*(GIRASOL|MEZCLA)",
        r"OLIVA|AEROSOL|SPRAY|COCO|SESAMO|ATUN|SARDINA|ALTO OLEICO",
        None,
    ),
    (
        "bebidas_no_alc",
        "Bebidas no alcohólicas (gaseosas, jugos, soda)",
        "Bebidas e infusiones",
        3.450,
        "L",
        "vol",
        ("bebidas",),
        4,
        r"(GASEOSA|SODA|JUGO LISTO|BEBIDA SIN ALCOHOL)",
        r"POLVO|ALCOHOL|VINO|CERVEZA|FERNET|APERIT|ENERGIZ|ISOTONIC|TONICA|LATA|200\s*CC|200\s*ML|354|310",
        None,
    ),
    (
        "bebidas_alc",
        "Bebidas alcohólicas (vino común / cerveza 1 L)",
        "Bebidas e infusiones",
        1.080,
        "L",
        "vol",
        ("bebidas",),
        4,
        r"(VINO.*(TETRA|TTB|BRK|BRICK|TORO|UVITA|TERMIDOR|RESERO)|CERVEZA.*(970|1000|1\s*LT|1\s*L\b))",
        r"SIN ALCOHOL|0\.0|PACK|SIX|X\s*6|X\s*12|3\s*LT",
        None,
    ),
    (
        "sal_fina",
        "Sal fina",
        "Aceites y condimentos",
        0.120,
        "kg",
        "peso",
        ("almacen",),
        4,
        r"\bSAL FINA\b",
        r"REDUCIDA|LIGHT|MARINA|ROSA|HIMALAYA|SALERO|MODIFICADA|BAJA EN SODIO",
        None,
    ),
    (
        "condimentos",
        "Condimentos (mayonesa)",
        "Aceites y condimentos",
        0.120,
        "kg",
        "peso",
        ("almacen",),
        4,
        r"\bMAYONESA\b",
        r"VEGANA|LIGHT|LIVIANA|PALTA|AJO|OLIVA|LIMON|SIN HUEVO|125",
        None,
    ),
    (
        "vinagre",
        "Vinagre",
        "Aceites y condimentos",
        0.060,
        "L",
        "vol",
        ("almacen",),
        4,
        r"\bVINAGRE\b",
        r"ACETO|BALSAMICO|MANZANA ORG|ARROZ|SIDRA|LIMPIEZA",
        None,
    ),
    (
        "cafe",
        "Café molido / torrado",
        "Bebidas e infusiones",
        0.030,
        "kg",
        "peso",
        ("almacen",),
        4,
        r"\bCAFE\s+(MOLIDO|TORRADO)\b",
        r"CAPSULA|DESCAFEIN|INSTANT|SOLUBLE|SAQUITO|EN GRANO|COLOMBIA|ESPRESSO|FILTRO|DOLCE GUSTO|NESPRESSO",
        None,
    ),
    (
        "yerba",
        "Yerba mate",
        "Bebidas e infusiones",
        0.510,
        "kg",
        "peso",
        ("almacen",),
        4,
        r"\bYERBA\s+MATE\b|\bYERBA\b",
        r"SAQUITO|COCIDO|MATECOCIDO|ORGANICA|BARBACUA|COMPUESTA|SABORIZ|HIERBAS|NARANJA|LIMON|MENTA|POMELO",
        None,
    ),
)

_ITEMS_COMPILADOS = tuple(
    (
        slug,
        nombre,
        grupo,
        qty,
        uref,
        modo,
        cats_ok,
        min_cad,
        re.compile(inc) if inc else None,
        re.compile(exc) if exc else None,
        cortes_set,
    )
    for slug, nombre, grupo, qty, uref, modo, cats_ok, min_cad, inc, exc, cortes_set in ITEMS_CBA
)


def parse_medida(nombre: str, modo: str) -> float | None:
    """Extrae la cantidad normalizada en kg, litros o peso equivalente de huevos."""
    txt = (nombre or "").upper().replace(",", ".")

    if modo == "kg_exacto":
        if re.search(r"\b([2-9]|\d{2,})\s*(KGS?|KGM|KGR|KILOS?|KG)\b", txt):
            return None
        if re.search(r"\b\d{2,3}\s*(GRMS?|GRS?|GR|G)\b", txt):
            return None
        if re.search(r"(X\s*KG|\b1\s*KGR?|\b1\s*KGM|\bKG\b|KGM|KGR|GRANEL|1°ELEGID)", txt):
            return 1.0
        return None

    if modo == "docena":
        if "DOCENA" in txt:
            return 12.0 * PESO_HUEVO_KG
        m_h = re.search(
            r"(?:X\s*|\b)(6|12|15|18|20|24|30)\s*(?:UN|UD|U\b|HUEV|MAP|PCK|PACK)?\b",
            txt,
        )
        if m_h:
            return int(m_h.group(1)) * PESO_HUEVO_KG
        return None

    m_pack = re.search(
        r"\b(\d+)\s*[X*]\s*(\d+(?:\.\d+)?)\s*"
        r"(KGS?|KGM|KGR|KILOS?|KG|GRMS?|GRS?|GR|G|LTS?|LTR|LITROS?|L|ML|CC|CM3)\b",
        txt,
    )
    if m_pack:
        mult = int(m_pack.group(1))
        val = float(m_pack.group(2))
        u = m_pack.group(3)
        if mult <= 0 or mult > 24:
            return None
    else:
        mult = 1
        if modo == "peso":
            pat = r"(?<!\d)(\d+(?:\.\d+)?)\s*(KGS?|KGM|KGR|KILOS?|KG|GRMS?|GRS?|GR|G)\b"
        else:
            pat = r"(?<!\d)(\d+(?:\.\d+)?)\s*(LTS?|LTR|LITROS?|L|ML|CC|CM3)\b"
        m = re.search(pat, txt)
        if not m:
            if modo == "peso" and re.search(r"(X\s*KG|\bKG\b|KGM|KGR|GRANEL)", txt):
                return 1.0
            if modo == "vol" and re.search(r"(X\s*LT|\bLT\b|\bLTR\b)", txt):
                return 1.0
            return None
        val = float(m.group(1))
        u = m.group(2)

    if val <= 0:
        return None

    if modo == "peso":
        if u in ("KG", "KGS", "KGM", "KGR", "KILO", "KILOS"):
            res = mult * val
        elif u in ("G", "GR", "GRS", "GRM", "GRMS"):
            res = mult * val / 1000.0
        else:
            return None
        return res if 0.05 <= res <= 5.0 else None

    if modo == "vol":
        if u in ("L", "LT", "LTS", "LTR", "LITRO", "LITROS"):
            res = mult * val
        elif u in ("ML", "CC", "CM3"):
            res = mult * val / 1000.0
        else:
            return None
        return res if 0.25 <= res <= 5.0 else None

    return None


def _armar_estructura_cba(items_base: list[dict]) -> dict:
    """Calcula totales, participaciones porcentuales y agrupación alimentaria."""
    total_exacto = sum(
        float(it["subtotal_ars"])
        for it in items_base
        if it.get("precio_mediana_unit_ars") is not None
    )
    total_ae = round(total_exacto)
    total_fam = round(total_ae * FACTOR_FAMILIA_TIPO)

    items_out: list[dict] = []
    grupos_acc: dict[str, dict] = {}
    items_relevados = 0

    for it in items_base:
        sub = float(it["subtotal_ars"] or 0.0)
        tiene_dato = it.get("precio_mediana_unit_ars") is not None
        if tiene_dato:
            items_relevados += 1
        part_pct = round((sub / total_exacto) * 100.0, 2) if total_exacto > 0 and tiene_dato else 0.0
        item_doc = {
            "slug": it["slug"],
            "nombre": it["nombre"],
            "grupo": it["grupo"],
            "cantidad_mensual": it["cantidad_mensual"],
            "unidad": it["unidad"],
            "productos_relevados": int(it["productos_relevados"] or 0),
            "precio_mediana_unit_ars": it["precio_mediana_unit_ars"],
            "subtotal_ars": round(sub, 2),
            "participacion_pct": part_pct,
        }
        items_out.append(item_doc)

        g_slot = grupos_acc.setdefault(
            it["grupo"],
            {"grupo": it["grupo"], "subtotal_exacto": 0.0, "items_count": 0},
        )
        g_slot["subtotal_exacto"] += sub
        if tiene_dato:
            g_slot["items_count"] += 1

    grupos_out = []
    for g in sorted(grupos_acc.values(), key=lambda r: (-r["subtotal_exacto"], r["grupo"])):
        sub_g = round(g["subtotal_exacto"])
        part_g = round((g["subtotal_exacto"] / total_exacto) * 100.0, 1) if total_exacto > 0 else 0.0
        grupos_out.append({
            "grupo": g["grupo"],
            "subtotal_ars": sub_g,
            "participacion_pct": part_g,
            "items_count": g["items_count"],
        })

    return {
        "referencia": "Canasta Básica Alimentaria INDEC (Metodología N° 22 — GBA, Adulto Equivalente)",
        "factor_familia_tipo": FACTOR_FAMILIA_TIPO,
        "items_totales": len(ITEMS_CBA),
        "items_relevados": items_relevados,
        "total_adulto_equivalente_ars": total_ae,
        "total_familia_tipo_ars": total_fam,
        "grupos": grupos_out,
        "items": items_out,
    }


def calcular_cba_diaria(
    con: duckdb.DuckDBPyConnection,
    productos_source: Path | str = PRODUCTOS_PARQUET,
    min_sucursales: int = 5,
) -> dict:
    """Calcula el costo diario de la CBA a precio mediana por kg/L sobre `productos.parquet`."""
    if isinstance(productos_source, Path) or (
        isinstance(productos_source, str)
        and ("/" in productos_source or "\\" in productos_source or productos_source.endswith(".parquet"))
    ):
        src_sql = f"'{Path(productos_source).as_posix()}'"
    else:
        src_sql = str(productos_source)

    rows = con.execute(f"""
        SELECT
            ean,
            nombre,
            categoria,
            n_cadenas,
            n_sucursales,
            precio_mediana,
            t
        FROM {src_sql}
        WHERE precio_mediana > 0
          AND n_sucursales >= {int(min_sucursales)}
    """).fetchall()

    items_base: list[dict] = []
    for slug, nombre, grupo, qty, uref, modo, cats_ok, min_cad, re_inc, re_exc, cortes_set in _ITEMS_COMPILADOS:
        precios_unit: list[float] = []
        for ean, nom, cat, n_cad, _n_suc, p_med, t_txt in rows:
            if cortes_set is not None:
                if ean in cortes_set:
                    precios_unit.append(float(p_med))
                continue
            if cats_ok and cat not in cats_ok:
                continue
            if int(n_cad or 0) < min_cad:
                continue
            if re_inc and not re_inc.search(t_txt or ""):
                continue
            if re_exc and re_exc.search(t_txt or ""):
                continue
            medida = parse_medida(nom, modo=modo)
            if not medida:
                continue
            if slug == "yogur" and medida < 0.85:
                continue
            precios_unit.append(float(p_med) / medida)

        if precios_unit:
            med0 = float(median(precios_unit))
            limpios = [x for x in precios_unit if 0.35 * med0 <= x <= 2.8 * med0]
            med_f = float(median(limpios)) if limpios else med0
            n_prod = len(limpios) if limpios else len(precios_unit)
            p_unit = round(med_f, 2)
            sub = round(p_unit * qty, 2)
        else:
            n_prod = 0
            p_unit = None
            sub = 0.0

        items_base.append({
            "slug": slug,
            "nombre": nombre,
            "grupo": grupo,
            "cantidad_mensual": qty,
            "unidad": uref,
            "productos_relevados": n_prod,
            "precio_mediana_unit_ars": p_unit,
            "subtotal_ars": sub,
        })

    return _armar_estructura_cba(items_base)


def consolidar_cba_mensual(cbas_diarias: list[dict]) -> dict | None:
    """Consolida múltiples CBAs diarias de un mes tomando la mediana por alimento."""
    validas = [c for c in cbas_diarias if isinstance(c, dict) and c.get("items")]
    if not validas:
        return None

    por_slug_precios: dict[str, list[float]] = {}
    por_slug_prods: dict[str, list[int]] = {}
    for c in validas:
        for it in c.get("items", []):
            slug = it.get("slug")
            if not slug:
                continue
            p_u = it.get("precio_mediana_unit_ars")
            if p_u is not None and float(p_u) > 0:
                por_slug_precios.setdefault(slug, []).append(float(p_u))
            n_p = it.get("productos_relevados")
            if n_p is not None:
                por_slug_prods.setdefault(slug, []).append(int(n_p))

    items_base: list[dict] = []
    for slug, nombre, grupo, qty, uref, *_ in ITEMS_CBA:
        vals = por_slug_precios.get(slug, [])
        prods = por_slug_prods.get(slug, [])
        if vals:
            p_unit = round(float(median(vals)), 2)
            sub = round(p_unit * qty, 2)
            n_prod = round(float(median(prods))) if prods else 0
        else:
            p_unit = None
            sub = 0.0
            n_prod = 0
        items_base.append({
            "slug": slug,
            "nombre": nombre,
            "grupo": grupo,
            "cantidad_mensual": qty,
            "unidad": uref,
            "productos_relevados": n_prod,
            "precio_mediana_unit_ars": p_unit,
            "subtotal_ars": sub,
        })

    res = _armar_estructura_cba(items_base)
    if res["total_adulto_equivalente_ars"] <= 0:
        return None
    res["dias_con_cba"] = len(validas)
    return res


# ---------- Gráficos SVG inline ----------


def _fmt_ars_svg(v: float) -> str:
    return "$" + f"{round(v):,}".replace(",", ".")


def _fmt_ars_corto(v: float) -> str:
    if v >= 1_000_000:
        return f"${v / 1_000_000:.2f}M".replace(".", ",")
    if v >= 10_000:
        return f"${round(v / 1000)}k"
    return _fmt_ars_svg(v)


def svg_composicion_cba(grupos: list[dict], total_ae: float) -> str:
    """Gráfico SVG de barras horizontales con el aporte en pesos por grupo de alimentos."""
    filas = [g for g in grupos if float(g.get("subtotal_ars") or 0) > 0]
    if not filas or total_ae <= 0:
        return ""
    filas = sorted(filas, key=lambda g: -float(g["subtotal_ars"]))

    max_v = max(float(g["subtotal_ars"]) for g in filas)
    escala_max = max(math.ceil(max_v / 20_000.0) * 20_000.0, 20_000.0)

    row_h = 28
    pad_l, pad_r, pad_t, pad_b = 175, 118, 18, 28
    w = 740
    h = pad_t + pad_b + row_h * len(filas)
    plot_w = w - pad_l - pad_r

    partes = [
        f'<svg viewBox="0 0 {w} {h}" class="svg-grafico" role="img" '
        f'aria-label="Composición en pesos de la Canasta Básica de Alimentos por grupo">',
        "<title>Composición mensual de la Canasta Básica de Alimentos en supermercados (1 Adulto Equivalente)</title>",
    ]

    paso = max(20_000, int(math.ceil(escala_max / 4.0 / 10_000.0) * 10_000))
    tick = 0
    while tick <= escala_max:
        xx = pad_l + (tick / escala_max) * plot_w
        partes.append(
            f'<line x1="{xx:.1f}" y1="{pad_t}" x2="{xx:.1f}" y2="{h - pad_b}" '
            f'stroke="#e6edf3" stroke-width="1"/>'
        )
        partes.append(
            f'<text x="{xx:.1f}" y="{h - 10}" text-anchor="middle" font-size="10.5" fill="#5e6f80">'
            f'{_fmt_ars_corto(tick)}</text>'
        )
        tick += paso

    for i, g in enumerate(filas):
        val = float(g["subtotal_ars"])
        pct = float(g.get("participacion_pct") or 0.0)
        cy = pad_t + i * row_h + 5
        bar_h = 17
        bw = max((val / escala_max) * plot_w, 2.0)
        color = "#12496b" if i < 2 else "#2a6f97"
        nombre = html.escape(g["grupo"])
        lbl_val = f"{_fmt_ars_svg(val)} ({f'{pct:.1f}'.replace('.', ',')}%)"
        partes.append(
            f'<text x="{pad_l - 10}" y="{cy + 12}" text-anchor="end" font-size="11.5" fill="#1e2b37">'
            f'{nombre}</text>'
        )
        partes.append(
            f'<rect x="{pad_l}" y="{cy}" width="{bw:.1f}" height="{bar_h}" rx="3" fill="{color}"/>'
        )
        partes.append(
            f'<text x="{pad_l + bw + 6:.1f}" y="{cy + 12}" text-anchor="start" font-size="11" '
            f'font-weight="600" fill="#12496b">{lbl_val}</text>'
        )

    partes.append("</svg>")
    return "\n".join(partes)


def svg_evolucion_cba(serie_cba: list[dict]) -> str:
    """Gráfico SVG de barras + línea con la evolución mensual en pesos de la CBA (1 AE)."""
    normalizados = []
    for item in serie_cba:
        cba_obj = item.get("canasta_basica_mes") if isinstance(item.get("canasta_basica_mes"), dict) else item
        total = cba_obj.get("total_adulto_equivalente_ars") if isinstance(cba_obj, dict) else None
        if total is None or float(total) <= 0:
            continue
        normalizados.append({
            "periodo": item["periodo"],
            "total": float(total),
            "var_pct": cba_obj.get("var_mensual_pct"),
        })

    if len(normalizados) < 2:
        return ""

    datos = normalizados[-14:]
    n = len(datos)
    w, h = 760, 290
    pad_l, pad_r, pad_t, pad_b = 64, 28, 38, 50
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b

    vals = [d["total"] for d in datos]
    min_v = min(vals)
    max_v = max(vals)
    span = max(max_v - min_v, max_v * 0.15, 10_000.0)
    min_pad = max(0.0, math.floor((min_v - span * 0.35) / 10_000.0) * 10_000.0)
    max_pad = math.ceil((max_v + span * 0.25) / 10_000.0) * 10_000.0
    v_range = max(max_pad - min_pad, 10_000.0)

    def y_pos(val: float) -> float:
        return pad_t + plot_h * (1.0 - (val - min_pad) / v_range)

    step = plot_w / n
    bar_w = min(34.0, max(12.0, step * 0.48))

    partes = [
        f'<svg viewBox="0 0 {w} {h}" class="svg-grafico" role="img" '
        f'aria-label="Evolución mensual en pesos de la Canasta Básica de Alimentos">',
        "<title>Evolución mensual de la Canasta Básica de Alimentos en supermercados (1 Adulto Equivalente)</title>",
    ]

    partes.append(
        f'<rect x="{pad_l}" y="10" width="12" height="10" rx="2" fill="#7aa6c2"/>'
        f'<text x="{pad_l + 17}" y="19" font-size="11" fill="#445666">Valor mensual en pesos (1 Adulto Equivalente)</text>'
        f'<line x1="{pad_l + 290}" y1="15" x2="{pad_l + 312}" y2="15" stroke="#12496b" stroke-width="2.5"/>'
        f'<circle cx="{pad_l + 301}" cy="15" r="3.5" fill="#12496b"/>'
        f'<text x="{pad_l + 318}" y="19" font-size="11" fill="#12496b" font-weight="600">Tendencia mensual</text>'
    )

    for k in range(5):
        frac = k / 4.0
        yy = pad_t + plot_h * (1.0 - frac)
        val_grid = min_pad + v_range * frac
        partes.append(
            f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{w - pad_r}" y2="{yy:.1f}" '
            f'stroke="#e6edf3" stroke-width="1"/>'
        )
        partes.append(
            f'<text x="{pad_l - 8}" y="{yy + 4:.1f}" text-anchor="end" font-size="10.5" fill="#5e6f80">'
            f'{_fmt_ars_corto(val_grid)}</text>'
        )

    puntos = []
    base_y = pad_t + plot_h
    for idx_pos, d in enumerate(datos):
        cx = pad_l + step * (idx_pos + 0.5)
        yt = y_pos(d["total"])
        bh = max(base_y - yt, 2.0)
        partes.append(
            f'<rect x="{cx - bar_w / 2:.1f}" y="{yt:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" '
            f'rx="3" fill="#7aa6c2" opacity="0.82"/>'
        )
        puntos.append((cx, yt, d["total"], d["var_pct"]))

        per = d["periodo"]
        lbl_x = f"{per[5:7]}/{per[2:4]}"
        partes.append(
            f'<text x="{cx:.1f}" y="{h - pad_b + 16}" text-anchor="middle" font-size="10.5" fill="#445666">'
            f'{lbl_x}</text>'
        )

    pts_str = " ".join(f"{cx:.1f},{yt:.1f}" for cx, yt, _, _ in puntos)
    partes.append(
        f'<polyline fill="none" stroke="#12496b" stroke-width="2.5" points="{pts_str}"/>'
    )
    for idx_pos, (cx, yt, val_t, var_p) in enumerate(puntos):
        partes.append(
            f'<circle cx="{cx:.1f}" cy="{yt:.1f}" r="3.8" fill="#12496b" stroke="#fff" stroke-width="1.5"/>'
        )
        if idx_pos == 0 or idx_pos == len(puntos) - 1 or len(puntos) <= 8:
            partes.append(
                f'<text x="{cx:.1f}" y="{yt - 8:.1f}" text-anchor="middle" font-size="10" '
                f'font-weight="700" fill="#12496b">{_fmt_ars_corto(val_t)}</text>'
            )
        if var_p is not None:
            signo = "+" if float(var_p) > 0 else ""
            v_txt = f"{signo}{float(var_p):.1f}%".replace(".", ",")
            partes.append(
                f'<text x="{cx:.1f}" y="{h - pad_b + 30}" text-anchor="middle" font-size="9.5" '
                f'fill="#5e6f80">{v_txt}</text>'
            )

    partes.append("</svg>")
    return "\n".join(partes)
