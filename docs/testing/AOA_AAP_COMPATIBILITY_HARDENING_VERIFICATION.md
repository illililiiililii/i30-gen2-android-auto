# GD13MY AOA/AAP 호환성 하드닝 1차 패치 검증 기록

작성일: 2026-11-30. 이 문서는 `AOA_AAP_COMPATIBILITY_HARDENING_STATUS.md`의 근거를 구성한다. 여기서 말하는 검증은 정적 조사, Python 단위 시험, ARM/API 에뮬레이션, 가상폰 에뮬레이션이다. 실폰 또는 실 헤드유닛 측정은 포함하지 않는다.

## 1. 기준, 커밋, 환경

| 항목 | 값 |
|---|---|
| 조사 기준 / 작업 기준 SHA | `47d16aed15aeda9d0f1596b2952c0bc5bda9e721` |
| 조사 커밋 | `ef14efdd9eeb61162c9c6bfdad13772f3a3fd218` |
| USB 커밋 | `fa80c95fef469947bad2f6d0dc670fa3f71cba10` |
| 버전 협상 커밋 / 최종 코드 커밋 | `785053405ec5329e999744c647a8857af30c9dcc` |
| 브랜치 | `feature/aoa-aap-compatibility-hardening` |
| worktree | `F:\i30-aoa-aap-hardening` |
| Python | `C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe` |
| ARM compiler | `C:\Users\Admin\AppData\Local\i30-phase5-tools\arm-gnu-14.2\bin\arm-none-eabi-gcc.exe` |
| protoc | `C:\Users\Admin\AppData\Local\i30-phase2-tools\protoc\bin\protoc.exe` |
| OpenSSL | `C:\Program Files\Git\usr\bin\openssl.exe` |
| pinned schema | `F:\i30-gen2-android-auto\research\sources\opencardev__aasdk\protobuf` |

조사 자료는 다음 네 문서를 고정 SHA 스냅샷으로 재확인했다.

- `F:\i30-aoa-aap-research\docs\research\aoa-aap-compatibility\01_AOA_COMPARISON.md`
- `02_AAP_VERSION_COMPARISON.md`
- `03_SERVICE_DISCOVERY_COMPARISON.md`
- `04_COMPATIBILITY_SUMMARY.md`

Android 공식 AOA 1.0/2.0 문서와 공개 headunit 저장소의 fixed-SHA 스냅샷을 근거로 사용했다. 완전한 공식 AAP 규격은 공개되어 있지 않으므로 AAP 결론은 공개 구현 기반 추론이다.

`git diff --check`는 코드 커밋 두 개와 문서 커밋 전 작업 트리에서 경고·오류 없이 통과했다. base branch로의 merge는 없었다.

## 2. 코드 변경 대조

| 커밋 | 파일 | 변경 요지 |
|---|---|---|
| `fa80c95` | `src/ce/ce_aa_usb.h`, `ce_aa_usb_session.c`, `ce_aa_usb_client.c` | 데이터 PID 4종, decimal registry key, descriptor 기반 interface/endpoint 선택, ADB 제외 |
| `fa80c95` | `src/i30_receiver/transport.py`, `usb_pc.py`, `tools/gd13my_usb_pc.py`, `tools/probe_gd13my_phone.py` | host PID 집합 유지, audio-only 제외 주석, descriptor 검색, WinUSB 직접 경로의 endpoint 선택 |
| `7850534` | `src/ce/aa_wire.c`, `aa_wire.h`, `ce_aa_usb_client.c` | header/body 정확 읽기, bounded option 검사, minor `6`/`7`, TLS 읽기 크기 복원 |
| `7850534` | `src/i30_receiver/protocol.py` | payload 6~70Byte, bounded option, 단일 frame 제약 |
| 각 커밋 | `tools/emulate_ce_usb.py`, `tests/test_gd13my_projection.py`, `tests/test_phase2.py` | 커밋별 대응 fixture와 단위 시험 |

