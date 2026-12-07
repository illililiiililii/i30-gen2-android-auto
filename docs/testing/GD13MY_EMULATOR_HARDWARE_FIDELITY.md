# GD13MY 에뮬레이터 하드웨어 후속 검증

2026-12-08, 기준 `d0e9752`. 순정 .061 ROM과 기존 APP 후보는 보존했다. 실폰용 APP과 SQLite는 별도의 로컬 사본으로 검증했다. 실기 설치는 HOLD다.

## DirectDraw에서 표시되지 않은 두 원인

실폰 UART에 `DirectDraw UYVY output presented`가 기록됐다. H.264 디코딩과 표면 생성·Lock·Unlock·UpdateOverlay가 완료되고 DISPC VID2에 UYVY 표면과 1600바이트 피치가 들어갔다. PC LCD 모델에는 VID2 합성이 없었고, 기존 시험에서는 최종 LCD 대신 VID2의 원시 픽셀을 읽어 이 차이를 잡지 못했다.

합성을 추가한 뒤에도 이전 공급자의 LCD는 적색으로 바뀌지 않았다. 실제 WinCE가 `DISPC_CONFIG=0x41408`, `GLOBAL_ALPHA=0x00ff00ff`, GFX destination key `0xf818`을 설정했다. `DDOVER_SHOW`는 성공했지만 Android Auto 창의 GFX가 검은 연결 화면을 유지해 VID2를 가렸다. 새 공급자는 표시권을 확인하고 첫 `UpdateOverlay` 성공 뒤 자기 창의 클리핑된 DC에 순정 키를 한 번 칠한다. 출력을 시작할 수 없으면 표면을 숨기고 기존 GDI 폴백으로 넘긴다. [TI OMAP35x LCD 계층과 색상 키](https://software-dl.ti.com/dsps/dsps_public_sw/sdo_tii/psp/LinuxPSP/OMAP_03_00/03_00_00_02/omap_03000002/OMAP3530-UserGuide-03.00.00.02.pdf#page=93)

**VERIFIED.** WinCE에서 800×480 최종 LCD의 세 좌표가 `[252,0,0]`에서 `[0,254,0]`으로 갱신됐다. 64 MHz 가상 USB에서 영상 ACK 14/14, 터치 순서, 후진 선점 41 ms, 해제 뒤 투사 픽셀 복귀 682 ms, 순정 메뉴 복귀를 확인했다. 영상 구간의 호스트 경과 9.588초, 프로세스 CPU 9.219초를 기록했다. SDK ARM 대역은 표면 수명, 키 페인트 실패 후 자원 반환, I420·UYVY 송신 및 폴백을 검증했다. 새 공급자와 실행 PNG는 로컬 시험 자료이며 실차 검증은 남았다.

공급 DLL을 뺀 사본에서 DirectDraw를 선택해 GDI의 적색→녹색 폴백을 확인했다. NEON은 런타임 상태 2와 최종 LCD 영상이 일치했다. DSP를 선택하면 순정 DSP 명령이 실패했고 `i30 DSP buffers quarantined. Switching to h264bsd.`가 기록됐다. 세 실행은 각각 영상 ACK 14/14, 터치, 후진 및 순정 화면 반환을 통과했다.

| 64 MHz 가상 USB · 14프레임 | 실제 ACK/s | ACK 중앙값 | 구간 프로세스 CPU |
| --- | ---: | ---: | ---: |
| DirectDraw UYVY | 1.46 | 252 ms | 9.22초 |
| DirectDraw 요청 후 GDI 폴백 | 0.49 | 1,862 ms | 27.48초 |
| NEON | 0.48 | 2,058 ms | 28.42초 |
| DSP 요청 후 h264bsd 복귀 | 0.47 | 1,924 ms | 29.13초 |

시험 창 크기는 800×480이다. ACK/s는 입력과 후진 복귀를 포함하는 해당 가상 시험 구간의 처리율이며 모니터 주사율이나 실차 FPS를 뜻하지 않는다.

## 순정 안내 PCM

순정 지도에서 새 목적지를 선택하고 가상주행을 시작했다. 수정 전 `SAFPlayer.exe`가 순정 `RG_ADPCM`을 읽고 모노 PCM을 만들었으며 `waveOutWrite`가 성공했다. `saf7730wav.dll`에 받은 처음 다섯 버퍼는 무음이었다. 안내 DMA의 목적지는 `0x49022008`(McBSP2), 32비트 요소 4,160개, 한 프레임이었다. 에뮬레이터는 `0x48074008`(McBSP1)의 전송만 처리해 안내 완료·인터럽트가 발생하지 않았다.

두 포트의 전송 소스와 길이를 시작 때 래치하고 각 포트의 하프·프레임 완료, IRQ 및 연결된 디스크립터를 독립 처리한다. DMA 오디오 옵션은 처리된 게스트 버퍼를 호스트로 내보낸다. 호스트 믹서는 실제 안내 신호가 있는 블록에서 다른 스트림을 25%로 낮춘다. 두 포트가 동시에 진행되는 경우와 혼합, 음소거, 무음 안내 중 볼륨 유지, 캡처 상한을 회귀 시험으로 확인했다. `--guest-audio-source`의 기존 WaveOut 옵션도 유지한다.

**VERIFIED.** 동일 WinCE의 순정 가상주행에서 McBSP2의 원시 PCM 5,923,840바이트, DMA 완료 355회와 호스트 비무음 블록 813개를 계측했다. 스피커 없이 캡처한 호스트 WAV는 48 kHz, 2채널, 16비트, 1,791,360프레임이었다. 파일을 읽어 비제로 채널 샘플 1,253,874개, 최대 절댓값 25,619를 확인했다. 버튼음의 순정 요청은 여전히 `Faile BEEP`을 남겼다. 라디오·미디어의 실음원, 실제 전화와 순정 안내의 동시 출력, 외부 SAF7730의 물리 믹서는 검증 범위 밖이다.

## Windows 가속과 전송 비용

뷰어의 `--host-gl-backend auto`와 UI 선택으로 순정 GDdNavi GLES 호출을 Intel UHD의 WGL에 연결했다. 실제 순정 지도에서 GL 스왑 237회, 가상 비디오 평면 복사 237회를 관측했다. 800×480 고정 장면에서 두 경로의 최종 색상 차이는 채널당 최대 1이었다. WGL의 그리기 중앙값은 0.89 ms, GDI Generic은 1.02 ms였다. CPU로 픽셀을 읽고 나면 전체 중앙값이 각각 4.73 ms, 2.62 ms였다. 소프트웨어 기본값을 유지하며 지원하지 않는 WGL에서는 가상 뷰어가 소프트웨어로 복귀한다.

기존 호스트 소유 투사 경로에 `--projection-decode d3d11va`와 `dxva2`를 추가했다. 설치된 두 가속 장치에서 800×480 H.264 샘플 60개를 실제로 디코딩하고 CPU 픽셀을 읽었다. 단색 샘플의 비교 해시는 같았다. 이 작은 입력에서 CPU 디코딩의 패킷 중앙값은 0.15 ms, D3D11VA는 2.71 ms, DXVA2는 2.41 ms였다. 60프레임 처리율은 각각 약 5249, 301, 320 FPS였으며, 테스트 프로세스의 RSS 증가는 약 3.2, 41.6, 78.9 MiB였다. 짧은 CPU 구간은 Windows CPU 계수의 해상도보다 작았다. 호스트 디코더는 준비에 실패하면 소프트웨어를 사용하고, 가속 API의 운용 중 오류에서는 다음 키 프레임부터 소프트웨어로 재개한다. WinCE의 순정 VID1/DSP 계약과는 별개다.

LCD 800×480 UYVY 색상 변환을 PyAV가 있는 호스트에서 네이티브 코드로 수행한다. 동일한 입력의 색상 변환 중앙값은 Python 대역 172.25 ms, 네이티브 0.78 ms였다. 이 수치는 변환만 비교하며 USB·ARM 실행·화면 전송은 포함하지 않는다. GUI는 현재 프로세스 CPU, 변경된 LCD 표시 횟수, Tk 이미지 제출 시간을 표시한다.

## 가상 RTC·GPS 및 Bluetooth 조사

`eps.dll!EPS_Open`은 I2C 장치 `0x0f`를 열고 `ceddk.dll!I2CGetDeviceIdFromMembase`는 이를 `0x48072000`으로 매핑한다. `eps.dll!EPS_IOControl`이 7비트 주소 `0x51`의 BCD 시계 필드 `0,1,2,4,5,6`을 읽는 순서를 구현했다. `--guest-rtc`로 켜면 호스트 UTC가 시작값이며, 게스트 변경분은 활성 SQLite 상태 옆에 저장된다. 실제 WinCE 로그의 `RTC_READ`에서 2026-12-07 17:41:55→56 UTC와 이어진 재부팅 읽기를 확인했다. BCD 설정과 지속 오프셋은 대역 시험에서 검증했다.

`default.hv`의 `Index=2`와 `MemBase=4806C000`, `DrFish.exe`의 `COM2:` 및 `GPRMC`·`GPGGA`를 대조했다. `--virtual-gps`의 위도·경도·속도·방향과 연결/분리 제어는 에뮬레이터 UART2에 시험용 NMEA를 넣는다. UART2 송신에서는 순정 GPS 라이브러리의 디버그 문자열이 관측됐다. UART 수신 FIFO가 비워지는 동안 총 3,058문장을 보냈으나 순정 앱은 GPS 상태 0을 유지했다. 실제 NMEA 입력 연결 지점, Trimble 초기화와 순정 `GPS1:` 센서·속도 펄스는 후속 과제다.

Windows의 Intel 무선 Bluetooth 어댑터와 순정 `GDDPComH.exe`의 `COM4:`를 확인했다. `.061`의 COM4는 `quart.dll`과 물리 `0x18000000`을 사용한다. 실측 레벨에서는 순정 앱이 모듈 하드 리셋을 반복했다. 순정 프로토콜 초기화, 페어링, A2DP·AVRCP·HFP와 호스트 브리지는 미검증이다. DMB 튜너와 라디오 방송 경로, 후방카메라의 영상 입력, 호스트 마이크 및 WinCE의 VID1 하드웨어 디코드 브리지는 구현되지 않았다.
