"""Self-contained local HTTP harness to audit 4K60, codecs, cookies and input."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time
from typing import Any


AUDIT_HTML = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>Whale WPE/Cog Audit Harness</title>
<style>
  :root { color-scheme: dark; }
  body {
    margin: 0; padding: 28px; background: #0b1018; color: #e8eef7;
    font-family: system-ui, -apple-system, sans-serif;
  }
  h1 { margin: 0 0 8px; font-size: 24px; color: #88a9ff; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 16px; margin-top: 16px; }
  .card { background: #141c2b; border: 1px solid #26344d; border-radius: 12px; padding: 16px; }
  .card h2 { margin: 0 0 10px; font-size: 16px; color: #b7ccff; }
  pre { margin: 0; white-space: pre-wrap; font-size: 13px; line-height: 1.45; }
  .pulse { width: 100%; height: 14px; background: #1f2b42; border-radius: 7px; overflow: hidden; margin-top: 10px; }
  .bar { width: 30%; height: 100%; background: #88a9ff; will-change: transform; }
</style>
</head>
<body>
  <h1>Whale · Auditoría WPE/Cog vs Firefox</h1>
  <div id="meta">Inicializando pruebas de 4K60, MediaCapabilities, WebGL, cookies y entrada...</div>
  <div class="pulse"><div class="bar" id="bar"></div></div>
  <div class="grid">
    <div class="card"><h2>Pantalla y 4K60 / WebGL</h2><pre id="display-out">...</pre></div>
    <div class="card"><h2>Codecs y VA-API (MediaCapabilities)</h2><pre id="codecs-out">...</pre></div>
    <div class="card"><h2>Cookies y almacenamiento</h2><pre id="storage-out">...</pre></div>
    <div class="card"><h2>Entrada (Teclado / Ratón / Mando)</h2><pre id="input-out">Pulsa teclas, mueve el puntero o usa el mando...</pre></div>
  </div>
<script>
(function() {
  const state = {
    userAgent: navigator.userAgent,
    viewport: {
      innerWidth: window.innerWidth,
      innerHeight: window.innerHeight,
      screenWidth: window.screen.width,
      screenHeight: window.screen.height,
      devicePixelRatio: window.devicePixelRatio || 1,
    },
    webgl: null,
    fps: { frames: 0, avgFps: 0, p95FrameMs: 0 },
    codecs: {},
    storage: {},
    input: { keys: [], pointerMoves: 0, clicks: 0, gamepads: [] },
    timestamp: Date.now(),
  };

  // 1. WebGL GPU renderer probe
  try {
    const canvas = document.createElement("canvas");
    const gl = canvas.getContext("webgl2") || canvas.getContext("webgl");
    if (gl) {
      const dbg = gl.getExtension("WEBGL_debug_renderer_info");
      state.webgl = {
        supported: true,
        vendor: dbg ? gl.getParameter(dbg.UNMASKED_VENDOR_WEBGL) : gl.getParameter(gl.VENDOR),
        renderer: dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER),
      };
    } else {
      state.webgl = { supported: false };
    }
  } catch (e) {
    state.webgl = { supported: false, error: String(e) };
  }

  // 2. Cookie + localStorage persistence probe
  function readCookie(name) {
    const match = document.cookie.match(new RegExp("(?:^|; )" + name + "=([^;]*)"));
    return match ? decodeURIComponent(match[1]) : null;
  }
  const prevCookie = readCookie("whale_audit_visits");
  const nextCookieVisits = (prevCookie ? parseInt(prevCookie, 10) || 0 : 0) + 1;
  document.cookie = "whale_audit_visits=" + nextCookieVisits + "; Max-Age=86400; Path=/; SameSite=Lax";
  const cookieReadBack = readCookie("whale_audit_visits");

  let prevLocal = null;
  let nextLocal = null;
  try {
    prevLocal = window.localStorage.getItem("whale_audit_visits");
    nextLocal = String((prevLocal ? parseInt(prevLocal, 10) || 0 : 0) + 1);
    window.localStorage.setItem("whale_audit_visits", nextLocal);
  } catch (e) {
    nextLocal = "error:" + e;
  }
  state.storage = {
    previousCookieVisits: prevCookie ? parseInt(prevCookie, 10) : 0,
    currentCookieVisits: cookieReadBack ? parseInt(cookieReadBack, 10) : 0,
    cookiePersistedFromPreviousRun: Boolean(prevCookie && parseInt(prevCookie, 10) >= 1),
    previousLocalStorageVisits: prevLocal ? parseInt(prevLocal, 10) : 0,
    currentLocalStorageVisits: nextLocal,
    localStoragePersistedFromPreviousRun: Boolean(prevLocal && parseInt(prevLocal, 10) >= 1),
  };
  document.getElementById("storage-out").textContent = JSON.stringify(state.storage, null, 2);

  // 3. Input listeners
  function refreshInput() {
    const pads = navigator.getGamepads ? Array.from(navigator.getGamepads()).filter(Boolean).map(p => ({
      id: p.id, buttons: p.buttons.length, axes: p.axes.length
    })) : [];
    state.input.gamepads = pads;
    document.getElementById("input-out").textContent = JSON.stringify(state.input, null, 2);
  }
  window.addEventListener("keydown", (ev) => {
    state.input.keys.push(ev.key);
    if (state.input.keys.length > 20) state.input.keys.shift();
    refreshInput();
  });
  window.addEventListener("pointermove", () => { state.input.pointerMoves += 1; });
  window.addEventListener("click", () => { state.input.clicks += 1; refreshInput(); });
  window.addEventListener("gamepadconnected", refreshInput);
  refreshInput();

  // 4. MediaCapabilities & canPlayType probe (1080p60 + 4K60)
  const videoEl = document.createElement("video");
  const codecProfiles = [
    { key: "h264_1080p60", contentType: 'video/mp4; codecs="avc1.64002a"', width: 1920, height: 1080, bitrate: 12000000, framerate: 60 },
    { key: "h264_4k60", contentType: 'video/mp4; codecs="avc1.640034"', width: 3840, height: 2160, bitrate: 35000000, framerate: 60 },
    { key: "hevc_4k60", contentType: 'video/mp4; codecs="hvc1.1.6.L153.B0"', width: 3840, height: 2160, bitrate: 30000000, framerate: 60 },
    { key: "vp9_4k60", contentType: 'video/webm; codecs="vp09.00.51.08"', width: 3840, height: 2160, bitrate: 25000000, framerate: 60 },
    { key: "av1_4k60", contentType: 'video/mp4; codecs="av01.0.13M.08"', width: 3840, height: 2160, bitrate: 20000000, framerate: 60 },
  ];

  async function probeCodecs() {
    for (const item of codecProfiles) {
      const canPlay = videoEl.canPlayType(item.contentType);
      let mc = null;
      if (navigator.mediaCapabilities && navigator.mediaCapabilities.decodingInfo) {
        try {
          const res = await navigator.mediaCapabilities.decodingInfo({
            type: "file",
            video: {
              contentType: item.contentType,
              width: item.width,
              height: item.height,
              bitrate: item.bitrate,
              framerate: item.framerate,
            },
          });
          mc = { supported: res.supported, smooth: res.smooth, powerEfficient: res.powerEfficient };
        } catch (e) {
          mc = { error: String(e) };
        }
      }
      state.codecs[item.key] = { canPlayType: canPlay, mediaCapabilities: mc };
    }
    document.getElementById("codecs-out").textContent = JSON.stringify(state.codecs, null, 2);
    postReport();
  }

  // 5. rAF 60 FPS pacing monitor
  const bar = document.getElementById("bar");
  const deltas = [];
  let lastTs = null;
  function tick(ts) {
    if (lastTs !== null) {
      deltas.push(ts - lastTs);
      if (deltas.length > 240) deltas.shift();
      const avgMs = deltas.reduce((a, b) => a + b, 0) / deltas.length;
      const sorted = deltas.slice().sort((a, b) => a - b);
      const p95 = sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * 0.95))];
      state.fps = {
        frames: state.fps.frames + 1,
        avgFps: avgMs > 0 ? Number((1000 / avgMs).toFixed(1)) : 0,
        p95FrameMs: Number(p95.toFixed(2)),
      };
    }
    lastTs = ts;
    const x = ((ts / 10) % 240);
    bar.style.transform = "translateX(" + x + "%)";
    if (state.fps.frames % 30 === 0) {
      document.getElementById("display-out").textContent = JSON.stringify({
        viewport: state.viewport,
        webgl: state.webgl,
        fps: state.fps,
      }, null, 2);
    }
    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);

  function postReport() {
    state.timestamp = Date.now();
    refreshInput();
    fetch("/report", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(state),
    }).catch(() => {});
  }

  probeCodecs();
  setInterval(postReport, 1500);
})();
</script>
</body>
</html>
"""