변경하지 않은 항목: AOA identity 문자열, AOA control request `51/52/53`, TLS/certificate/pin/자격증명 선택, AARE status 신호, Service Discovery 메시지, build option, 펌웨어·부팅 관련 산출물.

## 3. USB 범위 변경과 근거

| 항목 | 기존 | 변경 후 | 근거 |
|---|---|---|---|
| CE 재열거 PID | `0x2d00`, `0x2d01` | `0x2d00`, `0x2d01`, `0x2d04`, `0x2d05` | Android AOAv2 공식 문서의 accessory data PID |
| 오디오 전용 PID | CE 미허용, host도 이미 미허용 (`0x2d02/0x2d03` 비포함) | CE는 계속 거부, host 집합 변경 없음; 양쪽 모두 AAP 데이터 용도 미허용 | AOAv2 문서상 audio-only interface |
| CE interface | number 0, alt 0, endpoint 정확히 2, class `0xff` | active config 소속 검증 후 alt-0 vendor class, subclass != ADB `0x42`, Bulk IN/OUT 정확히 한 쌍, 가장 낮은 interface number | 공식/공개 구현의 descriptor 탐색, 기존 ADB 혼동 증거 |
| host interface | `(0,0)` 하드코딩 | alt-0 vendor non-ADB 중 Bulk IN/OUT 한 쌍, 가장 낮은 number; WinUSB 직접 경로도 선택 endpoint 사용 | 동일 |
| 상한 | CE 32 interface 하드코딩 일부 | interface 32, endpoint 16 | 악의적/비정상 descriptor에 대한 bounded parsing |
| registry | decimal `11520/11521` + Samsung + `ClientDrivers` | `11520/11521/11524/11525` + Samsung + `Drivers\USB\ClientDrivers\I30_AA_DRIVER_ID` | 네 개의 데이터 PID와 기존 client driver 등록 |

Samsung `04e8:6860` MTP 시작 조건은 유지했다. 비-Samsung 폰의 시작 조건은 이번 patch에서 결정하지 않았다.

## 4. Version Response 변경과 근거

- Request: `00 03 00 06 00 01 00 01 00 06`는 그대로다.
- 기존 실폰 응답 재인용: `00 03 00 08 00 02 00 01 00 07 00 00` (`1.7`, status `0`).
- CE: 4Byte header를 먼저 정확히 읽고 payload `8..72Byte` body를 정확히 읽는다. major `1`, minor `6`/`7`, status `0`만 성공. options는 `body[8:]` 최대 64Byte.
- host: payload `6..70Byte`, 동일한 major/minor/status 검사, `Stage.VERSION`에서 `BULK` flag가 없는 분할 frame 거부.
- option 스키마: field 1 `connection_configuration` → field 1 `ping_configuration`(varint field 1~4), field 2 `wireless_tcp_configuration`(varint field 1~3). 알 수 없는 필드·wire type·잘린 length는 거부.
- option이 있는 응답 뒤의 다음 읽기는 CE에서 512Byte TLS 읽기로 복원된다.
- nonzero status는 그대로 실패로 처리한다. `1.5` 이하와 `1.8` 이상은 근거가 없으므로 의도적으로 미지원으로 남긴다.

## 5. 단위 시험

### 5.1 Focused

명령:

```powershell
$py='C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe'
& $py -m unittest tests.test_gd13my_projection tests.test_phase2 -v
```

결과: **42 tests OK**.

확인 항목:

- USB: `2d04`, `2d05` 데이터 PID 수락; audio-only 거부; host ADB-first fixture에서 ADB pipe `0x83/0x03`가 아닌 accessory interface `0x85/0x05` 선택; extra endpoint 허용; missing/malformed bulk endpoint 거부.
- version: `1.6`/`1.7` 및 option 부착 응답 수락; truncated, overlength(65Byte option), nonzero status, major `2`, minor `8`, 알 수 없는/잘린 option 거부.
- frame boundary: option 부착 메시지 뒤의 `00030001ff`가 다음 frame으로 분리되고, `Stage.VERSION`의 분할 frame은 `single frame` 오류.
- 기존 재연결: `test_usb_unplug_and_reconnect`, `test_phone_port_transfers_a_single_handle_after_complete_version`, `test_encrypted_tap_is_sent_once_and_survives_reconnect` 통과.

