# 10 · 재사용 후보 분류(A/B/C/D/UNKNOWN)

작성 시점: 2026-11-29. 판정은 **정적 소스와 라이선스 메타데이터**에만 근거한다. CE 빌드·실행·실폰 검증은 하지 않았으므로 "이식 가능"이라고 확정하지 않는다. 인증 검증을 끄는 구현은 동작을 기록하되 후보에서 제외한다(`00_TASK_STATUS.md:9`).

## 0. 등급 정의와 결과 요약

| 등급 | 뜻 | 이 조사에서의 수 |
|---|---|---:|
| A | 외부 코드를 GD13MY CE 배포 코드에 직접 재사용 | **0건** |
| B | 외부 설계를 C로 다시 작성하는 좁은 어댑터 후보 | **9건** |
| C | 설계·와이어·정책·테스트 벡터 참조만(코드 복사 없음) | **22건 이상**(`02`~`05`의 개별 행 대부분) |
| D | 재사용 후보 제외(검증 비활성화, 플랫폼 종속, 라이선스 결합, 역할 불일치) | **15건 이상** |
| UNKNOWN | 증거 부족으로 판정 보류 | 6항목(5절) |

전체 증거 행은 **108행**이다(`02` 14, `03` 15, `04` 18, `05` 19, `06` 17, `07` 25). B 9건은 아래 B-1~B-9이며, B-4~B-9는 입력·오디오·차량 조사(`06`, `07`)에서 추가된 후보다.

## 1. A 후보: 없음

확인한 9개 저장소 중 CE 6.0 / ARM Cortex-A8 / BearSSL / h264bsd 환경에서 그대로 실행 가능한 외부 모듈은 없었다(`08_WINCE_PORTABILITY_MATRIX.md:5`). 결정적 장애는 C++17/Boost/Qt/FFmpeg/OpenSSL/protobuf 생성 코드, Kotlin·JVM, Rust std/tokio/slint/GStreamer, Linux FunctionFS/usbdevfs, Android AudioManager/Shizuku다(`:27-37`). 호스트 진단용 Python도 CE 배포 코드가 아니다(`:42`). 따라서 A 판정은 전부 기각한다.

## 2. B 후보 — 좁은 재작성만 허용

