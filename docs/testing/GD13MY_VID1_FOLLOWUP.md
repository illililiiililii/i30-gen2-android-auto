# GD13MY .061 VID1 후속 검증

2026-12-13 KST. **PC 시험용 변경이며 RC1 보존, 실기 배포 HOLD**. 기준 기록 9ae4cf0 이후의 9c7b4ac에서 장치 빌드와 PC 시계 지원이 분리됐다. 이 감사에서는 WinCE 부팅, 실폰, 물리 USB, 본체 쓰기를 하지 않았다.

## 재현한 P1 결함과 수정

|검사|기존 i30usb.dll|수정 후|
|---|---|---|
|정상 SPS, 잘린 PPS 68 c8, 정상 IDR|VID1 DECODE 1회. 성공을 돌려주는 시험 드라이버에서는 표시 1장으로 집계|장치 열기·IOCTL 모두 0회. 소프트웨어 전환 후 이 입력의 push 결과 -1|
|정상 SPS 및 PPS, frame_num 1인 IDR 조각|동일하게 DECODE 1회, 모의 표시 1장|장치 열기·IOCTL 모두 0회. 소프트웨어 전환 후 이 입력의 push 결과 -1|
|정상 320×240 IDR 한 장|디코더 정리 뒤 인코더 정리까지 호출|DECODE 1회, 모의 표시 1장. 디코더 정리 1회 뒤 출력·입력 매핑 순으로 반환|

첫 두 사례의 문제는 유효하지 않은 H.264 입력이 장치 경계까지 통과한다는 점이다. 실기 DSP가 이 입력을 표시하거나 고장 난다는 추론은 하지 않았다. 모의 화면 패턴은 디코드 화질의 근거가 될 수 없다. 소프트웨어도 거부한 입력을 복구 성공에 포함하지 않는다.

- ce_dsp_video.c의 기존 read_pps는 슬라이스 그룹 수까지만 검사했다. 추가로 h264bsdDecodePicParamSet이 필수 필드를 읽어야 한다. 다중 그룹(FMO)은 메모리 할당을 동반하는 분기 진입 전에 계속 차단한다. 이 라이브러리는 PPS 끝의 trailing bits 오류를 무시하므로 모든 비트스트림 오류를 판별한다는 의미는 없다.
- read_slice는 h264bsd_slice_header.c의 IDR 조건과 맞춰 frame_num 0을 요구한다. 기존 SPS/등급, PPS ID, 슬라이스 종류 및 순서 검사는 유지했다. 검사 범위는 DSP 후보 선별이며 실제 슬라이스 본문 전체의 유효성은 미확정이다.
- 종료 시 기존 코드의 0x22081c를 제거했다. GDDTDMB.exe의 0x524c8/0x524d0은 두 종류를 묶어 정리하는 호출부다. 별도 디코더 종료 0x5d140 → 0x55a64는 0x220810, 인코더 종료 0x5d960 → 0x55c20은 0x22081c이며 해당 지점에 DecodeVideoCleanup 및 EncodeVideoCleanup 메시지가 각각 연결된다. AA는 인코더를 열지 않는다.
- videodev.dll의 0x1000b6a8은 +0x18c 인코더 슬롯 검사 전에 컨텍스트 +0xc가 있으면 PM 중지와 핸들 닫기를 호출한다. 0x1000b004 및 0x1000b024에서 정상 디코더 초기화는 이 포인터를 0으로 만든다. 기존 AA에서 실제 이중 닫기가 발생했다고 판정할 수 없다. 불필요한 종료 명령 및 그 성공값을 디코더 반환의 추가 근거로 삼던 문제를 제거했다. 슬롯 오염이나 종료 실패 시 기존 격리 동작을 유지했다.

## 순정 ARM 명령 대조

tools/verify_ce_vid1_driver.py는 순정 videodev.dll SHA-256 8ea6bc31284d8225680ff0dad537e037df2126f7bdf05de490739c7771787ebf만 받아 Unicorn에서 아래 함수 단위로 실행한다. 메모리상의 명령 바이트를 바꾸지 않고 디버그 출력, 잠금, 자원 관리, 소멸·해제 경계를 모의 호출로 대체한다. GDDTDMB.exe SHA-256은 ef49d83e77d0430510b85d38656550449b144383c1dfaca6faffeedb885d023f다.

