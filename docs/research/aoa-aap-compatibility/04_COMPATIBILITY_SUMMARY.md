# 04 · 호환성 종합 — GD13MY AOA/AAP 정적 조사

기준 SHA: `47d16aed15aeda9d0f1596b2952c0bc5bda9e721`. 연구 브랜치: `research/aoa-aap-compatibility`. 독립 worktree: `F:\i30-aoa-aap-research`. 작성 시점: 2026-11-30.

이 문서는 `00`~`03`의 결론을 종합한다. 제품 코드, 펌웨어, 인증서, 개인키, 다른 worktree는 변경하지 않았고 실폰·에뮬레이터·빌드를 실행하지 않았다. 기존 로그는 새 실행 증거가 아니라 과거 산출물의 재인용이다.

## 1. 조사 대상

| 대상 | URL | 고정 SHA |
|---|---|---|
| Android Open Accessory 1.0 / 2.0 | https://source.android.com/docs/core/interaction/accessories/aoa , https://source.android.com/docs/core/interaction/accessories/aoa2 | 문서, 2026-11-30 확인 |
| Android USB accessory overview | https://developer.android.com/develop/connectivity/usb/accessory | 문서, 2026-11-30 확인 |
| OpenCarDev/aasdk | https://github.com/OpenCarDev/aasdk | `9bf6adf933665dee26532201719fac14a047ccf1` |
| f1xpl/OpenAuto | https://github.com/f1xpl/openauto | `aa90412bf93b5a5078495ea85ac9270c6297d369` |
| average-web-dev/OpenHU | https://github.com/average-web-dev/openhu | `49c5092a8a4850814866647210faf14d54a54320` |
| andreknieriem/open-headunit | https://github.com/andreknieriem/open-headunit | `7152adf13a1e5a55799da12f841c8016d1f5cfe0` |
| f-io/LIVI | https://github.com/f-io/LIVI | `83f80d558cc83fb11cbbf21f68ae89f981830d0c` |
| prototux/AARE HEAD | https://github.com/prototux/AARE | `04030d190b28b90d130eeb1f62296289e3654ca1` |
| prototux/AARE v1.6.0 | https://github.com/prototux/AARE | `5d726fcdb4df43ba06dc56e52979a0082579a7f0` |
| blakereuben/pi-auto-headunit | https://github.com/blakereuben/pi-auto-headunit | `706a4faad7b42f1806ffbd959b9248d7c21e0c7d` |
| aa-proxy/aa-proxy-rs | https://github.com/aa-proxy/aa-proxy-rs | `2f498a6ef2afddf2f8d1e654dd95d27b5b6c638e` |
| simoneluconi/BetterAuto | https://github.com/simoneluconi/BetterAuto | `7a55ee5db1548c7b71377eb99fd00c61317ee27c` |

TLS Phase 2 기준 `14fbc28d44f99f7f9adb86f2fe9ed58e585b860b`는 완료된 별도 실험이며 이 조사에서 다시 다루지 않았다.

## 2. 분류 집계

| 분류 | AOA (`01`) | 버전 (`02`) | Discovery (`03`) | 합계 |
|---|---:|---:|---:|---:|
| `SAME` | 2 | 4 | 1 | 7 |
| `COMPATIBLE` | 8 | 2 | 5 | 15 |
| `AARE_SPECIFIC` | 2 | 1 | 2 | 5 |
| `POTENTIAL_ISSUE` | 2 | 2 | 6 | 10 |
| `UNKNOWN` | 0 | 1 | 1 | 2 |
| **합계** | **14** | **10** | **15** | **39** |

`SAME`은 바이트·필드·값까지 같음, `COMPATIBLE`은 공식 규격 또는 공개 구현이 허용하는 차이, `AARE_SPECIFIC`은 AARE 앱 선택/폰 구현/빌드 옵션에 기인한 차이, `POTENTIAL_ISSUE`는 좁은 범위·누락·엄격 검사로 인한 잠재 위험, `UNKNOWN`은 정적 분석으로 결정 불가를 뜻한다.

## 3. 영역별 결론

### 3.1 AOA