| ID | 외부 증거(전체 SHA·경로·줄·함수) | 재작성 범위 | GD13MY 대응 | 제한 / 추가 검증 | 등급 |
|---|---|---|---|---|---|
| B-1 | pi-auto-headunit `706a4faad7b42f1806ffbd959b9248d7c21e0c7d`, `AA\blakereuben__pi-auto-headunit\706a4faad7b42f1806ffbd959b9248d7c21e0c7d\crates\protocol-aap\src\tls.rs:1-27` — `TlsProgress`, `TlsClient` trait이 `start()/feed()/encrypt_application_data()/decrypt_application_data()`만 정의 | 추상 경계를 C 함수 테이블로 재기술 | `GD\src\ce\ce_aa_tls.c:713-863` `receive_record()`, `secure_write()`, `secure_read_fragment()`가 이미 같은 경계 | 실제 TLS 공급 crate(`security-openssl`)가 고정 트리에 없어 신뢰 모델은 **UNKNOWN**. 경계만 가져오고 구현은 BearSSL 유지 | **B(경계)/UNKNOWN(구현)** |
| B-2 | pi-auto-headunit `706a4faad7b42f1806ffbd959b9248d7c21e0c7d`, `AA\blakereuben__pi-auto-headunit\706a4faad7b42f1806ffbd959b9248d7c21e0c7d\crates\protocol-aap\src\video_setup.rs:327-475` — `advance()`, `handle_setup()`, `handle_start()`, `handle_media()`; index 불일치 거부와 focus 회신 | Setup→Config→Start→Media 상태 천이와 configuration index 검증을 C enum/전이표로 재작성 | `GD\src\ce\ce_aa_projection.c:451-486` — 고정 config/focus 바이트, index 검증 없음 | "real-hardware-confirmed"는 외부 문서 주장. GD13MY ARM fixture로 정확한 바이트 비교 전에는 코드 변경 금지 | **B** |
| B-3 | AARE `04030d190b28b90d130eeb1f62296289e3654ca1`, `AA\prototux__AARE\04030d190b28b90d130eeb1f62296289e3654ca1\aap\src\main\kotlin\net\prototux\aare\aap\channels\UiConfigUpdate.kt:6-20` `apply()` — 4.3 미만 merge, 이상 replace, theme 보존 | 프로토콜 버전별 merge/replace 규칙만 C로 재기술 | `GD\src\ce\ce_aa_uiconfig.c:39-56,70-126,177-265` — margins/content/stable만 인코딩·디코딩 | 현재 이미지는 매크로 기본 비활성(`ce_aa_uiconfig.h:6-8`). 안전 영역 실측과 폰 프로토콜 버전 확보 전까지 **활성화 금지** | **조건부 B / 현재 D** |
| B-4 | pi-auto-headunit `706a4faad7b42f1806ffbd959b9248d7c21e0c7d`, `AA\blakereuben__pi-auto-headunit\706a4faad7b42f1806ffbd959b9248d7c21e0c7d\crates\protocol-aap\src\input_message.rs:253-277` — `pointer_id`는 down-move-up에서 안정, `action_index`는 `Moved`에서도 유지; `:531-559,561-591`에 단일/이중 포인터 바이트 테스트 | 입력 report 계약을 C varint 인코더의 fixture로 재기술 | `GD\src\ce\ce_aa_projection.c:230-270` `put_varint()`/`send_touch()` — timestamp field 1, touch_event field 3, 단일 포인터 | 멀티터치 요구사항은 UNKNOWN. Rust 코드는 **D**, fixture 규칙만 B | **B** |
| B-5 | pi-auto-headunit `706a4faad7b42f1806ffbd959b9248d7c21e0c7d`, `AA\blakereuben__pi-auto-headunit\706a4faad7b42f1806ffbd959b9248d7c21e0c7d\crates\protocol-aap\src\audio_setup.rs:9-42` — PCM codec 1, `STATUS_READY=2`, `max_unacked=1`, config index 0, Setup→Config→Start | 오디오 상태기와 오류 타입을 C로 재작성 | `GD\src\i30_receiver\protocol.py:505-520` `handle_media()` — 같은 값 사용; CE에는 audio channel 없음 | 호스트 상태기를 실폰 캡처와 대조한 적 없음. Rust 코드 **D** | **B** |
| B-6 | OpenHU `49c5092a8a4850814866647210faf14d54a54320`, `AA\average-web-dev__OpenHU\49c5092a8a4850814866647210faf14d54a54320\include\f1x\openauto\autoapp\Service\AudioFocusPolicy.hpp:32-95` `update()`/`owner()` — 로컬 소스 시작 시 폰에서 포커스 회수, 지연 `playing` 보고는 무시, 일시정지도 키 소유권 유지 | 로컬 소스 소유권 상태기를 C/정적 C 정책으로 재작성 | `GD\src\i30_receiver\protocol.py:278-282`는 `host.available`만 보고, `GD\src\i30_receiver\integration.py:7-90`은 버튼 라우팅만 함 | 순정 라디오/USB 상태를 읽는 경로 UNKNOWN. Qt 헤더 **D** | **B** |
| B-7 | OpenHU `49c5092a8a4850814866647210faf14d54a54320`, `AA\average-web-dev__OpenHU\49c5092a8a4850814866647210faf14d54a54320\src\autoapp\Audio\DuckingController.cpp:198-285,306-328` `onFocusRequest()`, `onGuidance()`, `onMicrophone()`, `update()`, `onHoldExpired()`, `onFadeStep()` — 이유별 목표 레벨, hold, 선형 복구 | ducking/페이드 알고리즘을 호스트 Python 또는 CE C로 재작성 | `GD\src\i30_receiver\audio.py:99-166` `AudioMixer.push()`/`tick()` — 고정 `0.25`, `duck_blocks=4`, 20 ms 블록 | 4블록(약 80 ms)이 실제 안내 길이에 맞는지 실측 UNKNOWN. PulseAudio 코드 **D** | **B** |
| B-8 | pi-auto-headunit `706a4faad7b42f1806ffbd959b9248d7c21e0c7d`, `AA\blakereuben__pi-auto-headunit\706a4faad7b42f1806ffbd959b9248d7c21e0c7d\crates\protocol-aap\src\audio_focus.rs:25-60,168-226` — 요청 타입 1~4, 상태 0~7, `GAIN=[0x08,0x01]`, `LOSS=[0x08,0x03]` 바이트 테스트 | 포커스 wire 인코딩/거부 규칙을 C/Python 상수 표로 재기술 | `GD\src\i30_receiver\protocol.py:234-240` 스키마 값, `GD\src\ce\ce_aa_projection.c:520` `{8,3,16,0}` 하드코딩 | GD가 `GAIN_MEDIA_ONLY`를 받을 일이 있는지 UNKNOWN. Rust 코드 **D** | **B** |
| B-9 | pi-auto-headunit `706a4faad7b42f1806ffbd959b9248d7c21e0c7d`, `AA\blakereuben__pi-auto-headunit\706a4faad7b42f1806ffbd959b9248d7c21e0c7d\crates\protocol-aap\src\sensor.rs:17-85,120-150` — sensor id 32769/32770/32771, `DrivingStatusData=13`, `NightMode=10`, 미값 보존, 본문 크기 제한 | 센서 wire 경계를 독립 모듈로 분리하는 설계를 C 헤더/테이블로 재작성 | GD13MY에는 해당 상수·디코더 없음(`GD\src\i30_receiver\protocol.py:19-23`은 input/media channel만) | 센서 채널 추가 요구사항 UNKNOWN. Rust 코드 **D** | **B** |

