# TODO

## Critical (Build & Core Logic)

- [x] **Fix compile error and zero-overwrite bug in `Flux::loopFlowSensor()`** (`src/sensors.cpp`)
  - Removed the bare `return;` and internal interval check; `Flux::loopFlowSensor()` is now driven by the `delay_loop` timer in `src/main.cpp`.

- [x] **Add `millis()`-based rate limiting in `loop()`** (`src/main.cpp`, `src/sensors.cpp`, `src/wifi_connection.cpp`)
  - [x] Poll `Level::loopLevelSensor()` on a timer (`delay_loop = 200` ms in `src/main.cpp`).
  - [x] Throttle `communicate()` TCP sends and `Count` Serial logs (`delay_loop = 200` ms).
  - [x] Throttle `"No Clients appeared"` Serial logging — `connect_client()` currently runs **before** the `if (millis() - tempo < delay_loop)` check in `src/main.cpp`, so it still spams Serial when no client is connected.

## ESP32 & Hardware Safety

- [ ] **Set safe initial output states for pump and valves** (`src/main.cpp`)
  - Explicitly `digitalWrite` `WATER_PUMP` and `VALVE_1..4` to their OFF state in `setup()` (verify whether your relay module is active-LOW or active-HIGH).

- [-] **Replace `noInterrupts()`/`interrupts()` in `Flux::takeFlowSnapshot()`** (`src/sensors.cpp`)
  - On dual-core ESP32, `noInterrupts()` only masks interrupts on the current core, and `millis()` shouldn't be called while interrupts are disabled.
  - Use a `portMUX_TYPE` critical section (`portENTER_CRITICAL` / `portEXIT_CRITICAL`), `std::atomic<uint32_t>`, or a direct 32-bit aligned read (since `loop()` only reads `flowPulseCount` and never resets it).

- [/] **Verify wiring on input-only flow pins (`FLUX_1..4`: GPIO 34, 35, 36, 39)**
  - Confirm external pull-up resistors are present if the flow sensors are open-collector (these pins have no internal pull-ups).
  - Confirm signal voltage is 3.3V-safe (use a voltage divider/level shifter if sensors output 5V).

- [/] **Confirm flow data units with the TCP receiver** (`src/sensors.cpp`)
  - `Flux::loopFlowSensor()` now sends raw `pulses` per `delay_loop` (200 ms). Make sure the receiver expects pulse counts per 200 ms (or switch to a scaled integer like mL/min).

## Cleanup & Optional Improvements

- [x] **Add `#pragma once` to `include/sensors.h`**.
- [ ] **Remove unused `include/config.h`** (defines `FLOW_PIN 4`, which conflicts with `WATER_PUMP 4`).
- [ ] **Remove deprecated `format_send_data`** from `src/data.cpp` *(already removed from `include/data.h`)*.
- [ ] **Clean up unused variables/constants**:
  - `FLOW_REPORT_INTERVAL_MS` in `include/sensors.h` (no longer used).
  - `is_client_connected` in `src/main.cpp` (remove or use it to log disconnect events).
  - `sent_bytes` in `src/wifi_connection.cpp` (check `sent_bytes != data_size` to catch partial sends/disconnects).
- [ ] *(Optional)* **Simplify flow ISRs with `attachInterruptArg()`** (`include/sensors.h`, `src/sensors.cpp`, `src/main.cpp`) to replace the 5 global `flowPulseCount*` variables and 5 `onFlowPulseHandler*` functions with a single shared ISR.
- [ ] *(Optional)* **Add WiFi reconnect logic** in `loop()` (`src/main.cpp` / `src/wifi_connection.cpp`) in case the WiFi connection drops after `setup()`.
