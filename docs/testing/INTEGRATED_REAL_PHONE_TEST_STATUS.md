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
| P0 환경 및 병합 | IN PROGRESS | fetch·SHA 확인 완료, 통합 worktree 생성 완료, AOA 병합 예정 |
| P1 통합 빌드 및 회귀 | NOT RUN | 6개 프로필 빌드와 전체 회귀 예정 |
| P2 가상폰 타임아웃 원인 분석 및 수정 | NOT RUN | 기본 AARE 프로필만 사용, A/B/C 비교 예정 |
| P3 TLS 인증서 진단 로그 검증 | NOT RUN | EXTRACT_ONLY 기존 동작 유지, 로그 항목 검증 예정 |
| P4 실폰 시험 준비 및 최종 보고 | NOT RUN | 사용자 승인 전 연결하지 않음 |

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
