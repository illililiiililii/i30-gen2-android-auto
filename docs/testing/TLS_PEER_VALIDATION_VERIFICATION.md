# TLS 상대방 검증 구현 검증 기록 — Phase 3

작성 시점: 2026-11-30. 이 문서는 `experiment/tls-peer-validation`의 커스텀 X.509 상대방 검증 구현에 대한 재현 가능한 시험 결과를 기록한다. 모든 실행은 ARM/API 에뮬레이션과 로컬 자체 생성 자격 증명으로 수행했다. 실폰·실차 시험은 하지 않았다.

## 1. 기준과 범위

| 항목 | 값 |
|---|---|
| 기준 브랜치 / SHA | `experiment/tls-credential-separation` / `14fbc28d44f99f7f9adb86f2fe9ed58e585b860b` |
| 작업 브랜치 | `experiment/tls-peer-validation` |
| 최종 구현 커밋 SHA | `7d8754f4d0560bd194b35bfb75fc7eb58e83b9a7` |
| 연구 브랜치 / SHA | `research/tls-peer-validation-design` / `7322723f79e84072b374faf1c0363e19747a59d2` |
| 연구 worktree | `F:\i30-tls-peer-validation` (변경 없음) |
| 구현 worktree | `F:\i30-tls-peer-validation-impl` |
| BearSSL | 0.6, `F:\i30-gen2-android-auto\build\ce-tls-dependency\bearssl-0.6` |
| 컴파일러 | `arm-none-eabi-gcc` 14.2.1, `-march=armv4t -marm -Os`, freestanding C99 계열 |
| 대상 | Windows CE 6.0 PE32 ARM |

이 문서는 위 구현 커밋 위에 문서만 추가하는 별도 커밋으로 기록된다. 따라서 코드 변경의 최종 SHA는 위 값이며, 문서 커밋은 코드 동작을 변경하지 않는다.

기본 AARE `configure()`와 로컬 mTLS `configure_local_test()`의 동작과 기존 인증서 정책은 변경하지 않았다. AOA/AAP 호환성 브랜치 `8aee7ee1a0872ed7910f02ca5e5f116d7178959e`는 병합하지 않았다.

## 2. 변경 파일

| 경로 | 변경 |
|---|---|
| `src/ce/ce_aa_tls.c` | 정확한 `#ifndef I30_CUSTOM_PEER_VALIDATION / #define ... 0 / #endif` 가드, `#error "Custom peer validation requires local mTLS profile"`, `CustomValidator`, 3개 정책 콜백, `configure_custom()`, dispatch 분기 |
| `src/ce/tls_creds.example.h` | RSA A/B·ECC 인덱스, 등록 키 테이블, CA 앵커 공개 계약 추가 |
| `tools/build_ce_usb.py` | `--custom-peer-validation {registered-key,ca-chain,extract-only}`, `--custom-key-type {all,rsa,ecc}`, 컴파일 정의, 별도 출력 접미사, ABI 메타데이터 |
| `tools/generate_local_tls_creds.py` | RSA A/B·ECC·CA·reject-CA·미등록·깊은 체인·과대 인증서 자격 증명 생성, 매니페스트 확장 |
| `tools/emulate_ce_usb.py` | `test_custom_peer_validation()`, `custom_peer_validation` JSON 네임스페이스, 기존 CLI 분리 |
| `tests/test_tls_peer_validation.py` | 빌드 가드·CLI·생성 계약·정책 하네스 분기 8개 집중 시험 |
| `docs/testing/TLS_PEER_VALIDATION_IMPLEMENTATION_STATUS.md` | 단계별 진행 상태 |
| `docs/testing/TLS_PEER_VALIDATION_VERIFICATION.md` | 본 문서 |

커밋하지 않은 로컬 산출물: `src/ce/tls_creds.h`, `build/local-tls-fixtures/`, `build/tls-peer-validation/`, `research/evidence/phase1-rom.json`, `src/i30_receiver/aasdk.pb`, `build/i30-receiver.pyz`. 뒤의 세 파일은 worktree에 없던 하네스 지원 산출물을 원본 저장소에서 복사한 것이며 제품 소스 변경이 아니다. `git check-ignore`로 생성 헤더와 `*.key`가 추적 제외됨을 확인했다.

