# 03 · AAP Service Discovery 비교 — GD13MY vs 공개 헤드유닛/폰 구현

기준 SHA: `47d16aed15aeda9d0f1596b2952c0bc5bda9e721`. 작성 시점: 2026-11-30. 정적 소스 분석만 수행했고 이 조사에서 폰·에뮬레이터·빌드를 실행하지 않았다.

AAP의 완전한 공식 규격은 공개되어 있지 않다. 여기서 사용하는 protobuf 필드 번호와 의미는 고정된 공개 구현의 `.proto`/인코더·디코더에서 확인한 값이며, 전화기가 필드를 어떻게 렌더링하는지는 `UNKNOWN`이다. 세부 영상/입력/오디오 배경은 기존 `research/upstream-headunit-comparison/05_VIDEO_DISPLAY_COMPARISON.md`, `06_INPUT_COMPARISON.md`, `07_AUDIO_VEHICLE_COMPARISON.md`를 재사용했다.

## 1. 외부 소스 약어

`AA = C:\Users\Admin\AppData\Local\Temp\opencode\aa-research\src`

| 약어 | URL | 고정 SHA |
|---|---|---|
| `aasdk` | https://github.com/OpenCarDev/aasdk | `9bf6adf933665dee26532201719fac14a047ccf1` |
| `OpenAuto` | https://github.com/f1xpl/openauto | `aa90412bf93b5a5078495ea85ac9270c6297d369` |
| `OpenHU` | https://github.com/average-web-dev/openhu | `49c5092a8a4850814866647210faf14d54a54320` |
| `open-headunit` | https://github.com/andreknieriem/open-headunit | `7152adf13a1e5a55799da12f841c8016d1f5cfe0` |
| `LIVI` | https://github.com/f-io/LIVI | `83f80d558cc83fb11cbbf21f68ae89f981830d0c` |
| `pi-auto` | https://github.com/blakereuben/pi-auto-headunit | `706a4faad7b42f1806ffbd959b9248d7c21e0c7d` |
| `AARE HEAD` | https://github.com/prototux/AARE | `04030d190b28b90d130eeb1f62296289e3654ca1` |
| `AARE v1.6.0` | https://github.com/prototux/AARE | `5d726fcdb4df43ba06dc56e52979a0082579a7f0` |
| `BetterAuto` | https://github.com/simoneluconi/BetterAuto | `7a55ee5db1548c7b71377eb99fd00c61317ee27c` |

## 2. GD13MY 메시지 순서와 실제 바이트

`src/ce/ce_aa_tls.c`의 고정 순서는 다음과 같다.

1. `AUTH_COMPLETE`: `{0,3,0,4,0,4,8,0}` — channel 0, flags `3`, MID `4`, `AuthResponse.status=0` (`:987,995-997`).
2. 암호화된 `SERVICE_DISCOVERY_REQUEST` 수신: channel 0, 복호화 후 flags `0`, MID `{0,5}`만 확인 (`:998-1000`). 암호화 헤더는 `secure_read_fragment()`에서 `(header[1] & 0xf8) == 8` 요구 (`:818-823`).
3. 암호화된 `ServiceDiscoveryResponse` 전송: `secure_write()`가 flags `11`=`FIRST|LAST|ENCRYPTED`로 전송 (`:779-802,1030,1043`).
4. 투사 surface가 있으면 video/input 채널 광고 후 투사 시작 (`:1002-1038`), 없으면 identity만 보내고 `{0,15,8,1}`=`BYEBYE_REQUEST`, reason `1` 전송 후 한 번 읽고 종료 (`:1041-1048`).

고정 identity 응답 body (`ce_aa_tls.c:989-991`):

```text
00 06
  72 03 69 33 30                         # field 14 display_name = "i30"
  8a 01 19                               # field 17 headunit_info, length 25
    2a 07 48 79 75 6e 64 61 69           # nested field 5 head_unit_make = "Hyundai"
    32 06 47 44 31 33 4d 59               # nested field 6 head_unit_model = "GD13MY"
    42 06 30 30 2e 30 36 31               # nested field 8 head_unit_software_version = "00.061"
```

video service (`ce_aa_tls.c:1005-1006`):

```text
0a 0f                                    # field 1 channels, len 15
  08 03                                  # service id 3 = VIDEO
  1a 0b                                  # field 3 media_sink_service, len 11
    22 07                                # field 4 video_configs, len 7
      08 01                              # field 1 codec_resolution = 1 (800x480)
      10 02                              # field 2 frame_rate = 2 (30 fps)
      28 a0 01                           # field 5 density = 160
```

