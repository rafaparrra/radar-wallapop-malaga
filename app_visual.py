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
    --bg: #040406;
    --card: #0c0c10;
    --border: #2b1216;
    --text: #f5f5f7;
    --muted: #9ca3af;
    --accent: #e11d2e;
    --accent-dark: #9f1220;
    --venom-white: #ffffff;
    --danger: #ff4d5a;
  }
  * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif; }
  body {
    margin: 0;
    background-color: var(--bg);
    background-image:
      radial-gradient(circle at 85% 8%, rgba(225, 29, 46, 0.16), transparent 40%),
      radial-gradient(circle at 12% 75%, rgba(255, 255, 255, 0.04), transparent 45%),
      url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='220' height='220' viewBox='0 0 220 220'%3E%3Cpath d='M0 40 Q 60 10, 110 55 T 220 35 M0 150 Q 80 190, 140 130 T 220 170 M40 0 Q 20 80, 75 130 T 50 220 M170 0 Q 195 70, 145 140 T 185 220' fill='none' stroke='%23181820' stroke-width='1.4'/%3E%3C/svg%3E");
    color: var(--text);
    padding: 14px 14px 90px;
  }
  .venom-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin: 2px 0 14px;
    padding: 10px 12px;
    background: linear-gradient(135deg, #09090d 0%, #16090c 100%);
    border: 1px solid #3a141a;
    border-radius: 16px;
    box-shadow: 0 6px 20px rgba(0, 0, 0, 0.65);
  }
  .venom-brand { display: flex; align-items: center; gap: 10px; }
  .venom-title {
    font-size: 18px;
    font-weight: 800;
    letter-spacing: 0.4px;
    color: #ffffff;
    text-shadow: 0 0 12px rgba(225, 29, 46, 0.45);
  }
  .badge {
    font-size: 11px;
    padding: 4px 9px;
    border-radius: 20px;
    background: #1d090d;
    color: #ff6b77;
    border: 1px solid #591822;
    font-weight: 700;
  }
  .tabs {
    display: flex;
    gap: 4px;
    margin-bottom: 14px;
    background: var(--card);
    padding: 4px;
    border-radius: 12px;
    border: 1px solid var(--border);
    overflow-x: auto;
  }
  .tab {
    flex: 1;
    text-align: center;
    padding: 8px 4px;
    border-radius: 9px;
    font-size: 11px;
    font-weight: 700;
    color: var(--muted);
    cursor: pointer;
    white-space: nowrap;
    transition: 0.15s;
  }
  .tab.active {
    background: var(--venom-white);
    color: #050507;
    box-shadow: 0 0 10px rgba(255, 255, 255, 0.3);
  }
  .section { display: none; }
  .section.active { display: block; }
  .card {
    background: rgba(12, 12, 16, 0.94);
    border: 1px solid var(--border);
    border-radius: 15px;
    padding: 13px;
    margin-bottom: 12px;
    box-shadow: 0 4px 16px rgba(0, 0, 0, 0.55);
  }
  .card h2 {
    font-size: 15px;
    margin: 0 0 10px;
    color: #ffffff;
    display: flex;
    align-items: center;
    gap: 7px;
  }
  .card h2::before {
    content: "";
    display: inline-block;
    width: 4px;
    height: 14px;
    background: var(--accent);
    border-radius: 3px;
    box-shadow: 0 0 8px var(--accent);
  }
  .grid-btns { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .btn {
    width: 100%;
    border: none;
    border-radius: 11px;
    padding: 12px 10px;
    font-size: 13px;
    font-weight: 700;
    cursor: pointer;
    text-decoration: none;
    display: inline-block;
    text-align: center;
    transition: transform 0.08s;
  }
  .btn:active { transform: scale(0.98); }
  .btn-primary {
    background: linear-gradient(135deg, #e11d2e 0%, #99111e 100%);
    color: #ffffff;
    border: 1px solid #ff4d5a;
    box-shadow: 0 4px 14px rgba(225, 29, 46, 0.35);
  }
  .btn-venom {
    background: #ffffff;
    color: #050507;
    border: 1px solid #ffffff;
    box-shadow: 0 4px 14px rgba(255, 255, 255, 0.2);
  }
  .btn-sec {
    background: #15141a;
    color: #f3f4f6;
    border: 1px solid #2e1b20;
  }
  .btn-danger {
    background: #381016;
    color: #ff7b86;
    border: 1px solid #751d29;
    padding: 6px 10px;
    font-size: 12px;
    width: auto;
  }
  .btn-full { grid-column: span 2; }
  .btn:disabled { opacity: 0.45; }
  .status-box {
    margin-top: 10px;
    padding: 10px;
    border-radius: 10px;
    background: #13080a;
    border: 1px solid #521620;
    font-size: 12px;
    color: #ff8a93;
  }
  .row { display: flex; gap: 8px; align-items: center; margin-bottom: 9px; }
  .row label { flex: 1; font-size: 13px; color: var(--muted); }
  input[type="number"], input[type="text"] {
    background: #07070a;
    border: 1px solid #33191e;
    color: var(--text);
    padding: 9px 10px;
    border-radius: 9px;
    font-size: 14px;
    width: 100px;
  }
  input[type="text"] { width: 100%; }
  .tags { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
  .tag {
    background: #181215;
    border: 1px solid #3a1a20;
    padding: 5px 9px;
    border-radius: 8px;
    font-size: 12px;
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }
  .tag span { color: var(--danger); font-weight: bold; cursor: pointer; }
  .log-box {
    font-family: ui-monospace, Menlo, monospace;
    font-size: 11px;
    background: #040406;
    padding: 10px;
    border-radius: 9px;
    border: 1px solid #2b1216;
    max-height: 210px;
    overflow-y: auto;
    white-space: pre-wrap;
    color: #fca5a5;
  }
  .switch { position: relative; display: inline-block; width: 44px; height: 24px; }
  .switch input { opacity: 0; width: 0; height: 0; }
  .slider { position: absolute; cursor: pointer; inset: 0; background-color: #261e21; border-radius: 24px; transition: .2s; }
  .slider:before { position: absolute; content: ""; height: 18px; width: 18px; left: 3px; bottom: 3px; background-color: white; border-radius: 50%; transition: .2s; }
  input:checked + .slider { background-color: var(--accent); }
  input:checked + .slider:before { transform: translateX(20px); }
  .regla-item { background: #08080b; border: 1px solid #2e1519; border-radius: 10px; padding: 10px; margin-bottom: 8px; }
  .regla-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px; gap: 8px; }
  .regla-title { font-weight: 700; font-size: 14px; color: #ffffff; }
  .regla-meta { font-size: 12px; color: var(--muted); line-height: 1.4; }
  .badge-nuevo { background: #ffffff; color: #050507; font-size: 10px; padding: 2px 6px; border-radius: 6px; font-weight: 800; }
</style>
</head>
<body>

<div class="venom-header">
  <div class="venom-brand">
    <svg width="40" height="26" viewBox="0 0 120 80" xmlns="http://www.w3.org/2000/svg">
      <path d="M8 14 C 24 10, 46 28, 54 52 C 42 58, 22 50, 12 34 C 7 26, 5 18, 8 14 Z" fill="#ffffff"/>
      <path d="M18 22 C 28 22, 40 32, 45 44 C 36 46, 24 40, 18 30 Z" fill="#e11d2e" opacity="0.28"/>
      <path d="M112 14 C 96 10, 74 28, 66 52 C 78 58, 98 50, 108 34 C 113 26, 115 18, 112 14 Z" fill="#ffffff"/>
      <path d="M102 22 C 92 22, 80 32, 75 44 C 84 46, 96 40, 102 30 Z" fill="#e11d2e" opacity="0.28"/>
    </svg>
    <div class="venom-title">Radar Wallapop</div>
  </div>
  <span class="badge">Málaga · Datos Móviles</span>
</div>

<div class="tabs">
  <div class="tab active" onclick="verTab('radar', this)">Escanear</div>
  <div class="tab" onclick="verTab('ruta', this)">De Ruta</div>
  <div class="tab" onclick="verTab('mandos', this)">Mandos PS5</div>
  <div class="tab" onclick="verTab('iphones', this)">iPhones</div>
  <div class="tab" onclick="verTab('ipads', this)">iPads</div>
  <div class="tab" onclick="verTab('custom', this)">Otros</div>
</div>

<!-- TAB 1: RADAR -->
<div id="tab-radar" class="section active">
  <div class="card">
    <h2>Lanzar búsqueda en vivo (Base Málaga)</h2>
    <div class="grid-btns">
      <button class="btn btn-venom btn-full" id="btn-todos" onclick="lanzar('todos')">Escanear TODO Wallapop</button>
      <button class="btn btn-sec" id="btn-iphones" onclick="lanzar('iphones')">Solo iPhones</button>
      <button class="btn btn-sec" id="btn-ipads" onclick="lanzar('ipads')">Solo iPads</button>
      <button class="btn btn-sec" id="btn-mandos" onclick="lanzar('mandos')">Solo Mandos PS5</button>
      <button class="btn btn-sec" id="btn-custom" onclick="lanzar('custom')">Solo Otros</button>
      <button class="btn btn-primary btn-full" id="btn-vinted" onclick="lanzar('vinted')">Vinted Europa (Todo)</button>
      <button class="btn btn-sec" id="btn-vinted-iphones" onclick="lanzar('vinted_iphones')">Vinted iPhones</button>
      <button class="btn btn-sec" id="btn-vinted-ipads" onclick="lanzar('vinted_ipads')">Vinted iPads</button>
      <button class="btn btn-sec btn-full" id="btn-vinted-mandos" onclick="lanzar('vinted_mandos')">Vinted Mandos PS5</button>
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
      <button class="btn btn-sec" onclick="limpiarVistos('ipads')">Limpiar iPads</button>
      <button class="btn btn-sec" onclick="limpiarVistos('mandos')">Limpiar Mandos</button>
      <button class="btn btn-sec" onclick="limpiarVistos('custom')">Limpiar Otros</button>
      <button class="btn btn-sec" onclick="limpiarVistos('ruta')">Limpiar Ruta</button>
      <button class="btn btn-sec" onclick="limpiarVistos('vinted')">Limpiar Vinted</button>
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
      <button class="btn btn-primary" id="btn-ruta-iphones" onclick="escanearRuta('iphones')">iPhones rentables en zona</button>
      <button class="btn btn-sec" id="btn-ruta-ipads" onclick="escanearRuta('ipads')">iPads rentables en zona</button>
      <button class="btn btn-sec btn-full" id="btn-ruta-todo" onclick="escanearRuta('todo')">Todo / Búsqueda libre</button>
    </div>
    <div class="status-box" id="r-estado" style="display:none;"></div>
  </div>

  <div class="card">
    <h2>Chollos encontrados en la zona</h2>
    <div id="r-resultados"><div class="regla-meta">Los chollos nuevos se envían a ntfy (ruta_wallapop_rafaparrra) y también aparecen aquí.</div></div>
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
      <label>Exigir fallo de drift / avería</label>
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
    <h2>Filtros iPhones (Excel + Desperfectos)</h2>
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

<!-- TAB 5: IPADS -->
<div id="tab-ipads" class="section">
  <div class="card">
    <h2>Filtros iPads (Air 5 · iPad 10)</h2>
    <div class="row">
      <label>Presupuesto máximo en casa (€)</label>
      <input type="number" id="p-presupuesto" step="10">
    </div>
    <div class="row">
      <label>Beneficio limpio mínimo (€)</label>
      <input type="number" id="p-margen" step="5">
    </div>
    <button class="btn btn-primary" onclick="guardarIpads()">Guardar cambios iPads</button>
  </div>

  <div class="card">
    <h2>Lista negra iPads</h2>
    <div class="row">
      <input type="text" id="p-nueva-bl" placeholder="Ej: cellular, rayado...">
      <button class="btn btn-sec" style="width:auto;" onclick="addTag('ipads')">Añadir</button>
    </div>
    <div class="tags" id="p-tags"></div>
  </div>
</div>

<!-- TAB 6: OTROS CHOLLOS -->
<div id="tab-custom" class="section">
  <div class="card">
    <h2>Añadir nuevo producto a cazar</h2>
    <div class="row"><input type="text" id="c-nombre" placeholder="Nombre (ej: Apple Watch S9)"></div>
    <div class="row"><input type="text" id="c-query" placeholder="Búsqueda (ej: apple watch series 9)"></div>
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
let cfgIpads = {};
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
  cfgIpads = d.ipads;
  cfgMandos = d.mandos;
  cfgCustom = d.custom;

  document.getElementById('m-presupuesto').value = cfgMandos.presupuesto_max || 30;
  document.getElementById('m-drift').checked = cfgMandos.solo_drift !== false;
  renderTags('m-tags', cfgMandos.blacklist || [], 'mandos');

  document.getElementById('i-presupuesto').value = cfgIphones.presupuesto_max || 300;
  document.getElementById('i-margen').value = cfgIphones.margen_min || 30;
  renderTags('i-tags', cfgIphones.blacklist || [], 'iphones');

  document.getElementById('p-presupuesto').value = cfgIpads.presupuesto_max || 350;
  document.getElementById('p-margen').value = cfgIpads.margen_min || 30;
  renderTags('p-tags', cfgIpads.blacklist || [], 'ipads');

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

  const btns = ['btn-ruta-iphones', 'btn-ruta-ipads', 'btn-ruta-todo'];
  btns.forEach(id => document.getElementById(id).disabled = true);

  const est = document.getElementById('r-estado');
  const cont = document.getElementById('r-resultados');
  est.style.display = 'block';
  est.innerText = `Ubicando "${zona}" y buscando (${modo}) en ${radio} km...`;
  cont.innerHTML = '<div class="regla-meta">Escaneando Wallapop y enviando chollos a ntfy...</div>';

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
      btns.forEach(id => document.getElementById(id).disabled = false);
      return;
    }

    est.innerText = `📍 ${d.zona_resuelta} · ${d.total} chollos (${d.enviados_ntfy || 0} enviados a ntfy)`;
    cont.innerHTML = '';
    if (!d.items || !d.items.length) {
      cont.innerHTML = '<div class="regla-meta">No hay chollos que cumplan los filtros en esa zona ahora mismo.</div>';
    } else {
      d.items.forEach(it => {
        const div = document.createElement('div');
        div.className = 'regla-item';
        const benTxt = (it.beneficio !== null && it.beneficio !== undefined) ? ` · <span style="color:#ff6b77;">+${it.beneficio}€ limpio</span>` : '';
        div.innerHTML = `
          <div class="regla-top">
            <span class="regla-title">${it.titulo} — ${it.precio}€${benTxt}</span>
            ${it.nuevo ? '<span class="badge-nuevo">NUEVO</span>' : ''}
          </div>
          <div class="regla-meta" style="margin-bottom:8px;">
            📍 ${it.ciudad} · A <b>${it.dist} km</b>
          </div>
          <a class="btn btn-sec" href="${it.link}" target="_blank">Abrir en Wallapop</a>
        `;
        cont.appendChild(div);
      });
    }
  } catch (e) {
    est.innerText = 'Error de conexión al escanear ruta.';
  }
  btns.forEach(id => document.getElementById(id).disabled = false);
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
  const mapInp = { mandos: 'm-nueva-bl', iphones: 'i-nueva-bl', ipads: 'p-nueva-bl' };
  const inp = document.getElementById(mapInp[tipo]);
  const val = inp.value.trim().toLowerCase();
  if (!val) return;
  const cfg = tipo === 'mandos' ? cfgMandos : (tipo === 'ipads' ? cfgIpads : cfgIphones);
  if (!cfg.blacklist.includes(val)) cfg.blacklist.push(val);
  inp.value = '';
  await guardarCfg(tipo, cfg);
  cargarDatos();
}

async function delTag(tipo, palabra) {
  const cfg = tipo === 'mandos' ? cfgMandos : (tipo === 'ipads' ? cfgIpads : cfgIphones);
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

async function guardarIpads() {
  cfgIpads.presupuesto_max = parseFloat(document.getElementById('p-presupuesto').value) || 350;
  cfgIpads.margen_min = parseFloat(document.getElementById('p-margen').value) || 30;
  await guardarCfg('ipads', cfgIpads);
  alert('Configuración de iPads guardada');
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
  ['btn-todos', 'btn-iphones', 'btn-ipads', 'btn-mandos', 'btn-custom', 'btn-vinted', 'btn-vinted-iphones', 'btn-vinted-ipads', 'btn-vinted-mandos'].forEach(id => {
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
    if objetivo in ("ipads", "todos"):
        comandos.append(["python3", "bot_ipad.py", "--modo", "barrer"])
    if objetivo in ("mandos", "todos"):
        comandos.append(["python3", "bot_mandos.py", "--modo", "barrer"])
    if objetivo in ("custom", "todos"):
        comandos.append(["python3", "bot_custom.py", "--modo", "barrer"])
    if objetivo == "vinted":
        comandos.append(["python3", "bot_vinted.py", "--modo", "todo"])
    if objetivo == "vinted_iphones":
        comandos.append(["python3", "bot_vinted.py", "--modo", "iphones"])
    if objetivo == "vinted_ipads":
        comandos.append(["python3", "bot_vinted.py", "--modo", "ipads"])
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
                "ipads": leer_json("config_ipad.json", {"presupuesto_max": 350, "margen_min": 30, "blacklist": []}),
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
                "ipads": "historial_ipad.db",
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
            archivos = [
                "precios_excel.py",
                "bot_action.py",
                "bot_ipad.py",
                "bot_mandos.py",
                "bot_custom.py",
                "bot_ruta.py",
                "bot_vinted.py",
                "app_visual.py"
            ]
            ts = int(time.time())
            for f in archivos:
                url_raw = f"https://raw.githubusercontent.com/rafaparrra/radar-wallapop-malaga/main/{f}?t={ts}"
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
            mapa_cfg = {
                "mandos": "config_mandos.json",
                "ipads": "config_ipad.json",
                "custom": "config_custom.json"
            }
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
                    modo=data.get("modo", "iphones"),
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
