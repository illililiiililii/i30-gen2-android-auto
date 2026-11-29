# TLS 자격 증명 분리 리팩터 상태 — Phase 1 완료 / Phase 2 진행

작성 시점: 2026-11-29. 이 문서는 TLS 자격 증명 분리 작업의 단일 진입점이다. 컨텍스트 압축 이후에는 이 문스를 먼저 다시 읽고 작업을 재개한다. 1~7절은 Phase 1 기록이고, 8절부터 Phase 2 진행 상태를 기록한다. Phase 1에서는 실제 시험 자격 증명 생성과 mTLS 연결 시험을 수행하지 않았다.

## 1. 기준과 작업 환경

| 항목 | 값 |
|---|---|
| 기준 브랜치 | `feature/aare-auto-connect` |
| 기준 커밋 SHA | `47d16aed15aeda9d0f1596b2952c0bc5bda9e721` |
| 실험 브랜치 | `experiment/tls-credential-separation` |
| 작업 경로 | `F:\i30-tls-cred-sep` (별도 Git worktree) |
| 원본 작업 경로 | `F:\i30-gen2-android-auto` (변경하지 않음) |
| 대상 | Windows CE 6.0 / ARM / freestanding C99 / BearSSL 0.6 |
| 기준 HEAD 확인 | 원본 worktree clean, `feature/aare-auto-connect` HEAD가 위 SHA와 일치 |

다른 에이전트가 사용 중인 worktree가 있어 별도 worktree를 만들었다. 기존 worktree는 `F:/i30-dsp-h264-support`, `F:/i30-regression/past-normal-f004f6f`, `F:/i30-research-headunit`이며 변경하지 않았다.

## 2. 도구 가용성 (2026-11-29 확인)

| 도구 | 상태 | 비고 |
|---|---|---|
| Serena | NOT FOUND | 설치 강제하지 않음 |
| Code Review Graph | NOT FOUND | 설치 강제하지 않음 |
| RTK | NOT FOUND | 설치 강제하지 않음 |
| Ponytail | NOT FOUND | 설치 강제하지 않음 |
| Caveman | NOT FOUND | 설치 강제하지 않음 |
| LeanREA | NOT FOUND | 설치 강제하지 않음 |
| `gh` | NOT FOUND | Git CLI 사용 |
| `rg` | NOT FOUND | `grep` / `Select-String` 사용 |
| Python | FOUND | `C:\Users\Admin\AppData\Local\Programs\Python\Python315\python.exe` |
| `git` | FOUND | `C:\Program Files\Git\cmd\git.exe` |
| `arm-none-eabi-gcc` / `arm-none-eabi-objdump` | PATH에서 NOT FOUND | 빌드 스크립트가 지정하는 toolchain 경로 확인 필요 |

빌드에 사용할 실제 도구와 의존성은 확인됐다: `C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe`, `C:\Users\Admin\AppData\Local\i30-phase5-tools\arm-gnu-14.2\bin\arm-none-eabi-gcc.exe`, `F:\i30-gen2-android-auto\build\ce-tls-dependency\bearssl-0.6`, `F:\i30-gen2-android-auto\build\ce-video-dependency\h264bsd`. BearSSL 0.6 헤더에서 확인한 시그니처는 `br_ssl_client_init_full(br_ssl_client_context *, br_x509_minimal_context *, const br_x509_trust_anchor *, size_t)`, `br_x509_knownkey_init_rsa(br_x509_knownkey_context *, const br_rsa_public_key *, unsigned)`, `br_ssl_engine_set_x509(br_ssl_engine_context *, const br_x509_class **)`, `br_ssl_client_set_single_rsa(..., const br_x509_certificate *, size_t, const br_rsa_private_key *, br_rsa_pkcs1_sign)`, `br_ssl_engine_set_buffer(..., void *, size_t, int)`, `br_ssl_engine_inject_entropy(..., const void *, size_t)`, `br_ssl_client_reset(..., const char *, int)`이다.

