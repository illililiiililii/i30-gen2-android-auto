# AARE 연결 안정화·UiConfig 실험 검증 — 2026-11-29

작업 카드: [AARE_CONNECT_STABILITY_TASK](AARE_CONNECT_STABILITY_TASK.md). 기준은 [AARE 전용 빌드·검증 기록](AARE_ONLY_FIRMWARE_BUILD_VERIFICATION_20261129.md)의 성공 이미지 `4c79b496…`이며 이 이미지와 인증서, AOA 식별자, `winusb-direct`는 변경하지 않았다.

## 1. 원인과 변경 근거

실폰 세션 `gd13my-window-20261129-135100-529015`에서 스트리밍 중 `TxCSR_H_Error at EP 1` → `i30 CE USB receive interrupted by projection output failure` → `USB transfer timed out` → `projection released the display` → `Android Auto projection listener stopped`가 확인됐다. 같은 시각 호스트 로그에 bulk OUT `native=121`이 있다. [작업 카드](AARE_CONNECT_STABILITY_TASK.md#5-기존-증거-요약-재조사-금지)

코드 경로 매핑 결과, 재연결을 막는 구체적 지점은 다음 세 가지다.

1. **호스트 전용**: `tools/gd13my_usb_pc.py:126-134`의 `take_projection_link()`가 `next_poll=inf`로 두고, `tools/view_gd13my.py:240-241`이 `projection.running` 동안 모든 USB 마커를 건너뛴다. 게스트 세션이 비정상 종료돼도 표시 해제 마커를 소비해버려 가상 케이블이 재연결되지 않는다.
2. **게스트 배포 코드**: `src/ce/ce_aa_usb_session.c`의 `register_clients()`가 이전 비정상 종료가 남긴 드라이버 레지스트리 키를 만나면 등록을 실패로 처리해 이후 모든 재부착을 거부했다.
3. **검증 하네스**: 가상폰 재연결 판정이 `replug_tls`/`replug_media_acks`를 계산만 하고 최종 PASS 식에 쓰지 않아 픽셀만으로 통과할 수 있었다.

`native=121`/`TxCSR_H_Error` 자체의 소유권(폰 측 vs 호스트 전송 설정)과 MUSB 재열거 실패(`No Driver Found`)는 예전과 같이 **UNKNOWN**이다. BSP·커널·파티션은 변경하지 않았다.

## 2. 구현 변경

| 파일 | 변경 | 구분 |
|---|---|---|
| `tools/view_gd13my.py` | 비정상 `projection released the display` 마커를 항상 처리해 `phone_port.reconnect()`를 최대 3회(세션당) 호출. 사용자 `투사 종료`는 복구하지 않음. 성공 세션(`authenticated service discovery completed`)에서 횟수 초기화 | 호스트 전용(에뮬레이터) |
| `tests/test_gd13my_viewer.py` | 비정상 해제 시 재연결, 횟수 제한, 사용자 종료 시 미재연결 시험 2개 추가 | 호스트 시험 |
| `src/ce/ce_aa_usb_session.c` | 기존 드라이버 키를 재사용하고 DLL 값을 갱신. 이번 실행에서 **생성한 키만** 비트마스크로 기억해 종료 시 삭제(기존 키는 삭제하지 않음) | 게스트 배포(CE) |
| `tools/emulate_ce_usb.py` | `existing-key` 시나리오를 "복구 후 나머지 키 생성"으로 갱신, 비트마스크 삭제 검증 | ARM fixture |
| `tools/verify_gd13my_virtual_phone.py` | 재연결 PASS에 `replug_tls`와 `replug_media_acks`를 요구 | 검증 하네스 |
| `src/ce/ce_aa_uiconfig.c/.h` (신규) | 기존 `feature/uiconfig-insets-experiment`의 UiConfig 와이어 코덱을 이식 | 게스트 배포(CE, 옵티인) |
| `src/ce/ce_aa_tls.c`, `src/ce/ce_aa_projection.c` | `I30_UI_CONFIG_DISCOVERY`/`I30_UI_CONFIG_EXPERIMENT`일 때 discovery 필드 11과 video 채널 `0x8009`/`0x800A` 처리. 잘못된 방향의 `0x8009` 수신은 세션을 종료하지 않고 무시 | 게스트 배포(CE, 옵티인) |
| `tools/build_ce_usb.py` | `--ui-config-experiment`, `--ui-config-discovery`, `--ui-config-margins/content/stable` (TOP,BOTTOM,LEFT,RIGHT) 옵션. 기본값은 모두 꺼짐·0 | 빌드 |
| `tools/build_phase2.py`, `tests/test_aare_uiconfig.py` | UiConfig 스키마와 코덱· Upstream protobuf 대조 시험 10개 이식 | 시험 |

기본 이미지에서는 UiConfig가 비활성이고 기본 인셋은 0이다. AARE 데모 값(상/하 32, 좌/우 96)이나 임의 DPI·좌표는 복사하지 않았다. 실제 안전 영역이 측정되기 전에는 어떤 값도 "해결값"으로 주장하지 않는다.

## 3. 별도 이미지와 해시

기존 성공 이미지는 변경하지 않았고 아래 두 이미지는 새 경로에만 만들었다.

| 산출물 | SHA-256 |
|---|---|
| 기준 `build/aare-only-v8-rebuild/gd13my-aare-only.img` | `4c79b4968cf9419b03cf7d567979a1d3bfbe37d66343969a903635b98b7dea05` (변경 없음) |
| `build/connect-stability-20261129/gd13my-connect-stability.img` | `52fe4ab112123341cdffb365325875442244e682c787c26232cf048535aa0350` |
| 위 이미지 `i30aa.exe` | `5314c4f97158eacf3cddaac653389545d31061a53ba052af104ade7a1f8558be` |
| 위 이미지 `i30usb.dll` | `1d484b9db03edeec184b064c76a1cae8344644877662a4797287d6ad66fdd8fa` (기준과 동일) |
| `build/uiconfig-experiment-20261129/gd13my-uiconfig-experiment.img` | `fc09556b73cb5395059d81221a286b4e60df487ca023e31e8db83f5f49d3353a` |
| 위 이미지 `i30usb.dll` | `234bd0e25090c6dd7a7c61eb773250dfa9752ddefa7bf04b7a09a52f7dcc147e` |

두 이미지 모두 `tls_profile=aare`, `usb_connect=true`, `boot_wait=true`, compact DiskA, 기존 AARE 신원과 동일하다. 인증서·개인키·상태 DB·큰 로그는 커밋하지 않았다.

## 4. 자동 시험 결과

| 범위 | 결과 | 근거 |
|---|---|---|
| 전체 Python 단위 | 114 run, 0 fail, 1 skip | `full-unittest.log`, `build/uiconfig-experiment-20261129/full-unittest.log` |
| 연결 안정화 CE ARM/API | exit 0, 기존 8범위 유지 | `build/connect-stability-20261129/verification/arm-api-regression.stdout.log` |
| UiConfig 실험 CE ARM/API | exit 0, `ui_config.requests=1`, `replies=1` | `build/uiconfig-experiment-20261129/arm-api-regression.log:363-366` |
| UiConfig 코덱/스키마 단위 | 10/10 | `tests.test_aare_uiconfig` |
| 가상폰 자동 재연결(연결 안정화 이미지) | PASS exit 0, `replug_tls=true`, `replug_media_acks=1` | `build/connect-stability-20261129/verification/virtual-auto-replug/stdout.json` |
| 가상폰 UiConfig 재연결 | PASS exit 0, request/reply 1회, discovery ui_config 1회, 재연결 TLS·ACK 유지 | `build/uiconfig-experiment-20261129/verification/virtual-ui-replug/stdout.json` |

재현 명령은 각 이미지 디렉터리의 `verification/run-auto-replug.ps1`, `run-uiconfig-replug.ps1`과 [빌드·검증 기록](AARE_ONLY_FIRMWARE_BUILD_VERIFICATION_20261129.md#1-빌드-결과)의 공통 빌드 명령을 따른다. ARM/API와 가상폰 결과이며 실폰·실차 성능이 아니다.

## 5. 미확인·제한

- 실폰 재연결, 시동 OFF→ON, 앱 목록/터치, 후방카메라는 **사용자 승인 전이라 미실시**다.
- 티맵 화면 증상이 실제로 개선됐는지는 미검증이다. UiConfig 경로와 `0x8009`/`0x800A` 와이어 계약만 검증했고 인셋 값은 0이다.
- `native=121`, `TxCSR_H_Error`, MUSB 드라이버 재로드 실패의 소유권은 여전히 UNKNOWN이다.
- 호스트 복구는 최대 3회로 제한되며, 계속 실패하면 물리 분리/재연결 안내를 표시한다. 무한 재시도·무조건 USB 리셋은 하지 않는다.
- 사용자가 직접 닫은 창은 재실행하지 않았다.

## 6. 다음 승인 요청

1. 연결 안정화 이미지로 실폰 재연결·시동 재시작·터치·후방카메라 시험 진행 여부.
2. 티맵 증상 재현 세션에서 discovery 지오메트리, `0x8009`/`0x800A` 트래픽, GD13MY 실제 safe area, 터치 좌표 기준을 같은 세션에서 캡처할지. 측정 후에만 `--ui-config-content/--ui-config-stable` 값을 정한다.
