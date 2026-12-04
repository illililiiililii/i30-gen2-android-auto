# 03 — `VID1:` / `DSP1:` 드라이버 호출 규약 및 556바이트 IOCTL 구조체 명세

- **근거 바이너리**:
  - `firmware/extracted/GD13MY/APP/002c98d9_LibMMCodec.dll`
  - `firmware/extracted/GD13MY/APP/015d64d7_GDDTDMB.exe`
  - `firmware/extracted/GD13MY/ROM/videodev.dll`
  - `firmware/extracted/GD13MY/ROM/dsp_bridge.dll`
- **검증 수준**: **VERIFIED (정적 디스어셈블리)** — 미사용 예약 필드는 **UNKNOWN** 표기

---

## 1. `VID1:` IOCTL 전체 목록 (`videodev.dll!VID_IOControl`, `0x10009cd0`)

| IOCTL 코드 | 기능 | 입력 크기 | 출력 크기 | 클라이언트 호출 지점 (`LibMMCodec` / `GDDTDMB`) | 드라이버 핸들러 (`videodev`) |
|---|---|---:|---:|---|---|
| `0x00220800` | 물리 연속 메모리 할당 (`VID_MemAlloc`) | 12B (`0x0c`) | 4B (상태) | `LibMMCodec!0x115780` / `GDDTDMB!0x555e8` | `0x10009e70` → `0x1000a99c` → `0x1000d7a0` |
| `0x00220804` | 물리 연속 메모리 해제 (`VID_MemFree`) | 12B (`0x0c`) | 4B (상태) | `LibMMCodec!0x115804` / `GDDTDMB!0x55668` | `0x10009e54` → `0x1000a9d4` → `0x1000d8e4` |
| `0x00220808` | 디코더 초기화 (`IOCTL_VDEV_VID_DECINIT`) | 556B (`0x22c`) | 4B (`HRESULT`) | `LibMMCodec!0x115a1c` / `GDDTDMB!0x5587c` | `0x10009e00` → `0x1000af64` |
| `0x0022080c` | 프레임 디코드 (`IOCTL_VDEV_VID_DECODE`) | 556B (`0x22c`) | 4B (`HRESULT`) | `LibMMCodec!0x115af0` / `GDDTDMB!0x55958` | `0x10009dc0` → `0x1000b1c0` |
| `0x00220810` | 비디오 스트림 정리 (`DecodeVideoCleanup`) | 556B (`0x22c`) | 4B (`HRESULT`) | `GDDTDMB!0x55a64` | `0x10009da0` |
| `0x0022081c` | 디코더 종료 (`IOCTL_VDEV_VID_DEC_DEINIT`) | 556B (`0x22c`) | 4B (`HRESULT`) | `LibMMCodec!0x115d70` / `GDDTDMB!0x55c20` | `0x10009fb8` → `0x1000b6a8` |
| `0x002207fc` | DSP 오브젝트 리로드 (`VideoReload_1`) | 556B (`0x22c`) | 4B (`HRESULT`) | `LibMMCodec!0x1156ec` / `GDDTDMB!0x554f8` | `0x10009e8c` → `0x1000a96c` |

---

## 2. 물리 연속 메모리 할당/해제 규약 (`0x00220800` / `0x00220804`)

`videodev!0x1000d7a0` 디스어셈블리 결과, `0x00220800`은 드라이버 내부 물리 메모리 풀에서 페이지를 할당한 뒤 `GetCurrentProcess()`(`COREDLL!ord_607`) + `VirtualAllocEx(..., MEM_RESERVE=0x2000, PAGE_NOACCESS=1)`(`ord_2563`) + `VirtualCopy(..., 0x604)` (`PAGE_READWRITE | PAGE_NOCACHE | PAGE_PHYSICAL`)로 **사용자 공간에 Non-cacheable 매핑**을 제공한다.

```c
// 12-byte struct for IOCTL 0x00220800 / 0x00220804 (VERIFIED)
typedef struct _VID_MEM_BLOCK {
    uint32_t virt_addr;  // +0x00: [OUT on alloc / IN on free] 사용자 가상 주소
    uint32_t phys_addr;  // +0x04: [OUT on alloc] 물리 주소 (0x1000a99c: r2 = r1 + 4)
    uint32_t size;       // +0x08: [IN] 요청 바이트 크기
} VID_MEM_BLOCK;
```

