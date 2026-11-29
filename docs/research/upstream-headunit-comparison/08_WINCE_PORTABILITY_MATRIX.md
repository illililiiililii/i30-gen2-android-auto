# 08 · WinCE 이식성 매트릭스

기준: CE 6.0 / PE32 little-endian ARM·Thumb(기irmware 판별 `0x01c2`, `docs/archive/PORTING_STATUS.md:21`), ARM Cortex-A8 계열, BearSSL 0.6 + h264bsd, 800×480@30FPS.여기서 "이식성"은 **정적 의존성과 코드 경계**에 대한 판단이며, CE에서 실제 빌드·실행한 결과가 아니다. 실행 검증은 모두 UNKNOWN이다.

## 1. 현재 GD13MY 배포 경로와 외부 경로의 경계

| 계층 | GD13MY 배포 코드 | 외부 구현이 요구하는 것 | 어댑터 필요성 |
|---|---|---|---|
| USB/AOA | CE `USBDeviceAttach` + OEM USB 함수 테이블(`src/ce/ce_aa_usb_client.c:94,423`), 호스트는 libusb/WinUSB(`src/i30_receiver/usb_pc.py`, `usb_winusb.py`) | libusb-1.0 비동기 전송, Linux FunctionFS, Java USB accessory, Rust `nusb` | **필수**. 호스트 전용 Path는 product CE 바이너리에 그대로 들어가지 않는다 |
| TLS | BearSSL 0.6 정적 라이브러리, `src/ce/ce_aa_tls.c` | OpenSSL 1.1/3, Android `SSLEngine`/Conscrypt, rustls/aws-lc | **필수**. 인증 검증을 끄는 구현은 후보 제외 |
| Protobuf | 수작업 varint/field 파서(`src/ce/ce_aa_projection.c:112`, `src/i30_receiver/schema.py`) | 생성된 C++/Kotlin/Rust protobuf 클래스 | 선택. wire 스키마만 참조 가능 |
| 영상 | h264bsd + BGRA/RGB565 변환 + GDI/DirectDraw(`src/ce/ce_aa_video.c`) | FFmpeg/libavcodec, OMX/MediaCodec, Qt/QML, GStreamer, Slint | **필수**. 디코더·표면·ACK 경계만 분리 참조 |
| 입력 | CE window message/poll(`src/ce/ce_aa_projection.c:240,288`) | Qt 이벤트, Android MotionEvent, libinput, Compose pointer | **필수**. 좌표계/포커스 규칙만 참조 |
| 오디오/차량 | WAVE API + 순정 MICOM/UComH 충돌 회피(`src/ce/ce_supervisor.c`, `src/ce/ce_wave.c`) | QtAudio/RtAudio/AAudio/GStreamer, Linux audio focus, Shizuku | **필수**. OEM 자원 소유권은 외부 코드에 대응물 없음 |

현재 로컬 빌드는 `arm-none-eabi-gcc` + freestanding 정적 링크로 `i30usb.dll`/`i30aa.exe`/`i30nav.dll`을 만든다(`tools/build_ce_usb.py:216-217,229,237-238,287-291`). 이는 CE SDK/Platform Builder 검증을 대체하지 않는다(`docs/archive/PORTING_STATUS.md:22`).

## 2. 프로젝트별 매트릭스

