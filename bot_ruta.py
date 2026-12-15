import sys
import json
import math
import sqlite3
import requests

NTFY_TOPIC = "chollos_varios_malaga_rafaparrra"
DB_FILE = "historial_ruta.db"

HEADERS_WALLAPOP = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)",
    "Accept": "application/json, text/plain, */*",
    "X-DeviceOS": "0"
}

def geocodificar_zona(zona):
    url = "https://nominatim.openstreetmap.org/search"
    params = {"q": f"{zona}, España", "format": "json", "limit": 1}
    headers = {"User-Agent": "RadarWallapopMalaga/1.0"}
    r = requests.get(url, params=params, headers=headers, timeout=10).json()
    if not r:
        raise ValueError(f"No se pudo encontrar la ubicación: {zona}")
    return float(r[0]["lat"]), float(r[0]["lon"]), r[0].get("display_name", zona)

def haversine(lat1, lon1, lat2, lon2):
    R = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2 * R * math.asin(math.sqrt(a))

def init_db():
    con = sqlite3.connect(DB_FILE)
    con.execute("CREATE TABLE IF NOT EXISTS vistos (id TEXT PRIMARY KEY, zona TEXT, titulo TEXT, precio REAL)")
    con.commit()
    return con

def buscar_wallapop(keyword, lat, lon, max_price=None):
    url = "https://api.wallapop.com/api/v3/search"
    params = {
        "keywords": keyword,
        "latitude": lat,
        "longitude": lon,
        "order_by": "newest",
        "source": "search_box"
    }
    if max_price and max_price > 0:
        params["max_sale_price"] = int(max_price)
    r = requests.get(url, params=params, headers=HEADERS_WALLAPOP, timeout=12)
    r.raise_for_status()
    data = r.json()
    return data.get("data", {}).get("section", {}).get("payload", {}).get("items", [])

def enviar_ntfy(titulo, mensaje, url_anuncio):
    try:
        requests.post(
            f"https://ntfy.sh/{NTFY_TOPIC}",
            data=mensaje.encode("utf-8"),
            headers={
                "Title": titulo.encode("latin-1", "ignore").decode("latin-1"),
                "Click": url_anuncio,
                "Tags": "car,moneybag"
            },
            timeout=8
        )
    except Exception:
        pass

def escanear_ruta(zona, radio_km=12.0, max_precio=0, keywords_str="", modo="todo", notificar=True):
    lat_base, lon_base, nombre_completo = geocodificar_zona(zona)
    con = init_db()

    if modo == "iphones":
        keywords = ["iphone 12", "iphone 13", "iphone 14", "iphone 15", "iphone 16", "iphone 17", "iphone pro"]
    elif keywords_str.strip():
        keywords = [k.strip() for k in keywords_str.split(",") if k.strip()]
    else:
        keywords = ["iphone 14", "iphone 15", "iphone 16", "mando ps5", "dualsense", "airpods", "nintendo switch", "apple watch"]

    blacklist = [
        "funda", "cristal", "protector", "caja vacia", "caja vacía", "solo caja",
        "carcasa", "cable", "cargador", "no hago envios", "no hago envíos",
        "placa base", "icloud", "bloqueado", "piezas"
    ]

    encontrados = []
    vistos_sesion = set()

    for kw in keywords:
        try:
            items = buscar_wallapop(kw, lat_base, lon_base, max_precio if max_precio > 0 else None)
        except Exception as e:
            print(f"[!] Error buscando '{kw}': {e}")
            continue

        for it in items:
            ad_id = str(it.get("id") or "")
            if not ad_id or ad_id in vistos_sesion:
                continue
            vistos_sesion.add(ad_id)

            titulo = it.get("title") or ""
            desc = it.get("description") or ""
            texto = f"{titulo} {desc}".lower()

            if modo == "iphones" and "iphone" not in texto:
                continue

            if any(b in texto for b in blacklist):
                continue

            precio_obj = it.get("price") or {}
            precio = float(precio_obj.get("amount", 0)) if isinstance(precio_obj, dict) else float(precio_obj or 0)
            if max_precio > 0 and precio > max_precio:
                continue
            if precio <= 25 if modo == "iphones" else precio <= 5:
                continue

            loc = it.get("location") or {}
            lat_it = loc.get("latitude")
            lon_it = loc.get("longitude")
            if lat_it is None or lon_it is None:
                continue

            dist = haversine(lat_base, lon_base, float(lat_it), float(lon_it))
            if dist > radio_km:
                continue

            slug = it.get("web_slug") or ad_id
            link = f"https://es.wallapop.com/item/{slug}"
            ciudad = loc.get("city") or zona

            es_nuevo = not con.execute("SELECT 1 FROM vistos WHERE id=?", (ad_id,)).fetchone()
            if es_nuevo:
                con.execute("INSERT OR IGNORE INTO vistos (id, zona, titulo, precio) VALUES (?, ?, ?, ?)", (ad_id, zona, titulo, precio))
                con.commit()
                if notificar:
                    enviar_ntfy(
                        f"📍 {zona.upper()}: {titulo} ({int(precio)}€)",
                        f"A {dist:.1f} km ({ciudad}) | Buscado por: {kw}",
                        link
                    )

            encontrados.append({
                "id": ad_id,
                "titulo": titulo,
                "precio": int(precio),
                "dist": round(dist, 1),
                "ciudad": ciudad,
                "link": link,
                "nuevo": es_nuevo
            })

    encontrados.sort(key=lambda x: (x["dist"], x["precio"]))
    return {
        "zona_resuelta": nombre_completo,
        "lat": lat_base,
        "lon": lon_base,
        "total": len(encontrados),
        "items": encontrados
    }

if __name__ == "__main__":
    z = sys.argv[1] if len(sys.argv) > 1 else "Marbella"
    r = float(sys.argv[2]) if len(sys.argv) > 2 else 12.0
    p = float(sys.argv[3]) if len(sys.argv) > 3 else 0
    m = sys.argv[4] if len(sys.argv) > 4 else "todo"
    k = sys.argv[5] if len(sys.argv) > 5 else ""
    res = escanear_ruta(z, r, p, k, modo=m, notificar=True)
    print(json.dumps(res, ensure_ascii=False, indent=2))
