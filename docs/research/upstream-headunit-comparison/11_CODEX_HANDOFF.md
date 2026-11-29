# 11 · Codex 인계 보고서

작성 시점: 2026-11-29. 이 문서는 `00`~`10`의 정적 조사 결과를 한 곳에 모은 최종 인계 자료다. 모든 결론은 **고정 SHA의 공개 소스와 GD13MY 로컬 소스 비교**에서 나왔으며, CE 빌드·에뮬레이터·실폰·실차 시험은 수행하지 않았다. 제품 코드, 펌웨어, 인증서, 개인키, 파티션, MICOM은 변경하지 않았다.

## 1. 한 줄 요약

9개 공개 저장소와 AARE `v1.6.0` 비교 스냅샷을 함수·모듈 단위로 대조한 결과, **CE에 그대로 넣을 수 있는 직접 재사용(A) 후보는 0건**이고, C로 다시 쓰는 좁은 어댑터(B) 후보 9건, 설계·와이어 참조(C)가 다수이며, 인증 검증 비활성화·플랫폼 종속·라이선스 결합 코드는 재사용에서 제외(D)했다. 가장 먼저 확인할 가설은 재연결 종료 순서, 영상 ACK/디코더 실패 처리, AAP 프레임 경계, 저속 USB TLS 단계 한도, CE 오디오 포커스 고정 `LOSS`다.

## 2. 조사 규모와 산출물

| 항목 | 수 | 계산 근거 |
|---|---:|---|
| 조사 저장소 | **9개** | `01_SOURCE_INVENTORY.md:9-17`의 1~9행 |
| 추가 비교 스냅샷 | **1개** | AARE `v1.6.0` = `5d726fcdb4df43ba06dc56e52979a0082579a7f0`(`01:15,23`) |
| 소스 스냅샷 총계 | **10개** | 9개 HEAD + AARE 태그 1개 |
| 다운로드한 파일 | **160개** | `01:3`, `01:28-41` |
| 인용에 등장한 고유 외부 파일 | **111개** | `02`~`07`, `09`, `10`의 `AA` 경로를 파일 단위로 중복 제거 |
| 기능 비교 모듈 | **6개** | USB/세션, AAP 프로토콜, TLS, 영상·화면, 입력, 오디오·차량 |
| 횡단 문서 | **6개** | 인벤토리, WinCE 이식성, 누락·결함, 재사용 등급, 상태, 이 인계 문서 |
| 문서 총수 | **12개** | `00_TASK_STATUS.md` ~ `11_CODEX_HANDOFF.md` |
| 증거 행 | **108행** | `02` 14, `03` 15, `04` 18, `05` 19, `06` 17, `07` 25 |
| 함수·메서드 이름 토큰 | **222개** | 증거 행에서 기계 추출한 고유 토큰. 외부 함수와 GD 대응 함수·테스트 이름을 모두 포함하므로 “외부 구현 함수 수”와 동일하지 않다 |

문서 목록:

| 파일 | 역할 |
|---|---|
| `00_TASK_STATUS.md` | 범위, 금지 사항, 도구 가용성, 진행 상태 |
| `01_SOURCE_INVENTORY.md` | 저장소 URL, 고정 SHA, 태그, 라이선스, 파일 묶음 |
| `02_USB_SESSION_COMPARISON.md` | AOA 문자열, USB 감시, 재연결, 종료 handshake |
| `03_AAP_PROTOCOL_COMPARISON.md` | 프레이밍, 재조립, 채널 규칙, discovery/ping |
| `04_TLS_SESSION_COMPARISON.md` | record 경계, fragment, 세션 재사용, 검증 비활성화 표시 |
| `05_VIDEO_DISPLAY_COMPARISON.md` | ACK, 디코더 복구, 포커스, UiConfig, 좌표 |
| `06_INPUT_COMPARISON.md` | 키 바인딩, 터치 report, 좌표 매핑, 포커스 상실 |
| `07_AUDIO_VEHICLE_COMPARISON.md` | 서비스 광고, 오디오 포맷, 포커스, ducking, 차량 센서 |
| `08_WINCE_PORTABILITY_MATRIX.md` | 프로젝트별 의존성과 A/B/C/D/UNKNOWN 장애물 |
| `09_MISSING_FEATURES_AND_BUGS.md` | 누락 15건, 잠재 결함 가설 10건 |
| `10_REUSE_CANDIDATES.md` | A 0, B 9, C 22 이상, D 15 이상, UNKNOWN 6 |
| `11_CODEX_HANDOFF.md` | 이 문서 |