## 3. C 후보 — 설계·정책 참조 우선순위

"참조"는 외부 코드를 읽고 규칙을 문서화하는 것까지를 뜻하며, 복사·이식은 포함하지 않는다. 우선순위는 GD13MY의 기존 실폰 증거(연결 안정화 이슈, 영상 첫 프레임 확인)와의 관련성으로 정했다.

| 우선 | 참조 주제 | 외부 근거(발췌) | GD13MY에서 얻을 것 | 하지 말 것 |
|---:|---|---|---|---|
| P1 | 재연결 소유권·종료 순서 | OpenHU `49c5092a8a4850814866647210faf14d54a54320`, `AA\average-web-dev__OpenHU\49c5092a8a4850814866647210faf14d54a54320\src\autoapp\Core\UsbWatchdog.cpp:30-74` `UsbWatchdog::update()`; open-headunit `7152adf13a1e5a55799da12f841c8016d1f5cfe0`, `AA\andreknieriem__open-headunit\7152adf13a1e5a55799da12f841c8016d1f5cfe0\app\src\main\java\com\andrerinas\openheadunit\aap\ReconnectGracePolicy.kt:3-54`; pi-auto `706a4faad7b42f1806ffbd959b9248d7c21e0c7d`, `AA\blakereuben__pi-auto-headunit\706a4faad7b42f1806ffbd959b9248d7c21e0c7d\apps\aa-headunit-diagnostics\src\session_supervisor.rs:283-365`, `crates\protocol-aap\src\byebye.rs:147-167` | `Rearm/GiveUp`, owner generation, progress grace, soft→physical escalation, 와이어 BYEBYE 우선 전송 | Qt/Kotlin/Rust 코드 복사, AGPL 코드 이식, pi-auto의 "hardware confirmed"를 GD13MY 검증으로 승격 |
| P2 | AAP 프레이밍·재조립·상태 | aasdk `9bf6adf933665dee26532201719fac14a047ccf1`, `AA\OpenCarDev__aasdk\9bf6adf933665dee26532201719fac14a047ccf1\src\Messenger\MessageInStream.cpp:58-93,133-167`; pi-auto `AA\blakereuben__pi-auto-headunit\706a4faad7b42f1806ffbd959b9248d7c21e0c7d\crates\protocol-aap\src\assembly.rs:111-217`, `control.rs:278-405`; AARE `AA\prototux__AARE\04030d190b28b90d130eeb1f62296289e3654ca1\aap\src\main\kotlin\net\prototux\aare\aap\FrameIo.kt:105-135,152-206` | 채널별 fragment 상태, 오류 종류, Failed 상태 유지, "한 프레임 = 한 write" 규칙 | GD13MY의 빈 fragment/평문 거부 정책을 근거 없이 완화, 헤더 미확보 숫자 대입 |
| P3 | TLS record·fragment 경계 | aasdk `AA\OpenCarDev__aasdk\9bf6adf933665dee26532201719fac14a047ccf1\src\Messenger\Cryptor.cpp:116-188` `decrypt()` — `frameLength-29`; LIVI `AA\f-io__LIVI\83f80d558cc83fb11cbbf21f68ae89f981830d0c\native\crates\livi-aa\src\tls.rs:154-254`; open-headunit `AA\andreknieriem__open-headunit\7152adf13a1e5a55799da12f841c8016d1f5cfe0\app\src\main\java\com\andrerinas\openheadunit\aap\AapSslContext.kt:229-342` 재사용 버퍼; aa-proxy `AA\aa-proxy__aa-proxy-rs\2f498a6ef2afddf2f8d1e654dd95d27b5b6c638e\src\ssl_rustls.rs:450-484` 세션 재사용 비활성 | 길이 기반 record 읽기, fragment 맵, 버퍼 재사용 규칙, 재연결 시 ticket 리스크 | OpenSSL BIO/rustls 코드와 인증서·개인키. 검증 비활성화 경로는 전부 제외 |
| P4 | 영상 ACK·디코더 복구 | OpenHU `AA\average-web-dev__OpenHU\49c5092a8a4850814866647210faf14d54a54320\src\autoapp\Service\MediaSink\VideoMediaSinkService.cpp:57-64,267-381`, `src\autoapp\Projection\FfmpegVideoOutput.cpp:259-329,499-623`; open-headunit `AA\andreknieriem__open-headunit\7152adf13a1e5a55799da12f841c8016d1f5cfe0\app\src\main\java\com\andrerinas\openheadunit\aap\AapVideo.kt:175-247` | consumed 기반 ACK, 조기 ACK, SPS/PPS 유지+IDR 대기, 하드→소프트 history 재주입, 이상 유형별 복구 | FFmpeg/MediaCodec 코드; AGPL 복사; "ACK 즉시 전송이 정답"이라고 단정 |
| P5 | 포커스·재개·해상도 협상 | OpenHU `AA\average-web-dev__OpenHU\49c5092a8a4850814866647210faf14d54a54320\include\f1x\openauto\autoapp\Service\MediaSink\VideoFocusPolicy.hpp:53-137`; BetterAuto `7a55ee5db1548c7b71377eb99fd00c61317ee27c`, `AA\simoneluconi__BetterAuto\7a55ee5db1548c7b71377eb99fd00c61317ee27c\app\src\main\java\com\simoneluconi\betterauto\aap\VideoChannel.kt:126-203`; pi-auto `AA\blakereuben__pi-auto-headunit\706a4faad7b42f1806ffbd959b9248d7c21e0c7d\crates\protocol-aap\src\video_setup.rs:353-397` | 오버레이/전화/페이지 입력, 지연 자발 focus, 재개 시 codecConfig 재전송, configuration index 검증 | 순정 MICOM/카메라 소유권을 무시하는 자발 화면 전환 |
| P6 | UiConfig·Insets 스키마 | AARE `AA\prototux__AARE\04030d190b28b90d130eeb1f62296289e3654ca1\aap\src\main\proto\aap_protobuf\service\media\sink\message\VideoConfiguration.proto:10-22`, `AA\prototux__AARE\04030d190b28b90d130eeb1f62296289e3654ca1\aap\src\main\proto\aap_protobuf\service\media\shared\message\UiConfig.proto:9-21`, `AA\prototux__AARE\04030d190b28b90d130eeb1f62296289e3654ca1\aap\src\main\proto\aap_protobuf\service\media\shared\message\Insets.proto:5-10` | 안전 영역 협상 필드 목록과 버전별 갱신 규칙 | AARE 예시 인셋(상하 32, 좌우 96)을 실측값으로 사용; 티맵 전용 강제 분할 추가 |
| P7 | 좌표·테스트 벡터 | LIVI `AA\f-io__LIVI\83f80d558cc83fb11cbbf21f68ae89f981830d0c\native\crates\livi-compositor\src\projection.rs:49-85,226-235,287-350`; pi-auto `AA\blakereuben__pi-auto-headunit\706a4faad7b42f1806ffbd959b9248d7c21e0c7d\crates\protocol-aap\src\video_setup.rs:597-658` | 레터박스 정규화, 상단 인셋 제외, 투과도 조건, Setup/Config/Start/Data 바이트 기대값 | Wayland/GPU 코드 복사, 미실행 테스트를 "검증됨"으로 기록 |
| P8 | AOA·타임아웃 구조 | LIVI `AA\f-io__LIVI\83f80d558cc83fb11cbbf21f68ae89f981830d0c\native\crates\livi-aa\src\usb.rs:23-50,240-273`; AARE `AA\prototux__AARE\04030d190b28b90d130eeb1f62296289e3654ca1\aap\src\main\kotlin\net\prototux\aare\aap\AapSession.kt:249-257,570-599` | 요청 문자열 집합, reset window/retry, 단계별 데드라인과 ping evidence | 문자열/타임아웃 값을 근거 없이 GD13MY에 대입 |

