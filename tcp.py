from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import socket
import struct
import threading
import time

ESP_HOST = "10.37.158.16"
ESP_PORT = 3333
WEB_HOST = "127.0.0.1"
WEB_PORT = 8000

DEVICE_NAMES = [
    "water_pump",
    "valve_1",
    "valve_2",
    "valve_3",
    "valve_4",
    "flux_main",
    "flux_1",
    "flux_2",
    "flux_3",
    "flux_4",
    "level_main",
    "level_1",
    "level_2",
    "level_3",
    "level_4",
]

ACTUATORS = {
    "water_pump": 0,
    "valve_1": 1,
    "valve_2": 2,
    "valve_3": 3,
    "valve_4": 4,
}

NUM_DEVICES = len(DEVICE_NAMES)
PACKET_FMT = f"<{NUM_DEVICES}I"
PACKET_SIZE = struct.calcsize(PACKET_FMT)


class ESPBridge:
    def __init__(self, host: str, port: int) -> None:
        self.host = host
        self.port = port
        self._lock = threading.Lock()
        self._sock: socket.socket | None = None
        self._stop = threading.Event()
        self.connected = False
        self.telemetry = {name: 0 for name in DEVICE_NAMES}
        self.command = [0] * NUM_DEVICES

    def start(self) -> None:
        thread = threading.Thread(target=self._run, daemon=True)
        thread.start()

    def stop(self) -> None:
        self._stop.set()
        with self._lock:
            if self._sock is not None:
                try:
                    self._sock.close()
                except OSError:
                    pass
                self._sock = None

    def _recv_exact(self, sock: socket.socket, size: int) -> bytes | None:
        buf = bytearray()
        while len(buf) < size and not self._stop.is_set():
            chunk = sock.recv(size - len(buf))
            if not chunk:
                return None
            buf.extend(chunk)
        return bytes(buf) if len(buf) == size else None

    def _run(self) -> None:
        while not self._stop.is_set():
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(3.0)
            try:
                sock.connect((self.host, self.port))
                sock.settimeout(None)
                with self._lock:
                    self._sock = sock
                    self.connected = True

                while not self._stop.is_set():
                    raw = self._recv_exact(sock, PACKET_SIZE)
                    if raw is None:
                        break
                    values = struct.unpack(PACKET_FMT, raw)
                    with self._lock:
                        for name, val in zip(DEVICE_NAMES, values):
                            self.telemetry[name] = val
            except OSError:
                pass
            finally:
                with self._lock:
                    self.connected = False
                    if self._sock is sock:
                        self._sock = None
                try:
                    sock.close()
                except OSError:
                    pass

            if not self._stop.is_set():
                time.sleep(1.0)

    def send_command(self, device: str, value: int) -> tuple[bool, str]:
        if device not in ACTUATORS:
            return False, "Dispositivo inválido."
        if device == "water_pump":
            if not (0 <= value <= 255):
                return False, "water_pump deve estar entre 0 e 255."
        else:
            if value not in (0, 1):
                return False, f"{device} deve ser 0 ou 1."

        idx = ACTUATORS[device]
        with self._lock:
            self.command[idx] = value
            sock = self._sock
            payload = struct.pack(PACKET_FMT, *self.command)

        if sock is None:
            return False, "ESP32 desconectada."

        try:
            sock.sendall(payload)
            return True, "OK"
        except OSError:
            return False, "Erro ao enviar para a ESP32."

    def get_snapshot(self) -> dict:
        with self._lock:
            return {
                "connected": self.connected,
                "telemetry": dict(self.telemetry),
                "command": {name: self.command[idx] for name, idx in ACTUATORS.items()},
            }


