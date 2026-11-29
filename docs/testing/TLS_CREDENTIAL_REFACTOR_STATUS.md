# TLS 자격 증명 분리 리팩터 상태 — Phase 1

작성 시점: 2026-11-29. 이 문서는 Phase 1 진행 상태의 단일 진입점이다. 컨텍스트 압축 이후에는 이 문스를 먼저 다시 읽고 작업을 재개한다. Phase 1에서는 실제 시험 자격 증명 생성과 mTLS 연결 시험을 수행하지 않는다.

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