## 4. D 후보 — 재사용 제외

| 사유 | 프로젝트·SHA·정확한 경로·함수 | 관측 | 판정 |
|---|---|---|---|
| peer 검증 비활성화 | aasdk `9bf6adf933665dee26532201719fac14a047ccf1`, `AA\OpenCarDev__aasdk\9bf6adf933665dee26532201719fac14a047ccf1\src\Transport\SSLWrapper.cpp:125-147` `createBIOs()`, `doHandshake()` | `SSL_set_verify(ssl, SSL_VERIFY_NONE, nullptr)` | **D**. record 경계 관찰만 C |
| peer 검증 비활성화 | open-headunit `7152adf13a1e5a55799da12f841c8016d1f5cfe0`, `AA\andreknieriem__open-headunit\7152adf13a1e5a55799da12f841c8016d1f5cfe0\app\src\main\java\com\andrerinas\openheadunit\aap\AapSslContext.kt:387-413` `createSslContext()` | `NoCheckTrustManager()` 설치 | **D**. AGPL도 결합 제외 |
| peer 검증 비활성화 | LIVI `83f80d558cc83fb11cbbf21f68ae89f981830d0c`, `AA\f-io__LIVI\83f80d558cc83fb11cbbf21f68ae89f981830d0c\native\crates\livi-aa\src\tls.rs:49-85,141-152` `AcceptAny` | `verify_server_cert()`가 항상 성공 | **D** |
| peer 검증 비활성화 | AARE `04030d190b28b90d130eeb1f62296289e3654ca1`, `AA\prototux__AARE\04030d190b28b90d130eeb1f62296289e3654ca1\aap\src\main\kotlin\net\prototux\aare\aap\Cryptor.kt:200-204` `AcceptAll` | pinning 없으면 검증 무효 | **D** |
| peer 검증 비활성화 | BetterAuto `7a55ee5db1548c7b71377eb99fd00c61317ee27c`, `AA\simoneluconi__BetterAuto\7a55ee5db1548c7b71377eb99fd00c61317ee27c\app\src\main\java\com\simoneluconi\betterauto\aap\AapTls.kt:30-49,147-153` `AcceptAnyHeadUnit` | phone 측 역할, 차량 인증서 로그만 | **D** |
| peer 검증 비활성화 | aa-proxy-rs `2f498a6ef2afddf2f8d1e654dd95d27b5b6c638e`, `AA\aa-proxy__aa-proxy-rs\2f498a6ef2afddf2f8d1e654dd95d27b5b6c638e\src\ssl_rustls.rs:31-91,105-194` `AaServerCertVerifier`, `AaClientCertVerifier` | 양방향 verifier가 항상 성공 | **D** |
| 플랫폼 종속 | OpenAuto `aa90412bf93b5a5078495ea85ac9270c6297d369`, `AA\f1xpl__openauto\aa90412bf93b5a5078495ea85ac9270c6297d369\CMakeLists.txt:23,30-35` | Boost/libusb/Qt5/Protobuf/OpenSSL/RtAudio | 전체 포팅 **D**, 구조만 C |
| 플랫폼 종속 | OpenHU `49c5092a8a4850814866647210faf14d54a54320`, `AA\average-web-dev__OpenHU\49c5092a8a4850814866647210faf14d54a54320\CMakeLists.txt:23,77,103-112` | Qt6 6.8/FFmpeg/GPS/Boost | FFmpeg·Qt 코드 **D**, 정책만 C |
| 플랫폼 종속 | LIVI `83f80d558cc83fb11cbbf21f68ae89f981830d0c`, `AA\f-io__LIVI\83f80d558cc83fb11cbbf21f68ae89f981830d0c\native\Cargo.toml:1-4,28-57` | Rust 2024/slint/gstreamer/tokio/nusb/rustls | 코드 **D**, 프로토·테스트 설계만 C |
| 플랫폼/역할 불일치 | aa-proxy-rs `2f498a6ef2afddf2f8d1e654dd95d27b5b6c638e`, `AA\aa-proxy__aa-proxy-rs\2f498a6ef2afddf2f8d1e654dd95d27b5b6c638e\src\usb_functionfs.rs:1-15,59-85` | Linux gadget + TLS 종료 프록시 | **D**, ep0 경계만 C. GPL-2.0 결합도 **UNKNOWN** |
| 역할 불일치 | AARE `04030d190b28b90d130eeb1f62296289e3654ca1`, `AA\prototux__AARE\04030d190b28b90d130eeb1f62296289e3654ca1\aap\src\main\kotlin\net\prototux\aare\aap\AapSession.kt:249-257` | 폰 측 구현, 신뢰 모델 반대 | 코드 **D**, 와이어 규칙만 C |
| 라이선스 결합 | open-headunit `7152adf13a1e5a55799da12f841c8016d1f5cfe0`, `AA\andreknieriem__open-headunit\7152adf13a1e5a55799da12f841c8016d1f5cfe0\build.gradle.kts:1-6` | AGPL-3.0 | 코드 복사 **D**, 설계 참조 C |
| 라이선스 귀속 | LIVI `83f80d558cc83fb11cbbf21f68ae89f981830d0c`, `AA\f-io__LIVI\83f80d558cc83fb11cbbf21f68ae89f981830d0c\README.md:418-426` | GPL-3.0-or-later + `NOTICE` 귀속 문구 | 파생 시 법적 검토 전 **D** |
| 근거 부족 | AARE `AA\prototux__AARE\04030d190b28b90d130eeb1f62296289e3654ca1\aap\src\main\kotlin\net\prototux\aare\aap\channels\UiConfigUpdate.kt:6-20` + `GD\docs\android-auto\aare\TMAP_DISPLAY_IMPLEMENTATION.md:49-77` | 티맵 전용 분할 강제는 실측 없음 | **D**. 실폰 safe-area 측정 후 재평가 |
| 미확보 구현 | pi-auto `706a4faad7b42f1806ffbd959b9248d7c21e0c7d`, `AA\blakereuben__pi-auto-headunit\706a4faad7b42f1806ffbd959b9248d7c21e0c7d\crates\protocol-aap\src\tls.rs:1-27` | 공급 crate 부재로 신뢰 모델 미확인 | 구현 판정 **UNKNOWN**, 경계만 B |