input service (`ce_aa_tls.c:1007-1008`, `i30_projection_has_input()`가 참일 때만):

```text
0a 0c                                    # field 1 channels, len 12
  08 01                                  # service id 1 = INPUT_SOURCE
  22 08                                  # field 4 input_source_service, len 8
    12 06                                # field 2 touchscreen, len 6
      08 a0 06                           # field 1 width = 800
      10 e0 03                           # field 2 height = 480
```

`keycodes_supported` field 1은 없다. 호스트 참고 경로는 `src/i30_receiver/protocol.py:194-226`에서 typed schema로 channel 3/4/1/5/9를 만들고 keycodes+touch를 함께 광고한다.

## 3. 항목별 비교

| 항목 | 분류 | GD13MY 근거 / 값 | 외부 근거 / 값 | 차이 원인과 판정 근거 |
|---|---|---|---|---|
| `AUTH_COMPLETE` 선행 | `SAME` | `ce_aa_tls.c:987,995-997` = MID 4, status 0. Host `protocol.py:189`도 `AuthResponse(status=0)`. | `OpenAuto src/autoapp/Service/AndroidAutoEntity.cpp:137-142` = `Status::OK`; `aasdk src/Channel/Control/ControlServiceChannel.cpp:68-74` = PLAIN `MESSAGE_AUTH_COMPLETE`; `AARE HEAD aap/.../AapSession.kt:586-599`도 status 0 요구. | 코드와 평문 control 채널 단계가 같다. |
| Discovery request 봉투 | `COMPATIBLE` | `ce_aa_tls.c:998-1000` 복호화 후 channel 0, flags 0, MID `SERVICE_DISCOVERY_REQUEST` 요구; `:818-823` 암호화 헤더 검사. | `AARE HEAD AapSession.kt:600-609` encrypted request 전송; `BetterAuto app/src/main/java/com/simoneluconi/betterauto/aap/AapSession.kt:174-183`도 encrypted 전송; `aasdk ControlServiceChannel.cpp:77-87` encrypted response, `:253-261` request 파싱. | TLS 후 암호화 control이라는 기대가 일치한다. |
| Request body 파싱 | `POTENTIAL_ISSUE` | `ce_aa_tls.c:998-1001`는 MID 두 바이트만 보고 body를 완전히 무시한다. 필드 크기/UTF-8/icon/phone_info 검증 없음. | `pi-auto crates/protocol-aap/src/service_discovery.rs:139-195`는 field 1~6(icon 1~3, label 4, device name 5, phone info 6)을 검증·요약; `AARE HEAD AapSession.kt:600-608`는 5/4/1~3/6 설정; `OpenAuto AndroidAutoEntity.cpp:153-156`은 device name/brand 사용; `open-headunit app/.../ServiceDiscoveryResponse.kt:224-228`는 label/device name 참조. | Wire 호환은 되지만 CE는 전화기 식별·기능 정보를 쓸 수 없다. 전화기가 이 정보를 필수로 요구하는지는 `UNKNOWN`. |
| TLS 후 보호 정책 | `COMPATIBLE` | CE는 discovery response도 `secure_write()`로 암호화(`ce_aa_tls.c:1030,1043`); host는 TLS 후 평문을 거부(`protocol.py:143-147`). | `aasdk ControlServiceChannel.cpp:81-85` encrypted response; `AARE v1.6.0 AapSession.kt:382-387` TLS 후 모든 평문 drop. | CE/host와 주류 공개 구현이 일치. |
| 레거시 평문 SDR 예외 | `AARE_SPECIFIC` | CE는 TLS 후 평문 discovery를 받지 않음(`ce_aa_tls.c:998-1000`); host도 `ProtocolError`(`protocol.py:146-147`). | `AARE HEAD AapSession.kt:382-390,883-889`만 DISCOVERY 상태의 channel 0/control-bit clear 평문 SDR을 예외 수용; `AARE v1.6.0 AapSession.kt:382-387`에서 제거됨. | 설치 APK 기준(v1.6.0)과 GD가 같은 정책. HEAD의 예외는 AARE 쪽 호환 완화이며 GD의 일반 요구사항이 아니다. GD13MY에 필요한지 여부는 `UNKNOWN`. |
| `display_name` | `COMPATIBLE` | `ce_aa_tls.c:989` field 14 wire type 2, `"i30"`. Host `"i30 PC Diagnostics"` (`protocol.py:195`). | `open-headunit ServiceDiscoveryResponse.kt:357`; `OpenHU src/autoapp/Service/AndroidAutoEntity.cpp:236-239` = `"OpenHU..."`; `LIVI native/crates/livi-aa-stack/src/discovery.rs:510` = `"LIVI"`; `AARE HEAD AapSession.kt:834-839` 로그. | 필드 번호·wire type은 맞고 값만 제품별. 짧은 값이 UI에 어떻게 보이는지는 `UNKNOWN`. |
| `headunit_info` field 17 | `POTENTIAL_ISSUE` | `ce_aa_tls.c:989-991` field 17 len 25, 내부 field 5 `"Hyundai"`, 6 `"GD13MY"`, 8 `"00.061"`. 내부 1~4, 7 없음. | `pi-auto crates/protocol-aap/src/service_discovery_response.rs:405-423` 정의 field 1~8; `open-headunit ServiceDiscoveryResponse.kt:359-373` make/model/year/vehicleId/build/version 설정; `OpenHU AndroidAutoEntity.cpp:250-259` 8개 모두 설정; `LIVI discovery.rs:445-471` car_info 추가. | CE가 쓰는 번호는 맞지만 공개 HU가 채우는 차종·연식·vehicle id·build가 비어 있다. 전화기 저장/표시 동작은 캡처 없이 `UNKNOWN`. |
| video service 존재 필드 | `COMPATIBLE` | `ce_aa_tls.c:1005-1006`: service 3, media sink field 3, video configs field 4, resolution 1, fps 2, density 160. | `AA\prototux__AARE@v1.6.0\...\VideoConfiguration.proto:10-22` field 1/2/5 정의; `pi-auto service_discovery_response.rs:519-533` 동일 필드 기록; `open-headunit ServiceDiscoveryResponse.kt:127-136`, `LIVI discovery.rs:236-264` 동일 필드 사용. | proto2 필드 번호와 varint이 정확히 맞다. |
| video 선택 필드 누락 | `POTENTIAL_ISSUE` | 같은 CE 바이트에 `video_codec_type` field 10, margins 3/4, `pixel_aspect_ratio_e4` field 8, `ui_config` field 11 없음. | `pi-auto service_discovery_response.rs:535-544` field 8/10/11 기록; `open-headunit ServiceDiscoveryResponse.kt:127-136` margins/PAR/UiConfig/codec 설정; `LIVI discovery.rs:236-264` 동일; `AARE v1.6.0 VideoConfiguration.proto:13-21` optional 정의. | proto2에서 생략은 합법이지만 공개 HU는 H.264와 지오메트리를 명시한다. CE 디코더가 H.264 전용인 점과 결합해 기본값 의존 가능성이 있으나 전화기 반응은 `UNKNOWN`. |
| 실험적 `ui_config` | `AARE_SPECIFIC` | `ce_aa_tls.c:952-981`은 `I30_UI_CONFIG_DISCOVERY`일 때만 tag `0x5a`(field 11) 삽입; `ce_aa_uiconfig.h:6-8,41-81`은 기본값 0, `CONTENT|STABLE`. 기본 body `12 08 08 00 10 00 18 00 20 00 1a 08 08 00 10 00 18 00 20 00` (20 B), 길이 `15→37`, `11→33`, `7→29`. | `AARE HEAD .../VideoConfiguration.proto:21` field 11; `AARE HEAD .../UiConfig.proto:9-12`, `Insets.proto:5-9`; `pi-auto service_discovery_response.rs:568-579` 같은 중첩 인코딩; `tests/test_aare_uiconfig.py:158-164`가 CE 인코딩과 upstream protobuf 직렬화 비교. | Wire 스키마는 맞지만 안정 이미지에 없는 GD/AARE opt-in 실험. 레이아웃 효과는 `UNKNOWN`. |
| input service / touch | `POTENTIAL_ISSUE` | `ce_aa_tls.c:1007-1009` service 1, touch 800×480, keycodes 없음; `ce_aa_projection.c:102-109`에서 입력 가능할 때만 포함, `:348-355`에서 미바인딩 키 거부. Host는 keycodes+touch 포함(`protocol.py:118-119,201-206`). | `pi-auto service_discovery_response.rs:620-642` field 1 packed keycodes + field 2 touchscreen + field 3 type; `open-headunit ServiceDiscoveryResponse.kt:183-203` keycodes/touch/touchpad; `LIVI discovery.rs:74-127,374-387` 52 keycodes + touch. | service/touch 스키마는 맞지만 keycode 미광고는 실제 기능 차이. 실폰 실패가 관측된 것은 아니므로 `POTENTIAL_ISSUE`. |
| 광고 서비스 폭 | `POTENTIAL_ISSUE` | CE는 video 3과 조건부 input 1만 광고(`ce_aa_tls.c:1005-1029`). media/guidance/system audio, mic, sensor, Bluetooth, nav, media-playback, phone status, Wi-Fi 없음. Host는 3/4/1/5/9 가능(`protocol.py:116-123`). | `LIVI discovery.rs:503-515` 기본 `[3,4,5,6,9,1,8,10,12,13,14]`; `open-headunit ServiceDiscoveryResponse.kt:45-335`, `pi-auto service_discovery_response.rs:435-510` 유사한 광범위 카탈로그. | CE의 최소 카탈로그는 `c3fe397`(2026-11-23)부터 있던 GD 고정 프로파일이지 AARE 도입 결과가 아니다. 공개 HU와 폭이 크게 다르므로 잠재 이슈로 분류하되, 수용 여부는 `UNKNOWN`. |
| surface 없을 때 종료 | `POTENTIAL_ISSUE` | `ce_aa_tls.c:1041-1048`: identity만 보내고 `{0,15,8,1}` BYEBYE_REQUEST reason 1 전송, 응답 검증 없이 한 번 읽고 리턴. | `open-headunit ServiceDiscoveryResponse.kt:207-252`는 오디오/서비스 채널을 유지; `AARE HEAD AapSession.kt:511-523` BYEBYE_REQUEST 파싱·처리; host `protocol.py:243-247` BYEBYE_RESPONSE 생성. | 정적 차이는 명확하다. GD13MY가 짧은 세션을 의도했는지, 전화기가 재연결을 시도하는지는 `UNKNOWN`. |
| host 참고 빌더 | `COMPATIBLE` | `src/i30_receiver/schema.py:15-23`이 고정 `aasdk.pb` 로드(`.gitignore:29`로 미커밋); `protocol.py:194-226` typed `ServiceDiscoveryResponse`, `:262-266` request 파싱. 이 트리에는 `DescriptorBuilder` 클래스가 없고 빌더는 `ProtocolSession.discovery()`. | `pi-auto service_discovery_response.rs:354-383` top-level field 1/16/17 생성; `aasdk ControlServiceChannel.cpp:77-87,253-261` 생성 protobuf 사용. | host는 배포 CE가 아니라 회귀/reference 자산이며, 겹치는 필드에서 공개 구현과 일치. |
| 비공개 규격·런타임 의미 | `UNKNOWN` | CE는 수동 바이트 인코딩, host descriptor는 체크아웃에 없는 고정 바이너리. 캡처/실행 없음. | 공개 소스는 proto2 스키마와 구현만 제공, 공식 폐쇄 명세 없음. | 전화기가 특정 필드를 요구·렌더링한다는 결론은 모두 `UNKNOWN`. |

