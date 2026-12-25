# Thread Sensor PoC (M5Stack NanoC6)

Minimal PlatformIO C++ monorepo for an OpenThread multi-hop mesh PoC using M5Stack NanoC6 (ESP32-C6) boards:

- **`hub/`** — Central OpenThread Leader/Router. Listens on UDP port `5050`, streams newline-delimited JSON to USB Serial (`115200`), logs a 60 s hub heartbeat, and persists all records to on-chip **LittleFS** (~1.9 MB using `no_ota.csv`, rotating `/cur.jsonl` → `/prev.jsonl` at 850 KB). Supports `DUMP`, `STATUS`, and `CLEAR` commands over USB Serial.
- **`sensor/`** — OpenThread Router-Eligible (FTD) sensor node reading an **AHT20** (`0x38` on Grove I2C: SDA=GPIO2, SCL=GPIO1) every 15 s (with I2C auto-recovery and a 30 s hardware watchdog) and sending sensor + health telemetry to the hub. Keeps the blue LED (`GPIO 7`) solidly on and the RGB LED (`GPIO 20`, power enable `GPIO 19`) at full white to keep USB powerbanks awake.
- **`shared/`** — Shared Thread credentials, timings, and pin constants (`thread_config.hpp`).
- **`tools/pull_logs.py`** — Pulls the stored overnight log from the hub over USB Serial, saves it to `logs/`, and prints a diagnostic summary.
- **`tools/view_logs.py`** — Zero-dependency log inspector that prints a per-session CLI summary and generates an interactive offline HTML dashboard (`logs/<name>.html`) with temperature, humidity, RSSI, neighbor count, CPU temp charts, and a dropout/reboot events table.

## Build & Flash

```bash
# Hub
cd hub
pio run -t upload --upload-port /dev/ttyACM0

# Sensor node(s) — same binary works on all sensor boards (ID derived from EUI-64)
cd ../sensor
pio run -t upload --upload-port /dev/ttyACM1
```

## Overnight Run & Pulling Logs Tomorrow

1. Power the hub from any USB power supply and the sensor(s) from USB powerbanks.
2. Tomorrow, plug the hub back into your PC and run:

```bash
~/.platformio/penv/bin/python tools/pull_logs.py /dev/ttyACM0
```

Add `--clear` to wipe flash after downloading, or `--status` to inspect flash usage.