기본 경로의 CA 파일은 `i30_ce_authenticate()`가 `open_credential()`으로 열고 `configure()`의 `decode_credentials()` 안 `read_bounded()`가 닫는다. 시험 프로필에서는 이 열기·검사 블록과 `configure()` 호출만 분기하고, 기존 `configure()` 본문은 수정하지 않는다.

## 3. Phase 1 작업 목록

| # | 작업 | 상태 | 비고 |
|---:|---|---|---|
| 1 | 기준 SHA 기록, worktree 분리, 도구 확인 | DONE | 위 1·2절 |
| 2 | 기존 TLS 코드·BearSSL 0.6 헤더·빌드 스크립트 확인 | DONE | `Session`, `configure()`, CA 열기, 호출부, BearSSL 0.6 실제 시그니처 확인 |
| 3 | `.gitignore`에 로컬 헤더와 fixture 경로 추가 | DONE | `/src/ce/tls_creds.h`, `/build/local-tls-fixtures/` |
| 4 | `src/ce/tls_creds.example.h` 헤더 계약 작성 | DONE | 선언만 존재, 가짜 RSA 조각·NULL 키 없음 |
| 5 | `ce_aa_tls.c`에 매크로 분기·조건부 필드·독립 초기화 함수 추가 | DONE | 기존 `configure()`는 수정하지 않음 |
| 6 | `configure()` 호출부와 CA 파일열기 분리 | DONE | 기본 AARE 경로는 동일한 CA 열기·검사·`configure()` 유지 |
| 7 | `tools/build_ce_usb.py`에 `--local-mtls-test` 추가 | DONE | 헤더 누락 시 명확한 실패, 출력 경로에 `-local-mtls-test` 접미사 |
| 8 | 기본 AARE ARM 빌드 | DONE | `tls_creds.h` 없는 상태, exit 0 |
| 9 | 기존 단위 테스트 전체 | DONE | 114개, 실패 0, skipped 11 |
| 10 | 기존 ARM/API 회귀 테스트 | DONE | exit 0 |
| 11 | 기존 AARE TLS·인증·서비스·영상 회귀 | DONE | 기존 기대값 유지, 기대값 수정 없음 |
| 12 | 시험 옵션 인식 및 헤더 누락 실패 확인 | DONE | `--help` 인식, 헤더 누락 시 exit 2; 시험 빌드 성공은 주장하지 않음 |
| 13 | `git diff --check`, 기본 ARM import table 확인 | DONE | diff check exit 0, import/export 목록 기준과 일치 |
| 14 | 중간 커밋과 최종 보고 | DONE | 기본 회귀 통과 후 `5c21644b9d5efe04bc17abbf5eba2156a6e9b122` 커밋, 본 문서 인계 기록 |

`--local-mtls-test`를 지정하면 출력 경로 이름 끝에 `-local-mtls-test`를 붙여 기본 산출물을 덮어쓰지 않는다. 이 옵션이 없으면 매크로, `abi.json`, 산출물 경로 모두 기존 동작을 유지한다.

Phase 1 코드 커밋: `5c21644b9d5efe04bc17abbf5eba2156a6e9b122` (`refactor: isolate local mTLS test build profile`). 이 문서의 최종 인계 기록은 별도 문서 커밋에 담는다. Phase 1은 여기서 종료하고 Phase 2는 시작하지 않는다.

## 4. 수정 파일

작성 시점 기준 수정 파일 없음. 아래 표는 작업 완료 후 갱신한다.

| 파일 | 변경 내용 | 상태 |
|---|---|---|
| `docs/testing/TLS_CREDENTIAL_REFACTOR_STATUS.md` | 진행 상태 문서 생성 | DONE |
| `.gitignore` | 로컬 자격 증명 경로 제외 | DONE |
| `src/ce/tls_creds.example.h` | 헤더 계약만 작성 | DONE |
| `src/ce/ce_aa_tls.c` | 매크로 교차검사, 조건부 필드, `configure_local_test()`, 호출부 분기 | DONE |
| `src/ce/ce_aa_tls.h` | `Session`이 `.c`에 있어 변경 불필요 | DONE (무변경) |
| `tools/build_ce_usb.py` | `--local-mtls-test` 옵션, 매크로 전달, 헤더 검사, 출력 경로 분리 | DONE |

