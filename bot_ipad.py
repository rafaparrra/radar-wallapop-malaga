import argparse
import json
import math
import os
import random
import re
import sqlite3
import time
import unicodedata
import requests
from precios_excel import TABLA_IPAD, calcular_tope_compra

CONFIG_FILE = "config_ipad.json"
DB_FILE = "historial_ipad.db"
LAT_BASE = 36.6918
LON_BASE = -4.4535
NTFY_TOPIC = "ipad_wallapop_rafaparrra"
NTFY_LOGS = "radar_logs_rafaparrra"

DEFAULT_CONFIG = {
    "presupuesto_max": 350.0,
    "margen_min": 30.0,
    "blacklist": [
        "roto", "rota", "pantalla rota", "icloud", "bloqueado", "para piezas",
        "despiece", "no enciende", "funda", "carcasa", "caja vacia", "solo caja",
        "protector", "cristal templado", "apple pencil", "teclado", "funda teclado"
    ],
    "precios": TABLA_IPAD
}

def cargar_config():
    if not os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_CONFIG, f, indent=2, ensure_ascii=False)
        return json.loads(json.dumps(DEFAULT_CONFIG))
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            cfg = json.load(f)
            if not cfg.get("precios"):
                cfg["precios"] = TABLA_IPAD
            return cfg
    except Exception:
        return json.loads(json.dumps(DEFAULT_CONFIG))

def limpiar(texto):
    t = unicodedata.normalize("NFD", str(texto).lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")

def distancia_parque(lat, lon):
    r = 6371
    p1, p2 = math.radians(LAT_BASE), math.radians(float(lat))
    dp = math.radians(float(lat) - LAT_BASE)
    dl = math.radians(float(lon) - LON_BASE)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))

def permite_envio(item):
    ship = item.get("shipping")
    if isinstance(ship, dict):
        return bool(ship.get("user_allows_shipping")) and bool(ship.get("item_is_shippable", True))
    return False

def enviar_ntfy(topic, mensaje, titulo_push="Alerta iPad", url_anuncio=None, priority="high", tags="tablet,moneybag"):
    try:
        headers = {"Title": titulo_push, "Priority": priority, "Tags": tags}
        if url_anuncio:
            headers["Click"] = url_anuncio
        r = requests.post(f"https://ntfy.sh/{topic}", data=mensaje.encode("utf-8"), headers=headers, timeout=10)
        return r.status_code == 200
    except Exception:
        return False

