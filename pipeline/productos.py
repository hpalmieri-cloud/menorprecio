"""Construye el maestro de productos y asigna categorías.

El volcado del SEPA no trae rubro ni subcategoría: se clasifica por palabras
clave sobre nombre y marca. Las reglas son explícitas y ordenadas.
"""
from __future__ import annotations

import duckdb

from config import (
    DATA,
    PRECIOS_CORTES_PARQUET,
    PRECIOS_PARQUET,
    PRODUCTOS_PARQUET,
    RATIO_MAXIMO_MEDIANA,
    RATIO_MINIMO_MEDIANA,
)
from cortes import construir_precios_cortes

# Reglas puntuales evaluadas antes de CATEGORIAS para resolver choques de palabras
# (ej. el vino "Perro Callejero", libros con prefijo "LB ", snacks sabor queso, premezclas).
EXCEPCIONES: list[tuple[str, str]] = [
    ("bebidas", r"PERRO CALLEJERO"),
    ("otros", r"^LB "),
    ("almacen", r"(GALLETIT|PALITOS SALADOS|PAPAS FRITAS|SNACK|CHIZITO|CHEETOS|DORITOS|TRAVIATA|BIZCOCHO|GRISIN|TOSTADIT|TWISTOS).*QUESO|KESITAS"),
    ("almacen", r"PRE ?MEZCLA|PEMEZCLA"),
]