## 3. BearSSL 0.6 API 대조 결과

| 확인 | 결과 | 구현 반영 |
|---|---|---|
| `br_x509_decoder_push()` 반환 | `void` | 반환값을 검사하지 않고 `br_x509_decoder_last_error()` 사용 |
| 디코더 pkey 수명 | 디코더 내부 버퍼를 가리킴 | `CustomValidator.key_blob`로 깊은 복사 후 `get_pkey()`가 세션 소유 복사본 반환 |
| `br_x509_decoder_isCA()` | 존재함 | CA 판정은 minimal validator에 위임했으므로 커스텀 코드에서 호출하지 않음 |
| `br_x509_minimal_init()` | `br_ssl_client_init_full()` 내부에서 사용 | `CA_CHAIN`에서 앵커와 시간을 설정하고 minimal validator에 위임 |
| `br_x509_minimal_set_name_elements()` | 존재함 | 생성 CA DN이 BearSSL trust-anchor 형식이므로 별도 호출 불필요 |
| `get_pkey()` | usages 출력 지원 | 위임 검증기 결과와 리프 키를 비교하고 usages를 보존 |

정책 상수는 `REGISTERED_KEY=1`, `CA_CHAIN=2`, `EXTRACT_ONLY=3`이다. `EXTRACT_ONLY`는 리프 지문을 로그한 뒤 항상 `BR_ERR_X509_NOT_TRUSTED`를 반환하여 인증 성공으로 보고되지 않는다. 등록 키와 추출 전용 프로필은 `read_utc()`를 호출하지 않고, `CA_CHAIN`만 호출한다.

## 4. 시험 조건과 재현 명령

```powershell
$py='C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe'
$ssl='C:\Program Files\Git\usr\bin\openssl.exe'
$cc='C:\Users\Admin\AppData\Local\i30-phase5-tools\arm-gnu-14.2\bin\arm-none-eabi-gcc.exe'
$bear='F:\i30-gen2-android-auto\build\ce-tls-dependency\bearssl-0.6'
$h264='F:\i30-gen2-android-auto\build\ce-video-dependency\h264bsd'
$nav='F:\i30-gen2-android-auto\build\aare-only-v8-rebuild\navigation\GDdNavi.exe'

& $py -m py_compile tools/build_ce_usb.py tools/emulate_ce_usb.py tools/generate_local_tls_creds.py tests/test_tls_peer_validation.py
& $py tools/generate_local_tls_creds.py --openssl $ssl --force
& $py -m unittest tests.test_tls_peer_validation -v
& $py -m unittest discover -s tests -v

& $py tools/build_ce_usb.py build/tls-peer-validation/default/ce --compiler $cc --bearssl-source $bear --h264-source $h264
& $py tools/emulate_ce_usb.py build/tls-peer-validation/default/ce --tls-openssl $ssl --projection --stress-rounds 30 --navigation $nav

& $py tools/build_ce_usb.py build/tls-peer-validation/knownkey/ce --compiler $cc --bearssl-source $bear --h264-source $h264 --local-mtls-test
& $py tools/emulate_ce_usb.py build/tls-peer-validation/knownkey/ce-local-mtls-test --tls-openssl $ssl --local-mtls-test build/local-tls-fixtures

& $py tools/build_ce_usb.py build/tls-peer-validation/ce --compiler $cc --bearssl-source $bear --h264-source $h264 --local-mtls-test --custom-peer-validation registered-key --custom-key-type rsa
& $py tools/emulate_ce_usb.py build/tls-peer-validation/ce-local-mtls-test-custom-registered-key-rsa --tls-openssl $ssl --custom-peer-validation build/local-tls-fixtures
# 동일하게 ecc, ca-chain, extract-only 빌드·실행
```

## 5. 정책별 결과

