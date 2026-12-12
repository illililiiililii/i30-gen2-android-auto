# GD13MY .061 영상 경로 독립 감사

2026-12-12 KST. 실기 가속 승인과 설치는 HOLD다. 순정 매체에서 읽은 코드, ARM 명령 실행, 모의 드라이버, 실폰을 붙였던 게스트 로그를 구분했다. 이 감사에서 본체와 폰에는 접근하지 않았다.

## 기존 지연의 하한

C:/Users/Admin/astra27/usb.log를 다시 합산했다. GDI 소프트웨어 99개 창에서 732,424 게스트 ms, 표시 328장, 시스템 busy 99.94%, software pictures 336장, 표시 실패 1장과 억제 7장이었다. decode_calls_ms 합계는 342회 55,652ms, presentation_samples_ms 합계는 328회 471,197ms다. 후자는 성공한 i30_video_push 호출에 디코드와 화면 출력을 함께 포함한다. 디코드 시간 전부를 성공 구간에 배분해도 그 안의 **415,545ms 이상(88.2%, 표시당 약 1,267ms)** 이 h264bsdDecode 밖이다. H.264 가속 하나로 지연이 해소된다고 볼 근거가 없다. 이 로그로 색상 변환과 StretchDIBits를 분리할 수 없다.

평균 1,436.576ms는 성공 push 구간이고 전체 표시율은 게스트 기준 0.448fps였다. 30fps의 프레임 예산은 33.33ms다. 폰에서 관측한 포커스 응답 지연 24.810초와 호스트 30분은 다른 시계다. Guest GetTickCount의 차를 폰의 지연으로 간주하거나 게스트 전체 CPU busy를 AA의 CPU 점유로 돌릴 수 없다. 지도·순정 AV 및 에뮬레이터 스케줄링도 따로 재야 한다.

## 순정 경로의 근거

읽기 전용 stock-diska.img의 FAT 시작 오프셋 1,048,576, 순정 BSP/0002dfc7_kernel의 ROM 디렉터리 및 압축 해제한 구간을 사용했다. ARM 리틀엔디언 코드에서 PE import/export, 리터럴, 호출부와 요청 오프셋을 대조했다. 주소는 PE의 선호 가상주소, ROM 모듈은 RVA다. SHA-256 앞 16자리는 동일 파일 식별용이다.

|대상|지문|확인한 연결|
|---|---|---|
|LibSystem.dll|7821aa8c5d2f0580|LibVideo의 lVideoShowRearView를 가져온다.|
|LibVideo.dll|9a68a11ee3ce4044|lVideoShowRearView 0x101148 → 0x101c84. VideoThreadProc 쪽 0x104e68 → 0x103bb4 ShowCameraInput, 0x103c8c CAM1:, 0x103ce4 LockOverlay 실패 처리, 0x103d84 및 0x103f04 등의 DeviceIoControl. DirectDrawCreate 0x103208, 오버레이 지원 확인 0x1032f4, 원본·대상 크기 설정 로그 0x103898/0x1038c4.|
|camera.dll RVA 0x1000 구간|adb675a7fedf83a0|0x2854에서 0x3c 크기를 검사하는 분기는 너비 720, 높이 0x1fb 또는 0x240을 비교한다. 0x15d4/0x15ec PAL·NTSC, 0x1654 physical buffer, CameraIst와 TVP5150/ADV7180, scaler 관련 문자열이 있다. 이 높이를 실제 표시 해상도로 단정할 수 없다.|
|ddraw.dll RVA 0x1000 구간|a791a99a457eb0cd|0x4308, 0x437c 부근 Lock/Unlock 처리와 LibVideo의 DDRAW 의존성이 있다.|
|ddi.dll RVA 0x1000 구간|d451441d07fbcf9c|0x11c64/0x11c74, 0x2f644/0x2f668 등에서 UYVY 및 YUY2 FourCC를 읽는다.|
|GDDTDMB.exe|ef49d83e77d04305|0x56514 VID1:, 0x558c4 영역 INIT 0x220808, 0x5598c 영역 DECODE 0x22080c. 영상 루프 0x5b8f8/0x5b8fc에서 출력·입력 VA를 요청 +0x2c/+0x20에 놓고 0x5b974에서 디코드 래퍼 호출. 요청 556바이트, 별도 결과 4바이트.|
|videodev.dll|8ea6bc31284d8225|VID_IOControl 0x10009cd0. DSP1: 0x1000ac28. 0x1000b1fc/0x1000b208에서 +0x2c/+0x20을 읽고 PA를 +0x30/+0x24에 기록한다.|
|dsp_bridge.dll|4e70275cd88034a6|0x10255758 InterruptInitialize, 0x102553a4 InterruptDone. 0x10255a24 WaitForMultipleObjects(2, …, 10000), 반환 1과 비교 후 TIMEOUT 또는 GetDspReply 경로. 0x10256e84 등에서 DSP 프로그램 재적재 시 MBOX 상태 처리. 해당 타임아웃은 실측 완료 시간이 아니다.|