# (slug, nombre visible, patrón) — el primero que coincide gana.
#
# Dos reglas al tocar esto:
#  1. Orden por especificidad: mascotas y bebés antes de carnes/almacén, porque
#     "ALIM. P/GATOS ... PESCADO" o "LECHE INFANTIL" mencionan palabras de otras
#     categorías.
#  2. Anclar con \b los tokens cortos. Sin ancla, "CRIOLLA" cae en bazar (OLLA),
#     "TIRABUZÓN" en textil (BUZO), "DIAMANTADO" en textil (MANTA) y
#     "SENSODYNE" en textil (BODY).
CATEGORIAS: list[tuple[str, str, str]] = [
    ("mascotas", "Mascotas", r"ALIM\.?\s*(SECO|HUMEDO|P/|PARA)?\s*(PERRO|GATO|GATITO|CACHORRO)|P/PERROS?|PARA PERROS?|P/GATOS?|PARA GATOS?|PERRO\s+(ADULTO|CACHORRO|PEQ|MED|GDE|MINI|SECO|HUMEDO)|\bPERROS?\b|\bGATOS?\b|GATITOS?|MASCOTA|BALANCEADO|WHISKAS|PEDIGREE|DOG CHOW|CAT CHOW|DOGUI|\bGATI\b|PURINA|NUTRECAT|PRO PLAN|EUKANUBA|MISTER DOG|DENTASTIX|ARENA SANITARIA|ARENA MINERAL|ARENA AGLUTINANTE|ARENA PARA GATO|PIEDRAS SANITARIAS|\bPRETAL\b|\bCORREA\b"),
    ("limpieza", "Limpieza", r"LAVANDINA|DETERGENTE|LAV\.?\s*ZORRO|APRESTO|PLANCHA FACIL|JABON\s+(EN\s+)?POLVO|JABON\s+LIQ[A-Z.]*\s+(P/?|PARA\s+)?(ROPA|DILU|CONCENT|MATIC|LAVAD)|JABON\s+(P/?\s*)?ROPA|JABON\s+.*(\bALA\b|\bSKIP\b|\bARIEL\b|\bDRIVE\b|\bZORRO\b|WOOLITE|CAMELLITO)|SUAVIZANTE|LIMPIADOR|\bLIMPIA|LIMP\.?\s*(CREMOSO|VIDRIO|PISO|BANO|BAÑO|MUEBLE|MULTIUSO|INODORO|LIQ|DESENG)|ANTIGRASA|DESENGRAS|DESINFECT|CLORO|TRAPO|TRAPERO|MEDIA NARANJA|MICROFIBRA|REJILLA|FRANELA|PANO ABSORBENTE|PAÑO ABSORBENTE|ESCOBA|ESCOBILLON|LAVAVAJILLA|BOLSA\s*(DE|D/)\s*RESI|RESIDUOS?|\bASURIN\b|ROLLOS?\s*(DE\s+|D/)?COCINA|PAPEL DE ALUMINIO|FOSFORO|\bVELA|INSECTICIDA|AROMATIZ|DESOD(ORANTE)?\.?\s*(DE\s+)?AMB(IENTE|\b)|\bPOETT\b|\bGLADE\b|\bLYSOFORM\b|\bAIR WICK\b|\bCIF\b|HARPIC|AYUDIN|VANISH|MAGISTRAL|\bPATO\b|MR MUSCULO|QUITAMANCHAS|LUSTRAMUEBLE|\bGUANTES?\b|LAVAVAJILLAS|\bRAID\b|\bPOMADA\b|\bCALZADO\b|\bINODORO\b|\bCANASTA\b|ESPONJA|SCOTCH BRITE|DESTAPA|DESTAPADOR|PLOMERO"),
    ("higiene", "Higiene y perfumería", r"SHAMP|ACONDICION|\bACOND\b|JABON DE TOCADOR|\bJABON|DESOD|ANTITRANSP|ANTIRANSP|\bANTITR|PASTA DENTAL|\bDENTAL\b|\bCEPILLO|ENJUAGUE|BUCAL|PAPEL HIGIENICO|TOALLA HIG|TOALLITAS|TOALLAS HUMEDAS|\bPANAL|\bPAÑAL|\bTAMPON|PROTECTOR|PROT\.?\s*(DIAR|SOLAR|LABIAL|INCONT|FEM|LARG|NORM|RESP|CAREFREE|KOTEX|NOSOTRAS|DONCELLA|SIEMPRE|PLENITUD|LADYSOFT)|PERFUME|AFEIT|MAQUILLAJE|CREMA CORP|CREMA FACIAL|\bNIVEA\b|TORTULAN|GARNIER|FRUCTIS|HAIR FOOD|KOLESTON|COLOR PERM|ALGODON|HISOPO|QUITAESMALTE|TINTURA|COLORACION|PEDICO|\bAPOSITO|CURITA|HIGIENIC|AGUA OXIGENADA|^ALCOHOL\b|ALCOHOL\s+(ETILIC|EN\s+GEL|GEL|PURO|MEDICIN|BORICAD|FINO|SANITIZ|SPRAY|PORTA|BIALCOHOL|ALCOPROTECT)|BI-?ALCOHOL|\bGEL\b|DESMAQUILL|\bSH\.|\bDEO\b|\bDES AER\b|\bTALCO\b|\bCERA\b|DEPILATORIA|\bPAÑUELO|\bPANUELO|ESCARBADIENTE|\bBIC\b|MAQUINA DESECHABLE|MAQUINA DE AFEITAR"),
    ("bebes", "Bebés", r"\bBEBES?\b|INFANTIL|MAMADERA|CHUPETE|PAMPERS|HUGGIES|BABYSEC|LECHE INFANTIL|LECHE.*\bNIDO\b|\bNIDO\b.*(LECHE|ETAPA|FORTIGROW|LACTOSA|NESTLE|ECOSORBETE)|NESTLE\s+NIDO|FORMULA LACTEA|ETAPA [0-9]"),
    ("lacteos", "Lácteos", r"LECHE|YOGUR|YOGHURT|\bYOG\.|\bYOG\b|QUESO|MANTECA|\bMANT\.|MARGARINA|CREMA DE LECHE|RICOTA|RICOTTA|Q\.? ?PROCESADO|QSO|SERENISIMA|MILKOUT|DULCE DE LECHE"),
    ("bebidas", "Bebidas", r"\bAGUA\b|GASEOSA|DOBLE COLA|JUGOS?|\bJUGO\b|\bBAGGIO\b|\bLEVITE\b|VILLA DEL SUR|ICE TEA|\bFIZZ\b|GIN ?TONIC|CERVEZA|VINO|MALBEC|CHARDONNAY|CABERNET|PINOT NOIR|TORRONTES|FERNET|COCA|PEPSI|\bSODA\b|SIFON|LIMONADA|ISOTONIC|ENERGIZ|AMARGO|CHAMPAGNE|ESPUMANTE|FRIZANTE|FRIZZANTE|FRIZZE|SIDRA|WHISKY|VODKA|SMIRNOFF|\bGIN\b|LICOR|APERITIV|APERIT\.|SABORIZADA|\bBEBIDA|\bBEB\.|NECTAR|\bMALTA\b|VERMOUTH"),
    ("almacen", "Almacén", r"ARROZ|FIDEOS?|FID\.|NOODLES|RAVIOL|CAPEL+ET+INI|SORRENTINO|HARINA|ACEITE|AZUCAR|YERBA|\bHRB\b|\bMATE\b|MATECOCIDO|CAFE|\bTE\b|INFUSION|\bSAL\b|LENTEJ|GARBANZO|\bPURE\b|PULPA DE TOMATE|SALSA|ADEREZO|MAYONESA|MOSTAZA|KETCHUP|ATUN|SARDINA|GALLETIT|GALL\.|GALLET|\bGALLE|BISCUIT|ALMOHADITA|BIZCOCHO|CHOCLO|ARVEJA|POLENTA|REBOZADOR|CALDO|SOPA|MERMELADA|\bMIEL\b|CACAO|CHOC(OLATE)?|CHCOLATE|ALFAJOR|GOLOSINA|CARAMELO|\bCARAM|\bCHICLE|\bPASTILLA|TIC TAC|MENTITAS|GELATINA|\bGOMAS FRUTALES|GOMITAS?|^DULCE\b|\bDULCE DE|ESNAOLA|BEEPURE|SNACK|PAPAS FRITAS|PALITOS SALADOS|TOSTADITAS|TWISTOS|\bCHIPS\b|\bMANI\b|MAIZ SALADO|MAIZ PISINGALLO|COPOS DE MAIZ|REDONDITOS CHOC|FIBRA BASTON|GRANOLA|GRISINES|HUMMUS|POSTRE|ALMIDON|SEMOLA|CONDIMENTO|SAZONADOR|SABORIZADOR|MIX DE SABORES|OREGANO|PIMENTON|PIMIENTA|COMINO|CLAVO DE OLOR|COCO RALLADO|POLVO P/(BROWNIE|TORTA|BUDIN)|\bCHIPA\b|TOMATE PELADO|TOMATE TRITURADO|TOMATE PERITA|TOMATE CUBETEADO|TOMATE EN LATA|EXTRACTO (SIMPLE )?DE TOMATE|VEGETAL(ES)? DESHIDR|CEBOLLA DESHID|AJO TRITURADO|AJO DESHID|AJO EN POLVO|VINAGRE|TUBO DE MAIZ|PALITOS|KRACH|CHUPETIN|BOCADITO|BANANITA|BOMBON|EDULCORANTE|ENDULZANTE|\bFLAN\b|POLVO PARA HORNEAR|\bOBLEA|SERENITO|AVENA|CEREAL|ARITOS FRUT|\bBARRA\b|BARRITA|RISOTTO|GUISO|LOCRO|NOQUIS?|TORTILLA|SEMILLAS|FRUTOS SECOS|PASAS DE UVA|ESENCIA|ACEITUNA|NACHO|TOSTITOS|\bMERM\.|\bCER\.|NESTUM|COCTEL|DURAZNOS?\s+(ALCO|PIACERE|EN MITADES|AMARILLOS|AL NATURAL)|ZUMMY|BOLSAS? PARA HORNO KNORR"),
    ("panificados", "Panificados", r"\bPAN\b|PAN RALLADO|FACTURA|MEDIALUNA|BUDIN|BIZCOCHUELO|TOSTADA|\bTARTA|PASCUALINA|HOJALDR|RAPIDITA|\bWRAPS?\b|PIONONO|MASAS|TAPAS?\s+(PARA\s+)?EMPANAD|TAPA\s+P/EMPANAD|LEVADURA"),
    ("congelados", "Congelados", r"CONGELAD|HELADO|PALITO HEL\.|TORPEDO|SIN PARAR|FRANUI|FRAMBUESAS.*CHOC|PIZZA|EMPANADA|HAMBURGUESA|NUGGET|PATITAS|SUPREMITAS|PAPAS PRE ?FRITAS|MC CAIN|\bHIELO\b|VEGGIE|VEGETALEX|MEDALLON VEG"),
    ("carnes", "Carnes y pescados", r"CARNE|POLLO|CERDO|PESCADO|MILANESA|\bMILAS?\b|CHORIZO|JAMON|SALCHICH|MORCILLA|ASADO|BIFE|PECHUGA|\bPECHO\b|COSTILLA|PANCETA|BONDIOLA|MATAMBRE|POLLERIA|CARNICERIA|\bLOMO\b|CHURRASCO|OSOBUCO|LEBERWURST|SALAME|\bFUET\b|MORTADELA|SALAMIN"),
    ("electro", "Electrodomésticos", r"HELADERA|LAVARROPA|LAVASECARROPA|SECARROPA|TELEVISOR|\bTV\b|MICROONDAS|AIRE ACONDICIONADO|\bCOCINA\s+(FLORENCIA|ESCORIAL|ORBIS|LONGVIE|PATRICK|WHIRLPOOL|DREAN|GAFA|VOLCAN|USMAN|MORELLI|DOMEC|ARISTON|ELECTROLUX|CANDY|PHILCO|ATMA|LILIANA|PEABODY|ULTRACOMB|4 HORN|5 HORN|INOX|ELECTRIC|GAS)|CELULAR|NOTEBOOK|COMPUTADORA|\bTABLET\b|VENTILADOR|LICUADORA|PLANCHA|TOSTADOR|PARLANTE|AURICULAR|PAVA ELECTRICA|JARRA ELECTRICA|CAFETERA|ASPIRADORA|CARGADOR|HDMI|ZAPATILLA.{0,40}(MT|METROS|INTERRUPTOR|TOMAS)"),
    ("frutas_verduras", "Frutas y verduras", r"MANZANA|BANANA|\bPAPAS?\b|TOMATE|CEBOLLA|ZANAHORIA|LECHUGA|LIMON|NARANJA|\bPERA\b|FRUTILLA|ZAPALLO|ZAPALLITO|VERDURA|FRUTA|PALTA|BROCOLI|COLIFLOR|\bAPIO\b|\bACELGA\b|ESPINACA|REPOLLO|REMOLACHA|BATATA|ARANDANO|FRAMBUESA|CEREZA|DURAZNO|\bUVA\b|MANDARINA|POMELO|\bKIWI\b|ANANA|SANDIA|MELON|\bAJO EN MALLA\b|CHOCLO FRESCO"),
    ("bazar", "Bazar y deco", r"\bGLOBO|\bSAHUMERIO|SAHUMADOR|HORNILLO|MARCADOR|\bESFERAS?\b|\bPORTAVELA|\bVASO|\bPLATOS?\b|\bCUBIERTO|\bOLLA|\bSARTEN|FREIDOR|\bTUPPER|\bORGANIZADOR|\bPERCHA|\bJUGUETE|\bPILAS?\b|HALLOWEEN|\bADORNO|\bDECORAC|\bBANDEJA|\bJARRA|\bJARRO|\bMUG\b|\bTAZA|\bBOWL\b|\bTENEDOR|\bCUCHILLO|\bCUCHARA|ZIPLOC|SEPARATA|ECOBOLSAS|BOLSA\s+(HERMETICA|MULTIUSO|FREEZER|P/FREEZER|PARA FREEZER|P/ALIM|P/HORNO|FRISELINA|SPARTA|HARRY POTTER|TASK|ECO|REUTILIZ|TERMICA)|CLIP SUJETA BOLSA|\bADHESIVO|MACETA"),
    ("textil", "Textil y hogar", r"\bTOALLON|\bSABANA|\bALMOHADON|\bFUNDA|\bACOLCHADO|\bMANTA|\bREPASADOR|\bREMERA|\bBERMUDA|\bPIJAMA|\bBOXER|\bMEDIAS|\bSANDALIA|\bZAPATILLA|\bBUZO|\bCAMPERA|\bPANTALON|\bCALZAS?\b|\bCONJUNTO|\bCAMISA|\bBLUSA|\bVESTIDO|\bPOLLERA|\bCORPINO|^HG "),
    ("construccion", "Construcción", r"CEMENTO|^CAL |LADRILLO|PINTURA|HIERRO|\bCERAMICA\b|PORCELANATO|YESO|ARENA\s+(FINA|GRUESA|DE CONSTR|X \d)|MALLA|\bCHAPA\b|\bTUBO\b|\bCABLE\b|CANILLA|PEGAMENTO|\bTORNILLO|\bCLAVO\b|\bMARTILLO"),
]

