import csv
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket
import struct
import threading
import time

ESP_HOST_AP = "192.168.4.1"
ESP_HOST_STA = "10.37.158.16"

ESP_HOST = ESP_HOST_AP
ESP_PORT = 3333
WEB_HOST = "127.0.0.1"
WEB_PORT = 8000
CSV_DIR = Path("logs")

PWM_MIN = 130
TRANSITION_SECONDS = 1.25
DRAIN_MIN_SECONDS = 4.0
DRAIN_MAX_SECONDS = 15.0
DRAIN_EVERY = 3
LEVEL_MAX_HIGH_SECONDS = 8.0  # limite experimental após cruzar a metade
LOW_STABLE_SECONDS = 2.0
MAX_BRANCH_EXPOSURE = 30.0
OFF = (0,0,0,0,0)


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

VALVE_KEYS = ("valve_1", "valve_2", "valve_3", "valve_4")
VALVE_TO_LEVEL = {
    "valve_1": "level_1",
    "valve_2": "level_2",
    "valve_3": "level_3",
    "valve_4": "level_4",
}

NUM_DEVICES = len(DEVICE_NAMES)
PACKET_FMT = f"<{NUM_DEVICES}I"
PACKET_SIZE = struct.calcsize(PACKET_FMT)


def combo_key(combo: tuple[int, int, int, int, int]) -> str:
    pump, v1, v2, v3, v4 = combo
    return f"p{pump}_v{v1}{v2}{v3}{v4}"


def append_rows_to_csv(csv_path: Path, header: list[str], rows: list[list]) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not csv_path.exists() or csv_path.stat().st_size == 0
    with csv_path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if write_header:
            writer.writerow(header)
        writer.writerows(rows)
        f.flush()


