# 순정 BT 연결 호환성과 Android Auto 가속 설정

## 오디오 서비스와 순정 음원 소유권

OpenCode 27·28의 시작점은 이전 실폰이 76바이트 응답 이후 채널을 열지 않고, 같은 인증 및 APP 조건에서 115바이트 응답 이후 영상까지 열었다는 비교다. 두 응답의 차이인 미디어 싱크 20바이트와 마이크 소스 19바이트를 함께 유지한다. aa-proxy의 연구는 기존 A2DP의 공존 가능성을 보여 준다. GD13MY에서는 별도의 AA Bluetooth 서비스를 추가하거나 순정 MICOM 음원 명령을 호출할 근거가 확보되지 않았다. [기존 실폰 비교](GD13MY_PHYSICAL_GAL_AUDIO_DISCOVERY.md) · [aa-proxy A2DP 설정](https://github.com/aa-proxy/aa-proxy-rs/blob/main/static/config.json)

순정 BT 우선의 AAP 채널 4는 열기·설정·재생 시작·데이터 ACK를 지원한다. USB 오디오 포커스는 상실로 응답하고 WaveOut을 획득하지 않는다. 이 모드의 USB PCM은 순정 A2DP로 전송되지 않는다. 음성인식용 채널 5는 WaveIn 형식 질의가 성공할 때 광고하고 명시적인 음성 채널 요청에 응답한다. 이전 USB 오디오 모드는 기존 포커스 획득과 순정 화면 선점 동작을 제공한다. 실제 A2DP 음원 선택과 HFP 통화 우선권은 실폰과 순정 블루투스가 함께 연결된 환경에서 확인해야 한다.

## USB 재시도

뷰어에서 AAP 버전 응답을 4초간 받지 못하면 물리적으로 선택한 액세서리 핸들과 가상 연결을 닫는다. 동일 액세서리로 다시 열 때 해당 bulk IN/OUT만 초기화하고 WinUSB 직접 경로에서는 IN에 남은 캐시를 비운다. 한 액세서리에 최대 두 번 재시도한다. 첫 영상 전에 투사가 종료될 때는 서비스 탐색만으로 기존 재시도 한도를 초기화하지 않는다. 전화가 AOA를 유지하면서 USB 앱이 응답하지 않는 경우 케이블 재연결이 필요할 수 있다. [WinUSB 파이프 캐시 초기화](https://learn.microsoft.com/en-us/windows/win32/api/winusb/nf-winusb-winusb_flushpipe) · [USB 파이프 복구](https://learn.microsoft.com/en-us/windows-hardware/drivers/usbcon/how-to-recover-from-usb-pipe-errors)

## 메뉴와 폴백

`--runtime-acceleration` CE 빌드의 순정 Android Auto 설정에 다음 선택을 제공한다. 디스크의 한 바이트 설정을 다음 투사 세션에서 읽으므로 실행 중인 영상 스레드나 펌웨어를 교체할 필요 없이 Android Auto를 닫고 다시 열면 적용된다.

| 메뉴 | 선택 경로 | 실패 시 |
| --- | --- | --- |
| 소프트웨어 (기본) | h264bsd와 GDI | 앱의 정상 소프트웨어 경로 사용 |
| NEON | h264bsd와 CPU 기능을 확인한 NEON BGRA 변환 | 스칼라 GDI |
| DirectDraw | h264bsd와 SDK DirectDraw DLL. CPU가 지원하면 NEON UYVY 패킹 | GDI. 영구 실패는 해당 투사 세션에서 재시도하지 않음 |
| DSP (실험용) | VID1 디코더를 명시적으로 선택한 경우만 열기 | 기존 h264bsd 복귀 및 소유권이 불명확한 DMA 버퍼 격리 |

선택값을 읽을 수 없거나 길이·값이 다르면 소프트웨어로 시작한다. 새 설정이 없을 때는 기존 NEON 마커를 인식한다. 평소에는 DSP 상태와 DirectDraw 프레임 복사 공간을 만들지 않는다. WaveOut이 실제로 필요하고 쪼개진 PCM이 도착할 때만 중간 PCM 블록을 할당한다. 실제 부팅 시간 단축이나 실차 가속 성능은 아직 계측하지 않았다.

## 검증 기록

- 가상 WinCE 64 MHz USB에서 순정 BT 우선으로 115바이트 응답, 채널 1–5 개방, 포커스 상실 응답, USB PCM ACK와 재시작 ACK, WaveOut 미획득, 영상 ACK 14개, 후방카메라 선점·복귀 및 순정 UI 복원을 확인했다. 첫 예비 실행에서 발생한 UTC 의존성은 기존 `--host-filetime` 시험 옵션으로 해소했다. `build/gd13my-bt-runtime/virtual-bt-utc/virtual-phone.json`에 있다.
- UI ARM 검사에서 기존 오디오 선택을 보존하며 NEON 마커 인식, DSP·DirectDraw·NEON·소프트웨어 선택의 저장과 다시 열기, 손상된 설정의 소프트웨어 복귀를 확인했다. 최종 드라이버 ARM 시험에서 소프트웨어·NEON 미지원·DSP 초기화 실패와 DMA 버퍼 반환을 포함해 19개 사례를 통과했다.
- 800×480 순정 내비설정 → 기타 → Android Auto에서 버튼이 잘리지 않는 최종 배치를 확인했다. DirectDraw를 저장하고 같은 WinCE에서 설정을 다시 열어 선택이 유지되는 것을 확인한 뒤 소프트웨어로 되돌렸다. 증거는 `build/gd13my-bt-runtime/settings-visual/`에 있다.
- DirectDraw를 선택한 시험 게스트에서 SDK 제공자를 빼고 USB를 다시 연결했다. 두 세션 모두 상호 TLS, 영상·오디오 ACK, 후방카메라 선점·복귀를 통과했다. 영상 ACK는 순서대로 14개와 12개였고 순정 UI가 복구됐다. 최종 빌드에서도 DirectDraw 선택값 `68`의 진단 기록과 제공자 부재 시 GDI 영상 ACK 14개를 확인했다. `build/gd13my-bt-runtime/virtual-ddraw-fallback/`과 `virtual-final-selection/`에 있다.
- ARM 명령을 대조했을 때 투사 함수의 지역 스택 예약은 기존 4,116바이트에서 292바이트로 3,824바이트 줄었다. 레지스터 저장 크기는 같았다. 기존 후보와 분리한 `build/gd13my-bt-runtime/app-final/`은 APP 125개 전체를 대조했다. 이전 후보에서 설정·투사·USB 세 모듈을 교체하고 동일 규격 DirectDraw 제공자의 파일명을 활성 경로로 배치했다. 제공자는 DirectDraw 선택 후 처음 필요할 때만 연다.
- PC에 연결된 실폰은 이전 `18d1:2d01` AOA 상태였다. 같은 포트에서 세 차례 버전 요청을 전송했고, 두 번의 WinUSB 초기화가 성공한 뒤에도 버전 응답은 없었다. 새 BT 서비스 탐색 전 단계에서 멈췄다. 케이블을 다시 연결할 때까지 이 실폰의 연결 호환성과 순정 A2DP 출력은 미확인이다. `build/gd13my-bt-runtime/physical/`의 USB 호스트 로그에 전송·초기화·재시도 제한이 기록돼 있다.
- 전체 Python 회귀는 204건 중 201건 통과, 3건 건너뜀이다.

기존 정상 후보와 인증 정책을 보존한다. 실차 설치 HOLD를 유지한다.
