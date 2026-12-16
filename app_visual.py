import json
import os
import sqlite3
import subprocess
import threading
import time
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
  body { margin: 0; background: var(--bg); color: var(--text); padding: 14px 14px 90px; }
  h1 { font-size: 19px; margin: 4px 0 12px; display: flex; align-items: center; justify-content: space-between; }
  .badge { font-size: 11px; padding: 4px 9px; border-radius: 20px; background: #1f2937; color: var(--accent); border: 1px solid var(--border); }
  .tabs { display: flex; gap: 4px; margin-bottom: 14px; background: var(--card); padding: 4px; border-radius: 12px; border: 1px solid var(--border); overflow-x: auto; }
  .tab { flex: 1; text-align: center; padding: 8px 4px; border-radius: 9px; font-size: 11px; font-weight: 700; color: var(--muted); cursor: pointer; white-space: nowrap; }
  .tab.active { background: var(--accent); color: #052e29; }
  .section { display: none; }
  .section.active { display: block; }
  .card { background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 13px; margin-bottom: 12px; }
  .card h2 { font-size: 15px; margin: 0 0 10px; color: var(--text); }
  .grid-btns { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .btn { width: 100%; border: none; border-radius: 10px; padding: 12px 10px; font-size: 13px; font-weight: 700; cursor: pointer; text-decoration: none; display: inline-block; text-align: center; }
  .btn-primary { background: var(--accent); color: #042925; }
  .btn-primary:active { background: var(--accent-dark); }
  .btn-sec { background: #21262d; color: var(--text); border: 1px solid var(--border); }
  .btn-danger { background: #3b1719; color: #ff7b72; border: 1px solid #6e272a; padding: 6px 10px; font-size: 12px; width: auto; }
  .btn-full { grid-column: span 2; }
  .btn:disabled { opacity: 0.5; }
  .status-box { margin-top: 10px; padding: 10px; border-radius: 10px; background: #0b131e; border: 1px solid #1f3a52; font-size: 12px; color: #79c0ff; }
  .row { display: flex; gap: 8px; align-items: center; margin-bottom: 9px; }
  .row label { flex: 1; font-size: 13px; color: var(--muted); }
  input[type="number"], input[type="text"] {
    background: #0d1117; border: 1px solid var(--border); color: var(--text);
    padding: 9px 10px; border-radius: 9px; font-size: 14px; width: 100px;
  }
  input[type="text"] { width: 100%; }
  .tags { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
  .tag { background: #21262d; border: 1px solid var(--border); padding: 5px 9px; border-radius: 8px; font-size: 12px; display: inline-flex; align-items: center; gap: 6px; }
  .tag span { color: var(--danger); font-weight: bold; cursor: pointer; }
  .log-box { font-family: ui-monospace, Menlo, monospace; font-size: 11px; background: #090c10; padding: 10px; border-radius: 9px; border: 1px solid var(--border); max-height: 210px; overflow-y: auto; white-space: pre-wrap; color: #a5d6ff; }
  .switch { position: relative; display: inline-block; width: 44px; height: 24px; }
  .switch input { opacity: 0; width: 0; height: 0; }
  .slider { position: absolute; cursor: pointer; inset: 0; background-color: #30363d; border-radius: 24px; transition: .2s; }
  .slider:before { position: absolute; content: ""; height: 18px; width: 18px; left: 3px; bottom: 3px; background-color: white; border-radius: 50%; transition: .2s; }
  input:checked + .slider { background-color: var(--accent); }
  input:checked + .slider:before { transform: translateX(20px); }
  .regla-item { background: #0d1117; border: 1px solid var(--border); border-radius: 10px; padding: 10px; margin-bottom: 8px; }
  .regla-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px; gap: 8px; }
  .regla-title { font-weight: 700; font-size: 14px; color: var(--accent); }
  .regla-meta { font-size: 12px; color: var(--muted); line-height: 1.4; }
  .badge-nuevo { background: #13c1ac22; color: var(--accent); border: 1px solid var(--accent); font-size: 10px; padding: 2px 6px; border-radius: 6px; font-weight: 700; }
</style>
</head>
<body>

<h1>
  <span>Radar Wallapop</span>
  <span class="badge">Málaga · Datos Móviles</span>
</h1>

<div class="tabs">
  <div class="tab active" onclick="verTab('radar', this)">Escanear</div>
  <div class="tab" onclick="verTab('ruta', this)">De Ruta</div>
  <div class="tab" onclick="verTab('mandos', this)">Mandos PS5</div>
  <div class="tab" onclick="verTab('iphones', this)">iPhones</div>
  <div class="tab" onclick="verTab('custom', this)">Otros</div>
</div>

<!-- TAB 1: RADAR -->
<div id="tab-radar" class="section active">
  <div class="card">
    <h2>Lanzar búsqueda en vivo (Base Málaga)</h2>
    <div class="grid-btns">
      <button class="btn btn-primary btn-full" id="btn-todos" onclick="lanzar('todos')">Escanear TODO (iPhones + Mandos + Otros)</button>
      <button class="btn btn-sec" id="btn-iphones" onclick="lanzar('iphones')">Solo iPhones</button>
      <button class="btn btn-sec" id="btn-mandos" onclick="lanzar('mandos')">Solo Mandos PS5</button>
      <button class="btn btn-sec btn-full" id="btn-custom" onclick="lanzar('custom')">Solo Otros Chollos</button>
      <button class="btn btn-primary btn-full" id="btn-vinted" onclick="lanzar('vinted')">Vinted Europa (Todo)</button>
      <button class="btn btn-sec" id="btn-vinted-iphones" onclick="lanzar('vinted_iphones')">Vinted iPhones</button>
      <button class="btn btn-sec" id="btn-vinted-mandos" onclick="lanzar('vinted_mandos')">Vinted Mandos PS5</button>
    </div>
    <div class="status-box" id="estado-txt">Cargando estado...</div>
  </div>

  <div class="card">
    <h2>Registro en vivo</h2>
    <div class="log-box" id="log-txt">Sin ejecuciones recientes.</div>
  </div>

  <div class="card">
    <h2>Mantenimiento y GitHub</h2>
    <div class="grid-btns">
      <button class="btn btn-sec" onclick="limpiarVistos('iphones')">Limpiar iPhones</button>
      <button class="btn btn-sec" onclick="limpiarVistos('mandos')">Limpiar Mandos</button>
      <button class="btn btn-sec" onclick="limpiarVistos('custom')">Limpiar Otros</button>
      <button class="btn btn-sec" onclick="limpiarVistos('ruta')">Limpiar Ruta</button>
      <button class="btn btn-sec btn-full" onclick="limpiarVistos('vinted')">Limpiar historial Vinted</button>
      <button class="btn btn-primary btn-full" onclick="actualizarRepo()">Actualizar bots desde GitHub</button>
    </div>
  </div>
</div>

<!-- TAB 2: DE RUTA / MODO VIAJE -->
<div id="tab-ruta" class="section">
  <div class="card">
    <h2>Escáner rápido por zona (Trato en mano)</h2>
    <div class="row">
      <input type="text" id="r-zona" placeholder="Ciudad o zona (ej: Marbella, Fuengirola...)" value="Marbella">
    </div>
    <div class="row">
      <label>Radio alrededor de la zona (km)</label>
      <input type="number" id="r-radio" value="12" step="1">
    </div>
    <div class="row">
      <label>Presupuesto máx. en bolsillo (€, 0 = sin límite)</label>
      <input type="number" id="r-presupuesto" value="250" step="10">
    </div>
    <div class="row">
      <input type="text" id="r-keywords" placeholder="Búsquedas libres (solo para botón Todo / Libre)">
    </div>
    <div class="grid-btns">
      <button class="btn btn-primary" id="btn-ruta-iphones" onclick="escanearRuta('iphones')">Solo iPhones en zona</button>
      <button class="btn btn-sec" id="btn-ruta-todo" onclick="escanearRuta('todo')">Todo / Búsqueda libre</button>
    </div>
    <div class="status-box" id="r-estado" style="display:none;"></div>
  </div>

  <div class="card">
    <h2>Chollos encontrados en la zona</h2>
    <div id="r-resultados"><div class="regla-meta">Introduce una ciudad y elige Solo iPhones en zona o Todo / Búsqueda libre.</div></div>
  </div>
</div>

<!-- TAB 3: MANDOS PS5 -->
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

<!-- TAB 4: IPHONES -->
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

<!-- TAB 5: OTROS CHOLLOS -->
<div id="tab-custom" class="section">
  <div class="card">
    <h2>Añadir nuevo producto a cazar</h2>
    <div class="row"><input type="text" id="c-nombre" placeholder="Nombre (ej: Apple Watch S9)"></div>
    <div class="row"><input type="text" id="c-query" placeholder="Búsqueda Wallapop (ej: apple watch series 9)"></div>
    <div class="row">
      <label>Tope puesto en casa (€)</label>
      <input type="number" id="c-tope" value="150" step="5">
    </div>
    <div class="row"><input type="text" id="c-req" placeholder="Palabras obligatorias (separadas por coma)"></div>
    <div class="row"><input type="text" id="c-bad" placeholder="Excluir palabras (separadas por coma)"></div>
    <button class="btn btn-primary" onclick="addReglaCustom()">Añadir producto al radar</button>
  </div>

  <div class="card">
    <h2>Productos activos en vigilancia</h2>
    <div id="c-lista"></div>
  </div>
</div>

<script>
let cfgIphones = {};
let cfgMandos = {};
let cfgCustom = { blacklist_global: [], busquedas: [] };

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
  cfgCustom = d.custom;

  document.getElementById('m-presupuesto').value = cfgMandos.presupuesto_max || 30;
  document.getElementById('m-drift').checked = cfgMandos.solo_drift !== false;
  renderTags('m-tags', cfgMandos.blacklist || [], 'mandos');

  document.getElementById('i-presupuesto').value = cfgIphones.presupuesto_max || 300;
  document.getElementById('i-margen').value = cfgIphones.margen_min || 30;
  renderTags('i-tags', cfgIphones.blacklist || [], 'iphones');

  renderCustom();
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

function renderCustom() {
  const cont = document.getElementById('c-lista');
  cont.innerHTML = '';
  const lista = cfgCustom.busquedas || [];
  if (!lista.length) {
    cont.innerHTML = '<div class="regla-meta">No hay búsquedas personalizadas aún.</div>';
    return;
  }
  lista.forEach((b, idx) => {
    const div = document.createElement('div');
    div.className = 'regla-item';
    div.innerHTML = `
      <div class="regla-top">
        <span class="regla-title">${b.nombre} (≤ ${b.presupuesto_max}€)</span>
        <button class="btn btn-danger" onclick="delReglaCustom(${idx})">Borrar</button>
      </div>
      <div class="regla-meta">
        Busca: <b>${b.query}</b><br>
        Obligatorias: ${(b.obligatorias || []).join(', ') || 'ninguna'}<br>
        Excluye: ${(b.blacklist || []).join(', ') || 'ninguna'}
      </div>
    `;
    cont.appendChild(div);
  });
}

async function escanearRuta(modo) {
  const zona = document.getElementById('r-zona').value.trim();
  const radio = parseFloat(document.getElementById('r-radio').value) || 12;
  const presupuesto = parseFloat(document.getElementById('r-presupuesto').value) || 0;
  const keywords = document.getElementById('r-keywords').value.trim();

  if (!zona) { alert('Escribe una ciudad o zona'); return; }

  const btnIp = document.getElementById('btn-ruta-iphones');
  const btnTd = document.getElementById('btn-ruta-todo');
  const est = document.getElementById('r-estado');
  const cont = document.getElementById('r-resultados');

  btnIp.disabled = true;
  btnTd.disabled = true;
  est.style.display = 'block';
  const etiqueta = modo === 'iphones' ? 'solo iPhones' : 'búsqueda libre';
  est.innerText = `Ubicando "${zona}" y buscando (${etiqueta}) en ${radio} km...`;
  cont.innerHTML = '<div class="regla-meta">Escaneando Wallapop en vivo...</div>';

  try {
    const r = await fetch('/api/ruta', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ zona, radio, presupuesto, keywords, modo })
    });
    const d = await r.json();
    if (d.error) {
      est.innerText = 'Error: ' + d.error;
      cont.innerHTML = '';
      btnIp.disabled = false;
      btnTd.disabled = false;
      return;
    }

    est.innerText = `📍 ${d.zona_resuelta} · ${d.total} anuncios encontrados (≤ ${radio} km)`;
    cont.innerHTML = '';
    if (!d.items || !d.items.length) {
      cont.innerHTML = '<div class="regla-meta">No hay anuncios dentro de ese radio y presupuesto ahora mismo.</div>';
    } else {
      d.items.forEach(it => {
        const div = document.createElement('div');
        div.className = 'regla-item';
        div.innerHTML = `
          <div class="regla-top">
            <span class="regla-title">${it.titulo} — ${it.precio}€</span>
            ${it.nuevo ? '<span class="badge-nuevo">NUEVO</span>' : ''}
          </div>
          <div class="regla-meta" style="margin-bottom:8px;">
            📍 ${it.ciudad} · A <b>${it.dist} km</b> del punto indicado
          </div>
          <a class="btn btn-sec" href="${it.link}" target="_blank">Abrir en Wallapop</a>
        `;
        cont.appendChild(div);
      });
    }
  } catch (e) {
    est.innerText = 'Error de conexión al escanear ruta.';
  }
  btnIp.disabled = false;
  btnTd.disabled = false;
}

async function addReglaCustom() {
  const nombre = document.getElementById('c-nombre').value.trim();
  const query = document.getElementById('c-query').value.trim();
  const tope = parseFloat(document.getElementById('c-tope').value) || 100;
  const req = document.getElementById('c-req').value.split(',').map(x => x.trim().toLowerCase()).filter(Boolean);
  const bad = document.getElementById('c-bad').value.split(',').map(x => x.trim().toLowerCase()).filter(Boolean);
  if (!nombre || !query) { alert('Pon al menos nombre y búsqueda'); return; }

  cfgCustom.busquedas.push({
    id: 'r_' + Date.now(),
    nombre, query, presupuesto_max: tope, obligatorias: req, blacklist: bad, activa: true
  });
  await guardarCfg('custom', cfgCustom);
  document.getElementById('c-nombre').value = '';
  document.getElementById('c-query').value = '';
  document.getElementById('c-req').value = '';
  document.getElementById('c-bad').value = '';
  cargarDatos();
}

async function delReglaCustom(idx) {
  cfgCustom.busquedas.splice(idx, 1);
  await guardarCfg('custom', cfgCustom);
  cargarDatos();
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
  alert('Todos los bots actualizados desde GitHub. Reinicia a-Shell para cargar la nueva interfaz.');
}

function actualizarEstado(est) {
  document.getElementById('estado-txt').innerText = est.mensaje;
  document.getElementById('log-txt').innerText = est.ultimo_log || 'Sin ejecuciones recientes.';
  ['btn-todos', 'btn-iphones', 'btn-mandos', 'btn-custom', 'btn-vinted', 'btn-vinted-iphones', 'btn-vinted-mandos'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.disabled = est.corriendo;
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
    if objetivo in ("iphones", "todos"):
        comandos.append(["python3", "bot_action.py", "--modo", "barrer"])
    if objetivo in ("mandos", "todos"):
        comandos.append(["python3", "bot_mandos.py", "--modo", "barrer"])
    if objetivo in ("custom", "todos"):
        comandos.append(["python3", "bot_custom.py", "--modo", "barrer"])
    if objetivo == "vinted":
        comandos.append(["python3", "bot_vinted.py", "--modo", "todo"])
    if objetivo == "vinted_iphones":
        comandos.append(["python3", "bot_vinted.py", "--modo", "iphones"])
    if objetivo == "vinted_mandos":
        comandos.append(["python3", "bot_vinted.py", "--modo", "mandos"])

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
                "custom": leer_json("config_custom.json", {"blacklist_global": [], "busquedas": []}),
                "estado": ESTADO_EJECUCION
            })
        elif parsed.path == "/api/estado":
            self.responder_json(ESTADO_EJECUCION)
        elif parsed.path == "/api/lanzar":
            if not ESTADO_EJECUCION["corriendo"]:
                obj = qs.get("objetivo", ["todos"])[0]
                threading.Thread(target=ejecutar_scripts, args=(obj,), daemon=True).start()
            self.responder_json({"ok": True})
        elif parsed.path == "/api/limpiar":
            tipo = qs.get("tipo", [""])[0]
            mapa_db = {
                "mandos": "historial_mandos.db",
                "custom": "historial_custom.db",
                "ruta": "historial_ruta.db",
                "vinted": "historial_vinted.db"
            }
            db_name = mapa_db.get(tipo, "historial.db")
            if os.path.exists(db_name):
                con = sqlite3.connect(db_name)
                con.execute("DELETE FROM vistos")
                con.commit()
                con.close()
            self.responder_json({"ok": True})
        elif parsed.path == "/api/actualizar":
            for f in ["bot_action.py", "bot_mandos.py", "bot_custom.py", "bot_ruta.py", "bot_vinted.py", "app_visual.py"]:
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
        length = int(self.headers.get("Content-Length", 0))
        data = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}

        if parsed.path == "/api/guardar":
            tipo = qs.get("tipo", [""])[0]
            mapa_cfg = {"mandos": "config_mandos.json", "custom": "config_custom.json"}
            archivo = mapa_cfg.get(tipo, "config.json")
            escribir_json(archivo, data)
            self.responder_json({"ok": True})
        elif parsed.path == "/api/ruta":
            try:
                import bot_ruta
                res = bot_ruta.escanear_ruta(
                    zona=data.get("zona", "Marbella"),
                    radio_km=float(data.get("radio", 12)),
                    max_precio=float(data.get("presupuesto", 0)),
                    keywords_str=data.get("keywords", ""),
                    modo=data.get("modo", "todo"),
                    notificar=True
                )
                self.responder_json(res)
            except Exception as e:
                self.responder_json({"error": str(e)})

if __name__ == "__main__":
    url = f"http://127.0.0.1:{PORT}"
    print(f"Panel visual activo en {url}")
    threading.Timer(0.8, lambda: subprocess.run(["internalbrowser", url])).start()
    server = HTTPServer(("127.0.0.1", PORT), Handler)
    server.serve_forever()
