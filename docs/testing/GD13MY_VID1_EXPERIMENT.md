# GD13MY 순정 VID1 DSP 실험 후보

**실기 설치 HOLD.** Android Auto용 선택형 DSP 백엔드와 새 DirectDraw 공급자를 빌드했다. 이번 후보는 DMB가 사용하는 순정 `VID1:` 경로에 실제 호출한다. 독립 복구의 DiskA 콜드 부팅 조건은 기존 HOLD 판정을 적용한다. [복구 상태](GD13MY_DSP_OWNERSHIP_TFAT.md)

## 빌드와 로컬 후보

| 항목 | 저장소 기준 로컬 경로 |
| --- | --- |
| 기존 GDI 125개와 USB | `build/oem-first-gdi/app-only/`, `build/oem-first-gdi/final-media/USB/` |
| 기존 NEON 125개 | `build/accel-opt-candidate/app-only/` |
| DSP·NEON UYVY CE 빌드 | `build/stock-vid1-final-dsp-experiment-neon-uyvy/` |
| ARMv4I DirectDraw 공급자 | `build/stock-vid1-ddraw/i30ddraw.dll` |
| DSP 실험 후보 125개와 USB 트리 | `build/stock-vid1-final-candidate/app-only/`, `build/stock-vid1-final-candidate/USB/` |
| DSP 검증 자료 | `build/stock-vid1-final-candidate/metadata/`, `arm.json`, `usb-files.json` |

`--video-decoder dsp`로 실험 빌드를 선택한다. `--directdraw-output --neon-uyvy`가 선택형 DirectDraw 공급자의 NEON 패커를 활성화한다. 후보는 DirectDraw를 활성화한 구성이고, 기존 GDI 후보 대비 `i30usb.dll`과 `i30nav.dll`을 교체하고 비활성 `i30ddraw.bak` 자리에 새 `i30ddraw.dll`을 넣었다. 순정 UI·오디오 선점·승인된 클라이언트 신원은 기존 환경을 사용한다. APP 아카이브와 USB 트리는 로컬에 보관한다.

최종 후보의 APP.hdr SHA-256은 `e687a54c4ed7f555f251fc352c0b42844e1034e13be064ad9d770a6e9817c310`이고 APP.spd.000은 `de1607103940499dcbac625f2f18a803b29cc6cad7d0b03a4e71ac2cfadb072e`다.

## 실제 VID1 호출

- DMB `0x56508`의 open 인자와 `0x555e8/0x5587c/0x55958`의 12바이트 메모리 및 556바이트 요청 구조를 따른다. VID1 메모리 할당으로 입력과 UYVY 출력 영역을 따로 얻는다. 요청에 사용자 주소를 쓰면 순정 드라이버가 자체 주소 변환을 실행한다. 순정 bridge가 DSP 통신을 맡는다. [순정 호출 근거](../hardware/hardware-acceleration/DSP_IOCTL_ABI.md)
- 첫 Baseline SPS/PPS와 IDR까지 대기하고 실제 SPS에서 코딩 크기를 얻는다. 실험 경로는 크롭이 없는 Level 3.1 이하, 최대 800×480, AAP 데이터 메시지당 한 장 그림을 대상으로 한다. SPS·PPS가 바뀌거나 허용 범위를 벗어나면 h264bsd로 전환한다. IDR에 SPS/PPS가 없을 때는 앞서 받은 동일 파라미터를 소프트웨어 전환용으로 보존한다. 재동기화 지점부터 유지하는 Annex B 기록은 최대 2 MiB다. 기록을 초과하면 h264bsd로 전환한다.
- 정상 동기 `0x22080c` 응답은 DMB가 표면을 Unlock하는 시점과 같은 인계 지점으로 사용한다. DSP는 디스플레이 표면과 분리된 드라이버 할당 영역에 쓴다. DirectDraw UI 스레드에는 완성된 UYVY를 포인터 없는 WM_COPYDATA 메시지로 복사한다. 공급자가 표시할 수 없으면 UYVY에서 I420을 만들어 GDI에 준다.
- 초기화·전송 상태 오류와 CLEANUP 실패에서 장치, 물리 버퍼 및 이름 있는 실험 잠금을 보존한다. 동일 장치 호스트가 살아 있는 동안 후속 세션이 불확실한 DSP 자원을 재사용하지 않게 한다. h264bsd의 힙과 상태는 독립적이다. 소프트웨어 전환은 최근 IDR·파라미터 세트부터 화면 출력 없이 재생한 뒤 현재 패킷을 표시한다. 정상 종료는 `0x220810`, 별도 슬롯 필드를 0으로 둔 `0x22081c`, VID 메모리 반환, 핸들 닫기 순서다.
- 실제 .061에서 성공 응답 뒤 마지막 DMA 접근이 끝나는지, CPU UYVY 읽기에 쓰는 VID 별칭의 캐시 속성이 무엇인지, 정상 종료의 DPB 회수 시점과 DSP 오류 시 전체 AAP 응답 지연은 실기에 남은 측정 항목이다. 이 빌드는 동기 드라이버 응답을 기다린다. 실패로 격리한 자원의 수명은 장치 호스트의 수명에 묶이며, 호스트 강제 종료 뒤의 DMA 정지는 입증 범위 밖이다.