## 5. 시험 결과

조건: `src/ce/tls_creds.h`는 끝까지 존재하지 않았다. Python은 `C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe`, ARM 컴파일러는 `C:\Users\Admin\AppData\Local\i30-phase5-tools\arm-gnu-14.2\bin\arm-none-eabi-gcc.exe`를 사용했다. BearSSL 0.6과 h264bsd는 원본 worktree의 기존 소스를 읽었다. 별도 worktree에는 Git에서 제외된 생성 산출물이 없어, 시험 환경을 맞추기 위해 `research/evidence/phase1-rom.json`, `src/i30_receiver/aasdk.pb`, `build/i30-receiver.pyz`만 원본에서 복사했다. 이 파일들은 Git 추적 상태에 나타나지 않는다.

주요 명령(작업 디렉터리 `F:\i30-tls-cred-sep`):

```powershell
$py='C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe'
$cc='C:\Users\Admin\AppData\Local\i30-phase5-tools\arm-gnu-14.2\bin\arm-none-eabi-gcc.exe'
$bear='F:\i30-gen2-android-auto\build\ce-tls-dependency\bearssl-0.6'
$h264='F:\i30-gen2-android-auto\build\ce-video-dependency\h264bsd'
$ssl='C:\Program Files\Git\usr\bin\openssl.exe'
$nav='F:\i30-gen2-android-auto\build\aare-only-v8-rebuild\navigation\GDdNavi.exe'
& $py -m py_compile tools/build_ce_usb.py
& $py tools/build_ce_usb.py --help
& $py tools/build_ce_usb.py build/tls-cred-refactor/ce --compiler $cc --bearssl-source $bear --h264-source $h264
& $py tools/build_ce_usb.py build/tls-cred-refactor/missing-header-probe --compiler $cc --bearssl-source $bear --local-mtls-test
& $py -m unittest discover -s tests -v
& $py tools/emulate_ce_usb.py build/tls-cred-refactor/ce --tls-openssl $ssl --projection --stress-rounds 30 --navigation $nav
git -c safe.directory='*' diff --check
```

| 시험 | 조건 | 결과 | 근거·로그 |
|---|---|---|---|
| `py_compile tools/build_ce_usb.py` | 변경 후 | PASS, exit 0 | `build/tls-cred-refactor/verification/py_compile.log` |
| 기본 ARM 빌드 | `tls_creds.h` 없음, BearSSL+h264 기본 프로필 | PASS, exit 0 | `verification/default_build.json`, `default_build.stderr.log`, 산출물 `build/tls-cred-refactor/ce/` |
| 단위 테스트 전체 | 동일 소스, 생성 산출물 보충 후 | PASS, 114개 실행·실패 0·skipped 11 | `verification/unittest-all.log`, `unittest-all.stderr.log` |
| ARM/API 회귀 | 신규 `i30usb.dll`/`i30nav.dll`/`i30aa.exe`, 기존 패치 내비게이션 | PASS, exit 0 | `verification/arm-api-regression.json`, `arm-api-regression.stderr.log` |
| AARE 정상 TLS | ARM/API 내부, 임시 테스트 신원 | PASS: TLS 1.2 `ECDHE-RSA-AES128-GCM-SHA256`, `AUTH_COMPLETE` | `native_tls.mutual_tls`, `negotiated_cipher`, `video` |
| 잘못된 인증서·pin 거부 | 기존 기대값 그대로 | PASS: `wrong_pin`, `bad_client_chain`, `client_chain`, `key_mismatch`, `fingerprint`, `aare_profile` | `verification/arm-api-regression.json`의 `native_tls` |
| 서비스 탐색·영상 회귀 | 기존 기대값 그대로 | PASS: `authenticated service discovery completed`, H.264 첫 프레임, 15/24/30 fps 스트림 30라운드, 오버사이즈·타임아웃 거부 | `native_tls.video`, `native_stress` |
| 입력·순정 복귀 | 기존 기대값 그대로 | PASS: 터치 경로, 순정 화면 양보·복귀, 오디오 포커스 거부 시 영상 유지 | `stock_touch_route`, `native_tls.display_preemption`, `stock_audio` |
| `--local-mtls-test` 인식 | `--help` | PASS, 옵션 표시 | `verification/` 실행 출력 |
| 헤더 누락 시 시험 빌드 실패 | `tls_creds.h` 없음 | PASS, exit 2, 메시지에 `requires src/ce/tls_creds.h` | `verification/missing_header.log` |
| 매크로 교차검사 3종 | ARM GCC `-fsyntax-only` | PASS, 각 지정 문구가 `#error`로 출력 | `verification/crosscheck_*.log`, 임시 헤더 프로브 |
| `git diff --check` | 변경 후 | PASS, exit 0 | Git CLI 출력 |
| 기본 ARM import table | 기본 `abi.json` 대비 | PASS: 3개 산출물의 import 목록과 DRIVER/NAVIGATION export 목록 일치 | `build/tls-cred-refactor/ce/abi.json` 대비 `F:\i30-gen2-android-auto\build\aare-only-v8-rebuild\ce\abi.json` |