class AuditHarnessServer:
    """Local HTTP server serving AUDIT_HTML and receiving browser telemetry."""

    def __init__(self, host: str = "127.0.0.1", port: int = 0):
        self._host = host
        self._port = port
        self._lock = threading.Lock()
        self._reports: list[dict[str, Any]] = []
        self._first_report_monotonic: float | None = None
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        if self._server is None:
            raise RuntimeError("AuditHarnessServer is not running")
        host, port = self._server.server_address[:2]
        return f"http://{host}:{port}/"

    @property
    def first_report_time(self) -> float | None:
        with self._lock:
            return self._first_report_monotonic

    def latest_report(self) -> dict[str, Any] | None:
        with self._lock:
            return dict(self._reports[-1]) if self._reports else None

    def all_reports(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._reports)

    def clear_reports(self) -> None:
        with self._lock:
            self._reports.clear()
            self._first_report_monotonic = None

    def start(self) -> str:
        harness = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                if self.path in ("/", "/index.html"):
                    body = AUDIT_HTML.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if self.path == "/health":
                    body = b"ok"
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_response(404)
                self.end_headers()

            def do_POST(self) -> None:
                if self.path != "/report":
                    self.send_response(404)
                    self.end_headers()
                    return
                length = int(self.headers.get("Content-Length", "0") or "0")
                raw = self.rfile.read(min(length, 256 * 1024))
                try:
                    payload = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    self.send_response(400)
                    self.end_headers()
                    return
                if isinstance(payload, dict):
                    with harness._lock:
                        if harness._first_report_monotonic is None:
                            harness._first_report_monotonic = time.monotonic()
                        harness._reports.append(payload)
                self.send_response(204)
                self.end_headers()

            def log_message(self, format: str, *args: Any) -> None:
                return

        self._server = ThreadingHTTPServer((self._host, self._port), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self.url

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def __enter__(self) -> AuditHarnessServer:
        self.start()
        return self

    def __exit__(self, *_exc: Any) -> None:
        self.stop()