### 5.2 Full unit

명령:

```powershell
$py='C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe'
& $py tools/build_phase2.py --protoc 'C:\Users\Admin\AppData\Local\i30-phase2-tools\protoc\bin\protoc.exe' --schemas 'F:\i30-gen2-android-auto\research\sources\opencardev__aasdk\protobuf'
& $py -m unittest discover -s tests
```

결과: zipapp build exit 0, **Ran 120 tests, OK (skipped=11)**. 최초 실행 시 zipapp 부재로 발생했던 `can't open file ... build\i30-receiver.pyz`는 build 후 해소됐고 제품 코드는 이 문제로 변경하지 않았다.

## 6. ARM 빌드와 산출물

명령:

```powershell
$py='C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe'
$cc='C:\Users\Admin\AppData\Local\i30-phase5-tools\arm-gnu-14.2\bin\arm-none-eabi-gcc.exe'
& $py tools/build_ce_usb.py build/aoa-aap-hardening/ce --compiler $cc --bearssl-source 'F:\i30-gen2-android-auto\build\ce-tls-dependency\bearssl-0.6' --h264-source 'F:\i30-gen2-android-auto\build\ce-video-dependency\h264bsd'
```

결과: exit 0. 반복 빌드 시 output 디렉터리가 이미 있으면 `FileExistsError`가 나므로 재빌드 전 `Remove-Item -Recurse -Force build/aoa-aap-hardening/ce`를 사용했다.

| 산출물 | SHA-256 |
|---|---|
| `build/aoa-aap-hardening/ce/i30usb.dll` | `ea6a945045538e62c88e443f50b94bde7e388da6a5a9a91158a11ebc06f18588` |
| `build/aoa-aap-hardening/ce/i30aa.exe` | `add0f9dbcf281a32b6cf68e652b708fbe37964f157adca87e587d98e08836410` |
| `build/aoa-aap-hardening/ce/i30nav.dll` | `9e8a875bcc2b720f18d42b5ab63892f33a5fc5b1ccaa019f39429bfcc788d350` |
| `build/aoa-aap-hardening/gd13my-aoa-aap-hardening.img` | `e49c92ec22080fb452825c256532ae3bce929d57c4c87f1b239edfa42402b56c` |

이미지는 순정 114개 파일을 그대로 유지한 compact DiskA 이미지이며 AARE identity, USB auto, boot auto를 활성화했다. 이미지 manifest는 `build/aoa-aap-hardening/image.json`에 있다.

## 7. ARM/API 에뮬레이션

### 7.1 USB 및 version fixture

명령:

```powershell
& $py tools/emulate_ce_usb.py build/aoa-aap-hardening/ce
```

결과: exit 0, assertion 없음. `accepted`는 USB driver가 accessory attach를 받았음을 뜻하며, version 검증 실패 케이스는 `accepted=true`이지만 signal이 `Switch,Failure`다.

| case | 결과 |
|---|---|
| `switch`, `version` | 수락, 기존 신호 유지 |
| `pid-2d04`, `pid-2d05`, `adb-first`, `extra-endpoints`, `version-options` | CE fixture 수락, `Switch,Ready`, accessory pipe `0x81/0x01` (host fixture는 `0x85/0x05`) |
| `audio-only`, `missing-bulk`, `malformed-interface`, `malformed-endpoint`, `unrelated-vendor`, `wrong-interface`, `second-pipe-fails`, `not-armed`, `storage`, `unsupported` | attach 거부 |
| `version-short`, `version-overlength`, `version-status`, `version-unsupported`, `version-old-minor`, `timeout`, `version-disconnect` | attach는 수락, `Switch,Failure` |
| registry | create-failure 5, write-failure 6, existing-key 5 |

