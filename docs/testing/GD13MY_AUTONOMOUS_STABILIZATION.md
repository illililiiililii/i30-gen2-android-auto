# GD13MY PC 안정화와 순정 장치 검증

2026-12-08 KST. 시작점은 `0e85fc4`이며 순정 .061과 별도 PC 사본을 사용했다. 실기 설치 판정은 **HOLD**다.

## COM4와 순정 버튼음

**VERIFIED · WinCE.** `Uart4`의 `MemBase=0x18000000`, `Gpio=28`, `Irq=156`을 ROM 레지스트리에서 확인했다. `quart.dll`은 COM4에서 2바이트 간격의 8비트 UART 레지스터와 별도 16비트 FPGA 접근을 사용한다. 이전 레지스터 은행은 LSR을 0으로 읽었고 RX, TX 및 인터럽트가 없었다. 순정 `GDDPComH.exe`는 GPIO92를 내렸다가 올렸고, 첫 모형의 반대 극성에서는 수신 0바이트였다. 최종 모형에서는 GPIO28 상승에서 순정 드라이버가 IIR의 RX timeout을 읽고, FIFO에서 `\r\n*PSTU\r\n` 아홉 바이트를 가져간 뒤 인터럽트를 다시 열었다. 전송 재설정 없이 순정 앱이 `Normal Power On Invoked`에 도달했다. 같은 세션의 폰 버튼에는 계속 `BT NOT BT Complete`가 기록됐다. Windows Bluetooth 페어링 및 A2DP·AVRCP·HFP는 검증 대기다. [Parrot 계열 기동 알림 사양](https://fccid.io/m/0d176fd7eb69dd729c2babc684937124cf32d28fa6244616bf273b6f23f50643.pdf#page=19)

이전 순정 복원 사본과 COM4 모델 시험 네 회차에서 같은 앱 예외가 관측됐다. `btHAbigP.exe`의 반환 주소 `0x33b60` 직전은 28바이트를 복사하는 `coredll.dll` ordinal 1044 `memcpy` 호출이며 WinCE는 읽기 주소 0을 기록했다. `GDDPComH.exe`의 주소 저장 처리 `0x165ac`는 부트로더 업데이트 경로 `0x169e4`의 상태를 요구한다. 정상 부팅에서 임의로 주소 문자열을 주입하는 방식은 폰 메뉴를 활성화하지 않았다. 앱 메시지 인자의 생산자와 완료 이벤트는 추가 확인 항목이다.

**VERIFIED · WinCE.** `Faile BEEP`은 순정 `uComH_New.exe`에서 버튼음 허용 비트가 꺼진 경우였다. 순정 MICOM V850의 `0x597a6 → 0x5913c`는 `D0 49` 요청을 받고, `0x59d66`은 13바이트 `D0 59` 오디오 상태를 구성한다. WinCE `0x16824`가 세 번째 인자의 비트 1을 읽는다. 가상 MICOM이 이 상태를 회신하자 순정 앱의 `setBeepEnable -ON`과 안전 안내 버튼의 `D0 E1 01` 요청 1회를 확인했다. PCM 또는 실제 MICOM 효과음은 이 시험에서 얻지 않았다. 스피커 대신 게스트 UART와 MICOM 요청 횟수를 기록했다.

**VERIFIED · 원본 V850 코드.** `D0 E1`은 순정 WinCE의 WaveOut/PCM으로 돌아오지 않는다. MICOM `0x310f6 → 0x5ab9a/0x5abb2`가 비프를 예약하고, `0x561b2`와 `0x56296`가 별도 오디오 DSP의 I2C 주소 인자 `0x38`로 처리한다. 예약된 소리 종류에 따라 설정 `0d 03 81 00 00 02/03`을 쓰고 트리거 `0d 11 03 08 00`을 보낸다. 호출부의 숫자 상수는 예약 함수에서 사용하지 않으므로 파형·길이 근거가 되지 않는다. 가상 비프 발생기와 순정 경고음 검증은 후속이다.

## 디스크와 복구

D: 여유 공간을 8.47에서 10.82 GiB로 확보했다. 이전 VID1 시험 스테이징의 지도 조각 세 개가 순정 원본 및 최종 후보와 SHA-256까지 일치해 해당 복제본 2,527,564,100바이트를 정리했다. 보관된 복구 저널로 MBR과 BPB를 모두 확인했다. DiskA는 시작 LBA 1을 유지했고, 524,287 → 524,286 → 524,285섹터로 두 차례 각 512바이트 줄었다. 재포맷을 재실행하지 않고 이 결과를 감사할 수 있다. 일반 OEM APP 적용에서 파티션 길이가 유지된 기존 기록과 구분한다. [기존 WinCE 셸 경로와 일반 적용](GD13MY_TFAT16_SERVICE_FOLLOWUP.md)

복구 설치기는 기존 DiskA 길이를 `CreatePartition`에 재사용하고, 실제 순정 파티션 드라이버가 배치할 때 LBA 0을 예약하면서 길이가 1섹터 줄어든다. TFAT16 저널 두 개의 실제 데이터 영역은 모두 LBA 321부터 32,747클러스터, 총 268,263,424바이트다. 미할당 끝부분이 14 → 13섹터가 되어 관측한 TFAT16 재복구에서는 할당 가능한 클러스터 수가 같았다. 외부 USB 사본을 검사할 때 순정 설치기와 APP에 더해 순정 `install.md5`의 SHA-256을 확인한 뒤 셸 도구를 빌드한다.

```powershell
$py = "$env:LOCALAPPDATA/i30-phase2-venv/Scripts/python.exe"
& $py tools/audit_gd13my_fat16_recovery.py build/accel-recovery-trial/restored/merged.img `
  build/gd13my-tfat16-followup/shell-service/writes.bin --geometry-only `
  --next-recovery build/gd13my-tfat16-followup/repeat/writes.bin
```

## 통합 시험 실행

`tools/run_gd13my_virtual_phone.ps1 -Stress`의 기본 연속 부하는 10,800초다. `-SoakSeconds`로 짧은 회차를 분리하고 `-Cycles`로 재시작 횟수를 지정한다. `-Acceleration directdraw`는 색상 키가 수정된 공급자를 사용한다. 결과 JSON의 `soak_requested_seconds`와 `soak_elapsed_seconds`를 함께 확인한다.

**VERIFIED · 연속 6,900.566초.** 카메라와 DirectDraw를 포함한 당시 에뮬레이터를 한 번 부팅해 가상 USB 여섯 회차를 진행했다. 전송한 영상 26,212개에 모두 ACK를 받았고, 순정 후방 CCDC 픽셀 버퍼 238회 쓰기와 순정 IRQ24 확인 238회를 기록했다. 여섯 회 모두 후진 선점, 후진 중 터치 차단, 해제 뒤 투사 픽셀 복귀를 확인했다. 게스트 시각 기준으로 선점은 57–64 ms, 해제 뒤 투사 픽셀 복귀는 1.66–1.74초였다. 최종 USB 해제 후 순정 메뉴를 열고 수동 AA 재실행의 첫 프레임까지 확인했다. Windows 핸들은 시작 294, 종료 전 284였고 샘플의 private memory는 548.65–575.84 MiB였다. 138개 필드 계측 블록은 모두 완결됐고 D: 하한 중단은 발생하지 않았다.

이 회차는 당시 DirectDraw와 30초 카메라 변경을 포함한다. 이후 LCD 최적화, DMB 및 PCM 캡처는 별도 시험 결과를 참조한다. 전체 10,800초 연속 시험과 실제 스마트폰 시험은 이번 회차 범위에 포함되지 않는다. 보고서와 픽셀은 `build/gd13my-autonomous-stability/directdraw-6900s/`에 보관했다.

## WinCE VID1 호스트 디코드

**VERIFIED · 가상 WinCE.** 선택형 경로는 .061의 원래 `videodev.dll` 코드 서명과 실행 가능한 페이지 매핑을 확인한다. 두 가상 USB 세션에서 실제 `VID_IOControl` 진입점 `0xd35b9cd0`의 H.264 초기화 두 번과 디코드 40회를 처리했다. Windows D3D11VA가 40프레임을 디코딩했고 호출자가 넘긴 게스트 RAM에 30,720,000바이트의 UYVY를 기록한 뒤 성공을 반환했다. 두 슬롯을 해제했다. 영상 ACK는 22/22와 18/18이었고 최종 LCD 세 지점이 녹색으로 갱신됐다. 가상 후진 선점 뒤 투사와 순정 화면이 돌아왔다. 이 에뮬레이터는 VID 요청을 동기로 완료한다. 실제 C64x+, 물리 EDMA, 캐시 일관성 및 DMB 튜너는 별도 검증 범위다.

동일 800×480 Annex B 60프레임을 호스트 UYVY 출력 버퍼에 기록했을 때 세 백엔드의 SHA-256은 일치했다. 시간은 호스트 벽시계이며 RSS 증가는 각 경로의 호출 직전 기준이다.

| 호스트 백엔드 | 프레임 처리 중앙값 | 처리량 | 프로세스 CPU 시간 | RSS 증가 |
| --- | ---: | ---: | ---: | ---: |
| 소프트웨어 | 0.868 ms | 672.3 FPS | 0.297 s | 6.20 MiB |
| D3D11VA | 3.024 ms | 244.1 FPS | 0.500 s | 17.12 MiB |
| DXVA2 | 3.088 ms | 212.4 FPS | 0.266 s | 28.51 MiB |

기본 소프트웨어 경로를 유지했다. 선택형 호스트 가속은 `--vid1-host-backend d3d11va` 또는 `dxva2`로 설정한다. 하드웨어 디코드가 실패하면 기존 호스트 H.264 디코더의 소프트웨어 재개를 사용한다. 게스트가 지원 범위 밖 입력이나 표면을 제출하면 기존 AA 폴백을 사용한다.

후속 변경은 한 VID1 슬롯에서 변환기를 재사용하고 PyAV UYVY 평면을 Unicorn RAM에 직접 복사한다. 게스트가 제출한 페이지와 쓰기 권한을 매번 확인하고 피치의 패딩은 보존한다. 800×480 입력 60프레임을 모드별로 두 번 비교했을 때 스팬 SHA-256은 동일했다. 연속 1600바이트 피치의 변환·복사 중앙값은 소프트웨어 0.530 → 0.379 ms, D3D11VA 0.609 → 0.487 ms, DXVA2 0.589 → 0.507 ms다. D3D11VA 전체 호출은 2.502 → 2.223 ms였다. GPU 디코더는 게스트 RAM에 쓸 프레임을 여전히 한 번 읽어 온다. 별도 단위 시험에서 분리된 게스트 페이지에 걸친 피치와 가드 영역을 확인했다.

DISPC의 불투명 UYVY 키 합성은 RGB565의 두 바이트를 같은 픽셀에서 비교해 한 행의 RGB를 선택한다. 800×480 호스트 합성 시험에서 픽셀 SHA-256이 일치했고, 드문 컨트롤을 포함한 영상의 중앙값은 93.388 → 10.561 ms, 교차 패턴은 115.191 → 14.255 ms였다. 반투명 레이어는 기존 산술을 사용한다. 이 수치는 WinCE 전체 프레임률과 별개인 호스트 합성 시험이다.

뷰어는 프로세스 CPU, 화면 변경률, Tk 제출 시간 및 게스트 LCD 스냅샷부터 Tk 제출까지 걸린 시간을 표시한다. GPU 수치는 Windows PDH가 반환한 뷰어 프로세스의 엔진별 사용률 중 최대다. 실제 D3D11VA 연속 디코드 검사에서 29.0%, 29.4%를 읽었고 PDH 조회는 각각 2.35, 1.36 ms였다. 카운터 또는 프로세스 인스턴스가 없으면 뷰어에 수치가 표시되지 않는다. [Windows PDH 배열 조회](https://learn.microsoft.com/en-us/windows/win32/api/pdh/nf-pdh-pdhgetformattedcounterarrayw)

## 후방 영상 및 GPS1 입력

**VERIFIED · 가상 WinCE.** `camera.dll`의 ADV7180 I2C2 주소 `0x21`, ISP `0x480bc000` 및 CCDC `0x480bc600`을 대조했다. 순정 드라이버가 NTSC 상태를 읽고 물리 `0x84177000`을 지정했다. 데스크톱 시험에서 캡처 버퍼 쓰기 167회와 순정 IST의 IRQ24 확인 167회를 얻었다. 이어진 가상폰 시험에서 720×576 UYVY 캡처 버퍼를 읽는 순정 DISPC VID2의 700×476 입력과 800×480 출력을 확인했다. 첫 시험 영상의 27초 표시와 순정 주차선이 최종 LCD 픽셀에 함께 나타났다. 후진 해제 뒤 AA 영상이 복귀했다. [ADV7180 상태 레지스터](https://www.analog.com/media/en/technical-documentation/data-sheets/adv7180.pdf#page=24) · [OMAP3 CCDC 레지스터](https://sources.debian.org/src/linux/6.1.4-1/drivers/media/platform/ti/omap3isp/ispreg.h)

**VERIFIED · 정적·장치 단위 시험.** 순정 `GPS1:` 속도 스레드가 기다리는 이벤트는 GPIO57의 시스템 인터럽트에 연결된다. 순정 IOCTL은 GPIO93을 후진 입력으로 읽는다. COM2 시험 GPS의 속도 제어를 GPIO57에, 뷰어의 후진 상태를 GPIO93에 연결했다. 4,000펄스/km는 시험 프로필이며 실제 차량 보정값은 확인되지 않았다. 순정 Trimble/GNB fix와 지도 위치 적용은 미검증이다.

COM2의 NMEA 수신을 끈 경우에도 차량 속도 입력은 계속 발생한다. 뷰어의 GPS1 표시는 생성 펄스와 GPIO 상태를 실제로 지운 횟수를 함께 기록한다. 순정 `DrFish.exe`의 GNB 입력은 `#` 또는 `$` 헤더, 공백 구분 필드, `&`와 8비트 덧셈 체크섬을 사용한다. `GPRMC` 문자열은 `0x475b8`에서 생성하는 NMEA 출력이다. 이 경계에서는 COM2에 진단용 NMEA를 써도 실제 GNSS fix가 생성되지 않는다.

**VERIFIED · 순정 ARM 메시지 파서.** `--virtual-gps --gps-protocol gnb`는 `DrFish.exe`가 제어하는 GPIO1 리셋 해제 뒤 COM2로 `#STAT 0 506 &67`을 보낸다. 순정 수신기 파서 `0x4a72c`와 처리기 `0x4b5ac`는 이 메시지의 ROM 버전을 506으로 읽었다. 마지막 공백을 빼면 같은 체크섬으로도 순정 토크나이저에서 버전 필드를 잃는다. 첫 전체 WinCE 회차에서 낮음을 리셋으로 처리한 모델은 기동 메시지를 한 건도 보내지 못했다. 순정 앱이 GPIO1을 높인 뒤 100 ms를 기다리고 내려서 다시 200 ms를 기다리는 순서를 반영했다. 이후 순정 펌웨어 패치 단계와 GNSS 위치는 검증 대기다.

**VERIFIED · 가상 WinCE.** 뷰어에서 36 km/h를 설정하고 0으로 되돌렸다. 순정 GPS1 쪽 GPIO가 생성한 27,189펄스를 모두 확인했다. 리셋 극성을 반영한 최신 뷰어에서도 COM2의 GNB 메시지 송신은 아직 0회였다. 지도에 새 위치와 속도 표시가 반영되는 단계는 확보하지 못했다.

## DMB 영상과 가상 라디오

**VERIFIED · 순정 ARM 디코더 호출과 호스트 D3D11VA.** `tools/gd13my_countdown.py --dmb-ts-only`로 30초, 352×240, 10 FPS의 H.264 MPEG-TS를 생성했다. 호스트에서 역다중화한 액세스 유닛을 .061 `GDDTDMB.exe`의 ARM 경로에 넣어 표면 `Lock → VID1 IOCTL → Unlock`을 실행했다. D3D11VA가 300/300 프레임을 디코딩했고 Unlock에서 번호를 검사했다. UYVY 50,688,000바이트, 디코드 총 0.287초, 변환과 게스트 복사 0.085초를 기록했다. 이 ARM 시험은 DMB 앱의 네이티브 역다중화, 채널 진입 또는 최종 LCD까지 포함하지 않는다.

**VERIFIED · 순정 ARM 튜너 검색.** I2C1 `0x40`의 연결 확인 레지스터는 논리 주소 `0x0e56`이다. 16비트 서브 주소가 WinCE 순서로 치환되어 I2C 데이터 바이트 `0e 56`으로 전송된다. .061 `dmb.dll`의 RF 행 3에서 181.280 MHz를 구별하고 16비트 레지스터, 초기화, PHY 동기화, 384바이트 FIC 및 CRC를 구현했다. 원본 ARM 코드 `0x10005c30`은 183.008 MHz에서 실패하고 181.280 MHz에서 `GD13MY PC / PC COUNTDOWN`을 영상 서비스 테이블에 한 건 등록했다. 튜너 분리 뒤 순정 읽기는 `0xffff`다. 이 시험은 Windows CE의 CEDDK I2C 호출과 시간 함수를 대역 처리한다. 전체 WinCE UI에서의 스캔과 SPI3 영상 전송은 별도다. [INC 계열 레지스터와 FIC 흐름](https://github.com/LineageOS/android_kernel_samsung_smdk4412/blob/lineage-17.0/drivers/media/tdmb/t3900/INC_PROCESS.c)

**VERIFIED · 장치 단위 시험.** `--virtual-dmb --dmb-ts <경로>`는 256 kbit/s 시험 MPEG-TS를 McSPI3 RX0 `0x480b803c`에서 SDMA로 전달한다. 원본 `dmb.dll`의 188바이트 패킷 여덟 개, 4×376 요소 및 두 RX 디스크립터를 기준으로 게스트 버퍼 쓰기, 완료 IRQ, 링크 전환과 중지 후 전송 중단을 검증했다. 파일을 끝까지 보내면 null TS 패킷을 보낸다. 순정 앱의 실제 SPI3 IRQ 수신 및 LCD 갱신은 전체 WinCE에서 따로 확인한다. [DMA4 레지스터 비교](https://git.zx2c4.com/qemu/tree/hw/omap_dma.c?id=317b7e67dbeaf8e59c5ed45fa37a9fe0c3d1d6b0)

**VERIFIED · 순정 ARM MPEG-TS 역다중화와 재생 조건.** `GDDTDMB.exe`의 `0x4fc88`이 원래 PAT·PMT를 읽고 H.264를 선택했다. H.264 구분자가 포함된 기존 시험 TS에서는 `0x7f104`의 비트 버퍼가 직전 NAL의 상태를 남겨 352×240을 128×480으로 해석했다. 새 시험 TS는 PES 길이와 클록을 유지하며 구분자만 Annex B 선행 제로 바이트로 대체한다. 같은 ARM 호출이 TS 35,532바이트를 읽고 352×240을 확인했고 D3D11VA도 카운트다운 300/300 프레임을 처리했다. `DMB1:`의 `0x220850`에 연결되는 순정 계산에는 신호 지표 20과 VBER 품질 100이 나왔다. 두 값은 가상 단일 채널에만 적용했으며, 순정 영상 코드의 재생 조건은 각각 3 초과 및 30 이상이다.

```powershell
$py = "$env:LOCALAPPDATA/i30-phase2-venv/Scripts/python.exe"
& $py tools/gd13my_countdown.py --dmb-ts-only build/dmb-transport
& $py tools/verify_ce_dsp_frame_lease.py --dmb-video-ts build/dmb-transport/gd13my-dmb-reference.ts `
  --dmb-host-backend d3d11va --compiler $ceCompiler --stock-disk $stockDisk --output build/dmb-arm-host
& $py tools/verify_gd13my_dmb_tuner.py $extractedDmbDriver
```

**VERIFIED · 장치 단위 시험.** `--virtual-radio`는 순정 `LibRadio.dll`의 `49` 요청에 V850 형식의 `59` 상태를 보낸다. 뷰어에서 FM1, FM2, AM을 선택하고 시험 방송국을 탐색할 수 있으며, 주파수는 대역별로 유지된다. 선택형 `시험 방송 오디오`는 맞춘 가상 방송국의 구분용 PCM을 호스트 오디오 믹서로 보낸다. 미디어나 DMB를 선택하면 라디오 스트림을 지우고, 실제 게스트 미디어가 도착하면 시험 방송을 양보하며, 안내가 들어오면 시험 방송을 감쇠한다. 이 PCM은 외부 튜너를 대신하는 시험 신호다. 실제 RF·순정 SAF7730 방송 수신은 미구현이다.

**VERIFIED · 가상 WinCE UI.** 순정 라디오 화면이 FM2의 101.1 → 107.7 MHz 전환을 표시했다. 순정 DMB TV 화면에도 진입했다. 이 WinCE 회차에서는 DMB 주소 `0x40`이 초기화 레지스터를 접근했으나 채널 잠금 요청이 0회였다. 별도 `0x41` TPEG 튜너는 잠금을 393회 요청했고 DMB 채널과 SPI3 스트림은 시작하지 않았다. 채널 등록과 영상은 위 ARM 및 장치 단위 시험 범위다.

FM 화면에서 현위치 F3가 내비 입력만 보내던 동작을 수정했다. 이제 내비 F2·F3·F4는 먼저 순정 MICOM의 내비 표시 모드를 요청한다. 최신 뷰어에서 FM2 → F3 → `NAVI : Complete OK` → 실제 지도 픽셀을 확인했다.

최종 데스크톱에서도 후진을 켜 순정 주차선이 카운트다운 24초와 프레임 번호 위에 합성된 것을 확인했다. 후진을 해제하고 순정 지도를 띄워 뒀다. 스피커 음량은 시작할 때 0으로 설정했다. 최종 Python 회귀는 235건 중 232건 통과, 3건 생략이다.

**VERIFIED · Windows 로컬 어댑터.** `--virtual-bluetooth`는 COM4 가상 상태와 Windows Classic Bluetooth 라디오 상태를 각각 표시한다. 호스트에서 연결 허용 상태의 라디오 한 개를 확인했다. Windows의 시스템 A2DP 수신 API는 별도 승인된 연결이 필요하다. 순정 COM4와의 오디오·제어 브리지와 순정 폰 메뉴 활성화는 검증 대기다. [로컬 라디오 API](https://learn.microsoft.com/en-us/windows/win32/api/bluetoothapis/nf-bluetoothapis-bluetoothfindfirstradio) · [시스템 A2DP 수신 API](https://learn.microsoft.com/en-us/uwp/api/windows.media.audio.audioplaybackconnection)

**VERIFIED · 장치 단위 시험.** 가상 COM4는 순정 `TIMBRE_PARAM.dat`에 있는 숫자 인자 15종의 아날로그 오디오 설정을 받아 UART로 응답한다. 잘못된 인자는 승인하지 않으며, `AT*POFF` 뒤 다음 기동에는 GPIO 리셋이 필요하다. 가상 값으로만 동작하며 Windows 페어링이나 외부 오디오 라우팅에는 연결되지 않는다. [Parrot 전원 종료 시퀀스](https://fccid.io/m/0d176fd7eb69dd729c2babc684937124cf32d28fa6244616bf273b6f23f50643.pdf#page=20)

## 무음 호스트 PCM 시험

`-CaptureGuestPcm wave` 또는 `dma`는 가상폰에서 400 Hz 시험 PCM을 보내고, 순정 버퍼 승인 또는 McBSP DMA가 받은 비무음 PCM을 WAV로 확인한다. 같은 호스트 믹서 블록에서 순정 안내와 미디어가 함께 활성인 경우를 별도 집계한다. 이 선택은 가상 마이크 경로를 열지 않으며 PC 스피커를 사용하지 않는다.

기존 프로토콜 시험은 PCM 한 블록의 ACK 직후 STOP을 보냈다. 게스트 DMA 완료를 조사하는 캡처 모드에서는 20 ms 블록 24개를 ACK에 맞춰 보내고 마지막 ACK 뒤 게스트 시간 350 ms를 둔다. 그 뒤 STOP과 같은 미디어 채널의 재시작을 각각 확인한다. 기본 프로토콜 시험의 단일 블록 동작은 유지한다.

최신 DSP와 PCM을 함께 확인한 첫 회차는 두 영상 세션 뒤 순정 USB가 `EXT_USB_PortChange(No MassStroage)`와 `SetWaitingStatus g_bAttach`를 기록했지만 기존 시험이 요구하는 폴링 문자열이 없어 대기했다. 이 회차의 휘발성 시험 사본을 종료하고 로그를 보존했다. 시험기는 이후 가상 케이블이 실제 분리됐고 순정 표시 해제와 해당 두 알림을 받으면 진행하며, 게스트가 idle이어도 시험 수명주기 검사를 계속한다.

후속 WaveOut 캡처 회차 124.385초에서 가상 WinCE의 D3D11VA가 48/48프레임을 디코딩해 36,864,000바이트를 기록했고, 두 슬롯을 반환했다. 순정 메뉴로 복귀했다. CLEANUP 한 건은 이미 매핑되지 않은 게스트 범위로 실패했다. WaveOut 승인 버퍼는 20,480바이트였고 48 kHz 스테레오 WAV 5,760프레임은 전부 무음이었다. 두 번째 세션의 카메라 포커스와 PCM 재시작 조건도 이 회차에서 통과하지 못했다. 오디오 동시 출력과 최신 DSP 경로의 카메라 전환은 후속 검증으로 둔다. 순정 안내의 비무음 McBSP 캡처는 별도로 보존한다. [순정 안내 PCM](GD13MY_EMULATOR_HARDWARE_FIDELITY.md#순정-안내-pcm)
