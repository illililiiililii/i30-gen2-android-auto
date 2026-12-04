# 05 — Android Auto 하드웨어 가속 연동 방식 비교 연구 (A / B / C)

- **기준 코드**:
  - [ce_aa_video.h](file:///F:/i30-gen2-android-auto/src/ce/ce_aa_video.h) (`I30VideoTarget`, `i30_video_push`)
  - [ce_aa_video.c](file:///F:/i30-gen2-android-auto/src/ce/ce_aa_video.c) (`h264bsdDecode`, `StretchDIBits`, `I30_VIDEO_RGB565`, `I30_VIDEO_UYVY_STAGING`)
  - [ce_aa_projection.c](file:///F:/i30-gen2-android-auto/src/ce/ce_aa_projection.c#L800-L810) (`I30VideoTarget` 구성 및 `i30_video_push` 호출)
- **전제**: 모든 방식은 기존 **BGRA + GDI (`StretchDIBits`) 폴백 경로를 반드시 보존**해야 한다.

---

## 1. 세 가지 연동 방식 비교

| 비교 항목 | 방식 A: SW 디코딩 + HW 화면 출력 | 방식 B: DSP HW 디코딩 + 기존 GDI 출력 | 방식 C: DSP HW 디코딩 + HW 영상 출력 (권장 목표) |
|---|---|---|---|
| **디코딩** | `h264bsdDecode` (CPU) | `VID1:` (`0x00220808`/`0c`) → C64x+ DSP | `VID1:` (`0x00220808`/`0c`) → C64x+ DSP |
| **색공간 변환** | CPU (`I420 → UYVY` 팩킹 또는 `RGB565`) | **CPU 역변환 필요 (`UYVY → BGRA/RGB565`)** | **없음 (DSP가 UYVY 직접 출력)** |
| **화면 출력** | `DDRAW` UYVY Overlay (또는 EGL/GLES 쿼드) | `GDI StretchDIBits` | `DDRAW` UYVY Overlay (`Lock` → `DECODE` → `Unlock` → `Flip`) |
| **CPU 복사/변환 비용** | 중 (768KB 패킹, 기존 BGRA 1.5MB 대비 감소) | 높음 (DSP 출력 Readback + CPU UYVY→BGRA 1.5MB 변환 + GDI 복사) | **최소 (입력 H.264 수십 KB `memcpy` 1회만 수행)** |
| **800×480 30FPS 잠재력** | 중 (h264bsd CPU 병목 잔존) | 낮음~중 (CPU 색변환/GDI 복사 병목 잔존) | **최상 (디코딩+색변환+스캔아웃 전부 하드웨어)** |
| **구현 난이도 / 위험** | 중 (DDRAW 오버레이 caps/카메라 충돌만 검증) | 중~상 (DSP `DECINIT(800×480)` + UYVY→RGB 변환 추가) | 상 (`VID1:` 800×480 + `DDRAW` 오버레이 + 카메라 선점 동시 검증) |
| **실기 선행 검증** | `DDraw` 800×480 UYVY 생성 및 `CAM1:` 공존 | `VID1:` `DECINIT(6, 800, 480)` 성공 여부 | A + B 모두 통과 필요 |

### 방식별 상세 분석

1. **방식 A (SW 디코딩 + DDRAW UYVY 오버레이)**:
   - 이미 [ce_aa_video.h](file:///F:/i30-gen2-android-auto/src/ce/ce_aa_video.h#L18-L22)에 `I30_VIDEO_UYVY_STAGING` (`present_yuv`) 훅과 `src/ce/ce_aa_uyvy.h`가 준비되어 있다.
   - `I420 → BGRA` 대신 `I420 → UYVY` 패킹만 수행하고 `DDraw` 오버레이로 넘기므로 GDI `StretchDIBits`와 BGRA 변환 병목을 즉시 제거할 수 있다.
   - **단, `h264bsdDecode()` 자체의 CPU 점유율은 그대로 남는다.** (800×480 30fps에서 `h264bsd`가 병목일 경우 방식 C로 가야 함).
2. **방식 B (DSP HW 디코딩 + 기존 GDI 출력)**:
   - `VID1:` `0x00220800`으로 768KB UYVY 출력 버퍼(`PAGE_NOCACHE`)를 할당해 DSP로 디코딩한 뒤, CPU가 Non-cacheable 메모리에서 UYVY를 읽어 BGRA/RGB565로 변환해 `StretchDIBits`로 그린다.
   - Non-cacheable 읽기(`UYVY → BGRA`)는 ARM9/Cortex-A8에서 캐시 미스 페널티가 크므로 **비효율적**이다. 방식 B는 오직 **`VID1:` DSP 디코더 단독 검증용(진단/테스트)**으로만 가치가 있다.
3. **방식 C (DSP HW 디코딩 + DDRAW UYVY 오버레이)**:
   - 순정 `GDDTDMB.exe`가 실제로 사용하는 아키텍처와 100% 동일하다.
   - `DDraw` 오버레이 백버퍼를 `Lock()`하여 얻은 `lpSurface`를 `VID1:` `DECODE` `+0x2c`에 직접 넘기면, DSP가 UYVY 프레임을 오버레이 메모리에 직접 기록하고 `Unlock()` + `Flip()`으로 DISPC가 스캔아웃한다.
   - **800×480 H.264 처리에서 CPU 색변환 0회, CPU 프레임 버퍼 복사 0회를 달성하는 유일한 경로**다.

---

## 2. 기존 Android Auto 코드 수정 범위

1. **디코더 추상화 (`src/ce/ce_aa_video.c`, `ce_aa_video.h`)**:
   - 현재 `I30Video` 구조체는 `h264bsd`의 `storage_t decoder`에 고정되어 있다.
   - opt-in 매크로(예: `I30_VIDEO_DSP_HWDEC`) 하에 `VID1:` 핸들, `VID_MEM_BLOCK` 입력 버퍼(`0x00220800`), 556바이트 `VID_DEC_REQUEST`를 관리하는 백엔드 추가.
   - `DECINIT(6, 800, 480)` 또는 `DECODE` 실패 시 즉시 `CloseHandle(hVID1)` 후 기존 `h264bsd` 소프트웨어 디코더로 자동 폴백(Safe Fallback).
2. **출력 타겟 (`src/ce/ce_aa_projection.c`, 신규 `src/ce/ce_aa_uyvy_ddraw.c/.h`)**:
   - `I30VideoTarget`에 DirectDraw UYVY 오버레이 컨텍스트 연결 (`begin`/`end`는 GDI 폴백용으로 유지).
   - 방식 C에서는 `Lock() -> VID1 DECODE -> Unlock() -> Flip()`을 수행하며, 실패 시 `DDOVER_HIDE` 후 GDI `StretchDIBits` 폴백.
3. **빌드 스크립트 (`tools/build_ce_usb.py`)**:
   - 기본 빌드는 기존 BGRA/GDI 유지. 실험 플래그(`--video-accel=ddraw` / `--video-accel=dsp`)로만 활성화.

---

## 3. 순정 지도 · DMB · 후방카메라와의 자원 충돌 및 화면 우선권 유지 방안

| 충돌 대상 | 충돌 자원 | 해결 및 우선권 유지 방안 |
|---|---|---|
| **순정 지도 (`GDdNavi.exe`)** | SGX (`libGLES_CM`) 및 Primary 화면 | `DDRAW` UYVY 오버레이는 DISPC 하드웨어 비디오 평면(`VID1`/`VID2`)을 사용하므로 `GDdNavi.exe`의 SGX 3D 파이프라인(`GFX` 평면)과 **가속 코어가 분리**된다. 단, `GDdNavi.exe`가 위에 그려지거나 포커스를 뺏지 않도록 기존 투사 윈도우가 최상위 포커스를 유지하고, 필요 시 컬러키 또는 오버레이 Z-order를 확인해야 한다. |
| **순정 DMB (`GDDTDMB.exe`)** | `VID1:` (`DSP1:`) + `DDRAW` Overlay | DMB와 Android Auto가 동시에 영상을 재생할 필요는 없다. Android Auto 투사 진입 시 DMB가 활성 상태라면 `LibVideo!lVideoSetVideoAuthority` 상태 확인 또는 DMB 비활성화 상태에서 진입해야 한다. |
| **후방카메라 (`CAM1:` / `LibVideo.dll`)** | DISPC 오버레이 / 화면 최우선권 | **안전 최우선 규칙**: 후진 기어(`Reverse`) 진입 시 순정 `LibVideo.dll` (`lVideoShowRearView` / `lVideoGetRearViewStatus`)이 화면을 즉시 점유해야 한다. Android Auto는 후진 이벤트 감지 시 즉시 `UpdateOverlay(DDOVER_HIDE)`(및 필요 시 오버레이 `Release`)를 호출하고 GDI/투사 출력을 억제해야 하며, 후진 해제 후 `Restore()` 또는 재초기화로 복귀해야 한다. |