### 7.2 AARE/TLS·서비스 discovery·영상/입력·우선순위 회귀

명령:

```powershell
$ssl='C:\Program Files\Git\usr\bin\openssl.exe'
$nav='F:\i30-gen2-android-auto\build\aare-only-v8-rebuild\navigation\GDdNavi.exe'
& $py tools/emulate_ce_usb.py build/aoa-aap-hardening/ce --tls-openssl $ssl --projection --stress-rounds 30 --navigation $nav
```

결과: exit 0.

- 상호 TLS 완료, 협상 cipher `ECDHE-RSA-AES128-GCM-SHA256`, leaf fingerprint 일치, TLS 1.2 `AUTH_COMPLETE`, 암호화된 service discovery request/response 완료.
- wrong pin, unknown CA, pin 누락 시 legacy fallback 없음, 잘못된 chain, 만료/미유효 시각, shared cipher 없음, silent phone, fatal alert에서 실패 경로 유지.
- 첫 H.264 frame 수신·디코딩·LCD blit·projection frame presented 확인. 15/24/30fps 스트림 각각 8/8 frame ACK와 8/8 painted, keyframe 2개, 최대 guest 요청 5,231,760Byte.
- touch down/move/up/popup/timer/paint/wake 경로에서 stock→auto route 전환과 consumed 확인. `projection audio focus denied; video remained active`도 기존 동작 유지.
- stock display 양보/복귀, video deadline, interleaved control, graceful close 확인.
- projection owner current/replaced와 `stock_touch_route`는 기존 baseline과 동일한 형태.

## 8. 가상폰 재연결

이미지: `build/aoa-aap-hardening/gd13my-aoa-aap-hardening.img`, manifest: `build/aoa-aap-hardening/image.json`.

1차 시도는 `--rom` 인자를 생략해 ROM 경로를 찾지 못하고 `FileNotFoundError`로 종료됐다. 산출물 디렉터리 `virtual-auto-replug`에는 serial log만 남았다.

2차 시도는 ROM을 지정했지만 USB clock 기본값 64MHz에서 300.331초 `time_limit`로 끝났다. `version`, `mutual_tls`, `stock_navigation`, `stock_menu`, `projection_tap_sent`가 모두 false였고 serial log는 RTC 재설정 루프를 반복했다. 제품 회귀가 아니라 하네스 조건 문제로 판단했다.

3차 시도 명령:

```powershell
$rom='F:\i30-gen2-android-auto\firmware\extracted\GD13MY\BSP\0002dfc7_kernel'
$out='build/aoa-aap-hardening/verification/virtual-auto-replug-3'
& $py tools/verify_gd13my_virtual_phone.py --image build/aoa-aap-hardening/gd13my-aoa-aap-hardening.img --manifest build/aoa-aap-hardening/image.json --disk 'C:\Users\Admin\AppData\Local\i30-gd13my\codex-auth-map-cache\gd13my-media-v2.img' --rom $rom --compiler $cc --openssl $ssl --output $out --seconds 600 --boot-clock-mhz 4.5 --usb-clock-mhz 12 --native-auto $nav --replug-after-frame
```

결과: **exit 1, 부분 진행**. 산출물 `virtual-auto-replug-3/virtual-phone.json`:

| 지표 | 값 |
|---|---|
| `stop` | `time_limit` |
| `wall_seconds` | 600.092 |
| `boot_clock_mhz` / `usb_clock_mhz` | 4.5 / 12 |
| `version` | `true` |
| `transfers` | OUT 10Byte, IN 12Byte |
| `stock_navigation` / `stock_menu` / `stock_consent` | `true` / `true` / `true` |
| `stock_display_publisher` / `native_z_order` | `true` / `true` |
| `mutual_tls`, `foreground_confirmed`, `video_service`, `audio_released` | 모두 `false` |
| `media_acks`, `lcd_pixels_rgb` | 0, `null` |
| `projection_tap_sent`, `cable_detached`, `display_released` | 모두 `false` |
| `replug_tls`, `replug_media_acks`, `replug_pixels_rgb` | `false`, 0, `null` |

