# 01 · AOA 구현 비교 — GD13MY vs Android 공식 문서 / 공개 헤드유닛

기준: `feature/aare-auto-connect` HEAD `47d16aed15aeda9d0f1596b2952c0bc5bda9e721`, research worktree `F:\i30-aoa-aap-research`.
작성 시점: 2026-11-30. 정적 소스 분석만 사용했고, 이 조사에서는 폰·에뮬레이터·빌드를 실행하지 않았다.

## 1. 1차 규격과 외부 소스

- Android 공식 AOA 1.0: https://source.android.com/docs/core/interaction/accessories/aoa — 요청 `51`(GET_PROTOCOL), `52`(SEND_STRING), `53`(START), 문자열 인덱스 `0..5`, 재열거 후 VID/PID 검사, bulk endpoint 사용.
- Android 공식 AOA 2.0: https://source.android.com/docs/core/interaction/accessories/aoa2 — 프로토콜 `1/2`, VID `0x18d1`, PID `0x2d00`~`0x2d05`, request `58`, HID `54`~`57`.
- Android USB accessory overview: https://developer.android.com/develop/connectivity/usb/accessory — 앱 선택은 accessory filter의 manufacturer/model/version 정책으로 이루어진다.

| 약어 | URL | 고정 SHA | 로컬 고정 경로 |
|---|---|---|---|
| `aasdk` | https://github.com/OpenCarDev/aasdk | `9bf6adf933665dee26532201719fac14a047ccf1` | `AA\OpenCarDev__aasdk\<SHA>` |
| `LIVI` | https://github.com/f-io/LIVI | `83f80d558cc83fb11cbbf21f68ae89f981830d0c` | `AA\f-io__LIVI\<SHA>` |
| `OpenAuto` | https://github.com/f1xpl/openauto | `aa90412bf93b5a5078495ea85ac9270c6297d369` | `AA\f1xpl__openauto\<SHA>` |
| `aa-proxy-rs` | https://github.com/aa-proxy/aa-proxy-rs | `2f498a6ef2afddf2f8d1e654dd95d27b5b6c638e` | `AA\aa-proxy__aa-proxy-rs\<SHA>` |
| `pi-auto` | https://github.com/blakereuben/pi-auto-headunit | `706a4faad7b42f1806ffbd959b9248d7c21e0c7d` | `AA\blakereuben__pi-auto-headunit\<SHA>` |
| `AARE HEAD` | https://github.com/prototux/AARE | `04030d190b28b90d130eeb1f62296289e3654ca1` | `AA\prototux__AARE\<SHA>` |
| `AARE v1.6.0` | https://github.com/prototux/AARE | `5d726fcdb4df43ba06dc56e52979a0082579a7f0` | `F:\i30-gen2-android-auto\build\aare-upstream` (detached HEAD, 읽기 전용 재사용) |

`AA = C:\Users\Admin\AppData\Local\Temp\opencode\aa-research\src`. 이 경로는 이번 조사에서 커밋하지 않는다.

분류 의미: `SAME`은 값·구조까지 같음, `COMPATIBLE`은 공식 AOA 또는 공개 구현이 허용하는 차이, `AARE_SPECIFIC`은 AARE 앱 선택·AARE 진단을 위한 값, `POTENTIAL_ISSUE`는 공식 범위보다 좁거나 관측된 실패 가능성이 있는 차이, `UNKNOWN`은 정적 분석으로 판정 불가를 뜻한다.

## 2. GD13MY 실제 AOA 값과 요청

CE 배포 경로의 기본 identity는 다음과 같다.

| 인덱스 | 필드 | 문자열 | UTF-8 + NUL 바이트 |
|---|---|---|---|
| 0 | manufacturer | `i30 Research` | `69 33 30 20 52 65 73 65 61 72 63 68 00` |
| 1 | model | `Android Auto` | `41 6e 64 72 6f 69 64 20 41 75 74 6f 00` |
| 2 | description | `i30 GD13MY USB test` | `69 30 20 47 44 31 33 4d 59 20 55 53 42 20 74 65 73 74 00` |
| 3 | version | `1.0` | `31 2e 30 00` |

