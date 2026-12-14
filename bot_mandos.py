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

LAT_BASE = 36.6918
LON_BASE = -4.4535
RADIO_KM_LOCAL = 25.0

TOPIC_CHATS = "chollos_mandos_malaga_rafaparrra"
TOPIC_ORDENES = "ordenes_mandos_rafaparrra"

DB_FILE = "historial_mandos.db"
CONFIG_FILE = "config_mandos.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "es-ES,es;q=0.9",
    "X-DeviceOS": "0",
    "Origin": "https://es.wallapop.com",
    "Referer": "https://es.wallapop.com/"
}

DEFAULT_CONFIG = {
    "presupuesto_max": 30.0,
    "solo_drift": True,
    "blacklist": [
        "no enciende", "no carga", "placa base", "placa rota", "mojado",
        "agua", "pieza", "piezas", "carcasa", "botones", "botón",
        "caja vacia", "caja vacía", "solo caja", "funda", "cable",
        "soporte", "cargador", "base de carga", "ps4", "dualshock",
        "xbox", "switch", "nintendo", "scuf", "edge", "sin drift",
        "cero drift", "0 drift", "ni drift"
    ],
    "last_cmd_time": 0
}

TERMINOS_BUSQUEDA = [
    "dualsense drift",
    "mando ps5 drift",
    "dualsense joystick",
    "mando ps5 joystick",
    "mando ps5 reparar",
    "dualsense reparar",
    "mando ps5 falla",
    "dualsense"
]

PALABRAS_MANDO_PS5 = [
    "dualsense", "dual sense", "mando ps5", "mando play 5",
    "mando playstation 5", "control ps5", "controlador ps5"
]

PALABRAS_DRIFT = [
    "drift", "drifting", "joystick", "joysticks", "stick", "sticks",
    "analógico", "analogico", "analógicos", "analogicos", "seta", "setas",
    "se mueve solo", "se va solo", "se va hacia", "se mueve hacia",
    "personaje se mueve", "camara se mueve", "cámara se mueve",
    "fallo en el", "falla el", "falla un", "tira hacia", "desviacion", "desviación"
]

FRASES_EXCLUIR_DRIFT = [
    "sin drift", "cero drift", "0 drift", "ni drift", "no tiene drift",
    "ningun drift", "ningún drift", "libre de drift"
]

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

def procesar_ordenes(cfg, con):
    since = cfg.get("last_cmd_time", 0)
    url = f"https://ntfy.sh/{TOPIC_ORDENES}/json?poll=1&since={since if since > 0 else '10m'}"
    try:
        r = requests.get(url, timeout=10)
        if r.status_code != 200:
            return
        max_ts = since
        for linea in r.text.strip().splitlines():
            if not linea.strip():
                continue
            ev = json.loads(linea)
            if ev.get("event") != "message":
                continue
            ts = ev.get("time", 0)
            if ts <= since:
                continue
            if ts > max_ts:
                max_ts = ts
            msg = ev.get("message", "").strip()
            if not msg or msg.startswith("Mandos PS5") or msg.startswith("Tope ") or msg.startswith("Estado "):
                continue
            ejecutar_comando(msg, cfg, con)
        if max_ts > since:
            cfg["last_cmd_time"] = max_ts
            guardar_config(cfg)
    except Exception as e:
        print(f"[Ordenes] {e}")

