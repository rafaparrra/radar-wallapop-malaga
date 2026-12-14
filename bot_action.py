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

CONFIG_FILE = "config.json"
DB_FILE = "historial.db"
STATE_FILE = "ntfy_state.json"
LAT_BASE = 36.6918
LON_BASE = -4.4535

DEFAULT_CONFIG = {
    "ntfy_topic": "chollos_iphone_malaga_rafaparrra",
    "ntfy_cmd_topic": "ordenes_iphone_rafaparrra",
    "presupuesto_max": 300.0,
    "margen_min": 30.0,
    "blacklist": [
        "roto", "rota", "pantalla rota", "cristal roto", "icloud", "bloqueado",
        "para piezas", "despiece", "no enciende", "con fallo", "tiene fallo",
        "funda ", "carcasa ", "caja vacia", "solo caja", "protector ",
        "replica", "clon", "pieza desconocida", "sustitucion",
        "face id no", "true tone no", "tapa trasera rota", "chasis doblado"
    ],
    "precios": [
        {"modelo": "iPhone 17", "capacidad_gb": 256, "precio_venta": 665},
        {"modelo": "iPhone 17", "capacidad_gb": 512, "precio_venta": 705},
        {"modelo": "iPhone 17 Pro", "capacidad_gb": 256, "precio_venta": 850},
        {"modelo": "iPhone 17 Pro", "capacidad_gb": 512, "precio_venta": 890},
        {"modelo": "iPhone 17 Pro Max", "capacidad_gb": 256, "precio_venta": 920},
        {"modelo": "iPhone 17 Pro Max", "capacidad_gb": 512, "precio_venta": 965},
        {"modelo": "iPhone 16", "capacidad_gb": 128, "precio_venta": 450},
        {"modelo": "iPhone 16", "capacidad_gb": 256, "precio_venta": 520},
        {"modelo": "iPhone 16", "capacidad_gb": 512, "precio_venta": 570},
        {"modelo": "iPhone 16 Plus", "capacidad_gb": 128, "precio_venta": 475},
        {"modelo": "iPhone 16 Plus", "capacidad_gb": 256, "precio_venta": 555},
        {"modelo": "iPhone 16 Plus", "capacidad_gb": 512, "precio_venta": 600},
        {"modelo": "iPhone 16 Pro", "capacidad_gb": 128, "precio_venta": 530},
        {"modelo": "iPhone 16 Pro", "capacidad_gb": 256, "precio_venta": 570},
        {"modelo": "iPhone 16 Pro", "capacidad_gb": 512, "precio_venta": 640},
        {"modelo": "iPhone 16 Pro Max", "capacidad_gb": 256, "precio_venta": 670},
        {"modelo": "iPhone 16 Pro Max", "capacidad_gb": 512, "precio_venta": 710},
        {"modelo": "iPhone 15", "capacidad_gb": 128, "precio_venta": 340},
        {"modelo": "iPhone 15", "capacidad_gb": 256, "precio_venta": 390},
        {"modelo": "iPhone 15", "capacidad_gb": 512, "precio_venta": 430},
        {"modelo": "iPhone 15 Plus", "capacidad_gb": 128, "precio_venta": 370},
        {"modelo": "iPhone 15 Plus", "capacidad_gb": 256, "precio_venta": 440},
        {"modelo": "iPhone 15 Plus", "capacidad_gb": 512, "precio_venta": 465},
        {"modelo": "iPhone 15 Pro", "capacidad_gb": 128, "precio_venta": 435},
        {"modelo": "iPhone 15 Pro", "capacidad_gb": 256, "precio_venta": 460},
        {"modelo": "iPhone 15 Pro", "capacidad_gb": 512, "precio_venta": 500},
        {"modelo": "iPhone 15 Pro Max", "capacidad_gb": 256, "precio_venta": 510},
        {"modelo": "iPhone 15 Pro Max", "capacidad_gb": 512, "precio_venta": 570},
        {"modelo": "iPhone 14 Plus", "capacidad_gb": 128, "precio_venta": 270},
        {"modelo": "iPhone 14 Plus", "capacidad_gb": 256, "precio_venta": 310},
        {"modelo": "iPhone 14 Plus", "capacidad_gb": 512, "precio_venta": 345},
        {"modelo": "iPhone 14 Pro", "capacidad_gb": 128, "precio_venta": 350},
        {"modelo": "iPhone 14 Pro", "capacidad_gb": 256, "precio_venta": 385},
        {"modelo": "iPhone 14 Pro", "capacidad_gb": 512, "precio_venta": 420},
        {"modelo": "iPhone 14 Pro Max", "capacidad_gb": 128, "precio_venta": 375},
        {"modelo": "iPhone 14 Pro Max", "capacidad_gb": 256, "precio_venta": 420},
        {"modelo": "iPhone 14 Pro Max", "capacidad_gb": 512, "precio_venta": 455},
        {"modelo": "iPhone 14", "capacidad_gb": 128, "precio_venta": 245},
        {"modelo": "iPhone 14", "capacidad_gb": 256, "precio_venta": 285},
        {"modelo": "iPhone 14", "capacidad_gb": 512, "precio_venta": 320},
        {"modelo": "iPhone 13", "capacidad_gb": 128, "precio_venta": 185},
        {"modelo": "iPhone 13", "capacidad_gb": 256, "precio_venta": 220},
        {"modelo": "iPhone 13", "capacidad_gb": 512, "precio_venta": 250},
        {"modelo": "iPhone 13 Pro", "capacidad_gb": 128, "precio_venta": 285},
        {"modelo": "iPhone 13 Pro", "capacidad_gb": 256, "precio_venta": 305},
        {"modelo": "iPhone 13 Pro", "capacidad_gb": 512, "precio_venta": 330},
        {"modelo": "iPhone 13 Pro Max", "capacidad_gb": 128, "precio_venta": 305},
        {"modelo": "iPhone 13 Pro Max", "capacidad_gb": 256, "precio_venta": 330},
        {"modelo": "iPhone 13 Pro Max", "capacidad_gb": 512, "precio_venta": 350},
    ]
}

