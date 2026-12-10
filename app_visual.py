import json
import os
import sqlite3
import subprocess
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

PORT = 8765
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE_DIR)

ESTADO_EJECUCION = {
    "corriendo": False,
    "mensaje": "Listo para escanear",
    "ultimo_log": ""
}

HTML_APP = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<title>Radar Wallapop Málaga</title>
<style>
  :root {
    --bg: #0d1117;
    --card: #161b22;
    --border: #30363d;
    --text: #e6edf3;
    --muted: #8b949e;
    --accent: #13c1ac;
    --accent-dark: #0e9686;
    --danger: #f85149;
  }
  * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif; }
  body { margin: 0; background: var(--bg); color: var(--text); padding: 16px 16px 90px; }
  h1 { font-size: 20px; margin: 4px 0 14px; display: flex; align-items: center; justify-content: space-between; }
  .badge { font-size: 12px; padding: 4px 10px; border-radius: 20px; background: #1f2937; color: var(--accent); border: 1px solid var(--border); }
  .tabs { display: flex; gap: 8px; margin-bottom: 16px; background: var(--card); padding: 5px; border-radius: 12px; border: 1px solid var(--border); }
  .tab { flex: 1; text-align: center; padding: 9px; border-radius: 9px; font-size: 13px; font-weight: 600; color: var(--muted); cursor: pointer; }
  .tab.active { background: var(--accent); color: #052e29; }
  .section { display: none; }
  .section.active { display: block; }
  .card { background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 14px; margin-bottom: 12px; }
  .card h2 { font-size: 15px; margin: 0 0 10px; color: var(--text); }
  .grid-btns { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  .btn { width: 100%; border: none; border-radius: 11px; padding: 13px 14px; font-size: 14px; font-weight: 700; cursor: pointer; transition: 0.15s; }
  .btn-primary { background: var(--accent); color: #042925; }
  .btn-primary:active { background: var(--accent-dark); transform: scale(0.98); }
  .btn-sec { background: #21262d; color: var(--text); border: 1px solid var(--border); }
  .btn-full { grid-column: span 2; }
  .btn:disabled { opacity: 0.5; }
  .status-box { margin-top: 12px; padding: 10px 12px; border-radius: 10px; background: #0b131e; border: 1px solid #1f3a52; font-size: 13px; color: #79c0ff; }
  .row { display: flex; gap: 10px; align-items: center; margin-bottom: 10px; }
  .row label { flex: 1; font-size: 14px; color: var(--muted); }
  input[type="number"], input[type="text"] {
    background: #0d1117; border: 1px solid var(--border); color: var(--text);
    padding: 9px 11px; border-radius: 9px; font-size: 14px; width: 110px;
  }
  input[type="text"] { width: 100%; }
  .tags { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
  .tag { background: #21262d; border: 1px solid var(--border); padding: 5px 9px; border-radius: 8px; font-size: 12px; display: inline-flex; align-items: center; gap: 6px; }
  .tag span { color: var(--danger); font-weight: bold; cursor: pointer; }
  .log-box { font-family: ui-monospace, Menlo, monospace; font-size: 11px; background: #090c10; padding: 10px; border-radius: 9px; border: 1px solid var(--border); max-height: 220px; overflow-y: auto; white-space: pre-wrap; color: #a5d6ff; }
  .switch { position: relative; display: inline-block; width: 46px; height: 26px; }
  .switch input { opacity: 0; width: 0; height: 0; }
  .slider { position: absolute; cursor: pointer; inset: 0; background-color: #30363d; border-radius: 26px; transition: .2s; }
  .slider:before { position: absolute; content: ""; height: 20px; width: 20px; left: 3px; bottom: 3px; background-color: white; border-radius: 50%; transition: .2s; }
  input:checked + .slider { background-color: var(--accent); }
  input:checked + .slider:before { transform: translateX(20px); }
</style>
</head>
<body>

<h1>
  <span>Radar Wallapop</span>
  <span class="badge">Málaga · Datos Móviles</span>
</h1>

<div class="tabs">
  <div class="tab active" onclick="verTab('radar', this)">Escanear</div>
  <div class="tab" onclick="verTab('mandos', this)">Mandos PS5</div>
  <div class="tab" onclick="verTab('iphones', this)">iPhones</div>
</div>

<!-- TAB 1: RADAR -->
<div id="tab-radar" class="section active">
  <div class="card">
    <h2>Lanzar búsqueda en vivo</h2>
    <div class="grid-btns">
      <button class="btn btn-primary btn-full" id="btn-ambos" onclick="lanzar('ambos')">Escanear Todo (iPhones + Mandos)</button>
      <button class="btn btn-sec" id="btn-iphones" onclick="lanzar('iphones')">Solo iPhones</button>
      <button class="btn btn-sec" id="btn-mandos" onclick="lanzar('mandos')">Solo Mandos PS5</button>
    </div>
    <div class="status-box" id="estado-txt">Cargando estado...</div>
  </div>

  <div class="card">
    <h2>Registro de la última pasada</h2>
    <div class="log-box" id="log-txt">Sin ejecuciones recientes.</div>
  </div>

  <div class="card">
    <h2>Mantenimiento y sincronización</h2>
    <div class="grid-btns">
      <button class="btn btn-sec" onclick="limpiarVistos('iphones')">Limpiar vistos iPhones</button>
      <button class="btn btn-sec" onclick="limpiarVistos('mandos')">Limpiar vistos Mandos</button>
      <button class="btn btn-sec btn-full" onclick="actualizarRepo()">Actualizar bots desde GitHub</button>
    </div>
  </div>
</div>

<!-- TAB 2: MANDOS PS5 -->
<div id="tab-mandos" class="section">
  <div class="card">
    <h2>Filtros Mandos PS5 (DualSense)</h2>
    <div class="row">
      <label>Tope máximo puesto en casa (€)</label>
      <input type="number" id="m-presupuesto" step="1">
    </div>
    <div class="row">
      <label>Exigir fallo de drift / joystick</label>
      <label class="switch">
        <input type="checkbox" id="m-drift">
        <span class="slider"></span>
      </label>
    </div>
    <button class="btn btn-primary" onclick="guardarMandos()">Guardar cambios Mandos</button>
  </div>

  <div class="card">
    <h2>Lista negra Mandos</h2>
    <div class="row">
      <input type="text" id="m-nueva-bl" placeholder="Ej: gatillo, bateria...">
      <button class="btn btn-sec" style="width:auto;" onclick="addTag('mandos')">Añadir</button>
    </div>
    <div class="tags" id="m-tags"></div>
  </div>
</div>

<!-- TAB 3: IPHONES -->
<div id="tab-iphones" class="section">
  <div class="card">
    <h2>Filtros iPhones Málaga</h2>
    <div class="row">
      <label>Presupuesto máximo en casa (€)</label>
      <input type="number" id="i-presupuesto" step="10">
    </div>
    <div class="row">
      <label>Beneficio limpio mínimo (€)</label>
      <input type="number" id="i-margen" step="5">
    </div>
    <button class="btn btn-primary" onclick="guardarIphones()">Guardar cambios iPhones</button>
  </div>

  <div class="card">
    <h2>Lista negra iPhones</h2>
    <div class="row">
      <input type="text" id="i-nueva-bl" placeholder="Ej: sustitucion, icloud...">
      <button class="btn btn-sec" style="width:auto;" onclick="addTag('iphones')">Añadir</button>
    </div>
    <div class="tags" id="i-tags"></div>
  </div>
</div>

<script>
let cfgIphones = {};
let cfgMandos = {};

function verTab(id, el) {
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  document.querySelectorAll('.section').forEach(s => s.classList.remove('active'));
  el.classList.add('active');
  document.getElementById('tab-' + id).classList.add('active');
}

async function cargarDatos() {
  const r = await fetch('/api/datos');
  const d = await r.json();
  cfgIphones = d.iphones;
  cfgMandos = d.mandos;

  document.getElementById('m-presupuesto').value = cfgMandos.presupuesto_max || 30;
  document.getElementById('m-drift').checked = cfgMandos.solo_drift !== false;
  renderTags('m-tags', cfgMandos.blacklist || [], 'mandos');

  document.getElementById('i-presupuesto').value = cfgIphones.presupuesto_max || 300;
  document.getElementById('i-margen').value = cfgIphones.margen_min || 30;
  renderTags('i-tags', cfgIphones.blacklist || [], 'iphones');

  actualizarEstado(d.estado);
}

function renderTags(containerId, lista, tipo) {
  const cont = document.getElementById(containerId);
  cont.innerHTML = '';
  lista.forEach(w => {
    const div = document.createElement('div');
    div.className = 'tag';
    div.innerHTML = `${w} <span onclick="delTag('${tipo}', '${w.replace(/'/g, "\\'")}')">×</span>`;
    cont.appendChild(div);
  });
}

async function addTag(tipo) {
  const inp = document.getElementById(tipo === 'mandos' ? 'm-nueva-bl' : 'i-nueva-bl');
  const val = inp.value.trim().toLowerCase();
  if (!val) return;
  const cfg = tipo === 'mandos' ? cfgMandos : cfgIphones;
  if (!cfg.blacklist.includes(val)) cfg.blacklist.push(val);
  inp.value = '';
  await guardarCfg(tipo, cfg);
  cargarDatos();
}

async function delTag(tipo, palabra) {
  const cfg = tipo === 'mandos' ? cfgMandos : cfgIphones;
  cfg.blacklist = cfg.blacklist.filter(x => x !== palabra);
  await guardarCfg(tipo, cfg);
  cargarDatos();
}

async function guardarMandos() {
  cfgMandos.presupuesto_max = parseFloat(document.getElementById('m-presupuesto').value) || 30;
  cfgMandos.solo_drift = document.getElementById('m-drift').checked;
  await guardarCfg('mandos', cfgMandos);
  alert('Configuración de Mandos guardada');
}

async function guardarIphones() {
  cfgIphones.presupuesto_max = parseFloat(document.getElementById('i-presupuesto').value) || 300;
  cfgIphones.margen_min = parseFloat(document.getElementById('i-margen').value) || 30;
  await guardarCfg('iphones', cfgIphones);
  alert('Configuración de iPhones guardada');
}

async function guardarCfg(tipo, cfg) {
  await fetch('/api/guardar?tipo=' + tipo, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(cfg)
  });
}

async function lanzar(objetivo) {
  await fetch('/api/lanzar?objetivo=' + objetivo);
  pollEstado();
}

async function limpiarVistos(tipo) {
  await fetch('/api/limpiar?tipo=' + tipo);
  alert('Historial vaciado');
}

async function actualizarRepo() {
  await fetch('/api/actualizar');
  alert('Bots actualizados desde GitHub');
}

function actualizarEstado(est) {
  document.getElementById('estado-txt').innerText = est.mensaje;
  document.getElementById('log-txt').innerText = est.ultimo_log || 'Sin ejecuciones recientes.';
  ['btn-ambos', 'btn-iphones', 'btn-mandos'].forEach(id => {
    document.getElementById(id).disabled = est.corriendo;
  });
}

async function pollEstado() {
  const r = await fetch('/api/estado');
  const est = await r.json();
  actualizarEstado(est);
  if (est.corriendo) setTimeout(pollEstado, 2000);
}

cargarDatos();
setInterval(pollEstado, 4000);
</script>
</body>
</html>
"""

def leer_json(ruta, default):
    if os.path.exists(ruta):
        try:
            with open(ruta, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return default

def escribir_json(ruta, data):
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def ejecutar_scripts(objetivo):
    ESTADO_EJECUCION["corriendo"] = True
    ESTADO_EJECUCION["mensaje"] = f"Escaneando ({objetivo}) con tus datos móviles..."
    ESTADO_EJECUCION["ultimo_log"] = ""
    comandos = []
    if objetivo in ("iphones", "ambos"):
        comandos.append(["python3", "bot_action.py", "--modo", "barrer"])
    if objetivo in ("mandos", "ambos"):
        comandos.append(["python3", "bot_mandos.py", "--modo", "barrer"])

    salida_total = []
    for cmd in comandos:
        salida_total.append(f"=== Ejecutando {' '.join(cmd)} ===")
        ESTADO_EJECUCION["ultimo_log"] = "\n".join(salida_total)
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for linea in proc.stdout:
            salida_total.append(linea.rstrip())
            ESTADO_EJECUCION["ultimo_log"] = "\n".join(salida_total[-35:])
        proc.wait()

    ESTADO_EJECUCION["corriendo"] = False
    ESTADO_EJECUCION["mensaje"] = "Barrido completado. Revisa tus notificaciones ntfy."

class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def responder_json(self, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)

        if parsed.path == "/":
            body = HTML_APP.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif parsed.path == "/api/datos":
            self.responder_json({
                "iphones": leer_json("config.json", {"presupuesto_max": 300, "margen_min": 30, "blacklist": []}),
                "mandos": leer_json("config_mandos.json", {"presupuesto_max": 30, "solo_drift": True, "blacklist": []}),
                "estado": ESTADO_EJECUCION
            })
        elif parsed.path == "/api/estado":
            self.responder_json(ESTADO_EJECUCION)
        elif parsed.path == "/api/lanzar":
            if not ESTADO_EJECUCION["corriendo"]:
                obj = qs.get("objetivo", ["ambos"])[0]
                threading.Thread(target=ejecutar_scripts, args=(obj,), daemon=True).start()
            self.responder_json({"ok": True})
        elif parsed.path == "/api/limpiar":
            tipo = qs.get("tipo", [""])[0]
            db_name = "historial_mandos.db" if tipo == "mandos" else "historial.db"
            if os.path.exists(db_name):
                con = sqlite3.connect(db_name)
                con.execute("DELETE FROM vistos")
                con.commit()
                con.close()
            self.responder_json({"ok": True})
        elif parsed.path == "/api/actualizar":
            for f in ["bot_action.py", "bot_mandos.py", "app_visual.py"]:
                url_raw = f"https://raw.githubusercontent.com/rafaparrra/radar-wallapop-malaga/main/{f}"
                subprocess.run(["curl", "-sL", url_raw, "-o", f], check=False)
            ESTADO_EJECUCION["mensaje"] = "Código actualizado desde GitHub."
            self.responder_json({"ok": True})
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        if parsed.path == "/api/guardar":
            length = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            tipo = qs.get("tipo", [""])[0]
            archivo = "config_mandos.json" if tipo == "mandos" else "config.json"
            escribir_json(archivo, data)
            self.responder_json({"ok": True})

if __name__ == "__main__":
    import threading, subprocess
    url = f"http://127.0.0.1:{PORT}"
    print(f"Panel visual activo en {url}")
    threading.Timer(0.8, lambda: subprocess.run(["internalbrowser", url])).start()
    server = HTTPServer(("127.0.0.1", PORT), Handler)
    server.serve_forever()