첫 전체 단위 테스트 실행은 생성 산출물이 없는 worktree 때문에 `src/i30_receiver/aasdk.pb` 누락 등 15 실패·18 오류·13 skipped였다. 위에서 설명한 기존 생성 산출물 3개를 원본에서 복사한 뒤 같은 명령으로 재실행해 114개·실패 0·skipped 11이 됐다. 테스트 기대값이나 소스는 이 실패를 숨기려고 수정하지 않았다.

기본 바이너리 SHA-256은 비교 기준 커밋이 `2200e25`인 기존 산출물과 달라 일치하지 않는다. 따라서 SHA 동일성은 주장하지 않고, 이 Phase 1에서 검증 가능한 import/export 목록과 ARM/API 동작만 비교했다. `--local-mtls-test` 프로필 ARM 빌드와 mTLS 연결 시험은 실행하지 않았다.

## 6. Phase 2 인계 사항

Phase 2에서 수행할 예정인 작업(Phase 1에서는 하지 않음):

1. `tls_creds.h`에 실제 자체 생성 더미 RSA 클라이언트 체인·개인키·서버 공개키를 채운다.
2. 로컬 시험 서버를 생성하고 고정 RSA 공개키를 검증기와 일치시킨다.
3. `--local-mtls-test` 프로필 ARM 빌드와 mTLS 연결 시험을 수행한다. 산출물은 `build/local-tls-fixtures/ce`를 지정하면 `build/local-tls-fixtures/ce-local-mtls-test/`에 분리된다.
4. 시험 자격 증명의 생성·보관·폐기 절차를 문서화한다. 제3자 인증서·개인키는 사용하지 않는다.
5. Phase 1의 기본 회귀 결과를 유지하면서 시험 프로필 결과를 별도로 기록한다.

## 7. 작업 제한 상기

- 자격 증명 생성 도구와 실제 RSA 키 생성은 Phase 2로 보류.
- 기존 AARE 인증 정책, USB/AOA/AAP, 영상·입력·오디오 로직은 변경하지 않음.
- 새로운 런타임 malloc·파일 I/O 의존성 추가 금지.
- 제3자 인증서·개인키, 실폰·실차 시험, 원본 펌웨어 변경 금지.
- 사용자가 종료한 에뮬레이터 창은 재실행하지 않음.

## 8. Phase 2 진행 상태

시작 HEAD: `a7a384a0f431d9b68df3789d6c0031a68b69c464`. Phase 2 범위는 brssl CLI 확인(1), 자격 증명 생성 도구(2), `tls_creds.h`와 공개 예제 헤더(3), 시험 프로필 ARM 빌드(4), 로컬 mTLS 정상·실패 시험(5), 기본 AARE 최종 회귀(6), 문서·커밋·푸시(7)다. 사용자가 AOA/AAP 정적 조사 부분을 제외하라고 명시했다.