- 요청 `51/52/53`, 방향(`51` IN, `52/53` OUT), `bmRequestType` `0xc0/0x40`, 문자열 인덱스 `0→1→2→3`, 명시적 NUL, 2-byte LE 프로토콜 `1/2`, START의 value/index/data 0은 공식 AOA 문서와 공개 구현에 부합한다.
- 기본 model `Android Auto`는 `aasdk`, `LIVI`, `aa-proxy-rs`, AARE v1.6.0 필터와 정확히 같다(`SAME`). 기본 manufacturer `i30 Research`, description, version `1.0`은 규격이 허용하는 진단 값이다(`COMPATIBLE`).
- AARE 후보 manufacturer `i30 GD13MY AARE`와 model `Android Open Automotive Protocol`은 AARE v1.6.0의 model-only 필터에 맞춘 앱 선택 실험이므로 `AARE_SPECIFIC`다. AARE는 manufacturer/description/version/URI/serial을 보지 않는다.
- URI/serial 미전송은 공식 AOA상 허용되고 AARE도 요구하지 않는다. 다만 특정 앱이 요구하는지는 `UNKNOWN`.
- `POTENTIAL_ISSUE`: CE는 재열거 후 `18d1:2d00/2d01`만 받고, host는 `2d00/2d01/2d04/2d05`만 받는다. 공식 AOAv2 범위 `2d00`~`2d05`와 비교해 CE는 `2d04/2d05`, host는 `2d02/2d03`가 빠진다. CE는 Samsung `04e8:6860` MTP만 AOA 시작 조건으로 검사한다.
- `POTENTIAL_ISSUE`: CE는 interface number 0, alt 0, endpoint 정확히 2개, class `0xff`를 하드코딩하고 host는 `(0,0)` bulk 1쌍을 기대한다. 대상 `2d00/2d01`에서는 맞지만 공식/공개 구현의 descriptor 탐색보다 좁다. host 전용 WinUSB 우회는 ADB interface 혼동이 실제로 있었음을 보여준다.

### 3.2 AAP 버전 협상

- Request `00 03 00 06 00 01 00 01 00 06`, response `00 03 00 08 00 02 00 01 00 07 00 00`의 channel/flags/MID/BE 워드 구조는 `pi-auto`, `LIVI`, `aasdk`, `AARE`, `OHU`와 같다(`SAME`).
- GD는 `1.6`을 제안하고 기존 로그의 AARE 응답은 `1.7`, status `0`이다. `pi-auto`도 `1.6`을 제안하고 AARE v1.6.0은 `1.x (x<=7)`에 `1.7`을 답한다(`COMPATIBLE`).
- TLS 시작 트리거(성공 응답 후 `ENCAPSULATED_SSL`, MID 3, flags 3, channel 0)도 공개 HU와 같다(`SAME`).
- `POTENTIAL_ISSUE`: CE는 minor `>=6`을 요구하고 응답을 정확히 12B만 읽으며 host는 body 정확히 6B를 요구한다. `OHU`/`LIVI`는 trailing `VersionResponseOptions`를 소비하고, `OpenAuto`/`OHU`/`LIVI`는 status에 덜 엄격하다. 대상 AARE 응답에서는 문제가 없지만 옵션 부착 peer나 구형 peer에서 차이가 날 수 있다.
- AARE/BetterAuto는 request를 받아 응답하는 폰 측 역할이다. 이는 GD의 HU 역할과 반대이며 `AARE_SPECIFIC`이지 GD 상태 머신 결함이 아니다.
- `git blame`/`git log -S` 결과, AARE 도입 커밋들은 버전 협상 바이트·검사·트리거를 바꾸지 않았다(`SAME`). 자격증명 선택과 오류 상태 보고만 AARE 전용이다.

### 3.3 Service Discovery

- `AUTH_COMPLETE`(MID 4, status 0) → 암호화된 discovery request(MID 5) → 암호화된 response → 투사 또는 BYEBYE 순서는 공개 구현과 부합한다.
- 필드 번호 자체는 정확하다: top-level channel field 1, `headunit_info` field 17, `display_name` field 14, media sink field 3, `video_configs` field 4, resolution 1, frame_rate 2, density 5, touchscreen width/height 1/2. 고정 값은 800×480, 30 fps, density 160, video service id 3, 조건부 input service id 1이다.
- `POTENTIAL_ISSUE`: CE는 discovery request body를 전혀 파싱하지 않는다. 공개 구현은 label/device name/icon/phone info를 검증하거나 사용한다.
- `POTENTIAL_ISSUE`: `headunit_info`에 make/model/version만 있고 공개 HU가 채우는 year, vehicle id, software build가 없다. video의 codec type 10, margins 3/4, PAR 8, 안정 이미지의 ui_config 11도 없다. input service에는 keycodes가 없다.
- `POTENTIAL_ISSUE`: CE는 video 3과 조건부 input 1만 광고한다. 공개 HU는 오디오·마이크·센서·블루투스·내비·전화 상태 등을 포함한 넓은 카탈로그를 광고한다. 이 최소 프로파일은 AARE 도입 전부터 있던 GD 고정값이다.
- `AARE_SPECIFIC`: AARE HEAD만 TLS 후 channel 0 평문 SDR을 예외 수용하지만 설치 APK 기준 v1.6.0에서는 제거되어 GD와 일치한다. `I30_UI_CONFIG_DISCOVERY` opt-in UiConfig 삽입도 AARE 실험이며 안정 이미지에는 없다.
- `POTENTIAL_ISSUE`: surface가 없으면 identity 직후 BYEBYE_REQUEST(reason 1)를 보내고 응답을 검증하지 않는다. 공개 HU는 서비스 채널을 유지하거나 BYEBYE를 처리한다.