| 시험 | 조건 | 결과 | 근거 |
|---|---|---|---|
| 등록 RSA A/B | `registered-key/rsa`, 2048-bit RSA A·B | PASS | index 0·1, deep copy preserved, TLS 1.2 `ECDHE-RSA-AES128-GCM-SHA256`, service discovery |
| 등록 ECC | `registered-key/ecc`, prime256v1 | PASS | index 2, TLS 1.2 `ECDHE-ECDSA-AES128-GCM-SHA256`, service discovery |
| 미등록 키(키 변경) | 동일 CN·CA, 서로 다른 RSA 키 | PASS | 인증 거부, `TLSV1_ALERT_UNKNOWN_CA` |
| 타입 불일치 | RSA-only에 ECC, ECC-only에 RSA | PASS | 양방향 모두 인증 거부 |
| CA 체인 신뢰 | `ca-chain`, 로컬 CA 서명 리프 | PASS | usages 보존, leaf key mismatch 없음, service discovery |
| CA 체인 미신뢰 | reject-CA 서명 리프 | PASS | 인증 거부, `TLSV1_ALERT_UNKNOWN_CA` |
| 게스트 시계 미동기화 | `registered-key`, clock=0 | PASS | `read_utc()` 미호출, service discovery 성공 |
| 작은 시계 오차 | `ca-chain`, 현재 시각 +3600초 | PASS | 유효기간 내 인증 성공 |
| EXTRACT_ONLY | 신뢰 CA의 정상 리프 | PASS | 지문 추출 로그, `did not authenticate the peer`, `mutual_tls=false`, 서비스 탐색 없음 |
| 실제 TLS 응용 데이터 | 성공한 3개 정책 | PASS | 암호화된 service discovery 완료 후 graceful close |
| 세션 초기화 | 거부 후 동일 프로필 재접속 | PASS | 거부 이후에도 다음 세션에서 service discovery 성공 |

## 6. 공개키·메모리 수명·경계 결과

| 시험 | 방법 | 결과 | 근거 |
|---|---|---|---|
| 깊은 복사 | 리프 디코더 pkey를 `key_blob`으로 복사하고 `get_pkey()`가 복사본을 반환 | PASS | `i30 CE TLS custom validator deep copy preserved.` 후 TLS 핸드셰이크와 CertificateVerify 성공 |
| 수명 | 디코더가 내부 버퍼를 가리키는 BearSSL 동작을 고려해 복사본 사용 | PASS | 등록 RSA/ECC 시험에서 여러 세션에 걸쳐 동일 등록키 판정 유지 |
| 인증서 크기 경계 | 11,259-byte DER 리프(`CUSTOM_CERT_MAX=8192`) | PASS | `i30 CE TLS custom certificate rejected at chain index: 0`, 인증 거부 |
| 체인 깊이 경계 | 리프 + 4개 중간 CA = 5개 제시 인증서(`CUSTOM_CHAIN_MAX=4`) | PASS | `i30 CE TLS custom certificate rejected at chain index: 4`, 인증 거부 |
| 세션 리셋 | 거부 후 새 `TlsUsbClient` 접속 | PASS | RSA·ECC 모두 다음 접속에서 인증 성공 |
| 컴파일 가드 | `-DI30_CUSTOM_PEER_VALIDATION=1`만 지정해 `-fsyntax-only` | PASS | 정확한 `#error "Custom peer validation requires local mTLS profile"` 출력, exit 1 |

과대 인증서와 깊은 체인은 등록 RSA A 공개키를 재사용하므로 키 불일치가 아니라 구조적 경계만 거부 원인이다. 생성 자격 증명은 모두 로컬 OpenSSL로 만들었고 제3자 인증서·개인키를 사용하지 않았다.

## 7. 기존 회귀 결과

| 시험 | 결과 | 근거 |
|---|---|---|
| 전체 단위 시험 | PASS | 122개 실행, 실패 0, skipped 11 |
| 집중 단위 시험 | PASS | 8개 실행, 실패 0 |
| 기본 AARE ARM 빌드 | PASS | exit 0, 커스텀 플래그·테스트 자격 증명 미포함 |
| 기본 AARE ARM/API | PASS | TLS 1.2 상호인증, service discovery, 30라운드 영상, 입력·순정 복귀 |
| wrong pin / bad chain / key mismatch / fingerprint | PASS | 기존 기대 문구와 거부 동작 유지 |
| knownkey 로컬 mTLS ARM/API | PASS | 정상 1건, 잘못된 서버 키·클라이언트 인증서 거부 2건 |
| custom ARM/API 4종 | PASS | registered-key rsa/ecc, ca-chain, extract-only 모두 exit 0 |
| import/export 목록 | PASS | `i30usb.dll`, `i30aa.exe`, `i30nav.dll` 3종의 import 이름·export 이름이 기준 빌드와 일치 |
| 기본 바이너리 문자열 | PASS | UTF-16LE `CUSTOM_PEER_VALIDATION`, `custom registered key index`, `EXTRACT_ONLY` 없음 |
| `git diff --check` | PASS | exit 0 |
| 커밋 파일 검사 | PASS | 생성 헤더·개인키·바이너리 산출물 추적 없음 |

