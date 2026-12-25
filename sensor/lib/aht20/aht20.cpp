#include "aht20.hpp"

#include <Arduino.h>
#include <Wire.h>

Aht20::Aht20(int sdaPin, int sclPin, uint8_t address)
    : sdaPin_(sdaPin), sclPin_(sclPin), address_(address) {}

bool Aht20::begin() {
    ready_ = false;

    Wire.end();
    Wire.begin(sdaPin_, sclPin_);
    Wire.setClock(100000);
    Wire.setTimeOut(100);
    delay(40); // AHT20 power-on settle time

    // Probe device on I2C bus
    Wire.beginTransmission(address_);
    if (Wire.endTransmission() != 0) {
        return false;
    }

    // Initialization / calibration command (0xBE 0x08 0x00)
    Wire.beginTransmission(address_);
    Wire.write(0xBE);
    Wire.write(0x08);
    Wire.write(0x00);
    if (Wire.endTransmission() != 0) {
        return false;
    }
    delay(15);

    ready_ = true;
    return true;
}

bool Aht20::read(Reading& out) {
    if (!ready_ && !begin()) {
        return false;
    }

    // Trigger measurement (0xAC 0x33 0x00)
    Wire.beginTransmission(address_);
    Wire.write(0xAC);
    Wire.write(0x33);
    Wire.write(0x00);
    if (Wire.endTransmission() != 0) {
        ready_ = false;
        return false;
    }

    delay(85); // Datasheet specifies >= 80 ms measurement time

    uint8_t raw[6] = {0};
    if (Wire.requestFrom(address_, static_cast<uint8_t>(6)) != 6) {
        ready_ = false;
        return false;
    }
    for (int i = 0; i < 6; ++i) {
        raw[i] = Wire.read();
    }

    // Bit 7 set means sensor is still busy
    if (raw[0] & 0x80) {
        ready_ = false;
        return false;
    }

    const uint32_t rawHum =
        (static_cast<uint32_t>(raw[1]) << 12) |
        (static_cast<uint32_t>(raw[2]) << 4)  |
        (static_cast<uint32_t>(raw[3]) >> 4);

    const uint32_t rawTemp =
        ((static_cast<uint32_t>(raw[3]) & 0x0F) << 16) |
        (static_cast<uint32_t>(raw[4]) << 8)           |
        static_cast<uint32_t>(raw[5]);

    out.rhPct = (static_cast<float>(rawHum) * 100.0f) / 1048576.0f;
    out.tempC = (static_cast<float>(rawTemp) * 200.0f) / 1048576.0f - 50.0f;
    return true;
}