def buscar_wallapop(query, max_price=None):
    time.sleep(random.uniform(1.5, 2.5))
    headers = {
        "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "es-ES,es;q=0.9",
        "X-DeviceOS": "0",
        "Origin": "https://es.wallapop.com",
        "Referer": "https://es.wallapop.com/",
    }
    params = {
        "keywords": query,
        "latitude": LAT_BASE,
        "longitude": LON_BASE,
        "order_by": "newest",
        "source": "search_box",
    }
    if max_price and max_price > 0:
        params["max_sale_price"] = int(max_price)

    r = requests.get("https://api.wallapop.com/api/v3/search", params=params, headers=headers, timeout=20)
    print(f"[iPad API] '{query}' -> HTTP {r.status_code}")
    r.raise_for_status()
    data = r.json()
    items = data.get("data", {}).get("section", {}).get("payload", {}).get("items", [])
    print(f"           Recibidos {len(items)} anuncios")
    return items

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--modo", default="barrer")
    args = parser.parse_args()

    cfg = cargar_config()
    db = sqlite3.connect(DB_FILE)
    db.execute("CREATE TABLE IF NOT EXISTS vistos (id TEXT PRIMARY KEY)")
    db.commit()

    presupuesto_max = float(cfg.get("presupuesto_max", 350.0))
    margen_min = float(cfg.get("margen_min", 30.0))
    bl = [limpiar(w) for w in cfg.get("blacklist", [])]
    precios = cfg.get("precios", TABLA_IPAD)

    revisados = 0
    chollos = 0
    vistos_sesion = set()

    for q in ["ipad air 5", "ipad 10"]:
        try:
            ads = buscar_wallapop(q, max_price=presupuesto_max)
        except Exception as e:
            print(f"[!] Error {q}: {e}")
            continue

        for item in ads:
            ad_id = str(item.get("id") or item.get("web_slug") or "")
            if not ad_id or ad_id in vistos_sesion:
                continue
            vistos_sesion.add(ad_id)
            revisados += 1

            if db.execute("SELECT 1 FROM vistos WHERE id=?", (ad_id,)).fetchone():
                continue

            titulo = item.get("title") or ""
            desc = item.get("description") or ""
            texto = limpiar(f"{titulo} {desc}")

            if any(p in texto for p in bl):
                continue

            loc = item.get("location") or {}
            ciudad = loc.get("city") or "Desconocida"
            lat, lon = loc.get("latitude"), loc.get("longitude")
            local = limpiar(ciudad) in ("malaga", "malaga capital")
            dist = None
            if lat is not None and lon is not None:
                try:
                    dist = distancia_parque(lat, lon)
                    local = local or dist <= 25
                except Exception:
                    pass

            if not local and not permite_envio(item):
                continue

            nombres_modelos = sorted({x["modelo"] for x in precios}, key=len, reverse=True)
            modelo = next((m for m in nombres_modelos if limpiar(m) in texto), None)
            if not modelo:
                continue

            filas = [x for x in precios if x["modelo"] == modelo]
            m_gb = re.search(r"(?<!\d)(64|128|256)\s*(?:gb|g\b)", texto)
            inferido = not m_gb
            gb = int(m_gb.group(1)) if m_gb else min(x["capacidad_gb"] for x in filas)
            fila = next((x for x in filas if x["capacidad_gb"] == gb), None)
            if not fila:
                continue

            p_raw = item.get("price")
            if isinstance(p_raw, dict):
                p_raw = p_raw.get("amount")
            try:
                precio = float(str(p_raw).replace(",", "."))
            except Exception:
                continue

            if precio < 0.45 * fila["precio_venta"]:
                continue

            coste_real = precio + (0 if local else 15)
            tope_final, venta_ajustada, defectos = calcular_tope_compra(fila, texto, margen_min)

            if presupuesto_max > 0 and coste_real > presupuesto_max:
                continue
            if coste_real > tope_final:
                continue

            beneficio = venta_ajustada - coste_real
            slug = item.get("web_slug") or ad_id
            url = f"https://es.wallapop.com/item/{slug}"
            nota_gb = " [GB base]" if inferido else ""
            nota_def = f"\nDesperfectos: {', '.join(defectos)}" if defectos else ""
            nota_env = "En mano Málaga" if local else "Envío +15€ incluido"

            msg = (
                f"{modelo} {gb} GB{nota_gb}\n"
                f"Coste en casa: {coste_real:.0f} € ({nota_env})\n"
                f"Venta ajustada: {venta_ajustada:.0f} € (Tope compra: {tope_final:.0f} €)\n"
                f"BENEFICIO LIMPIO: +{beneficio:.0f} €{nota_def}\n"
                f"Ubicación: {ciudad}\n{url}"
            )
            if enviar_ntfy(NTFY_TOPIC, msg, f"{modelo} (+{beneficio:.0f} EUR)", url):
                db.execute("INSERT OR IGNORE INTO vistos(id) VALUES (?)", (ad_id,))
                db.commit()
                chollos += 1
                print(f"[CHOLLO IPAD] {modelo} {gb}GB -> {coste_real:.0f}€ | +{beneficio:.0f}€")

    resumen = f"iPad Wallapop: {revisados} revisados | {chollos} chollos enviados."
    print(resumen)
    enviar_ntfy(NTFY_LOGS, resumen, "Resumen iPad", priority="low", tags="white_check_mark")
    db.close()

if __name__ == "__main__":
    main()