## 3. 모듈별 핵심 차이

| 모듈 | 외부에서 관측된 것 | GD13MY 현재 | 차이의 성격 |
|---|---|---|---|
| USB/세션 | OpenHU `AA\average-web-dev__OpenHU\49c5092a8a4850814866647210faf14d54a54320\src\autoapp\Core\UsbWatchdog.cpp:30-74` `UsbWatchdog::update()`의 진행 기반 재무장/GiveUp; pi-auto `AA\blakereuben__pi-auto-headunit\706a4faad7b42f1806ffbd959b9248d7c21e0c7d\apps\aa-headunit-diagnostics\src\session_supervisor.rs:283-365`의 단계적 복구 | `GD\src\i30_receiver\session.py:35-37,79-163`의 고정 8초/0.5초/10초 루프, `GD\src\ce\ce_aa_usb_session.c:107-108,137-165`의 named gate wait | 세션 진행 신호와 소유 세대가 없어 재무장/give-up 구분 불가 |
| AAP 프로토콜 | aasdk `AA\OpenCarDev__aasdk\9bf6adf933665dee26532201719fac14a047ccf1\src\Messenger\MessageInStream.cpp:58-93,133-167`의 채널별 fragment map; pi-auto `AA\blakereuben__pi-auto-headunit\706a4faad7b42f1806ffbd959b9248d7c21e0c7d\crates\protocol-aap\src\assembly.rs:111-217`의 7종 오류 타입 | `GD\src\i30_receiver\wire.py:70-129`의 예외/예산 방식, `GD\src\ce\aa_wire.c:13-31`의 헤더 검사만 | 인터리브 재조립·오류 보존·Failed 상태 부재 |
| TLS | AARE `AA\prototux__AARE\04030d190b28b90d130eeb1f62296289e3654ca1\aap\src\main\kotlin\net\prototux\aare\aap\FrameIo.kt:105-135,152-206`의 프레임당 write, LIVI `AA\f-io__LIVI\83f80d558cc83fb11cbbf21f68ae89f981830d0c\native\crates\livi-aa\src\tls.rs:154-254`의 채널별 fragment 맵 | `GD\src\ce\ce_aa_tls.c:713-777,779-863`의 단일 `message_remaining`, record 하나당 frame 하나 | 다중 record·인터리브 수용과 버퍼 상한 정책 없음 |
| 영상·화면 | OpenHU `AA\average-web-dev__OpenHU\49c5092a8a4850814866647210faf14d54a54320\src\autoapp\Service\MediaSink\VideoMediaSinkService.cpp:267-381`의 consumed ACK와 조기 ACK, `AA\average-web-dev__OpenHU\49c5092a8a4850814866647210faf14d54a54320\src\autoapp\Projection\FfmpegVideoOutput.cpp:259-329`의 SPS/PPS 유지·IDR 대기 | `GD\src\ce\ce_aa_projection.c:403-429,533-537`의 디코더 호출 직후 1:1 ACK, 실패 시 세션 종료 | 지연 흡수·재동기화·키프레임 요청 없음 |
| 입력 | pi-auto `AA\blakereuben__pi-auto-headunit\706a4faad7b42f1806ffbd959b9248d7c21e0c7d\crates\protocol-aap\src\input_message.rs:253-277`의 pointer_id/action_index 계약과 바이트 테스트 | `GD\src\ce\ce_aa_projection.c:230-270`의 수작업 varint, 단일 포인터, `GD\src\ce\ce_aa_projection.c:348-355`의 빈 바인딩만 수락 | 다중 포인터 계약·테스트·하드웨어 키 경로 없음 |
| 오디오·차량 | OpenHU `AA\average-web-dev__OpenHU\49c5092a8a4850814866647210faf14d54a54320\include\f1x\openauto\autoapp\Service\AudioFocusPolicy.hpp:32-95`의 로컬 소스 소유권, `DuckingController.cpp:198-285,306-328`의 이유별 ducking/페이드 | `GD\src\ce\ce_aa_projection.c:518-522`의 고정 `LOSS` 응답, `GD\src\i30_receiver\audio.py:99-166`의 고정 `0.25`/4블록 | 포커스 항상 거부, 소유권 추적과 복구 페이드 없음 |

## 4. 누락 기능과 잠재 결함 우선순위

`09`의 15개 누락 항목 M1~M15와 10개 가설 B1~B10, 그리고 `06`, `07`의 행을 합쳐 우선순위를 다시 정했다. **가설은 재현되지 않았다.**