후방은 CAM1:의 입력과 이미 확보한 오버레이 표면을 연결한다. PAL/NTSC 비디오 디코더 초기화는 존재하지만 이 표시 분기에서 AAP나 H.264 슬라이스, VID1 호출의 근거는 없었다. UYVY/YUY2 지원, 물리 버퍼, 스케일 설정만으로 실제 PCB의 입력 칩, 선택 FourCC, DMA 완료, 스케일·색변환의 실행 주체와 캐시 일관성을 확정할 수 없다. DMB는 VID1을 거친다. 확인한 호출부에 VID2: 사용 근거는 없다. 카메라 버퍼 또는 입력 제어를 AA가 공유하는 변경은 하지 않았다. 재사용 가능한 부분은 별도 DirectDraw 표면의 소유권 검사와 UYVY 표시 방식이다.

## DSP 검토 및 결함 주입

- 실험 모드는 VID1 장치와 전용 메모리 할당을 이용한다. 드라이버가 DSP1과 통신한다. AA에서 DSP 이미지를 적재하거나 물리 주소를 추측하지 않는다. .061 DMB의 요청 길이와 포인터 배치, pitch = 폭 × 2, codec 6, 초기화·동기 DECODE 호출 형태를 대조했다. DMB 표면과 AA 별도 할당 메모리의 캐시 속성이 같은지는 미검증이다.
- Annex B SPS/PPS를 보존하고 Baseline 66, level ≤31, 최대 800×480, crop 없는 스트림으로 제한한다. SPS/PPS 변경, 지원하지 않는 슬라이스·여러 영상의 혼합, 300KiB 입력 또는 2MiB 이력 한도 등에서는 소프트웨어로 넘어간다. IDR부터의 이력을 화면에 내지 않고 재생한다. SPS 파싱 성공은 실제 DSP 지원의 증거가 아니다.
- **P1, 실기 가속 HOLD**. 0x10009db8 → 0x1000b2a4는 +0x74 슬롯의 1..16 범위를 검사하고 0x1000b398에서 +0x4c 테이블을 갱신한다. 0x10009fd0 → 0x1000b6a8은 +0x18c와 별도 +0x10c 테이블을 다룬다. +0x18c가 0일 때 후속 명령이 성공으로 보여도 디코더 해제를 증명하지 않는다. 기존 DLL은 DECODE 응답에서 +0x74를 3에서 4로 바꾼 ARM 모의 드라이버에 다음 요청을 슬롯 4로 보냈다. 실기에서 이런 응답을 관측했다는 뜻은 아니다.
- ce_dsp_video.c는 DECODE 전후 소유 슬롯을 대조하고 INIT·DECODE·CLEANUP 후 다른 테이블의 슬롯이 0인지 확인한다. 모호하면 추가 대상 접근을 중지하며 핸들·매핑을 격리한다. 이때 재생이 계속돼도 반환 실패로 취급한다. 격리는 리셋까지 자원을 유지한다. 앱 내부 이름 있는 이벤트가 OEM DMB와 배타적이라는 근거도 없다. 출력 표면의 후방 선점은 DSP 실행 정지와 별개다. DMB와 동시 사용, 장시간 반복, 반환 직후 재시작은 본체 검증 전 승인할 수 없다.

## 비용과 계측 범위