CHULETA_COMANDOS = (
    "COMANDOS DISPONIBLES:\n"
    "• estado -> Ver presupuesto, margen y bloqueos\n"
    "• presupuesto 350 -> Fijar máximo € (0 = sin límite)\n"
    "• margen 40 -> Fijar beneficio mínimo €\n"
    "• bloquear palabra -> Añadir a lista negra\n"
    "• desbloquear palabra -> Quitar de lista negra\n"
    "• precio iphone 15 pro 256 480 -> Actualizar venta\n"
    "• limpiar -> Vaciar historial de vistos"
)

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

def enviar_ntfy(topic, mensaje, titulo_push="Alerta Wallapop", url_anuncio=None, priority="high", tags="iphone,moneybag"):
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
    topic = cfg.get("ntfy_cmd_topic", "ordenes_iphone_rafaparrra")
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
        if titulo in ("Radar finalizado", "Respuesta Radar", "Chuleta Radar"):
            continue

        msg_orig = (evento.get("message") or "").strip()
        cmd = limpiar(msg_orig)
        if not cmd:
            continue

        print(f"[CMD ntfy] {msg_orig}")

        if cmd in ("?", "ayuda", "help", "comandos"):
            enviar_ntfy(topic, CHULETA_COMANDOS, titulo_push="Chuleta Radar", priority="default", tags="information_source")

        elif cmd == "estado":
            bl = ", ".join(cfg.get("blacklist", []))
            res = (
                f"Presupuesto máx: {cfg['presupuesto_max']:.0f} €\n"
                f"Margen mín: {cfg['margen_min']:.0f} €\n"
                f"Blacklist ({len(cfg['blacklist'])}): {bl}"
            )
            enviar_ntfy(topic, res, titulo_push="Respuesta Radar", priority="default", tags="gear")

        elif cmd.startswith("presupuesto "):
            val = re.search(r"(\d+(?:[.,]\d+)?)", cmd)
            if val:
                cfg["presupuesto_max"] = float(val.group(1).replace(",", "."))
                hubo_cambios = True
                enviar_ntfy(topic, f"Presupuesto actualizado a {cfg['presupuesto_max']:.0f} €", titulo_push="Respuesta Radar", priority="default", tags="white_check_mark")

        elif cmd.startswith("margen "):
            val = re.search(r"(\d+(?:[.,]\d+)?)", cmd)
            if val:
                cfg["margen_min"] = float(val.group(1).replace(",", "."))
                hubo_cambios = True
                enviar_ntfy(topic, f"Margen mínimo actualizado a {cfg['margen_min']:.0f} €", titulo_push="Respuesta Radar", priority="default", tags="white_check_mark")

        elif cmd.startswith("bloquear "):
            palabra = msg_orig[9:].strip().lower()
            if palabra and palabra not in [x.lower() for x in cfg["blacklist"]]:
                cfg["blacklist"].append(palabra)
                hubo_cambios = True
                enviar_ntfy(topic, f"Bloqueada palabra: '{palabra}'", titulo_push="Respuesta Radar", priority="default", tags="no_entry")

        elif cmd.startswith("desbloquear "):
            palabra = msg_orig[12:].strip().lower()
            antes = len(cfg["blacklist"])
            cfg["blacklist"] = [x for x in cfg["blacklist"] if x.lower() != palabra]
            if len(cfg["blacklist"]) < antes:
                hubo_cambios = True
                enviar_ntfy(topic, f"Desbloqueada palabra: '{palabra}'", titulo_push="Respuesta Radar", priority="default", tags="white_check_mark")

        elif cmd.startswith("precio "):
            m = re.match(r"precio\s+(.+?)\s+(128|256|512)\s+(\d+(?:[.,]\d+)?)", cmd)
            if m:
                mod_buscado, gb, nuevo_p = m.group(1).strip(), int(m.group(2)), float(m.group(3).replace(",", "."))
                actualizado = False
                for fila in cfg["precios"]:
                    if limpiar(fila["modelo"]) == mod_buscado and fila["capacidad_gb"] == gb:
                        fila["precio_venta"] = nuevo_p
                        actualizado = True
                        hubo_cambios = True
                        enviar_ntfy(topic, f"Actualizado {fila['modelo']} {gb}GB -> venta {nuevo_p:.0f} €", titulo_push="Respuesta Radar", priority="default", tags="white_check_mark")
                        break
                if not actualizado:
                    enviar_ntfy(topic, f"No encontré '{mod_buscado} {gb}GB' en la tabla.", titulo_push="Respuesta Radar", priority="default", tags="warning")

        elif cmd == "limpiar":
            db.execute("DELETE FROM vistos")
            db.commit()
            enviar_ntfy(topic, "Historial de anuncios vistos vaciado.", titulo_push="Respuesta Radar", priority="default", tags="wastebasket")

    if hubo_cambios:
        guardar_config(cfg)

    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump({"last_ts": nuevo_ts}, f)

    return hubo_cambios