| # | 작업 | 상태 | 비고 |
|---:|---|---|---|
| 1 | BearSSL 0.6 brssl 실제 CLI 옵션 확인 | DONE | 아래 8.1절, 소스 기준 확인 |
| 2 | 로컬 시험 자격 증명 생성 도구 구현 | DONE | `tools/generate_local_tls_creds.py`, OpenSSL CLI 기반 |
| 3 | `tls_creds.h` 및 공개 더미 예제 헤더 생성 | DONE | 생성 헤더는 Git 제외, 공개 예제는 선언 계약 유지 |
| 4 | 시험 프로필 ARM 빌드 | DONE | `build/local-tls-fixtures/ce-local-mtls-test/`, exit 0 |
| 5 | 로컬 mTLS 정상 및 실패 시험 | DONE | 정상 1건, 실패 2건, exit 0 |
| 6 | 기본 AARE 최종 회귀 시험 | DONE | 기본 빌드·단위 114개·ARM/API·import/export 통과 |
| 7 | 결과 문서 작성, 커밋 및 푸시 | DONE | 본 문서, 코드 커밋, 원격 푸시 완료 |

### 8.1 brssl CLI 옵션 확인 (단계 1)

실행 가능한 `brssl` 바이너리는 없고 이 환경에는 host C 컴파일러도 없다. 따라서 배포된 BearSSL 0.6 소스 자체를 읽어 실제 명령·옵션을 확인했다. 확인한 경로는 `F:\i30-gen2-android-auto\build\ce-tls-dependency\bearssl-0.6`이다.

| 근거 | 확인된 실제 옵션 |
|---|---|
| `tools/brssl.c:43-55` | 명령 `client`, `server`, `verify`, `skey`, `ta`, `chain`, `twrch`, `impl` |
| `tools/skey.c:511-544` | `brssl skey [options] file...`: `-q`, `-text`, `-C`, `-rawder`, `-rawpem`, `-pk8der`, `-pk8pem`, `-gen spec`, `-list` |
| `tools/skey.c:537-543` | `-gen` 키 스펙은 `rsa[:size[:pubexp]]` 또는 `ec[:curvename]`, RSA 기본 2048/3 |
| `tools/skey.c:138-151` | `-C`는 `RSA_P/Q/DP/DQ/IQ` 바이트 배열과 `br_rsa_private_key RSA`를 출력 |
| `tools/chain.c:54-63,124-143` | `brssl chain [-q] file...`는 `CERTn` DER 배열, `CHAIN[]`, `CHAIN_LEN`을 출력 |
| `tools/ta.c:156-165,90-154` | `brssl ta [-q] file...`는 `TAn_RSA_N/E`와 trust anchor 구조를 출력 |
| `tools/verify.c:146-149` | `brssl verify [options] file...` |

시험 자격 증명은 프로젝트의 기존 검증 경로와 맞추기 위해 OpenSSL CLI로 생성하되, C 헤더 바이트 배열 형식은 위 `brssl skey -C`, `brssl chain`, `brssl ta` 출력 규칙을 따른다. BearSSL의 `br_x509_knownkey`는 `src/x509/x509_knownkey.c:49-95`에서 인증서 내용을 무시하고 등록된 공개키만 반환하므로, 시험 프로필의 서버 검증은 고정 공개키 대조로 시험한다.

### 8.2 자격 증명 생성 도구와 헤더 (단계 2·3)

`tools/generate_local_tls_creds.py`를 추가했다. 이 도구는 지정한 OpenSSL CLI로 자체 서명 로컬 CA, 서버 키·인증서, 클라이언트 키·인증서, 오류 시험용 다른 서버 키·인증서와 거부 CA를 만든다. DER 개인키의 PKCS#1 정수 9개(version, n, e, d, p, q, dp, dq, iq)를 직접 파싱해 BearSSL 구조에 필요한 p/q/dp/dq/iq와 n 비트 길이를 얻고, `brssl chain`/`skey -C`/`ta`와 같은 12바이트 줄 C 배열로 헤더를 쓴다. 기본 출력은 `build/local-tls-fixtures/`와 `src/ce/tls_creds.h`이며, 기존 파일이 있으면 `--force` 없이는 덮어쓰지 않는다. 매니페스트에는 생성 시각, OpenSSL 버전, 키 크기, DER SHA-256만 기록하고 개인키 값은 넣지 않는다.

