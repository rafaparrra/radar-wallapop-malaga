import argparse
import json
import os
import random
import re
import sqlite3
import time
import unicodedata
import requests
from precios_excel import TABLA_IPHONE, TABLA_IPAD, calcular_tope_compra

TOPIC_IPHONE_VINTED = "iphone_vinted_rafaparrra"
TOPIC_IPAD_VINTED = "ipad_vinted_rafaparrra"
TOPIC_MANDO_VINTED = "mando_vinted_rafaparrra"
TOPIC_VARIOS = "otros_vinted_rafaparrra"
TOPIC_LOGS = "radar_logs_rafaparrra"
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
    con.execute("""
        CREATE TABLE IF NOT EXISTS vistos (
            id TEXT PRIMARY KEY,
            titulo TEXT,
            precio REAL,
            total_casa REAL,
            fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cols = [row[1] for row in con.execute("PRAGMA table_info(vistos)").fetchall()]
    if "total_casa" not in cols:
        con.execute("ALTER TABLE vistos ADD COLUMN total_casa REAL DEFAULT 0")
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
    params = {"search_text": query, "currency": "EUR", "order": "newest_first"}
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

def evaluar_apple_vinted(it, tabla, cfg, con, vistos_sesion, topic, etiqueta, envio_aprox=12.0, regex_gb=r"(?<!\d)(128|256|512)\s*(?:gb|go|g\b)?", tags="iphone,moneybag"):
    ad_id = str(it.get("id") or "")
    if not ad_id or ad_id in vistos_sesion:
        return False, False
    vistos_sesion.add(ad_id)

    if ya_visto(con, ad_id):
        return True, False

    titulo = it.get("title") or ""
    texto = normalizar(titulo)

    bl = [normalizar(w) for w in cfg.get("blacklist", [])] + [
        "funda", "coque", "hoesje", "cover", "custodia", "etui",
        "cristal", "protector", "verre", "glass", "screenprotector",
        "caja vacia", "solo caja", "boite vide", "empty box", "doos",
        "carcasa", "cable", "cargador", "chargeur", "oplader",
        "icloud", "bloqueado", "bloque", "placa", "piezas", "pour pieces",
        "replica", "clon", "apple pencil", "teclado", "clavier", "keyboard"
    ]
    # OJO: No bloqueamos "pantalla rota" / "trasera rota" porque se descuentan con el Excel
    bl = [w for w in bl if w not in ("roto", "rota", "pantalla rota", "cristal roto", "tapa trasera rota")]
    if any(b and b in texto for b in bl):
        return True, False

    nombres_modelos = sorted({x["modelo"] for x in tabla}, key=len, reverse=True)
    modelo = next((m for m in nombres_modelos if normalizar(m) in texto), None)
    if not modelo:
        return True, False

    filas = [x for x in tabla if x["modelo"] == modelo]
    match_gb = re.search(regex_gb, texto)
    inferido = not match_gb
    gb = int(match_gb.group(1)) if match_gb else min(x["capacidad_gb"] for x in filas)
    fila = next((x for x in filas if x["capacidad_gb"] == gb), None)
    if not fila:
        return True, False

    precio = extraer_precio_numero(it.get("price"))
    if precio <= 0 or precio < 0.45 * fila["precio_venta"]:
        return True, False

    coste_real = precio + envio_aprox
    presupuesto_max = float(cfg.get("presupuesto_max", 350.0))
    margen_min = float(cfg.get("margen_min", 30.0))

    tope_final, venta_ajustada, defectos = calcular_tope_compra(fila, texto, margen_min)

    if presupuesto_max > 0 and coste_real > presupuesto_max:
        return True, False
    if coste_real > tope_final:
        return True, False

    beneficio = venta_ajustada - coste_real
    url_item = it.get("url") or f"https://www.vinted.es/items/{ad_id}"
    nota_gb = " [GB base]" if inferido else ""
    nota_def = f"\nDesperfectos: {', '.join(defectos)}" if defectos else ""

    mensaje = (
        f"[{etiqueta}] {modelo} {gb} GB{nota_gb}\n"
        f"Precio anuncio: {precio:.0f} € -> En casa: {coste_real:.0f} € (+{envio_aprox:.0f}€ envío)\n"
        f"Venta ajustada: {venta_ajustada:.0f} € (Tope compra: {tope_final:.0f} €)\n"
        f"BENEFICIO LIMPIO: +{beneficio:.0f} €{nota_def}\n"
        f"{url_item}"
    )
    if enviar_ntfy(topic, f"[{etiqueta}] {modelo} (+{beneficio:.0f} EUR)", mensaje, url=url_item, tags=tags):
        marcar_visto(con, ad_id, titulo, precio, coste_real)
        print(f"[{etiqueta}] {modelo} {gb}GB -> {coste_real:.0f}€ | +{beneficio:.0f}€")
        return True, True
    return True, False

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--modo", default="todo")
    args = parser.parse_args()

    cfg_ip = leer_json("config.json", {"presupuesto_max": 300.0, "margen_min": 30.0, "blacklist": []})
    cfg_pd = leer_json("config_ipad.json", {"presupuesto_max": 350.0, "margen_min": 30.0, "blacklist": []})
    cfg_md = leer_json("config_mandos.json", {"presupuesto_max": 30, "solo_drift": True, "blacklist": []})
    cfg_cu = leer_json("config_custom.json", {"blacklist_global": [], "busquedas": []})

    con = init_db()
    sesion = crear_sesion_vinted()

    revisados = 0
    enviados = 0
    vistos_sesion = set()

    # 1. IPHONES VINTED (con Excel + descuentos)
    if args.modo in ("iphones", "todo"):
        presu = float(cfg_ip.get("presupuesto_max", 300.0))
        margen = float(cfg_ip.get("margen_min", 30.0))
        modelos_posibles = {
            x["modelo"] for x in TABLA_IPHONE
            if (x["precio_venta"] - margen) <= presu or x["precio_venta"] <= presu + 150
        }
        busquedas_ip = sorted({m.split()[0] + " " + m.split()[1] for m in modelos_posibles if len(m.split()) >= 2}, reverse=True)
        for q in busquedas_ip:
            for it in buscar_vinted(sesion, q, max_precio=int(presu) if presu > 0 else 0):
                rev, env = evaluar_apple_vinted(it, TABLA_IPHONE, cfg_ip, con, vistos_sesion, TOPIC_IPHONE_VINTED, "Vinted iPhone")
                if rev: revisados += 1
                if env: enviados += 1
            time.sleep(random.uniform(1.5, 2.6))

    # 2. IPADS VINTED (con Excel)
    if args.modo in ("ipads", "todo"):
        presu_pd = float(cfg_pd.get("presupuesto_max", 350.0))
        for q in ["ipad air 5", "ipad 10"]:
            for it in buscar_vinted(sesion, q, max_precio=int(presu_pd) if presu_pd > 0 else 0):
                rev, env = evaluar_apple_vinted(
                    it, TABLA_IPAD, cfg_pd, con, vistos_sesion,
                    TOPIC_IPAD_VINTED, "Vinted iPad",
                    envio_aprox=10.0, regex_gb=r"(?<!\d)(64|128|256)\s*(?:gb|go|g\b)?", tags="tablet,moneybag"
                )
                if rev: revisados += 1
                if env: enviados += 1
            time.sleep(random.uniform(1.5, 2.6))

    # 3. MANDOS PS5 & OTROS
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
        palabras_fallo = [
            "drift", "deriva", "stick", "joystick", "analogico", "r3", "l3", "se mueve",
            "hs", "hors service", "defectueux", "defectueuse", "panne", "en panne",
            "abime", "casse", "pour pieces", "para piezas", "averiado", "fallo",
            "non funzionante", "guasto", "difettoso", "kapot", "defect"
        ]
        for q in ["dualsense drift", "dualsense hs", "manette ps5 hs", "manette ps5 drift", "mando ps5 drift"]:
            tareas_varios.append({
                "cat": "Mando PS5 Vinted",
                "topic": TOPIC_MANDO_VINTED,
                "tags": "video_game,wrench",
                "query": q,
                "tope": tope_md,
                "extra_envio": 6.0,
                "min_precio": 8.0,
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
        for it in buscar_vinted(sesion, q, max_precio=t["tope"]):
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
            if t.get("exigir_drift") and not any(pd in texto for pd in t.get("palabras_drift", [])):
                continue
            reqs = t.get("req", [])
            if reqs:
                if t.get("req_any"):
                    if not any(r in texto for r in reqs): continue
                else:
                    if not all(r in texto for r in reqs): continue
            precio = extraer_precio_numero(it.get("price"))
            if precio <= 0 or precio < t["min_precio"]:
                continue
            total_casa = precio + t["extra_envio"]
            if total_casa > t["tope"]:
                continue
            url_item = it.get("url") or f"https://www.vinted.es/items/{item_id}"
            txt_precio = f"{precio:.0f}€ -> En casa aprox: {total_casa:.0f}€ (tope {t['tope']:.0f}€)"
            marcar_visto(con, item_id, titulo, precio, total_casa)
            enviar_ntfy(t["topic"], f"[Vinted] {total_casa:.0f}€: {titulo[:42]}", f"{t['cat']}\n{txt_precio}\n{url_item}", url=url_item, tags=t["tags"])
            enviados += 1
            print(f"[VINTED] {t['cat']}: {titulo} -> {txt_precio}")
        time.sleep(random.uniform(1.5, 2.6))

    resumen = f"Vinted ({args.modo}): {revisados} revisados | {enviados} chollos enviados."
    print(resumen)
    enviar_ntfy(TOPIC_LOGS, "Resumen Vinted", resumen, prioridad="low", tags="white_check_mark")
    con.close()

if __name__ == "__main__":
    main()