class ESPBridge:
    def __init__(self, host: str, port: int, csv_dir: Path) -> None:
        self.host = host
        self.port = port
        self.csv_dir = csv_dir
        self._lock = threading.Lock()
        self._sock: socket.socket | None = None
        self._stop = threading.Event()
        self.connected = False
        self.telemetry = {name: 0 for name in DEVICE_NAMES}
        self.command = [0] * NUM_DEVICES

        self.last_rx = float("-inf")
        self.low_since = dict.fromkeys(VALVE_KEYS)
        self.level_high_since: dict[str, float | None] = {k: None for k in VALVE_KEYS}
        self.valve_locked: dict[str, bool] = {k: False for k in VALVE_KEYS}

        # Manual CSV recording
        self.recording = False
        self.csv_path: Path | None = None
        self.sample_count = 0
        self._start_mono = 0.0
        self._csv_file = None
        self._csv_writer = None

        # Automated test runner state (single CSV per test mode/run)
        self.test_active = False
        self.test_status = "Nenhum teste em execução"
        self.test_queue: list[tuple[int, int, int, int, int]] = []
        self.test_total = 0
        self.test_completed_count = 0
        self.test_current_combo: tuple[int, int, int, int, int] | None = None
        self.test_current_sample = 0
        self._test_csv_path: Path | None = None
        self._test_seq = 0
        self._test_run_start_mono = 0.0

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True).start()
        threading.Thread(target=self._safeguard_watchdog, daemon=True).start()

    def _safeguard_watchdog(self) -> None:
        while not self._stop.is_set():
            time.sleep(0.05)
            with self._lock:
                self._enforce_safeguard_locked(time.monotonic())

    def _update_level_timers_locked(self, now_mono: float) -> None:
        for valve_k, level_k in VALVE_TO_LEVEL.items():
            if self.telemetry[level_k] != 0:
                self.low_since[valve_k] = None
                self.valve_locked[valve_k] = True
                if self.level_high_since[valve_k] is None:
                    self.level_high_since[valve_k] = now_mono
            else:
                if self.low_since[valve_k] is None:
                    self.low_since[valve_k] = now_mono
                if now_mono-self.low_since[valve_k] >= LOW_STABLE_SECONDS:
                    self.level_high_since[valve_k] = None
                    self.valve_locked[valve_k] = False

    def _midpoint_due(self, now):
        # O bloqueio impede novos pulsos. O pulso corrente tem prazo próprio.
        return any(self.command[i] and start is not None
                   and now-start >= LEVEL_MAX_HIGH_SECONDS
                   for i,start in enumerate(self.level_high_since.values(),1))

    def _halt(self, reason):
        self.test_active = False
        self.test_current_combo = None
        self.test_queue.clear()
        self.initial_queue = []
        sent = self._send_actuators_locked(OFF)
        self.test_status = reason + ("" if sent else " • PARADA NÃO ENVIADA")
        return sent

    def _ready(self, now):
        return (self.connected and now - self.last_rx < 2.5
                and all(self.telemetry[k] in (0, 1) for k in VALVE_TO_LEVEL.values()))

    def _enforce_safeguard_locked(self, now):
        if not self.test_active and not any(self.command[:5]):
            return
        if not self._ready(now):
            self._halt("Telemetria ausente ou inválida")
        elif self.test_active:
            if self._midpoint_due(now):
                self._end_pulse(now, "tempo acima da metade")
            elif self.test_current_combo[0] and now-self.phase_start>=self.duration:
                self._end_pulse(now, "fim do pulso")
            elif now >= self.deadline:
                self._halt("Tempo limite da fase atingido")
            elif self.test_current_combo == OFF:
                self._advance_off(now)
        elif self._midpoint_due(now):
            self._halt("Tempo acima da metade esgotado")
    def start_adaptive(self, body):
        try:
            initial = body.get("initial") is True
            reference = int(body.get("reference", 200))
            limit = int(body.get("limit", 15))
            if initial and (not PWM_MIN<=reference<=255 or not 3<=limit<=30):
                return False, "Use PWM inicial 130–255 e limite inicial de 3 a 30 s."
            masks = list(dict.fromkeys(body["masks"].split()))
            pwm = list(dict.fromkeys(map(int, body["pwm"].split())))
            cycles, duration = int(body["cycles"]), int(body["seconds"])
            observe = float(body.get("observe", 4))
            if (not 1<=observe<=8 or not masks or any(len(m)!=4 or set(m)-set("01") or "1" not in m for m in masks)
                    or not pwm or len(pwm)>12 or min(pwm)<PWM_MIN or max(pwm)>255
                    or not 1<=cycles<=10 or not 3<=duration<=30):
                raise ValueError
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
            return False, "Use máscaras de 4 bits com alguma saída, PWM 130–255, 1–10 repetições, teto de 3–30 s e observação de 1–8 s."
        with self._lock:
            now = time.monotonic()
            if self.test_active or not self._ready(now) or any(self.command[:5]) or any(
                    self.telemetry[k] for k in ACTUATORS):
                return False, "Requer bancada parada e telemetria válida."
            self.initial_queue = [i for i in range(4) if initial and any(m[i]=="1" for m in masks)]
            if initial and any(self.telemetry[f"level_{i+1}"] for i in self.initial_queue):
                return False, "Aguarde todos os baldes selecionados ficarem abaixo da metade."
            self.empty = body.get("empty") is True
            self.reference, self.fill_limit = reference, limit
            self.baseline = None
            self.drain_targets = ()
            self.wet_pulses = 0
            self.times = {}
            self.results = {}
            self.test_queue = [(p,*map(int,m)) for _ in range(cycles) for p in pwm for m in masks]
            if initial and body.get("only") is True:
                self.test_queue.clear()
            self.test_total = len(self.test_queue)+len(self.initial_queue)
            self.test_completed_count = self._test_seq = 0
            self.pending_event = ""
            self.duration = self.normal_duration = duration
            self.observe = observe
            self.exposure = [0.0]*4
            self.good = [0]*4
            self.last_served = [now]*4
            self.edges = [0]*4
            self.reset_due = set()
            self.previous = tuple(self.telemetry[k] for k in VALVE_TO_LEVEL.values())
            self._test_run_start_mono = now
            self._test_csv_path = self.csv_dir/"adaptativo"/datetime.now().strftime("%Y%m%d_%H%M%S_%f.csv")
            self.test_active = True
            self._phase(OFF, now)
            return self.test_active, self.test_status

    def _phase(self, combo, now, drain_targets=()):
        self.test_current_combo = combo
        self.phase_start = now
        self.confirmed = None
        self.drain_targets = drain_targets
        self.deadline = now + self.duration + 0.25 if combo[0] else float("inf")
        self.test_current_sample = 0
        self.bad_since = {}
        self.observed_high_since = [None] * 4
        self.test_status = ("Excitação " + combo_key(combo) if combo[0] else ("Drenagem" if drain_targets else "Transição com tudo fechado")) + f" • {self.test_completed_count}/{self.test_total}"
        if self.baseline is not None and combo[0]:
            self.test_status = f"Enchimento individual V{self.baseline+1} • PWM {combo[0]} • limite {self.duration} s"
        if not self._send_actuators_locked(combo):
            self._halt("Falha de envio")

    def _advance_off(self, now):
        if self.confirmed is None or now-self.confirmed < TRANSITION_SECONDS:
            return
        if self.drain_targets:
            elapsed = now-self.confirmed
            still_high = any(self.telemetry[f"level_{i+1}"] for i in self.drain_targets)
            if elapsed < DRAIN_MIN_SECONDS or (still_high and elapsed < DRAIN_MAX_SECONDS):
                return
            self.drain_targets = ()
            self.test_status = "Drenagem observada • procurando próximo caso"
        self._choose(now)

    def _pulse_length(self, combo):
        active = [i for i,v in enumerate(combo[1:]) if v]
        remaining = min(MAX_BRANCH_EXPOSURE-self.exposure[i] for i in active)
        limit = min(self.normal_duration, remaining)
        if combo[0] == self.reference and len(active) == 1:
            measured = self.times.get(active[0])
            if measured is not None:
                return min(limit, max(3.0, measured+self.observe))
        return limit

    def _choose(self, now):
        if self.initial_queue:
            i = self.initial_queue[0]
            low = self.low_since[VALVE_KEYS[i]]
            if low is None or now-low<LOW_STABLE_SECONDS or self.telemetry[f"flux_{i+1}"]:
                self.test_status = f"Aguardando repouso estável em V{i+1} • {self.test_completed_count}/{self.test_total}"
                return
            self.baseline = self.initial_queue.pop(0)
            self.duration = self.fill_limit
            self.first_flow = self.crossing = None
            self.last_low = 0.0
            self._phase((self.reference,*(int(j==i) for j in range(4))),now)
            return
        if not self.test_queue:
            self._halt("Concluído • transições por nível " + str(self.edges))
            return
        combo = self._next_adaptive_case(now)
        if combo is None:
            reset_any = False
            for i, k in enumerate(VALVE_KEYS):
                low = self.low_since[k]
                if not self.valve_locked[k] and low is not None and now - low >= LOW_STABLE_SECONDS and self.exposure[i] > 0:
                    self.exposure[i] = 0.0
                    reset_any = True
            if reset_any:
                combo = self._next_adaptive_case(now)
        if combo is not None:
            self._start_adaptive_case(combo, now)
        else:
            self.test_status = f"Aguardando drenagem dos baldes • {self.test_completed_count}/{self.test_total}"

    def _next_adaptive_case(self, now):
        def priority(c):
            active = [i for i,b in enumerate(c[1:]) if b]
            waiting = [now-max(self.last_served[i], self.low_since[VALVE_KEYS[i]]
                       or self._test_run_start_mono) for i in active]
            return (-int(max(waiting)//10), len(active), sum(self.edges[i] for i in active),
                    sum(self.good[i] for i in active), sum(self.exposure[i] for i in active))
        eligible = [c for c in self.test_queue if not self._locked_valves_for_combo_locked(c)
                    and all(not b or (self.low_since[VALVE_KEYS[i]] is not None and
                            now-self.low_since[VALVE_KEYS[i]]>=LOW_STABLE_SECONDS)
                            for i,b in enumerate(c[1:]))
                    and self._pulse_length(c) >= 3]
        return min(eligible, key=priority, default=None)

    def _start_adaptive_case(self, combo, now):
        self.test_queue.remove(combo)
        self.duration = self._pulse_length(combo)
        self._phase(combo, now)

    def _end_pulse(self, now, reason):
        previous_pwm = self.test_current_combo[0]
        for i,b in enumerate(self.test_current_combo[1:]):
            if b:
                self.last_served[i] = now
                self.exposure[i] += now-self.phase_start
        self.test_completed_count += 1
        i = self.baseline
        if i is not None:
            t = self.crossing
            valid = t is not None and self.first_flow is not None and self.first_flow<=t and self.confirmed is not None
            if valid and self.empty:
                self.times[i] = t
            self.results[f"V{i+1}"] = (f"{t:.2f} s" if valid else "sem medida válida") + (" desde vazio" if self.empty else " desde nível baixo")
            row = [i+1,self.reference,int(self.empty),self.last_low,t,self.first_flow,
                   None if not valid else round(t-self.first_flow,3),
                   None if self.confirmed is None else round(self.confirmed-self.phase_start,3),
                   round(now-self.phase_start,3),int(valid),reason]
            self.baseline = None
        wet = tuple(j for j,valve in enumerate(self.test_current_combo[1:])
                    if valve and self.telemetry[f"level_{j+1}"] == 1)
        if i is None and wet:
            self.wet_pulses += 1
        observe_drain = i is None and wet and (self.wet_pulses-1) % DRAIN_EVERY == 0
        next_case = None
        if i is None and reason == "fim do pulso" and self.confirmed is not None and not observe_drain:
            next_case = self._next_adaptive_case(now)
        if next_case is not None and next_case[1:] == self.test_current_combo[1:]:
            flow_timers = self.bad_since
            self._start_adaptive_case(next_case, now)
            self.bad_since = flow_timers
            reason = "troca de PWM" if self.command[0] != previous_pwm else "repetição da configuração"
        else:
            self._phase(OFF,now,wet if observe_drain else ())
        if i is not None:
            append_rows_to_csv(self.csv_dir/"tempos_iniciais"/self._test_csv_path.name,
                ["valvula","pwm","vazio_confirmado","ultimo_zero_s","primeiro_um_s","primeiro_fluxo_s",
                 "fluxo_ate_metade_s","eco_s","duracao_s","medida_valida","fim"],[row])
        if not self.test_active:
            return
        self.pending_event = reason
        self.test_status += " • " + reason

    def _adaptive_sample(self, values, ts, now):
        combo = self.test_current_combo
        on = bool(combo[0])
        age = now-self.phase_start
        levels = values[11:15]
        match = values[:5] == combo
        i0 = self.baseline
        stage = "individual" if i0 is not None else ("adaptativo" if on else ("drenagem" if self.drain_targets else "transicao"))
        contaminated = any(levels[j] or values[6+j] for j in self.initial_queue)
        if i0 is not None and match:
            if values[6+i0] and self.first_flow is None:
                self.first_flow = round(age,3)
            if self.crossing is None:
                if levels[i0]==1:
                    self.crossing = round(age,3)
                else:
                    self.last_low = round(age,3)
        if match and self.confirmed is None:
            self.confirmed = now
        for i,lvl in enumerate(levels):
            if lvl:
                self.reset_due.add(i)
            self.edges[i] += int(lvl != self.previous[i])
            if not lvl and not self.valve_locked[VALVE_KEYS[i]] and i in self.reset_due:
                self.reset_due.remove(i)
                self.exposure[i] = 0
        self.previous = levels
        reason = ""
        if any(x not in (0,1) for x in levels) or now-self.last_rx_before>2.5:
            reason = "falha de telemetria"
        elif contaminated or (i0 is not None and levels[i0] and not match):
            reason = "condição inicial alterada"
        elif on and self._midpoint_due(now):
            reason = "tempo acima da metade"
        elif not match and (age>=2.5 or self.confirmed is not None):
            reason = "comando divergente"
        elif on and age>=self.duration:
            reason = "fim do pulso"
        elif on and match:
            for i,(v,q) in enumerate(zip(combo,values[5:10])):
                if not v:
                    continue
                if q>0 and i:
                    self.good[i-1] += 1
                if q > 0:
                    self.bad_since.pop(i,None)
                elif now-self.bad_since.setdefault(i,now)>=2:
                    reason = f"sem fluxo no canal {i}"
            if not reason and self.baseline is None:
                for i,v in enumerate(combo[1:]):
                    if not v or levels[i] != 1:
                        self.observed_high_since[i] = None
                        continue
                    start = self.observed_high_since[i]
                    if start is None:
                        self.observed_high_since[i] = now
                    elif now-start >= self.observe:
                        reason = "nível observado após a transição"
        case = self.test_completed_count + int(on)
        if reason:
            if reason in ("falha de telemetria","comando divergente","condição inicial alterada") or not on:
                self._halt(reason)
            else:
                self._end_pulse(now, reason)
        else:
            self.test_current_sample += 1
        self._test_seq += 1
        append_rows_to_csv(self._test_csv_path,
            ["seq","timestamp","elapsed_s",*DEVICE_NAMES,"caso","alvo","confirmado","fase_s","evento","etapa"],
            [[self._test_seq,ts,round(now-self._test_run_start_mono,3),*values,case,combo_key(combo),int(match),round(age,3),self.pending_event or reason,stage]])
        self.pending_event = ""
        if self.test_active and not on and match and self._ready(now):
            self._advance_off(now)


    def _send_current_command_locked(self) -> bool:
        sock = self._sock
        if sock is None:
            return False
        payload = struct.pack(PACKET_FMT, *self.command)
        try:
            sock.sendall(payload)
            return True
        except OSError:
            return False

    def _send_actuators_locked(self, combo: tuple[int, int, int, int, int]) -> bool:
        pump, v1, v2, v3, v4 = combo
        self.command[ACTUATORS["water_pump"]] = pump if any((v1,v2,v3,v4)) else 0
        self.command[ACTUATORS["valve_1"]] = v1
        self.command[ACTUATORS["valve_2"]] = v2
        self.command[ACTUATORS["valve_3"]] = v3
        self.command[ACTUATORS["valve_4"]] = v4
        return self._send_current_command_locked()

    def _locked_valves_for_combo_locked(self, combo: tuple[int, int, int, int, int]) -> list[str]:
        _, v1, v2, v3, v4 = combo
        requested = (v1, v2, v3, v4)
        return [k for k, req in zip(VALVE_KEYS, requested) if req == 1 and self.valve_locked[k]]

    def start_recording(self) -> str:
        with self._lock:
            if self.recording and self.csv_path is not None:
                return str(self.csv_path)

            self.csv_dir.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            self.csv_path = self.csv_dir / f"telemetry_{timestamp}.csv"
            self._csv_file = self.csv_path.open("w", newline="", encoding="utf-8")
            self._csv_writer = csv.writer(self._csv_file)
            self._csv_writer.writerow(["seq", "timestamp", "elapsed_s", *DEVICE_NAMES])
            self._csv_file.flush()
            self.sample_count = 0
            self._start_mono = time.monotonic()
            self.recording = True
            return str(self.csv_path)

    def stop_recording(self) -> None:
        with self._lock:
            self.recording = False
            if self._csv_file is not None:
                try:
                    self._csv_file.flush()
                    self._csv_file.close()
                except OSError:
                    pass
                self._csv_file = None
                self._csv_writer = None

    def stop_test(self) -> tuple[bool, str]:
        with self._lock:
            ok = self._halt("Parada solicitada")
            return ok, self.test_status


    def stop(self) -> None:
        self._stop.set()
        self.stop_test()
        self.stop_recording()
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
                sock.settimeout(2.5)
                with self._lock:
                    self._sock = sock
                    self.connected = True
                    if not self._send_actuators_locked(OFF):
                        raise OSError("Falha na parada inicial")

                while not self._stop.is_set():
                    raw = self._recv_exact(sock, PACKET_SIZE)
                    if raw is None:
                        break
                    values = struct.unpack(PACKET_FMT, raw)
                    ts = datetime.now().isoformat(timespec="milliseconds")
                    now_mono = time.monotonic()
                    with self._lock:
                        for name, val in zip(DEVICE_NAMES, values):
                            self.telemetry[name] = val

                        self._update_level_timers_locked(now_mono)
                        self.last_rx_before, self.last_rx = self.last_rx, now_mono
                        if self.test_active:
                            self._adaptive_sample(values, ts, now_mono)
                        else:
                            self._enforce_safeguard_locked(now_mono)

                        if self.recording and self._csv_writer is not None and self._csv_file is not None:
                            self.sample_count += 1
                            elapsed = round(now_mono - self._start_mono, 3)
                            self._csv_writer.writerow([self.sample_count, ts, elapsed, *values])
                            self._csv_file.flush()


            except OSError:
                pass
            finally:
                with self._lock:
                    self.connected = False
                    if self.test_active or any(self.command[:5]):
                        self._halt("Conexão perdida • verifique a bancada")
                    self._sock = None
                    self.last_rx = float("-inf")
                    self.low_since = dict.fromkeys(VALVE_KEYS)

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
            if value != 0 and not PWM_MIN <= value <= 255:
                return False, "Use PWM 0 ou de 130 a 255."
        else:
            if value not in (0, 1):
                return False, f"{device} deve ser 0 ou 1."

        idx = ACTUATORS[device]
        with self._lock:
            if self.test_active:
                return False, "Pare o teste automático antes de enviar comandos manuais."

            cmd = self.command[:5]
            cmd[idx] = value
            if device=="water_pump" and value and not any(cmd[1:]):
                return False, "Abra primeiro uma válvula."
            if not any(cmd[1:]):
                cmd[0] = 0
            if any(cmd) and (not self._ready(time.monotonic()) or self._locked_valves_for_combo_locked(cmd)):
                return False, "Nível alto ou telemetria indisponível."
            if not self._send_actuators_locked(cmd):
                self._halt("Erro de envio")
                return False, self.test_status
            return True, "OK"


    def get_snapshot(self) -> dict:
        now_mono = time.monotonic()
        with self._lock:
            combo = self.test_current_combo
            level_high_timers = {}
            for k in VALVE_KEYS:
                high_since = self.level_high_since[k]
                level_high_timers[k] = round(now_mono - high_since, 1) if high_since is not None else 0.0

            return {
                "connected": self.connected,
                "telemetry": dict(self.telemetry),
                "command": {name: self.command[idx] for name, idx in ACTUATORS.items()},
                "safeguard": {
                    "max_high_seconds": LEVEL_MAX_HIGH_SECONDS,
                    "locked": dict(self.valve_locked),
                    "level_high_seconds": level_high_timers,
                    "low_seconds": {k: round(now_mono-t,1) if t is not None else 0
                                    for k,t in self.low_since.items()},
                },
                "recording": self.recording,
                "csv_file": str(self.csv_path) if self.csv_path is not None else "",
                "sample_count": self.sample_count,
                "test": {
                    "active": self.test_active,
                    "results": dict(getattr(self,"results",{})),
                    "status": self.test_status,
                    "csv_file": str(self._test_csv_path) if self._test_csv_path is not None else "",
                    "completed": self.test_completed_count,
                    "total": self.test_total,
                    "current_sample": self.test_current_sample,
                    "samples_total": self._test_seq,
                    "phase_seconds": round(max(0,now_mono-self.phase_start),1) if self.test_active else 0,
                    "pulse_limit": self.duration if combo and combo[0] else None,
                    "current_combo": (
                        {
                            "water_pump": combo[0],
                            "valve_1": combo[1],
                            "valve_2": combo[2],
                            "valve_3": combo[3],
                            "valve_4": combo[4],
                        }
                        if combo is not None
                        else None
                    ),
                },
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
  .sub { font-size: .78rem; margin-top: 6px; color: #94a3b8; }
  .locked-txt { color: #f87171; font-weight: 600; }
  .row { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
  input[type="range"] { flex: 1; min-width: 180px; }
  input[type="number"] { width: 90px; padding: 9px 10px; border-radius: 8px; border: 1px solid #475569; background: #0f172a; color: #e2e8f0; font-size: .95rem; }
  button { border: none; border-radius: 8px; padding: 10px 14px; font-weight: 600; cursor: pointer; font-size: .95rem; }
  button:disabled { opacity: .45; cursor: not-allowed; }
  .btn-on { background: #16a34a; color: #fff; }
  .btn-off { background: #334155; color: #e2e8f0; }
  .btn-primary { background: #2563eb; color: #fff; }
  .btn-stop { background: #dc2626; color: #fff; }
  .lvl-ok { color: #38bdf8; }
  .lvl-empty { color: #64748b; }
  .progress-wrap { width: 100%; height: 10px; background: #0f172a; border-radius: 999px; overflow: hidden; margin-top: 10px; }
  .progress-bar { height: 100%; background: #2563eb; width: 0%; transition: width .2s; }
  .muted { font-size: .9rem; color: #94a3b8; }
  fieldset { border: 1px solid #475569; border-radius: 10px; padding: 14px; margin: 0 0 14px; min-width: 0; }
  legend { color: #e2e8f0; padding: 0 7px; font-weight: 650; }
  .form-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(220px,100%),1fr)); gap: 12px; }
  .field { display: grid; align-content: start; gap: 5px; }
  .field input, .field select { padding: 8px; border: 1px solid #64748b; border-radius: 7px; background: #0f172a; color: #f1f5f9; width: 100%; }
  .cases { display: flex; flex-wrap: wrap; gap: 8px; margin: 8px 0; }
  .cases label { border: 1px solid #475569; border-radius: 8px; padding: 5px 9px; }
  details { margin-top: 12px; }
  summary { cursor: pointer; }
  #feedback { color: #fca5a5; }
  #testFile { overflow-wrap: anywhere; }
</style>
</head>
<body>
  <header>
    <h1>Controle Bomba de Água</h1>
    <span id="status" class="badge offline">Desconectado</span>
  </header>

  <section class="card">
    <h2>Nova coleta adaptativa</h2>
    <p class="muted">Cada execução começa com uma fila nova. O nível e o fluxo determinam quanto tempo cada caso dura.</p>
    <fieldset id="settings">
      <legend>Configuração do ensaio</legend>
      <div class="field"><strong>Válvulas abertas em cada caso</strong>
        <span class="muted">Cada opção é uma configuração. As opções com mais de uma válvula abrem juntas.</span>
      </div>
      <div class="cases" id="cases"></div>
      <div class="form-grid">
        <label class="field">Potências da bomba (PWM)
          <input id="pwm" value="130 150 200 255">
          <small class="muted">Separe por espaços. Cada valor de 130 a 255 será combinado com as opções marcadas.</small>
        </label>
        <label class="field">Repetições por combinação
          <input id="cycles" type="number" min="1" max="10" value="1">
          <small class="muted">A ordem depende dos sensores e dos casos ainda pendentes.</small>
        </label>
      </div>
      <details>
        <summary>Tempos e medição individual</summary>
        <div class="form-grid">
          <label class="field">Tempo máximo por pulso (s)
            <input id="seconds" type="number" min="3" max="30" value="20">
            <small class="muted">Define o teto de tempo. O pulso pode encerrar antes por nível, ausência de fluxo ou proteção.</small>
          </label>
          <label class="field">Observação após atingir o sensor (s)
            <input id="observe" type="number" min="1" max="8" value="4">
            <small class="muted">Tempo para coletar acima da metade. A proteção limita a alimentação a 8 s após a subida.</small>
          </label>
          <label class="field">Medição individual de subida
            <select id="initial"><option value="skip">Pular medição individual</option><option value="start">Medir antes da coleta</option><option value="only">Executar somente a medição</option></select>
            <small class="muted">Mede quanto cada balde leva para atingir o sensor com uma válvula aberta por vez.</small>
          </label>
        </div>
        <div id="individualFields" hidden>
          <div class="form-grid">
            <label class="field">PWM da medição individual <input id="reference" type="number" value="200" min="130" max="255"></label>
            <label class="field">Limite por balde (s) <input id="limit" type="number" value="15" min="3" max="30"></label>
          </div>
          <label><input type="checkbox" id="empty"> Confirmei visualmente que os baldes selecionados estão vazios</label>
        </div>
      </details>
    </fieldset>
    <div class="row">
      <button id="adapt" class="btn-primary" onclick="adaptive()" disabled>Iniciar nova coleta</button>
      <button id="btnStopTest" class="btn-stop" onclick="stopTest()" disabled>Parar tudo</button>
    </div>
    <p id="feedback" role="status"></p>
    <strong id="testStatus" role="status">Nenhum teste em execução</strong>
    <div id="testDetail" class="muted"></div>
    <div id="testCount" class="muted"></div>
    <div class="progress-wrap"><div id="testBar" class="progress-bar"></div></div>
    <p id="results"></p>
    <div id="testFile" class="muted"></div>
  </section>

  <section class="card">
    <h2>Gravação CSV Manual</h2>
    <div class="row">
      <button id="recBtn" class="btn-on" onclick="toggleRecording()">Iniciar gravação</button>
      <span id="recInfo" class="muted">Gravação parada</span>
    </div>
  </section>

  <section class="card">
    <h2>Bomba (PWM 0–255)</h2>
    <div class="row">
      <input id="pumpSlider" type="range" min="0" max="255" value="0">
      <strong id="pumpVal" style="min-width: 48px; text-align: right;">0</strong>
      <button id="pumpStopBtn" class="btn-stop" onclick="setPump(0)">Desligar</button>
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
async function adaptive(){
  const body = Object.fromEntries(['pwm','cycles','seconds','observe','reference','limit'].map(k=>[k,document.getElementById(k).value]));
  body.masks = [...document.querySelectorAll('#cases input:checked')].map(el=>el.value).join(' ');
  body.initial = document.getElementById('initial').value !== 'skip';
  body.only = document.getElementById('initial').value === 'only';
  body.empty = document.getElementById('empty').checked;
  const feedback = document.getElementById('feedback');
  feedback.textContent = '';
  if (!body.masks) { feedback.textContent = 'Selecione pelo menos uma configuração de válvulas.'; return; }
  try {
    const r = await fetch('/api/test/adaptive',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    if(!r.ok) feedback.textContent = (await r.json()).message;
    await refresh();
  } catch (_) { feedback.textContent = 'Falha ao comunicar com o painel.'; }
}
  const VALVE_KEYS = ["valve_1", "valve_2", "valve_3", "valve_4"];
  const FLUX_KEYS = ["flux_main", "flux_1", "flux_2", "flux_3", "flux_4"];
  const LEVEL_KEYS = ["level_main", "level_1", "level_2", "level_3", "level_4"];

  const commandState = { water_pump: 0, valve_1: 0, valve_2: 0, valve_3: 0, valve_4: 0 };
  const safeguardState = {
    max_high_seconds: 8,
    locked: { valve_1: false, valve_2: false, valve_3: false, valve_4: false },
    level_high_seconds: { valve_1: 0, valve_2: 0, valve_3: 0, valve_4: 0 }
  };

  const pumpSlider = document.getElementById("pumpSlider");
  const pumpVal = document.getElementById("pumpVal");
  const pumpStopBtn = document.getElementById("pumpStopBtn");
  const recBtn = document.getElementById("recBtn");
  const recInfo = document.getElementById("recInfo");
  const btnStopTest = document.getElementById("btnStopTest");
  const testStatusEl = document.getElementById("testStatus");
  const testDetailEl = document.getElementById("testDetail");
  const testBarEl = document.getElementById("testBar");

  let draggingPump = false;
  let isRecording = false;
  let isTestActive = false;

  async function toggleRecording() {
    await fetch("/api/recording", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ recording: !isRecording })
    });
    refresh();
  }

  async function stopTest() {
    await fetch("/api/test/stop", { method: "POST" });
    refresh();
  }

  async function sendCmd(device, value) {
    if (isTestActive) return;
    commandState[device] = value;
    await fetch("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ device, value })
    });
    refresh();
  }

  function setPump(val) {
    if (isTestActive) return;
    val = Number(val);
    if (val > 0 && val < 130) val = 130;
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
    pumpSlider.disabled = isTestActive;
    pumpStopBtn.disabled = isTestActive;
    document.getElementById("valves").innerHTML = VALVE_KEYS.map((k, idx) => {
      const on = commandState[k] === 1;
      const locked = Boolean(safeguardState.locked[k]);
      const secs = Number(safeguardState.level_high_seconds[k] || 0).toFixed(1);
      const subText = isTestActive
        ? (locked
            ? `<div class="sub locked-txt">Novo pulso bloqueado • ${secs}s desde a subida</div>`
            : (secs > 0 ? `<div class="sub">level_${idx + 1} alto: ${secs}s / ${safeguardState.max_high_seconds}s</div>` : `<div class="sub">Livre</div>`))
        : "";
      return `<div class="item">
        <div class="label">${k}</div>
        <button class="${on ? "btn-on" : "btn-off"}" ${isTestActive ? "disabled" : ""} onclick="sendCmd('${k}', ${on ? 0 : 1})">
          ${on ? "ABERTA (1)" : "FECHADA (0)"}
        </button>
        ${subText}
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

      if (data.safeguard) {
        safeguardState.max_high_seconds = data.safeguard.max_high_seconds;
        safeguardState.locked = data.safeguard.locked;
        safeguardState.level_high_seconds = data.safeguard.level_high_seconds;
      }

      // Test state
      const t = data.test;
      document.getElementById('results').textContent = Object.entries(t.results||{}).map(([k,v])=>k+' '+v).join(' • ');
      isTestActive = Boolean(t.active);
      document.getElementById('adapt').disabled = isTestActive || !data.connected;
      document.getElementById('settings').disabled = isTestActive;
      btnStopTest.disabled = !data.connected;
      testStatusEl.textContent = t.status;
      const c = t.current_combo;
      const open = c ? VALVE_KEYS.filter(k=>c[k]).map(k=>'V'+k.slice(-1)).join(', ') : '';
      testDetailEl.textContent = c
        ? `PWM ${c.water_pump} · ${open || 'Tudo fechado'} · ${t.phase_seconds}s na fase${t.pulse_limit ? ' / '+t.pulse_limit+'s de teto' : ''}`
        : '';
      document.getElementById('testCount').textContent = t.total
        ? `${t.completed} de ${t.total} casos executados · ${t.samples_total} leituras no CSV` : '';
      document.getElementById('testFile').textContent = t.csv_file;
      testBarEl.style.width = (t.total ? 100*t.completed/t.total : 0)+'%';

      // Manual recording
      isRecording = Boolean(data.recording);
      recBtn.textContent = isRecording ? "Parar gravação" : "Iniciar gravação";
      recBtn.className = isRecording ? "btn-stop" : "btn-on";
      if (isRecording) {
        recInfo.textContent = `Gravando em ${data.csv_file} (${data.sample_count} amostras)`;
      } else if (data.csv_file) {
        recInfo.textContent = `Parado — último arquivo: ${data.csv_file} (${data.sample_count} amostras)`;
      } else {
        recInfo.textContent = "Gravação parada";
      }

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
          <div class="label">${k} ${k==="level_main"?"":(hasLiquid?data.safeguard.level_high_seconds:data.safeguard.low_seconds)[k.replace("level","valve")]+" s"}</div>
          <div class="value ${hasLiquid ? "lvl-ok" : "lvl-empty"}">${k==="level_main" ? Number(hasLiquid) : (hasLiquid ? "NA METADE OU ACIMA" : "ABAIXO DA METADE")}</div>
        </div>`;
      }).join("");
    } catch (_) {}
  }

  const masks = Array.from({length:15},(_,i)=>(i+1).toString(2).padStart(4,'0'));
  const valvesFor = mask => [...mask].flatMap((bit,i)=>bit==='1' ? ['V'+(i+1)] : []);
  masks.sort((a,b)=>valvesFor(a).length-valvesFor(b).length || b.localeCompare(a));
  document.getElementById('cases').innerHTML = masks.map(mask=>`<label><input type="checkbox" value="${mask}" ${valvesFor(mask).length===1?'checked':''}> ${valvesFor(mask).join(' + ')}</label>`).join('');
  const individual = document.getElementById('initial');
  function updateIndividual() {
    document.getElementById('individualFields').hidden = individual.value === 'skip';
  }
  individual.addEventListener('change', updateIndividual);
  updateIndividual();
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
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
            if self.path == "/api/test/adaptive":
                try:
                    ok,msg = bridge.start_adaptive(json.loads(raw_body))
                except ValueError:
                    ok,msg = False,"JSON inválido"
                self._send_json(200 if ok else 400, {"ok":ok,"message":msg})
                return
            if self.path == "/api/test/stop":
                ok, msg = bridge.stop_test()
                self._send_json(200 if ok else 400, {"ok": ok, "message": msg})
                return

            if self.path == "/api/recording":
                try:
                    body = json.loads(raw_body)
                    should_record = bool(body["recording"])
                except (ValueError, KeyError, TypeError):
                    self._send_json(400, {"ok": False, "error": "Payload inválido."})
                    return

                if should_record:
                    path = bridge.start_recording()
                    self._send_json(200, {"ok": True, "recording": True, "csv_file": path})
                else:
                    bridge.stop_recording()
                    self._send_json(200, {"ok": True, "recording": False})
                return

            if self.path != "/api/command":
                self.send_error(404)
                return

            try:
                body = json.loads(raw_body)
                device = str(body["device"])
                value = int(body["value"])
            except (ValueError, KeyError, TypeError):
                self._send_json(400, {"ok": False, "error": "Payload inválido."})
                return

            ok, msg = bridge.send_command(device, value)
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg})

    return Handler


def main() -> None:
    bridge = ESPBridge(ESP_HOST, ESP_PORT, CSV_DIR)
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
