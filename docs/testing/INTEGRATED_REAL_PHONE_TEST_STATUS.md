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
| P2 가상폰 타임아웃 원인 분석 및 수정 | FAIL | 수정 시도 1회 적용 후에도 가상폰 end-to-end 실패. 원본 C 이미지도 동일 하네스에서 부팅 단계 멈춤. 원인은 `UNVERIFIED`, 수정 시도 2회는 근거 부족으로 미적용 |
| P3 TLS 인증서 진단 로그 검증 | DONE | `ACCEPT_ANY` 구현, `EXTRACT_ONLY`/기본 AARE 유지. 단위 133개 PASS(skipped 11), 7개 ARM/API PASS |
| P4 외부 PEM 변환과 실폰 시험 준비 | DONE | PKCS#8/PKCS#1·2단계 체인·불일치 거부· Git 제외 단위 PASS. 실폰 연결은 P2 성공과 사용자 승인 전까지 `NOT RUN` |

### P1 실행 근거

- 현재 통합 소스에서 `protoc` 고정 스키마로 `build/i30-receiver.pyz`를 재생성했고, 원본에서 `research/evidence/phase1-rom.json`만 복사했다. 생성 헤더·개인키·바이너리 산출물은 Git에서 제외된다.
- 집중 단위 50개, 전체 단위 128개 실행, 실패 0, skipped 11. 120개와 122개를 단순 합산하지 않고 실제 발견된 128개만 기록했다.
- ARM 빌드 6종 PASS: default, knownkey, registered-key/rsa, registered-key/ecc, ca-chain, extract-only. 각 출력 경로는 분리했다.
- ARM/API 6종 PASS. 기본 프로필은 확장된 24개 USB fixture, AARE 상호 TLS, wrong pin/bad chain/key mismatch/fingerprint 거부, 31개 영상 항목, 30라운드 stress, 순정 입력·복귀를 확인했다.
- knownkey mTLS PASS, custom 4종 PASS. EXTRACT_ONLY는 인증·서비스 탐색 성공을 기대하지 않고 인증 거부 진단만 확인했다.
- import 이름·export 이름 3개 산출물 모두 기준과 일치, 커스텀 빌드에 새 import 없음. 기본 `i30usb.dll`에 커스텀 검증 문자열 없음.
- 원시 로그는 `build/integrated/verification/`, 요약은 같은 디렉터리의 `summary-p1.json`에 있다.

병합 충돌은 `tools/emulate_ce_usb.py`의 `main()` USB fixture 블록 한 곳에서 발생했다. TLS 측은 local-mTLS/custom 검증 프로필에서 기본 USB fixture를 건너뛰는 조건을, AOA/AAP 측은 PID·descriptor·version 확장 fixture를 각각 추가했다. 해결 결과는 두 조건을 모두 포함한다: isolated TLS 프로필이 아니면 확장된 24개 USB 케이스를 실행하고, isolated 프로필이면 `client={}`로 남긴다. ours/theirs 일괄 선택은 사용하지 않았다.

### P2 기준 근거와 수정 시도 1

