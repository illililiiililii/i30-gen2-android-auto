# 01 · 외부 소스 인벤토리

조사 시점: 2026-11-29. 방식: GitHub REST API로 기본 브랜치 HEAD와 태그를 확인하고, `raw.githubusercontent.com`에서 **필요한 소스 파일만** 고정 SHA로 내려받아 줄 번호를 붙여 읽었다. 저장소 전체는 클론하지 않았고 인증서/개인키 파일은 다운로드하지 않았다. 임시 경로는 `C:\Users\Admin\AppData\Local\Temp\opencode\aa-research\src\`이며 이 브랜치에 커밋하지 않는다. 총 160개 파일(9개 저장소 + AARE v1.6.0 비교용 4개).

## 1. 대상 저장소와 고정 커밋

| # | 프로젝트 | 저장소 URL | 기본 브랜치 HEAD(전체 SHA) | HEAD 날짜(UTC) | 안정 릴리스 | 라이선스(근거) |
|---|---|---|---|---|---|---|
| 1 | f1xpl/OpenAuto | https://github.com/f1xpl/openauto | `aa90412bf93b5a5078495ea85ac9270c6297d369` | 2024-12-12 | `v1.1.1` = `bfaf8e1e600cea1fd31ad7678c87c358dcd5f6b8`; `v1.1`, `v1.0`도 존재 | `Readme.md:31` "GNU GPLv3". GitHub API `license=null`, 트리에 LICENSE 파일 없음 → **README 기준 GPLv3** |
| 2 | OpenCarDev/aasdk | https://github.com/opencardev/aasdk | `9bf6adf933665dee26532201719fac14a047ccf1` (`newdev`) | 2026-06-11 | tag `v4.1.20260427-newdev.5`가 HEAD와 동일 SHA | `Readme.md:214` "GNU GPLv3"; GitHub API `license=null`, 트리에 LICENSE 없음 → README 기준 GPLv3. C++ 헤더의 "GPLv3 이상" 고지는 기존 연구 `PORTING_STATUS.md:9` 참조 |
| 3 | average-web-dev/OpenHU | https://github.com/average-web-dev/openhu | `49c5092a8a4850814866647210faf14d54a54320` | 2026-11-09 | 태그 없음 | GitHub API `license=GPL-3.0` |
| 4 | andreknieriem/open-headunit | https://github.com/andreknieriem/open-headunit | `7152adf13a1e5a55799da12f841c8016d1f5cfe0` | 2026-11-26 | `v.19.0-alpha` = `3036927b58eb8f519c9194c671e258b40a239550`; 마지막 정식 `v.4.0.0` = `5511654d0d01ec72db34f94befbcebcab3f8af23` | GitHub API `license=AGPL-3.0` |
| 5 | f-io/LIVI | https://github.com/f-io/LIVI | `83f80d558cc83fb11cbbf21f68ae89f981830d0c` | 2026-11-27 | `v10.5.0` = `748ec9420b719e5949b0d36a78d3f812738612e5` | GitHub API `license=GPL-3.0`; `README.md:420`은 **GPL-3.0-or-later** 및 `NOTICE`의 귀속 문구 의무(`:422`) 명시 |
| 6 | blakereuben/pi-auto-headunit | https://github.com/blakereuben/pi-auto-headunit | `706a4faad7b42f1806ffbd959b9248d7c21e0c7d` | 2026-08-29 | `v0.1.0-3-pi5-preview` = `198d1a9b7ac3c25ba0c8b152b738e9ce50525ac7` | GitHub API `license=GPL-3.0` |
| 7 | prototux/AARE | https://github.com/prototux/AARE | `04030d190b28b90d130eeb1f62296289e3654ca1` | 2026-11-25 | `v1.6.0` = `5d726fcdb4df43ba06dc56e52979a0082579a7f0` (실폰 설치 APK 기준) | GitHub API `license=GPL-3.0` |
| 8 | simoneluconi/BetterAuto | https://github.com/simoneluconi/BetterAuto | `7a55ee5db1548c7b71377eb99fd00c61317ee27c` | 2026-11-22 | `v0.4.0` = HEAD와 동일 SHA | GitHub API `license=GPL-3.0` |
| 9 | aa-proxy/aa-proxy-rs (추가) | https://github.com/aa-proxy/aa-proxy-rs | `2f498a6ef2afddf2f8d1e654dd95d27b5b6c638e` | 2026-11-29 | 태그 확인하지 않음(UNKNOWN) | GitHub API `license=GPL-2.0` |

추가 대상 선정 근거: 기존 인증 교차 검증 문서(`04_OPEN_SOURCE_CROSS_VALIDATION.md:116`)가 aa-proxy-rs를 "DHU/전화 TLS 종료 프록시"로 기록했다. 헤드유닛 자체 구현은 아니지만 TLS 캡슐화·프레이밍 경계를 검토할 가치가 있어 제한적 범위(TLS/framing)만 조사한다. JanRi3D/OpenAuto(`3ee859f`, MIT)는 기존 문서에서 PARTIAL로 분류돼 있고 새 정보가 없어 이번에는 제외한다.

## 2. 최신 HEAD와 안정 릴리스 차이가 중요한 경우

- **AARE**: 실폰 APK는 `v1.6.0`(`5d726fc`)이며 `main`은 `04030d1`이다. 티맵 관련 `UiConfigUpdate.kt`와 `VideoConfiguration.proto`는 두 커밋에서 바이트 단위로 동일하다(각 SHA의 파일을 내려받아 확인). 세션/프레이밍 코드의 변경 여부는 `03`에서 별도 표시한다.
- **open-headunit**: `main`(`7152adf`)은 2026-11-26 갱신본이고 정식 `v.4.0.0`은 훨씬 이전이다. 기존 인계가 인용한 `SslContextFactory.kt`/`TlsUnwrapLoop.kt`는 `main` 기준으로 다시 확인했다. 정식 릴리스와의 동일성은 확인하지 않았다(UNKNOWN).
- **aasdk/OpenAuto/OpenHU/BetterAuto**: 고정 HEAD가 각각 기존 연구의 커밋과 동일하므로 중복 비교를 피하고 함수 단위만 새로 읽었다.
- **LIVI**: 기존 문서의 `3af5485`는 더 이상 HEAD가 아니며 `83f80d5`로 이동했다. `v10.5.0`은 또 다른 SHA이므로 "안정 릴리스" 판단에는 `README.md`만 사용했다(코드 전체 diff 미실시 → UNKNOWN).

## 3. 조사한 파일 묶음(임시 경로 기준)

| 프로젝트 디렉터리 | 주요 파일 수 | 범위 |
|---|---:|---|
| `f1xpl__openauto/aa90412…` | 15 | Service(Entity/Pinger/Video/Input/Audio/Sensor), Projection(Video/Input/Qt/OMX/SequentialBuffer) |
| `OpenCarDev__aasdk/9bf6adf…` | 27 | USB(AOA query chain/endpoint/hub), Transport(USB/TCP/SSL), Messenger(stream/Cryptor/frame), Control/Video/Input 채널 |
| `average-web-dev__OpenHU/49c5092…` | 19 | UsbWatchdog/UsbReset, FfmpegVideoOutput, InputDevice, VideoService/VideoFocus, AudioGraph/Ducking, tests |
| `andreknieriem__open-headunit/7152adf…` | 21 | AapTransport/Framing/Reassembler/SSL/TlsUnwrap/Reconnect/Video/Audio/Control, protocol messages |
| `f-io__LIVI/83f80d5…` | 14 | livi-aa frame/session/tls/usb, livi-aa-stack protocol/discovery/channels, compositor projection/input, proto |
| `blakereuben__pi-auto-headunit/706a4fa…` | 22 | protocol-aap assembly/channel/ping/discovery/tls/video/input/byebye, transport-usb, session supervisor, docs |
| `prototux__AARE/04030d1…` | 16 | AapSession/FrameIo/Cryptor/Transport, Media/Car channels, UiConfig proto와 갱신 코드, certificates 문서 |
| `prototux__AARE@v1.6.0/5d726fc…` | 4 | 티맵 관련 비교용 동일 파일 |
| `simoneluconi__BetterAuto/7a55ee5…` | 19 | AapSession/FrameCodec/Tls, Video/Input/Audio/Mic/Sensor/Service 채널, USB/TCP transport, projection/audio |
| `aa-proxy__aa-proxy-rs/2f498a6…` | 5 | main, companion_protocol, ssl_rustls, usb_functionfs, usb_stream |

## 4. 재사용 판단 시 적용할 라이선스 주의

- AGPL-3.0(open-headunit) 코드는 GPL-3.0 제품 코드에 그대로 복사하지 않는다. 설계 참조(C)로만 취급한다.
- GPL-2.0(aa-proxy-rs)는 GPL-3.0-only 코드와의 직접 결합 가능성이 별도 검토 대상이다(라이선스 호환 판단은 UNKNOWN).
- LIVI는 GPL-3.0-or-later이지만 `NOTICE`의 "Based on LIVI by Lasse Heitgres" 귀속 조건이 파생 작업에 붙는다(`README.md:422`).
- 공개 인증서/개인키가 있는 저장소(aasdk `cert/`, LIVI/OpenAuto 파생)는 신원 자료를 **읽지도 복사하지도 않았다**. 인증 검증을 끄는 구현(`SSL_VERIFY_NONE`, trust-all)은 재사용 후보에서 제외한다.
