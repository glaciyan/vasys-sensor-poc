#include <Arduino.h>
#include <OThread.h>
#include <OThreadUDP.h>
#include <esp_task_wdt.h>

#include "aht20.hpp"
#include "sys_utils.hpp"
#include "thread_config.hpp"
#include "thread_mesh.hpp"

namespace {

OThreadUDP udp;
Aht20 aht(thread_cfg::kI2cSdaPin, thread_cfg::kI2cSclPin, thread_cfg::kAht20Addr);
char nodeId[17] = {0};
uint32_t seq = 0;
uint32_t isolatedSinceMs = 0;

void enablePowerbankLoadLeds() {
    // Keep blue LED fully on and RGB LED at full white so USB powerbanks don't auto-shutoff
    pinMode(thread_cfg::kBlueLedPin, OUTPUT);
    digitalWrite(thread_cfg::kBlueLedPin, HIGH);

    pinMode(thread_cfg::kRgbPowerPin, OUTPUT);
    digitalWrite(thread_cfg::kRgbPowerPin, HIGH);
    delay(5);
    rgbLedWrite(thread_cfg::kRgbLedPin, 255, 255, 255);
}

void rejoinThreadMesh() {
    Serial.printf("{\"event\":\"sensor_rejoin\",\"id\":\"%s\",\"reason\":\"isolated_leader\"}\n", nodeId);
    udp.stop();
    OThread.stop();
    sys_utils::delayWithWdt(300);
    OThread.start();
    esp_task_wdt_reset();
    OThread.waitForAttach(15000);
    esp_task_wdt_reset();
    udp.begin(thread_cfg::kTelemetryPort);
    isolatedSinceMs = 0;
}

} // namespace

void setup() {
    enablePowerbankLoadLeds();

    Serial.begin(115200);
    delay(500);

    const bool ahtFound = aht.begin();
    Serial.printf("{\"event\":\"sensor_boot\",\"aht20_found\":%s,\"reset\":\"%s\"}\n",
                  ahtFound ? "true" : "false", sys_utils::resetReasonStr());

    thread_mesh::start(32); // Lower leader weight than the hub
    thread_mesh::initNodeId(nodeId, sizeof(nodeId));

    if (!OThread.waitForAttach(20000)) {
        Serial.println(R"({"event":"sensor_warn","msg":"waiting_for_hub"})");
    }

    udp.begin(thread_cfg::kTelemetryPort);
    sys_utils::initWatchdog(thread_cfg::kWatchdogTimeoutMs);
}

void loop() {
    esp_task_wdt_reset();

    if (OThread.otGetDeviceRole() < OT_ROLE_CHILD) {
        Serial.printf("{\"event\":\"sensor_status\",\"id\":\"%s\",\"role\":\"%s\",\"aht20_found\":%s}\n",
                      nodeId, OThread.otGetStringDeviceRole(), aht.isReady() ? "true" : "false");
        sys_utils::delayWithWdt(2000);
        return;
    }

    Aht20::Reading reading{};
    const bool ahtOk = aht.read(reading);
    const float cpuC = temperatureRead();
    const thread_mesh::LinkHealth link = thread_mesh::readLinkHealth();
    const ot_device_role_t role = OThread.otGetDeviceRole();

    // If this sensor split into an isolated 1-node Leader partition, force an active re-scan
    if (role == OT_ROLE_LEADER && link.neighbors == 0) {
        if (isolatedSinceMs == 0) {
            isolatedSinceMs = millis();
        } else if (millis() - isolatedSinceMs >= thread_cfg::kIsolatedRejoinMs) {
            rejoinThreadMesh();
            return;
        }
    } else {
        isolatedSinceMs = 0;
    }

    const uint32_t uptimeS = millis() / 1000;
    const uint32_t freeHeap = ESP.getFreeHeap();
    seq++;

    char tempBuf[16];
    char rhBuf[16];
    char parentBuf[12];
    char rssiBuf[8];

    if (ahtOk) {
        snprintf(tempBuf, sizeof(tempBuf), "%.2f", reading.tempC);
        snprintf(rhBuf, sizeof(rhBuf), "%.2f", reading.rhPct);
    } else {
        strcpy(tempBuf, "null");
        strcpy(rhBuf, "null");
    }

    if (link.hasParent) {
        snprintf(parentBuf, sizeof(parentBuf), "\"0x%04x\"", link.parentRloc16);
    } else {
        strcpy(parentBuf, "null");
    }

    if (link.hasRssi) {
        snprintf(rssiBuf, sizeof(rssiBuf), "%d", static_cast<int>(link.rssi));
    } else {
        strcpy(rssiBuf, "null");
    }

    char payload[320];
    snprintf(
        payload, sizeof(payload),
        "{\"id\":\"%s\",\"seq\":%lu,\"aht_ok\":%s,\"temp_c\":%s,\"rh\":%s,"
        "\"cpu_c\":%.1f,\"uptime_s\":%lu,\"heap\":%lu,\"reset\":\"%s\","
        "\"role\":\"%s\",\"rloc16\":\"0x%04x\",\"parent\":%s,"
        "\"rssi\":%s,\"lqi_in\":%u,\"lqi_out\":%u,\"neighbors\":%u,"
        "\"tx_retry\":%lu,\"tx_err\":%lu}",
        nodeId,
        static_cast<unsigned long>(seq),
        ahtOk ? "true" : "false",
        tempBuf,
        rhBuf,
        cpuC,
        static_cast<unsigned long>(uptimeS),
        static_cast<unsigned long>(freeHeap),
        sys_utils::resetReasonStr(),
        OThread.otGetStringDeviceRole(),
        OThread.getRloc16(),
        parentBuf,
        rssiBuf,
        static_cast<unsigned>(link.lqiIn),
        static_cast<unsigned>(link.lqiOut),
        static_cast<unsigned>(link.neighbors),
        static_cast<unsigned long>(link.txRetry),
        static_cast<unsigned long>(link.txErr)
    );

    if (udp.beginPacket(thread_cfg::kTelemetryGroup, thread_cfg::kTelemetryPort)) {
        udp.write(reinterpret_cast<const uint8_t*>(payload), strlen(payload));
        udp.endPacket();
    }

    Serial.println(payload);
    sys_utils::delayWithWdt(thread_cfg::kSampleIntervalMs);
}
