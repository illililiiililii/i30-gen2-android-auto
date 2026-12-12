# GD13MY Android Auto 독립 감사와 실폰 시험용 사본

2026-12-12 기준으로 `bfb4715`에서 분기한 시험 코드다. 배포 APP과 실기 설치는 HOLD다. 이 문서는 소스와 ARM 대역의 결과를 기록한다. 별도 WinCE 게스트 시험 및 차량은 이 결과에 포함하지 않는다.

## P1 재현과 수정

- `src/ce/ce_aa_projection.c`의 STOP은 WaveOut을 반납하고 포커스를 유지한다. 이후 폰이 GAIN을 다시 요청할 때 장치를 재획득하지 못해도 이전 승인값이 남았다. `audio_focus`가 현재 장치 획득 결과에 따라 승인하도록 수정했다. 새 ARM 대역을 이전 소스에 연결하면 검사 23에서 실패한다.
- `src/ce/ce_aa_usb_client.c`의 `finish`는 즉시 전송 완료 시 대기 콜백 호출 전에 종료한다. `read_link`의 이미 받은 데이터에서도 콜백을 건너뛴다. 마이크와 야간 센서 처리가 이 콜백에만 있어 연속 수신 중 진행이 멎을 수 있었다. 이제 완전한 메시지 사이에도 `poll_projection`을 호출한다. 영상권 양보, 오디오 양보 후에만 캡처를 검사한다. 첫 수정만 적용한 이전 소스는 대기 없는 수신 대역에서 검사 27에 실패한다. 두 수정 후 두 검사 모두 통과했다. 1개 미확인 마이크 프레임 한도, ACK 후 재송신, 선점 시 캡처 반납과 후방 해제 뒤 영상 포커스 복귀를 ARM에서 검사했다. 긴 단일 메시지의 처리 시간, 드라이버 블로킹 또는 실제 음성 인식을 보장하지 않는다.
- `../Reports/renew-26-physical-modes-field.log`에는 게스트 시각 865877~866102ms 사이 요청 1과 응답 6이 25ms 간격으로 10번 반복된다. 저장소의 `aasdk.pb`에서 각각 GAIN과 GAIN_MEDIA_ONLY다. 반복 원인은 미확인이다. 독립 안내 채널과 혼합기가 없으므로 모든 오디오를 소유한다고 응답하도록 변경하지 않았다. USB 48kHz 스테레오 미디어와 16kHz 단일 채널 마이크, Bluetooth 우선에서 USB 재생 포커스를 거부하는 기존 설정을 유지했다.
- `ce_wave.c`에는 드라이버 큐가 가득 차면 `WAVERR_STILLPLAYING`을 돌려주는 경로가 있다. 상위 계층은 3,840바이트 블록을 폐기하고 ACK를 보낼 수 있다. 재시도로 후방 전환을 지연시키지 않도록 현재는 횟수를 계측한다. 음악이 실제로 끊긴 원인으로 확정하지 않는다.
- `ce_aa_usb_client.c`의 일반 빌드 버전 협상, TLS, 영상 유휴 한도는 각각 3, 8, 20초의 게스트 시간이다. 상주 투사에서 양수 길이의 새 USB 입력은 유휴 시간을 다시 시작한다. 아직 브리지에 남은 입력이 계속 오면 화면 지연이나 분리 후 정리 지연이 가능하다. `ce_aa_usb_session.c`의 READY는 버전 응답을 뜻한다. 실제 TLS 성공이나 영상 복귀 근거로 사용하지 않는다. 로컬 인증 및 PC UTC와 ADB 초기화 없이 재연결하는지, 물리 분리 후 자동 복귀하는지 미확인이다.

## 시험 대상과 검증

`C:/Users/Admin/astra27/aa` 아래에 개발 전용 자료를 보관했다. `renew-26-physical.img`와 기존 `focus.delta.gz`를 기준 해시와 대조한 뒤 별도 사본의 i30usb.dll만 교체했다. 127개 파일 전수 대조에서 나머지 126개는 동일했다. 로컬 신뢰 파일 2개를 포함하며 외부 배포할 수 없다. FAT32 두 사본 일치, 파일 간 클러스터 중복 없음, 기본 이미지에 새 차등 11블록을 재적용한 바이트 일치를 검사했다. 이 FAT32 사본은 실제 OEM 설치 TFAT 복구 시험과 별개다.

| 대상 | SHA-256 |
|---|---|
| 테스트 i30usb.dll | `0a3350a2c440de4742830f94d77e73e4df656e282dd0d0b5a9d9b6405961fbbc` |
| 기존 i30nav.dll | `35c35637c3d61ff6cb97702e8084eeab3f740c8955bf9f525ad7c14967efe08d` |
| test.img 초기값 | `f8dc1ccdf1243148d90adbeaa57de71432fac15c02df2d04b12a1eaf2e20be1d` |
| astra.delta.gz | `baa5d04d9a8be0d94d758122b881a1aa78636b919697eeec7582baecb7974434` |

