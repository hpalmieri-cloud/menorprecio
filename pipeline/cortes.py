"""Clasificación y normalización de cortes de carne fresca por kilogramo.

En el SEPA cada cadena asigna un código interno distinto (prefijo 0 o 2) a los
cortes de carnicería. Este módulo unifica los cortes equivalentes de distintas
cadenas bajo identificadores canónicos (`corte-*`) para poder compararlos por
localidad, cadena y sucursal igual que los productos envasados.
"""
from __future__ import annotations

import duckdb

from config import PRECIOS_CORTES_PARQUET, PRECIOS_PARQUET, RATIO_MINIMO_MEDIANA

# Exclusiones: congelados, fiambres, embutidos, rotisería/comidas preparadas,
# aderezos, especias, pescados y artículos que no son carne fresca de mostrador.
EXCLUIR_NOMBRE = (
    r"(CONGELAD|\bCONG\.?\b|FIAMBR|FIAMB\.|\bJAMON\b|SALAME|SALAMIN|MORTADELA|QUESO|MILANESA DE SOJA|"
    r"VEGGIE|HAMBURGUESA|NUGGET|PATITAS|SALCHICH|CHORIZO|MORCILLA|\bPATE\b|COCID[OA]|"
    r"AHUMA|PANCETA|LONGANIZA|LEBER|FUET|CHISTORRA|ROSTIZAD|ROTIS|AL HORNO|HORNEAD|"
    r"AL VERDEO|A LA CRIOLLA|A LA PROVENZAL|A LA PORTUGUESA|A LA ROMANA|A LA CAZADORA|"
    r"DEMIGLA|CON SALSA|CON PAPAS|REBOZAD|PREFRIT|EMPANAD|RELLEN|ARROLLAD|COMIDA CALIENT|"
    r"CRUJIENTES|FORMITA|FORMADOS|POCHOCLO|TARTA|PIZZA|BOCADITO|MEDALLON|PREC |"
    r"PERRO|GATO|MASCOTA|ADEREZO|MAYONESA|CALDO|SOPA|RAMEN|PIMIENTA|ALBAHACA|RAVIOL|"
    r"MERLUZA|SALMON|PESCADO|FILET DE|ATUN|SARDINA|PAVITA|\bPAVO\b|CONEJO|GUANACO|"
    r'TABLA DE PICADA|PICADA "|PICADA ARABE|PICADA CLASICA|PICADA CRIOLLA|'
    r"PICADA DE FIAMBRE|PICADA D/FIAM|PICADA ITALIANA|PICADA REGIONAL|"
    r"BONDIOLA CRUDA|BONDIOLA FETEAD|BONDIOLA TROZO|BONDIOLA VACIO FETEAD|RECORTES|"
    r"TAPA P/|TAPAS DE|PASCUALINA|REPASADOR|CEPILLO|FUENTE|PYREX|BANDEJA P |PINO |"
    r"CURAD[OA]|\bSECA\b|\bSECO\b|TIPO SUIZO|FINAS HIERBAS|HIERB\.|PORCHETA|SERRAN|"
    r"CAMPO AUSTRAL|PALADINI|BOCATTI|LARIO|GRION|FACUNDO|BAROLO)"
)

EXCLUIR_MARCA = (
    r"(NUESTRA COCINA|PALADINI|BOCATTI|LARIO|ABRATTO|BAROLO|FLOR DE LINARES|GRION|"
    r"CALCHAQUI|CAGNOLI|LAZZARANO|RIOSMA|FOXGARDEN|BIANCHI|EBRO|EL BIERZO|ALIADA|"
    r"MARUCHAN|CATTE|CAMPO AUSTRAL|EL CHAJA|LAS DINAS|MONTE CUDINE|FACUNDO|TRES CRUCES)"
)

