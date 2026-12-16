import argparse
import json
import os
import random
import re
import sqlite3
import time
import unicodedata
import requests

TOPIC_CHATS = "chollos_varios_malaga_rafaparrra"
TOPIC_ORDENES = "ordenes_varios_rafaparrra"
DB_FILE = "historial_vinted.db"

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
    con.execute("CREATE TABLE IF NOT EXISTS vistos (id TEXT PRIMARY KEY, titulo TEXT, precio REAL, fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    con.commit()
    return con

def ya_visto(con, item_id):
    return con.execute("SELECT 1 FROM vistos WHERE id = ?", (str(item_id),)).fetchone() is not None

def marcar_visto(con, item_id, titulo, precio):
    con.execute("INSERT OR IGNORE INTO vistos (id, titulo, precio) VALUES (?, ?, ?)", (str(item_id), titulo, precio))
    con.commit()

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
    if isinstance(val, dict):
        return extraer_precio_numero(val.get("amount") or val.get("value") or 0)
    if isinstance(val, str):
        limpio = val.replace("€", "").replace("EUR", "").replace("\xa0", "").strip().replace(",", ".")
        m = re.search(r"\d+(?:\.\d+)?", limpio)
        if m:
            try:
                return float(m.group(0))
            except Exception:
                return 0.0
    return 0.0

def buscar_vinted(sesion, query, max_precio):
    url = "https://www.vinted.es/catalog"
    params = {
        "search_text": query,
        "price_to": int(max_precio),
        "currency": "EUR",
        "order": "newest_first"
    }
    try:
        r = sesion.get(url, params=params, timeout=15)
        print(f"[Vinted Web] '{query}' (<={int(max_precio)}€) -> HTTP {r.status_code}")
        if r.status_code != 200:
            return []

        html = r.text
        items = []
        vistos = set()

        # Patrón 1: objetos JSON con id, title, price y url
        patron_json = re.compile(
            r'\{"id":(\d+),"title":"([^"]+)","price":(\{[^}]+\}|"[0-9.,\s€]+"|[0-9]+(?:\.[0-9]+)?)[^}]*?"url":"([^"]+)"',
            re.DOTALL
        )
        for m in patron_json.finditer(html):
            ad_id = m.group(1)
            if ad_id in vistos:
                continue
            vistos.add(ad_id)
            titulo = m.group(2).encode("utf-8").decode("unicode_escape", errors="ignore")
            precio_raw = m.group(3)
            url_item = m.group(4).replace("\\u002F", "/").replace("\\/", "/")
            try:
                precio_val = json.loads(precio_raw)
            except Exception:
                precio_val = precio_raw.strip('"')

            items.append({
                "id": ad_id,
                "title": titulo,
                "price": precio_val,
                "url": url_item,
                "user": {"login": "vinted"}
            })

        # Patrón 2 de respaldo: enlaces directos a /items/<id>-<slug> en HTML
        if not items:
            for m in re.finditer(r'href="((?:https://www\.vinted\.es)?/items/(\d+)[^"]*)"[^>]*title="([^"]+)"', html):
                url_item = m.group(1)
                ad_id = m.group(2)
                titulo = m.group(3)
                if ad_id in vistos:
                    continue
                vistos.add(ad_id)
                items.append({
                    "id": ad_id,
                    "title": titulo,
                    "price": 0,
                    "url": url_item,
                    "user": {"login": "vinted"}
                })

        print(f"             Extraídos {len(items)} anuncios")
        return items
    except Exception as e:
        print(f"[Error Vinted Web] {e}")
        return []

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--modo", default="todo")
    args = parser.parse_args()

    cfg_ip = leer_json("config.json", {"presupuesto_max": 300, "blacklist": []})
    cfg_md = leer_json("config_mandos.json", {"presupuesto_max": 30, "solo_drift": True, "blacklist": []})
    cfg_cu = leer_json("config_custom.json", {"blacklist_global": [], "busquedas": []})

    con = init_db()
    sesion = crear_sesion_vinted()

    tareas = []

    if args.modo in ("iphones", "todo"):
        tope_ip = float(cfg_ip.get("presupuesto_max", 300))
        bl_ip = [normalizar(w) for w in cfg_ip.get("blacklist", [])] + [
            "funda", "cristal", "protector", "caja vacia", "solo caja", "carcasa",
            "cable", "cargador", "icloud", "bloqueado", "placa", "piezas", "replica", "clon"
        ]
        for q in ["iphone 13", "iphone 14", "iphone 15", "iphone 16", "iphone pro"]:
            tareas.append({
                "cat": "iPhone Vinted",
                "query": q,
                "tope": tope_ip,
                "extra_envio": 12.0,
                "min_precio": 60.0,
                "req": ["iphone"],
                "req_any": False,
                "exigir_drift": False,
                "bl": bl_ip
            })

    if args.modo in ("mandos", "todo"):
        tope_md = float(cfg_md.get("presupuesto_max", 30))
        solo_drift = cfg_md.get("solo_drift", True)
        bl_md = [normalizar(w) for w in cfg_md.get("blacklist", [])] + [
            "funda", "caja", "cable", "soporte", "botones", "carcasa", "ps4", "dualshock",
            "sin drift", "no drift", "sans drift", "senza drift", "ningun drift", "ningún drift"
        ]
        palabras_drift = ["drift", "deriva", "stick", "joystick", "analogico", "analógico", "r3", "l3", "se mueve solo"]

        for q in ["dualsense drift", "mando ps5 drift", "manette ps5 drift", "controller ps5 drift"]:
            tareas.append({
                "cat": "Mando PS5 Vinted",
                "query": q,
                "tope": tope_md,
                "extra_envio": 6.0,
                "min_precio": 6.0,
                "req": ["dualsense", "ps5"],
                "req_any": True,
                "exigir_drift": solo_drift,
                "palabras_drift": palabras_drift,
                "bl": bl_md
            })

    if args.modo in ("custom", "todo"):
        bl_gl = [normalizar(w) for w in cfg_cu.get("blacklist_global", [])]
        for b in cfg_cu.get("busquedas", []):
            if not b.get("activa", True):
                continue
            tareas.append({
                "cat": f"{b.get('nombre', b.get('query'))} (Vinted)",
                "query": b.get("query", ""),
                "tope": float(b.get("presupuesto_max", 100)),
                "extra_envio": 6.0,
                "min_precio": 5.0,
                "req": [normalizar(x) for x in b.get("obligatorias", []) if x.strip()],
                "req_any": False,
                "exigir_drift": False,
                "bl": bl_gl + [normalizar(x) for x in b.get("blacklist", []) if x.strip()]
            })

    revisados = 0
    enviados = 0
    vistos_sesion = set()

    for t in tareas:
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
            marca = it.get("brand_title", "") or ""
            texto = normalizar(f"{titulo} {marca}")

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
            if precio < t["min_precio"]:
                continue

            total_casa = precio + t["extra_envio"]
            if total_casa > t["tope"]:
                continue

            url_item = it.get("url") or f"https://www.vinted.es/items/{item_id}"
            if url_item.startswith("/"):
                url_item = "https://www.vinted.es" + url_item

            user_obj = it.get("user") or {}
            vendedor = user_obj.get("login", "vendedor")

            marcar_visto(con, item_id, titulo, precio)
            cuerpo = (
                f"Categoría: {t['cat']}\n"
                f"Precio Vinted: {precio:.0f}€ -> En casa aprox: {total_casa:.0f}€\n"
                f"Vendedor: @{vendedor}\n"
                f"{url_item}"
            )
            enviar_ntfy(
                TOPIC_CHATS,
                f"[Vinted] {total_casa:.0f}€: {titulo[:42]}",
                cuerpo,
                url=url_item,
                prioridad="high",
                tags="shopping_bags,euro"
            )
            enviados += 1
            print(f"[VINTED] {t['cat']}: {titulo} -> {precio}€ (~{total_casa}€ en casa)")

        time.sleep(random.uniform(1.5, 2.8))

    resumen = f"Vinted ({args.modo}): {revisados} revisados | {enviados} chollos enviados."
    print(resumen)
    enviar_ntfy(TOPIC_ORDENES, "Resumen Vinted", resumen, prioridad="low")
    con.close()

if __name__ == "__main__":
    main()
