import json
import math
import os
import random
import re
import sqlite3
import time
import unicodedata
import requests
from precios_excel import TABLA_IPHONE, TABLA_IPAD, calcular_tope_compra

DB_FILE = "historial_ruta.db"
NTFY_TOPIC = "ruta_wallapop_rafaparrra"
NTFY_LOGS = "radar_logs_rafaparrra"

HEADERS_API = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "es-ES,es;q=0.9",
    "X-DeviceOS": "0",
    "Origin": "https://es.wallapop.com",
    "Referer": "https://es.wallapop.com/",
}

def limpiar(texto):
    t = unicodedata.normalize("NFD", str(texto or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")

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
    con.execute("CREATE TABLE IF NOT EXISTS vistos (id TEXT PRIMARY KEY)")
    con.commit()
    return con

def distancia_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(float(lat1)), math.radians(float(lat2))
    dp = math.radians(float(lat2) - float(lat1))
    dl = math.radians(float(lon2) - float(lon1))
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))

def geocodificar_zona(zona):
    url = "https://nominatim.openstreetmap.org/search"
    params = {"q": f"{zona}, España", "format": "json", "limit": 1}
    headers = {"User-Agent": "RadarWallapopMalaga/1.0"}
    r = requests.get(url, params=params, headers=headers, timeout=12)
    r.raise_for_status()
    data = r.json()
    if not data:
        return None, None, None
    lat = float(data[0]["lat"])
    lon = float(data[0]["lon"])
    nombre = data[0].get("display_name", zona).split(",")[0]
    return lat, lon, nombre

def enviar_ntfy(topic, titulo, mensaje, url=None, prioridad="high", tags="round_pushpin,moneybag"):
    try:
        headers = {"Title": titulo.encode("utf-8"), "Priority": prioridad, "Tags": tags}
        if url:
            headers["Click"] = url
        r = requests.post(f"https://ntfy.sh/{topic}", data=mensaje.encode("utf-8"), headers=headers, timeout=10)
        return r.status_code == 200
    except Exception as e:
        print(f"[Error ntfy ruta] {e}")
        return False

def buscar_wallapop_zona(query, lat, lon, max_precio=0, order_by="newest"):
    time.sleep(random.uniform(1.0, 1.8))
    params = {
        "keywords": query,
        "latitude": lat,
        "longitude": lon,
        "order_by": order_by,
        "source": "search_box",
    }
    if max_precio and max_precio > 0:
        params["max_sale_price"] = int(max_precio)

    r = requests.get("https://api.wallapop.com/api/v3/search", params=params, headers=HEADERS_API, timeout=20)
    r.raise_for_status()
    data = r.json()
    return data.get("data", {}).get("section", {}).get("payload", {}).get("items", [])

