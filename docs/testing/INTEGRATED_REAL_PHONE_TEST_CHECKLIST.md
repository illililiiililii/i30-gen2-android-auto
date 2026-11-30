# 통합·실폰 시험 체크리스트 — Phase 4

이 체크리스트는 재진입 시 실행 순서와 승인 경계를 고정한다. 실폰 연결은 명시적 사용자 승인 전까지 `NOT RUN`이다.

## 1. 재진입 확인

```powershell
git -c safe.directory='*' -C F:\i30-integrated-real-phone-test status --short --branch
git -c safe.directory='*' -C F:\i30-integrated-real-phone-test log -5 --format='%H %D %s'
Get-Content F:\i30-integrated-real-phone-test\docs\testing\INTEGRATED_REAL_PHONE_TEST_STATUS.md
```

## 2. 병합 보존 항목

- [x] TLS SHA `c9c28dad8da66c23dc9fcdc59a5a1c4522062880` 조상 확인
- [x] AOA/AAP SHA `8aee7ee1a0872ed7910f02ca5e5f116d7178959e` 조상 확인
- [x] `tools/emulate_ce_usb.py` 충돌 수동 해결, `ours`/`theirs` 미사용
- [x] `git diff --check` PASS
- [x] PID `2d00/2d01/2d04/2d05`, descriptor 기반 interface/endpoint, ADB·오디오 제외 유지
- [x] AAP version response 길이·option bounds 유지
- [x] 기본 AARE, `knownkey`, `REGISTERED_KEY` RSA/ECC, `CA_CHAIN`, `EXTRACT_ONLY`, 공개키 깊은 복사 유지

## 3. 단위·ARM/API

```powershell
$py = 'C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe'
& $py -m unittest discover -s tests -v
& $py -m py_compile tools/build_ce_usb.py tools/emulate_ce_usb.py tools/generate_local_tls_creds.py tests/test_tls_peer_validation.py tests/test_generate_local_tls_creds.py
```

- [x] 전체 단위 시험 통과, skipped 수는 실제 결과만 기록
- [x] 집중 단위 시험 통과
- [x] default / knownkey / registered-key-rsa / registered-key-ecc / ca-chain / extract-only / accept-any ARM 빌드
- [x] 동일 7종 ARM/API 시험
- [x] 기본 DLL에 `CUSTOM_PEER_VALIDATION`, `I30_TLS_DIAG`, `ACCEPT_ANY`, `EXTRACT_ONLY`, `custom registered key index` 없음
- [x] accept-any DLL에 진단 문자열 존재
- [x] 프로필별 DLL SHA-256 기록

## 4. 가상폰 P2

기본 AARE 이미지만 사용한다. 타임아웃 증가, sleep, 무한 재시도, 시계 조작, 검증 약화, 기대값 변경, 하드닝 제거는 금지한다.

- [x] A 알려진 양호 실행 근거 보존
- [x] B AOA/AAP 하드닝 실행 근거 보존
- [x] C 통합 이미지 빌드 및 실행 근거 보존
- [x] 근거 기반 원인 분석 및 최대 2회 수정 시도 결과 기록 — 시도 1회 적용, 대조 근거 부족으로 시도 2회 미적용
- [ ] 성공 기준 전체 재검증: 순정 부트 → AOA/AAP → TLS 1.2 mTLS → `AUTH_COMPLETE` → 암호화 서비스 탐색 → 첫 H.264 프레임 → 표시 → 분리 복귀 → 재연결 TLS + 첫 프레임 — `FAIL`
- [x] 최종 집계를 `build/integrated/verification/summary-final.json`에 기록(단위 133, 집중 13, ARM/API 7, P2 및 대조 실행)

## 5. 외부 PEM 변환과 accept-any 빌드

```powershell
$py='C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe'
$cc='C:\Users\Admin\AppData\Local\i30-phase5-tools\arm-gnu-14.2\bin\arm-none-eabi-gcc.exe'
$bear='F:\i30-gen2-android-auto\build\ce-tls-dependency\bearssl-0.6'
$h264='F:\i30-gen2-android-auto\build\ce-video-dependency\h264bsd'

# leaf-first 인증서 체인과 일치하는 RSA 개인키를 임시 경로에 준비한 뒤 실행
& $py tools/generate_local_tls_creds.py --cert-pem <leaf-and-intermediate.pem> --key-pem <client-key.pem> --force
& $py tools/build_ce_usb.py build/integrated/accept-any/ce --compiler $cc --bearssl-source $bear --h264-source $h264 --local-mtls-test --custom-peer-validation accept-any
```

- [x] PKCS#8 `BEGIN PRIVATE KEY` 지원
- [x] PKCS#1 `BEGIN RSA PRIVATE KEY` 지원
- [x] 2개 이상 인증서 leaf→intermediate 순서 지원
- [x] leaf/individual key 불일치 거부
- [x] 헤더 심볼 계약 유지, 생성 헤더 Git 제외

## 6. 실폰 시험 — 승인 대기

사용자 승인 전에는 연결 요청, 이미지 플래시, 부팅 조작, ADB 연결을 하지 않는다. 승인 후에는 아래를 순서대로 확인한다.

- [ ] 승인된 이미지와 상태 DB 경로 확인
- [ ] AOA 구성 및 version response 확인
- [ ] TLS 1.2 mTLS와 `AUTH_COMPLETE` 확인
- [ ] 암호화 서비스 탐색과 첫 H.264 프레임 확인
- [ ] USB 분리 → 순정 복귀 확인
- [ ] 재연결 TLS와 첫 프레임 확인
- [ ] 결과를 `PASS` / `FAIL` / `NOT RUN`으로 보고

진단용 `accept-any` 프로필은 실폰 신뢰 경로가 아니며 실폰 검증에 사용하지 않는다. `EXTRACT_ONLY`도 인증하지 않는다.
