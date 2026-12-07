# GD13MY 순정 영상과 입력 계측

2026-12-08 KST. .061 순정 APP, 기존 PC 후보 및 폐기 가능한 WinCE 세션을 사용했다. 실기 설치 판정은 **HOLD**다.

## 영상 기준 신호와 결과

`tools/gd13my_countdown.py`는 30초 동안 초 표시 30–01, 프레임 000–299, 움직이는 막대 및 픽셀로 읽을 수 있는 프레임 번호를 생성한다. DMB 쪽 참조 입력은 352×240, 10 FPS, H.264 Baseline Annex B와 재생용 MP4다. 이 해상도와 속도는 시험 벡터 설정이다. 후방 표시용 신호는 800×480 RGB565이며, 같은 그림을 볼 수 있는 MP4도 생성한다.

| 경로 | 근거 수준 | 관측 |
| --- | --- | --- |
| 후방 표시 기준 신호 | **VERIFIED · PC LCD 모델** | 합성 RGB565 300/300, 누락 0. 공급부터 첫 캡처 3.515 ms, 갱신 간격 중앙값 99.977 ms, 최대 103.271 ms. 10 Hz로 직접 공급한 호스트 측정이다. |
| 가상 후진 선점 및 복귀 | **VERIFIED · WinCE** | 후진 신호 → AA 포커스 선점 61.432 ms, 해제 → AA 포커스 반환 253.967 ms, 해제 → 새 ACK 뒤 샘플 픽셀에서 투사 확인 1665.222 ms. 가상 게스트 시계와 폴링으로 얻은 한 세션의 구간이다. 선점 중 터치 전달은 0건이었다. 영상 ACK 14/14, 상호 TLS 및 종료 후 순정 메뉴를 확인했다. |
| 실제 후방카메라 영상 | **UNKNOWN** | 카메라 입력부터 첫 영상까지, 실제 화면 갱신 간격·누락, 물리 후진과 복귀까지의 지연은 미측정이다. 현재 가상 시험은 원시 표시 관측과 포커스 전환을 다룬다. |
| DMB용 참조 신호 | **VERIFIED · PC 및 ARM 소프트웨어** | MP4와 Annex B에서 각 300/300, 번호 누락 0. PC에서 Annex B 첫 디코드 17.436 ms, 간격 중앙값 0.092 ms. 링크된 ARM h264bsd는 300/300, 첫 입력 호출 183.282 ms, 전체 호출 중앙값 46.164 ms, VID1 호출 0건. 두 수치는 각각 PC 디코더와 PC에서 실행한 ARM 대역의 벽시계다. |
| 순정 DMB 앱과 디코더 경계 | **VERIFIED · WinCE 초기화와 기존 순정 ARM/대역** | WinCE에서 `DMB_Open :: NO DMB MODULE I2c value = 0xffff`. 기존 순정 ARM 실행은 `Lock → VID1 0x22080c → Unlock`의 성공 경계와 디코드 실패 분기를 확인했다. `Unlock`은 순정 앱의 표면 인계 지점이다. [순정 DMB 프레임 계약](../hardware/hardware-acceleration/GD13MY_H264_FRAME_CONTRACT.md) |
| 실제 DMB 성능 | **INFERRED · 시험 적합성**, **UNKNOWN · 수치** | 수신 가능한 DMB 입력과 VID1이 있는 환경이라면 튜너/서비스 준비, 첫 디코드, DirectDraw 표면 인계, LCD 갱신을 따로 잴 수 있다. 이번 WinCE에서는 튜너 검출에 실패해 영상 입력, 디코드, 표시, 드롭 및 선점·복귀 값을 얻지 못했다. Annex B 파일은 디코더 기준 입력으로 준비했다. DMB 송출·튜너 입력에는 해당 서비스 경로가 별도로 필요하다. |

## Android Auto 백엔드 대조

| 경로 | 관측과 적용 범위 |
| --- | --- |
| GDI | **VERIFIED** 가상 순정 UI 위 AA 투사와 후진 복귀. 링크된 소프트웨어 디코더로 30초 참조 프레임을 확인했다. |
| NEON | **VERIFIED · ARM/대역** NEON 패킹, 크롭, 스칼라 꼬리, WVGA 출력 및 CPU 기능 미지원 시 소프트웨어 복귀를 확인했다. 기존 두 DLL의 동등한 WVGA BGRA 변환에서 ARM 명령 수는 스칼라 17,282,901, NEON 3,222,268이었다. 출력은 바이트 단위로 같았고 색차 192개 경우도 통과했다. 명령 수는 실제 프레임 시간과 별개다. |
| DirectDraw | **VERIFIED · ARM/대역과 기존 WinCE** SDK 공급자 계약 9개, 점유·다시 열기·영구 거부·프레임 도중 선점을 검증했다. 기존 WinCE의 DirectDraw 경로에서 화면 출력, 14 ACK 및 후진 이후 순정 UI 복귀도 확인했다. [기존 WinCE DirectDraw와 GDI 폴백 결과](GD13MY_ACCEL_RECOVERY_FOCUS.md) |
| DSP | **VERIFIED · ARM/대역** VID1 프레임·버퍼 소유권 19개와 지원 밖 입력 4종의 소프트웨어 처리를 통과했다. **UNKNOWN** 실제 DSP, EDMA, LCD 처리 성능. |

