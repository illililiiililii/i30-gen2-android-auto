# 02 · AAP 버전 협상 비교 — GD13MY vs 공개 헤드유닛/폰 구현

기준 SHA: `47d16aed15aeda9d0f1596b2952c0bc5bda9e721`. 작성 시점: 2026-11-30. 정적 분석만 수행했고 이 작업에서는 폰·에뮬레이터·빌드를 실행하지 않았다.

**중요 한계:** Android Auto의 완전한 공식 AAP 규격은 공개되어 있지 않다. 아래 `SAME`/`COMPATIBLE` 판정은 공개 구현 간 대조와 GD13MY 소스·기존 로그에서 나온 **추론**이며, 비공개 공식 규격 준수 주장이 아니다. 세부 프레이밍 배경은 기존 `research/upstream-headunit-comparison/03_AAP_PROTOCOL_COMPARISON.md`를 재사용하고, 여기서는 버전 협상 값과 상태 처리만 다룬다.

## 1. 외부 소스 약어

`AA = C:\Users\Admin\AppData\Local\Temp\opencode\aa-research\src`

| 약어 | URL | 고정 SHA |
|---|---|---|
| `aasdk` | https://github.com/OpenCarDev/aasdk | `9bf6adf933665dee26532201719fac14a047ccf1` |
| `OpenAuto` | https://github.com/f1xpl/openauto | `aa90412bf93b5a5078495ea85ac9270c6297d369` |
| `LIVI` | https://github.com/f-io/LIVI | `83f80d558cc83fb11cbbf21f68ae89f981830d0c` |
| `AARE-H` | https://github.com/prototux/AARE | `04030d190b28b90d130eeb1f62296289e3654ca1` |
| `AARE-160` | https://github.com/prototux/AARE | `5d726fcdb4df43ba06dc56e52979a0082579a7f0` |
| `OHU` | https://github.com/andreknieriem/open-headunit | `7152adf13a1e5a55799da12f841c8016d1f5cfe0` |
| `BetterAuto` | https://github.com/simoneluconi/BetterAuto | `7a55ee5db1548c7b71377eb99fd00c61317ee27c` |
| `pi-auto` | https://github.com/blakereuben/pi-auto-headunit | `706a4faad7b42f1806ffbd959b9248d7c21e0c7d` |

## 2. GD13MY 실제 바이트

| 방향 | 실제 바이트 | 해석 |
|---|---|---|
| Version Request (CE) | `00 03 00 06 00 01 00 01 00 06` | channel `0`, flags `0x03` (`FIRST|LAST`), length `0x0006` BE, MID `0x0001`, major `1`, minor `6` |
| Version Request (host 테스트 벡터) | `00 03 00 06 00 01 00 01 00 06` | 동일 (`tests/test_phase2.py:28-29`) |
| Version Response (기존 실폰 로그 재인용) | `00 03 00 08 00 02 00 01 00 07 00 00` | channel `0`, flags `3`, length `8`, MID `2`, major `1`, minor `7`, status `0` |
| Encapsulated TLS 전송 (CE) | `00 03 <len_hi> <len_lo>` + `00 03` + TLS record | channel `0`, flags `3`, MID `3` |

근거: `src/ce/aa_wire.c:34-59`, `src/i30_receiver/protocol.py:24,53-64`, `src/ce/ce_aa_usb_client.c:375-385`, `src/ce/ce_aa_tls.c:698-710`. 기존 로그는 `docs/testing/AARE_REGRESSION_TASK.md:126`이며 이번 조사에서 새로 연결해 얻은 값이 아니다.

`length`는 4바이트 헤더 다음의 MID+body 길이이므로 request는 `6+4=10`바이트, response는 `8+4=12`바이트다. `FIRST`이면서 `LAST`인 짧은 메시지이므로 4바이트 total-size 확장 헤더는 사용하지 않는다.

## 3. 항목별 비교

