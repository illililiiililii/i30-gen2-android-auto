# 통합·실폰 시험 준비 상태 — Phase 4

작성 시점: 2026-11-30. 이 문서는 컨텍스트 압축 후 재진입 시 먼저 읽는 Phase 4 단일 진입점이다. 각 단계가 끝날 때 갱신한다. 실폰 연결은 사용자 승인 전까지 수행하지 않는다.

## 1. 작업 환경

| 항목 | 값 |
|---|---|
| 원본 프로젝트 | `F:\i30-gen2-android-auto` |
| 신규 브랜치 | `experiment/integrated-real-phone-test` |
| 신규 worktree | `F:\i30-integrated-real-phone-test` |
| 병합 기준(TLS) | `c9c28dad8da66c23dc9fcdc59a5a1c4522062880` / `experiment/tls-peer-validation` |
| 병합 대상(AOA/AAP) | `8aee7ee1a0872ed7910f02ca5e5f116d7178959e` / `feature/aoa-aap-compatibility-hardening` |
| 대상 | Windows CE 6.0 / ARM / freestanding C99 / BearSSL 0.6 / h264bsd |
| ARM 컴파일러 | `C:\Users\Admin\AppData\Local\i30-phase5-tools\arm-gnu-14.2\bin\arm-none-eabi-gcc.exe` |
| Python | `C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe` |
| OpenSSL | `C:\Program Files\Git\usr\bin\openssl.exe` |

기존 worktree는 변경하지 않는다: `F:\i30-aoa-aap-hardening`, `F:\i30-tls-peer-validation-impl`, `F:\i30-tls-peer-validation`, `F:\i30-gen2-android-auto`.

## 2. 도구 가용성

| 도구 | 상태 | 비고 |
|---|---|---|
| Serena | NOT FOUND | 설치 강제하지 않음 |
| Code Review Graph | NOT FOUND | 설치 강제하지 않음 |
| RTK | NOT FOUND | 설치 강제하지 않음 |
| Ponytail | NOT FOUND | 설치 강제하지 않음 |
| Caveman | NOT FOUND | 설치 강제하지 않음 |
| LeanREA CLI | NOT FOUND | 표준 Git/Python/ARM CLI 사용 |
| Open Computer Use | FOUND | 실폰 연결 전이라 사용하지 않음 |

## 3. 선행 문서

- `docs/testing/AOA_AAP_COMPATIBILITY_HARDENING_VERIFICATION.md`
- `docs/testing/AOA_AAP_COMPATIBILITY_HARDENING_STATUS.md`
- `docs/testing/TLS_PEER_VALIDATION_VERIFICATION.md`
- `docs/testing/TLS_PEER_VALIDATION_IMPLEMENTATION_STATUS.md`
- `docs/testing/TLS_CREDENTIAL_REFACTOR_STATUS.md`
- `docs/testing/AARE_ONLY_FIRMWARE_BUILD_VERIFICATION_20261129.md`

## 4. 단계 상태

| 단계 | 상태 | 비고 |
|---|---|---|
| P0 환경 및 병합 | DONE | 병합 커밋 `7a36cf9935c9a1421b4112998db59309888fe8ec`, 두 SHA 모두 조상, `git diff --check` PASS |
| P1 통합 빌드 및 회귀 | DONE | 6개 프로필 ARM 빌드·ARM/API PASS, 단위 128개 PASS(skipped 11), import/export·문자열 비교 PASS |
| P2 가상폰 타임아웃 원인 분석 및 수정 | IN PROGRESS | 기본 AARE 프로필만 사용, A/B/C 비교 예정 |
| P3 TLS 인증서 진단 로그 검증 | NOT RUN | EXTRACT_ONLY 기존 동작 유지, 로그 항목 검증 예정 |
| P4 실폰 시험 준비 및 최종 보고 | NOT RUN | 사용자 승인 전 연결하지 않음 |

### P1 실행 근거

- 현재 통합 소스에서 `protoc` 고정 스키마로 `build/i30-receiver.pyz`를 재생성했고, 원본에서 `research/evidence/phase1-rom.json`만 복사했다. 생성 헤더·개인키·바이너리 산출물은 Git에서 제외된다.
- 집중 단위 50개, 전체 단위 128개 실행, 실패 0, skipped 11. 120개와 122개를 단순 합산하지 않고 실제 발견된 128개만 기록했다.
- ARM 빌드 6종 PASS: default, knownkey, registered-key/rsa, registered-key/ecc, ca-chain, extract-only. 각 출력 경로는 분리했다.
- ARM/API 6종 PASS. 기본 프로필은 확장된 24개 USB fixture, AARE 상호 TLS, wrong pin/bad chain/key mismatch/fingerprint 거부, 31개 영상 항목, 30라운드 stress, 순정 입력·복귀를 확인했다.
- knownkey mTLS PASS, custom 4종 PASS. EXTRACT_ONLY는 인증·서비스 탐색 성공을 기대하지 않고 인증 거부 진단만 확인했다.
- import 이름·export 이름 3개 산출물 모두 기준과 일치, 커스텀 빌드에 새 import 없음. 기본 `i30usb.dll`에 커스텀 검증 문자열 없음.
- 원시 로그는 `build/integrated/verification/`, 요약은 같은 디렉터리의 `summary-p1.json`에 있다.

병합 충돌은 `tools/emulate_ce_usb.py`의 `main()` USB fixture 블록 한 곳에서 발생했다. TLS 측은 local-mTLS/custom 검증 프로필에서 기본 USB fixture를 건너뛰는 조건을, AOA/AAP 측은 PID·descriptor·version 확장 fixture를 각각 추가했다. 해결 결과는 두 조건을 모두 포함한다: isolated TLS 프로필이 아니면 확장된 24개 USB 케이스를 실행하고, isolated 프로필이면 `client={}`로 남긴다. ours/theirs 일괄 선택은 사용하지 않았다.

## 5. 필수 보존 기능

- USB 데이터 PID 4종(`2d00/2d01/2d04/2d05`)과 descriptor 기반 interface/endpoint 탐색.
- ADB·오디오 전용 interface 제외, AAP version response 길이·option 처리.
- 기본 AARE 인증 경로, 기존 knownkey 로컬 mTLS.
- `REGISTERED_KEY` RSA/ECC, `CA_CHAIN`, `EXTRACT_ONLY`, 공개키 깊은 복사.
- 기존 및 신규 시험 코드.

## 6. 재진입 명령

```powershell
git -c safe.directory='*' -C F:\i30-integrated-real-phone-test status --short --branch
git -c safe.directory='*' -C F:\i30-integrated-real-phone-test log -5 --format='%H %D %s'
Get-Content F:\i30-integrated-real-phone-test\docs\testing\INTEGRATED_REAL_PHONE_TEST_STATUS.md
```
