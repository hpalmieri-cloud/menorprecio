"""Carga, validación, vencimiento automático y generación de /descuentos/."""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

DATA_FILE = Path(__file__).with_name("descuentos_bancarios.json")

DIAS_NOMBRE = {
    0: "domingos",
    1: "lunes",
    2: "martes",
    3: "miércoles",
    4: "jueves",
    5: "viernes",
    6: "sábados",
}
DIAS_CORTO = {0: "dom", 1: "lun", 2: "mar", 3: "mié", 4: "jue", 5: "vie", 6: "sáb"}
ORDEN_SEMANA = [1, 2, 3, 4, 5, 6, 0]
MESES_NOMBRE = [
    "", "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]
TOPE_PERIODO_TXT = {
    "sin_tope": "Sin tope",
    "transaccion": "por compra",
    "semanal": "por semana",
    "mensual": "por mes",
}
CANAL_TXT = {
    "presencial": "Solo sucursal",
    "online": "Solo online",
    "presencial_y_online": "Sucursal y online",
}


def _ars(v: float | int | None) -> str:
    if v is None:
        return "—"
    return "$" + f"{int(round(v)):,}".replace(",", ".")


def _fecha_es(iso_str: str) -> str:
    d = date.fromisoformat(iso_str)
    return f"{d.day} de {MESES_NOMBRE[d.month]} de {d.year}"


def cargar_descuentos_raw() -> dict:
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


def validar_descuentos(data: dict) -> None:
    if not isinstance(data, dict):
        raise ValueError("El archivo de descuentos debe ser un objeto JSON.")
    for clave in ("actualizado", "medios", "cadenas", "promos"):
        if clave not in data:
            raise ValueError(f"Falta la clave obligatoria '{clave}'.")
    date.fromisoformat(data["actualizado"])

    medios_ids = set()
    for m in data["medios"]:
        mid = m.get("id", "")
        if not mid or mid in medios_ids:
            raise ValueError(f"medio.id inválido o duplicado: {mid!r}")
        if not m.get("nombre") or not m.get("grupo"):
            raise ValueError(f"Medio incompleto: {m!r}")
        medios_ids.add(mid)

    cadenas_ids = set()
    for c in data["cadenas"]:
        cid = c.get("id", "")
        if not cid or cid in cadenas_ids:
            raise ValueError(f"cadena.id inválido o duplicado: {cid!r}")
        if not c.get("nombre") or not c.get("banderas_sepa"):
            raise ValueError(f"Cadena incompleta: {c!r}")
        cadenas_ids.add(cid)

    promos_ids = set()
    for p in data["promos"]:
        pid = p.get("id", "")
        if not pid or pid in promos_ids:
            raise ValueError(f"promo.id inválido o duplicado: {pid!r}")
        promos_ids.add(pid)
        if p.get("cadena_id") not in cadenas_ids:
            raise ValueError(f"Promo {pid}: cadena_id desconocido {p.get('cadena_id')!r}")
        if p.get("medio_id") not in medios_ids:
            raise ValueError(f"Promo {pid}: medio_id desconocido {p.get('medio_id')!r}")
        for mc in p.get("medios_compatibles", []):
            if mc not in medios_ids:
                raise ValueError(f"Promo {pid}: medio compatible desconocido {mc!r}")
        pct = p.get("porcentaje")
        if not isinstance(pct, (int, float)) or not (1 <= pct <= 80):
            raise ValueError(f"Promo {pid}: porcentaje fuera de rango (1..80): {pct!r}")
        dias = p.get("dias", [])
        if not dias or not all(isinstance(d, int) and 0 <= d <= 6 for d in dias):
            raise ValueError(f"Promo {pid}: dias inválidos: {dias!r}")
        desde = date.fromisoformat(p["desde"])
        hasta = date.fromisoformat(p["hasta"])
        if desde > hasta:
            raise ValueError(f"Promo {pid}: desde ({desde}) > hasta ({hasta})")
        for fp in p.get("fechas_puntuales", []):
            date.fromisoformat(fp)
        if p.get("tope_periodo") not in TOPE_PERIODO_TXT:
            raise ValueError(f"Promo {pid}: tope_periodo inválido {p.get('tope_periodo')!r}")
        if p.get("canal") not in CANAL_TXT:
            raise ValueError(f"Promo {pid}: canal inválido {p.get('canal')!r}")


def _formatear_dias(dias: list[int], fechas_puntuales: list[str] | None) -> str:
    if fechas_puntuales:
        orden_f = sorted(date.fromisoformat(x) for x in fechas_puntuales)
        mes = orden_f[0].month
        if all(d.month == mes for d in orden_f):
            dias_num = " y ".join(str(d.day) for d in orden_f) if len(orden_f) <= 2 else ", ".join(str(d.day) for d in orden_f[:-1]) + f" y {orden_f[-1].day}"
            if len(dias) == 1:
                return f"{DIAS_NOMBRE[dias[0]].capitalize()} {dias_num}/{mes:02d}"
            return f"Fechas especiales: {dias_num}/{mes:02d}"
        return "Fechas: " + ", ".join(f"{d.day}/{d.month:02d}" for d in orden_f)

    ordenados = [d for d in ORDEN_SEMANA if d in dias]
    if len(ordenados) == 7:
        return "Todos los días"
    if len(ordenados) == 1:
        return DIAS_NOMBRE[ordenados[0]].capitalize()
    # Verificar si son consecutivos dentro de ORDEN_SEMANA
    idxs = [ORDEN_SEMANA.index(d) for d in ordenados]
    if idxs == list(range(idxs[0], idxs[0] + len(idxs))) and len(ordenados) >= 3:
        return f"{DIAS_NOMBRE[ordenados[0]].capitalize()} a {DIAS_NOMBRE[ordenados[-1]]}"
    if len(ordenados) == 2:
        return f"{DIAS_NOMBRE[ordenados[0]].capitalize()} y {DIAS_NOMBRE[ordenados[1]]}"
    return ", ".join(DIAS_CORTO[d] for d in ordenados[:-1]).capitalize() + f" y {DIAS_CORTO[ordenados[-1]]}"


def _promo_vigente(promo: dict, ref: date) -> bool:
    desde = date.fromisoformat(promo["desde"])
    hasta = date.fromisoformat(promo["hasta"])
    if not (desde <= ref <= hasta):
        return False
    fechas_p = promo.get("fechas_puntuales") or []
    if fechas_p:
        return any(date.fromisoformat(fp) >= ref for fp in fechas_p)
    return True


def generar_descuentos(fecha: date, destino_json: Path | None = None) -> dict:
    raw = cargar_descuentos_raw()
    validar_descuentos(raw)

    ref = max(fecha, date.today())
    medios_map = {m["id"]: m for m in raw["medios"]}
    cadenas_map = {c["id"]: c for c in raw["cadenas"]}

    promos_activas = [p for p in raw["promos"] if _promo_vigente(p, ref)]

    if destino_json is not None:
        destino_json.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "actualizado": raw["actualizado"],
            "medios": raw["medios"],
            "cadenas": raw["cadenas"],
            "promos": promos_activas,
        }
        destino_json.write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )

    promos_ctx: list[dict] = []
    for p in promos_activas:
        cad = cadenas_map[p["cadena_id"]]
        med = medios_map[p["medio_id"]]
        compatibles = list(dict.fromkeys([p["medio_id"], *(p.get("medios_compatibles") or [])]))
        tope = int(p.get("tope") or 0)
        periodo = p.get("tope_periodo", "sin_tope")
        pct = float(p["porcentaje"])
        pct_str = str(int(pct)) if pct.is_integer() else str(pct)
        minimo = int(p.get("compra_minima") or 0)

        if tope > 0:
            tope_texto = f"Tope {_ars(tope)} {TOPE_PERIODO_TXT.get(periodo, '')}".strip()
            gasto_max = round((tope / (pct / 100.0)) / 100.0) * 100
            gasto_tope_texto = f"Se aprovecha al máximo gastando {_ars(gasto_max)}"
        else:
            tope_texto = "Sin tope de reintegro"
            gasto_tope_texto = ""

        minimo_texto = f"Compra mínima {_ars(minimo)}" if minimo > 0 else ""
        dias_texto = _formatear_dias(p["dias"], p.get("fechas_puntuales"))
        vigencia_texto = f"Vigente hasta el {_fecha_es(p['hasta'])}"

        detalle_rep = f"{cad['nombre']} — {med['nombre']} ({pct_str}% OFF, {dias_texto})"
        reportar_url = (
            "/contacto?motivo="
            + urllib.parse.quote("Actualización de descuento bancario")
            + "&detalle="
            + urllib.parse.quote(detalle_rep)
        )

        promos_ctx.append({
            **p,
            "porcentaje_txt": pct_str,
            "cadena_nombre": cad["nombre"],
            "cadena_color": cad["color"],
            "medio_nombre": med["nombre"],
            "medio_corto": med.get("corto", med["nombre"]),
            "medios_ids_csv": ",".join(compatibles),
            "dias_texto": dias_texto,
            "dias_csv": ",".join(str(d) for d in p["dias"]),
            "fechas_csv": ",".join(p.get("fechas_puntuales") or []),
            "tope_texto": tope_texto,
            "gasto_tope_texto": gasto_tope_texto,
            "minimo_texto": minimo_texto,
            "canal_texto": CANAL_TXT.get(p["canal"], p["canal"]),
            "vigencia_texto": vigencia_texto,
            "reportar_url": reportar_url,
        })

    # Ordenar por porcentaje descendente, luego cadena y medio
    promos_ctx.sort(key=lambda x: (-float(x["porcentaje"]), x["cadena_nombre"], x["medio_nombre"]))

    grupos_orden: list[str] = []
    grupos_dict: dict[str, list[dict]] = {}
    for m in raw["medios"]:
        g = m["grupo"]
        if g not in grupos_dict:
            grupos_orden.append(g)
            grupos_dict[g] = []
        grupos_dict[g].append(m)
    medios_por_grupo = [{"grupo": g, "items": grupos_dict[g]} for g in grupos_orden]

    cadenas_activas = {p["cadena_id"] for p in promos_activas}
    medios_activos = set()
    for p in promos_activas:
        medios_activos.add(p["medio_id"])
        for mc in p.get("medios_compatibles") or []:
            medios_activos.add(mc)

    return {
        "descuentos_actualizado": _fecha_es(raw["actualizado"]),
        "descuentos_actualizado_iso": raw["actualizado"],
        "descuentos_resumen": {
            "total_promos": len(promos_ctx),
            "total_cadenas": len(cadenas_activas),
            "total_medios": len(medios_activos),
        },
        "descuentos_cadenas": raw["cadenas"],
        "descuentos_medios": raw["medios"],
        "descuentos_medios_grupos": medios_por_grupo,
        "descuentos_promos": promos_ctx,
    }