근거: `src/ce/ce_aa_usb_client.c:202-216`의 매크로/리터럴, `:224-229`의 `for (index = 0; index < 4; ++index)` 전송. 호스트 진단 경로는 `src/i30_receiver/transport.py:54-66`에서 같은 4개 필드를 UTF-8 + `\0`으로 만들지만 description만 `i30 PC projection diagnostics`이다.

제어 전송은 `src/ce/ce_aa_usb_client.c:191-199`에서 `bmRequestType = 0xc0`(51 IN) 또는 `0x40`(52/53 OUT), `value = 0`, `index = 문자열 인덱스`, `wLength = payload length`로 구성된다. `51` 응답은 `le16()`으로 해석해 `1` 또는 `2`만 허용한다(`:221-223`). START는 `control(link, device, 53, 0, 0, 0)`이다(`:233`).

## 3. 항목별 비교

| 항목 | 분류 | GD13MY 근거 / 실제 값 | 외부·규격 근거 / 실제 값 | 차이 원인과 판정 근거 |
|---|---|---|---|---|
| Manufacturer (기본값) | `COMPATIBLE` | CE `src/ce/ce_aa_usb_client.c:202-203,215` = `i30 Research`. Host `src/i30_receiver/transport.py:56` 동일. | 공식 AOA는 index 0의 임의의 NUL 종료 UTF-8 문자열만 규정. `aasdk src/USB/AccessoryModeQueryFactory.cpp:45-47` = `Android`; `LIVI native/crates/livi-aa/src/usb.rs:36-38` = `Android`; `aa-proxy-rs src/usb_stream.rs:100` = `Android`. `AARE v1.6.0 app/src/main/res/xml/accessory_filter.xml:5-6`와 `app/src/main/java/net/prototux/aare/transport/UsbAccessoryTransport.kt:43-55`는 manufacturer를 보지 않고 model만 필터. | AOA 프로토콜 위반이 아니다. GD의 진단용 식별자이며 AARE 앱 선택에는 영향이 없다. Google AA의 기본 앱 키에 manufacturer가 포함된다는 점은 기존 GD 문서의 추론이지 공식 AOA 요구사항이 아니다. |
| Manufacturer (AARE 후보) | `AARE_SPECIFIC` | `tools/build_ce_usb.py:373-374`의 `--aoa-manufacturer` 후보 `i30 GD13MY AARE`; 기존 기록 `docs/android-auto/aare/AARE_AUTO_CONNECT_STATUS.md:80,91`. | AARE 필터는 model만 검사(`AARE v1.6.0 UsbAccessoryTransport.kt:48-54`). | AARE 자동 연결을 위한 앱 선택 실험 값이다. AOA wire 형식은 동일하고 프로토콜 동작을 바꾸지 않는다. 실제 폰에서 기본 앱 선택이 어떻게 바뀌었는지는 기존 기록도 `UNKNOWN`이므로 runtime 결론을 내지 않는다. |
| Model | `SAME` | CE `ce_aa_usb_client.c:205-206,215` = `Android Auto`; Host `transport.py:57` 동일. | `aasdk AccessoryModeQueryFactory.cpp:49-51` = `Android Auto`; `LIVI usb.rs:38` = `Android Auto`; `aa-proxy-rs usb_stream.rs:100` = `Android Auto`; `AARE v1.6.0 accessory_filter.xml:5`, `UsbAccessoryTransport.kt:45`도 `Android Auto` 허용. | 기본값이 공개 구현 및 AARE 필터와 정확히 같다. |
| Model (OAP 후보) | `AARE_SPECIFIC` | `tools/build_ce_usb.py:368-370`의 `--aoa-model` 후보 `Android Open Automotive Protocol`; 기존 기록 `AARE_AUTO_CONNECT_STATUS.md:33,54,92`. | `AARE v1.6.0 accessory_filter.xml:6`, `UsbAccessoryTransport.kt:45` = `Android Open Automotive Protocol`도 허용. `aasdk`/`LIVI`는 `Android Auto`만 사용. | AARE가 명시적으로 허용하는 앱 선택 대안이다. AOA 규격 차이가 아니라 AARE 정책 차이. 기존 실폰 시도는 TLS 전 실패로 기록되어 있으나 앱 선택 원인은 확정되지 않았다. |
| Description | `COMPATIBLE` | CE `ce_aa_usb_client.c:215-216` = `i30 GD13MY USB test` (20 B). Host `transport.py:58` = `i30 PC projection diagnostics`. | 공식 AOA index 2는 임의 문자열. `aasdk AccessoryModeQueryFactory.cpp:40-43` = `Android Auto`; `LIVI usb.rs:39` = `LIVI Wired Android Auto host`; `aa-proxy-rs usb_stream.rs:100` = `Android Auto`. AARE는 이 필드를 보지 않는다(`AARE v1.6.0 UsbAccessoryTransport.kt:52-54`). | 제품/진단 브랜딩 차이일 뿐 AOA 의미가 다르지 않다. |
| Version | `COMPATIBLE` | CE `ce_aa_usb_client.c:208-209,216` = `1.0`; Host `transport.py:59` = `1.0`. `tools/build_ce_usb.py:371-372`에 `2.0` 후보. | 공식 AOA index 3. `aasdk AccessoryModeQueryFactory.cpp:62-64` = `2.0.1`; `LIVI usb.rs:40` = `2.0.1`; `aa-proxy-rs usb_stream.rs:100` = `1.0`. AARE는 version을 무시(`AARE v1.6.0 UsbAccessoryTransport.kt:52-54`). | GD는 `aa-proxy-rs` 기본값과 같다. `2.0` 후보는 안드로이드 앱 매칭 키를 바꾸는 실험이며, 기존 로그의 TLS 전 실패가 AOA 비준수 증거는 아니다. |
| URI | `COMPATIBLE` | 전송하지 않음. CE 루프가 `index < 4` (`ce_aa_usb_client.c:224`), Host도 4개만 yield (`transport.py:61-66`). | 공식 AOA index 4는 선택적 문자열. `aasdk AccessoryModeQueryChain.cpp:138-150`, `AccessoryModeQueryFactory.cpp:57-60` = `https://f1xstudio.com`; `LIVI usb.rs:41` = `https://github.com/f-io/LIVI`; `aa-proxy-rs usb_stream.rs:100` = 빈 문자열. AARE는 무시. | 공식 규격상 생략 가능하고 대상 AARE도 요구하지 않는다. 특정 앱이 URI를 요구하는지는 정적으로 판정 불가 → 별도 `UNKNOWN`. |
| Serial | `COMPATIBLE` | 전송하지 않음(같은 4개 루프/iterator). | 공식 AOA index 5. `aasdk AccessoryModeQueryChain.cpp:153-165`, `AccessoryModeQueryFactory.cpp:53-55` = `HU-AAAAAA001`; `LIVI usb.rs:42` = `LIVI-0001`; `aa-proxy-rs usb_stream.rs:100` = 빈 문자열. AARE는 무시. | 생략은 규격 허용. 앱 매칭 키가 manufacturer/model/version이라는 기존 GD 기록과 부합. 앱별 추가 요구는 `UNKNOWN`. |
| GET_PROTOCOL | `COMPATIBLE` | CE `ce_aa_usb_client.c:191-198,221-223`: request `51`, `bmRequestType=0xc0`, `value=0`, `index=0`, 2-byte IN, LE, `1`/`2`만 허용. Host `transport.py:99-101` 동일. | 공식 AOA: 16-bit LE protocol version. `aasdk src/USB/AccessoryModeProtocolVersionQuery.cpp:31-33,56-64` 동일한 2-byte 요청과 `1`/`2` whitelist. `LIVI usb.rs:243-261`는 `version >= 1` 허용. `aa-proxy-rs src/usb_functionfs.rs:805-808`는 `02 00` 응답. | 현재 정의된 AOAv1/v2 값과 정확히 일치. 미래 프로토콜 >2를 거부하는 엄격함은 `aasdk`와 같은 정책이고, 현재 규격상 문제 아님. |
| SEND_STRING 인덱스/순서 | `COMPATIBLE` | CE `ce_aa_usb_client.c:224-229`: `0→1→2→3`, 각 문자열에 명시적 `00` 포함. Host `transport.py:103-104`도 같은 순서. | 공식 AOA: `0=manufacturer,1=model,2=description,3=version,4=URI,5=serial`. `aasdk AccessoryModeQueryChain.cpp:78-180`: `0→1→2→3→4→5→START`; `LIVI usb.rs:263-270`도 `AOAP_STRINGS` 순서. | 앞 4개 인덱스와 순서는 완전히 동일하다. 나머지 2개 생략은 허용된 구현 차이. |
| START | `SAME` | CE `ce_aa_usb_client.c:233`: request `53`, `value=0`, `index=0`, 데이터 없음. Host `transport.py:105-108`: `control_out(...,53,0,b"")`; 재열거로 IN 응답이 끊기는 경우 허용. | 공식 AOA: request `53`, `USB_DIR_OUT|USB_TYPE_VENDOR`, value/index 0, no data. `LIVI usb.rs:270-272` = `REQ_START,0,&[]`; `aa-proxy-rs usb_functionfs.rs:840-844`도 request 53 처리. | Wire 동작이 같다. CE의 `signal_status(I30_AA_SWITCH)` (`ce_aa_usb_client.c:231-232`)는 메뉴 이벤트이며 AOA 필드가 아니다. |
| 모드 전이/재열거 | `COMPATIBLE` | CE `USBDeviceAttach` `ce_aa_usb_client.c:456-464`: `04e8:6860` + mass-storage 아님 → 문자열/START; 이후 `18d1:2d00/2d01` interface 0 → `negotiate()`. Host `transport.py:87-125`: 51→52×4→53 후 같은 포트를 최대 8초 polling. | 공식 AOA: START 후 device 재열거, 새 VID/PID 확인, bulk 통신. `LIVI usb.rs:200-216`은 hotplug arrival 대기; `aa-proxy-rs usb_stream.rs:141-155`는 1초 대기 후 accessory 검색; AARE는 AOA를 시작하지 않고 `USB_ACCESSORY_ATTACHED`를 기다림(`AARE v1.6.0 AndroidManifest.xml:125-129`). | 상태 머신은 동일. CE는 OEM attach callback, host는 포트 polling이라는 플랫폼 차이. AARE 이벤트 정책도 GD switch로 충족된다. |
| VID/PID | `POTENTIAL_ISSUE` | CE `src/ce/ce_aa_usb.h:22-26` = Samsung `04e8:6860`, Google `18d1`, AOA `2d00/2d01`; registry `ce_aa_usb_session.c:28-33` = decimal `6353_11520`, `6353_11521`, `1256_26720`. Host `transport.py:6-7,37` = `2d00,2d01,2d04,2d05`. | 공식 AOA1 = `18d1:2d00/2d01`; AOAv2는 `2d02`~`2d05` 추가. `LIVI usb.rs:23-24` 6개 모두; `pi-auto crates/transport-usb/src/lib.rs:13-18` = `2d00,2d01,2d04,2d05`; `aa-proxy-rs src/usb_functionfs.rs:70-77` = gadget `18d1:2d00`, MTP `18d1:4ee1`. | 대상 세션은 `2d01`이므로 현재 경로는 동작하지만, CE는 `2d04/2d05`, host는 `2d02/2d03`를 받지 못해 전 AOA2 범위를 커버하지 못한다. CE가 Samsung MTP만 트리거하는 것도 비-Samsung 폰에서 동작 여부를 정적으로 확정할 수 없는 제약이다. |
| USB interface / bulk endpoint 선택 | `POTENTIAL_ISSUE` | CE `ce_aa_usb_client.c:351-368`: interface descriptor length 9/type 4/number 0/alt 0/endpoint 2/class `0xff`, 각 endpoint length 7/type 5/bulk/nonzero number/nonzero max packet, `0x80` 비트로 IN/OUT 결정. Host `usb_pc.py:116-164`는 `(0,0)` class `0xff` bulk 1쌍. Windows ADB interface 회피 분기는 `usb_winusb.py:17,137-153`. | 공식 AOA: `2d00`은 interface 0, `2d01`은 첫 interface의 bulk IN/OUT. `aasdk src/USB/AOAPDevice.cpp:27-40,58-73`: endpoint[0] 방향으로 IN/OUT 결정, `<2` endpoints 거부, interface claim. `pi-auto crates/transport-usb/src/linux.rs:132-166`: 모든 interface/descriptor를 훑어 bulk pair를 가진 첫 interface 선택. `aa-proxy-rs usb_stream.rs:165-189`: interface 0 claim 후 descriptor에서 endpoint 검색. | 대상 `2d00/2d01`에서는 CE 하드코딩이 일치한다. 그러나 "정확히 2개 endpoint, interface 0"은 공식/공개 검색 규칙보다 좁고, host 전용 WinUSB 우회는 ADB interface 혼동이 실제로 있었음을 보여준다. CE OEM function table 레이아웃이 모든 개체의 stock `usbd.dll`과 일치하는지는 정적으로 `UNKNOWN`. |

