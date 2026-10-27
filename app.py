"""
Cypress H16 Hologram Fan - Custom App
Run: python3 app.py  → opens at http://localhost:5000
"""
import os, math, threading, time, json, shutil
from pathlib import Path
from flask import Flask, render_template_string, request, jsonify, send_file
from PIL import Image
from encoder import encode_still, encode_gif, encode_video, decode_bin, count_frames, FRAME_SIZE
from device_upload import upload_bin, test_connection
from device_commands import (get_status, send_command, power_toggle, prev_file,
                              next_file, play_pause, loop_all, loop_one,
                              brightness_up, brightness_down, rotate_cw, rotate_ccw,
                              clear_cache, format_sd, play_file, delete_file, set_duration)

app = Flask(__name__)

UPLOAD_DIR = Path(__file__).parent / 'uploads'
BIN_DIR = Path(__file__).parent / 'bins'
PREVIEW_DIR = Path(__file__).parent / 'previews'

for d in [UPLOAD_DIR, BIN_DIR, PREVIEW_DIR]:
    d.mkdir(exist_ok=True)

# ── HTML Template ────────────────────────────────────────────────────────────

HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Cypress H16 Hologram App</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: system-ui, sans-serif; background: #0a0a0f; color: #e0e0e0; min-height: 100vh; }

  /* ── Header ── */
  header { background: #111; border-bottom: 1px solid #333; padding: 14px 24px;
           display: flex; align-items: center; gap: 12px; position: relative; }
  header h1 { font-size: 1.2rem; color: #fff; }
  header .subtitle { font-size: 0.8rem; color: #888; }
  .tag { background: #1a3a5c; color: #5bb3f5; font-size: 0.7rem;
          padding: 2px 8px; border-radius: 12px; margin-left: 4px; }
  .gear-btn { margin-left: auto; background: none; border: 1px solid #333; color: #888;
              border-radius: 8px; padding: 7px 10px; cursor: pointer; font-size: 1.1rem;
              transition: all 0.15s; line-height: 1; }
  .gear-btn:hover { background: #1a1a1a; color: #ddd; border-color: #555; }

  /* ── Gear dropdown panel ── */
  .gear-panel { display: none; position: absolute; top: calc(100% + 6px); right: 16px;
                background: #141418; border: 1px solid #2a2a2a; border-radius: 12px;
                padding: 20px; width: 580px; z-index: 200;
                box-shadow: 0 8px 32px rgba(0,0,0,0.6); }
  .gear-panel.open { display: block; }
  .gear-panel h3 { font-size: 0.8rem; color: #888; text-transform: uppercase;
                    letter-spacing: 0.05em; margin-bottom: 14px;
                    display: flex; justify-content: space-between; align-items: center; }
  .gear-close { background: none; border: none; color: #555; cursor: pointer;
                font-size: 1rem; padding: 0; }
  .gear-close:hover { color: #ccc; }
  .gear-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }
  .ctrl-section { margin-bottom: 14px; }
  .ctrl-label { font-size: 0.7rem; color: #555; text-transform: uppercase;
                 letter-spacing: 0.05em; margin-bottom: 6px; }
  .btn-group { display: flex; gap: 6px; flex-wrap: wrap; }
  .btn-icon { padding: 7px 11px; font-size: 1rem; min-width: 38px; text-align: center; }
  .btn-danger-sm { background: #2a0a0a; color: #f88; border: 1px solid #833;
                    padding: 6px 12px; font-size: 0.8rem; border-radius: 8px; cursor: pointer; }
  .btn-danger-sm:hover { background: #3a1010; }
  .device-status-bar { background: #0d0d14; border: 1px solid #1e1e1e; border-radius: 8px;
                         padding: 10px 12px; font-size: 0.78rem; margin-bottom: 14px;
                         display: flex; gap: 16px; flex-wrap: wrap; }
  .status-item { color: #666; }
  .status-item strong { color: #bbb; }
  input[type=number] { background: #0d0d14; border: 1px solid #333; border-radius: 6px;
                        color: #ddd; padding: 6px 8px; font-size: 0.85rem; width: 58px; }

  /* ── Main layout ── */
  main { max-width: 1200px; margin: 0 auto; padding: 20px 24px; }
  .layout { display: grid; grid-template-columns: 340px 1fr; gap: 20px; align-items: start; }

  /* ── Cards ── */
  .card { background: #111; border: 1px solid #222; border-radius: 12px; padding: 18px; }
  .card h2 { font-size: 0.85rem; color: #aaa; text-transform: uppercase;
              letter-spacing: 0.05em; margin-bottom: 14px;
              display: flex; justify-content: space-between; align-items: center; }

  /* ── Drop zone ── */
  .drop-zone { border: 2px dashed #2a2a2a; border-radius: 8px; padding: 28px 16px;
               text-align: center; cursor: pointer; transition: all 0.2s; background: #0d0d14;
               margin-bottom: 14px; }
  .drop-zone:hover, .drop-zone.drag { border-color: #5bb3f5; background: #0d1a2a; }
  .drop-zone p { color: #555; font-size: 0.82rem; margin-top: 6px; }
  .drop-zone .icon { font-size: 2rem; }
  input[type=file] { display: none; }

  /* ── Buttons ── */
  .btn { display: inline-block; padding: 9px 18px; border-radius: 8px; border: none;
          cursor: pointer; font-size: 0.875rem; font-weight: 500; transition: all 0.15s; }
  .btn-primary { background: #1a5cb5; color: #fff; }
  .btn-primary:hover { background: #1e6ed0; }
  .btn-secondary { background: #1e1e1e; color: #ccc; border: 1px solid #2e2e2e; }
  .btn-secondary:hover { background: #2a2a2a; }
  .btn-sm { padding: 5px 12px; font-size: 0.78rem; }
  .btn-danger { background: #3a1010; color: #f88; border: 1px solid #622; }
  .btn-danger:hover { background: #4a1818; }

  /* ── Progress ── */
  .progress { height: 5px; background: #1a1a1a; border-radius: 3px; overflow: hidden;
               margin-top: 10px; display: none; }
  .progress-bar { height: 100%; background: linear-gradient(90deg, #1a5cb5, #5bb3f5);
                   width: 0%; transition: width 0.3s; border-radius: 3px; }

  /* ── File lists ── */
  .file-list { }
  .file-item { display: flex; align-items: center; gap: 10px; padding: 10px 0;
               border-bottom: 1px solid #181818; }
  .file-item:last-child { border-bottom: none; }
  .file-thumb { width: 40px; height: 40px; border-radius: 50%; object-fit: cover;
                border: 1px solid #2a2a2a; background: #000; flex-shrink: 0; }
  .file-info { flex: 1; min-width: 0; }
  .file-name { font-size: 0.82rem; white-space: nowrap; overflow: hidden;
                text-overflow: ellipsis; color: #ddd; }
  .file-meta { font-size: 0.72rem; color: #555; margin-top: 2px; }
  .file-actions { display: flex; gap: 5px; flex-shrink: 0; }
  .playing-badge { font-size: 0.65rem; color: #5bb3f5; background: #0d1a2a;
                    border: 1px solid #1a3a5a; border-radius: 10px; padding: 1px 7px; }
  .empty { text-align: center; color: #3a3a3a; padding: 32px; font-size: 0.85rem; }

  /* ── Status / alerts ── */
  .status { font-size: 0.78rem; padding: 7px 11px; border-radius: 6px; margin-top: 10px; }
  .status.ok   { background: #0a2a0a; color: #4caf50; border: 1px solid #1a4a1a; }
  .status.err  { background: #2a0a0a; color: #f44;    border: 1px solid #4a1a1a; }
  .status.info { background: #0a1a2a; color: #5bb3f5; border: 1px solid #1a3a5a; }
  #upload-status { margin-top: 10px; }
  .spinner { display: inline-block; width: 12px; height: 12px; border: 2px solid #333;
              border-top-color: #5bb3f5; border-radius: 50%; animation: spin 0.8s linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }

  /* ── Preview modal ── */
  .preview-modal { display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.85);
                    z-index: 300; align-items: center; justify-content: center; }
  .preview-modal.open { display: flex; }
  .preview-content { background: #111; border-radius: 16px; padding: 22px;
                      max-width: 520px; width: 90%; border: 1px solid #222; }
  .preview-img { width: 100%; border-radius: 50%; aspect-ratio: 1; object-fit: cover;
                  border: 3px solid #2a2a2a; }
  .preview-controls { display: flex; gap: 8px; margin-top: 14px; align-items: center; }
  .frame-label { font-size: 0.78rem; color: #888; min-width: 60px; }
  input[type=range] { flex: 1; accent-color: #5bb3f5; }
</style>
</head>
<body>

<header>
  <div>
    <h1>Cypress H16 Hologram Fan</h1>
    <span class="subtitle">Custom Control App</span>
    <span class="tag">112 angles · 512 LEDs · RGB</span>
  </div>
  <button class="gear-btn" onclick="toggleGear()" title="Device Settings">⚙</button>

  <!-- Gear dropdown -->
  <div class="gear-panel" id="gear-panel">
    <h3>Device Control
      <button class="gear-close" onclick="toggleGear()">✕</button>
    </h3>

    <!-- Status bar -->
    <div class="device-status-bar" id="device-status">
      <span style="color:#444">Connect to fan WiFi then click Refresh</span>
    </div>

    <div style="display:flex;gap:8px;margin-bottom:16px">
      <span style="font-size:0.8rem;color:#555;font-family:monospace;
                   background:#0d0d14;border:1px solid #1e1e1e;border-radius:6px;
                   padding:5px 10px;align-self:center">192.168.4.1</span>
      <button class="btn btn-secondary btn-sm" onclick="refreshStatus()">⟳ Refresh</button>
    </div>

    <div class="gear-grid">
      <div>
        <div class="ctrl-section">
          <div class="ctrl-label">Power &amp; Playback</div>
          <div class="btn-group">
            <button class="btn btn-secondary btn-sm btn-icon" onclick="cmd('power')" title="Power">⏻</button>
            <button class="btn btn-secondary btn-sm btn-icon" onclick="cmd('prev')" title="Previous">⏮</button>
            <button class="btn btn-secondary btn-sm btn-icon" onclick="cmd('play_pause')" title="Play/Pause">⏯</button>
            <button class="btn btn-secondary btn-sm btn-icon" onclick="cmd('next')" title="Next">⏭</button>
          </div>
        </div>
        <div class="ctrl-section">
          <div class="ctrl-label">Loop Mode</div>
          <div class="btn-group">
            <button class="btn btn-secondary btn-sm" onclick="cmd('loop_all')">🔁 All</button>
            <button class="btn btn-secondary btn-sm" onclick="cmd('loop_one')">🔂 One</button>
          </div>
        </div>
        <div class="ctrl-section">
          <div class="ctrl-label">Image Duration (sec)</div>
          <div class="btn-group" style="align-items:center">
            <input type="number" id="duration-val" value="5" min="1" max="255">
            <button class="btn btn-secondary btn-sm" onclick="setDuration()">Set</button>
          </div>
        </div>
      </div>
      <div>
        <div class="ctrl-section">
          <div class="ctrl-label">Brightness</div>
          <div class="btn-group">
            <button class="btn btn-secondary btn-sm btn-icon" onclick="cmd('brightness_up')">☀️</button>
            <button class="btn btn-secondary btn-sm btn-icon" onclick="cmd('brightness_down')">🌙</button>
          </div>
        </div>
        <div class="ctrl-section">
          <div class="ctrl-label">Rotation</div>
          <div class="btn-group">
            <button class="btn btn-secondary btn-sm" onclick="cmd('rotate_ccw')">↺ CCW</button>
            <button class="btn btn-secondary btn-sm" onclick="cmd('rotate_cw')">↻ CW</button>
          </div>
        </div>
        <div class="ctrl-section">
          <div class="ctrl-label">Maintenance</div>
          <div class="btn-group">
            <button class="btn-danger-sm" onclick="confirmCmd('clear_cache','Clear cache?')">Clear Cache</button>
            <button class="btn-danger-sm" onclick="confirmCmd('format_sd','Format SD? ALL files deleted!')">Format SD</button>
          </div>
        </div>
        <div id="cmd-status"></div>
      </div>
    </div>
  </div>
</header>

<main>
<div class="layout">

  <!-- Left column: Add + Library -->
  <div>
    <div class="card" style="margin-bottom:16px">
      <h2>Add Content</h2>
      <div class="drop-zone" id="drop-zone" onclick="if(!window._dropping)document.getElementById('file-input').click()">
        <div class="icon">🌀</div>
        <strong style="color:#bbb;font-size:0.9rem">Drop image, GIF, or video here</strong>
        <p>PNG · JPG · GIF · MP4 · AVI</p>
        <p style="margin-top:4px;font-size:0.72rem">Square or circular images work best</p>
      </div>
      <input type="file" id="file-input" accept=".png,.jpg,.jpeg,.gif,.mp4,.avi,.mov"
             onchange="const f=this.files[0]; if(f){ const isVideo=/\.(mp4|mov|avi|mkv)$/i.test(f.name); if(isVideo) uploadFile(f); else openEditor(f); } this.value='';">
      <div class="progress" id="progress-bar-wrap">
        <div class="progress-bar" id="progress-bar"></div>
      </div>
      <div id="upload-status"></div>
    </div>

    <div class="card">
      <h2>Library</h2>
      <div class="file-list" id="file-list">
        <div class="empty">No files yet</div>
      </div>
    </div>
  </div>

  <!-- Right column: On Device -->
  <div class="card">
    <h2>On Device
      <button class="btn btn-secondary btn-sm" onclick="refreshStatus()">⟳ Refresh</button>
    </h2>
    <div id="device-file-list">
      <div class="empty">Connect to fan WiFi then click Refresh</div>
    </div>
  </div>

</div>
</main>

<!-- Image Editor Modal -->
<div class="preview-modal" id="editor-modal">
  <div class="preview-content" style="max-width:520px">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px">
      <strong style="color:#ddd">Position &amp; Size Image</strong>
      <button class="btn btn-secondary btn-sm" onclick="closeEditor()">✕ Cancel</button>
    </div>

    <!-- Cropper -->
    <div style="position:relative;width:100%;aspect-ratio:1;border-radius:50%;overflow:hidden;
                background:#000;cursor:grab;touch-action:none" id="crop-container">
      <canvas id="crop-canvas" style="position:absolute;inset:0;width:100%;height:100%"></canvas>
      <!-- Circular mask overlay -->
      <div id="crop-overlay" style="position:absolute;inset:0;pointer-events:none;
           border-radius:50%;box-shadow:0 0 0 9999px rgba(0,0,0,0.72);
           border:2px solid rgba(91,179,245,0.6)"></div>
    </div>

    <!-- Controls -->
    <div style="display:flex;align-items:center;justify-content:space-between;margin-top:14px;gap:10px">
      <div style="display:flex;gap:6px">
        <button class="btn btn-secondary btn-sm" onclick="editorZoom(1.15)" title="Zoom in">＋</button>
        <button class="btn btn-secondary btn-sm" onclick="editorZoom(1/1.15)" title="Zoom out">－</button>
        <button class="btn btn-secondary btn-sm" onclick="editorReset()" title="Reset">⟳ Reset</button>
      </div>
      <div style="font-size:0.75rem;color:#555">Scroll to zoom · Drag to pan</div>
      <button class="btn btn-primary btn-sm" onclick="editorEncode()">✓ Encode &amp; Save</button>
    </div>
    <div id="editor-status" style="margin-top:10px"></div>
  </div>
</div>

<!-- Preview Modal -->
<div class="preview-modal" id="preview-modal">
  <div class="preview-content">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px">
      <strong id="preview-title" style="color:#ddd"></strong>
      <button class="btn btn-secondary btn-sm" onclick="closePreview()">✕ Close</button>
    </div>
    <img class="preview-img" id="preview-img" src="" alt="preview">
    <div class="preview-controls" id="preview-controls" style="display:none">
      <span class="frame-label">Frame <span id="frame-num">0</span></span>
      <input type="range" id="frame-slider" min="0" value="0"
             oninput="seekFrame(this.value)">
    </div>
    <div style="display:flex;gap:8px;margin-top:16px;justify-content:flex-end">
      <button class="btn btn-primary btn-sm" id="upload-to-device-btn"
              onclick="uploadToDevice()">Upload to Device</button>
      <a class="btn btn-secondary btn-sm" id="download-bin-btn" download>Download BIN</a>
    </div>
    <div id="device-upload-status"></div>
  </div>
</div>

<script>
let currentBin = null;
let currentFrames = 0;

// ── Image Editor ──────────────────────────────────────────────────────────────
let editorImg = null, editorFile = null;
let edX = 0, edY = 0, edScale = 1;
let edDragging = false, edLastX = 0, edLastY = 0;
let edCanvasSize = 512;   // internal canvas resolution

function openEditor(file) {
  editorFile = file;
  const url = URL.createObjectURL(file);
  editorImg = new Image();
  editorImg.onload = () => {
    editorReset();
    document.getElementById('editor-modal').classList.add('open');
    setStatus('editor-status', '', '');
  };
  editorImg.src = url;
}

function closeEditor() {
  document.getElementById('editor-modal').classList.remove('open');
  editorImg = null; editorFile = null;
}

function editorReset() {
  if (!editorImg) return;
  // Scale to fill the circle (cover mode)
  edScale = Math.max(edCanvasSize / editorImg.width, edCanvasSize / editorImg.height);
  edX = (edCanvasSize - editorImg.width  * edScale) / 2;
  edY = (edCanvasSize - editorImg.height * edScale) / 2;
  editorDraw();
}

function editorZoom(factor) {
  const cx = edCanvasSize / 2, cy = edCanvasSize / 2;
  edX = cx + (edX - cx) * factor;
  edY = cy + (edY - cy) * factor;
  edScale *= factor;
  editorDraw();
}

function editorDraw() {
  const container = document.getElementById('crop-container');
  const canvas    = document.getElementById('crop-canvas');
  const size = container.offsetWidth || 420;
  canvas.width  = edCanvasSize;
  canvas.height = edCanvasSize;
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, edCanvasSize, edCanvasSize);
  ctx.save();
  ctx.translate(edX, edY);
  ctx.scale(edScale, edScale);
  ctx.drawImage(editorImg, 0, 0);
  ctx.restore();
}

// Mouse events (crop container set up after DOM ready)
const cc = document.getElementById('crop-container') || document.createElement('div');
cc.addEventListener('mousedown',  e => { edDragging = true; edLastX = e.clientX; edLastY = e.clientY; cc.style.cursor='grabbing'; });
cc.addEventListener('mousemove',  e => {
  if (!edDragging) return;
  edX += e.clientX - edLastX; edY += e.clientY - edLastY;
  edLastX = e.clientX; edLastY = e.clientY;
  editorDraw();
});
cc.addEventListener('mouseup',    () => { edDragging = false; cc.style.cursor='grab'; });
cc.addEventListener('mouseleave', () => { edDragging = false; cc.style.cursor='grab'; });
cc.addEventListener('wheel', e => { e.preventDefault(); editorZoom(e.deltaY < 0 ? 1.08 : 1/1.08); }, {passive:false});

// Touch events
let edLastTouchDist = null;
cc.addEventListener('touchstart', e => {
  e.preventDefault();
  if (e.touches.length === 1) { edDragging = true; edLastX = e.touches[0].clientX; edLastY = e.touches[0].clientY; }
  if (e.touches.length === 2) { edDragging = false; edLastTouchDist = Math.hypot(e.touches[0].clientX - e.touches[1].clientX, e.touches[0].clientY - e.touches[1].clientY); }
}, {passive:false});
cc.addEventListener('touchmove', e => {
  e.preventDefault();
  if (e.touches.length === 1 && edDragging) {
    const rect = cc.getBoundingClientRect();
    const ratio = edCanvasSize / rect.width;
    edX += (e.touches[0].clientX - edLastX) * ratio;
    edY += (e.touches[0].clientY - edLastY) * ratio;
    edLastX = e.touches[0].clientX; edLastY = e.touches[0].clientY;
    editorDraw();
  }
  if (e.touches.length === 2 && edLastTouchDist) {
    const dist = Math.hypot(e.touches[0].clientX - e.touches[1].clientX, e.touches[0].clientY - e.touches[1].clientY);
    editorZoom(dist / edLastTouchDist);
    edLastTouchDist = dist;
  }
}, {passive:false});
cc.addEventListener('touchend', () => { edDragging = false; edLastTouchDist = null; });

async function editorEncode() {
  if (!editorImg) return;
  setStatus('editor-status', 'info', '<span class="spinner"></span> Encoding…');

  // Export the positioned image (without overlay) at canvas resolution
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = edCanvasSize;
  const ctx = canvas.getContext('2d');
  ctx.translate(edX, edY);
  ctx.scale(edScale, edScale);
  ctx.drawImage(editorImg, 0, 0);

  const blob = await new Promise(res => canvas.toBlob(res, 'image/png'));
  const file = new File([blob], editorFile.name.replace(/[.][^.]+$/, '.png'), {type:'image/png'});
  closeEditor();
  uploadFile(file);
}

// ── Drag & Drop ───────────────────────────────────────────────────────────────
document.addEventListener('dragover', e => e.preventDefault());
document.addEventListener('drop',     e => e.preventDefault());

function initDropZone() {
  const dz = document.getElementById('drop-zone');
  if (!dz) return;
  dz.addEventListener('dragenter', e => { e.preventDefault(); e.stopPropagation(); dz.classList.add('drag'); });
  dz.addEventListener('dragover',  e => { e.preventDefault(); e.stopPropagation(); dz.classList.add('drag'); });
  dz.addEventListener('dragleave', e => { e.stopPropagation(); dz.classList.remove('drag'); });
  dz.addEventListener('drop', e => {
    e.preventDefault(); e.stopPropagation(); dz.classList.remove('drag');
    const file = e.dataTransfer.files[0];
    if (!file) return;
    window._dropping = true; setTimeout(()=>window._dropping=false,300);
    const isVideo = /\.(mp4|mov|avi|mkv)$/i.test(file.name);
    if (isVideo) uploadFile(file); else openEditor(file);
  });
}
document.addEventListener('DOMContentLoaded', initDropZone);

// ── Upload & Encode ───────────────────────────────────────────────────────────
function uploadFile(file) {
  if (!file) return;
  const formData = new FormData();
  formData.append('file', file);

  setStatus('upload-status', 'info', '<span class="spinner"></span> Uploading and encoding…');
  document.getElementById('progress-bar-wrap').style.display = 'block';
  animateProgress();

  fetch('/upload', { method: 'POST', body: formData })
    .then(r => r.json())
    .then(data => {
      document.getElementById('progress-bar').style.width = '100%';
      setTimeout(() => {
        document.getElementById('progress-bar-wrap').style.display = 'none';
        document.getElementById('progress-bar').style.width = '0%';
      }, 600);
      if (data.ok) {
        setStatus('upload-status', 'ok', `✓ Encoded: ${data.name} (${data.frames} frame${data.frames>1?'s':''})`);
        loadLibrary();
      } else {
        setStatus('upload-status', 'err', '✗ Error: ' + data.error);
      }
    })
    .catch(e => setStatus('upload-status', 'err', '✗ ' + e));
}

function animateProgress() {
  let w = 0;
  const bar = document.getElementById('progress-bar');
  const iv = setInterval(() => {
    w = Math.min(w + Math.random() * 8, 90);
    bar.style.width = w + '%';
    if (w >= 90) clearInterval(iv);
  }, 200);
}

// ── Library ───────────────────────────────────────────────────────────────────
function loadLibrary() {
  fetch('/library').then(r => r.json()).then(items => {
    const el = document.getElementById('file-list');
    if (!items.length) { el.innerHTML = '<div class="empty">No files yet</div>'; return; }
    el.innerHTML = items.map(item => `
      <div class="file-item">
        ${item.preview ? `<img class="file-thumb" src="${item.preview}" alt="">` : ''}
        <div class="file-info">
          <div class="file-name">${item.name}
            <span style="color:#444;font-size:0.7rem;margin-left:6px">${item.frames > 1 ? item.frames + ' frames' : ''} ${item.size}</span>
          </div>
        </div>
        <div class="file-actions">
          <button class="btn btn-secondary btn-sm" onclick="previewBin('${item.id}', '${item.name}', ${item.frames})">Preview</button>
          <button class="btn btn-danger btn-sm" onclick="deleteItem('${item.id}')">✕</button>
        </div>
      </div>
    `).join('');
  });
}

// ── Preview Modal ─────────────────────────────────────────────────────────────
function previewBin(id, name, frames) {
  currentBin = id;
  currentFrames = frames;
  document.getElementById('preview-title').textContent = name;
  document.getElementById('preview-img').src = `/preview/${id}/0?t=${Date.now()}`;
  document.getElementById('download-bin-btn').href = `/download/${id}`;
  document.getElementById('download-bin-btn').download = name + '.BIN';
  const ctrl = document.getElementById('preview-controls');
  const slider = document.getElementById('frame-slider');
  if (frames > 1) {
    ctrl.style.display = 'flex';
    slider.max = frames - 1;
    slider.value = 0;
    document.getElementById('frame-num').textContent = '0';
  } else {
    ctrl.style.display = 'none';
  }
  document.getElementById('device-upload-status').innerHTML = '';
  document.getElementById('preview-modal').classList.add('open');
}

function closePreview() {
  document.getElementById('preview-modal').classList.remove('open');
}

function seekFrame(val) {
  document.getElementById('frame-num').textContent = val;
  document.getElementById('preview-img').src = `/preview/${currentBin}/${val}?t=${Date.now()}`;
}

// ── Device Upload ─────────────────────────────────────────────────────────────
function uploadToDevice() {
  const ip = DEVICE_IP;
  setStatus('device-upload-status', 'info', '<span class="spinner"></span> Uploading to device…');
  fetch('/upload-to-device', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ bin_id: currentBin, device_ip: ip })
  }).then(r => r.json()).then(d => {
    if (d.ok) setStatus('device-upload-status', 'ok', '✓ Uploaded to device successfully');
    else setStatus('device-upload-status', 'err', '✗ ' + d.error);
  });
}

// ── Gear panel ───────────────────────────────────────────────────────────────
const DEVICE_IP = '192.168.4.1';

function toggleGear() {
  document.getElementById('gear-panel').classList.toggle('open');
}
// Close gear when clicking outside
document.addEventListener('click', e => {
  const panel = document.getElementById('gear-panel');
  const btn   = document.querySelector('.gear-btn');
  if (panel.classList.contains('open') && !panel.contains(e.target) && e.target !== btn) {
    panel.classList.remove('open');
  }
});

function refreshStatus() {
  const ip = DEVICE_IP;
  const statusEl = document.getElementById('device-status');
  const listEl   = document.getElementById('device-file-list');
  statusEl.innerHTML = '<span style="color:#555">Connecting…</span>';
  listEl.innerHTML   = '<div class="empty" style="padding:12px">Connecting…</div>';

  fetch('/device-status')
    .then(r => r.json())
    .then(d => {
      if (!d.ok) {
        statusEl.innerHTML = `<span style="color:#f44">✗ ${d.error}</span>`;
        listEl.innerHTML   = `<div class="empty">✗ ${d.error}</div>`;
        return;
      }
      const s = d.status;
      const powerLabel = s.power_mode === 0 ? '🟢 On' : '🔴 Sleep';
      const playLabel  = s.play_mode  === 0 ? '▶ Playing' : '⏸ Paused';
      const loopLabel  = s.loop_mode  === 0 ? '🔁 All' : '🔂 One';

      // Status summary panel
      statusEl.innerHTML = `
        <div class="status-row">
          <span class="status-item">${powerLabel}</span>
          <span class="status-item">${playLabel}</span>
          <span class="status-item">☀ <strong>${s.brightness_label}</strong></span>
          <span class="status-item">${loopLabel}</span>
        </div>`;

      // Dedicated file list card
      if (!s.files.length) {
        listEl.innerHTML = '<div class="empty">No files on device</div>';
        return;
      }
      listEl.innerHTML = s.files.map((f, i) => `
        <div class="file-item">
          <div class="file-info">
            <div class="file-name" style="display:flex;align-items:center;gap:8px">
              ${i === s.current_play ? '<span style="color:#4caf50;font-size:0.75rem">▶</span>' : ''}
              <span>${f}</span>
              <span style="color:#444;font-size:0.7rem;margin-left:auto;padding-right:8px">${i + 1}</span>
            </div>
          </div>
          <div class="file-actions">
            <button class="btn btn-secondary btn-sm" onclick="playDeviceFile(${i})">▶ Play</button>
            <button class="btn btn-danger btn-sm" onclick="deleteDeviceFile(${i},'${f}')">✕</button>
          </div>
        </div>`).join('');
    })
    .catch(e => {
      statusEl.innerHTML = `<span style="color:#f44">✗ ${e}</span>`;
      listEl.innerHTML   = `<div class="empty">✗ ${e}</div>`;
    });
}

// ── Device Commands ───────────────────────────────────────────────────────────
function cmd(action) {
  const ip = DEVICE_IP;
  setStatus('cmd-status', 'info', '<span class="spinner"></span>');
  fetch('/device-cmd', {
    method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify({action, ip})
  }).then(r => r.json()).then(d => {
    setStatus('cmd-status', d.ok ? 'ok' : 'err', d.ok ? '✓' : '✗ ' + d.error);
    setTimeout(() => setStatus('cmd-status','',''), 1500);
    if (d.ok) setTimeout(refreshStatus, 600);
  });
}

function confirmCmd(action, msg) {
  if (confirm(msg)) cmd(action);
}

function setDuration() {
  const ip  = document.getElementById('device-ip').value.trim();
  const val = parseInt(document.getElementById('duration-val').value) || 5;
  fetch('/device-cmd', {
    method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify({action: 'duration', value: val, ip})
  }).then(r => r.json()).then(d => {
    setStatus('cmd-status', d.ok ? 'ok' : 'err', d.ok ? `✓ Duration set to ${val}s` : '✗ ' + d.error);
    setTimeout(() => setStatus('cmd-status','',''), 2000);
  });
}

function playDeviceFile(index) {
  const ip = DEVICE_IP;
  fetch('/device-cmd', {
    method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify({action: 'play_file', index, ip})
  }).then(r => r.json()).then(d => {
    if (d.ok) setTimeout(refreshStatus, 600);
  });
}

function deleteDeviceFile(index, name) {
  if (!confirm(`Delete "${name}" from device?`)) return;
  const ip = DEVICE_IP;
  fetch('/device-cmd', {
    method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify({action: 'delete_file', index, ip})
  }).then(r => r.json()).then(d => {
    if (d.ok) setTimeout(refreshStatus, 800);
  });
}

function deleteItem(id) {
  if (!confirm('Delete this file?')) return;
  fetch('/delete/' + id, { method: 'DELETE' }).then(() => loadLibrary());
}

// ── Helpers ───────────────────────────────────────────────────────────────────
function setStatus(el, type, msg) {
  const e = document.getElementById(el);
  e.innerHTML = msg ? `<div class="status ${type}">${msg}</div>` : '';
}

// Close modal on background click
document.getElementById('editor-modal').addEventListener('click', function(e) {
  if (e.target === this) closeEditor();
});
document.getElementById('preview-modal').addEventListener('click', function(e) {
  if (e.target === this) closePreview();
});

loadLibrary();
</script>
</body>
</html>
"""

# ── Routes ────────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template_string(HTML)


@app.route('/upload', methods=['POST'])
def upload():
    f = request.files.get('file')
    if not f:
        return jsonify(ok=False, error='No file')

    name = Path(f.filename).stem
    suffix = Path(f.filename).suffix.lower()
    upload_path = UPLOAD_DIR / f.filename
    f.save(str(upload_path))

    bin_id = name + '_' + str(int(time.time()))
    bin_path = BIN_DIR / (bin_id + '.bin')

    try:
        if suffix in ('.png', '.jpg', '.jpeg'):
            encode_still(str(upload_path), str(bin_path))
            frames = 1
        elif suffix == '.gif':
            encode_gif(str(upload_path), str(bin_path))
            frames = count_frames(str(bin_path))
        elif suffix in ('.mp4', '.avi', '.mov'):
            encode_video(str(upload_path), str(bin_path))
            frames = count_frames(str(bin_path))
        else:
            return jsonify(ok=False, error=f'Unsupported format: {suffix}')

        # Generate preview thumbnail for frame 0
        preview_path = PREVIEW_DIR / (bin_id + '_0.png')
        decode_bin(str(bin_path), str(preview_path), frame=0)

        # Save metadata
        meta = {'name': f.filename, 'frames': frames, 'bin_id': bin_id}
        (BIN_DIR / (bin_id + '.json')).write_text(json.dumps(meta))

        return jsonify(ok=True, name=f.filename, frames=frames, bin_id=bin_id)
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route('/library')
def library():
    items = []
    for meta_file in sorted(BIN_DIR.glob('*.json')):
        meta = json.loads(meta_file.read_text())
        bin_id = meta['bin_id']
        bin_path = BIN_DIR / (bin_id + '.bin')
        if not bin_path.exists():
            continue
        size_mb = bin_path.stat().st_size / 1_000_000
        preview = f'/preview-thumb/{bin_id}'
        items.append({
            'id': bin_id,
            'name': meta['name'],
            'frames': meta['frames'],
            'size': f'{size_mb:.1f} MB',
            'preview': preview,
        })
    return jsonify(items)


@app.route('/preview/<bin_id>/<int:frame>')
def preview(bin_id, frame):
    bin_path = BIN_DIR / (bin_id + '.bin')
    preview_path = PREVIEW_DIR / f'{bin_id}_{frame}.png'
    if not preview_path.exists():
        # Use encoder-generated preview for frame 0 if available
        encoder_preview = PREVIEW_DIR / f'{bin_id}_preview.png'
        if frame == 0 and encoder_preview.exists():
            return send_file(str(encoder_preview), mimetype='image/png')
        decode_bin(str(bin_path), str(preview_path), frame=frame)
    return send_file(str(preview_path), mimetype='image/png')


@app.route('/preview-thumb/<bin_id>')
def preview_thumb(bin_id):
    # Prefer encoder-generated preview (accurate colors)
    for candidate in [
        PREVIEW_DIR / f'{bin_id}_preview.png',
        PREVIEW_DIR / f'{bin_id}_0.png',
    ]:
        if candidate.exists():
            return send_file(str(candidate), mimetype='image/png')
    return '', 404


@app.route('/download/<bin_id>')
def download(bin_id):
    bin_path = BIN_DIR / (bin_id + '.bin')
    meta_path = BIN_DIR / (bin_id + '.json')
    name = bin_id + '.BIN'
    if meta_path.exists():
        meta = json.loads(meta_path.read_text())
        name = Path(meta['name']).stem + '.BIN'
    return send_file(str(bin_path), as_attachment=True, download_name=name)


@app.route('/delete/<bin_id>', methods=['DELETE'])
def delete(bin_id):
    for ext in ['.bin', '.json']:
        p = BIN_DIR / (bin_id + ext)
        if p.exists():
            p.unlink()
    for p in PREVIEW_DIR.glob(f'{bin_id}_*.png'):
        p.unlink()
    return jsonify(ok=True)


@app.route('/ping-device')
def ping_device():
    ip = '192.168.4.1'
    import subprocess
    r = subprocess.run(['ping', '-c', '1', '-W', '1000', ip],
                       capture_output=True, timeout=5)
    return jsonify(ok=r.returncode == 0)


@app.route('/device-status')
def device_status():
    ip = '192.168.4.1'
    try:
        status = get_status(device_ip=ip)
        return jsonify(ok=True, status=status)
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route('/device-cmd', methods=['POST'])
def device_cmd():
    data = request.json
    action = data.get('action')
    ip = '192.168.4.1'
    try:
        if   action == 'power':          power_toggle(ip)
        elif action == 'prev':           prev_file(ip)
        elif action == 'next':           next_file(ip)
        elif action == 'play_pause':     play_pause(ip)
        elif action == 'loop_all':       loop_all(ip)
        elif action == 'loop_one':       loop_one(ip)
        elif action == 'brightness_up':  brightness_up(ip)
        elif action == 'brightness_down':brightness_down(ip)
        elif action == 'rotate_cw':      rotate_cw(ip)
        elif action == 'rotate_ccw':     rotate_ccw(ip)
        elif action == 'clear_cache':    clear_cache(ip)
        elif action == 'format_sd':      format_sd(ip)
        elif action == 'play_file':      play_file(int(data.get('index', 0)), ip)
        elif action == 'delete_file':    delete_file(int(data.get('index', 0)), ip)
        elif action == 'duration':       set_duration(int(data.get('value', 5)), ip)
        else:
            return jsonify(ok=False, error=f'Unknown action: {action}')
        return jsonify(ok=True)
    except Exception as e:
        return jsonify(ok=False, error=str(e))


@app.route('/upload-to-device', methods=['POST'])
def upload_to_device():
    """Upload BIN file to the device via reverse-engineered TCP protocol (port 20320)."""
    data = request.json
    bin_id = data.get('bin_id')
    device_ip = data.get('device_ip', '192.168.4.1')
    bin_path = BIN_DIR / (bin_id + '.bin')
    meta_path = BIN_DIR / (bin_id + '.json')

    if not bin_path.exists():
        return jsonify(ok=False, error='BIN file not found')

    name = bin_id + '.BIN'
    if meta_path.exists():
        meta = json.loads(meta_path.read_text())
        name = Path(meta['name']).stem.upper() + '.BIN'

    try:
        upload_bin(str(bin_path), filename=name, device_ip=device_ip)
        return jsonify(ok=True)
    except Exception as e:
        return jsonify(ok=False, error=str(e))


if __name__ == '__main__':
    print("╔══════════════════════════════════════════╗")
    print("║   Cypress H16 Hologram Fan - Custom App  ║")
    print("╠══════════════════════════════════════════╣")
    print("║  Open: http://localhost:5000             ║")
    print("╚══════════════════════════════════════════╝")
    app.run(debug=False, host='0.0.0.0', port=5001)