def obtener_busquedas(cfg, presupuesto_max, margen_min):
    precios = cfg.get("precios", [])
    if presupuesto_max > 0:
        modelos_posibles = {
            x["modelo"] for x in precios
            if (x["precio_venta"] - margen_min) <= presupuesto_max or x["precio_venta"] <= presupuesto_max + 150
        }
        return sorted({m.split()[0] + " " + m.split()[1] for m in modelos_posibles if len(m.split()) >= 2}, reverse=True)
    return sorted({m["modelo"].split()[0] + " " + m["modelo"].split()[1] for m in precios if len(m["modelo"].split()) >= 2}, reverse=True)

def buscar_wallapop(query, order_by="newest", min_price=None, max_price=None):
    time.sleep(random.uniform(1.5, 2.8))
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
        "order_by": order_by,
        "source": "search_box",
    }
    if min_price is not None:
        params["min_sale_price"] = min_price
    if max_price is not None and max_price > 0:
        params["max_sale_price"] = max_price

    r = requests.get("https://api.wallapop.com/api/v3/search", params=params, headers=headers, timeout=20)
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

def evaluar_item(item, cfg, db, presupuesto_max, margen_min):
    ad_id = str(item.get("id") or item.get("web_slug") or "")
    if not ad_id or db.execute("SELECT 1 FROM vistos WHERE id=?", (ad_id,)).fetchone():
        return False

    titulo = item.get("title") or ""
    desc = item.get("description") or ""
    texto = limpiar(f"{titulo} {desc}")

    blacklist = [limpiar(w) for w in cfg.get("blacklist", [])]
    if any(p in texto for p in blacklist):
        return False

    dist = obtener_distancia_item(item)
    if dist is not None and dist > 25 and not permite_envio(item):
        return False
        
    precios = cfg.get("precios", [])
    nombres_modelos = sorted({x["modelo"] for x in precios}, key=len, reverse=True)
    modelo = next((m for m in nombres_modelos if limpiar(m) in texto), None)
    if not modelo:
        return False

    filas = [x for x in precios if x["modelo"] == modelo]
    match = re.search(r"(?<!\d)(128|256|512)\s*(?:gb|g\b)", texto)
    inferido = not match
    gb = int(match.group(1)) if match else min(x["capacidad_gb"] for x in filas)
    fila = next((x for x in filas if x["capacidad_gb"] == gb), None)
    if not fila:
        return False

    precio = item.get("price")
    if isinstance(precio, dict):
        precio = precio.get("amount")
    try:
        precio = float(str(precio).replace(",", "."))
    except (TypeError, ValueError):
        return False

    if precio < 0.45 * fila["precio_venta"]:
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
    coste_real = precio + (20 if envio else 0)

    if presupuesto_max > 0 and coste_real > presupuesto_max:
        return False

    beneficio = fila["precio_venta"] - coste_real
    if beneficio < margen_min:
        return False

    slug = item.get("web_slug") or ad_id
    url = f"https://es.wallapop.com/item/{slug}"
    nota_gb = " [GB no especificados - base]" if inferido else ""
    nota_envio = "Envío +20 € incluido" if envio else "En mano Málaga"
    ubicacion_txt = f"{ciudad} ({dist:.1f} km desde 29004)" if dist is not None else ciudad

    mensaje = (
        f"{modelo} {gb} GB{nota_gb}\n"
        f"Coste en tu casa: {coste_real:.0f} € ({nota_envio})\n"
        f"Venta asegurada: {fila['precio_venta']} €\n"
        f"BENEFICIO LIMPIO: +{beneficio:.0f} €\n"
        f"Ubicación: {ubicacion_txt}\n"
        f"{url}"
    )

    titulo_push = f"[{dist:.1f} km] {modelo} (+{beneficio:.0f} EUR)" if dist is not None else f"{modelo} (+{beneficio:.0f} EUR)"

    if enviar_ntfy(cfg["ntfy_topic"], mensaje, titulo_push, url):
        db.execute("INSERT OR IGNORE INTO vistos(id) VALUES (?)", (ad_id,))
        db.commit()
        dist_txt = f"{dist:.1f} km" if dist is not None else "? km"
        print(f"[{dist_txt}] CHOLLO: {modelo} {gb}GB -> {coste_real:.0f}€ | +{beneficio:.0f}€")
        return True
    return False