## 4. AARE 도입 전후 (git 증거)

| 커밋 | 날짜 | AOA wire 관련 변화 |
|---|---|---|
| `c3fe3970540f1d2e4e56a02f268d719819f2ff1a` | 2026-11-23 | 이미 `i30 Research` / `Android Auto` / `i30 GD13MY USB test` / `1.0`, request `51/52/53`, whitelist `{1,2}`, `04e8:6860`→`18d1:2d00/2d01` 포함. 즉 AOA 메커니즘은 AARE 도입 전부터 존재. |
| `1fe3de2d4eebf7cf8c9c0b626e99b7564123e258` | 2026-11-26 | 최초 AARE 구현 커밋. `I30_AA_AARE_MODE`, 인증 결과/상태 신호, AARE 자격증명 파일 이름 추가. identity 문자열·요청 번호·VID/PID 변경 없음. |
| `876f3c6ac46357536e626c20c5c2ad6895264f4d` | 이후 | host 진단 경로에 ADB interface 감지 시 WinUSB 직접 바인딩 추가. CE wire는 그대로. |
| `b912009113ee52dd7023c10c0195712fe5ecf621` | 2026-11-27 부근 | AARE guest 인계 시 임시 USB 드라이버 해제 등 세션 소유권 변경. AOA wire 변경 없음. |
| `633f72787e66fa47773953574b4ad887d848be41` | 2026-11-29 | model/version build-time 옵션 추가. 기본값은 기존과 동일. |
| `6ad5e09295e72c0b04e44eb96afe065f7afd7f8d` | 2026-11-29 | manufacturer build-time 옵션 추가. 기본값은 기존과 동일. |

