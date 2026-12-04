# 02 — 순정 DMB(`GDDTDMB.exe`) 및 `VID1:`/`DSP1:` H.264 하드웨어 디코더 역공학 분석

- **분석 대상**:
  - `firmware/extracted/GD13MY/APP/015d64d7_GDDTDMB.exe` (ImageBase `0x00010000`, 국내 T-DMB H.264/BSAC 순정 플레이어)
  - `firmware/extracted/GD13MY/APP/002c98d9_LibMMCodec.dll` (ImageBase `0x00100000`, SHA-256 `b152e2238304acd3aa2dae947a17872ec3cff7165995faa87f802d09543bbfc2`)
  - `firmware/extracted/GD13MY/ROM/videodev.dll` (ImageBase `0x10000000`, SHA-256 `8ea6bc31284d8225680ff0dad537e037df2126f7bdf05de490739c7771787ebf`)
  - `firmware/extracted/GD13MY/ROM/dsp_bridge.dll` (ImageBase `0x10250000`, SHA-256 `4e70275cd88034a63710cf863b663fb29d863811bf717b35a9bd2e70b9f665ae`)
- **검증 수준**: **VERIFIED (정적 디스어셈블리 및 문자열/심볼 교차 검증)** — 실기 디코드 실행·성능은 **UNKNOWN**

---

## 1. 핵심 결론: H.264 하드웨어 디코더는 실재하며 순정 DMB가 실제로 사용한다

기존 `LibMMCodec.dll` 중심 연구에서는 `0x106f34–0x106f48`의 H.264 거부 분기(`H264(H263) Codec is not support !`) 때문에 H.264 하드웨어 디코딩 사용 여부가 불확실했다. 그러나 **순정 DMB 실행 파일 `GDDTDMB.exe` 분석 결과 다음이 정적으로 확정(VERIFIED)**되었다.

1. **별도 외장 디코딩 칩이 아닌 TI OMAP3530 IVA2.2(C64x+ DSP)를 사용한다.**
   - `GDDTDMB.exe`는 `CreateFileW(L"VID1:")` (`0x56540`)로 `videodev.dll`을 열고, `videodev.dll`은 `DSP1:` (`dsp_bridge.dll`)을 통해 C64x+ DSP 펌웨어와 통신한다.
   - `dsp_bridge.dll` 내장 C64x+ DSP 실행 이미지(`0xf0b31`, `0xf0c0c`)에 **`H.264 Decoder Initialize Command`** 및 **`H.264 Decode Command`** 태스크 핸들러가 실제로 존재한다.
2. **코덱 ID `6`이 `h264d` (H.264 하드웨어 디코더)이다.**
   - `videodev.dll` `0x100097a4` (`DecInitCmd`): `codec_id == 6` → DSP 명령 **`0x0802`**
   - `videodev.dll` `0x10009838` (`DecodeCmd`): `codec_id == 6` → DSP 명령 **`0x0803`**
   - `videodev.dll` `0x1000ce1c` / `0x1000ce5c`: `codec_id == 6` → **`0x0800`** / **`0x0801`**
   - `GDDTDMB.exe!0x5ba4c` (`mafDecProcessVQueue_D`) 및 `0x58004` (`<T3500> h.264 DecodeVideoInit`)에서 `codec_id == 6` 분기를 직접 실행한다.
3. **디코딩 출력은 `DirectDraw` UYVY 오버레이 백버퍼에 직접 기록된다.**
   - `GDDTDMB.exe`는 `IDirectDrawSurface::Lock`으로 획득한 `lpSurface`를 `VID1:` `DECODE` 구조체 `+0x2c`에 전달하여, DSP가 디코딩된 UYVY 프레임을 **오버레이 표면에 직접 출력**한다.

---

## 2. 순정 DMB 전체 호출 경로 (수신부 → 역다중화 → 디코더 → DSP → 출력)