생성 명령과 결과:

```powershell
$py='C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe'
$ssl='C:\Program Files\Git\usr\bin\openssl.exe'
& $py -m py_compile tools/generate_local_tls_creds.py
& $py tools/generate_local_tls_creds.py --openssl $ssl --force
```

`py_compile`과 생성 모두 exit 0이었다. 첫 실행에서 PKCS#1 정수 개수를 7개로 읽어 `trailing data in RSA private key body`로 실패했고, 실제 필드가 version 뒤 8개임을 확인해 파서를 수정한 뒤 재실행해 통과했다. 생성 헤더는 12,229바이트이며 `I30_LOCAL_TEST_CREDS 1`, `I30_TEST_CLIENT_CHAIN_LEN 1U`, `I30_TEST_CLIENT_CHAIN`, `I30_TEST_CLIENT_KEY`, `I30_TEST_SERVER_KEY`를 정의한다. ARM GCC `-fsyntax-only -Wall -Wextra -Werror` 교차검사도 exit 0이었다.

생성된 DER 지문은 `build/local-tls-fixtures/manifest.json`에 있다: CA `71f0765f896523525ab8f843d10b0ac7e6e7a8f301084d504fea067607207b73`, server `1dacd712a7105f0f1c9fe27531cd3385bb6a3fd18154ae0f0101b10718a5d09b`, client `45215fe9087dadd7465ebe141a7710c5dbe0b394249e91c1e5cad719b10c264e`. 이 값들은 매 실행마다 달라지는 일회용 시험 자료다.

공개 예제 헤더 `src/ce/tls_creds.example.h`는 Phase 1 계약(가드, include, 매크로, 체인 길이, extern 선언)을 그대로 유지한다. 실제 개인키 바이트를 공개 예제에 넣지 않고, 생성 헤더만 `.gitignore`로 로컬에 보관한다. 따라서 커밋되는 공개 파일에는 자격 증명 값이 없다.

### 8.3 시험 프로필 ARM 빌드 (단계 4)

```powershell
& $py tools/build_ce_usb.py build/local-tls-fixtures/ce --compiler $cc --bearssl-source $bear --h264-source $h264 --local-mtls-test
```

첫 빌드는 `src/ce/ce_aa_tls.c:601:24: error: 'configure' defined but not used [-Werror=unused-function]`로 실패했다. 시험 프로필이 `configure_local_test()`만 호출하기 때문에 생긴 경고였고, `configure()` 본문을 바꾸지 않고 `I30_LOCAL_MTLS_TEST`일 때만 사용되지 않는 함수 속성을 붙이는 prototype을 추가해 해결했다. 다시 빌드해 exit 0이었고 로그는 `verification/local_mtls_build.log`다.

출력 경로는 지정한 `build/local-tls-fixtures/ce`가 아니라 `build/local-tls-fixtures/ce-local-mtls-test/`였고 기본 `build/tls-cred-refactor/ce/`는 덮어쓰지 않았다. `abi.json`의 세 산출물 모두 `local_mtls_test: true`이며 SHA-256은 `i30usb.dll` `1fc1e54d998653c06d60c847e03108d2413956da21f91871bff7ee1be379312c`, `i30aa.exe` `5314c4f97158eacf3cddaac653389545d31061a53ba052af104ade7a1f8558be`, `i30nav.dll` `1c0fda7e9976219c6a46ae414d7129fcc40409afb508800a4cdba77efc6674c7`다. 이 값은 이번 일회용 자격 증명에만 해당한다.

### 8.4 로컬 mTLS 정상·실패 시험 (단계 5)

`tools/emulate_ce_usb.py`에 `--local-mtls-test FIXTURE_DIR`를 추가했다. 이 옵션은 기본 `test_tls()`를 대체하고, 시험 프로필 binary의 `abi.json`과 SHA를 먼저 검증한 다음 생성된 CA/서버/클라이언트 자료로 OpenSSL 서버 컨텍스트를 만든다. 기본 CLI 동작은 옵션이 없으면 그대로다.

