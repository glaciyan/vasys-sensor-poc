#!/usr/bin/env python3
"""Pull stored overnight JSONL logs from the NanoC6 Thread hub over USB Serial.

Usage:
    python3 tools/pull_logs.py /dev/ttyACM0
    python3 tools/pull_logs.py /dev/ttyACM0 --clear
    python3 tools/pull_logs.py /dev/ttyACM0 --status
"""

import argparse
import datetime as dt
import json
from pathlib import Path
import sys
import time

try:
    import serial
except ImportError:
    print(
        "pyserial is required. Run with PlatformIO's Python:\n"
        "  ~/.platformio/penv/bin/python tools/pull_logs.py /dev/ttyACM0",
        file=sys.stderr,
    )
    sys.exit(1)


def send_cmd(ser: serial.Serial, cmd: str) -> None:
    ser.reset_input_buffer()
    ser.write((cmd + "\n").encode("ascii"))
    ser.flush()


def cmd_status(ser: serial.Serial) -> None:
    send_cmd(ser, "STATUS")
    deadline = time.time() + 3.0
    while time.time() < deadline:
        line = ser.readline().decode("utf-8", errors="replace").strip()
        if '"hub_status"' in line:
            print(line)
            return
    print("Timed out waiting for STATUS response.", file=sys.stderr)
    sys.exit(1)


def cmd_clear(ser: serial.Serial) -> None:
    send_cmd(ser, "CLEAR")
    deadline = time.time() + 5.0
    while time.time() < deadline:
        line = ser.readline().decode("utf-8", errors="replace").strip()
        if '"log_cleared"' in line:
            print(line)
            return
    print("Timed out waiting for CLEAR confirmation.", file=sys.stderr)
    sys.exit(1)


def summarize(lines: list[str]) -> None:
    hub_boots = 0
    hub_heartbeats = 0
    sensors: dict[str, dict] = {}
    parse_errors = 0

    for raw in lines:
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            parse_errors += 1
            continue

        ev = obj.get("event")
        if ev == "hub_boot":
            hub_boots += 1
        elif ev == "hub_heartbeat":
            hub_heartbeats += 1
        elif "id" in obj:
            nid = obj["id"]
            st = sensors.setdefault(
                nid,
                {
                    "count": 0,
                    "aht_err": 0,
                    "missed": 0,
                    "reboots": 0,
                    "last_seq": None,
                    "temps": [],
                    "rhs": [],
                    "cpus": [],
                    "rssis": [],
                    "max_retry": 0,
                    "max_err": 0,
                },
            )
            st["count"] += 1
            if not obj.get("aht_ok", True):
                st["aht_err"] += 1
            if obj.get("temp_c") is not None:
                st["temps"].append(obj["temp_c"])
            if obj.get("rh") is not None:
                st["rhs"].append(obj["rh"])
            if obj.get("cpu_c") is not None:
                st["cpus"].append(obj["cpu_c"])
            if obj.get("rssi") is not None:
                st["rssis"].append(obj["rssi"])
            st["max_retry"] = max(st["max_retry"], obj.get("tx_retry", 0))
            st["max_err"] = max(st["max_err"], obj.get("tx_err", 0))

            seq = obj.get("seq")
            if seq is not None and st["last_seq"] is not None:
                if seq <= st["last_seq"]:
                    st["reboots"] += 1
                elif seq > st["last_seq"] + 1:
                    st["missed"] += seq - st["last_seq"] - 1
            st["last_seq"] = seq

    print("\n=== Summary ===")
    print(f"Total lines: {len(lines)} (hub_boots={hub_boots}, heartbeats={hub_heartbeats}, parse_errors={parse_errors})")
    for nid, st in sensors.items():
        t_str = f"{min(st['temps']):.2f}..{max(st['temps']):.2f} C" if st["temps"] else "n/a"
        rh_str = f"{min(st['rhs']):.1f}..{max(st['rhs']):.1f} %" if st["rhs"] else "n/a"
        cpu_str = f"{min(st['cpus']):.1f}..{max(st['cpus']):.1f} C" if st["cpus"] else "n/a"
        rssi_str = f"{min(st['rssis'])}..{max(st['rssis'])} dBm" if st["rssis"] else "n/a"
        print(
            f"  Node {nid}: rx={st['count']} missed={st['missed']} reboots={st['reboots']} "
            f"aht_err={st['aht_err']} | temp={t_str} rh={rh_str} | "
            f"cpu={cpu_str} rssi={rssi_str} tx_retry={st['max_retry']} tx_err={st['max_err']}"
        )


def cmd_dump(ser: serial.Serial, out_path: Path) -> None:
    send_cmd(ser, "DUMP")
    started = False
    lines: list[str] = []
    last_rx = time.time()

    while True:
        raw = ser.readline()
        if not raw:
            if time.time() - last_rx > 10.0:
                print("Timed out waiting for log dump.", file=sys.stderr)
                sys.exit(1)
            continue

        last_rx = time.time()
        line = raw.decode("utf-8", errors="replace").strip()
        if line == "---LOG_BEGIN---":
            started = True
            continue
        if line == "---LOG_END---":
            break
        if started and line:
            lines.append(line)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    print(f"Saved {len(lines)} lines to {out_path}")
    summarize(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Pull LittleFS logs from the NanoC6 Thread hub")
    parser.add_argument("port", nargs="?", default="/dev/ttyACM0", help="Serial port (default: /dev/ttyACM0)")
    parser.add_argument("-o", "--out", type=Path, help="Output .jsonl path")
    parser.add_argument("--status", action="store_true", help="Query hub storage/status only")
    parser.add_argument("--clear", action="store_true", help="Clear flash logs (after dump, or alone with --clear-only)")
    parser.add_argument("--clear-only", action="store_true", help="Clear flash logs without dumping")
    args = parser.parse_args()

    out_path = args.out
    if out_path is None:
        ts = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        out_path = Path(__file__).resolve().parent.parent / "logs" / f"hub_{ts}.jsonl"

    with serial.Serial(args.port, 115200, timeout=0.5) as ser:
        time.sleep(0.3)
        if args.status:
            cmd_status(ser)
            return
        if args.clear_only:
            cmd_clear(ser)
            return
        cmd_dump(ser, out_path)
        if args.clear:
            cmd_clear(ser)


if __name__ == "__main__":
    main()
