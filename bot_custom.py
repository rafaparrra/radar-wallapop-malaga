import argparse
import json
import math
import os
import random
import sqlite3
import time
import unicodedata
import requests

LAT_BASE = 36.6918
LON_BASE = -4.4535
RADIO_KM_LOCAL = 25.0

TOPIC_CHATS = "chollos_varios_malaga_rafaparrra"
TOPIC_ORDENES = "ordenes_varios_rafaparrra"

DB_FILE = "historial_custom.db"
CONFIG_FILE = "config_custom.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "es-ES,es;q=0.9",
    "X-DeviceOS": "0",
    "Origin": "https://es.wallapop.com",
    "Referer": "https://es.wallapop.com/"
}

DEFAULT_CONFIG = {
    "blacklist_global": [
        "solo caja", "caja vacia", "caja vacía", "funda", "protector",
        "carcasa", "cable", "soporte", "no enciende", "mojado", "piezas"
    ],
    "busquedas": [
        {
            "id": "demo_quest",
            "nombre": "Meta Quest 3S",
            "query": "meta quest 3s",
            "presupuesto_max": 220.0,
            "obligatorias": ["quest", "3s"],
            "blacklist": ["solo mando", "correa"],
            "activa": True
        }
    ]
}

def normalizar(texto):
    if not texto:
        return ""
    texto = texto.lower()
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")

def cargar_config():
    if not os.path.exists(CONFIG_FILE):
        guardar_config(DEFAULT_CONFIG)
        return json.loads(json.dumps(DEFAULT_CONFIG))
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        for k, v in DEFAULT_CONFIG.items():
            if k not in cfg:
                cfg[k] = v
        return cfg
    except Exception:
        return json.loads(json.dumps(DEFAULT_CONFIG))

def guardar_config(cfg):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)