- A 알려진 양호: `version=true`, `mutual_tls=true`, `video_service=true`, `replug_tls=true`, `stop=guest_stopped`, 183.775 s. TLS/영상/재연결 transfer가 OUT 10 / IN 12 이후에도 계속됐다.
- B AOA/AAP 하드닝: `version=true`이지만 `mutual_tls=false`, `video_service=false`, transfer는 OUT 10 / IN 12까지만, `stop=time_limit`, 600.092 s. serial log는 `InterfaceClass = 0xff` 뒤 `i30 CE USB transfer timed out.`이고 ClientHello가 없다.
- C 통합: 기본 DLL이 B와 바이트 동일하지만 240 s 실행에서 transfer가 없고 `version=false`. C의 240 s와 A/B의 600 s는 직접 비교하지 않는다.
- 정적 분석은 B의 version response 읽기가 기존 12-byte staged bulk read에서 4+8 exact read로 바뀐 것을 최우선 `UNVERIFIED` 후보로 선정했다. 다른 후보(descriptor 기반 interface 선택, 호스트 parser, Python 경로)는 증거 순위가 낮다.
- 수정 시도 1: `src/ce/aa_wire.c`와 `src/ce/ce_aa_usb_client.c`에서 최소 version frame을 12-byte 단일bounded read로 되돌리고, trailing option만 exact read로 유지했다. PID, descriptor 선택, ADB/오디오 제외, `1.6/1.7` 및 status/option bounds, 타임아웃·sleep·재시도·클럭·기본 AARE는 변경하지 않았다.
- 최종 검증 스크립트: `build/integrated/verification/run_final_verification.py`. 단위 시험 후 7개 ARM/API, 기본 AARE 이미지 재빌드, 240 s replug 시나리오를 순서대로 실행한다.
- 첫 최종 실행에서 ARM fixture가 12-byte 단일 읽기 뒤에도 TLS read를 version body read로 오인해 실패했다. `tools/emulate_ce_usb.py`가 12-byte frame을 완전히 수신하면 `version_body_sent`를 설정하도록 하네스만 수정했다. 제품 코드·검증 강도·타임아웃은 변경하지 않았다.
- 수정 이미지 C-fix1과 원본 C 이미지를 같은 하네스(명시 `--rom`, 240 s, 부트 4.5 MHz, USB 12 MHz)로 실행하면 둘 다 `version=false`, transfer 없음, `stop=time_limit`이고 serial log도 `Send Request Version Message`에 도달하지 않았다. 반면 원래 C 기준 로그는 같은 문자열에 도달했지만 transfer는 없었다. 이 차이는 제품 DLL 변경이 원인이라고 확정할 근거가 되지 못한다.
- 감사에서 `tools/emulate_ce_usb.py`의 공통 `success()`가 ACCEPT_ANY 진단 줄을 마지막 줄로 허용해 기존 프로필의 기대값을 완화한 것이 발견됐다. 이제 완화는 `accept-any` 프로필에만 적용하고 기존 프로필은 원래의 마지막 줄 엄격 검사를 유지한다. 집중 13개·전체 133개 단위 PASS, 7개 ARM/API를 다시 실행했다.

### P3 진단 프로필

- `I30_PEER_ACCEPT_ANY` / `--custom-peer-validation accept-any` 추가.
- leaf RSA/ECC 공개키 파싱·깊은 복사, 구조 오류·체인 깊이 초과 거부, `usages=BR_KEYTYPE_SIGN`, 체인 신뢰 없이 수락.
- `EXTRACT_ONLY` 거부와 기본 AARE 경로는 그대로다. `I30_TLS_DIAG`는 EXTRACT_ONLY/ACCEPT_ANY 빌드에서만 컴파일되고 개인키·세션 비밀·PEM 헤더를 출력하지 않는다.
- 단위 시험에서 진단 문자열의 금지 토큰 부재를 확인했다. 최종 ARM/API 매트릭스 결과는 `summary-final.json`에 기록한다.

### P4 외부 PEM 변환

- `tools/generate_local_tls_creds.py`에 `--cert-pem`과 `--key-pem` 추가.
- leaf→intermediate 인증서 체인 1개 이상, 암호화되지 않은 PKCS#8 `BEGIN PRIVATE KEY`와 PKCS#1 `BEGIN RSA PRIVATE KEY` 지원.
- leaf 공개키/개인키 불일치 실패, 4개 초과 체인 거부(`CUSTOM_CHAIN_MAX` 일치), 생성 헤더 심볼 계약 유지, `src/ce/tls_creds.h` Git 제외를 단위 시험으로 확인했다.
- 외부 PEM은 생성 헤더의 클라이언트 체인/키에 반영된다. ARM 하네스의 CA 신뢰 파일은 여전히 자체 생성 CA이므로 외부 인증서의 신뢰 경로는 실폰 사용 전 별도 증거로 확인해야 한다.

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