즉 12MHz 조건에서는 Version Request/Response 교환까지 도달했지만 상호 TLS, 투사 tap, 첫 frame, 분리 후 재인증에는 도달하지 못했다. serial log에는 RTC 읽기 실패와 I2C 오류가 반복된다. 이 실행만으로 재연결 성공을 주장하지 않으며, 제품 결함으로도 단정하지 않는다. ARM/API 에뮬레이션에서 상호 TLS·서비스 discovery·영상/입력·graceful close가 통과한 별도 근거와 함께 해석한다. 실폰 검증 항목은 여전히 미수행이다.

## 9. `POTENTIAL_ISSUE` 처리 결과

조사 집계는 `SAME` 7, `COMPATIBLE` 15, `AARE_SPECIFIC` 5, `POTENTIAL_ISSUE` 10, `UNKNOWN` 2다.

| 조사 항목 | 판정 | 근거 |
|---|---|---|
| AOA VID/PID 범위 | 해결 | CE에 `2d04/2d05` 추가, 오디오 전용 제외, host와 동일한 4종. Samsung 트리거 제약은 기존 설계 유지. |
| AOA interface/endpoint 하드코딩 | 해결 | descriptor 탐색, ADB 제외, Bulk IN/OUT 검증, 상한 적용. ADB-first fixture에서 accessory pipe 선택. |
| Version status/minor 거부 정책 | 정렬/부분 해결 | CE와 host 모두 근거 있는 `6`/`7`만 수락. 구형 success peer의 `1.5` 이하를 받지 않는 정책은 유지하므로 완전 제거는 아님. |
| Trailing options / 12Byte 고정 읽기 | 해결 | bounded option 검사와 header/body 분리 읽기, TLS read size 복원, host 단일 frame 요구. |
| SD request body 파싱 | 미해결 | 이번 patch 비변경. |
| SD `headunit_info` 누락 필드 | 미해결 | 이번 patch 비변경. |
| SD video codec/margins/PAR 누락 | 미해결 | 이번 patch 비변경. |
| SD input keycodes 누락 | 미해결 | 이번 patch 비변경. |
| SD 광고 서비스 폭 | 미해결 | 이번 patch 비변경. |
| SD surface 없이 BYEBYE | 미해결 | 이번 patch 비변경. |
| `UNKNOWN` 2건 | 유보 | 집계 2건은 공식 AAP 규격 부재와 discovery 필드의 전화기 런타임 의미 불확정. 앱 기본 선택/URI·serial 필수 여부는 집계 밖 별도 `UNKNOWN`. |

`ui_config`는 조사상 `AARE_SPECIFIC`이며 `POTENTIAL_ISSUE` 집계에 포함되지 않는다. 안정 이미지의 opt-in 상태를 유지했고, 아래 9개 후속 항목에는 실험 설계 항목으로 포함했다.

정리: 조사상 `POTENTIAL_ISSUE` 10건 중 AOA 2건은 해결, version은 status/minor 1건을 근거 범위로 정렬(구형 minor 거부는 의도적 잔류), trailing-options 1건은 해결했다. SD 6건은 후속 patch로 이관했다.

## 10. Service Discovery 후속 9개 항목

이번 patch는 SD 동작을 바꾸지 않았다. SD `POTENTIAL_ISSUE` 6개 행 중 video 선택 필드 누락 1행을 codec/PAR/margins 3개로 분리하고, `AARE_SPECIFIC`인 `ui_config` 1개를 실험 설계 항목으로 더해 9개 후속 항목으로 재분류했다. 부족한 것은 protobuf 스키마 근거가 아니라 전화기 캡처·런타임 검증 근거다.