기준 import/export 비교 대상은 `F:\i30-gen2-android-auto\build\aare-only-v8-rebuild\ce\abi.json`이다. 주소 값은 배치에 따라 달라질 수 있으므로 이름 목록만 비교했다.

## 8. Session 및 바이너리 크기 델타

동일 `armv4t-os` 옵션으로 `sizeof(Session)`을 ARM 어셈블리 상수로 측정했다.

| 항목 | 기본 | 커스텀 검증 | 델타 |
|---|---:|---:|---:|
| `sizeof(Session)` | 108,136 B | 118,584 B | +10,448 B |
| `i30usb.dll` PE image | 225,280 B | 212,992 B | -12,288 B |
| `i30aa.exe` PE image | 24,576 B | 24,576 B | 0 |
| `i30nav.dll` PE image | 40,960 B | 40,960 B | 0 |

추가 참고: knownkey 로컬 mTLS `i30usb.dll`은 204,800 B였고, 커스텀 검증 빌드는 이보다 8,192 B 크다. 네 정책의 `i30usb.dll` image 크기는 모두 212,992 B였다. `Session` 증가는 `CustomValidator`의 고정 버퍼(인증서 8 KiB, 키 1 KiB, 디코더·상태)에서 발생한다. PE image 감소는 빌드 옵션에 따라 링크되는 기본 설정 경로가 달라진 결과이며 성능 향상 주장으로 해석하지 않는다.

## 9. PASS / FAIL / NOT RUN 요약

| 항목 | 상태 |
|---|---|
| 컴파일 가드, 정책 3종, RSA/ECC, 거부 시나리오, 경계·수명·세션 리셋 | PASS |
| EXTRACT_ONLY의 비인증 추출 전용 동작 | PASS |
| 전체·집중 단위 시험, 기본/knownkey/custom ARM·API, import/export, 크기 측정 | PASS |
| 실폰·실차 TLS AARE 연결 및 성능 측정 | NOT RUN (요청 범위 밖) |
| AOA/AAP 호환성 브랜치 병합 및 가상폰 타임아웃 재조사 | NOT RUN (별도 문제, 병합하지 않음) |
| 실패 항목 | 없음 (FAIL 0) |

## 10. 로그와 산출물 경로

모든 경로는 `F:\i30-tls-peer-validation-impl` 기준이며 `build/` 아래 산출물은 Git에서 제외된다.

| 구분 | 경로 |
|---|---|
| 자격 증명 생성 | `build/tls-peer-validation/verification/generate-fixtures.json`, `.err` |
| 컴파일 가드 | `build/tls-peer-validation/verification/custom-without-local-mtls.err` |
| 전체 단위 | `build/tls-peer-validation/verification/unittest-all.log` |
| 기본 빌드·ARM/API | `build/tls-peer-validation/verification/default-build.json`, `.err`, `default-arm-api.json`, `.err` |
| knownkey 빌드·ARM/API | `build/tls-peer-validation/verification/knownkey-build.json`, `.err`, `knownkey-arm-api.json`, `.err` |
| custom 빌드 | `build/tls-peer-validation/verification/build-custom-registered-key-rsa.json`, `.err` 외 3종 |
| custom ARM/API | `build/tls-peer-validation/verification/custom-registered-key-rsa.json`, `.err` 외 3종 |
| 크기·ABI 요약 | `build/tls-peer-validation/verification/summary.json`, `session-size-default.s`, `session-size-custom.s`, `.err` |
| 산출물 | `build/tls-peer-validation/ce-local-mtls-test-custom-*/`, `build/tls-peer-validation/default/ce/`, `build/tls-peer-validation/knownkey/ce-local-mtls-test/` |

ARM/API 결과는 CE API 더블과 Unicorn ARM 실행에 대한 증거다. 이를 실폰 hoặc 실차의 처리량·지연·호환성 결과로 확대 해석하지 않는다.