네 백엔드 사이의 실제 프레임률이나 순정 DMB 대비 가속 차이는 **UNKNOWN**이다. 서로 다른 시험 경계에서 얻은 수치를 속도 순위로 합치지 않았다.

## MICOM 입력

가상 뷰어와 OEM 재생 도구에 폰, iPod 미디어, DMB, 라디오 소스 버튼을 추가했다. PC에서 눌림을 기억하고 대응하는 해제에서 한 번만 전송한다. 중복 눌림·해제와 Android Auto 키 큐 분리를 UART 단위 시험에서 검증했다. 물리 버튼 접점의 눌림·해제 인코딩과 길게 누르기는 **UNKNOWN**이다.

- **VERIFIED · 정적** 순정 MICOM의 `0x41148–0x41164`가 소스 상태용 `E0 02 14 source`를 만들고 `0x41194–0x411b0`가 표시 상태용 `E0 02 1B mode`를 만든다. `uComH_New.exe`의 `0x1ee4c`가 표시 변경을, `LibSystem.dll`의 `0x10323c → 0x103188 → 0x1024cc`가 `lRadioModeStart`, `lIPODModeStart`, `lTDMBModeStart`를 선택한다.
- **VERIFIED · 전송** 폰은 `E0 02 1B 04`. 라디오 `71`, iPod 미디어 `A5`, DMB `B8`는 각 소스 상태 뒤 `E0 02 1B 03`으로 AV 전환을 요청한다. 돌아올 때는 `E0 02 1B 02`, 순정 메뉴 키는 기존 `60 02 1E 01`을 사용한다. 미디어 버튼은 이번에 검증한 iPod 소스를 선택한다.

| 입력 | 순정 WinCE에서 확인한 처리 | 화면·기기 경계 |
| --- | --- | --- |
| 폰 | **VERIFIED** 시스템 관리자가 `BT 2` 요청을 받고 `BT NOT BT Complete` 분기에 들어갔다. | **UNKNOWN** 준비된 BT 모듈에서 폰 모드 진입과 화면 전환. |
| 라디오 | **VERIFIED** 소스 `0x71`, 반환값 1, 화면 8을 처리하고 `FM 1`을 캡처했다. | **UNKNOWN** 실제 주파수 수신 및 오디오 출력. |
| 미디어 | **VERIFIED** 소스 `0xa5`, 반환값 5, 화면 9를 처리하고 iPod 읽기 화면을 캡처했다. | **UNKNOWN** 연결된 미디어의 재생 및 오디오 출력. |
| DMB | **VERIFIED** 소스 `0xb8`, 반환값 2, 화면 21을 처리하고 `수신 가능한 채널이 없습니다`를 캡처했다. | **UNKNOWN** 영상이 있는 서비스의 진입·표시. |

첫 재생에서는 동의 화면이 LCD에 남았고 네 경로의 소스·표시 핸들러와 내비 메뉴 로그를 확인했다. 보정 데이터가 저장된 순정 복귀 APP으로 다시 부팅해 동의를 누른 뒤 라디오·미디어·DMB의 개별 LCD와 내비 복귀 LCD를 캡처했다. 폰 요청에서는 내비 LCD 해시가 그대로였다. 마지막 F2에서 순정 메뉴를 캡처했다. DMB 서비스나 영상의 첫 프레임 시간과 화면 전환 첫 픽셀 시점은 별도로 계측하지 못했다.

## 재현

아래 예시는 기존 Python 환경과 ARM 빌드를 사용한다. `--paced-scanout`은 10 Hz로 300개를 보내고, `--arm-build`를 주면 링크된 h264bsd에서 같은 프레임 번호를 다시 읽는다.

```powershell
$py = "$env:LOCALAPPDATA/i30-phase2-venv/Scripts/python.exe"
& $py tools/gd13my_countdown.py build/countdown --paced-scanout --arm-build build/gd13my-accel-recovery-focus/ce
& $py tools/verify_ce_vid1_video.py build/gd13my-accel-recovery-focus/ce
& $py tools/verify_ce_ddraw_output.py build/gd13my-accel-recovery-focus/ddraw/i30ddraw.dll --neon-build build/gd13my-accel-recovery-focus/ce
& $py tools/verify_gd13my_linked_neon.py build/gd13my-accel-recovery-focus/ce build/neon-ce-20261206-neon-bgra-bench-neon-chroma-bench
```

기존 가상폰 벤치의 `--native-menu`, `--stream-frames 12`, `--camera`, `--restore-map`, `--host-filetime` 조합으로 복귀 계측을 재실행할 수 있다. 순정 입력은 `verify_gd13my_oem_media.py --without-usb`의 `--ui-control` 또는 `--ui-replay`를 사용한다. 한 줄씩 `source radio down`, `source radio up`, `display navigation`, `menu`를 보낸다. `phone`, `media`, `dmb`도 같은 형태다. `stop`은 세션을 종료한다. 명령별 게스트 시각, UART 오프셋 및 캡처된 LCD의 이전 해시가 JSON에 남는다.

로컬 증거는 `build/gd13my-native-observation/`의 `camera/virtual-phone.json`, `camera/virtual-phone.progress.jsonl`, `countdown-arm.json`, `vid1-arm.json`, `ddraw-arm.json`, `neon-arm.json`, `panel-sources/`, `panel-lcd/`에 있다. Python 회귀 207개 중 204개 통과, 기존 환경 조건 3개는 건너뛰었다.