def ejecutar_comando(msg, cfg, con):
    low = msg.lower().strip()
    if low.startswith("presupuesto "):
        try:
            val = float(re.findall(r"[\d.]+", low)[0])
            cfg["presupuesto_max"] = val
            guardar_config(cfg)
            enviar_ntfy(TOPIC_ORDENES, "Tope actualizado", f"Tope máximo mandos puesto en casa: {val}€")
        except Exception:
            pass
    elif low in ("drift si", "drift sí"):
        cfg["solo_drift"] = True
        guardar_config(cfg)
        enviar_ntfy(TOPIC_ORDENES, "Filtro actualizado", "Ahora exige mención de drift/joystick.")
    elif low == "drift no":
        cfg["solo_drift"] = False
        guardar_config(cfg)
        enviar_ntfy(TOPIC_ORDENES, "Filtro actualizado", "Ahora avisa de cualquier mando PS5 bajo el tope.")
    elif low.startswith("bloquear "):
        w = low.replace("bloquear ", "", 1).strip()
        if w and w not in cfg["blacklist"]:
            cfg["blacklist"].append(w)
            guardar_config(cfg)
            enviar_ntfy(TOPIC_ORDENES, "Palabra bloqueada", f"Añadida '{w}' a la lista negra de mandos.")
    elif low.startswith("desbloquear "):
        w = low.replace("desbloquear ", "", 1).strip()
        if w in cfg["blacklist"]:
            cfg["blacklist"].remove(w)
            guardar_config(cfg)
            enviar_ntfy(TOPIC_ORDENES, "Palabra desbloqueada", f"Quitada '{w}' de la lista negra de mandos.")
    elif low == "limpiar":
        con.execute("DELETE FROM vistos")
        con.commit()
        enviar_ntfy(TOPIC_ORDENES, "Historial limpio", "Base de datos de mandos vistos vaciada.")

def buscar_wallapop(termino, max_precio=35, order_by="newest"):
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

def analizar_anuncio(item, cfg):
    titulo = item.get("title", "") or ""
    desc = item.get("description", "") or ""
    texto_norm = normalizar(f"{titulo} {desc}")

    if any(normalizar(f) in texto_norm for f in FRASES_EXCLUIR_DRIFT):
        return None

    if not any(normalizar(p) in texto_norm for p in PALABRAS_MANDO_PS5):
        return None

    for bad in cfg.get("blacklist", []):
        if normalizar(bad) in texto_norm:
            return None

    if cfg.get("solo_drift", True):
        if not any(normalizar(d) in texto_norm for d in PALABRAS_DRIFT):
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

    if total_en_casa > float(cfg.get("presupuesto_max", 30.0)):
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
    procesar_ordenes(cfg, con)

    tope_api = float(cfg.get("presupuesto_max", 30.0))
    revisados = 0
    enviados = 0
    vistos_sesion = set()

    for termino in TERMINOS_BUSQUEDA:
        for orden in ("newest", "price_low_to_high"):
            items = buscar_wallapop(termino, max_precio=tope_api, order_by=orden)
            for it in items:
                item_id = str(it.get("id", ""))
                if not item_id or item_id in vistos_sesion:
                    continue
                vistos_sesion.add(item_id)
                revisados += 1

                if ya_visto(con, item_id):
                    continue

                res = analizar_anuncio(it, cfg)
                if res:
                    marcar_visto(con, item_id, res["titulo"], res["precio"])
                    ubic = f"Málaga ({res['dist']} km)" if res["es_local"] else f"{res['ciudad']} (+5€ envío)"
                    cuerpo = (
                        f"Precio: {res['precio']:.0f}€ -> En casa: {res['total']:.0f}€\n"
                        f"Ubicación: {ubic}\n"
                        f"{res['enlace']}"
                    )
                    enviar_ntfy(
                        TOPIC_CHATS,
                        f"Mando PS5 ({res['total']:.0f}€): {res['titulo'][:45]}",
                        cuerpo,
                        url=res["enlace"],
                        prioridad="high",
                        tags="video_game,wrench"
                    )
                    enviados += 1
                    print(f"[{ubic}] MANDO: {res['titulo']} -> {res['precio']}€ (en casa {res['total']}€)")
            time.sleep(random.uniform(1.4, 2.5))

    resumen = f"Mandos PS5 barrer (Tope en casa {cfg['presupuesto_max']:.0f}€): {revisados} revisados | {enviados} mandos enviados."
    print(resumen)
    enviar_ntfy(TOPIC_ORDENES, "Resumen Mandos PS5", resumen, prioridad="low")
    con.close()

if __name__ == "__main__":
    main()