def escanear_ruta(zona="Marbella", radio_km=12.0, max_precio=0.0, keywords_str="", modo="iphones", notificar=True):
    lat_centro, lon_centro, zona_resuelta = geocodificar_zona(zona)
    if lat_centro is None:
        return {"error": f"No se pudo ubicar la zona '{zona}'."}

    cfg_ip = leer_json("config.json", {"margen_min": 30.0, "blacklist": []})
    cfg_pd = leer_json("config_ipad.json", {"margen_min": 30.0, "blacklist": []})

    margen_ip = float(cfg_ip.get("margen_min", 30.0))
    margen_pd = float(cfg_pd.get("margen_min", 30.0))

    bl_ip = [limpiar(w) for w in cfg_ip.get("blacklist", [])] + [
        "icloud", "bloqueado", "para piezas", "despiece", "no enciende",
        "funda ", "carcasa ", "caja vacia", "solo caja", "protector ", "replica", "clon"
    ]
    # No bloqueamos pantalla/trasera rota para que se descuenten con precios_excel.py
    bl_ip = [w for w in bl_ip if w not in ("roto", "rota", "pantalla rota", "cristal roto", "tapa trasera rota")]

    bl_pd = [limpiar(w) for w in cfg_pd.get("blacklist", [])] + [
        "icloud", "bloqueado", "para piezas", "despiece", "no enciende",
        "funda", "carcasa", "caja vacia", "solo caja", "protector", "apple pencil", "teclado"
    ]

    con = init_db()
    resultados = []
    vistos_sesion = set()

    # Definir búsquedas según el modo
    if modo == "iphones":
        if max_precio > 0:
            modelos_posibles = {
                x["modelo"] for x in TABLA_IPHONE
                if (x["precio_venta"] - margen_ip) <= max_precio or x["precio_venta"] <= max_precio + 200
            }
            queries = sorted({m.split()[0] + " " + m.split()[1] for m in modelos_posibles if len(m.split()) >= 2}, reverse=True)
        else:
            queries = ["iPhone 17", "iPhone 16", "iPhone 15", "iPhone 14", "iPhone 13"]
    elif modo == "ipads":
        queries = ["ipad air 5", "ipad 10"]
    else:
        queries = [q.strip() for q in (keywords_str or "").split(",") if q.strip()]
        if not queries:
            queries = ["iPhone 16", "iPhone 15", "iPhone 14", "iPhone 13"]

    enviados_ntfy = 0

    for q in queries:
        try:
            items = buscar_wallapop_zona(q, lat_centro, lon_centro, max_precio=max_precio, order_by="newest")
        except Exception as e:
            print(f"[Error ruta {q}] {e}")
            continue

        for item in items:
            ad_id = str(item.get("id") or item.get("web_slug") or "")
            if not ad_id or ad_id in vistos_sesion:
                continue
            vistos_sesion.add(ad_id)

            loc = item.get("location") or {}
            lat, lon = loc.get("latitude"), loc.get("longitude")
            if lat is None or lon is None:
                continue

            try:
                dist = distancia_km(lat_centro, lon_centro, lat, lon)
            except Exception:
                continue

            if dist > radio_km:
                continue

            titulo = item.get("title") or ""
            desc = item.get("description") or ""
            texto = limpiar(f"{titulo} {desc}")
            ciudad = loc.get("city") or zona_resuelta

            p_raw = item.get("price")
            if isinstance(p_raw, dict):
                p_raw = p_raw.get("amount")
            try:
                precio = float(str(p_raw).replace(",", "."))
            except Exception:
                continue

            if max_precio > 0 and precio > max_precio:
                continue

            slug = item.get("web_slug") or ad_id
            link = f"https://es.wallapop.com/item/{slug}"
            es_nuevo = con.execute("SELECT 1 FROM vistos WHERE id=?", (ad_id,)).fetchone() is None

            beneficio = None
            venta_ajustada = None
            tope_final = None
            defectos = []
            etiqueta_modelo = titulo

            # Si es modo iPhones o iPads, exigir que deje beneficio real según tu Excel
            if modo == "iphones":
                if any(b and b in texto for b in bl_ip):
                    continue
                nombres = sorted({x["modelo"] for x in TABLA_IPHONE}, key=len, reverse=True)
                modelo = next((m for m in nombres if limpiar(m) in texto), None)
                if not modelo:
                    continue
                filas = [x for x in TABLA_IPHONE if x["modelo"] == modelo]
                m_gb = re.search(r"(?<!\d)(128|256|512)\s*(?:gb|g\b)", texto)
                gb = int(m_gb.group(1)) if m_gb else min(x["capacidad_gb"] for x in filas)
                fila = next((x for x in filas if x["capacidad_gb"] == gb), None)
                if not fila or precio < 0.45 * fila["precio_venta"]:
                    continue

                tope_final, venta_ajustada, defectos = calcular_tope_compra(fila, texto, margen_ip)
                if precio > tope_final:
                    continue
                beneficio = venta_ajustada - precio
                etiqueta_modelo = f"{modelo} {gb} GB" + ("" if m_gb else " [GB base]")

            elif modo == "ipads":
                if any(b and b in texto for b in bl_pd):
                    continue
                nombres = sorted({x["modelo"] for x in TABLA_IPAD}, key=len, reverse=True)
                modelo = next((m for m in nombres if limpiar(m) in texto), None)
                if not modelo:
                    continue
                filas = [x for x in TABLA_IPAD if x["modelo"] == modelo]
                m_gb = re.search(r"(?<!\d)(64|128|256)\s*(?:gb|g\b)", texto)
                gb = int(m_gb.group(1)) if m_gb else min(x["capacidad_gb"] for x in filas)
                fila = next((x for x in filas if x["capacidad_gb"] == gb), None)
                if not fila or precio < 0.45 * fila["precio_venta"]:
                    continue

                tope_final, venta_ajustada, defectos = calcular_tope_compra(fila, texto, margen_pd)
                if precio > tope_final:
                    continue
                beneficio = venta_ajustada - precio
                etiqueta_modelo = f"{modelo} {gb} GB" + ("" if m_gb else " [GB base]")

            if es_nuevo:
                con.execute("INSERT OR IGNORE INTO vistos (id) VALUES (?)", (ad_id,))
                con.commit()

            resultados.append({
                "id": ad_id,
                "titulo": etiqueta_modelo if beneficio is not None else titulo,
                "precio": int(round(precio)),
                "beneficio": int(round(beneficio)) if beneficio is not None else None,
                "ciudad": ciudad,
                "dist": round(dist, 1),
                "link": link,
                "nuevo": es_nuevo
            })

            # Enviar a ntfy si es nuevo (o si se pide notificar)
            if notificar and es_nuevo:
                if beneficio is not None:
                    nota_def = f"\nDesperfectos: {', '.join(defectos)}" if defectos else ""
                    titulo_push = f"[Ruta {dist:.1f} km] {etiqueta_modelo} (+{beneficio:.0f} EUR)"
                    cuerpo = (
                        f"En mano: {precio:.0f} € (Tope: {tope_final:.0f} €)\n"
                        f"Venta ajustada: {venta_ajustada:.0f} €\n"
                        f"BENEFICIO LIMPIO: +{beneficio:.0f} €{nota_def}\n"
                        f"Zona: {ciudad} ({dist:.1f} km de {zona_resuelta})\n"
                        f"{link}"
                    )
                else:
                    titulo_push = f"[Ruta {dist:.1f} km] {precio:.0f}€: {titulo[:36]}"
                    cuerpo = (
                        f"{titulo}\n"
                        f"Precio: {precio:.0f} €\n"
                        f"Zona: {ciudad} ({dist:.1f} km de {zona_resuelta})\n"
                        f"{link}"
                    )
                if enviar_ntfy(NTFY_TOPIC, titulo_push, cuerpo, url=link):
                    enviados_ntfy += 1

    con.close()

    # Ordenar primero por mayor beneficio (si lo hay) y si no por cercanía
    if modo in ("iphones", "ipads"):
        resultados.sort(key=lambda x: (-(x["beneficio"] or 0), x["dist"]))
    else:
        resultados.sort(key=lambda x: x["dist"])

    resumen = f"Ruta {zona_resuelta} ({modo}): {len(resultados)} chollos | {enviados_ntfy} enviados a ntfy."
    if notificar:
        enviar_ntfy(NTFY_LOGS, "Resumen Ruta", resumen, prioridad="low", tags="white_check_mark")

    return {
        "zona_resuelta": zona_resuelta,
        "total": len(resultados),
        "enviados_ntfy": enviados_ntfy,
        "items": resultados
    }