- **캐시 동기화**: `0x00220800`으로 할당된 버퍼는 `PAGE_NOCACHE` (`0x200`) 속성이므로 **사용자 모드에서 별도 `CacheRangeFlush` 없이 CPU 기록 후 즉시 DSP가 읽을 수 있다.**
- **주소 변환 (`videodev!0x1000a8f8`)**: `DECODE` 시 `+0x20`(입력 VA)과 `+0x2c`(출력 VA)에 대해 `COREDLL!ord_1161` (`LockPages`)을 호출하여 물리 주소를 계산하고 각각 `+0x24`, `+0x30`에 저장한다. 따라서 `DirectDrawSurface::Lock()`으로 얻은 `lpSurface` 가상 주소도 커널에서 물리 주소로 자동 변환된다.

---

## 3. 556바이트(`0x22c`) `VID_DEC_REQUEST` 구조체 정밀 복원

기존 `OpenCode-search`에서 미확인이었던 필드들을 `LibMMCodec!0x117d08`, `0x10f8c0`, `GDDTDMB!0x57d30`, `0x5b8a0`, `videodev!0x1000858c`, `0x100094a4`, `0x1000999c`, `0x10009af8`, `0x10009b68` 교차 분석으로 확정했다.

```c
// Size: 0x22c (556 bytes) — VERIFIED static layout (unused fields zero-initialized)
typedef struct _VID_DEC_REQUEST {
    uint32_t codec_id;          // +0x000 [IN]  DECINIT: 6 = H.264 (h264d), 8 = MPEG4, 1 = WMV 등
                                //        [OUT] DECODE: videodev!0x10009b90에서 응답 상태(16bit) 기록
    uint32_t dsp_status;        // +0x004 [OUT] DECODE: DSP 응답 코드 (0 or 0x65 = OK, 1 = InvalidDim, 0x76d = BadProfile)
    uint32_t width;             // +0x008 [IN]  DECINIT: 영상 가로 (예: 800)
    uint32_t height;            // +0x00c [IN]  DECINIT: 영상 세로 (예: 480); DEC_DEINIT에서도 참조
    uint32_t unk_010;           // +0x010
    uint32_t surf_width;        // +0x014 [IN]  DECINIT: DDSURFACEDESC.dwWidth (또는 정렬된 폭)
    uint32_t surf_height;       // +0x018 [IN]  DECINIT: DDSURFACEDESC.dwHeight
    uint32_t output_stride;     // +0x01c [IN]  DECINIT/DECODE: 출력 버퍼 stride (bytes, 예: lPitch 또는 width*2)
    uint32_t input_va;          // +0x020 [IN]  DECODE: 입력 비트스트림 가상 주소 (0x00220800 할당 권장)
    uint32_t input_pa;          // +0x024 [DRV] DECODE: videodev!0x1000a8f8가 input_va -> 물리주소 변환 기록
    uint32_t input_len;         // +0x028 [IN]  DECODE: 입력 H.264 Annex B 프레임 바이트 길이
    uint32_t output_va;         // +0x02c [IN]  DECODE: 출력 YUV(UYVY) 버퍼 가상 주소 (DDraw lpSurface 또는 0x220800)
    uint32_t output_pa;         // +0x030 [DRV] DECODE: videodev!0x1000a8f8가 output_va -> 물리주소 변환 기록
    uint32_t unk_034;           // +0x034
    uint32_t out_frame_info;    // +0x038 [OUT] DECODE: DSP 응답 [obj+0x150] (프레임 타입/메타)
    uint32_t out_bytes_or_stat; // +0x03c [OUT] DECODE: DSP 응답 [obj+0x14c] (16bit)
    uint32_t unk_040[5];        // +0x040..0x050
    uint32_t sei_or_flag;       // +0x054 [IN]  DECODE: obj+0x11c에 복사 (0이면 추가 메타 복사 생략)
    uint32_t out_extra[4];      // +0x058..0x064 [OUT] DECODE: obj+0x11c != 0일 때 obj+0x158..0x164 복사
    uint32_t unk_068[3];        // +0x068..0x070
    uint32_t dec_slot_1based;   // +0x074 [OUT on DECINIT / IN on DECODE] 1..16 디코더 슬롯 번호
    uint32_t csc_param_0;       // +0x078 [IN]  DECINIT/DECODE: 밝기/CSC 파라미터 (packed byte)
    uint32_t csc_param_1;       // +0x07c [IN]  DECINIT/DECODE: 대비/CSC 파라미터 (packed byte)
    uint32_t csc_param_2;       // +0x080 [IN]  DECINIT/DECODE: 채도/CSC 파라미터 (packed byte)
    uint32_t unk_084[41];       // +0x084..0x124
    uint32_t enc_codec_id;      // +0x128 [IN]  인코더 전용 (디코더는 0)
    uint32_t unk_12c[24];       // +0x12c..0x188
    uint32_t enc_slot_1based;   // +0x18c [IN]  DEC_DEINIT(0x0022081c)에서 slot+1 조회 (슬롯 테이블 +0x10c)
    uint32_t unk_190[39];       // +0x190..0x22b
} VID_DEC_REQUEST;
```