FALLBACK = ("otros", "Otros")


def _case_sql() -> str:
    ramas = []
    for slug, patron in EXCEPCIONES:
        ramas.append(f"WHEN regexp_matches(t, '{patron}') THEN '{slug}'")
    for slug, _, patron in CATEGORIAS:
        ramas.append(f"WHEN regexp_matches(t, '{patron}') THEN '{slug}'")
    return "\n        ".join(ramas)


def construir() -> None:
    con = duckdb.connect()
    con.execute(f"CREATE VIEW p AS SELECT * FROM '{PRECIOS_PARQUET.as_posix()}'")

    construir_precios_cortes(con)

    case = _case_sql()
    con.execute(f"""
        CREATE OR REPLACE TABLE productos AS
        WITH por_cadena AS (
            SELECT
                ean,
                id_comercio,
                MEDIAN(precio_lista) AS med_cad
            FROM p
            GROUP BY ean, id_comercio
        ),
        stats AS (
            SELECT
                ean,
                MEDIAN(med_cad) AS med,
                COUNT(*) AS n_cadenas
            FROM por_cadena
            GROUP BY ean
        ),
        p_valido AS (
            SELECT p.*
            FROM p
            JOIN stats s ON p.ean = s.ean
            WHERE NOT (
                s.n_cadenas >= 3
                AND (
                    p.precio_lista < s.med * {RATIO_MINIMO_MEDIANA}
                    OR p.precio_lista > s.med * {RATIO_MAXIMO_MEDIANA}
                )
            )
        ),
        base AS (
            SELECT
                ean,
                arg_max(nombre, length(nombre))                       AS nombre,
                arg_max(marca, coalesce(length(marca), 0))            AS marca,
                COUNT(DISTINCT id_comercio)                           AS n_cadenas,
                COUNT(DISTINCT suc_key)                               AS n_sucursales,
                MIN(precio_lista)                                     AS precio_min,
                MEDIAN(precio_lista)                                  AS precio_mediana,
                MAX(precio_lista)                                     AS precio_max,
                arg_min(bandera, precio_lista)                        AS mejor_bandera,
                arg_min(localidad, precio_lista)                      AS mejor_localidad,
                arg_min(precio_lista, precio_lista)                   AS mejor_precio
            FROM p_valido
            GROUP BY ean
        ),
        clasificados AS (
            SELECT *,
                CASE
            {case}
                    ELSE '{FALLBACK[0]}'
                END AS categoria,
                coalesce(nullif(upper(trim(marca)), 'SIN MARCA'), nullif(upper(trim(marca)), 'S/D'), nullif(upper(trim(marca)), 'GENERICO')) AS marca_limpia
            FROM (
                SELECT *, strip_accents(nombre) || ' ' || coalesce(strip_accents(marca), '') AS t
                FROM base
            )
        ),
        cortes_base AS (
            SELECT
                ean,
                any_value(nombre)                                     AS nombre,
                any_value(marca)                                      AS marca,
                COUNT(DISTINCT id_comercio)                           AS n_cadenas,
                COUNT(DISTINCT suc_key)                               AS n_sucursales,
                MIN(precio_lista)                                     AS precio_min,
                MEDIAN(precio_lista)                                  AS precio_mediana,
                MAX(precio_lista)                                     AS precio_max,
                arg_min(bandera, precio_lista)                        AS mejor_bandera,
                arg_min(localidad, precio_lista)                      AS mejor_localidad,
                arg_min(precio_lista, precio_lista)                   AS mejor_precio
            FROM '{PRECIOS_CORTES_PARQUET.as_posix()}'
            GROUP BY ean
        ),
        cortes_clasificados AS (
            SELECT
                *,
                strip_accents(nombre) || ' ' || coalesce(strip_accents(marca), '') AS t,
                'carne_fresca' AS categoria,
                marca AS marca_limpia
            FROM cortes_base
        )
        SELECT * FROM clasificados
        UNION ALL
        SELECT * FROM cortes_clasificados
    """)

    con.execute(
        f"COPY productos TO '{PRODUCTOS_PARQUET.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)"
    )

    print(f"{'categoría':24} {'productos':>10}")
    for slug, n in con.execute(
        "SELECT categoria, COUNT(*) FROM productos GROUP BY 1 ORDER BY 2 DESC"
    ).fetchall():
        print(f"{slug:24} {n:10,}")


if __name__ == "__main__":
    construir()
