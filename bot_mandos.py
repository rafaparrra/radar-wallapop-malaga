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
from curl_cffi import requests as cffi_requests

CONFIG_FILE = "config_mandos.json"
DB_FILE = "historial_mandos.db"
STATE_FILE = "ntfy_mandos_state.json"
LAT_BASE = 36.6918
LON_BASE = -4.4535

BUSQUEDAS_PS5 = [
    "dualsense drift",
    "mando ps5 drift",
    "mando ps5 roto",
    "dualsense",
    "mando ps5",
    "mando play 5",
    "mando playstation 5",
]

DEFAULT_CONFIG = {
    "ntfy_topic": "chollos_mandos_malaga_rafaparrra",
    "ntfy_cmd_topic": "ordenes_mandos_rafaparrra",
    "presupuesto_max": 25.0,
    "margen_min": 0.0,
    "solo_drift": True,
    "palabras_joystick": [
        "drift", "drifting", "drif", "joystick", "joysticks", "stick", "sticks",
        "analogico", "analogicos", "seta", "setas", "palanca", "palancas",
        "se mueve solo", "se va solo", "se va hacia", "se mueve hacia",
        "gira solo", "camara se mueve", "personaje se mueve", "tironea"
    ],
    "blacklist": [
        "gatillo", "gatillos", "r2", "l2", "r1", "l1", "muelle",
        "no carga", "puerto", "usb", "tipo c", "bateria", "no enciende",
        "placa", "quemado", "quemada", "mojado", "oxidado", "oxidada",
        "boton hundido", "botones no", "cruceta", "altavoz", "microfono",
        "pantalla rota", "despiece", "para piezas", "no funciona nada",
        "funda", "carcasa", "silicona", "grip", "grips", "soporte",
        "base de carga", "estacion de carga", "cable", "caja vacia",
        "solo caja", "manual", "pegatina", "skin", "thumbstick",
        "ps4", "dualshock", "xbox", "switch", "nintendo", "ps3"
    ]
}

CHULETA_COMANDOS = (
    "COMANDOS MANDOS PS5 (DRIFT):\n"
    "• estado -> Ver tope en casa, modo drift y bloqueos\n"
    "• presupuesto 25 -> Fijar máximo puesto en casa €\n"
    "• drift si / drift no -> Exigir o no fallo de joystick\n"
    "• bloquear palabra -> Añadir a lista negra\n"
    "• desbloquear palabra -> Quitar de lista negra\n"
    "• limpiar -> Vaciar historial de mandos vistos"
)

_WALLAPOP_SESSION = None

def obtener_sesion_wallapop():
    global _WALLAPOP_SESSION
    if _WALLAPOP_SESSION is None:
        s = cffi_requests.Session(impersonate="chrome")
        try:
            r0 = s.get("https://es.wallapop.com/", timeout=20)
            print(f"[SESIÓN] Portada Wallapop -> HTTP {r0.status_code}")
            time.sleep(random.uniform(1.5, 2.5))
        except Exception as e:
            print(f"[!] Aviso cargando portada Wallapop: {e}")
        _WALLAPOP_SESSION = s
    return _WALLAPOP_SESSION

def cargar_config():
    if not os.path.exists(CONFIG_FILE):
        cfg = json.loads(json.dumps(DEFAULT_CONFIG))
        guardar_config(cfg)
        return cfg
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

def obtener_distancia_item(item):
    loc = item.get("location") or {}
    lat, lon = loc.get("latitude"), loc.get("longitude")
    if lat is not None and lon is not None:
        try:
            return distancia_parque(lat, lon)
        except (TypeError, ValueError):
            pass
    ciudad = limpiar(loc.get("city") or "")
    if ciudad in ("malaga", "malaga capital"):
        return 5.0
    return 99999.0

def enviar_ntfy(topic, mensaje, titulo_push="Alerta Mando PS5", url_anuncio=None, priority="high", tags="video_game,wrench"):
    try:
        headers = {"Title": titulo_push, "Priority": priority, "Tags": tags}
        if url_anuncio:
            headers["Click"] = url_anuncio
        r = requests.post(
            f"https://ntfy.sh/{topic}",
            data=mensaje.encode("utf-8"),
            headers=headers,
            timeout=10,
        )
        return r.status_code == 200
    except Exception:
        return False