| 우선 | 항목 | 성격 | 다음에 필요한 관측 |
|---:|---|---|---|
| P0 | 재연결 시 CE video 경로가 와이어 BYEBYE를 생략할 가능성(`09` B1) | 미재현 가설 | CE 종료 로그와 다음 TLS 시작 시점 캡처 |
| P0 | 느린 디코더에서 ACK 지연/실패가 세션 종료로 이어질 가능성(`09` B2) | 미재현 가설 | 프레임 도착→디코드→ACK 시각 로그 |
| P0 | CE 오디오 포커스가 항상 `LOSS`(`07` 18-19행, `GD\src\ce\ce_aa_projection.c:518-522`) | **정적 사실**, 영향은 UNKNOWN | 폰이 `GAIN`을 요구하는 시나리오 확인 |
| P1 | USB bulk 경계와 AAP frame 경계 불일치로 특정 헤드유닛 reset 가능성(`09` B3) | 외부 관측만 | `GD\src\ce\ce_aa_usb_client.c:250-293`의 staged write 경계 로그 |
| P1 | TLS 256-step 한도가 wall-clock 데드라인보다 먼저 실패 가능성(`09` B6) | 미재현 가설 | 저속 USB에서 handshake step 소진 여부 |
| P1 | UiConfig 인셋 0 고정(`GD\src\ce\ce_aa_uiconfig.h:9-22,41-42`) | **정적 사실**, 티맵 인과관계 UNKNOWN | 실폰 safe-area 실측 후에만 활성화 판단 |
| P2 | 서비스 채널 부재: 다중 fragment, 제어 보호 등급, 단계별 타임아웃(09 M6~M8) | 정적 누락 | 실제 폰이 해당 메시지를 보내는지 캡처 |
| P2 | 하드웨어 키·멀티터치·차량 센서 부재(`06`, `07`) | 정적 누락 | 목표 사용자 요구사항 정의가 선행 |
| P2 | 재조립 오류를 예외/세션 종료로 처리(`09` B10) | 미재현 가설 | 오류 유형별 빈도 캡처. 허용 범위 확대는 보안 경계 약화 위험 |

티맵 분할 화면 원인은 **UNKNOWN**이다. `GD\docs\android-auto\aare\TMAP_DISPLAY_IMPLEMENTATION.md:49-77`의 예시 인셋은 실측값이 아니며, 이 조사에서 “해결”로 승격하지 않았다.

## 5. 재사용 후보와 제외 항목

- **A 0건**: CE 6.0 / ARM Cortex-A8 / BearSSL / h264bsd 조합에서 그대로 실행 가능한 외부 모듈을 확인하지 못했다(`08_WINCE_PORTABILITY_MATRIX.md:48`).
- **B 9건**: `10_REUSE_CANDIDATES.md`의 B-1 TLS 경계, B-2 영상 Setup 상태기, B-3 UiConfig 규칙(현재 D), B-4 입력 report fixture, B-5 오디오 Setup, B-6 로컬 소스 소유권, B-7 ducking/페이드, B-8 포커스 wire, B-9 센서 wire. 모두 코드 복사가 아니라 C/정적 C로 다시 쓰는 규칙·경계 후보다.
- **C 다수**: USB watchdog, 재연결 grace, BYEBYE 순서, fragment 맵, Video ACK, 포커스 정책, UiConfig 스키마, 좌표 정규화, 단계별 타임아웃은 설계 참조로만 쓴다.
- **D 15건 이상**: aasdk `AA\OpenCarDev__aasdk\9bf6adf933665dee26532201719fac14a047ccf1\src\Transport\SSLWrapper.cpp:125-147`의 `SSL_VERIFY_NONE`, open-headunit `AA\andreknieriem__open-headunit\7152adf13a1e5a55799da12f841c8016d1f5cfe0\app\src\main\java\com\andrerinas\openheadunit\aap\AapSslContext.kt:387-413`의 `NoCheckTrustManager`, LIVI `AcceptAny`, AARE `AcceptAll`, BetterAuto `AcceptAnyHeadUnit`, aa-proxy verifier 등 검증 비활성화 경로는 후보에서 제외했다. 플랫폼 종속 코드와 AGPL 결합도 제외했다.
- **UNKNOWN 6건**: aasdk 숫자 상수, pi-auto `security-openssl` 신뢰 모델, LIVI 태그 코드 동일성, AARE HEAD와 설치 APK 런타임 차이, GD 실폰의 실제 프레임/record 형태, CE 실행 결과.

## 6. WinCE 이식 장애물

`08_WINCE_PORTABILITY_MATRIX.md:32-40`을 다시 정리하면 다음 7가지다.