HTML_PAGE = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Controle Bomba de Água - ESP32</title>
<style>
  * { box-sizing: border-box; font-family: system-ui, sans-serif; }
  body { max-width: 900px; margin: 24px auto; padding: 0 16px; background: #0f172a; color: #e2e8f0; }
  header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; }
  h1 { margin: 0; font-size: 1.4rem; }
  h2 { margin: 0 0 12px; font-size: 1.05rem; color: #94a3b8; text-transform: uppercase; letter-spacing: .05em; }
  .badge { padding: 6px 12px; border-radius: 999px; font-weight: 600; font-size: .85rem; }
  .online { background: #14532d; color: #86efac; }
  .offline { background: #7f1d1d; color: #fca5a5; }
  .card { background: #1e293b; border-radius: 12px; padding: 16px; margin-bottom: 16px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; }
  .item { background: #0f172a; border-radius: 8px; padding: 12px; text-align: center; }
  .label { font-size: .85rem; color: #94a3b8; margin-bottom: 6px; }
  .value { font-size: 1.4rem; font-weight: 700; }
  .pump-row { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
  input[type="range"] { flex: 1; min-width: 180px; }
  button { border: none; border-radius: 8px; padding: 10px 14px; font-weight: 600; cursor: pointer; font-size: .95rem; }
  .btn-on { background: #16a34a; color: #fff; }
  .btn-off { background: #334155; color: #e2e8f0; }
  .btn-stop { background: #dc2626; color: #fff; }
  .lvl-ok { color: #38bdf8; }
  .lvl-empty { color: #64748b; }
</style>
</head>
<body>
  <header>
    <h1>Controle Bomba de Água</h1>
    <span id="status" class="badge offline">Desconectado</span>
  </header>

  <section class="card">
    <h2>Bomba (PWM 0–255)</h2>
    <div class="pump-row">
      <input id="pumpSlider" type="range" min="0" max="255" value="0">
      <strong id="pumpVal" style="min-width: 48px; text-align: right;">0</strong>
      <button class="btn-stop" onclick="setPump(0)">Desligar</button>
    </div>
  </section>

  <section class="card">
    <h2>Válvulas</h2>
    <div class="grid" id="valves"></div>
  </section>

  <section class="card">
    <h2>Sensores de Fluxo (pulsos)</h2>
    <div class="grid" id="flux"></div>
  </section>

  <section class="card">
    <h2>Sensores de Nível</h2>
    <div class="grid" id="level"></div>
  </section>

<script>
  const VALVE_KEYS = ["valve_1", "valve_2", "valve_3", "valve_4"];
  const FLUX_KEYS = ["flux_main", "flux_1", "flux_2", "flux_3", "flux_4"];
  const LEVEL_KEYS = ["level_main", "level_1", "level_2", "level_3", "level_4"];

  const commandState = { water_pump: 0, valve_1: 0, valve_2: 0, valve_3: 0, valve_4: 0 };
  const pumpSlider = document.getElementById("pumpSlider");
  const pumpVal = document.getElementById("pumpVal");
  let draggingPump = false;

  async function sendCmd(device, value) {
    commandState[device] = value;
    await fetch("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ device, value })
    });
    refresh();
  }

  function setPump(val) {
    val = Number(val);
    pumpSlider.value = val;
    pumpVal.textContent = val;
    sendCmd("water_pump", val);
  }

  pumpSlider.addEventListener("input", () => {
    draggingPump = true;
    pumpVal.textContent = pumpSlider.value;
  });
  pumpSlider.addEventListener("change", () => {
    draggingPump = false;
    setPump(pumpSlider.value);
  });

  function renderControls() {
    document.getElementById("valves").innerHTML = VALVE_KEYS.map(k => {
      const on = commandState[k] === 1;
      return `<div class="item">
        <div class="label">${k}</div>
        <button class="${on ? "btn-on" : "btn-off"}" onclick="sendCmd('${k}', ${on ? 0 : 1})">
          ${on ? "ABERTA (1)" : "FECHADA (0)"}
        </button>
      </div>`;
    }).join("");
  }

  async function refresh() {
    try {
      const res = await fetch("/api/data");
      const data = await res.json();

      const statusEl = document.getElementById("status");
      statusEl.textContent = data.connected ? "ESP32 Conectada" : "ESP32 Desconectada";
      statusEl.className = "badge " + (data.connected ? "online" : "offline");

      for (const k of Object.keys(data.command)) {
        commandState[k] = data.command[k];
      }
      if (!draggingPump) {
        pumpSlider.value = commandState.water_pump;
        pumpVal.textContent = commandState.water_pump;
      }
      renderControls();

      document.getElementById("flux").innerHTML = FLUX_KEYS.map(k =>
        `<div class="item"><div class="label">${k}</div><div class="value">${data.telemetry[k]}</div></div>`
      ).join("");

      document.getElementById("level").innerHTML = LEVEL_KEYS.map(k => {
        const hasLiquid = data.telemetry[k] !== 0;
        return `<div class="item">
          <div class="label">${k}</div>
          <div class="value ${hasLiquid ? "lvl-ok" : "lvl-empty"}">${hasLiquid ? "LÍQUIDO" : "VAZIO"}</div>
        </div>`;
      }).join("");
    } catch (_) {}
  }

  renderControls();
  refresh();
  setInterval(refresh, 500);
</script>
</body>
</html>
"""


def make_handler(bridge: ESPBridge):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def _send_json(self, code: int, payload: dict) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/":
                body = HTML_PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/api/data":
                self._send_json(200, bridge.get_snapshot())
            else:
                self.send_error(404)

        def do_POST(self) -> None:
            if self.path != "/api/command":
                self.send_error(404)
                return

            length = int(self.headers.get("Content-Length", "0"))
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                device = str(body["device"])
                value = int(body["value"])
            except (ValueError, KeyError, TypeError):
                self._send_json(400, {"ok": False, "error": "Payload inválido."})
                return

            ok, msg = bridge.send_command(device, value)
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg})

    return Handler


def main() -> None:
    bridge = ESPBridge(ESP_HOST, ESP_PORT)
    bridge.start()

    server = ThreadingHTTPServer((WEB_HOST, WEB_PORT), make_handler(bridge))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        bridge.stop()


if __name__ == "__main__":
    main()
