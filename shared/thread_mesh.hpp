#pragma once

#include <Arduino.h>
#include <OThread.h>
#include <cstddef>
#include <cstdint>
#include <openthread/link.h>
#include <openthread/thread.h>

#include "thread_config.hpp"

namespace thread_mesh {

struct LinkHealth {
    bool     hasParent = false;
    uint16_t parentRloc16 = 0;
    int8_t   rssi = 0;
    bool     hasRssi = false;
    uint8_t  lqiIn = 0;
    uint8_t  lqiOut = 0;
    uint8_t  neighbors = 0;
    uint32_t txRetry = 0;
    uint32_t txErr = 0;
};

inline void start(uint8_t leaderWeight) {
    OThread.begin(false);
    thread_cfg::applyDeterministicDataset(OThread.getInstance(), leaderWeight);
    OThread.networkInterfaceUp();
    OThread.start();
}

inline void initNodeId(char* out, size_t outSize) {
    uint8_t eui[8] = {0};
    if (OThread.getEui64(eui)) {
        snprintf(out, outSize, "%02X%02X%02X%02X", eui[4], eui[5], eui[6], eui[7]);
    } else {
        snprintf(out, outSize, "%08lX", static_cast<unsigned long>(ESP.getEfuseMac() & 0xFFFFFFFFULL));
    }
}

inline LinkHealth readLinkHealth() {
    LinkHealth h;
    otInstance* inst = OThread.getInstance();
    if (!inst || !esp_openthread_lock_acquire(portMAX_DELAY)) {
        return h;
    }

    const bool isChild = (otThreadGetDeviceRole(inst) == OT_DEVICE_ROLE_CHILD);

    // Parent info is only meaningful while acting as a Child
    if (isChild) {
        otRouterInfo parentInfo{};
        if (otThreadGetParentInfo(inst, &parentInfo) == OT_ERROR_NONE) {
            h.hasParent = true;
            h.parentRloc16 = parentInfo.mRloc16;
            h.lqiIn = parentInfo.mLinkQualityIn;
            h.lqiOut = parentInfo.mLinkQualityOut;
        }

        int8_t parentRssi = 0;
        if (otThreadGetParentAverageRssi(inst, &parentRssi) == OT_ERROR_NONE) {
            h.rssi = parentRssi;
            h.hasRssi = true;
        }
    }

    // Neighbor table count (and strongest neighbor RSSI/LQI when Router/Leader)
    otNeighborInfoIterator iter = OT_NEIGHBOR_INFO_ITERATOR_INIT;
    otNeighborInfo nb{};
    int8_t bestRssi = -128;
    uint8_t bestLqi = 0;
    while (otThreadGetNextNeighborInfo(inst, &iter, &nb) == OT_ERROR_NONE) {
        h.neighbors++;
        if (nb.mAverageRssi > bestRssi) {
            bestRssi = nb.mAverageRssi;
            bestLqi = nb.mLinkQualityIn;
        }
    }
    if (!h.hasRssi && h.neighbors > 0) {
        h.rssi = bestRssi;
        h.hasRssi = true;
        h.lqiIn = bestLqi;
        h.lqiOut = bestLqi;
    }

    // 802.15.4 MAC retry and error counters
    if (const otMacCounters* c = otLinkGetCounters(inst)) {
        h.txRetry = c->mTxRetry;
        h.txErr = c->mTxDirectMaxRetryExpiry + c->mTxErrCca + c->mTxErrAbort;
    }

    esp_openthread_lock_release();
    return h;
}

inline uint8_t countNeighbors() {
    const LinkHealth h = readLinkHealth();
    if (h.neighbors == 0 && h.hasParent) {
        return 1; // Attached to parent router
    }
    return h.neighbors;
}

} // namespace thread_mesh
