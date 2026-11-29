# AARE 전용 수신기 코드 정리 — 2026-11-29

이 문서는 실폰 연결 복구 커밋 `876f3c6` 이후의 **소스 수준** AARE 전용 정리를 기록한다. 게스트 이미지, 인증서, AOA 신원, winusb-direct 수정은 변경하지 않는다.

## 1. 조사 결과

`src/i30_receiver`, `src/ce`, `tools`, `tests`에서 Google Android Auto 앱 제어 또는 강제 종료 분기를 검색했다.

- `com.google.android.projection.gearhead`, `gearhead`, `force-stop`, `pm disable` 등 앱 제어 코드는 발견되지 않았다.
- `google.protobuf` namespace, H.264 baseline profile, PE certificate inspection, 컴파일러 instrumentation은 Google AA 인증 프로파일이 아니다.
- 실질적인 비-AARE 프로파일은 `ce_aa_tls.c`의 레거시 `i30-ca*`/`i30-client*`/`i30-peer*` 선택기와 `ce_aa_usb_settings.c`의 레거시 CA gate였다.
- v8 실폰 성공 이미지는 `i30-aare.opt=1`, `tls_profile=aare`로 AARE 인증서를 사용한다. [AARE 자동 연결 상태](AARE_AUTO_CONNECT_STATUS.md).

따라서 "Google AA 전용 인증 프로파일 제거"는 실제로 존재하지 않는 앱 제어 분기를 삭제하는 것이 아니라, **AARE가 아닌 레거시 인증 자료를 선택하던 호환 분기를 제거**하는 것으로 해석했다.

## 2. 변경 내용

| 파일 | 변경 |
|---|---|
| `src/ce/ce_aa_tls.c` | `configure()`가 AARE pin/client/key 파일만 읽는다. `i30_ce_authenticate()`는 `i30-aare-ca.der`/`.pem`만 연다. marker에 따른 레거시 credential 선택과 hostname 검사 분기를 제거했다. 미신뢰 인증서 알림은 AARE 경로에서 항상 전송한다. 사용하지 않는 `GetFileAttributesW` 선언을 제거했다. |
| `src/ce/ce_aa_usb_settings.c` | 순정 메뉴에서 projection을 시작할 때 레거시 `i30-ca.*` 대신 `i30-aare-ca.der`/`.pem` 존재를 확인한다. |
| `src/ce/ce_aa_native_display.cpp` | `status_text()`의 AARE/레거시 문구 분기를 제거하고 AARE 문구만 유지했다. AARE 안내 화면과 순정 메뉴 진입 경로는 유지한다. |
| `tools/emulate_ce_usb.py` | 가상폰 TLS regression이 레거시 fixture 이름으로 케이스를 구성하지만, 실제 guest가 읽는 AARE 파일 이름으로 자동 매핑하도록 wrapper를 추가했다. hostname mismatch 케이스는 AARE pin mismatch 케이스로 바꿨다. |
| `tools/verify_gd13my_virtual_phone.py` | 일회성 가상폰 이미지에 임시 인증서를 AARE 파일 이름으로 기록하고 `i30-aare.opt`를 유지한다. |

유지한 것: winusb-direct host 수정, `18d1:2d01` AOA 식별자와 기본 manufacturer/model/version, TLS 1.2 상호인증과 AUTH_COMPLETE, 암호화된 discovery, H.264 영상, 입력 큐, 순정 UI 메뉴 진입, 기존 인증서 파일 내용.

## 3. 검증

```powershell
$py='C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe'
& $py -m py_compile tools/emulate_ce_usb.py tools/verify_gd13my_virtual_phone.py tests/test_gd13my_projection.py
& $py -m unittest tests.test_gd13my_projection tests.test_phase2
$env:PYTHONPATH='src;tools'
& $py -c "import sys; from pathlib import Path; sys.path.insert(0,'tools'); from emulate_ce_usb import test_tls; test_tls(Path('build/gd13my-aa-autostart-v8/ce/i30usb.dll'), 'C:\Program Files\Git\usr\bin\openssl.exe')"
git diff --check
```

- `py_compile`: exit 0
- focused 36 tests: OK
- `emulate_ce_usb.test_tls`: exit 0 against the existing v8 `i30usb.dll` (`DC2E2934…`). `mutual_tls`, `aare_profile`, `wrong_pin`, `client_chain`, `der_validity`, `tls_alert` 등 전체 항목 통과. 이 시험은 재빌드 전 바이너리에 fixture 매핑을 적용한 검증이다.
- `git diff --check`: LF→CRLF 경고만 존재

## 4. 한계

- CE 소스 변경은 **소스 정리**다. 검증된 실폰 성공 이미지는 재빌드하지 않았고 인증서도 재발급하지 않았다. 따라서 새 CE 바이너리의 실폰 동작은 이 문서에서 VERIFIED가 아니다.
- 가상폰 TLS regression은 기존 v8 DLL에 대해 실행했지만, 전체 가상폰 부팅 시험은 실행하지 않았다. 전체 빌드와 불필요한 반복 시험 금지 조건을 따른다.
- 레거시 `i30-ca.*`/`i30-client.*` 수동 워크플로는 더 이상 지원하지 않는다. 필요하면 별도 명세와 재검증 후 다시 검토한다.
- Google AA `통신 오류 16`의 정확한 의미와 휴대전화 화면 독립 확인은 여전히 UNKNOWN이다.