## 4. AARE 도입 여부

| 변화 | 커밋 | 판정 |
|---|---|---|
| 고정 identity, video service, surface 없는 경우 BYEBYE | `c3fe3970540f1d2e4e56a02f268d719819f2ff1a` (2026-11-23) | AARE 이전부터 존재. |
| input service 800×480 추가 | `8afc73f21c3b1b3088acb6928afd4dcdce8e119d` (2026-11-25) | AARE 이전/초기 단계, AARE 전용 아님. |
| 평문 SDR 예외 | `AARE HEAD`에만 존재, `AARE v1.6.0`에서 제거 | `AARE_SPECIFIC` (외부 폰 구현 차이). |
| `ui_config` 실험 path | `0f6c5a09c99393f23af8b1538578bdad2397227c` 이후 opt-in | `AARE_SPECIFIC` 빌드 옵션, 안정 이미지 기본 비활성. |

## 5. 결론

- 암호화 control 봉투, `AUTH_COMPLETE`, MID, protobuf 필드 번호 자체는 공개 구현과 일치한다.
- GD13MY는 고정된 최소 discovery 프로파일(800×480@30fps, density 160, video id 3, 조건부 input id 1)을 사용한다. 필드 인코딩은 맞지만 공개 HU가 채우는 headunit_info 하위 필드, video codec/PAR/UiConfig, keycodes, 다중 오디오·센서 서비스가 빠져 있어 `POTENTIAL_ISSUE`로 분류한다.
- AARE 관련 차이는 두 가지다: AARE HEAD의 평문 SDR 예외(설치 APK v1.6.0에는 없음)와 opt-in UiConfig 실험. 나머지 최소 프로파일은 AARE 도입 이전부터 있던 GD 고정값이다.
- 전화기 수용·렌더링·재연결 동작은 정적 분석으로 판정하지 않는다. 완전한 공식 AAP 명세가 없으므로 모든 호환 판정은 공개 구현 기반 추론이다.