## DirectDraw NEON과 PC 시험

새 공급자의 `I30DdrawPresentWithPacker`는 기존 Lock·Unlock과 순정 화면 소유권 검사를 유지하면서 호출자가 제공한 변환기를 사용한다. WinCE가 `PF_ARM_NEON`을 보고하고 새 공급자 내보내기를 찾으면 소프트웨어 디코더의 I420을 16픽셀씩 NEON으로 패킹한다. 좁은 나머지 구간과 NEON을 보고하지 않는 환경은 스칼라 방식으로 처리한다. 이미 UYVY인 DSP 출력은 행 단위 복사 경로를 쓴다.

- 최종 ARM DLL의 VID1 대역 13건을 실행했다. 320×240·480×272·640×352·800×480의 Annex B를 순정 ABI로 제출했다. 분리된 SPS/PPS, SPS/PPS 없이 반복된 IDR 뒤의 폴백, GDI 표시, 장치 부재, 할당 실패, 잘못된 슬롯, 전송·상태 오류, 종료 오류를 검사했다. 성공 대역이 만든 UYVY와 소프트웨어 폴백의 실제 h264bsd 경로를 소비했다.
- 실제 CE SDK DLL에서 최종 `i30nav.dll`의 링크된 NEON 함수를 호출했다. 크롭, 스칼라 나머지, 800×480, 비정렬 피치의 픽셀·패딩이 기준과 일치했다. 별도로 I420·UYVY WM_COPYDATA 스테이징과 DirectDraw 생명주기를 시험했다.
- 최종 CE DLL과 64 MHz 가상 USB로 순정 WinCE와 가상 폰을 연결했다. VID1 초기화 실패로 버퍼를 격리한 뒤 h264bsd가 DirectDraw로 표시했다. 상호 TLS와 지정 클라이언트, 14개 프레임 ACK, 가상 후진의 포커스 반환·터치 억제·복귀, PCM 재획득, 수동 종료 후 순정 메뉴·지도 복원까지 통과했다. 포커스 반환은 게스트 타이머로 53.3 ms였다. `build/stock-vid1-final-phone-ddraw64/virtual-phone.json`과 같은 디렉터리의 UART 로그가 근거다.
- OEM APP 왕복 125개와 USB 트리 44개를 해시로 대조했다. 상위 인벤토리와 순정 ARM 헤더·페이로드 CRC, 손상 페이로드 거부, APP 단독 디스패치를 확인했다. 기존 GDI APP 쌍·USB 44개 및 NEON APP 쌍의 해시도 대조했다.
- 전체 Python 회귀 177건 중 174건이 통과했고 3건은 건너뛰었다.

```powershell
python tools/verify_ce_vid1_video.py build/stock-vid1-final-dsp-experiment-neon-uyvy
python tools/verify_ce_ddraw_output.py build/stock-vid1-ddraw/i30ddraw.dll --neon-build build/stock-vid1-final-dsp-experiment-neon-uyvy
```