| 단계 | 모듈 / 주소 | 동작 및 인터페이스 |
|---|---|---|
| 1. DMB 수신부 | `GDDTDMB.exe!0x3de08` | `CreateFileW`로 `INC` (`T3500` T-DMB 복조기 드라이버) 오픈, 신호 품질 구조체(`0xe7348`) 갱신 |
| 2. 역다중화 (Demux) | `GDDTDMB.exe!0x51bd0..0x51cb0`, `0x46200` | `CreateMsgQueue` / `OpenMsgQueue`로 비디오 큐(`0x101558`, 메시지 크기 `0x68`=104B) 생성 후 `WriteMsgQueue`로 H.264 프레임 전달 (오디오 BSAC은 별도 큐 `0x101554` / `0x10155c`) |
| 3. 디코더 세션 오픈 | `GDDTDMB.exe!0x52578` (`appInit_D_1`) → `0x56540` | `CreateFileW(L"VID1:", ...)`로 드라이버 핸들 오픈. `0x555e8`(`IOCTL 0x00220800`)으로 `0x4c1f20`B(~4.76MB) 물리 연속 버퍼 1회 할당 |
| 4. 디스플레이/오버레이 준비 | `GDDTDMB.exe!0x57d30` (`mafDecInitVideo`) → `0x556dc`, `0x57310` | `ExtEscape(GetDC(0), 0x18a9c, 8, {1,1}, 0, NULL)` 호출 후 `DirectDrawCreate` → `Primary` → `UYVY Overlay` 생성 및 `Lock`으로 `width/height/lPitch` 취득 |
| 5. 하드웨어 디코더 초기화 | `GDDTDMB.exe!0x57fa4` → `0x5587c` (`DECINIT`) | `DeviceIoControl(hVID1, 0x00220808, req556B, 556, &status, 4)` → `videodev!0x1000af64` → `DSP1:` `0x00228080` (`cmd 0x0802`) |
| 6. 프레임 디코드 루프 | `GDDTDMB.exe!0x5b734` → `0x570ec` → `0x55958` (`DECODE`) | `ReadMsgQueue(104B)`로 입력 버퍼(`fp-0xf8`)와 길이(`fp-0xf0`) 수신 → `IDirectDrawSurface::Lock` → `req+0x2c = lpSurface`, `req+0x20 = inBuf`, `req+0x28 = inLen`, `req+0x1c = lPitch` → `DeviceIoControl(hVID1, 0x0022080c)` |
| 7. 화면 출력 | `GDDTDMB.exe!0x5ba44` (`0x571d0`) → `0x5bd74`/`0x5be00` (`0x57034`) | `IDirectDrawSurface::Unlock` → `IDirectDrawSurface::Flip(NULL, 0)` (SurfaceLost 시 `Restore`) |
| 8. 종료 | `GDDTDMB.exe!0x55c20` (`DEC_DEINIT`) | `DeviceIoControl(hVID1, 0x0022081c, req556B, 556, &status, 4)` → `videodev!0x1000b6a8` |

---

## 3. 방송 수신부 우회 및 Android Auto H.264 직접 입력 가능성

### 3.1 방송 수신부(`T3500`) 우회 가능 여부: **가능 (VERIFIED 구조)**
- `GDDTDMB.exe`에서 T-DMB 수신부(`INC` 디바이스, `0xe7348` 신호 게이트)는 `GDDTDMB.exe` 애플리케이션 내부의 게이트일 뿐, **`VID1:` (`videodev.dll`) 및 `DSP1:` (`dsp_bridge.dll`)은 T-DMB 수신부와 완전히 독립된 범용 WinCE 스트림 드라이버**이다.
- 따라서 Android Auto 프로세스(`i30aa.exe` 등)가 직접 `CreateFileW(L"VID1:", ...)`을 열어 `0x00220800` / `0x00220808` / `0x0022080c` / `0x0022081c` IOCTL을 호출하면 방송 수신부 없이 DSP H.264 디코더를 직접 구동할 수 있다.

### 3.2 입력 스트림 형식 (SPS/PPS 및 Annex B)
- `GDDTDMB.exe!0x5b774..0x5b7c8` 확인 결과:
  - `codec_id == 8` (MPEG-4)일 때만 선두 `00 00 00 01 B6` 1바이트 오프셋 보정을 수행한다.
  - **`codec_id == 6` (H.264)일 때는 별도 헤더 변환 없이 `[fp, #-0xf8]`의 Annex B NAL 스트림과 길이 `[fp, #-0xf0]`을 그대로 `DECODE` (`+0x20`, `+0x28`)에 전달한다.**
- Android Auto 역시 표준 H.264 **Annex B** (`00 00 00 01` 시작 코드, 첫 프레임/IDR 전 SPS+PPS 전달) 형식이므로 스트림 포맷이 일치한다. 단, 입력 버퍼는 `0x00220800`으로 할당한 물리 연속 메모리(또는 `LockPages` 가능한 메모리)여야 한다.