```powershell
& $py tools/emulate_ce_usb.py build/local-tls-fixtures/ce-local-mtls-test --tls-openssl $ssl --local-mtls-test build/local-tls-fixtures
```

중간 실패 세 건을 먼저 해결했다. 첫째, 기본 `UsbClient` 회귀 케이스가 시험 프로필 binary에서 `LocalAlloc` API double을 호출해 실패했다. 시험 프로필은 CA 파일 확인이 없어 인증 함수에 바로 진입하기 때문이며, 이 옵션일 때만 기본 USB 클라이언트 케이스를 건너뛰도록 수정했다. 둘째, 서비스 탐색 파서 `i30_receiver`의 경로가 없어 `ModuleNotFoundError`가 났고 `test_tls()`와 동일하게 `src`를 `sys.path`에 넣었다. 셋째, 잘못된 서버 공개키 시험이 초기화 문구만 찾아 실패했는데 실제로는 handshake 단계에서 `i30 CE TLS BearSSL error: 27`이 나와, 초기화·handshake BearSSL 오류를 모두 인정하도록 검증을 고쳤다.

최종 실행은 exit 0이었고 보고서는 `verification/local_mtls_test.json`, 전체 로그는 `verification/local_mtls_test.log`다.

| 시험 | 결과 | 근거 |
|---|---|---|
| 정상 로컬 mTLS | PASS | `i30 CE TLS profile: LOCAL_MTLS_TEST.`, TLS 1.2 `ECDHE-RSA-AES128-GCM-SHA256`, `AUTH_COMPLETE`, 서비스 탐색 완료, 정상 종료 |
| 고정 서버 공개키 사용 | PASS | 등록된 `I30_TEST_SERVER_KEY`로 ServerKeyExchange 서명 검증 성공 |
| 클라이언트 인증서 전송 | PASS | 서버가 받은 DER의 SHA-256이 생성 client DER과 일치, guest debug의 `sent leaf SHA-256`도 일치 |
| 인증 파일 의존성 제거 | PASS | guest 파일 맵에는 `i30-aare.opt`만 있었고 CA·client·key 파일 없이 성공 |
| 다른 서버 공개키 거부 | PASS | 인증 실패, `i30 CE TLS BearSSL error: 27` |
| 거부 CA에서 클라이언트 인증서 거부 | PASS | 인증 실패, guest가 fatal alert 48 수신 |

이 시험은 ARM PE를 Unicorn에서 실행한 것이며 실제 전화기·차량·Ethernet서버 시험이 아니다. `knownkey` 검증은 인증서 체인·hostname·날짜를 검사하지 않고 고정 공개키만 사용하므로, 이 결과는 Phase 1의 기본 AARE 인증 정책을 대체하지 않는다.

### 8.5 기본 AARE 최종 회귀 (단계 6)

기본 프로필은 생성 헤더가 없는 상태를 명시적으로 만들기 위해 `src/ce/tls_creds.h`를 임시로 옆으로 옮긴 뒤 빌드했고, 빌드 후 원래 위치로 복구했다.

```powershell
Move-Item src/ce/tls_creds.h build/local-tls-fixtures/tls_creds.h.saved
& $py tools/build_ce_usb.py build/tls-cred-refactor/final-ce --compiler $cc --bearssl-source $bear --h264-source $h264
# finally: Move-Item build/local-tls-fixtures/tls_creds.h.saved src/ce/tls_creds.h
& $py -m py_compile tools/build_ce_usb.py tools/emulate_ce_usb.py tools/generate_local_tls_creds.py
& $py -m unittest discover -s tests -v
& $py tools/emulate_ce_usb.py build/tls-cred-refactor/final-ce --tls-openssl $ssl --projection --stress-rounds 30 --navigation $nav
```

