# EVIDENCE_VERIFICATION — 근거 검증 및 사실/가설 경계 보고서

본 문서는 `docs/Antigravity-search/hardware-acceleration/` 내 01~06 보고서에 기록된 모든 주소, 구조체, 호출 규약의 검증 출처와 미확인(UNKNOWN) 항목을 구분한다.

---

## 1. 분석 대상 바이너리 및 해시

| 바이너리 | 경로 | 크기 (B) | SHA-256 / 기준 |
|---|---|---:|---|
| `GDdNavi.exe` | `firmware/extracted/GD13MY/APP/00d12869_GDdNavi.exe` | 4,566,016 | ImageBase `0x00010000`, Entry `0x00284438` |
| `GDDTDMB.exe` | `firmware/extracted/GD13MY/APP/015d64d7_GDDTDMB.exe` | 677,376 | SHA-256 `ef49d83e77d0430510b85d38656550449b144383c1dfaca6faffeedb885d023f` |
| `LibMMCodec.dll` | `firmware/extracted/GD13MY/APP/002c98d9_LibMMCodec.dll` | 580,608 | SHA-256 `b152e2238304acd3aa2dae947a17872ec3cff7165995faa87f802d09543bbfc2` |
| `LibVideo.dll` | `firmware/extracted/GD13MY/APP/003248a0_LibVideo.dll` | 40,960 | ImageBase `0x00100000` |
| `LibDMB.dll` | `firmware/extracted/GD13MY/APP/002c3615_LibDMB.dll` | 22,528 | `LibVideo.dll` 권한 제어 함수 임포트 확인 |
| `videodev.dll` | `firmware/extracted/GD13MY/ROM/videodev.dll` | 60,928 | SHA-256 `8ea6bc31284d8225680ff0dad537e037df2126f7bdf05de490739c7771787ebf` |
| `dsp_bridge.dll` | `firmware/extracted/GD13MY/ROM/dsp_bridge.dll` | 2,465,792 | SHA-256 `4e70275cd88034a63710cf863b663fb29d863811bf717b35a9bd2e70b9f665ae` |
| `0002dfc7_kernel` | `firmware/extracted/GD13MY/BSP/0002dfc7_kernel` | 21,599,691 | 내장 ROM 모듈(`ddi.dll`, `ddraw.dll`, `libimgegl.dll`, `srvkm.dll`, `coredll.dll`) 추출/해석 |

---

## 2. VERIFIED (정적 역공학으로 직접 확인된 사실)

1. **순정 지도(`GDdNavi.exe`)의 SGX 가속 사용**:
   - `libGLES_CM.dll` 53개 ordinal 임포트 및 `0x17e084`에서 `GetDC` → `eglGetDisplay` → `eglInitialize` → `eglGetConfigs` → `eglChooseConfig` (`0x2fe620`, RGB565+Depth16) → `eglCreateContext` → `eglCreateWindowSurface` → `eglMakeCurrent` 호출 확인.
   - `ddi.dll` (`DC_OMAPSGXDDGPE`), `libimgegl.dll`, `srvkm.dll` (`PVRSRVKM`)이 ROM에 탑재됨.
2. **순정 DMB(`GDDTDMB.exe`)의 `VID1:` H.264 하드웨어 디코딩 사용**:
   - `0x3de08`(`INC` T3500 수신부) → `WriteMsgQueue`/`ReadMsgQueue`(`0x101558`, 104B) → `VID1:`(`0x56540`) → `DECINIT`(`0x5587c`, `0x00220808`) → `DECODE`(`0x55958`, `0x0022080c`) → `DirectDraw` `UYVY` 오버레이(`0x57398`, `0x570ec` Lock → `0x571d0` Unlock → `0x57034` Flip).
   - `codec_id == 6` (`h264d`)이 `GDDTDMB.exe`(`0x5ba4c`)와 `videodev.dll`(`0x10008664`, `0x1000953c`, `0x100097d0`→`0x0802`, `0x10009864`→`0x0803`, `0x1000ce44`→`0x0800`)에서 일치.
   - `dsp_bridge.dll` 내장 C64x+ DSP 바이너리에 `H.264 Decoder Initialize Command` (`0xf0b31`), `H.264 Decode Command` (`0xf0c0c`), `4:2:0 to BT656 conversion` 존재.
3. **`VID1:` 메모리 할당 및 556바이트 IOCTL 계약**:
   - `0x00220800` (`videodev!0x1000d7a0`)이 `VirtualAllocEx` + `VirtualCopy(..., 0x604)`로 Non-cacheable 물리 연속 메모리를 할당하며, `0x1000a8f8`이 `LockPages`(`ord_1161`)로 입력/출력 가상 주소를 물리 주소(`+0x24`, `+0x30`)로 변환.
   - `LibMMCodec!0x117d08`, `0x10f8c0`, `GDDTDMB!0x57d30`, `0x5b8a0`, `videodev!0x1000999c`, `0x10009af8`, `0x10009b68`을 통해 556바이트 구조체의 핵심 필드(`+0x00`, `+0x04`, `+0x08`, `+0x0c`, `+0x14`, `+0x18`, `+0x1c`, `+0x20`, `+0x24`, `+0x28`, `+0x2c`, `+0x30`, `+0x38`, `+0x3c`, `+0x54`, `+0x74`, `+0x78..0x80`, `+0x128`, `+0x18c`) 확인.
4. **기존 코드 및 에셋 미변경**:
   - 원본 펌웨어, `src/ce/`, 기존 미커밋 변경 사항, G 드라이브, 실기 모두 수정하지 않음.

---

## 3. INFERRED (정적 근거 기반 추론 — 실기 확인 필요)

1. Android Auto의 Baseline H.264 (`profile_idc == 66`) Annex B 스트림은 `GDDTDMB.exe`가 `VID1:`에 전달하는 스트림과 동일 형식이므로 `VID1:` `DECODE`가 수용할 것으로 추론됨.
2. `GDDTDMB.exe`의 `INC`/`T3500` 수신부는 앱 내부 모듈이므로, `i30aa.exe`가 `VID1:`을 직접 열면 방송 수신부 없이 DSP H.264 디코더를 구동할 수 있음.

---

## 4. UNKNOWN (정적 분석으로 판별 불가 — 실기 프로브 필수)

1. **800×480 해상도 및 30FPS 실기 지원 여부**: DMB(320×240)보다 큰 800×480을 `videodev`/`DSP`가 `MemQuery`/`DECINIT`에서 허용하는지(`0x8007000e` 반환 여부) 및 실기 FPS.
2. **DSP 기능 비트(`0x000c1001`) 실기 응답**: `videodev!0x1000da38`에 전달되는 물리 보드의 실제 버전 응답 DWORD.
3. **800×480 `DDRAW` `UYVY` 오버레이 생성 및 후방카메라(`CAM1:`) 공존**: `CreateSurface(800×480, UYVY)` 성공 여부, `lPitch` 값, 후진 기어 전환 시 `DDOVER_HIDE` / `Restore` 동작.
4. **`DEC_DEINIT` (`0x0022081c`) `+0x18c` 슬롯 정리 동작**: `VID_Close` 시 디코더 슬롯(`+0x4c`) 및 물리 메모리 풀 해제 안정성.
