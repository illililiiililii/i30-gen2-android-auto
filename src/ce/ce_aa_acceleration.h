#ifndef I30_CE_AA_ACCELERATION_H
#define I30_CE_AA_ACCELERATION_H

#include "ce_minimal.h"

enum I30Acceleration {
    I30_ACCEL_SOFTWARE = 'S', I30_ACCEL_NEON = 'N', I30_ACCEL_DDRAW = 'D', I30_ACCEL_DSP = 'X'
};

#ifdef I30_RUNTIME_ACCELERATION
#define I30_ACCELERATION_PATH L"\\DiskA3\\i30-aa-accel.opt"
#define I30_LEGACY_NEON_PATH L"\\DiskA3\\i30-aa-neon-bgra.opt"
uint32_t GetFileAttributesW(const CE_WCHAR *);

static inline enum I30Acceleration i30_acceleration_preference(void)
{
    CE_HANDLE file = CreateFileW(I30_ACCELERATION_PATH, 0x80000000U, 1, 0, 3, 0x80, 0);
    if (file == (CE_HANDLE)-1) {
        if (GetLastError() == 2U) {
            uint32_t legacy = GetFileAttributesW(I30_LEGACY_NEON_PATH);
            if (legacy != UINT32_MAX && !(legacy & 0x10U))
                return I30_ACCEL_NEON;
        }
        return I30_ACCEL_SOFTWARE;
    }
    uint8_t value[2];
    uint32_t count;
    int valid = ReadFile(file, value, sizeof(value), &count, 0) && count == 1;
    CloseHandle(file);
    if (valid && (value[0] == I30_ACCEL_NEON || value[0] == I30_ACCEL_DDRAW || value[0] == I30_ACCEL_DSP))
        return (enum I30Acceleration)value[0];
    return I30_ACCEL_SOFTWARE;
}
#endif

#endif