## 5. UNKNOWN 항목

| 항목 | 왜 판정 불가 |
|---|---|
| aasdk `ACC_REQ_*`, `AASDK_MAJOR/MINOR`, flag 숫자 값(`02:52`, `03:53`) | 헤더 미다운로드 → 숫자 대입 금지 |
| pi-auto `security-openssl` 신뢰 모델(`04:56`) | crate 미다운로드 → B-1의 구현 등급 상승 금지 |
| LIVI `v10.5.0`(`748ec9420b719e5949b0d36a78d3f812738612e5`)과 HEAD 동일성(`01:26`) | 태그 코드 미대조 |
| AARE HEAD vs 설치 APK(v1.6.0) 런타임 차이(`03:56`) | 파일 차이만 확인 |
| GD13MY 실폰의 빈 fragment·평문 discovery·다중 TLS record·16MiB 메시지 여부(`03:57`) | 캡처 없음 |
| CE에서 위 정책을 실제 실행한 결과 | 빌드·에뮬레이터·실폰 시험 금지 → 전부 미수행 |

## 6. 실행 순서 권고(문서화 수준)

1. **B-1/B-2/B-4/B-5/B-8를 먼저 "규칙 문서"로만 옮긴다.** 코드 변경은 ARM fixture의 바이트 비교 후에만 검토한다.
2. **P1~P4를 정책 초안으로 정리**해 재연결·ACK·복구 시나리오별 기대 로그를 정의한다. 외부 코드의 이슈 이력은 가설 생성용으로만 쓴다.
3. **B-3/P6은 측정 전까지 동결**한다. 티맵 인셋은 실측값 확보가 선행 조건이다.
4. 모든 D 후보는 인증 검증 비활성화 여부를 다시 확인하기 전까지 후보 목록에 올리지 않는다.
5. **B-6/B-7/B-9는 요구사항 확인 후에만 검토**한다. 순정 라디오·안내 음성·차량 센서를 읽을 경로가 GD13MY에서 아직 UNKNOWN이기 때문이다.
6. 입력·오디오·차량 후보는 `06`, `07`의 완성된 행을 근거로 위 표(B-4~B-9)에 반영했다. 추가 실폰 검증 결과가 없으면 등급을 올리지 않는다.
