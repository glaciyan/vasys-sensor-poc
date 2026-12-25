#pragma once

#include <cstdint>

class Aht20 {
public:
    struct Reading {
        float tempC = 0.0f;
        float rhPct = 0.0f;
    };

    Aht20(int sdaPin, int sclPin, uint8_t address = 0x38);

    bool begin();
    bool read(Reading& out);
    bool isReady() const { return ready_; }

private:
    int     sdaPin_;
    int     sclPin_;
    uint8_t address_;
    bool    ready_ = false;
};
