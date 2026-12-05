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

### DSP 없이 쓸 소프트웨어 후보

- h264bsd가 소유한 I420 프레임은 동기 `WM_COPYDATA`용 연속 페이로드에 한 번 복사된다. 이 페이로드는 프로세스 경계를 넘으며 디코더 버퍼의 주소를 전달하지 않는다. 소비자는 소프트웨어 BGRA/RGB565 변환을 거치지 않고 잠긴 UYVY 표면에 직접 패킹한다. 800×480의 논리 데이터는 I420 576,000바이트와 UYVY 768,000바이트로, 30fps에서 각각 17.28 MB/s의 복사 페이로드와 23.04 MB/s의 UYVY 쓰기에 해당한다. CE 내부 메시지 복사, 실제 버스 사용량과 시간은 이 값으로 알 수 없다.
- 송신 버퍼는 첫 페이로드 크기로 할당한 뒤 더 큰 크기에서만 늘린다. 320×240이면 115,224바이트를 사용하고 800×480에서는 576,024바이트까지 사용한다. 성장 할당에 실패하면 기존 메모리를 보존하고 overlay를 양보해 그 프레임을 GDI에 넘긴다. 정상 스트림 종료와 영구 DirectDraw 거부는 송신 버퍼를 반환한다. 일시적 표시권 이탈에는 버퍼를 재사용할 수 있다.
- `tools/verify_ce_ddraw_output.py <provider> --staging-compiler <arm-none-eabi-gcc.exe>`는 ARM 공급자 9개 시나리오와 송신 버퍼 재사용, 성장 중 할당 실패·재시도, 영구 폴백 및 실제 전송 페이로드 바이트를 검증한다. ARM 대역은 WinCE 송신 코드와 SDK vtable 레이아웃을 실행한다. 실제 DirectDraw 드라이버와 장치 성능은 별도다.
- 기존 NEON BGRA 바이트 비교가 통과했다. `verify_h264_neon_chroma.py --frames 3 --timing-rounds 1`의 세 입력에서 출력 I420 해시와 최대 힙이 스칼라와 동일했고 종료 후 살아 있는 힙 할당은 0이었다. ARM 디코드 명령 수 변화는 정지 320×240 0%, 동작 320×240 −2.14%, 동작 800×480 −2.42%였다. 호스트 Unicorn 시각과 명령 수는 단말 성능값으로 사용하지 않는다. NEON 옵션은 격리 LCD 벤치 전용이며 후보는 스칼라 h264bsd와 선택형 DirectDraw 및 기본 GDI 폴백의 조합이다. 로컬 결과는 `build/neon-chroma-closeout/report.json`에 있다.
- 2026-12-06 격리 LCD에서 두 NEON 옵션을 함께 켠 구성이 CE 6.0 ARM/Thumb PE와 ROM import 감사를 통과했다. 로컬 `build/neon-ce-20261206-neon-bgra-bench-neon-chroma-bench/abi.json`을 참조한다. 배포 후보에는 두 NEON 실험을 넣지 않았다.
- 직렬 WinCE 재시험은 모두 종료 코드 0이었다. 공급자 포함 `build/ddraw-software-closeout-overlay-single/virtual-phone.json`은 148.915초에 VID2 UYVY, 피치 1600, 적색→녹색을 확인했다. 공급자를 생략한 `build/ddraw-software-closeout-gdi-single/virtual-phone.json`은 USB 가상 클록 12 MHz에서 143.637초에 GDI 전환 로그와 적색→녹색을 확인했다. 양쪽 모두 영상 ACK 14, 모의 후방카메라 선점 중 입력 차단, 투사 복귀와 순정 지도 반환을 통과했다. 초기 동시 실행은 시간 초과였고 직렬로 각각 재실행했다. 두 실행의 호스트 시간은 다른 USB 클록을 사용했으므로 출력 경로 성능 비교에 쓰지 않는다.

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