# (corte_id, nombre_visible_upper, tipo_carne, regex)
# El orden importa: cortes de cerdo, cordero y pollo van antes de vacuno para
# evitar mezclar cortes con igual nombre (nalga, cuadril, lomo, picada, paleta).
CORTES_CERDO: list[tuple[str, str, str, str]] = [
    ("corte-matambrito-de-cerdo", "MATAMBRITO DE CERDO X KG", "CARNE FRESCA · CERDO",
     r"MATAMBRITO|MATAMBRE\s+(DE\s+|D/)?CERDO"),
    ("corte-pechito-de-cerdo", "PECHITO DE CERDO X KG", "CARNE FRESCA · CERDO",
     r"(PECHITO|PECHO)\s+(CON\s+MANTA\s+)?(DE\s+|D/)?CERDO|PECHITO\s+CON\s+MANTA|PECHO\s+CON\s+MANTA|PECHO\s+C\s+MANTA|RIBS?\s+(DE\s+)?CERDO|RIBBS\s+CERDO"),
    ("corte-bondiola-de-cerdo", "BONDIOLA DE CERDO X KG", "CARNE FRESCA · CERDO",
     r"\bBONDIOLA\b"),
    ("corte-carre-de-cerdo", "CARRÉ DE CERDO X KG", "CARNE FRESCA · CERDO",
     r"\bCARRE\b"),
    ("corte-solomillo-de-cerdo", "SOLOMILLO DE CERDO X KG", "CARNE FRESCA · CERDO",
     r"\bSOLOMILLO\b"),
    ("corte-costillitas-de-cerdo", "COSTILLITAS DE CERDO X KG", "CARNE FRESCA · CERDO",
     r"(COSTILLITAS?|COSTILLAR|CHURRASQUITO|CHURRASCO|BIFE|ENTRECOT|ASADO)\s+.*\bCERDO\b|\bCERDO\b.*(COSTILLITAS?|COSTILLAR|CHURRASQUITO|ASADO)"),
    ("corte-bola-de-lomo-cerdo", "BOLA DE LOMO DE CERDO X KG", "CARNE FRESCA · CERDO",
     r"\bBOLA\s+(DE\s+)?LOMO\s+(DE\s+|D/)?CERDO"),
    ("corte-lomo-de-cerdo", "LOMO DE CERDO X KG", "CARNE FRESCA · CERDO",
     r"\bLOMO\s+(DE\s+|D/)?CERDO"),
    ("corte-paleta-de-cerdo", "PALETA DE CERDO X KG", "CARNE FRESCA · CERDO",
     r"\bPALETA\s+(DE\s+|D/)?CERDO|\bPALETA\s+DE\s+LECHON"),
    ("corte-carne-picada-cerdo", "CARNE PICADA DE CERDO X KG", "CARNE FRESCA · CERDO",
     r"(CARNE\s+)?(PICADA|MOLIDA)\s+(DE\s+|D/)?CERDO"),
    ("corte-nalga-de-cerdo", "NALGA DE CERDO X KG", "CARNE FRESCA · CERDO",
     r"\bNALGA\s+(DE\s+|D/)?CERDO"),
    ("corte-cuadril-de-cerdo", "CUADRIL DE CERDO X KG", "CARNE FRESCA · CERDO",
     r"\bCUADRIL\s+(DE\s+|D/)?CERDO"),
    ("corte-cuadrada-de-cerdo", "CUADRADA DE CERDO X KG", "CARNE FRESCA · CERDO",
     r"\bCUADRADA\s+(DE\s+|D/)?CERDO"),
    ("corte-lechon", "LECHÓN FRESCO X KG", "CARNE FRESCA · CERDO",
     r"\bLECHON\b"),
]

