"""Pruebas unitarias y de simulación de 15 meses para el módulo histórico."""
from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path

import duckdb

from historico import actualizar_historico, svg_evolucion_mensual

NOMBRES_CAT = {
    "almacen": "Almacén",
    "lacteos": "Lácteos",
    "electro": "Electrodomésticos",
}


def _crear_tabla_dia(
    con: duckdb.DuckDBPyConnection,
    factor_canasta: float,
    incluir_nuevo: bool = False,
    incluir_outlier: bool = False,
    omitir_ean: str | None = None,
) -> None:
    """Crea la tabla temporal `_stats_super_prod` simulando el relevamiento del día."""
    con.execute("DROP TABLE IF EXISTS _stats_super_prod")
    con.execute("""
        CREATE TEMP TABLE _stats_super_prod (
            ean VARCHAR,
            nombre VARCHAR,
            marca VARCHAR,
            categoria VARCHAR,
            n_banderas INTEGER,
            n_sucursales INTEGER,
            precio_min DOUBLE,
            precio_p05 DOUBLE,
            precio_mediana DOUBLE,
            precio_p95 DOUBLE,
            precio_max DOUBLE,
            mejor_bandera VARCHAR,
            mejor_localidad VARCHAR,
            max_bandera VARCHAR
        )
    """)

    filas = []
    # 25 productos de almacén + 25 de lácteos (50 de canasta general)
    for i in range(1, 26):
        ean_a = f"7790001000{i:03d}"
        if ean_a != omitir_ean:
            p_med = round(1000.0 * (1.0 + i * 0.02) * factor_canasta, 2)
            if incluir_outlier and i == 1:
                p_med = round(p_med * 5.0, 2)  # error de pack 5x -> debe filtrarse
            filas.append((
                ean_a, f"PROD ALMACEN {i}", "MARCA A", "almacen",
                6, 60, p_med * 0.9, p_med * 0.92, p_med, p_med * 1.12, p_med * 1.15,
                "Cadena A", "CABA", "Cadena B",
            ))

        ean_l = f"7790002000{i:03d}"
        if ean_l != omitir_ean:
            p_med_l = round(1500.0 * (1.0 + i * 0.015) * factor_canasta, 2)
            filas.append((
                ean_l, f"PROD LACTEO {i}", "MARCA L", "lacteos",
                6, 55, p_med_l * 0.9, p_med_l * 0.93, p_med_l, p_med_l * 1.10, p_med_l * 1.15,
                "Cadena A", "CABA", "Cadena B",
            ))

    # Productos de electro (fuera de CATEGORIAS_CANASTA, no deben mover el Nivel General)
    for i in range(1, 15):
        p_el = round(100000.0 * (factor_canasta ** 2), 2)
        filas.append((
            f"7790009000{i:03d}", f"ELECTRO {i}", "MARCA E", "electro",
            3, 25, p_el * 0.95, p_el * 0.96, p_el, p_el * 1.05, p_el * 1.08,
            "Cadena C", "CABA", "Cadena D",
        ))

    if incluir_nuevo:
        filas.append((
            "7799999000001", "PRODUCTO NUEVO SIN PAR", "NUEVA", "almacen",
            6, 50, 2000.0, 2050.0, 2200.0, 2400.0, 2500.0,
            "Cadena A", "CABA", "Cadena B",
        ))

    con.executemany(
        "INSERT INTO _stats_super_prod VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        filas,
    )


