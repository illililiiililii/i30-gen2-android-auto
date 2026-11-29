# AARE 연결 안정화·티맵 화면 수정 작업 카드 — 2026-11-29

작성: 2026-11-29. 사용자 지시를 기존 인계 문서보다 우선해 고정하는 단일 진입점이다. 컨텍스트 압축 이후에는 이 문서와 [빌드·검증 기록](AARE_ONLY_FIRMWARE_BUILD_VERIFICATION_20261129.md)을 먼저 읽는다.

## 1. 사용자 지시 (우선 적용)

Big Pickle/AARE 전용 빌드 작업은 완료됐다. 최신 커밋 `e457356d7039603301518756b359bd39f5501cb3`, 브랜치 `feature/aare-auto-connect`, 기준 이미지 `build/aare-only-v8-rebuild/gd13my-aare-only.img` (SHA-256 `4c79b4968cf9419b03cf7d567979a1d3bfbe37d66343969a903635b98b7dea05`), 검증 문서는 [AARE_ONLY_FIRMWARE_BUILD_VERIFICATION_20261129](AARE_ONLY_FIRMWARE_BUILD_VERIFICATION_20261129.md)다. 단위 36개, ARM/API 8개, 가상폰 자동 재연결, 실폰 첫 프레임까지 성공했고 사용자가 확인한 Google AA `통신 오류 16`은 발생하지 않았다.

이번 작업은 두 가지에만 집중한다.

1. **실제 사용 중 연결 끊김 및 재연결 실패 개선.**
2. **연결 안정화 이후** 기존 UiConfig 연구를 활용한 티맵 화면 오류 수정.

## 2. 완료 조건

- 연결 끊김/재연결 실패의 원인이 코드·로그 근거로 `VERIFIED` / `INFERRED` / `UNKNOWN` 구분됐다.
- 개선은 제품 코드(CE 게스트)와 호스트 전용 에뮬레이터 코드를 분리해 적용했다.
- focused unit 시험과 ARM/API fixture가 통과했다. 실폰/실차 결과로 승격하지 않았다.
- 변경 사항은 **별도 이미지**로 빌드·검증했다. 기존 성공 이미지는 수정하지 않았다.
- 실폰 재연결, 시동 OFF→ON, 터치, 후방카메라 시험은 **사용자 승인 후에만** 진행했다.
- 티맵 수정은 임의 좌표·DPI·인셋 하드코딩 없이 기존 UiConfig 프로토콈 연구 경로를 사용했다.
- 결과를 문서화하고 `feature/aare-auto-connect`에 커밋·푸시했다. `main` 병합 금지.

## 3. 절대 변경 금지 / 보존

- 기존 이미지 `gd13my-aare-only.img`와 인증서 `build/aare-tools/identity`, AOA 식별자(`Android Auto`/`1.0`/`i30 Research`), `winusb-direct` 구현.
- 원본 펌웨어, 기존 로그·상태 DB, 사용자 로컬 변경, 부트로더/파티션/MICOM, 물리 플래시.
- Google AA 강제 종료·비활성화·설정 변경, AARE APK 수정, 권한 우회, 인증 무시.
- 완료된 AARE 전용 빌드, 인증서 연구, 오류 16 원인 조사, 과거 환경 복원 반복.

## 4. 작업 순서와 진행 상태

| 단계 | 상태 | 비고 |
|---|---|---|
| 0. 기준/작업 트리 확인 | 완료 | `feature/aare-auto-connect`, HEAD `e457356`, 도구 확인 |
| 1. 연결 끊김·재연결 코드 경로 매핑 | 완료 | 호스트 마커 소비, 게스트 레지스트리 잔여 키, 하네스 판정 누락 특정 |
| 2. 원인별 최소 수정 + focused 시험 | 완료 | 호스트 최대 3회 재연결, 게스트 키 비트마스크 복구, 판정 보강. 단위 114개 통과 |
| 3. 별도 이미지 빌드·자동 검증 | 완료 | 연결 안정화 이미지 + UiConfig 실험 이미지, ARM/API·가상폰 재연결 PASS |
| 4. 실폰 승인 요청(재연결·시동·터치·후방) | **대기** | 사용자 승인 전 진행 금지 |
| 5. UiConfig 연구 이식 + 티맵 수정 | 코드·자동검증 완료 | 옵티인 와이어 경로, 인셋 0. 실폰 safe area 측정 전이라 증상 해결 주장 금지 |
| 6. 문서 갱신·커밋·푸시 | 완료 | [검증 기록](AARE_CONNECT_STABILITY_VERIFICATION_20261129.md), 커밋 `0f6c5a0` 푸시 완료 |

## 5. 기존 증거 요약 (재조사 금지)

- `gd13my-window-20261129-135100-529015.serial.log:14313-14333`: 스트리밍 중 `TxCSR_H_Error at EP 1` → `i30 CE USB receive interrupted by projection output failure` → `USB transfer timed out` → `projection could not receive a protected AAP message` → `projection released the display` → `Android Auto projection listener stopped`. 같은 시각 usb-host 로그에 `native=121` bulk OUT timeout. 세션 내 자동 복구는 확인되지 않음.
- [실폰 재연결 시험](AARE_PHYSICAL_USB_RECOVERY.md): 물리 분리/재연결은 성공, 기존 AOA 잔존 상태로 시동 OFF→ON 시 첫 Bulk OUT 타임아웃, 지연 재연결에서 `TxCSR_H_Error at EP 1` + `No Driver Found`/USBD driver load 실패가 관측됐다.
- [빌드·검증 기록](AARE_ONLY_FIRMWARE_BUILD_VERIFICATION_20261129.md): 가상폰 자동 재연결 PASS, 스트리밍/카메라 자동 판정은 하네스·셸 오류로 미확정.
- [티맵 방향 재대조](../android-auto/aare/TMAP_DISPLAY_UPSTREAM_CROSSCHECK.md), [프로토콜 실증](../android-auto/aare/TMAP_DISPLAY_IMPLEMENTATION.md): `0x8009` HU→phone request, `0x800A` phone→HU reply, `VideoConfiguration.ui_config` 필드 11, `UiConfig` 필드 1/2/3, `Insets` top/bottom/left/right = 1/2/3/4. GD13MY는 두 경로 모두 미구현.
- 기존 `feature/uiconfig-insets-experiment` 브랜치에 자체 `ce_aa_uiconfig.c/.h` 옵티인 코덱과 `tests/test_aare_uiconfig.py`가 있다. 브랜치 기반이 오래돼 통째 병합은 하지 않고 필요한 부분만 이식한다.
