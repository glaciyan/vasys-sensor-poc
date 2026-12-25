#include <Arduino.h>
#include <LittleFS.h>
#include <OThread.h>
#include <OThreadUDP.h>
#include <esp_task_wdt.h>

#include "sys_utils.hpp"
#include "thread_config.hpp"
#include "thread_mesh.hpp"

namespace {

constexpr const char* kCurLogPath  = "/cur.jsonl";
constexpr const char* kPrevLogPath = "/prev.jsonl";

OThreadUDP udp;
bool fsReady = false;
uint32_t rxCount = 0;
uint32_t lastHeartbeatMs = 0;
String cmdLine;

void blinkLed(uint16_t ms = 30) {
    digitalWrite(thread_cfg::kBlueLedPin, HIGH);
    delay(ms);
    digitalWrite(thread_cfg::kBlueLedPin, LOW);
}

size_t fileSize(const char* path) {
    if (!fsReady || !LittleFS.exists(path)) {
        return 0;
    }
    File f = LittleFS.open(path, FILE_READ);
    if (!f) {
        return 0;
    }
    const size_t sz = f.size();
    f.close();
    return sz;
}

void appendLogLine(const char* line) {
    if (!fsReady) {
        return;
    }

    // Rotate cur -> prev once cur reaches the size cap
    if (fileSize(kCurLogPath) >= thread_cfg::kMaxLogFileBytes) {
        if (LittleFS.exists(kPrevLogPath)) {
            LittleFS.remove(kPrevLogPath);
        }
        LittleFS.rename(kCurLogPath, kPrevLogPath);
    }

    File f = LittleFS.open(kCurLogPath, FILE_APPEND);
    if (f) {
        f.println(line);
        f.flush();
        f.close();
    }
}

void emitAndLog(const char* line) {
    Serial.println(line);
    appendLogLine(line);
}

void streamFileToSerial(const char* path) {
    if (!fsReady || !LittleFS.exists(path)) {
        return;
    }
    File f = LittleFS.open(path, FILE_READ);
    if (!f) {
        return;
    }
    uint8_t buf[256];
    while (f.available()) {
        size_t n = f.read(buf, sizeof(buf));
        if (n > 0) {
            Serial.write(buf, n);
            delay(1); // Pace USB-Serial TX so large dumps don't overrun host RX buffer
        }
        esp_task_wdt_reset();
    }
    f.close();
}

void printStatus() {
    Serial.printf(
        "{\"event\":\"hub_status\",\"uptime_s\":%lu,\"cpu_c\":%.1f,\"heap\":%lu,"
        "\"role\":\"%s\",\"rloc16\":\"0x%04x\",\"neighbors\":%u,\"rx_count\":%lu,"
        "\"fs_ok\":%s,\"cur_bytes\":%lu,\"prev_bytes\":%lu,\"fs_used\":%lu,\"fs_total\":%lu}\n",
        static_cast<unsigned long>(millis() / 1000),
        temperatureRead(),
        static_cast<unsigned long>(ESP.getFreeHeap()),
        OThread.otGetStringDeviceRole(),
        OThread.getRloc16(),
        static_cast<unsigned>(thread_mesh::countNeighbors()),
        static_cast<unsigned long>(rxCount),
        fsReady ? "true" : "false",
        static_cast<unsigned long>(fileSize(kCurLogPath)),
        static_cast<unsigned long>(fileSize(kPrevLogPath)),
        static_cast<unsigned long>(fsReady ? LittleFS.usedBytes() : 0),
        static_cast<unsigned long>(fsReady ? LittleFS.totalBytes() : 0)
    );
}

void handleSerialCommand(String cmd) {
    cmd.trim();
    cmd.toUpperCase();
    if (cmd.isEmpty()) {
        return;
    }

    if (cmd == "DUMP") {
        Serial.println("---LOG_BEGIN---");
        streamFileToSerial(kPrevLogPath);
        streamFileToSerial(kCurLogPath);
        Serial.println("---LOG_END---");
    } else if (cmd == "CLEAR") {
        if (fsReady) {
            LittleFS.remove(kPrevLogPath);
            LittleFS.remove(kCurLogPath);
        }
        Serial.println(R"({"event":"log_cleared"})");
    } else if (cmd == "STATUS") {
        printStatus();
    } else {
        Serial.println(R"({"event":"hub_help","commands":["DUMP","STATUS","CLEAR"]})");
    }
}

void pollSerialCommands() {
    while (Serial.available()) {
        char c = static_cast<char>(Serial.read());
        if (c == '\n' || c == '\r') {
            if (!cmdLine.isEmpty()) {
                handleSerialCommand(cmdLine);
                cmdLine = "";
            }
        } else if (cmdLine.length() < 32) {
            cmdLine += c;
        }
    }
}

void logHeartbeat() {
    char line[256];
    snprintf(
        line, sizeof(line),
        "{\"event\":\"hub_heartbeat\",\"uptime_s\":%lu,\"cpu_c\":%.1f,\"heap\":%lu,"
        "\"role\":\"%s\",\"neighbors\":%u,\"rx_count\":%lu,\"fs_used\":%lu,\"fs_total\":%lu}",
        static_cast<unsigned long>(millis() / 1000),
        temperatureRead(),
        static_cast<unsigned long>(ESP.getFreeHeap()),
        OThread.otGetStringDeviceRole(),
        static_cast<unsigned>(thread_mesh::countNeighbors()),
        static_cast<unsigned long>(rxCount),
        static_cast<unsigned long>(fsReady ? LittleFS.usedBytes() : 0),
        static_cast<unsigned long>(fsReady ? LittleFS.totalBytes() : 0)
    );
    emitAndLog(line);
}

} // namespace