def ejecutar_pasada(modo, presupuesto_input, margen_input, minutos_vigilancia):
    cfg = cargar_config()
    db = sqlite3.connect(DB_FILE)
    db.execute("CREATE TABLE IF NOT EXISTS vistos (id TEXT PRIMARY KEY)")
    db.commit()

    procesar_comandos_pendientes(cfg, db)

    presupuesto_max = cfg["presupuesto_max"] if presupuesto_input == "auto" else float(presupuesto_input)
    margen_min = cfg["margen_min"] if margen_input == "auto" else float(margen_input)

    if presupuesto_input != "auto":
        cfg["presupuesto_max"] = presupuesto_max
    if margen_input != "auto":
        cfg["margen_min"] = margen_min
    guardar_config(cfg)

    if modo == "configurar":
        db.close()
        resumen = f"Configuración aplicada (Max {presupuesto_max:.0f}€ | Margen {margen_min:.0f}€). Sin búsqueda."
        print(resumen)
        enviar_ntfy(cfg["ntfy_cmd_topic"], resumen, titulo_push="Radar finalizado", priority="default", tags="gear")
        return

    busquedas = obtener_busquedas(cfg, presupuesto_max, margen_min)
    total_revisados = 0
    total_chollos = 0

    if modo == "barrer":
        todos_ads = {}
        for q in busquedas:
            try:
                for order in ("newest", "price_low_to_high"):
                    ads = buscar_wallapop(q, order_by=order, min_price=90, max_price=int(presupuesto_max) if presupuesto_max > 0 else None)
                    for ad in ads:
                        ad_id = str(ad.get("id") or ad.get("web_slug") or "")
                        if ad_id:
                            todos_ads[ad_id] = ad
            except Exception as e:
                print(f"[!] Error barriendo {q}: {e}")

        lista_ordenada = sorted(todos_ads.values(), key=obtener_distancia_item)
        total_revisados = len(lista_ordenada)
        for ad in lista_ordenada:
            if evaluar_item(ad, cfg, db, presupuesto_max, margen_min):
                total_chollos += 1
    else:
        fin = time.time() + max(1, minutos_vigilancia) * 60
        while True:
            todos_ads = {}
            for q in busquedas:
                try:
                    ads = buscar_wallapop(q, order_by="newest")
                    for ad in ads:
                        ad_id = str(ad.get("id") or ad.get("web_slug") or "")
                        if ad_id:
                            todos_ads[ad_id] = ad
                except Exception as e:
                    print(f"[!] Error buscando {q}: {e}")

            lista_ordenada = sorted(todos_ads.values(), key=obtener_distancia_item)
            total_revisados += len(lista_ordenada)
            for ad in lista_ordenada:
                if evaluar_item(ad, cfg, db, presupuesto_max, margen_min):
                    total_chollos += 1

            if time.time() >= fin:
                break
            time.sleep(25)

    db.close()
    resumen = (
        f"Modo {modo} (Max {presupuesto_max:.0f}€ | Margen {margen_min:.0f}€): "
        f"{total_revisados} revisados | {total_chollos} chollos enviados."
    )
    print(resumen)
    enviar_ntfy(cfg["ntfy_cmd_topic"], resumen, titulo_push="Radar finalizado", priority="default", tags="white_check_mark")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--modo", default="barrer", choices=["barrer", "vigilar", "configurar"])
    parser.add_argument("--presupuesto", default="auto")
    parser.add_argument("--margen", default="auto")
    parser.add_argument("--minutos", type=int, default=5)
    args = parser.parse_args()
    ejecutar_pasada(args.modo, args.presupuesto, args.margen, args.minutos)