wire->receive는 메시지별 조립 버퍼를 채우고 같은 루프에서 i30_video_push, 표시, VIDEO ACK를 직렬 실행한다. 별도 디코더 대기열에서 프레임이 수분씩 쌓인다는 증거는 없다. 단일 스레드가 디코드·표시·ACK 송신 중이면 다음 오디오 포커스나 제어 메시지를 읽지 못한다. 입력은 MOVE를 합치고 한 번에 최대 4개, 최소 20ms 간격으로 확인한다. 이 간격은 응답 보장이 아니다. 헤더 수신 대기 중에는 poll 콜백이 가능하나 TLS 페이로드 수신·디코드·동기 표시 중에는 지연될 수 있다. TLS 컨텍스트와 재사용 버퍼를 두 스레드에서 동시에 사용하거나, 참조 프레임을 버리거나, ACK 시점을 앞당기는 변경은 하지 않았다. 폰/USB 상류 적체는 미확인이다.

작업량 하한은 800×480 유효 화소 한 장, 30fps, 패딩과 캐시 및 레퍼런스 접근을 제외한 계산값이다.

|경로|명시적 동작|최소 읽기 + 쓰기, MB/s|
|---|---|---|
|GDI 소프트웨어|I420 576,000B 읽기와 BGRA 1,536,000B 쓰기|63.36, 추가로 GDI의 BGRA 읽기만 46.08|
|NEON 소프트웨어|같은 BGRA 입출력. IsProcessorFeaturePresent(0x8000001b) 실패 시 스칼라|동일한 하한|
|DirectDraw 소프트웨어|I420 메시지용 복사 1회, 표면에서 I420 → UYVY 768,000B|34.56 + 40.32|
|VID1 + DirectDraw|디코더가 생성한 UYVY를 메시지 버퍼와 표면에 각 1회 복사|46.08 + 46.08, DSP 자체 출력 쓰기 제외|

프로세스 간 메시지 전달의 추가 복사, 스캔아웃, USB·TLS·코덱 및 DMA 접근은 표에 포함하지 않았다. DirectDraw의 동기 SendMessageW 반환은 LCD 표시 완료가 아니다. 버퍼 수명 보장 없이 비동기로 바꾸면 수신 쪽에서 해제된 메모리를 읽을 수 있다. 표시 불가나 자원 손실 시 GDI 폴백이 가능하므로 요청 모드와 실제 출력 횟수를 함께 확인한다.

**비배포 전용** --field-accel-detail에서만 다음 8개 행을 기존 5초 단위 묶음에 넣는다. 기존 DiskA3 opt-in과 128KiB 한도, 한 묶음 한 번 쓰기, 짧은 쓰기 시 중지는 유지한다. 순환 시 이전 기록이 없어지므로 반드시 보존 구간을 확인한다. 폰 식별값이나 평문을 기록하지 않는다. tools/gd13my_field_accel_log.py의 guest_stage_totals는 같은 tick의 완전한 묶음만 합산한다.

|행|첫 값 / 둘째 값|
|---|---|
|rx_calls_bytes|영상 단계 USB IN 제출 수 / 양수 수신 바이트|
|rx_waits_ms|미완료 시 sleep 횟수 / 제출부터 닫기까지 누계 ms. 헤더 poll 콜백 포함|
|tls_chunks_ms|BearSSL recvrec_ack 호출 수 / 해당 처리와 recvapp_buf까지 누계 ms. TLS 레코드 수와 다를 수 있음|
|plain_copy_bytes_ms|인증 후 평문 복사 바이트 / 누계 ms. 영상 버퍼 증가 시 첫 조각 추가 복사 포함|
|aap_messages_ms|성공 수신 수 / 전체 wire->receive ms. 위 구간을 내포|
|video_bytes_ack_ms|헤더를 제외한 ACK 송신 대상 영상 바이트 / ACK 송신 호출 ms|
|bgra_gdi_ms|스칼라 또는 NEON BGRA 변환 / 해당 StretchDIBits ms. RGB565 미포함|
|ddraw_copy_send_ms|전송용 표면 데이터 복사 / 동기 표시 메시지 전체 ms|