| 프로젝트(고정 SHA) | 언어·런타임과 의존성(근거) | 플랫폼 독립 경계 | CE 이식에 필요한 어댑터 | 분류 | 핵심 장애물 |
|---|---|---|---|---|---|
| f1xpl/OpenAuto `aa90412` | C++14, CMake; Boost system/log, libusb-1.0, Qt5 Multimedia/Bluetooth, Protobuf, OpenSSL, RtAudio(`CMakeLists.txt:23,30-35`). Pi 경로는 Broadcom ilclient/OpenMAX | Service/Entity, 채널 분리, Pinger 구조 | USB, Qt→CE 창, OMX/Qt video→h264bsd+GDI, RtAudio→WAVE | **C** (구조 참조). 전체 포팅은 **D** | CE용 Qt5/RtAudio/Boost ABI 없음; `PORTING_STATUS.md:10`의 구성 실패 기록 |
| OpenCarDev/aasdk `9bf6adf` | C++17 필수(`CMakeLists.txt:151-152`); Boost system/log_setup/log, libusb-1.0, OpenSSL, protobuf v30 내장, Abseil(`:226-267`) | Messenger의 frame/stream/channel, USB query chain, ControlServiceChannel | libusb→CE USB 함수 테이블, OpenSSL memory BIO→BearSSL record, protobuf→수작업 파서 | **C** (알고리즘/와이어 참조). 코드 직접 채택은 **B~D** | C++17/Boost/Abseil/protobuf v30 CE 포팅 미검증; `SSL_VERIFY_NONE` 구현은 재사용 제외 |
| average-web-dev/OpenHU `49c5092` | C++17, Qt6 6.8(QML/Quick/DBus/WebSockets), FFmpeg(libavcodec/avutil/swscale), Boost, protobuf, aasdk, libusb, OpenSSL, gps(`CMakeLists.txt:23,77,103-112`) | FfmpegVideoOutput의 디코드/렌더 분리, AudioGraph/Ducking, VideoFocus 정책, UsbWatchdog | Qt6→CE UI, FFmpeg→h264bsd, Linux USB watchdog→OEM registration | **C** (정책/상태 전이 참조); FFmpeg 코드 자체는 **D** | Qt6 6.8와 FFmpeg의 CE ABI 부재, GPS 서비스 의존 |
| andreknieriem/open-headunit `7152adf` | Android/Kotlin, AGPL-3.0. Gradle plugin Android application + Kotlin Compose + protobuf(`build.gradle.kts:1-6`). 네이티브 ffmpeg 및 native transport 일부 | AapMessageFraming/Reassembler, 재연결 정책, TLS unwrap 루프 | Java/Kotlin 런타임 자체가 CE에 없음; 로직을 C로 재작성해야 함 | **C** (정책/알고리즘만). 코드 이식 **D**. AGPL 라이선스도 결합 배제 | trust-all TLS 구현은 재사용 후보 제외; AGPL-3.0 |
| f-io/LIVI `83f80d5` | Rust 2024 + workspace 40여 crate, slint 1.19, gstreamer 0.25, tokio, nusb, rustls 0.23, prost, zbus(`native/Cargo.toml:1-4,30-57`). GPL-3.0-or-later + NOTICE 귀속(README:420,422) | livi-aa 프레임/세션, proto 정의, zero-copy 설계 | Rust std/tokio/slint/GStreamer 전부 CE 미검증 | **C** (와이어·설계 참조), 코드 이식 **D** | 의존성 규모가 CE 이미지에 부적합; 무선/다중 세션은 목표 범위 밖 |
| blakereuben/pi-auto-headunit `706a4fa` | Rust 2024, rust-version 1.85, GPL-3.0-or-later(`Cargo.toml:18-23`); platform-linux, transport-usb, security-openssl, media-gstreamer(`:3-16`) | protocol-aap crate는 비교적 순수한 wire/상태 코드; transport/platform은 분리됨 | Rust 런타임/alloc, OpenSSL→BearSSL, libusb/Linux USB→CE, GStreamer→WAVE | **C** (protocol-aap 알고리즘); crate 자체 이식 **UNKNOWN/불리** | 실폰 독립 신원 거부 문서가 프로젝트 정책(기존 연구 참조). Rust CE toolchain 미확인 |
| prototux/AARE `04030d1` | Android/Kotlin + JVM Gradle/Protobuf(`build.gradle.kts:1-6`), GPL-3.0. 폰 측 재구현 | proto 스키마, UiConfig/Insets 갱신 경로, FrameIo 상태 | Kotlin JVM→CE 없음; proto만 C로 재기술 | **C** (와이어/정책 참조), 코드 이식 **D** | 헤드유닛이 아니라 폰 앱; TLS 신뢰 모델이 GD13MY와 다름 |
| simoneluconi/BetterAuto `7a55ee5` | Android/Kotlin + Compose + protobuf(`build.gradle.kts:1-6`), GPL-3.0, v0.4.0 == HEAD | FrameCodec, 채널별 메시지 구성, AudioPacing | Kotlin/Compose/Shizuku/AudioManager 전부 CE 대응 없음 | **C** (오디오 우선순위·패이싱 설계 참조) | Shizuku/안드로이드 오디오 라우팅 의존; 실폰 검증 근거 없음 |
| aa-proxy/aa-proxy-rs `2f498a6` | Rust, GPL-2.0(`Cargo.toml` 메타데이터). Linux FunctionFS + rustls 기반 프록시 | 프레임/TLS 캡슐화 경계 | FunctionFS→CE 디바이스 스택; 프록시 역할 자체가 목표와 다름 | **C** (경계 참조), 코드 이식 **D** | GPL-2.0과 GPL-3.0 제품 결합 판단 **UNKNOWN**; TLS 종료 주체가 다름 |

