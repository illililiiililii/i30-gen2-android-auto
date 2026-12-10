/* A complete opt-in record grants the physical key remap. */
#include "gd13my_home_clock.h"

int WriteFile(CE_HANDLE, const void *, uint32_t, uint32_t *, void *);
int FlushFileBuffers(CE_HANDLE);
int DeleteFileW(const CE_WCHAR *);
int MoveFileW(const CE_WCHAR *, const CE_WCHAR *);
uint32_t GetLastError(void);

static const CE_WCHAR preference[] = L"\\DiskA3\\i30clock.opt";
static const CE_WCHAR staging[] = L"\\DiskA3\\i30clock.tmp";
static const uint8_t clock_home_record[] = {'I','3','0','C',1,1,0xa5,0x5a};

int i30_home_clock_preference(void)
{
    CE_HANDLE file = CreateFileW(preference,0x80000000U,1,0,3,0x80,0);
    if (file == (CE_HANDLE)-1)
        return 0;
    uint8_t record[sizeof(clock_home_record)+1];
    uint32_t count;
    const int complete = ReadFile(file,record,sizeof(record),&count,0) &&
                         count == sizeof(clock_home_record);
    CloseHandle(file);
    if (!complete)
        return 0;
    for (unsigned i = 0; i < sizeof(clock_home_record); ++i)
        if (record[i] != clock_home_record[i])
            return 0;
    return 1;
}

static int remove_if_present(const CE_WCHAR *path)
{
    if (DeleteFileW(path))
        return 1;
    const uint32_t error = GetLastError();
    return error == 2 || error == 3;
}

int i30_home_save_clock_preference(int home)
{
    if (!home)
        return remove_if_present(preference);
    CE_HANDLE file = CreateFileW(staging,0x40000000U,0,0,2,0x80,0);
    if (file == (CE_HANDLE)-1)
        return 0;
    uint32_t count;
    const int complete = WriteFile(file,clock_home_record,sizeof(clock_home_record),&count,0) &&
                         count == sizeof(clock_home_record) && FlushFileBuffers(file);
    const int closed = CloseHandle(file);
    if (complete && closed && remove_if_present(preference) && MoveFileW(staging,preference))
        return 1;
    remove_if_present(staging);
    return 0;
}