| # | 항목 | 현재 관측 | 다음 제안의 전제 |
|---|---|---|---|
| 1 | Discovery request body | CE는 MID 두 바이트만 확인하고 body 무시 | label/device name/icon/phone info 필드 검증 또는 활용 여부를 새 캡처로 결정 |
| 2 | Headunit metadata | make/model/version만 존재 | year, vehicleId, software build 필드의 실제 효과를 폰 로그로 확인 |
| 3 | Video codec type | field 10 없음 | H.264 명시가 필요한지, 기본값으로 충분한지 캡처 후 결정 |
| 4 | Pixel aspect ratio | field 8 없음 | GD 800×480의 PAR 기대값 확인 |
| 5 | Margins | field 3/4 없음 | safe area/refresh와의 관계 확인 |
| 6 | `ui_config` (`AARE_SPECIFIC`, 실험 설계 항목) | 안정 이미지에서는 없고 `I30_UI_CONFIG_DISCOVERY` opt-in만 삽입 | 기존 실험 결과와 별도 검증 없이는 기본 활성화하지 않음 |
| 7 | Input keycodes | touch 800×480만 광고 | 실제 누락 키가 있는지 입력 캡처로 확인 |
| 8 | Audio/sensor 서비스 폭 | video 3 + 조건부 input 1만 광고 | 오디오·마이크·센서·전화 상태 등 추가가 GD에 필요한지 확인 |
| 9 | Surface 미존재 BYEBYE | identity 후 reason 1 BYEBYE, 응답 미검증 | 짧은 세션 의도 여부와 재연결 반응 확인 |

이 항목들은 분류와 실험 설계용이며 자동 활성화하거나 정상 동작으로 승격하지 않는다.

## 11. 실폰/실 헤드유닛 미검증 항목

별도 승인 전까지 아래를 수행하지 않았다. 따라서 실폰 성능·호환 개선은 VERIFIED가 아니다.

1. `18d1:2d04/2d05` 재열거와 descriptor-backed data interface 선택.
2. `18d1:2d02/2d03` audio-only 기기에서 AAP 데이터 경로를 열지 않는지, 기존 오디오 동작에 영향이 없는지.
3. ADB interface가 먼저 나오는 실제 폰에서 WinUSB direct가 accessory endpoint를 선택하는지.
4. 실제 descriptor에서 Bulk IN/OUT 누락·malformed interface/endpoint 거부 동작.
5. `1.7` + bounded options 응답 후 TLS 첫 frame 경계와 AARE 인증.
6. nonzero status, overlength, short frame, unsupported minor에서 기존 실폰 재연결/오류 UI에 미치는 영향.
7. AARE 기본 인증서/pin/자격증명 선택과 첫 영상·입력·서비스 discovery.
8. 분리→재연결→재인증→첫 frame 재개.
9. 비-Samsung 폰의 AOA 시작 조건 (기존 Samsung MTP 트리거 유지).

## 12. 재현 명령 모음

```powershell
# 상태
git -C F:\i30-aoa-aap-hardening status --short --branch
git -C F:\i30-aoa-aap-hardening log -3 --format='%H %D %s'
git -C F:\i30-aoa-aap-hardening diff --check

# focused / full unit
& 'C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe' -m unittest tests.test_gd13my_projection tests.test_phase2 -v
& 'C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe' -m unittest discover -s tests

# ARM build + API
& 'C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe' tools/build_ce_usb.py build/aoa-aap-hardening/ce --compiler 'C:\Users\Admin\AppData\Local\i30-phase5-tools\arm-gnu-14.2\bin\arm-none-eabi-gcc.exe' --bearssl-source 'F:\i30-gen2-android-auto\build\ce-tls-dependency\bearssl-0.6' --h264-source 'F:\i30-gen2-android-auto\build\ce-video-dependency\h264bsd'
& 'C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe' tools/emulate_ce_usb.py build/aoa-aap-hardening/ce
```

로그 위치: `build/aoa-aap-hardening/verification/`. 원본 산출물과 firmware image는 커밋하지 않았다.
