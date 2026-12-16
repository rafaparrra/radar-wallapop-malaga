import argparse
import json
import os
import random
import re
import sqlite3
import time
import unicodedata
import requests

TOPIC_IPHONE_VINTED = "iphone_vinted_rafaparrra"
TOPIC_MANDO_VINTED = "mando_vinted_rafaparrra"
TOPIC_VARIOS = "otros_vinted_rafaparrra"
TOPIC_ORDENES_VARIOS = "radar_logs_rafaparrra"
DB_FILE = "historial_vinted.db"

DEFAULT_PRECIOS_IPHONE = [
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

HEADERS_BASE = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "es-ES,es;q=0.9",
}

def normalizar(texto):
    if not texto:
        return ""
    texto = texto.lower()
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")

def leer_json(ruta, default):
    if os.path.exists(ruta):
        try:
            with open(ruta, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return default

def init_db():
    con = sqlite3.connect(DB_FILE)
    con.execute("""
        CREATE TABLE IF NOT EXISTS vistos (
            id TEXT PRIMARY KEY,
            titulo TEXT,
            precio REAL,
            total_casa REAL,
            fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    con.commit()
    return con

def ya_visto(con, item_id):
    return con.execute("SELECT 1 FROM vistos WHERE id = ?", (str(item_id),)).fetchone() is not None

def marcar_visto(con, item_id, titulo, precio, total_casa):
    con.execute(
        "INSERT OR IGNORE INTO vistos (id, titulo, precio, total_casa) VALUES (?, ?, ?, ?)",
        (str(item_id), titulo, precio, total_casa)
    )
    con.commit()

def enviar_ntfy(topic, titulo, mensaje, url=None, prioridad="high", tags="shopping_bags,euro"):
    headers = {"Title": titulo.encode("utf-8"), "Priority": prioridad, "Tags": tags}
    if url:
        headers["Click"] = url
    try:
        r = requests.post(f"https://ntfy.sh/{topic}", data=mensaje.encode("utf-8"), headers=headers, timeout=10)
        return r.status_code == 200
    except Exception as e:
        print(f"[Error ntfy] {e}")
        return False

def crear_sesion_vinted():
    s = requests.Session()
    s.headers.update(HEADERS_BASE)
    try:
        r = s.get("https://www.vinted.es/", timeout=15)
        print(f"[Vinted Sesión] HTTP {r.status_code} | Cookies: {len(s.cookies)}")
    except Exception as e:
        print(f"[Error sesión Vinted] {e}")
    s.headers.update({
        "Referer": "https://www.vinted.es/",
        "Upgrade-Insecure-Requests": "1"
    })
    return s

def extraer_precio_numero(val):
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        limpio = val.replace("€", "").replace("EUR", "").replace("\xa0", "").strip().replace(",", ".")
        m = re.search(r"\d+(?:\.\d+)?", limpio)
        if m:
            try:
                return float(m.group(0))
            except Exception:
                return 0.0
    return 0.0

def buscar_vinted(sesion, query, max_precio=0):
    url = "https://www.vinted.es/catalog"
    params = {
        "search_text": query,
        "currency": "EUR",
        "order": "newest_first"
    }
    if max_precio and max_precio > 0:
        params["price_to"] = int(max_precio)

    try:
        r = sesion.get(url, params=params, timeout=15)
        print(f"[Vinted Web] '{query}' -> HTTP {r.status_code}")
        if r.status_code != 200:
            return []

        html_limpio = r.text.replace("\\u002F", "/").replace("\\/", "/")
        items = []
        vistos = set()

        for m in re.finditer(r'/items/(\d+)-([a-zA-Z0-9\-]+)(?:\?[^"\s<>\\]*)?', html_limpio):
            ad_id = m.group(1)
            if ad_id in vistos:
                continue
            vistos.add(ad_id)

            slug = m.group(2)
            titulo = slug.replace("-", " ").strip()

            ventana = html_limpio[max(0, m.start() - 150):m.end() + 500]
            precio_val = 0.0
            for pat in [
                r'"amount"\s*:\s*"?([0-9]+(?:[.,][0-9]+)?)"?',
                r'([0-9]+(?:[.,][0-9]{2}))\s*€',
                r'€\s*([0-9]+(?:[.,][0-9]{2}))'
            ]:
                mp = re.search(pat, ventana)
                if mp:
                    precio_val = extraer_precio_numero(mp.group(1))
                    if precio_val > 0:
                        break

            items.append({
                "id": ad_id,
                "title": titulo,
                "price": precio_val,
                "url": f"https://www.vinted.es/items/{ad_id}-{slug}"
            })

        print(f"             Extraídos {len(items)} anuncios")
        return items
    except Exception as e:
        print(f"[Error Vinted Web] {e}")
        return []

def evaluar_iphone_vinted(it, cfg_ip, con, vistos_sesion):
    ad_id = str(it.get("id") or "")
    if not ad_id or ad_id in vistos_sesion:
        return False, False
    vistos_sesion.add(ad_id)

    if ya_visto(con, ad_id):
        return True, False

    titulo = it.get("title") or ""
    texto = normalizar(titulo)

    blacklist = [normalizar(w) for w in cfg_ip.get("blacklist", [])] + [
        "funda", "coque", "hoesje", "cover", "custodia", "etui",
        "cristal", "protector", "verre", "glass", "screenprotector",
        "caja vacia", "solo caja", "boite vide", "empty box", "doos",
        "carcasa", "cable", "cargador", "chargeur", "oplader",
        "icloud", "bloqueado", "bloque", "placa", "piezas", "pour pieces", "replica", "clon"
    ]
    if any(b and b in texto for b in blacklist):
        return True, False

    precios = cfg_ip.get("precios") or DEFAULT_PRECIOS_IPHONE
    nombres_modelos = sorted({x["modelo"] for x in precios}, key=len, reverse=True)
    modelo = next((m for m in nombres_modelos if normalizar(m) in texto), None)
    if not modelo:
        return True, False

    filas = [x for x in precios if x["modelo"] == modelo]
    match_gb = re.search(r"(?<!\d)(128|256|512)\s*(?:gb|go|g\b)?", texto)
    inferido = not match_gb
    gb = int(match_gb.group(1)) if match_gb else min(x["capacidad_gb"] for x in filas)
    fila = next((x for x in filas if x["capacidad_gb"] == gb), None)
    if not fila:
        return True, False

    precio = extraer_precio_numero(it.get("price"))
    if precio <= 0:
        return True, False

    if precio < 0.45 * fila["precio_venta"]:
        return True, False

    envio_aprox = 12.0
    coste_real = precio + envio_aprox

    presupuesto_max = float(cfg_ip.get("presupuesto_max", 300.0))
    margen_min = float(cfg_ip.get("margen_min", 30.0))

    if presupuesto_max > 0 and coste_real > presupuesto_max:
        return True, False

    beneficio = fila["precio_venta"] - coste_real
    if beneficio < margen_min:
        return True, False

    url_item = it.get("url") or f"https://www.vinted.es/items/{ad_id}"
    nota_gb = " [GB no especificados - base]" if inferido else ""

    mensaje = (
        f"[VINTED] {modelo} {gb} GB{nota_gb}\n"
        f"Precio anuncio: {precio:.0f} € -> En casa aprox: {coste_real:.0f} € (+{envio_aprox:.0f}€ envío/prot.)\n"
        f"Venta asegurada: {fila['precio_venta']} €\n"
        f"BENEFICIO LIMPIO: +{beneficio:.0f} €\n"
        f"{url_item}"
    )
    titulo_push = f"[Vinted] {modelo} (+{beneficio:.0f} EUR)"

    if enviar_ntfy(TOPIC_IPHONE_VINTED, titulo_push, mensaje, url=url_item, prioridad="high", tags="iphone,moneybag"):
        marcar_visto(con, ad_id, titulo, precio, coste_real)
        print(f"[VINTED IPHONE] {modelo} {gb}GB -> {coste_real:.0f}€ en casa | +{beneficio:.0f}€ limpio")
        return True, True
    return True, False

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--modo", default="todo")
    args = parser.parse_args()

    cfg_ip = leer_json("config.json", {"presupuesto_max": 300.0, "margen_min": 30.0, "blacklist": [], "precios": DEFAULT_PRECIOS_IPHONE})
    if not cfg_ip.get("precios"):
        cfg_ip["precios"] = DEFAULT_PRECIOS_IPHONE

    cfg_md = leer_json("config_mandos.json", {"presupuesto_max": 30, "solo_drift": True, "blacklist": []})
    cfg_cu = leer_json("config_custom.json", {"blacklist_global": [], "busquedas": []})

    con = init_db()
    sesion = crear_sesion_vinted()

    revisados = 0
    enviados = 0
    vistos_sesion = set()

    # 1. IPHONES -> canal TOPIC_IPHONE_VINTED
    if args.modo in ("iphones", "todo"):
        presupuesto_max = float(cfg_ip.get("presupuesto_max", 300.0))
        margen_min = float(cfg_ip.get("margen_min", 30.0))
        precios = cfg_ip["precios"]

        if presupuesto_max > 0:
            modelos_posibles = {
                x["modelo"] for x in precios
                if (x["precio_venta"] - margen_min) <= presupuesto_max or x["precio_venta"] <= presupuesto_max + 150
            }
            busquedas_ip = sorted({m.split()[0] + " " + m.split()[1] for m in modelos_posibles if len(m.split()) >= 2}, reverse=True)
        else:
            busquedas_ip = sorted({m["modelo"].split()[0] + " " + m["modelo"].split()[1] for m in precios if len(m["modelo"].split()) >= 2}, reverse=True)

        for q in busquedas_ip:
            items = buscar_vinted(sesion, q, max_precio=int(presupuesto_max) if presupuesto_max > 0 else 0)
            for it in items:
                rev, env = evaluar_iphone_vinted(it, cfg_ip, con, vistos_sesion)
                if rev:
                    revisados += 1
                if env:
                    enviados += 1
            time.sleep(random.uniform(1.5, 2.6))

    # 2. MANDOS PS5 -> canal TOPIC_MANDO_VINTED y OTROS -> TOPIC_VARIOS
    tareas_varios = []

    if args.modo in ("mandos", "todo"):
        tope_md = float(cfg_md.get("presupuesto_max", 30))
        solo_drift = cfg_md.get("solo_drift", True)
        bl_md = [normalizar(w) for w in cfg_md.get("blacklist", [])] + [
            "funda", "coque", "hoesje", "caja", "boite", "cable", "soporte", "stand",
            "botones", "buttons", "carcasa", "shell", "ps4", "dualshock",
            "reparacion", "reparation", "riparazione", "reparatie", "forfait", "service",
            "kit", "outil", "outils", "herramienta", "destornillador", "tournevis",
            "modulo", "module", "potentiometre", "potenciometro", "capteur", "sensor",
            "hall effect", "tmr", "alps", "nappe", "flex", "ressort", "muelle",
            "piece detachee", "pieces detachees", "repuesto", "recambio", "rechange",
            "sin drift", "no drift", "sans drift", "senza drift", "geen drift", "ningun drift"
        ]
        # Incluye fallos reales en ES / FR / IT / NL además de drift
        palabras_fallo = [
            "drift", "deriva", "stick", "joystick", "analogico", "r3", "l3", "se mueve",
            "hs", "hors service", "defectueux", "defectueuse", "panne", "en panne",
            "abime", "casse", "pour pieces", "para piezas", "averiado", "fallo",
            "non funzionante", "guasto", "difettoso", "kapot", "defect"
        ]

        busquedas_mandos = [
            "dualsense drift",
            "dualsense hs",
            "manette ps5 hs",
            "manette ps5 drift",
            "mando ps5 drift",
            "mando ps5 averiado"
        ]

        for q in busquedas_mandos:
            tareas_varios.append({
                "cat": "Mando PS5 Vinted",
                "topic": TOPIC_MANDO_VINTED,
                "tags": "video_game,wrench",
                "query": q,
                "tope": tope_md,
                "extra_envio": 6.0,
                "min_precio": 8.0,  # evita repuestos sueltos de 2-5 €
                "req": ["dualsense", "ps5", "playstation 5"],
                "req_any": True,
                "exigir_drift": solo_drift,
                "palabras_drift": palabras_fallo,
                "bl": bl_md
            })


    if args.modo in ("custom", "todo"):
        bl_gl = [normalizar(w) for w in cfg_cu.get("blacklist_global", [])]
        for b in cfg_cu.get("busquedas", []):
            if not b.get("activa", True):
                continue
            tareas_varios.append({
                "cat": f"{b.get('nombre', b.get('query'))} (Vinted)",
                "topic": TOPIC_VARIOS,
                "tags": "shopping_bags,euro",
                "query": b.get("query", ""),
                "tope": float(b.get("presupuesto_max", 100)),
                "extra_envio": 6.0,
                "min_precio": 5.0,
                "req": [normalizar(x) for x in b.get("obligatorias", []) if x.strip()],
                "req_any": False,
                "exigir_drift": False,
                "bl": bl_gl + [normalizar(x) for x in b.get("blacklist", []) if x.strip()]
            })

    for t in tareas_varios:
        q = t["query"].strip()
        if not q:
            continue
        items = buscar_vinted(sesion, q, max_precio=t["tope"])
        for it in items:
            item_id = str(it.get("id", ""))
            if not item_id or item_id in vistos_sesion:
                continue
            vistos_sesion.add(item_id)
            revisados += 1

            if ya_visto(con, item_id):
                continue

            titulo = it.get("title", "") or ""
            texto = normalizar(titulo)

            if any(b and b in texto for b in t["bl"]):
                continue

            if t.get("exigir_drift"):
                if not any(pd in texto for pd in t.get("palabras_drift", [])):
                    continue

            reqs = t.get("req", [])
            if reqs:
                if t.get("req_any"):
                    if not any(r in texto for r in reqs):
                        continue
                else:
                    if not all(r in texto for r in reqs):
                        continue

            precio = extraer_precio_numero(it.get("price"))
            if precio <= 0 or precio < t["min_precio"]:
                continue

            total_casa = precio + t["extra_envio"]
            if total_casa > t["tope"]:
                continue

            url_item = it.get("url") or f"https://www.vinted.es/items/{item_id}"
            txt_precio = f"{precio:.0f}€ -> En casa aprox: {total_casa:.0f}€ (tope {t['tope']:.0f}€)"

            marcar_visto(con, item_id, titulo, precio, total_casa)
            cuerpo = (
                f"Categoría: {t['cat']}\n"
                f"{txt_precio}\n"
                f"{url_item}"
            )
            enviar_ntfy(
                t["topic"],
                f"[Vinted] {total_casa:.0f}€: {titulo[:42]}",
                cuerpo,
                url=url_item,
                prioridad="high",
                tags=t["tags"]
            )
            enviados += 1
            print(f"[VINTED] {t['cat']}: {titulo} -> {txt_precio}")

        time.sleep(random.uniform(1.5, 2.6))

    resumen = f"Vinted ({args.modo}): {revisados} revisados | {enviados} chollos enviados."
    print(resumen)
    enviar_ntfy(TOPIC_ORDENES_VARIOS, "Resumen Vinted", resumen, prioridad="low", tags="white_check_mark")
    con.close()

if __name__ == "__main__":
    main()