| 항목 | 분류 | GD13MY 근거 / 값 | 외부 근거 / 값 | 차이 원인과 판정 근거 |
|---|---|---|---|---|
| MID / channel / flags / endianness | `SAME` | `aa_wire.c:37` request `00 03 00 06 00 01 ...`; `:51-57` response의 channel `0`, flags `3`, MID `2`, BE word 검사. `src/i30_receiver/wire.py:7-10,40-58`도 `>BBH`/`>H` 사용. | `pi-auto crates/protocol-aap/src/control.rs:463-468` request payload `[0,1,0,1,0,6]`, 같은 모듈 `:455-460` MID BE 인코딩. `LIVI native/crates/livi-aa/src/frame.rs:33-46` MID BE + short header. `AARE-H aap/src/main/kotlin/net/prototux/aare/aap/Frame.kt:22-25,49-50` flags 정의, `AapSession.kt:548-554` response 전송. `OHU app/src/main/java/com/andrerinas/openheadunit/aap/AapVersionNegotiation.kt:40-41` channel `0`, flags `3`, MID `2` 요구. | 구조적 동일. `ce_aa_tls.c:704` 주석은 "plaintext control channel"이라고 쓰지만 실제 flags는 `3`이고 channel `0`이 control을 나타낸다. 공개 구현도 같은 조합을 쓴다. |
| 패킷 길이 / 확장 헤더 | `SAME` | request wire 10B, response 정확히 12B 읽음(`aa_wire.c:37-38,45-53`); FIRST 단독일 때만 total size(`aa_wire.c:22-29`, `wire.py:50-55`). | `pi-auto crates/protocol-aap/src/control.rs:349-352` body 정확히 6B; `LIVI native/crates/livi-aa/src/frame.rs:40-46` short header; `AARE-H Frame.kt:40-50` short/extended 구분. | 버전 메시지는 단일 프레임이므로 확장 헤더가 없다는 점이 일치한다. |
| Version 값 제안 | `COMPATIBLE` | GD는 `1.6` 제안(`protocol.py:24,53-54`, `aa_wire.c:37`). CE는 응답 minor `>=6` 허용(`ce_aa_usb_client.c:375`), host는 minor를 검사하지 않음(`protocol.py:61-64`). 기존 로그의 응답은 `1.7`, status `0`. | `pi-auto crates/protocol-aap/src/control.rs:25` = `{1,6}` 제안. `AA\prototux__AARE@v1.6.0\5d726fcdb4df43ba06dc56e52979a0082579a7f0\aap\src\main\kotlin\net\prototux\aare\aap\AapSession.kt:799-808`는 `1.x (x<=7)` 요청에 `1.7` 응답. `AARE-H AapSession.kt:803-812` 동일. `OHU app/src/main/java/com/andrerinas/openheadunit/aap/GalVersionPolicy.kt:31-34`는 `GAL_6_1` 프로파일 사용. `aasdk src/Channel/Control/ControlServiceChannel.cpp:46-49`는 BE major/minor 삽입(상수 헤더는 스냅샷에 없어 숫자는 `UNKNOWN`). `LIVI native/crates/livi-aa/src/session.rs:382-390`도 BE 전송(숫자 상수 미확인). | 값 차이이지 메시지 구조 차이가 아니다. AARE는 GD의 `1.6`에 `1.7`을 답하고 GD는 이를 받아들이므로 대상 조합에서는 호환. |
| Major/minor/status 해석 | `COMPATIBLE` | CE: `read16(+6)==1`, minor `+8`, status `+10`이 0이어야 함(`aa_wire.c:55-57`). Host: `>HHh`, status `!=0` 또는 major `!=1` 거부(`protocol.py:61-64`). | `pi-auto control.rs:353-363` BE major/minor + signed BE status. `OHU AapVersionNegotiation.kt:37,42,55-57` 동일. `AARE-H AapSession.kt:540-552` BE major/minor, status `0,0`. `aasdk ControlServiceChannel.cpp:243-250` status만 `big_to_native`. | 워드 순서는 같다. CE는 두 status 바이트를 16-bit word로 비교해 `0xffff`를 거부하고, host는 signed `h`로 같은 결과가 된다. `aasdk`가 major/minor를 native로 변환해 로그에 남기는 부분은 구현 세부사항이지 wire 차이가 아니다. |
| Status/minor 거부 정책 | `POTENTIAL_ISSUE` | CE는 nonzero status, major≠1, minor `<6` 거부(`aa_wire.c:55-57`, `ce_aa_usb_client.c:375`). Host는 status/major만 검사하고 minor는 무시(`protocol.py:62-64`). | `pi-auto control.rs:358-363` nonzero status만 거부하고 minor는 저장. `OpenAuto src/autoapp/Service/AndroidAutoEntity.cpp:92-107`는 `MISMATCH`에서만 종료. `OHU AapVersionNegotiation.kt:55-57`는 signed `-1`만 실패. `LIVI session.rs:465-474`는 `VERSION_STATUS_MISMATCH`만 비교. | AARE 응답(`1.7`, status 0)에서는 문제가 없다. 그러나 CE의 minor 하한은 host와 공개 헤드유닛보다 엄격해, 성공 status를 보내는 구형/대체 peer의 `1.5` 이하 응답을 CE만 거부할 수 있다. 관측된 실패는 없으므로 잠재 이슈로 분류한다. |
| Trailing `VersionResponseOptions` | `POTENTIAL_ISSUE` | CE는 정확히 12B만 읽어 다음 TLS 프레임과 경계를 맞춤(`aa_wire.c:38,45-53`). Host는 body 길이 6을 강제(`protocol.py:58-60`). | `OHU AapVersionNegotiation.kt:43-54`는 12B 초과 시 options proto 파싱. `LIVI session.rs:474`는 `body[6..]`를 `ping_config`로 소비. `AARE-H AapSession.kt:548-553` / `AARE-160`는 정확히 6B body 전송. `pi-auto control.rs:350-352`도 정확히 6B 요구. | 공개 구현 간에도 정책이 갈린다. 옵션을 붙이는 peer는 GD host에서 거부되고 CE에서는 잉여 바이트가 staged buffer에 남을 수 있다. GD13MY 로그에서는 관측되지 않았다. |
| TLS 시작 트리거 | `SAME` | Host: 응답 수락 → `Stage.TLS` → `ENCAPSULATED_SSL` (`protocol.py:160-166,182-189`). CE: 성공 + minor≥6 → `i30_ce_authenticate()` (`ce_aa_usb_client.c:375-385`), ClientHello가 `00 03 ... 00 03 <TLS>`로 전송(`ce_aa_tls.c:698-710`). | `LIVI session.rs:461-485` 동일 순서. `pi-auto control.rs:362-363` = `StartTlsClient`. `OpenAuto AndroidAutoEntity.cpp:99-108` = `doHandshake()` + `sendHandshake()`. `aasdk ControlServiceChannel.cpp:53-60` = `MESSAGE_ENCAPSULATED_SSL`, PLAIN. | HU 역할에서 트리거와 MID/flags가 같다. 전화기 측 구현의 역방향 상태는 별도 항목으로 분리한다. |
| 전화기 측 역할 반전 | `AARE_SPECIFIC` | GD는 request를 보내고 TLS client를 시작한다. | `AARE-H AapSession.kt:533-554`는 `VERSION_REQUEST` 수신 후 응답하고 `enterHandshake()`(`:557-564`), `:566-575`에서 HU ClientHello를 소비. `AARE-160 AapSession.kt`도 같은 구조. `BetterAuto app/src/main/java/com/simoneluconi/betterauto/aap/AapSession.kt:145-159`도 request 수신 후 echo 응답, 이후 SSL 데이터 처리. | 역할이 반대일 뿐 바이트 호환. GD의 상태 머신 결함으로 해석하면 안 된다. |
| AARE 도입이 GD 협상을 바꿨는가 | `SAME` | `git blame` 결과 `aa_wire.c:34-59`, `protocol.py:53-64` 전부 `c3fe3970540f1d2e4e56a02f268d719819f2ff1a`(2026-11-23). `-S 'i30_aa_negotiate_version'`, `-S 'VERSION = (1, 6)'`도 같은 커밋만 반환. | AARE 관련 커밋 `1fe3de2d4eebf7cf8c9c0b626e99b7564123e258`(프로파일/상태 신호), `b912009113ee52dd7023c10c0195712fe5ecf621`(guest 인계), `2200e250d8e00d383a3358e95fa6205ae85041ce`(AARE 전용 자격증명), `0f6c5a09c99393f23af8b1538578bdad2397227c`(링크 복구)은 request 바이트·검사·서명·트리거를 바꾸지 않음. | 버전 협상 자체는 AARE 이전부터 동일. 자격증명 선택/오류 보고/TLS 복구만 AARE 전용 변경. |
| 완전한 공식 AAP 규격 | `UNKNOWN` | GD 소스와 기존 로그만 있음. | 고정 스냅샷 어디에도 완전한 공식 명세 없음. `pi-auto control.rs:20-25`, `OHU GalVersionPolicy.kt:8-15`는 관측 기반 주석만 제공. | 모든 호환 판정은 공개 구현 추론. 공식 규격 준수나 미측정 하드웨어 동작을 주장하지 않는다. |