## 4. AARE 전용 상태 요약

| 항목 | 상태 | 근거 |
|---|---|---|
| AOA model/manufacturer/version 후보 | `AARE_SPECIFIC` | AARE v1.6.0 `accessory_filter.xml:5-6`, `UsbAccessoryTransport.kt:43-55`는 model만 필터. GD `tools/build_ce_usb.py:368-374`. |
| AARE 자격증명·상태 신호 | `AARE_SPECIFIC` (range 외) | `1fe3de2d4eebf7cf8c9c0b626e99b7564123e258`, `2200e250d8e00d383a3358e95fa6205ae85041ce`, `0f6c5a09c99393f23af8b1538578bdad2397227c`. 버전/discovery wire는 변경 안 함. |
| 폰 측 평문 SDR 예외 | `AARE_SPECIFIC` | AARE HEAD `AapSession.kt:382-390,883-889`; v1.6.0 `:382-387`에서 제거. |
| UiConfig discovery 실험 | `AARE_SPECIFIC` | `ce_aa_tls.c:952-981`, `ce_aa_uiconfig.h:6-8,41-81`, `I30_UI_CONFIG_DISCOVERY` opt-in. |
| AARE 이전부터 동일한 핵심 wire | `SAME` | `c3fe3970540f1d2e4e56a02f268d719819f2ff1a` baseline; identity/AOA/version/discovery 고정 바이트 모두 이 커밋에 존재. |

## 5. 확인되지 않은 사항

- 완전한 공식 AAP 규격이 공개되지 않아 AAP 결론은 공개 구현 추론이다.
- 이 작업에서는 실폰 연결을 하지 않았다. 앱 기본 선택, 재열거 타이밍, discovery 후 전화기 UI/재연결 반응은 실행 증거가 없다.
- `i30 GD13MY AARE`, OAP model, version `2.0` 후보에서 안드로이드가 실제로 어떤 앱을 선택하는지는 `UNKNOWN`.
- URI/serial이 특정 앱에 필수인지, 누락된 headunit_info/video/input 필드가 특정 Google AA 버전에서 치명적인지는 `UNKNOWN`.
- CE OEM `UsbFunctions` 레이아웃이 모든 개체의 stock `usbd.dll`과 맞는지는 `UNKNOWN`.
- LIVI `open_pipe()` 내부와 AARE HEAD 스냅샷의 앱 XML은 고정 스냅샷에 없어 세부 구현은 `UNKNOWN`. AARE v1.6.0 XML은 detached checkout에서 확인했다.

## 6. 문서 경로

- `docs/research/aoa-aap-compatibility/00_TASK_STATUS.md`
- `docs/research/aoa-aap-compatibility/01_AOA_COMPARISON.md`
- `docs/research/aoa-aap-compatibility/02_AAP_VERSION_COMPARISON.md`
- `docs/research/aoa-aap-compatibility/03_SERVICE_DISCOVERY_COMPARISON.md`
- `docs/research/aoa-aap-compatibility/04_COMPATIBILITY_SUMMARY.md`

재현 명령 예:

```powershell
git -C F:\i30-aoa-aap-research status --short --branch
git -C F:\i30-aoa-aap-research log -1 --format='%H %D %s'
git -C F:\i30-aoa-aap-research diff --check
```

## 7. 최종 판정

핵심 AOA control wire와 AAP version/discovery 봉투는 공식 AOA 문서와 공개 헤드유닛에 부합하며, 대상 AARE 세션에서 관측된 바이트와도 일치한다. 차이는 대부분 앱 선택 정책, 고정 진단 프로파일, 공개 HU가 채우는 선택 필드의 누락이다. 이를 즉시 치명적 비호환으로 단정할 근거는 없고, 동시에 정적 분석만으로 안전하다고 단정할 수도 없다. `POTENTIAL_ISSUE` 10건과 `UNKNOWN` 2건은 실폰 로그/캡처가 있을 때 다시 판정해야 한다.

최종 커밋 SHA는 푸시 완료 후 최종 보고서에 기록한다. 문서에는 자기 참조 SHA를 포함하지 않는다.