def procesar_comandos_pendientes(cfg, db):
    topic = cfg.get("ntfy_cmd_topic", "ordenes_mandos_rafaparrra")
    ultimo_ts = 0
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                ultimo_ts = int(json.load(f).get("last_ts", 0))
        except Exception:
            ultimo_ts = 0

    try:
        r = requests.get(f"https://ntfy.sh/{topic}/json?poll=1&since=24h", timeout=15)
        r.raise_for_status()
    except Exception as e:
        print(f"[!] No se pudieron leer órdenes ntfy: {e}")
        return False

    nuevo_ts = ultimo_ts
    hubo_cambios = False

    for linea in r.text.splitlines():
        if not linea.strip():
            continue
        try:
            evento = json.loads(linea)
        except Exception:
            continue

        if evento.get("event") != "message":
            continue

        ts = int(evento.get("time", 0))
        if ts <= ultimo_ts:
            continue
        if ts > nuevo_ts:
            nuevo_ts = ts

        titulo = evento.get("title") or ""
        if titulo in ("Mandos GitHub finalizado", "Respuesta Mandos", "Chuleta Mandos"):
            continue

        msg_orig = (evento.get("message") or "").strip()
        cmd = limpiar(msg_orig)
        if not cmd:
            continue

        print(f"[CMD Mandos] {msg_orig}")

        if cmd in ("?", "ayuda", "help", "comandos"):
            enviar_ntfy(topic, CHULETA_COMANDOS, titulo_push="Chuleta Mandos", priority="default", tags="information_source")

        elif cmd == "estado":
            bl = ", ".join(cfg.get("blacklist", []))
            modo_dr = "SÍ (solo drift/joysticks)" if cfg.get("solo_drift", True) else "NO (todos)"
            res = (
                f"Tope puesto en casa: {cfg['presupuesto_max']:.0f} €\n"
                f"Solo drift: {modo_dr}\n"
                f"Blacklist ({len(cfg['blacklist'])}): {bl}"
            )
            enviar_ntfy(topic, res, titulo_push="Respuesta Mandos", priority="default", tags="gear")

        elif cmd.startswith("presupuesto "):
            val = re.search(r"(\d+(?:[.,]\d+)?)", cmd)
            if val:
                cfg["presupuesto_max"] = float(val.group(1).replace(",", "."))
                hubo_cambios = True
                enviar_ntfy(topic, f"Tope máximo en casa: {cfg['presupuesto_max']:.0f} €", titulo_push="Respuesta Mandos", priority="default", tags="white_check_mark")

        elif cmd in ("drift si", "drift on", "solo drift si"):
            cfg["solo_drift"] = True
            hubo_cambios = True
            enviar_ntfy(topic, "Filtro activado: solo mandos con fallo de joystick/drift.", titulo_push="Respuesta Mandos", priority="default", tags="white_check_mark")

        elif cmd in ("drift no", "drift off", "solo drift no"):
            cfg["solo_drift"] = False
            hubo_cambios = True
            enviar_ntfy(topic, "Filtro desactivado: avisará también mandos sin fallo indicado.", titulo_push="Respuesta Mandos", priority="default", tags="white_check_mark")

        elif cmd.startswith("bloquear "):
            palabra = msg_orig[9:].strip().lower()
            if palabra and palabra not in [x.lower() for x in cfg["blacklist"]]:
                cfg["blacklist"].append(palabra)
                hubo_cambios = True
                enviar_ntfy(topic, f"Bloqueada palabra: '{palabra}'", titulo_push="Respuesta Mandos", priority="default", tags="no_entry")

        elif cmd.startswith("desbloquear "):
            palabra = msg_orig[12:].strip().lower()
            antes = len(cfg["blacklist"])
            cfg["blacklist"] = [x for x in cfg["blacklist"] if x.lower() != palabra]
            if len(cfg["blacklist"]) < antes:
                hubo_cambios = True
                enviar_ntfy(topic, f"Desbloqueada palabra: '{palabra}'", titulo_push="Respuesta Mandos", priority="default", tags="white_check_mark")

        elif cmd == "limpiar":
            db.execute("DELETE FROM vistos")
            db.commit()
            enviar_ntfy(topic, "Historial de mandos vistos vaciado.", titulo_push="Respuesta Mandos", priority="default", tags="wastebasket")

    if hubo_cambios:
        guardar_config(cfg)

    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump({"last_ts": nuevo_ts}, f)

    return hubo_cambios

