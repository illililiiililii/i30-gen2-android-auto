/* PC recovery bench only. Run explicitly from the stock WinCE shell. */
#include "../ce_minimal.h"

int32_t RegOpenKeyExW(CE_HANDLE, const CE_WCHAR *, uint32_t, uint32_t, CE_HANDLE *);
int32_t RegQueryValueExW(CE_HANDLE, const CE_WCHAR *, uint32_t *, uint32_t *, void *, uint32_t *);
int32_t RegSetValueExW(CE_HANDLE, const CE_WCHAR *, uint32_t, uint32_t, const void *, uint32_t);
int32_t RegCloseKey(CE_HANDLE);
int MessageBoxW(CE_HANDLE, const CE_WCHAR *, const CE_WCHAR *, uint32_t);

enum { RegistryDword = 4, QueryAndSet = 3, Yes = 6, YesNoDefaultNo = 0x104 };
static const CE_WCHAR title[] = L"GD13MY TFAT16 PC bench";
static const CE_WCHAR profile[] = L"System\\StorageManager\\Profiles\\moviDisk\\FATFS";
static const CE_WCHAR fat_version[] = L"FormatFatVersion";

static int read_dword(CE_HANDLE key, const CE_WCHAR *name, uint32_t *value)
{
    uint32_t type = 0, size = sizeof(*value);
    return RegQueryValueExW(key, name, 0, &type, value, &size) == 0 &&
           type == RegistryDword && size == sizeof(*value);
}

void i30_ce_entry(void)
{
    CE_HANDLE key;
    uint32_t actual = 0;
    const uint32_t version = 16;
    OutputDebugStringW(L"GD13MY_TFAT16: shell probe started\r\n");
    if (MessageBoxW(0, L"Set the GD13MY FAT profile to 16 for this PC recovery test?",
                    title, YesNoDefaultNo) != Yes) {
        OutputDebugStringW(L"GD13MY_TFAT16: cancelled\r\n");
        ExitThread(1);
        return;
    }
    if (RegOpenKeyExW((CE_HANDLE)0x80000002U, profile, 0, QueryAndSet, &key) != 0) {
        OutputDebugStringW(L"GD13MY_TFAT16: profile unavailable\r\n");
        ExitThread(2);
        return;
    }
    int ready = read_dword(key, L"FormatTFAT", &actual) && actual == 1 &&
                RegSetValueExW(key, fat_version, 0, RegistryDword, &version, sizeof(version)) == 0 &&
                read_dword(key, fat_version, &actual) && actual == version;
    if (RegCloseKey(key) != 0)
        ready = 0;
    OutputDebugStringW(ready ? L"GD13MY_TFAT16: FormatFatVersion readback 16\r\n" :
                               L"GD13MY_TFAT16: profile write or readback failed\r\n");
    MessageBoxW(0, ready ? L"Confirmed. Run the original AVNRecovery.exe in this session." :
                           L"Profile setup failed. Leave the OEM recovery program closed.", title, 0);
    ExitThread(ready ? 0 : 3);
}