def _chequear_urls(cadenas: list[dict]) -> None:
    print("\nVerificación de URLs oficiales:")
    for c in cadenas:
        url = c.get("url", "")
        if not url:
            continue
        req = urllib.request.Request(
            url,
            method="HEAD",
            headers={"User-Agent": "Mozilla/5.0 (compatible; MenorPrecioCheck/1.0)"},
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                print(f"  [OK {resp.status}] {c['nombre']}: {url}")
        except urllib.error.HTTPError as e:
            print(f"  [HTTP {e.code}] {c['nombre']}: {url}")
        except Exception as e:
            print(f"  [ERR] {c['nombre']}: {url} ({e})")


def main() -> int:
    parser = argparse.ArgumentParser(description="Valida y revisa descuentos bancarios de Menor Precio.")
    parser.add_argument("--check", action="store_true", help="Valida esquema y estado de vigencias.")
    parser.add_argument("--check-urls", action="store_true", help="Prueba conectividad de las URLs oficiales.")
    args = parser.parse_args()

    raw = cargar_descuentos_raw()
    validar_descuentos(raw)

    hoy = date.today()
    limite_aviso = hoy + timedelta(days=7)

    activas = []
    por_vencer = []
    vencidas = []
    for p in raw["promos"]:
        hasta = date.fromisoformat(p["hasta"])
        if not _promo_vigente(p, hoy):
            vencidas.append(p)
        else:
            activas.append(p)
            if hasta <= limite_aviso:
                por_vencer.append(p)

    print(f"Esquema válido (actualizado: {raw['actualizado']})")
    print(f"  Activas hoy ({hoy.isoformat()}): {len(activas)}")
    print(f"  Vencen en los próximos 7 días: {len(por_vencer)}")
    print(f"  Vencidas (se ocultan automáticamente): {len(vencidas)}")

    if por_vencer:
        print("\nPróximas a vencer:")
        for p in por_vencer:
            print(f"  - {p['id']} (hasta {p['hasta']})")

    if vencidas:
        print("\nVencidas:")
        for p in vencidas:
            print(f"  - {p['id']} (hasta {p['hasta']})")

    if args.check_urls:
        _chequear_urls(raw["cadenas"])

    return 0


if __name__ == "__main__":
    sys.exit(main())