1. **ABI/컴파일러**: CE6 SDK와 import library 유무가 미확인. 검증된 것은 GNU ARM freestanding 링크(`tools\build_ce_usb.py:287-291`)뿐이며 C++17 예외/RTTI, Rust std, Qt meta-object는 이 경로에 없다.
2. **USB 소유권**: 외부는 커널 usbdevfs/FunctionFS/libusb/nusb를 직접 열지만 GD13MY는 OEM USB 함수 테이블을 사용한다(`GD\src\ce\ce_aa_usb_client.c:94,423`).
3. **TLS 계약**: OpenSSL memory BIO와 Android `SSLEngine` unwrap은 BearSSL `br_sslengine`과 1:1 대응하지 않는다. 검증 비활성화 코드는 배제.
4. **메모리/스레드**: 외부의 비동기 큐·다중 워커 대신 단일 I/O 루프와 제한 버퍼가 필요하다. 실제 가용 RAM 추정 불가.
5. **디코더/표면**: FFmpeg/OMX/MediaCodec/GStreamer의 버퍼 레이아웃이 h264bsd + BGRA/RGB565 + GDI와 다르다. UYVY DirectDraw는 명세 단계다.
6. **오디오·차량 자원**: 순정 지도·후방카메라·MICOM과 충돌하므로 `GD\src\ce\ce_supervisor.c`의 양도 계약이 우선한다.
7. **라이선스**: AGPL-3.0, GPL-2.0, LIVI NOTICE 귀속 조건의 GPL-3.0 제품 결합 판단은 법적 검토가 필요하며 UNKNOWN이다.

호스트 전용 자산(`GD\src\i30_receiver\usb_pc.py`, `GD\src\i30_receiver\usb_winusb.py`, `GD\src\i30_receiver\display_pc.py`, `GD\src\i30_receiver\audio_win.py`, `GD\tools\emulate_ce_usb.py`)은 CE 배포 이미지에 넣지 않는다(`08:42-44`).

## 7. 인계 경로와 재현 방법

- 작업 위치: `F:\i30-research-headunit`, 브랜치 `research/upstream-headunit-comparison`.
- 기준 커밋: `47d16aed15aeda9d0f1596b2952c0bc5bda9e721` (`e457356`은 조상임을 확인). 원본 `F:\i30-gen2-android-auto`와 다른 worktree는 변경하지 않음.
- 외부 소스 임시 경로: `C:\Users\Admin\AppData\Local\Temp\opencode\aa-research\src\` (160개 파일). 이 경로는 커밋하지 않으며 인증서·개인키는 다운로드하지 않음.
- 인용 검증: `C:\Users\Admin\AppData\Local\Programs\Python\Python315\python.exe C:\Users\Admin\AppData\Local\Temp\opencode\aa-research\validate_refs.py`. 마지막 실행에서 12개 문서 모두 `bad 0`이어야 한다.
- Git 사용: 이 worktree는 dubious ownership 경고가 나므로 `git -c safe.directory='*' -C F:\i30-research-headunit <명령>`을 쓴다.
- 원격: `origin https://github.com/illililiiililii/i30-gen2-android-auto.git`. `gh` CLI가 없으므로 HTTPS + credential helper `manager`로 푸시한다.
- 재현 순서: `01`의 SHA/URL 확인 → 임시 경로의 해당 줄 읽기 → `02`~`07`의 행과 대조 → `09`, `10` 판정 확인 → `00` 상태 확인.

## 8. 커밋과 최종 상태

- 이 문서를 포함한 첫 문서 커밋 SHA: `8efd9727cd1568fcde90286ed6101cdc58f45731` (짧은 형식 `8efd972`).
- 최종 HEAD SHA와 푸시 결과는 인계 메시지에 별도로 기록한다. 자기 자신을 포함하는 최종 커밋 SHA를 이 파일 내부에 완결시키는 것은 불가능하므로, 위 값은 `00`~`11` 초안을 처음 커밋한 식별자다.
- 기준 HEAD `47d16aed15aeda9d0f1596b2952c0bc5bda9e721` 대비 변경 파일은 `docs/research/upstream-headunit-comparison/` 아래 12개 문서뿐이다. 제품 소스, 빌드 산출물, 펌웨어 이미지, 인증서, 키는 포함하지 않았다.
- 수행하지 않은 것: 제품 코드 수정, 펌웨어 빌드, 에뮬레이터 실행, 실폰/실차 시험, 인증 우회, 인증서·개인키 추출, 물리 플래싱. 따라서 모든 실행 동작과 성능은 UNKNOWN이다.
