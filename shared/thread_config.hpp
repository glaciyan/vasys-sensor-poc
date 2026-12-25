#pragma once

#include <cstddef>
#include <cstdint>
#include <cstring>

#include <esp_openthread_lock.h>
#include <openthread/dataset.h>
#include <openthread/thread_ftd.h>

namespace thread_cfg {

// Pre-shared deterministic OpenThread Active Dataset (identical on hub and all sensors)
constexpr char     kNetworkName[] = "NanoC6-PoC";
constexpr uint8_t  kChannel       = 25;
constexpr uint16_t kPanId         = 0x1234;

constexpr uint8_t kExtPanId[8] = {
    0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, 0x88
};

constexpr uint8_t kMeshLocalPrefix[8] = {
    0xFD, 0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77
};

constexpr uint8_t kNetworkKey[16] = {
    0x00, 0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77,
    0x88, 0x99, 0xAA, 0xBB, 0xCC, 0xDD, 0xEE, 0xFF
};

// Application UDP port & realm-local multicast group (works regardless of which node is Leader)
constexpr uint16_t kTelemetryPort    = 5050;
constexpr char     kTelemetryGroup[] = "ff03::5050";

// Sampling, heartbeat, watchdog, and recovery timings (ms)
constexpr uint32_t kSampleIntervalMs       = 15000;  // 15 s (~72 KB/hr -> >24h fits in LittleFS)
constexpr uint32_t kHubHeartbeatIntervalMs = 60000;  // 60 s hub health heartbeat
constexpr uint32_t kWatchdogTimeoutMs      = 30000;  // 30 s hardware task watchdog
constexpr uint32_t kIsolatedRejoinMs       = 120000; // 2 min alone as Leader -> force active re-scan

// Hub flash log rotation limit per file (two files: /prev.jsonl + /cur.jsonl <= ~1.7 MB)
constexpr size_t kMaxLogFileBytes = 850UL * 1024UL;

// M5Stack NanoC6 pins
constexpr int kI2cSdaPin   = 2;   // Grove Yellow
constexpr int kI2cSclPin   = 1;   // Grove White
constexpr int kBlueLedPin  = 7;   // Built-in blue status LED
constexpr int kRgbPowerPin = 19;  // Power enable for WS2812 RGB LED
constexpr int kRgbLedPin   = 20;  // WS2812 RGB LED data pin

// AHT20 I2C address
constexpr uint8_t kAht20Addr = 0x38;

inline void applyDeterministicDataset(otInstance* inst, uint8_t leaderWeight) {
    if (!inst || !esp_openthread_lock_acquire(portMAX_DELAY)) {
        return;
    }

    otThreadSetLocalLeaderWeight(inst, leaderWeight);

    otOperationalDataset ds{};
    ds.mActiveTimestamp.mSeconds = 1;
    ds.mActiveTimestamp.mTicks = 0;
    ds.mActiveTimestamp.mAuthoritative = false;
    ds.mComponents.mIsActiveTimestampPresent = true;

    ds.mChannel = kChannel;
    ds.mComponents.mIsChannelPresent = true;

    ds.mChannelMask = 0x07FFF800UL; // IEEE 802.15.4 channels 11..26
    ds.mComponents.mIsChannelMaskPresent = true;

    ds.mPanId = kPanId;
    ds.mComponents.mIsPanIdPresent = true;

    memcpy(ds.mExtendedPanId.m8, kExtPanId, sizeof(kExtPanId));
    ds.mComponents.mIsExtendedPanIdPresent = true;

    memcpy(ds.mMeshLocalPrefix.m8, kMeshLocalPrefix, sizeof(kMeshLocalPrefix));
    ds.mComponents.mIsMeshLocalPrefixPresent = true;

    memcpy(ds.mNetworkKey.m8, kNetworkKey, sizeof(kNetworkKey));
    ds.mComponents.mIsNetworkKeyPresent = true;

    strncpy(ds.mNetworkName.m8, kNetworkName, OT_NETWORK_NAME_MAX_SIZE);
    ds.mComponents.mIsNetworkNamePresent = true;

    otDatasetSetActive(inst, &ds);
    esp_openthread_lock_release();
}

} // namespace thread_cfg