class TestHistorico15Meses(unittest.TestCase):
    def test_simulacion_15_meses_y_acumulados(self) -> None:
        con = duckdb.connect()
        with tempfile.TemporaryDirectory() as tmp:
            hist_dir = Path(tmp) / "historico"
            panorama_base = {
                "total_registros": 100000,
                "total_productos": 65,
                "productos_comparables": 50,
                "productos_canasta_referencia": 50,
                "total_sucursales": 120,
                "total_cadenas": 6,
                "total_localidades": 20,
                "total_provincias": 10,
                "brecha_mediana_pct": 18.5,
                "brecha_promedio_pct": 21.0,
                "ahorro_mediano_pct": 6.2,
                "pct_registros_con_promo": 12.0,
            }
            cats_base = [
                {
                    "slug": "almacen",
                    "nombre": "Almacén",
                    "productos_comparables": 25,
                    "precio_mediana_tipico_ars": 1200.0,
                    "brecha_mediana_pct": 18.0,
                },
                {
                    "slug": "lacteos",
                    "nombre": "Lácteos",
                    "productos_comparables": 25,
                    "precio_mediana_tipico_ars": 1800.0,
                    "brecha_mediana_pct": 16.5,
                },
            ]
            prov_base = [{"iso": "C", "provincia": "CABA", "indice_precio_nacional": 100.0}]
            cad_base = [
                {
                    "bandera": "Cadena A",
                    "es_estacion_servicio": False,
                    "productos_comparados": 250,
                    "indice_precio_nacional": 98.5,
                }
            ]

            def correr_dia(f: date, factor: float, nuevo: bool = False, outlier: bool = False, omitir: str | None = None) -> dict:
                _crear_tabla_dia(con, factor, incluir_nuevo=nuevo, incluir_outlier=outlier, omitir_ean=omitir)
                return actualizar_historico(
                    con=con,
                    historico_dir=hist_dir,
                    fecha=f,
                    panorama=panorama_base,
                    por_categoria=cats_base,
                    por_provincia=prov_base,
                    por_cadena=cad_base,
                    nombres_categoria=NOMBRES_CAT,
                    categorias_canasta=("almacen", "lacteos"),
                )

            # Mes 0: 2026-12 (base 100, factor 1.0)
            res_dic26 = correr_dia(date(2026, 12, 4), 1.0)
            self.assertEqual(res_dic26["meses_cerrados"], 0)
            self.assertIsNotNone(res_dic26["mes_en_curso"])
            self.assertEqual(res_dic26["mes_en_curso"]["periodo"], "2026-12")
            correr_dia(date(2026, 12, 18), 1.0)

            # Meses 1..12: 2027-01 .. 2027-12, +2% mensual exacto
            factor = 1.0
            for mes in range(1, 13):
                factor *= 1.02
                correr_dia(date(2027, mes, 5), factor, nuevo=(mes >= 4), outlier=(mes == 5), omitir=("7790001000025" if mes == 7 else None))
                if mes == 12:
                    # Último día calendario: debe cerrar 2027-12 en el acto
                    res_ult = correr_dia(date(2027, 12, 31), factor)
                else:
                    res_ult = correr_dia(date(2027, mes, 20), factor)

            # Verificar cierre automático de 2027-12 el 31/12/2027
            self.assertIsNone(res_ult["mes_en_curso"])
            self.assertEqual(res_ult["meses_cerrados"], 13)  # 2026-12 + 12 meses 2027

            # Mes 13: 2028-01, +3% mensual exacto
            factor_2028_01 = factor * 1.03
            correr_dia(date(2028, 1, 10), factor_2028_01)
            correr_dia(date(2028, 1, 25), factor_2028_01)

            # Mes 14: 2028-02 a mitad de mes (2028-02-10, en curso +1% provisorio)
            res_feb28 = correr_dia(date(2028, 2, 10), factor_2028_01 * 1.01)

            self.assertEqual(res_feb28["meses_cerrados"], 14)  # 2026-12 .. 2028-01
            self.assertEqual(res_feb28["meses_con_variacion"], 13)
            self.assertIsNotNone(res_feb28["mes_en_curso"])
            self.assertEqual(res_feb28["mes_en_curso"]["periodo"], "2028-02")
            self.assertAlmostEqual(res_feb28["mes_en_curso"]["var_mensual_pct"], 1.00, places=2)

            por_per = {c["periodo"]: c for c in res_feb28["serie_cerrada"]}

            # 2026-12: Base 100
            ng_dic26 = por_per["2026-12"]["nivel_general"]
            self.assertEqual(ng_dic26["indice_base_100"], 100.0)
            self.assertIsNone(ng_dic26["var_mensual_pct"])
            self.assertIsNone(ng_dic26["acum_anio_calendario_pct"])
            self.assertIsNone(ng_dic26["acum_12m_corridos_pct"])

            # 2027-01: +2.00%, acum año cal +2.00%, 12m corridos None
            ng_ene27 = por_per["2027-01"]["nivel_general"]
            self.assertAlmostEqual(ng_ene27["var_mensual_pct"], 2.00, places=2)
            self.assertAlmostEqual(ng_ene27["acum_anio_calendario_pct"], 2.00, places=2)
            self.assertIsNone(ng_ene27["acum_12m_corridos_pct"])

            # 2027-06: compuesto 6 meses = (1.02^6 - 1)*100
            esp_6m = round((1.02 ** 6 - 1.0) * 100.0, 2)
            ng_jun27 = por_per["2027-06"]["nivel_general"]
            self.assertAlmostEqual(ng_jun27["acum_anio_calendario_pct"], esp_6m, places=2)
            self.assertIsNone(ng_jun27["acum_12m_corridos_pct"])

            # 2027-12: acum año cal == acum 12m corridos == (1.02^12 - 1)*100
            esp_12m = round((1.02 ** 12 - 1.0) * 100.0, 2)
            ng_dic27 = por_per["2027-12"]["nivel_general"]
            self.assertAlmostEqual(ng_dic27["acum_anio_calendario_pct"], esp_12m, places=2)
            self.assertAlmostEqual(ng_dic27["acum_12m_corridos_pct"], esp_12m, places=2)

            # 2028-01: acum año cal resetea a +3.00%, mientras 12m corridos = 1.02^11 * 1.03 - 1
            ng_ene28 = por_per["2028-01"]["nivel_general"]
            esp_12m_ene28 = round(((1.02 ** 11) * 1.03 - 1.0) * 100.0, 2)
            self.assertAlmostEqual(ng_ene28["var_mensual_pct"], 3.00, places=2)
            self.assertAlmostEqual(ng_ene28["acum_anio_calendario_pct"], 3.00, places=2)
            self.assertAlmostEqual(ng_ene28["acum_12m_corridos_pct"], esp_12m_ene28, places=2)

            # Poda automática: diarios de 2026-12 borrados (>65 días), mensual y cierre preservados
            self.assertFalse((hist_dir / "diario" / "2026-12-04.parquet").exists())
            self.assertTrue((hist_dir / "mensual" / "2026-12.parquet").exists())
            self.assertTrue((hist_dir / "cierres" / "2026-12.json").exists())
            self.assertTrue((hist_dir / "diario" / "2028-02-10.parquet").exists())

            # Gráfico SVG de evolución con 14 meses cerrados
            svg = svg_evolucion_mensual(res_feb28["serie_cerrada"])
            self.assertIn("<svg", svg)
            self.assertIn("polyline", svg)
            self.assertIn("01/28", svg)


if __name__ == "__main__":
    unittest.main(verbosity=2)