- ARM GCC 14.2.1과 `build_ce_usb.py`의 armv4t-os, `--runtime-acceleration --night-sensor --audio-playback --audio-capture --aoa-manufacturer Hyundai --field-accel-detail`로 빌드했다. 기존 BearSSL 0.6과 h264bsd를 사용했다. 테스트 인증 완화 옵션은 사용하지 않았다. h264bsd POC 변수 미초기화 경고는 할당과 사용이 같은 `absFrameNum > 0` 조건 안에 있음을 확인했다. 링크 시 newlib 메모리 함수의 wchar_t 크기 경고가 있다. WinCE UTF-16 문자열을 해당 라이브러리의 와이드 문자열 API로 전달하는 검증은 수행하지 않았다.
- `python -B -m unittest discover -s tests -p test_ce_audio_preemption.py` 4건, `test_gd13my_field_log.py` 4건, `PYTHONPATH=tools`에서 `test_gd13my_install_space.py` 7건 통과. `gd13my_field_accel_log.py`가 비정상 종료로 잘린 마지막 숫자나 32비트 범위 초과값을 집계하던 P2 오류를 수정했다.
- `tools/emulate_ce_usb.py`의 구형 설정 대역은 `SettingsView` 포인터를 0으로 기대해 현재 설정 창 실행에 실패했다. P2 검증 도구 결함으로 분류하고 기존 컨트롤 검사 경로를 유지한 채 현재 소유자 그리기 방식의 별도 검사를 추가했다. 더 이상 설정 창에 존재하지 않는 USB 시험 버튼의 대기 시간 검사는 수동 실행 `timeout` 사례로 확인한다. ARM 콜백은 원래 진입 함수의 스택이 사라진 뒤 전용 대역 메모리로 실행했다. 실제 LCD 표시나 폰 연결 결과를 의미하지 않는다.
- `python -B tools/emulate_ce_usb.py BUILD --rom-exports ../Tools/phase1-rom.json`을 기준 `../Workspace/work/renew-26-rear-nav-check/usb-focus-fixed`와 새 `C:/Users/Admin/astra27/aa/usb-field-diagnostic` 각각에 실행했다. 두 실행 모두 AOA·ADB 복합 인터페이스·시간 초과·분리 등 USB 26건, 설정과 기동 16건, 중복 창·투사 소유자·설정 저장 검사를 통과했다. 제목·한글 레이블·ID·10개 컨트롤 좌표, 취소, 자동 실행 두 플래그의 독립 저장과 해제, 오디오 2종, 가속 4종, 이전 NEON 설정 읽기와 잘린 가속 설정의 기본값 복귀를 검사했다. `WriteFile` 성공 및 기록량 0을 주입하면 저장 오류를 표시할 상태가 되고 저장 창이 닫히지 않으며 자동 실행 두 플래그를 만들지 않았다. 별도 `--settings-only` 빌드의 6개 컨트롤 경로도 통과했다. 이 대역 수정 단계에서는 펌웨어 코드를 변경하지 않았다. 두 통합 시험의 설정 실행 파일 SHA-256은 `42f868aea06c7ecdecf798ce9593ced6eae103d7e92e575aceceac0caf197f0f`로 같다. 로컬 결과는 `usb-baseline.log`, `usb-now.log`에 있다.
- `verify_ce_vid1_video.py` ARM 대역의 22개 수명주기·반환·폴백 사례와 미지원 H.264 입력 4건을 확인했다. `verify_ce_ddraw_output.py`는 사본에서 추출한 i30ddraw.dll로 9개 수명주기, busy·재열기·도중 선점, WVGA·잘림·스테이징 폴백을 통과했다. `verify_gd13my_linked_neon.py --bgra-only`로 이전 DLL 스칼라 출력과 새 DLL NEON 출력을 4개 해상도에서 대조했다. 실험용 크로마 커널은 이 빌드에 없어 검사하지 않았다. 로컬 ROM 목록은 이전 위치 대신 `../Tools/phase1-rom.json`을 `emulate_ce_usb.FORMAT`과 `inspect_ce_pe.rom_exports`의 입력으로 지정했다. 로컬 로그는 `usb-client.json`, `vid1.log`, `ddraw.log`, `neon.log`에 있다.

## 실기 전 조건

기존 실폰 30분 및 가상폰 60분은 이 코드의 안정성 판정에서 제외한다. 진단은 기존 `DiskA3/i30-aa-diagnostics.opt` 선택 시에만 기록한다. 128KiB 순환 로그의 확장 표본에 5초마다 유효 PCM 수신·WaveOut 큐 등록 바이트, busy 블록 수·포커스 없는 잔여 바이트, 마이크 송신 바이트·대기 중인 세션과 일치한 ACK 수를 기록한다. 음성 내용은 기록하지 않는다. PC에서 복사본을 `python tools/gd13my_field_accel_log.py LOG`로 집계한다. 드라이버 큐 등록, 실제 가청 출력과 폰 인식은 각각 따로 판정한다. 부분 블록은 다음 표본으로 이어지거나 STOP 때 사라질 수 있다.

승인된 정지 벤치에서 GDI·소프트웨어를 기준으로 동일한 영상과 음악, 안내, 마이크, 순정 AV 및 후방 선점 시점을 외부 시계와 대조한다. 각 가속 모드는 한 번에 하나씩 바꾼다. 프레임 수, 시스템 RAM 하한, 영상 반환 실패, 표시 지연과 실제 소리·화면의 시간차를 함께 기록한다. `ce_aa_video.c`는 OS의 NEON 플래그로 변환 경로를 선택한다. `ce_dsp_video.c`는 300KiB 입력, 최대 2MiB 이력과 소프트웨어 재생 경로를 둔다. 불확실한 DSP 반환은 핸들을 격리하므로 정상 반환으로 세지 않는다. 앱 내부의 VID1 이름 있는 이벤트가 순정 DMB와 공유된다는 근거는 없다. DMA 완료·캐시 일관성·후방 선점·DMB 복귀·실제 CPU와 256MiB 압박은 본체에서 별도로 확인할 조건이다. 카메라 표시 지연이나 반환 불명확 시 가속 시험 및 배포를 중단한다.