| 시험 | 결과 | 로그·근거 |
|---|---|---|
| 헤더 없는 기본 ARM 빌드 | PASS, exit 0 | `verification/final_default_build.log`, `build/tls-cred-refactor/final-ce/` |
| 세 도구 py_compile | PASS, exit 0 | `verification/final_py_compile.log` |
| 전체 단위 테스트 | PASS, 114개·실패 0·skipped 11 | `verification/final_unittest.log` |
| 기본 ARM/API 회귀 | PASS, exit 0 | `verification/final_arm_api_regression.json`, `.log` |
| 정상 AARE TLS | PASS, TLS 1.2 `ECDHE-RSA-AES128-GCM-SHA256`, `AUTH_COMPLETE` | `native_tls.mutual_tls`, `negotiated_cipher` |
| 인증 실패 거부 | PASS, wrong pin·bad client chain·key mismatch·fingerprint 유지 | `native_tls` |
| 서비스·영상·입력 | PASS, 발견 완료, H.264 첫 프레임, 15/24/30 fps 각 8 프레임, 30회 연결 체크포인트 [5,10,30], 터치 경로 | `native_tls.video`, `native_stress`, `stock_touch_route` |
| import/export | PASS | `final-ce/abi.json`과 기준 `F:\i30-gen2-android-auto\build\aare-only-v8-rebuild\ce\abi.json`의 세 산출물 import 이름 목록과 export 이름 목록 일치 |

기대값이나 테스트 코드는 이 단계에서 변경하지 않았다. 주소 값은 코드 배치에 따라 달라질 수 있으므로 비교는 import/export 이름 목록으로 했다.

### 8.6 Phase 2 파일·검증 요약

| 파일 | 변경 | Git 상태 |
|---|---|---|
| `tools/generate_local_tls_creds.py` | 추가: OpenSSL 기반 일회용 CA/서버/클라이언트 생성, PKCS#1 파싱, BearSSL 형식 C 헤더 출력 | 커밋 대상 |
| `src/ce/ce_aa_tls.c` | 시험 프로필에서만 기본 `configure()`의 unused 경고를 막는 prototype 추가 | 커밋 대상 |
| `tools/emulate_ce_usb.py` | `--local-mtls-test` 옵션과 정상·두 실패 시험 추가 | 커밋 대상 |
| `docs/testing/TLS_CREDENTIAL_REFACTOR_STATUS.md` | Phase 2 진행·결과·인계 기록 | 커밋 대상 |
| `src/ce/tls_creds.h` | 생성된 실제 일회용 키·인증서 배열 | `.gitignore`로 제외 |
| `build/local-tls-fixtures/` | PEM/DER/CSR/ext/manifest와 빌드 산출물 | `.gitignore`로 제외 |

`git -c safe.directory='*' diff --check`는 exit 0이었다. `git check-ignore`로 `src/ce/tls_creds.h`와 `build/local-tls-fixtures/server-key.pem`이 제외됨을 확인했다. 공개 예제 헤더와 생성 도구에는 RSA 바이트가 없고, 실제 개인키는 로컬 생성 헤더와 무시된 fixture directory에만 있다.

최종 코드 커밋과 푸시 SHA는 아래 인계 절에 기록한다. Phase 2 종료 시점에도 실폰·실차·펌웨어·에뮬레이터 재실행·기본 AARE 인증 정책 변경은 없다.

## 9. Phase 2 인계

- 단계 1~7 모두 완료.
- 로컬 시험 자격 증명은 일회용이며 재생성이 가능하다. 폐기 시 `src/ce/tls_creds.h`와 `build/local-tls-fixtures/`를 삭제하면 된다.
- `--local-mtls-test` 산출물은 생성 자격 증명과 함께만 의미가 있다. 자격 증명을 폐기하면 해당 binary도 재현용으로만 남긴다.
- 기본 AARE 프로필은 여전히 Enrolled CA/client/key와 pin 파일을 요구하며, USB/AOA/AAP/영상/입력/오디오 경로는 변경하지 않았다.
- 실제 전화기·차량 검증은 하지 않았다. 필요하면 별도 승인 후 기본 AARE 이미지로만 진행한다.

코드 커밋: `7fdafbe3cf8d44aaaf80e2fe05da2f398debe44e` (`feat: generate and verify local mTLS credentials`). 이 인계 기록은 별도 문서 커밋에 담는다. Phase 2는 여기서 종료하고, 추가 자격 증명 회전이나 실제 단말 시험은 하지 않는다.
