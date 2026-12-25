#pragma once

#include <Arduino.h>
#include <cstdint>
#include <esp_system.h>
#include <esp_task_wdt.h>

namespace sys_utils {

inline const char* resetReasonStr() {
    switch (esp_reset_reason()) {
        case ESP_RST_POWERON:   return "poweron";
        case ESP_RST_SW:        return "sw";
        case ESP_RST_PANIC:     return "panic";
        case ESP_RST_INT_WDT:   return "int_wdt";
        case ESP_RST_TASK_WDT:  return "task_wdt";
        case ESP_RST_WDT:       return "wdt";
        case ESP_RST_BROWNOUT:  return "brownout";
        case ESP_RST_DEEPSLEEP: return "deepsleep";
        case ESP_RST_USB:       return "usb";
        default:                return "other";
    }
}

inline void initWatchdog(uint32_t timeoutMs) {
    esp_task_wdt_config_t cfg{};
    cfg.timeout_ms = timeoutMs;
    cfg.idle_core_mask = 0;
    cfg.trigger_panic = true;
    if (esp_task_wdt_reconfigure(&cfg) != ESP_OK) {
        esp_task_wdt_init(&cfg);
    }
    esp_task_wdt_add(nullptr);
}

inline void delayWithWdt(uint32_t totalMs) {
    uint32_t elapsed = 0;
    while (elapsed < totalMs) {
        const uint32_t step = (totalMs - elapsed > 1000) ? 1000 : (totalMs - elapsed);
        delay(step);
        elapsed += step;
        esp_task_wdt_reset();
    }
}

} // namespace sys_utils