## 3. 공통 이식 장애물 (근거와 함께)

1. **ABI/컴파일러**: CE6 SDK 유무와 import library가 확인되지 않았다(`PORTING_STATUS.md:22`). 현재 검증된 것은 GNU ARM freestanding 링크(`tools/build_ce_usb.py:287-291`)뿐이다. C++17 예외/RTTI, Rust std, Qt meta-object는 이 경로에 없다.
2. **USB 소유권**: 외부 구현은 커널/USB 스택을 직접 열지만 GD13MY는 순정 MUSB/USBD 등록과 OEM 함수 테이블을 통해야 한다(`ce_aa_usb_client.c:94,423`; `PORTING_STATUS.md:24`). 호스트 `winusb-direct` 수정은 Windows 호스트 전용이며 제품 CE 코드에 그대로 넣을 수 없다.
3. **TLS**: aasdk의 memory BIO 방식(`src/Transport/SSLWrapper.cpp`)과 open-headunit의 SSLEngine unwrap 루프는 BearSSL의 `br_sslengine` 계약과 1:1 대응하지 않는다. 검증 비활성화 코드는 배제.
4. **메모리/스레드**: 외부는 비동기 큐·여러 워커 스레드를 사용한다. CE에서는 단일 I/O 루프와 제한된 버퍼가 권장되고 실제 가용 RAM 추정도 불가다(`PORTING_STATUS.md:25`).
5. **디코더/표면**: OpenHU의 FFmpeg→QVideoFrame 복사, OpenAuto의 OMX 경로는 h264bsd + BGRA/RGB565 + GDI/DirectDraw 경로와 바이트 레이아웃이 다르다. UYVY DirectDraw는 아직 명세 단계다(`PROJECT_STATUS.md:19`).
6. **오디오·차량**: 외부 오디오 포커스/덕킹은 Linux/Android 정책이다. GD13MY는 순정 지도·후방카메라·MICOM과 자원을 공유하므로 `ce_supervisor.c`의 양도 계약이 우선한다.
7. **라이선스**: GPL-3.0-or-later(LIVI NOTICE), AGPL-3.0(open-headunit), GPL-2.0(aa-proxy-rs)를 GPL-3.0 제품에 결합하는 조건은 법적 판단이 필요하며 이 조사에서는 **UNKNOWN**으로 둔다.

## 4. 호스트 전용으로 유지해야 하는 것

`src/i30_receiver/usb_pc.py`, `usb_winusb.py`, `display_pc.py`, `audio_win.py`와 `tools/emulate_ce_usb.py`는 Windows 호스트 진단/에뮬레이션 자산이다. 외부 구현의 Linux/Android USB·디스플레이 코드를 이 계층에 옮겨 비교 테스트를 만드는 것은 가능하지만, CE 배포 이미지에 넣지 않는다. 반대로 호스트에서 검증된 재연결 정책을 CE로 옮길 때는 OEM 드라이버 등록 키 재사용 등 별도 어댑터가 필요하다(기존 `AARE_CONNECT_STABILITY_VERIFICATION_20261129.md`).

## 5. 판정 요약

- **직접 재사용(A)** 후보는 이 매트릭스에서 없음. CE에서 실행 가능한 외부 모듈을 확인하지 못했다.
- **어댑터 이식(B)** 가능성은 aasdk Messenger/Channel의 알고리즘을 C로 재작성하는 좁은 범위에서만 검토한다.
- **설계 참조(C)** 가 가장 현실적이며, 특히 USB watchdog/재연결 정책, TLS record 경계, Video ACK/UiConfig 메시지 경로, AudioPacing이다.
- **D/UNKNOWN** 판정의 근거는 위 표와 3절에 정리했다. 모든 "실제 CE 동작"은 UNKNOWN이다.