### 3.3 800×480 30FPS 및 H.264 프로파일·레벨 검증 결과

| 항목 | 정적 근거 | 판정 |
|---|---|---|
| **H.264 프로파일** | `videodev.dll!0x10009c10`: DSP 응답 `0x76d` 시 `ProcessDecodeRsp: Unsupported H.264 Profile` (`0x80004001`) 반환. Android Auto(`src/ce/ce_aa_video.c:228`)는 `h264bsdProfile() == 66` (**Baseline Profile**)을 강제함. 국내 T-DMB 역시 Baseline Profile을 사용함. | **Baseline 지원 가능성 높음 (INFERRED)** — Main/High는 `0x76d` 거부 예상, 실기 검증 필요 |
| **800×480 해상도** | `videodev.dll!0x10009bec`: DSP 응답 `1` 시 `Invalid Dimension` (`0x8007000e`) 반환. `dsp_bridge.dll` 내장 DSP 코드는 `4:2:0 to BT656` 및 `Maximum supported image dimension` 검사를 포함. `LibMMCodec.dll!0x11701c`은 폭·높이를 **16바이트 배수(800, 480 모두 16의 배수)**로 올림 정렬함. | **단일 해상도 제약 미확인 (UNKNOWN)** — DMB는 320×240을 쓰므로, DSP 펌웨어가 800×480(1,500 MB/frame)을 `MemQuery`/`DECINIT`에서 허용하는지는 **실기 `DECINIT(6, 800, 480)` 호출로 검증 필수** |
| **30 FPS 성능** | `dsp_bridge.dll` 내장 DSP에 `Decode Time in ms`, `Cache clean and DAT wait Time in ms`, `Output Transform Time in ms` 프로파일링 문자열 존재. | **실기 미측정 (UNKNOWN)** — OMAP3530 C64x+ DSP(360~520MHz급)에서 800×480 Baseline 30fps는 TI DVSDK 스펙상 가능 영역이나, GD13MY 실기 클럭·DSP 메모리 풀 크기 확인 필요 |
| **DSP 기능 비트 게이트** | `videodev.dll!0x1000af64`는 버전 명령 `0x3c` 응답 `+0x14`와 `0x000c1001`의 비트 AND를 검사함 (`0x100098cc`). | **실기 버전 응답 캡처 필요 (UNKNOWN)** — `GDDTDMB.exe`가 동일 `videodev.dll`에서 `codec_id == 6`으로 `DECINIT`을 호출하므로, 물리 보드에서 해당 비트가 켜져 있을 가능성이 높음 |

---

## 4. `GDDTDMB.exe`와 Android Auto 간 디코더/자원 충돌 분석

1. **`VID1:` 슬롯 공유**: `videodev.dll`은 16개 슬롯(`0..15`, `in+0x74`에 `1..16` 저장)을 관리한다. 이론상 복수 오픈이 가능하나, `0x00220800` 물리 연속 메모리 풀(`0x1000d7a0`)과 DSP 내부 메모리(`ERROR! Not enough memory for decoder memtab`)를 공유한다. `GDDTDMB.exe`가 동시에 실행 중이면 메모리 부족 또는 DSP 부하 충돌이 발생할 수 있다.
2. **DirectDraw Overlay 충돌**: OMAP3530 DISPC는 하드웨어 비디오 오버레이 파이프라인(`VID1`/`VID2`)이 제한적이다. 순정 DMB(`GDDTDMB.exe`) 또는 후방카메라(`LibVideo.dll` `CAM1:` / `lVideoShowRearView`)가 오버레이를 점유한 상태에서 Android Auto가 오버레이를 생성/표시하면 실패하거나 화면을 덮어쓸 수 있다.
3. **`LibVideo.dll` 권한 제어**: `LibDMB.dll`은 `lVideoSetVideoAuthority` (`TDMB_ON` = 2..4, `NULL` = 0, `DVD` = 15..16)와 `lVideoSetTDMBOnRearView`를 호출하여 화면 우선권을 제어한다. 후진 기어 시 후방카메라가 최우선권을 가져야 하므로, Android Auto는 `lVideoGetRearViewStatus` 또는 기존 후진 포커스/오버레이 숨김(`DDOVER_HIDE`) 계약과 연동해야 한다.