def buscar_wallapop(query, order_by="newest"):
    time.sleep(random.uniform(1.8, 3.2))
    s = obtener_sesion_wallapop()
    headers = {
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
        "order_by": order_by,
        "source": "search_box",
    }

    r = s.get("https://api.wallapop.com/api/v3/search", params=params, headers=headers, timeout=20)
    print(f"[API] '{query}' ({order_by}) -> HTTP {r.status_code}")
    r.raise_for_status()
    data = r.json()
    items = data.get("data", {}).get("section", {}).get("payload", {}).get("items", [])
    if not items:
        for k in ("search_objects", "items", "products", "results"):
            if isinstance(data.get(k), list):
                items = data[k]
                break
    print(f"      Recibidos {len(items)} anuncios")
    return items

def detectar_modelo_ps5(texto):
    if "dualsense edge" in texto or ("edge" in texto and any(k in texto for k in ("ps5", "play 5", "playstation 5", "dualsense"))):
        return "DualSense Edge"
    es_mando = any(k in texto for k in (
        "dualsense", "mando ps5", "mandos ps5", "mando play 5", "mandos play 5",
        "mando playstation 5", "mandos playstation 5", "controlador ps5"
    ))
    if not es_mando:
        return None
    ediciones = (
        "30 aniversario", "30th", "spiderman", "spider-man", "god of war",
        "astro bot", "fortnite", "hogwarts", "lebron", "helldivers",
        "last of us", "concord", "chroma", "edicion limitada"
    )
    if any(ed in texto for ed in ediciones):
        return "DualSense Edición"
    return "DualSense"

def evaluar_item(item, cfg, db, presupuesto_max):
    ad_id = str(item.get("id") or item.get("web_slug") or "")
    if not ad_id or db.execute("SELECT 1 FROM vistos WHERE id=?", (ad_id,)).fetchone():
        return False

    titulo = item.get("title") or ""
    desc = item.get("description") or ""
    texto = limpiar(f"{titulo} {desc}")

    blacklist = [limpiar(w) for w in cfg.get("blacklist", [])]
    if any(p in texto for p in blacklist):
        return False

    modelo = detectar_modelo_ps5(texto)
    if not modelo:
        return False

    fallos_drift = [w for w in cfg.get("palabras_joystick", []) if limpiar(w) in texto]
    if cfg.get("solo_drift", True) and not fallos_drift:
        return False

    precio = item.get("price")
    if isinstance(precio, dict):
        precio = precio.get("amount")
    try:
        precio = float(str(precio).replace(",", "."))
    except (TypeError, ValueError):
        return False

    if precio < 5:
        return False

    loc = item.get("location") or {}
    ciudad = loc.get("city") or loc.get("region") or "Desconocida"
    lat, lon = loc.get("latitude"), loc.get("longitude")
    local = limpiar(ciudad) in ("malaga", "malaga capital")
    dist = None
    if lat is not None and lon is not None:
        try:
            dist = distancia_parque(lat, lon)
            local = local or dist <= 25
        except (TypeError, ValueError):
            pass

    envio = not local
    coste_real = precio + (5 if envio else 0)

    if presupuesto_max > 0 and coste_real > presupuesto_max:
        return False

    slug = item.get("web_slug") or ad_id
    url = f"https://es.wallapop.com/item/{slug}"
    nota_envio = f"{precio:.0f} € + 5 € envío est." if envio else f"{precio:.0f} € en mano Málaga"
    ubicacion_txt = f"{ciudad} ({dist:.1f} km desde 29004)" if dist is not None else ciudad
    fallo_txt = ", ".join(fallos_drift[:3]) if fallos_drift else "Sin drift indicado"

    mensaje = (
        f"{modelo} — {titulo.strip()}\n"
        f"Fallo joystick: {fallo_txt}\n"
        f"Total en tu casa: {coste_real:.0f} € ({nota_envio})\n"
        f"Ubicación: {ubicacion_txt}\n"
        f"{url}"
    )

    titulo_push = f"[{dist:.1f} km] {modelo} {coste_real:.0f}€" if dist is not None else f"{modelo} {coste_real:.0f}€"

    if enviar_ntfy(cfg["ntfy_topic"], mensaje, titulo_push, url):
        db.execute("INSERT OR IGNORE INTO vistos(id) VALUES (?)", (ad_id,))
        db.commit()
        dist_txt = f"{dist:.1f} km" if dist is not None else "? km"
        print(f"[{dist_txt}] MANDO: {modelo} -> {coste_real:.0f}€")
        return True
    return False