void setup() {
    pinMode(thread_cfg::kBlueLedPin, OUTPUT);
    digitalWrite(thread_cfg::kBlueLedPin, LOW);

    Serial.begin(115200);
    delay(500);

    fsReady = LittleFS.begin(true);
    thread_mesh::start(200); // High leader weight so the hub is preferred as Leader

    const bool attached = OThread.waitForAttach(15000);
    IPAddress group;
    group.fromString(thread_cfg::kTelemetryGroup);
    const bool udpOk = udp.beginMulticast(group, thread_cfg::kTelemetryPort);

    char bootLine[256];
    snprintf(
        bootLine, sizeof(bootLine),
        "{\"event\":\"hub_boot\",\"reset\":\"%s\",\"attached\":%s,\"udp_ok\":%s,"
        "\"role\":\"%s\",\"rloc16\":\"0x%04x\",\"fs_ok\":%s,\"fs_used\":%lu,\"fs_total\":%lu}",
        sys_utils::resetReasonStr(),
        attached ? "true" : "false",
        udpOk ? "true" : "false",
        OThread.otGetStringDeviceRole(),
        OThread.getRloc16(),
        fsReady ? "true" : "false",
        static_cast<unsigned long>(fsReady ? LittleFS.usedBytes() : 0),
        static_cast<unsigned long>(fsReady ? LittleFS.totalBytes() : 0)
    );
    emitAndLog(bootLine);

    sys_utils::initWatchdog(thread_cfg::kWatchdogTimeoutMs);
    lastHeartbeatMs = millis();
    blinkLed(150);
}

void loop() {
    esp_task_wdt_reset();
    pollSerialCommands();

    while (int packetSize = udp.parsePacket()) {
        char raw[480];
        const int maxLen = static_cast<int>(sizeof(raw)) - 1;
        const int len = udp.read(raw, packetSize < maxLen ? packetSize : maxLen);
        if (len > 0) {
            raw[len] = '\0';
            rxCount++;

            // Inject hub uptime (hub_s) into incoming JSON objects for timeline correlation
            char stamped[512];
            if (raw[0] == '{') {
                snprintf(stamped, sizeof(stamped), "{\"hub_s\":%lu,%s",
                         static_cast<unsigned long>(millis() / 1000), raw + 1);
                emitAndLog(stamped);
            } else {
                emitAndLog(raw);
            }
            blinkLed();
        }
        esp_task_wdt_reset();
    }

    if (millis() - lastHeartbeatMs >= thread_cfg::kHubHeartbeatIntervalMs) {
        lastHeartbeatMs = millis();
        logHeartbeat();
    }

    delay(10);
}