CORTES_OTROS: list[tuple[str, str, str, str]] = [
    ("corte-cordero", "CORDERO FRESCO X KG", "CARNE FRESCA · CORDERO",
     r"\bCORDERO\b"),
    ("corte-suprema-de-pollo", "PECHUGA / SUPREMA DE POLLO X KG", "CARNE FRESCA · POLLO",
     r"\bSUPREMAS?\b|\bPECHUGAS?\b"),
    ("corte-pata-muslo", "PATA Y MUSLO DE POLLO X KG", "CARNE FRESCA · POLLO",
     r"PATA\s*(Y\s*)?MUSLO|CUARTO\s+TRASERO|CUARTO\s+DE\s+POLLO"),
    ("corte-muslo-de-pollo", "MUSLO DE POLLO X KG", "CARNE FRESCA · POLLO",
     r"\bMUSLOS?\b"),
    ("corte-pata-de-pollo", "PATA DE POLLO X KG", "CARNE FRESCA · POLLO",
     r"\bPATAS?\s+(DE\s+)?POLLO|\bPATA\s+(FRESCA|EL\s+MERCADO)"),
    ("corte-pollo-entero", "POLLO ENTERO FRESCO X KG", "CARNE FRESCA · POLLO",
     r"\bPOLLO\s+(ENTERO|FRESCO|A\s*\(|ESP\.?REFRIG|PARRILLERO)"),
]

CORTES_VACUNO: list[tuple[str, str, str, str]] = [
    ("corte-tapa-de-asado", "TAPA DE ASADO X KG", "CARNE FRESCA · VACUNO",
     r"TAPA\s+(DE\s+|D\.)?ASADO"),
    ("corte-tapa-de-nalga", "TAPA DE NALGA X KG", "CARNE FRESCA · VACUNO",
     r"TAPA\s+(DE\s+|D\.)?NALGA"),
    ("corte-tapa-de-cuadril", "TAPA DE CUADRIL (PICAÑA) X KG", "CARNE FRESCA · VACUNO",
     r"TAPA\s+(DE\s+|D\.)?CUADRIL|\bPICANHA\b|\bPICANA\b"),
    ("corte-tapa-de-bife", "TAPA DE BIFE X KG", "CARNE FRESCA · VACUNO",
     r"TAPA\s+(DE\s+|D\.)?BIFE"),
    ("corte-colita-de-cuadril", "COLITA DE CUADRIL X KG", "CARNE FRESCA · VACUNO",
     r"COLITA\s+(DE\s+|D\.)?CUADRIL"),
    ("corte-bola-de-lomo", "BOLA DE LOMO X KG", "CARNE FRESCA · VACUNO",
     r"BOLA\s+(DE\s+)?LOMO"),
    ("corte-ojo-de-bife", "OJO DE BIFE X KG", "CARNE FRESCA · VACUNO",
     r"OJO\s+DE\s+BIFE"),
    ("corte-bife-ancho", "BIFE ANCHO X KG", "CARNE FRESCA · VACUNO",
     r"BIFE\s+ANCHO"),
    ("corte-bife-angosto", "BIFE ANGOSTO / DE CHORIZO X KG", "CARNE FRESCA · VACUNO",
     r"BIFE\s+ANGOSTO|BIFE\s+DE\s+CHORIZO"),
    ("corte-bife-americano", "BIFE AMERICANO X KG", "CARNE FRESCA · VACUNO",
     r"BIFE\s+AMERICANO"),
    ("corte-bife-de-vacio", "BIFE DE VACÍO X KG", "CARNE FRESCA · VACUNO",
     r"BIFE\s+DE\s+VACIO"),
    ("corte-carne-picada-especial", "CARNE PICADA ESPECIAL X KG", "CARNE FRESCA · VACUNO",
     r"(CARNE\s+)?(PICADA|MOLIDA)\s+(ESPECIAL|MAGRA|PREMIUM|SELECCION|TARTARE|DE\s+NALGA|DESGRASADA)"),
    ("corte-carne-picada-comun", "CARNE PICADA COMÚN X KG", "CARNE FRESCA · VACUNO",
     r"(CARNE\s+)?(PICADA|MOLIDA)\b"),
    ("corte-asado", "ASADO / TIRA DE ASADO X KG", "CARNE FRESCA · VACUNO",
     r"\bASADO\b|\bCOSTILLAR\b|\bENTRE\s+COSTILLA\b"),
    ("corte-vacio", "VACÍO X KG", "CARNE FRESCA · VACUNO",
     r"^VACIO\b|\bVACIO\s+(NOVILL|TERNER|BANDEJA|MOSTRADOR|X\s*KG|E/V|SC|\(M\)|\(E\)|ABC|BJA|AL\s+VACIO|SELECC)"),
    ("corte-cuadril", "CUADRIL X KG", "CARNE FRESCA · VACUNO",
     r"\bCUADRIL\b"),
    ("corte-nalga", "NALGA X KG", "CARNE FRESCA · VACUNO",
     r"\bNALGA\b"),
    ("corte-peceto", "PECETO X KG", "CARNE FRESCA · VACUNO",
     r"\bPECETO\b"),
    ("corte-cuadrada", "CUADRADA X KG", "CARNE FRESCA · VACUNO",
     r"\bCUADRADA\b"),
    ("corte-lomo", "LOMO X KG", "CARNE FRESCA · VACUNO",
     r"\bLOMO\b"),
    ("corte-roast-beef", "ROAST BEEF / AGUJA X KG", "CARNE FRESCA · VACUNO",
     r"ROAST\s*BEEF|\bROSBIF\b|\bAGUJA\b"),
    ("corte-paleta", "PALETA X KG", "CARNE FRESCA · VACUNO",
     r"\bPALETA\b"),
    ("corte-matambre", "MATAMBRE X KG", "CARNE FRESCA · VACUNO",
     r"\bMATAMBRE\b"),
    ("corte-centro-de-entrana", "CENTRO DE ENTRAÑA X KG", "CARNE FRESCA · VACUNO",
     r"(CENTRO|FALSA)\s+(DE\s+)?ENTRANA"),
    ("corte-entrana", "ENTRAÑA X KG", "CARNE FRESCA · VACUNO",
     r"\bENTRANA\b"),
    ("corte-osobuco", "OSOBUCO X KG", "CARNE FRESCA · VACUNO",
     r"\bOSOBUCO\b"),
    ("corte-falda", "FALDA X KG", "CARNE FRESCA · VACUNO",
     r"\bFALDA\b"),
    ("corte-tortuguita", "TORTUGUITA X KG", "CARNE FRESCA · VACUNO",
     r"\bTORTUGUITA\b"),
    ("corte-palomita", "PALOMITA / CHINGOLO X KG", "CARNE FRESCA · VACUNO",
     r"\bPALOMITA\b|\bCHINGOLO\b"),
    ("corte-marucha", "MARUCHA X KG", "CARNE FRESCA · VACUNO",
     r"\bMARUCHA\b"),
    ("corte-carnaza", "CARNAZA X KG", "CARNE FRESCA · VACUNO",
     r"\bCARNAZA\b"),
    ("corte-azotillo", "AZOTILLO X KG", "CARNE FRESCA · VACUNO",
     r"\bAZOTILLO\b"),
    ("corte-espinazo", "ESPINAZO X KG", "CARNE FRESCA · VACUNO",
     r"\bESPINAZO\b"),
]