def init_db():
    con = sqlite3.connect(DB_FILE)
    con.execute("CREATE TABLE IF NOT EXISTS vistos (id TEXT PRIMARY KEY, titulo TEXT, precio REAL, fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    con.commit()
    return con

def ya_visto(con, item_id):
    cur = con.execute("SELECT 1 FROM vistos WHERE id = ?", (str(item_id),))
    return cur.fetchone() is not None

def marcar_visto(con, item_id, titulo, precio):
    con.execute("INSERT OR IGNORE INTO vistos (id, titulo, precio) VALUES (?, ?, ?)", (str(item_id), titulo, precio))
    con.commit()

def distancia_km(lat, lon):
    if lat is None or lon is None:
        return 999.0
    r = 6371.0
    dlat = math.radians(lat - LAT_BASE)
    dlon = math.radians(lon - LON_BASE)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(LAT_BASE)) * math.cos(math.radians(lat)) * math.sin(dlon / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def permite_envio(item):
    ship = item.get("shipping")
    if isinstance(ship, dict):
        if "item_is_shippable" in ship:
            return bool(ship["item_is_shippable"])
        if "user_allows_shipping" in ship:
            return bool(ship["user_allows_shipping"])
    if "supports_shipping" in item:
        return bool(item["supports_shipping"])
    return False

def enviar_ntfy(topic, titulo, mensaje, url=None, prioridad="default", tags=None):
    headers = {"Title": titulo.encode("utf-8"), "Priority": prioridad}
    if url:
        headers["Click"] = url
    if tags:
        headers["Tags"] = tags
    try:
        requests.post(f"https://ntfy.sh/{topic}", data=mensaje.encode("utf-8"), headers=headers, timeout=10)
    except Exception as e:
        print(f"[Error ntfy] {e}")

def buscar_wallapop(termino, max_precio, order_by="newest"):
    url = "https://api.wallapop.com/api/v3/search"
    params = {
        "keywords": termino,
        "latitude": LAT_BASE,
        "longitude": LON_BASE,
        "min_sale_price": 5,
        "max_sale_price": int(max_precio),
        "order_by": order_by,
        "source": "search_box"
    }
    try:
        r = requests.get(url, params=params, headers=HEADERS, timeout=15)
        print(f"[API] '{termino}' (<={int(max_precio)}€, {order_by}) -> HTTP {r.status_code}")
        if r.status_code != 200:
            return []
        data = r.json()
        items = data.get("data", {}).get("section", {}).get("payload", {}).get("items", [])
        if not items:
            items = data.get("search_objects", [])
        print(f"      Recibidos {len(items)} anuncios")
        return items
    except Exception as e:
        print(f"[Error API] {e}")
        return []

def analizar_anuncio(item, regla, blacklist_global):
    titulo = item.get("title", "") or ""
    desc = item.get("description", "") or ""
    texto_norm = normalizar(f"{titulo} {desc}")

    # Palabras obligatorias de esta regla (todas deben aparecer)
    for req in regla.get("obligatorias", []):
        if req.strip() and normalizar(req) not in texto_norm:
            return None

    # Lista negra global + lista negra específica de la búsqueda
    todas_bad = list(blacklist_global) + list(regla.get("blacklist", []))
    for bad in todas_bad:
        if bad.strip() and normalizar(bad) in texto_norm:
            return None

    price_obj = item.get("price", {})
    precio = float(price_obj.get("amount", 0)) if isinstance(price_obj, dict) else float(price_obj or 0)
    if precio < 5:
        return None

    loc = item.get("location", {})
    dist = distancia_km(loc.get("latitude"), loc.get("longitude"))
    es_local = dist <= RADIO_KM_LOCAL

    # Si está lejos de Málaga y NO tiene envío activo, descartar
    if not es_local and not permite_envio(item):
        return None

    coste_envio = 0.0 if es_local else 5.0
    total_en_casa = precio + coste_envio

    if total_en_casa > float(regla.get("presupuesto_max", 100.0)):
        return None

    slug = item.get("web_slug", "")
    enlace = f"https://es.wallapop.com/item/{slug}" if slug else "https://es.wallapop.com"
    ciudad = loc.get("city", "España")

    return {
        "id": item.get("id"),
        "titulo": titulo.strip(),
        "precio": precio,
        "total": total_en_casa,
        "es_local": es_local,
        "dist": round(dist, 1),
        "ciudad": ciudad,
        "enlace": enlace
    }

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--modo", default="barrer")
    parser.parse_args()

    cfg = cargar_config()
    con = init_db()

    busquedas = [b for b in cfg.get("busquedas", []) if b.get("activa", True)]
    if not busquedas:
        print("No hay búsquedas activas en Otros Chollos.")
        return

    revisados = 0
    enviados = 0
    vistos_sesion = set()

    for regla in busquedas:
        query = regla.get("query", "").strip()
        if not query:
            continue
        tope = float(regla.get("presupuesto_max", 100.0))
        nombre_regla = regla.get("nombre", query)

        for orden in ("newest", "price_low_to_high"):
            items = buscar_wallapop(query, max_precio=tope, order_by=orden)
            for it in items:
                item_id = str(it.get("id", ""))
                if not item_id or item_id in vistos_sesion:
                    continue
                vistos_sesion.add(item_id)
                revisados += 1

                if ya_visto(con, item_id):
                    continue

                res = analizar_anuncio(it, regla, cfg.get("blacklist_global", []))
                if res:
                    marcar_visto(con, item_id, res["titulo"], res["precio"])
                    ubic = f"Málaga ({res['dist']} km)" if res["es_local"] else f"{res['ciudad']} (+5€ envío)"
                    cuerpo = (
                        f"Búsqueda: {nombre_regla}\n"
                        f"Precio: {res['precio']:.0f}€ -> En casa: {res['total']:.0f}€\n"
                        f"Ubicación: {ubic}\n"
                        f"{res['enlace']}"
                    )
                    enviar_ntfy(
                        TOPIC_CHATS,
                        f"[{nombre_regla}] {res['total']:.0f}€: {res['titulo'][:40]}",
                        cuerpo,
                        url=res["enlace"],
                        prioridad="high",
                        tags="mag,money_with_wings"
                    )
                    enviados += 1
                    print(f"[{ubic}] {nombre_regla}: {res['titulo']} -> {res['precio']}€ (en casa {res['total']}€)")
            time.sleep(random.uniform(1.3, 2.3))

    resumen = f"Otros Chollos ({len(busquedas)} reglas): {revisados} revisados | {enviados} enviados."
    print(resumen)
    enviar_ntfy(TOPIC_ORDENES, "Resumen Otros Chollos", resumen, prioridad="low")
    con.close()

if __name__ == "__main__":
    main()