기존 decode_calls_ms는 h264bsdDecode 또는 VID1 DECODE에 사용한 시간이다. 패킷 검사·버퍼 예약·조립을 포함한 모든 단계가 배타적이지 않다. 짧은 구간은 시계 해상도로 0ms일 수 있다. GetTickCount 자체의 비용도 있다. 게스트 구간을 합쳐 종단 지연을 산출하지 않는다.

선택적 --video-fast-poll은 위 진단 빌드에서 영상 단계 USB IN이 처음 미완료일 때만 Sleep(1), 이후 Sleep(10)을 쓴다. 기본은 모두 10ms다. 512바이트마다 10ms씩 한 번 기다리는 가정이면 그 대기만으로 상한이 51,200 B/s다. 항상 즉시 완료한다면 개선 여지가 없다. 대기 중 재확인 비용과 CPU busy가 늘 수 있다. TLS 검증·시간 제한, AOA/버전/핸드셰이크, OUT 대기, 취소 및 ACK 규칙은 유지한다. 실측 전 일반 배포에 반영하지 않는다.

## 재현과 제한

두 빌드 모두 tools/build_ce_usb.py, --runtime-acceleration --night-sensor --audio-playback --audio-capture --aoa-manufacturer Hyundai --field-accel-detail, 기존 BearSSL 0.6과 h264bsd를 사용했다. --video-fast-poll만 구분했다. 로컬 실폰 시험 자료를 보존한 127개 파일 중 i30aa.exe, i30usb.dll, i30nav.dll만 교체하고 FAT 두 사본, 파일 해시, 기준 디스크에서 64KiB 단위 델타 복원 결과를 대조했다. 설치 APP과 구분하며 로컬 인증 자료 및 델타는 외부에 제공하지 않는다.

|C:/Users/Admin/astra27/aa/video/ 파일|i30usb.dll SHA-256|복원 디스크 SHA-256|
|---|---|---|
|timing.delta.gz|cea8f04c767f38a25250953b053a22df2da1fa7d8460f432121f3e55967595b8|ef39f00853b4b1d4a52f55a5c6548aa96db81a3b99cf7143bd742c34c6de7828|
|timing-fast.delta.gz|89dc8564e173c2283098803bac6f31b20887fd99f70913e86fcbb7c7267bcfbe|66f36ab0877712a71f51ce18c013d5920a83f75e001e1a1f2b42e40e57f546c6|

- 두 빌드에서 emulate_ce_usb.py와 verify_ce_vid1_video.py 통과. 후자는 320×240부터 800×480까지 정상 4종을 포함해 26개 모의 사례, 추가로 지원하지 않는 H.264 입력 4종을 실행했다. INIT·DECODE·CLEANUP 중 별도 슬롯 오염 및 DECODE 소유 슬롯 변경 시 이후 잘못된 요청이 없고 소프트웨어 재생 또는 안전 격리로 넘어갔다.
- verify_gd13my_linked_neon.py --bgra-only로 fast DLL의 4개 크기에서 출력 바이트가 기존 스칼라와 일치했다. 800×480 한 장의 변환에서 에뮬레이션 명령 수는 17,282,901 대 3,222,268이다. CPU 사이클 또는 fps로 환산할 수 없다.
- test_ce_audio_preemption.py 6건은 ARM에서 두 폴링 방식과 취소, 롤오버·카운터 초기화, 오디오·수동 종료·후방 관련 분기를 검사한다. test_gd13my_field_log.py 5건, test_gd13my_install_space.py 7건 통과. 모의 드라이버는 지정한 패턴을 출력하므로 DSP H.264 실제 디코드 성능이나 화질의 증거가 아니다.
- 승인된 정지 벤치에서는 같은 800×480 입력, 같은 폰·케이블, 같은 지도·AV 상태로 GDI, NEON, DirectDraw, VID1을 한 번에 한 변수씩 비교한다. 실기 시계와 폰 로그를 외부 영상에 함께 담아 터치부터 화면 변화, 오디오 포커스 응답과 안내 음성, 후방 선점·복귀를 대조한다. 기준 유휴 상태와 순정 AV만 실행한 대조군을 별도 기록한다. 30fps 충족, 장시간 안정성, 사용자 체감 지연 개선, LCD·DMA 완료는 이 ARM 검사로 판정하지 않았다.