1. 0x1000999c에서 codec 6, 슬롯 3, 800×480을 입력하면 DSP 명령 0x0802/0x0803, 초기화 크기와 양쪽 슬롯 필드가 일치한다. 0x10009af8에서 출력 PA, 입력 PA와 길이, 피치 1600, 세 CSC 워드가 명령 구조체로 옮겨진다. 주소는 합성값이며 실제 DMA를 실행하지 않았다.
2. 0x10009b68의 응답 변환은 아래와 같다. 요청 +4에는 원 상태가 남고, +0x38과 +0x3c에도 각각 응답 필드가 전달됐다. VID_IOControl의 0x1000a224는 음수 여부를 검사한다. 양수 1도 BOOL 성공으로 보일 수 있으므로 AA는 기존처럼 별도 결과 0과 요청 상태 0 또는 0x65를 함께 요구한다.
3. 0x1000b2a4에 모의 테이블을 넘기면 +0x4c 배열의 세 번째 항목만 0이 되고 +0x10c 배열의 동위 항목은 보존됐다. 같은 요청을 다시 실행하거나 슬롯 0을 주면 1이 반환됐다. 0x1000b6a8도 인코더 슬롯 0일 때 디코더 슬롯 3과 무관하게 1을 반환했다. 이 결과는 테이블 갱신과 반환 분기의 증거다. 실제 잠금, DSP 명령 처리, DPB·DMA 종료, 캐시 동기화 및 재사용 가능 시점은 미검증이다.

|DSP 상태|VID 결과|
|---|---|
|0x0000 또는 0x0065|0|
|0x076e|1|
|0x0001|0x8007000e|
|0x076d|0x80004001|
|0x0004|0x80070057|
|0xffff|0x80004005|

추가 정적 대조에서 VID_ALLOC의 0x1000d840–0x1000d8dc는 4KiB 경계 정렬 후 호출 프로세스 VA를 예약하고 VirtualCopyEx로 매핑한다. VID_FREE의 0x1000d8e4는 VA를 대조한다. 0x1000a8f8의 LockPages 호출은 반환값을 별도로 분기하지 않고 주소를 조립한다. 실기 드라이버의 예외·주소 변환 실패와 후방카메라·DMB 동시 소유 조건은 이 시험으로 보장되지 않는다.

## 빌드 및 판정

C:/Users/Admin/astra27/rc28 아래 경로를 기준으로 한다. device와 rebuilt의 기존 DLL은 동일했다. 별도 dsp/isolated는 9c7b4ac의 src/ce와 빌드 도구를 추출한 뒤 ce_dsp_video.c 하나만 바꾼 결과다. 작업 중 다른 변경이 있던 dsp/after와 세 PE의 SHA-256이 모두 같았다.

|파일|SHA-256|
|---|---|
|기존 device/i30usb.dll|50563b8befedcacae861691972aa5dc9e1488d318db0b92e844dd220a5212baf|
|수정 dsp/isolated/i30usb.dll|705b7a19607718f7417948f95e6d580c6863f3656f7bd55ad5067b3cb0d4cafa|
|동일 i30aa.exe|d4b7d3e9674cda3828c28bd9c7c675c9963153ffd6b4345e360abae72cc2cea7|
|동일 i30nav.dll|c353a31a5c8222f2b2165a29002aa66d249a6098a80130845b24065e3212f6da|

빌드 옵션은 --device-build --runtime-acceleration --night-sensor --audio-playback --audio-capture --aoa-manufacturer Hyundai, ARM GNU 14.2, 기존 BearSSL 0.6 및 h264bsd다. 장치 설정으로 빌드한 시험 PE이며 신규 OEM APP, 설치·복구 매체, 실기 설치 승인을 생성하지 않았다. 링커가 기존 런타임 아카이브의 wchar_t 크기 차이를 경고했다. 본 변경은 새 문자열 ABI를 사용하지 않는다.

- tools/verify_ce_vid1_video.py에서 연결된 DLL의 28개 모의 실행과 6개 미지원 입력을 확인했다. 정상 320×240, 480×272, 640×352, 800×480, 분리된 헤더, 상태 0 및 0x65, 프레임 중간 오류 후 이력 재생, 상태 0x76e와 양수 결과 1, 슬롯 오염, 정리 실패와 재진입 억제를 포함한다. 정상 3장에서는 할당 2회, 초기화 1회, DECODE 3회, 디코더 종료 1회, FREE 2회다.
- 재현 명령은 아래와 같다. 순정 DLL은 외부 반출 없이 로컬 ROM에서 추출한 동일 해시의 사본을 사용한다.

```powershell
python -B tools/verify_ce_vid1_driver.py C:/Users/Admin/astra27/aa/video/videodev.dll
python -B tools/verify_ce_vid1_video.py C:/Users/Admin/astra27/rc28/dsp/isolated --rom-exports ../Tools/phase1-rom.json
```

RC1의 OEM 설치·복원·장시간 시험 결과를 수정 DLL로 이전하지 않는다. 실기 가속 성능, 전환 중 자원 반환 및 안전 선점은 여전히 HOLD다.