TODOS_CORTES = CORTES_CERDO + CORTES_OTROS + CORTES_VACUNO
META_CORTES = {slug: (nombre, tipo) for slug, nombre, tipo, _ in TODOS_CORTES}


def _case_corte_sql() -> str:
    ramas = []
    for slug, _, _, pat in CORTES_CERDO + CORTES_OTROS:
        ramas.append(f"WHEN regexp_matches(t, '{pat}') THEN '{slug}'")
    ramas.append(r"WHEN regexp_matches(t, '\b(CERDO|PORCIN|POLLO|CORDERO|LECHON)\b') THEN NULL")
    for slug, _, _, pat in CORTES_VACUNO:
        ramas.append(f"WHEN regexp_matches(t, '{pat}') THEN '{slug}'")
    return "\n        ".join(ramas)


def construir_precios_cortes(con: duckdb.DuckDBPyConnection) -> int:
    """Genera `precios_cortes.parquet` con el mejor precio por corte y sucursal."""
    con.execute("DROP TABLE IF EXISTS meta_cortes")
    con.execute(
        "CREATE TEMP TABLE meta_cortes (corte_id VARCHAR PRIMARY KEY, nombre VARCHAR, marca VARCHAR)"
    )
    con.executemany(
        "INSERT INTO meta_cortes VALUES (?, ?, ?)",
        [(slug, nombre, tipo) for slug, nombre, tipo, _ in TODOS_CORTES],
    )

    case_sql = _case_corte_sql()
    con.execute(f"""
        CREATE OR REPLACE TABLE precios_cortes AS
        WITH base AS (
            SELECT
                p.*,
                strip_accents(upper(trim(p.nombre))) AS t
            FROM '{PRECIOS_PARQUET.as_posix()}' p
            WHERE (p.ean LIKE '2%' OR p.ean LIKE '0%')
              AND (
                  upper(coalesce(p.unidad, '')) IN ('KG', 'KGM', 'KGR', 'KGS', 'KILO', 'KILOS')
                  OR regexp_matches(upper(p.nombre), '(X\\s*KG|1\\s*KG|-1-KG)')
              )
              AND (p.cantidad IS NULL OR (p.cantidad >= 0.8 AND p.cantidad <= 1.2))
              AND p.precio_lista >= 2000
              AND NOT regexp_matches(strip_accents(upper(p.nombre)), '{EXCLUIR_NOMBRE}')
              AND NOT regexp_matches(strip_accents(upper(coalesce(p.marca, ''))), '{EXCLUIR_MARCA}')
        ),
        clas AS (
            SELECT
                *,
                CASE
                {case_sql}
                    ELSE NULL
                END AS corte_id
            FROM base
        ),
        por_suc AS (
            -- Si una sucursal tiene más de un SKU del mismo corte (ej. estándar y selección),
            -- se queda con el precio más barato disponible en esa sucursal.
            SELECT
                id_comercio,
                id_bandera,
                id_sucursal,
                suc_key,
                corte_id AS ean,
                precio_lista,
                promo1,
                promo1_leyenda,
                promo2,
                promo2_leyenda,
                1.0 AS cantidad,
                'KG' AS unidad,
                bandera,
                razon_social,
                sucursal,
                tipo,
                calle,
                numero,
                localidad,
                provincia,
                lat,
                lng
            FROM (
                SELECT *,
                       ROW_NUMBER() OVER (PARTITION BY corte_id, suc_key ORDER BY precio_lista ASC) AS rn
                FROM clas
                WHERE corte_id IS NOT NULL
            )
            WHERE rn = 1
        ),
        stats AS (
            SELECT
                ean,
                MEDIAN(precio_lista) AS med,
                COUNT(DISTINCT id_comercio) AS n_cadenas
            FROM por_suc
            GROUP BY ean
        )
        SELECT
            ps.id_comercio,
            ps.id_bandera,
            ps.id_sucursal,
            ps.suc_key,
            ps.ean,
            mc.nombre,
            mc.marca,
            ps.precio_lista,
            ps.promo1,
            ps.promo1_leyenda,
            ps.promo2,
            ps.promo2_leyenda,
            ps.cantidad,
            ps.unidad,
            ps.bandera,
            ps.razon_social,
            ps.sucursal,
            ps.tipo,
            ps.calle,
            ps.numero,
            ps.localidad,
            ps.provincia,
            ps.lat,
            ps.lng
        FROM por_suc ps
        JOIN stats s ON ps.ean = s.ean
        JOIN meta_cortes mc ON ps.ean = mc.corte_id
        WHERE s.n_cadenas >= 2
          AND NOT (s.n_cadenas >= 3 AND ps.precio_lista < s.med * {RATIO_MINIMO_MEDIANA})
          AND NOT (s.n_cadenas >= 3 AND ps.precio_lista > s.med * 2.2)
    """)

    con.execute(
        f"COPY precios_cortes TO '{PRECIOS_CORTES_PARQUET.as_posix()}' "
        "(FORMAT PARQUET, COMPRESSION ZSTD)"
    )
    n_cortes = con.execute("SELECT COUNT(DISTINCT ean) FROM precios_cortes").fetchone()[0]
    n_filas = con.execute("SELECT COUNT(*) FROM precios_cortes").fetchone()[0]
    print(f"Carne fresca: {n_cortes} cortes canónicos · {n_filas:,} precios por sucursal")
    return n_cortes