재현 명령:

```powershell
git -C F:\i30-aoa-aap-research blame -L 202,235 -- src/ce/ce_aa_usb_client.c
git -C F:\i30-aoa-aap-research log --format='%H %ad %s' --date=short -- src/ce/ce_aa_usb_client.c
git -C F:\i30-aoa-aap-research show 1fe3de2d4eebf7cf8c9c0b626e99b7564123e258 --stat
```

## 5. 정적으로 확정되지 않은 사항

- 안드로이드가 각 identity 후보(`i30 GD13MY AARE`, OAP model, version `2.0`)로 어떤 앱을 기본 선택하는지: `UNKNOWN`. 기존 문서의 관측 결과는 재인용할 뿐 이번 실행 근거가 아니다.
- URI/serial이 특정 설치 앱에 필수인지: `UNKNOWN`.
- Stock `usbd.dll`의 OEM `UsbFunctions` 구조체 레이아웃이 다른 개체에서도 동일한지: `UNKNOWN`.
- LIVI의 `open_pipe()` 내부와 AARE HEAD 스냅샷의 앱 XML은 고정 스냅샷에 없어 해당 경로의 세부 구현은 `UNKNOWN`. AARE v1.6.0 XML은 별도 detached checkout에서 확인했다.

## 6. 결론

AOA control wire 자체(요청 번호, 방향, 문자열 인덱스 순서, 종료 NUL, 프로토콜 whitelist, START, 재열거)는 공식 문서와 공개 헤드유닛에 부합한다. 차이는 크게 두 부류다.

1. 앱 선택/진단을 위한 identity 값 차이 — 대부분 `COMPATIBLE`, AARE 후보만 `AARE_SPECIFIC`.
2. AOA2 전체 VID/PID와 interface/endpoint 탐색 범위가 공식 권고보다 좁은 부분 — `POTENTIAL_ISSUE`.

이 문서는 AOA에 대해서만 공식 규격을 1차 근거로 사용했다. AAP 관련 결론은 이어지는 문서에서 공개 구현 추론으로 명시한다.