> [!IMPORTANT]
> **`DEC_DEINIT` (`0x0022081c`) 슬롯 오프셋 주의 (VERIFIED)**:
> `videodev!0x1000b6a8`은 `+0x18c`에서 슬롯 번호를 읽어 `[ctx+4] + idx*4 + 0x10c` 테이블을 참조한다(인코더 슬롯 테이블). 반면 `DECINIT`/`DECODE`는 `+0x74`와 `+0x4c` 테이블을 사용한다. `GDDTDMB.exe` 역시 종료 시 `0x0022081c`을 호출한 뒤 `CloseHandle(hVID1)`을 수행하며, 드라이버가 `VID_Close`(`0x1000a42c`)에서 열려 있는 슬롯을 정리하는지 여부는 실기 확인이 필요하다.

---

## 4. `videodev.dll` ↔ `dsp_bridge.dll` 브리지 규약

1. **DSP 명령 전송 (`videodev!0x1000a68c`)**:
   - `DeviceIoControl(hDSP1, 0x00228080, in12B={src, dst, cmd_len}, 12, &out4B, 4, NULL, NULL)`
   - `DECINIT` 시 `0x1000a68c`를 3회 호출한다:
     1) `cmd_len=0x60` (`MemQuery`), 2) `cmd_len=0x12c` (`MemInit`), 3) `cmd_len=0xe0` (`DecInitCmd`, `obj+0x0c` = **`0x0802`**).
   - `DECODE` 시 `0x1000a68c`를 1회 호출한다:
     - `src=obj+0xf8` (`DecodeCmd` **`0x0803`**), `dst=obj+0x138`, `cmd_len=0x40`, `timeout=1000`, `arg6=0x30`, `arg7=obj+8` (Event 핸들).
2. **`dsp_bridge.dll!DSP_RunCmd` (`0x1025590c`)**:
   - 공유 메모리에 ARM 명령을 복사(`0x102562d8`)하고 `MBOX_Write`(`0x10256f2c`)로 DSP 인터럽트를 발생시킨다.
   - `WaitForMultipleObjects(2, {hFaultEvent, hCmdDoneEvent}, FALSE, 10000)` (`0x10255a24`)로 **동기 대기(최대 10초)** 후 `0x1025639c`로 응답을 회수한다.
3. **오류 처리 (`videodev!0x10009b68`)**:
   - `dsp_status == 0` 또는 `0x65`: `0` (`S_OK`) 반환.
   - `dsp_status == 0x76e`: `1` 반환.
   - `dsp_status == 1`: `0x8007000e` (`Invalid Dimension`) 반환.
   - `dsp_status == 0x76d`: `0x80004001` (`Unsupported H.264 Profile`) 반환.
   - 기타 0이 아닌 값: `0x80004005` (`E_FAIL`) 반환.