def ejecutar_pasada(modo, presupuesto_input, margen_input, minutos_vigilancia):
    cfg = cargar_config()
    db = sqlite3.connect(DB_FILE)
    db.execute("CREATE TABLE IF NOT EXISTS vistos (id TEXT PRIMARY KEY)")
    db.commit()

    procesar_comandos_pendientes(cfg, db)

    presupuesto_max = cfg["presupuesto_max"] if presupuesto_input == "auto" else float(presupuesto_input)
    if presupuesto_input != "auto":
        cfg["presupuesto_max"] = presupuesto_max
    guardar_config(cfg)

    if modo == "configurar":
        db.close()
        resumen = f"Config mandos aplicada (Tope en casa: {presupuesto_max:.0f}€). Sin búsqueda."
        print(resumen)
        enviar_ntfy(cfg["ntfy_cmd_topic"], resumen, titulo_push="Mandos GitHub finalizado", priority="default", tags="gear")
        return

    total_revisados = 0
    total_chollos = 0

    if modo == "barrer":
        todos_ads = {}
        for q in BUSQUEDAS_PS5:
            try:
                for order in ("newest", "price_low_to_high"):
                    ads = buscar_wallapop(q, order_by=order)
                    for ad in ads:
                        ad_id = str(ad.get("id") or ad.get("web_slug") or "")
                        if ad_id:
                            todos_ads[ad_id] = ad
            except Exception as e:
                print(f"[!] Error barriendo '{q}': {e}")

        lista_ordenada = sorted(todos_ads.values(), key=obtener_distancia_item)
        total_revisados = len(lista_ordenada)
        for ad in lista_ordenada:
            if evaluar_item(ad, cfg, db, presupuesto_max):
                total_chollos += 1
    else:
        fin = time.time() + max(1, minutos_vigilancia) * 60
        while True:
            todos_ads = {}
            for q in BUSQUEDAS_PS5:
                try:
                    ads = buscar_wallapop(q, order_by="newest")
                    for ad in ads:
                        ad_id = str(ad.get("id") or ad.get("web_slug") or "")
                        if ad_id:
                            todos_ads[ad_id] = ad
                except Exception as e:
                    print(f"[!] Error buscando '{q}': {e}")

            lista_ordenada = sorted(todos_ads.values(), key=obtener_distancia_item)
            total_revisados += len(lista_ordenada)
            for ad in lista_ordenada:
                if evaluar_item(ad, cfg, db, presupuesto_max):
                    total_chollos += 1

            if time.time() >= fin:
                break
            time.sleep(25)

    db.close()
    resumen = (
        f"Mandos PS5 {modo} (Tope en casa {presupuesto_max:.0f}€): "
        f"{total_revisados} revisados | {total_chollos} mandos enviados."
    )
    print(resumen)
    enviar_ntfy(cfg["ntfy_cmd_topic"], resumen, titulo_push="Mandos GitHub finalizado", priority="default", tags="white_check_mark")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--modo", default="barrer", choices=["barrer", "vigilar", "configurar"])
    parser.add_argument("--presupuesto", default="auto")
    parser.add_argument("--margen", default="auto")
    parser.add_argument("--minutos", type=int, default=5)
    args = parser.parse_args()
    ejecutar_pasada(args.modo, args.presupuesto, args.margen, args.minutos)
