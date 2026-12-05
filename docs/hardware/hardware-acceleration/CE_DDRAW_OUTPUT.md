# GD13MY CE 6.0 DirectDraw 출력

| 경로 | 시험 구성과 상태 |
| --- | --- |
| h264bsd → GDI BGRA | 기본 수신기. 가속 없이 다시 빌드한 CE 바이너리 3개의 SHA-256이 기존 통합 후보와 일치 |
| h264bsd → DirectDraw UYVY | `build_ce_usb.py --directdraw-output` 및 CE SDK의 `i30ddraw.dll`. 표면이나 표시권을 얻지 못하면 같은 I420 프레임을 GDI로 출력 |
| DSP → GDI | 독립 DSP SDK 프로브의 장치 등록 조회까지만 가능. 출력 형식, 버퍼 소유권, 동기화 미확인으로 디코딩 비활성 |
| DSP → DirectDraw | 두 독립 프로브를 따로 실행 가능. DSP 완료 시점과 DirectDraw 표면 간 안전한 소유권 이전이 확인될 때까지 비활성 |

NEON BGRA와 크로마 보간은 기존 `--virtual-lcd-bench` 옵션으로 시험한다. 배포 기본값은 스칼라 h264bsd + GDI다.

## 출력 및 반환

CE USB 수신기에서 UI 창으로 I420 프레임과 크롭 정보를 표준 동기 `WM_COPYDATA`로 전달한다. 페이로드는 포인터 없는 픽셀과 크기 정보이며 최대 576,024바이트다. UI가 크기와 범위를 재검사하고 받은 호출 안에서만 읽는다. 가속 경로에는 임시 CPU 복사가 한 번 추가된다. UI 스레드가 응답하지 않는 상황과 메시지 처리 비용은 실기 미검증이다. [Microsoft CE WM_COPYDATA](https://learn.microsoft.com/en-us/previous-versions/windows/embedded/aa453921(v=msdn.10))

UI는 순정 표시권, 지도 위 Z-order와 잘리지 않은 투사 영역을 검사한다. 해당 UI 스레드가 SDK 정상 협력 모드에서 primary와 UYVY 비디오 메모리 표면을 만든다. 크롭, 행 피치와 제공된 용량을 확인하고 Lock → 변환 → Unlock → UpdateOverlay 순으로 출력한다. 표면 유실 시 한 번만 닫고 재생성한다. 드라이버나 형식이 거부되면 해당 창에서 GDI로 이어간다. 순정 화면 우선, 창 숨김·종료 시 오버레이를 먼저 숨기고 표면과 DirectDraw를 반환한다. 비디오 STOP·종료와 focus 반납에서도 반환을 요청한다.

## 빌드와 PC 검증

프로젝트 루트에서 새 출력 경로로 실행한다. SDK 및 도구 위치는 루트 인계 문서에 있다.

```powershell
$py = "$env:LOCALAPPDATA/i30-phase2-venv/Scripts/python.exe"
$cc = "$env:LOCALAPPDATA/i30-phase5-tools/arm-gnu-14.2/bin/arm-none-eabi-gcc.exe"
$deps = "$env:LOCALAPPDATA/i30-gd13my/aare-build"
& $py tools/build_ce_sdk_probes.py build --ddraw-output --sdk build/integration-tools/ce6-sdk/Toradex_CE600 --ce-tools build/integration-tools/vs2008-tools/VC/ce --output build/ddraw-sdk-check
& $py tools/verify_ce_ddraw_output.py build/ddraw-sdk-check/i30ddraw.dll
& $py tools/build_ce_usb.py build/ddraw-ce-check --compiler $cc --bearssl-source "$deps/bearssl-0.6" --h264-source "$deps/h264bsd" --aa-diagnostics --night-sensor --audio-playback --audio-capture --directdraw-output
```

WinCE 가상폰 시험에서 `--native-menu`와 `--ce-build build/ddraw-ce-check --ce-ddraw-provider build/ddraw-sdk-check`를 함께 사용하면 ROM import를 대조한 네 바이너리가 일회용 APP 사본에만 들어간다. `--stock-ui --auto-preferences off --stream-frames 12 --camera --restore-map`으로 영상·터치·순정 화면 반환을 검증한다. DLL 미설치 폴백 시험에는 `--ce-ddraw-provider`를 생략하고 기존 순정 통합 시험의 `--usb-clock-mhz 12`를 적용한다. 바이너리와 이미지는 로컬 `build/`에 둔다.

가상폰의 화면 판정은 DISPC에 설정된 800×480 UYVY 비디오 면에서 세 좌표를 읽고 BT.601 색 근사값을 비교한다. 일반 에뮬레이터 PNG는 기존 RGB565 화면 캡처이므로 UYVY 면의 색 판정은 JSON과 원본 SDK 로그를 사용한다. [OMAP DISPC 비디오 레지스터](https://raw.githubusercontent.com/torvalds/linux/v5.10/drivers/gpu/drm/omapdrm/dss/dispc.h) · [TI OMAP UYVY 포맷](https://git.ti.com/cgit/ti-linux-kernel/ti-linux-kernel-next/tree/drivers/gpu/drm/omapdrm/dss/dispc.c?h=ti-linux-5.10.y-next-20220818)

- `build/ddraw-sdk-provider-final/abi.json`의 ARM/Thumb CE 6.0 DLL은 `coredll.dll`과 `ddraw.dll` import를 .061 ROM export와 대조했다. ARM 호출 대역 9건에서 UYVY 패킹과 패딩, 동일 크기 재사용, 잠금 오류·표면 유실, 부분 초기화 뒤 반환, 표시 거부와 선점 중 반환을 확인했다.
- `build/ddraw-win-ce-scanout/virtual-phone.json`은 종료 코드 0, 197.014초였다. VID2, 피치 1600에서 세 좌표 모두 적색 `[255,0,0]` → 녹색 `[0,255,1]`이었다. 영상 ACK 14, 터치 순서, 모의 후방카메라 focus 반납·복귀와 순정 메뉴 반환을 확인했다.
- 공급 DLL을 제외한 64 MHz 게스트 USB 클록의 두 시험 `build/ddraw-win-ce-fallback/` 및 `build/ddraw-win-ce-fallback-isolated/`에서는 각각 GDI 블릿 13회, 영상 ACK 14, GDI 적색·녹색, 카메라 focus 및 순정 메뉴 반환을 확인했다. 두 실행에서 첫 중앙 탭의 중복으로 복합 터치 판정은 실패해 종료 코드 1이었다.
- 기존 통합 시험과 같은 12 MHz 게스트 USB 클록의 폴백 `build/ddraw-win-ce-fallback-12mhz/virtual-phone.json`은 종료 코드 0, 156.695초였다. GDI 블릿 12회, 영상 ACK 14, 터치 순서, 모의 후방카메라 focus 반납·복귀와 순정 메뉴 반환을 확인했다. 이 클록 차이는 에뮬레이터 설정이다.

## 순정 단말 독립 진단

1. [기존 독립 진단과 복원 조건](../../testing/GD13MY_PHYSICAL_INTEGRATION_AA35886.md#순정-단말에서-독립-진단을-진행할-때)에 따라 .061 단말, 순정 지도·DMB·후방카메라 기준 및 디버그 로그를 확보한다.
2. 승인된 독립 실행 위치에서 `i30-ddraw-sdk-probe.exe`로 미표시 320×240 UYVY 표면을 읽기 전용으로 잠근다. 각 HRESULT, 정상 종료, 640바이트 이상의 행 피치와 순정 화면 상태를 기록한다.
3. 이후 승인된 벤치의 별도 표시 시험은 320×240, 480×272, 640×360, 800×480 순으로 확대한다. 색상 막대, 행 끝, 크롭, 재획득, GDI 복귀 및 순정 지도·DMB·후방카메라 선점과 해제를 확인한다. 800×480에서 30 FPS 가능 여부, 지연, CPU, 메모리와 누락 프레임을 측정한다. SDK 동작이나 자원 반환이 예상과 다르면 중단한다.
4. DSP는 기존 `i30-dsp-sdk-probe.exe`의 `VID1:` 등록 조회와 검색 핸들 반환을 먼저 판단한다. 순정 코드가 자연스럽게 반환한 기능 응답과 [기존 DSP 근거](GD13MY_DSP_PAYLOAD.md)를 사용한다. 디코더 등록, 입력 DMA 완료·캐시 일관성, 출력 버퍼 분배·반납, 부분 초기화 실패 뒤 정리의 확인을 다음 구현 조건으로 둔다.

차량 업데이트나 정식 APP 설치 없이 진행할 절차다. 공식 순정 복원 세트는 미확보 상태다.