## 4. 재현 명령

```powershell
git -C F:\i30-aoa-aap-research blame -L 34,59 -- src/ce/aa_wire.c
git -C F:\i30-aoa-aap-research log -S 'i30_aa_negotiate_version' --format='%H %ad %s' --date=short
git -C F:\i30-aoa-aap-research log -S 'VERSION = (1, 6)' --format='%H %ad %s' --date=short
```

## 5. 결론

- Version Request/Response의 프레임 구조, MID, BE 워드 순서, TLS 시작 트리거는 공개 HU 구현과 같다(`SAME`).
- 제안 버전 `1.6`과 응답 `1.7`의 값 차이는 호환 가능하며(`COMPATIBLE`), AARE v1.6.0의 응답 규칙과도 일치한다.
- CE의 minor 하한과 고정 12B 응답 길이는 대상 AARE 세션에서는 문제가 없지만, 옵션 부착 peer나 구형 peer에 대해서는 `POTENTIAL_ISSUE`로 남긴다.
- AARE 도입은 버전 협상 바이트를 변경하지 않았다. 자격증명/AARE 상태 처리 변경은 `AARE_SPECIFIC`이며 이 문서의 협상 결론과 분리한다.
- 공식 완전 규격 부재로 AAP 결론 전체는 공개 구현 기반 추론이다.
