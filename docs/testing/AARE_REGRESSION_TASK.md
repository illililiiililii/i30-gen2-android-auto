# AARE 실폰 연결 회귀 복구 작업 카드 — 컨텍스트 압축 대응

이 문서는 컨텍스트 압축이 여러 차례 발생한 뒤에도 작업 목표와 현재 상태를 복원하기 위한 단일 진입점이다. 각 단계가 끝나면 이 문서를 먼저 갱신한다. 기존 조사를 반복하거나 목표를 축소하지 않는다.

## 1. 전체 작업 목표

GD13MY 순정 WinCE 내비에서 실폰 USB AOA/AAP를 통해 AARE 투사 및 자동 연결·재연결을 복구한다. 목표는 Google AA 인증을 새로 만드는 것이 아니라, 과거 검증된 AARE 경로를 현재 코드/환경에서 다시 동작하게 만드는 것이다.

1. OpenCode 투입 이전 GPT의 실제 연결 성공 커밋과 실행 환경을 특정한다.
2. 당시 펌웨어, 에뮬레이터, 호스트 USB 코드, 외부 의존성을 전체 복원한다.
3. 과거 정상 환경과 현재 환경을 교차 비교한다.
4. OpenCode 투입 이후 회귀 발생 여부와 원인을 특정한다.
5. 현재 코드에서 최소 수정으로 실폰 연결을 복구한다.
6. 연결 복구 이후 AARE 전용 수신기로 코드를 정리한다.
7. Google AA 전용 인증 프로파일과 불필요한 호환 분기를 제거한다.
8. AARE에 필요한 AOA/AAP/TLS/영상/입력 및 순정 UI 통합 기능을 유지한다.
9. 자동 연결, 재연결, Google AA 오류 화면 발생 여부를 검증한다.
10. 결과를 문서화하고 GitHub에 커밋·푸시한다.

## 2. 완료 조건

- 실폰이 normal `04e8:6860`에서 AOA `18d1:2d01`로 재열거된 뒤 첫 AAP Version Request/Response가 성공한다.
- TLS가 상호 완료되고 `AUTH_COMPLETE`, discovery, 첫 영상 프레임이 순정 800×480 화면에서 확인된다.
- AARE 터치/입력과 순정 내비 복귀, 분리 후 재연결이 같은 세션에서 확인된다.
- Google AA `통신 오류 16`이 새 세션에서 발생하지 않거나, 발생 조건이 명시적으로 기록된다.
- 회귀 원인이 VERIFIED / INFERRED / UNKNOWN으로 구분돼 문서화된다.
- 최소 수정은 focused test와 `git diff --check`를 통과한다.
- AARE 전용 정리는 복구 확인 후 **별도 커밋**으로 수행한다.
- 결과와 로그 경로가 문서화되고 `feature/aare-auto-connect`에 커밋·푸시된다. `main` 병합은 하지 않는다.

## 3. 현재 진행 단계 (2026-11-29)

| 단계 | 상태 | 비고 |
|---|---|---|
| 1. 과거 성공 커밋/환경 특정 | VERIFIED 후보 / 경계 UNKNOWN | 실폰 소스 `f004f6f`, 증거 `726f640`. 첫 OpenCode 문서 커밋 `47e02e3` 이전의 완전한 실폰 성공은 문서상 없음 |
| 2. 과거 환경 복원 | 대부분 VERIFIED | `f004f6f` worktree, v8 이미지, decoder, venv/dependency hash 확인 |
| 3. 과거/현재 교차 비교 | VERIFIED | Test A에서 동일 pre-TLS 실패 재현, 수정 후 같은 폰/호스트에서 성공 |
| 4. 회귀 원인 특정 | VERIFIED 1차 원인 | libusb composite interface misbinding. 후속 `native=121` 소유권은 UNKNOWN |
| 5. 최소 수정 적용·실폰 복구 | VERIFIED | winusb-direct 분기, AAP Version Response → TLS → `AUTH_COMPLETE` → 첫 프레임 |
| 6~8. AARE 전용 정리 | 소스 정리 완료 | 레거시 인증 프로파일/CA gate/UI 문구 분기 제거. 기존 v8 DLL로 TLS 회귀 통과. CE 이미지 재빌드는 하지 않음 |
| 9. 자동/재연결/오류 화면 검증 | 부분 VERIFIED | 부팅 자동 연결, 물리 재연결 시작, 세션 내 재연결 cycle 확인. 터치와 휴대전화 오류 화면 독립 확인은 UNKNOWN |
| 10. 문서화/커밋/푸시 | 커밋 완료 | `876f3c6` 복구 커밋과 AARE 정리 커밋을 분리해 커밋·푸시 |

## 4. 확인된 원인과 증거

### VERIFIED

- Test A(`f004f6f` 소스 + host-only diagnostics)는 순정 내비까지 부팅했고 `MAIN mode ACK from APP`, `CMAP::OnHardKey_NAVIMENU()`를 기록했다. AOA 재열거 후 첫 bulk OUT `0x01`에서 `libusb=-1`, errno `5`로 실패했다.
- 실패 descriptor는 `63 B`이고 interface 0 `ff/ff/00`(`0x81`, `0x01`)와 interface 1 `ff/42/01`(ADB)를 포함한다.
- `LIBUSB_DEBUG=4`: AOA GUID `{C3516FF6-...}`와 ADB GUID `{F72FE0D4-...}`를 모두 찾고, 두 interface 모두 interface 번호 읽기에 실패해 `interface[0]`에 기록된다. 마지막에 열거된 ADB 경로가 AOA 경로를 덮어쓴다. `winusbx_submit_bulk_transfer`는 endpoint `0x01`을 interface 0으로 매칭한 뒤 `errcode 87, length 0`을 기록했다.
- 같은 AOA 경로를 직접 `CreateFileW` + `WinUsb_Initialize`로 열어 `QueryPipe` confirmed endpoints `0x81`/`0x01`, `WritePipe` 10바이트 성공.
- SetupAPI로 present AOA interface 경로를 찾고, 기존 libusb 핸들과 동시에 열어 pipe table을 확인했다.
- winusb-direct 수정 후 실폰 로그에 `accessory_claimed ... transport=winusb-direct`가 기록되고 `errcode 87`은 사라졌다.
- 첫 winusb-direct 재검증의 bulk OUT는 `native=121` timeout으로 바뀌었다. **이 코드만으로 폰 측 결함이라고 확정하지 않는다.**

### INFERRED

- 과거 성공 `55 B` descriptor에는 위 ADB interface가 없었고 현재 `63 B`에는 존재한다. 원본 `55 B` payload가 없으므로 descriptor 길이 자체의 인과는 추론 단계다.
- winusb-direct 수정은 호스트가 올바른 AOA interface를 사용하도록 하는 cause-specific 최소 수정이다. 남은 `native=121`은 phone 수신 상태, WinUSB pipe policy/overlapped 설정, 또는 세션 상태 등 여러 원인이 있을 수 있다.

### UNKNOWN

- Google AA `통신 오류 16`의 정확한 내부 의미.
- 과거 성공 세션의 원본 `55 B` descriptor HEX와 정확한 폰 모델/OS 버전.
- `native=121`의 실제 소유권(폰 측 vs 호스트 전송 설정).
- 실차 성능 및 실제 차량 설치 결과.

## 5. 과거 성공 커밋/환경 후보

- 실폰 소스 기준 후보: `f004f6f3f2949f55956ce16d3c8b2bba1fb5fed7`
- 증거 포함 커밋: `726f6409e8f843250d7628752627b58e4dbf31f8`
- 새 진단 이전 HEAD: `b88ece708c3e2e490904337039d1c562fa13e231`
- `b912009113ee52dd7023c10c0195712fe5ecf621`은 **가상폰 autostart**만 VERIFIED. 실폰 성공 근거로 쓰지 않는다.
- 'OpenCode 투입 이전'을 `47e02e32b61a6d95b8eb4f875965bff40d763439` 이전으로 정의하면 완전한 실폰 성공 증거는 그 이후(2026-11-26/27)에 있다. 경계 정의와 커밋 날짜는 재검증 대상이다.
- 복원 worktree: `F:\i30-regression\past-normal-f004f6f`
- 복원 환경 기록: `docs/testing/PAST_NORMAL_ENVIRONMENT_RESTORE_20261129.md`
- decoder `wincedecompr.py` SHA-256: `42693BA5E756F664D2405BDAA2F6F9BC5671B5956439AEED581C8E7E89F2E72D`
- v8 이미지, 커널, `GDdNavi.exe`, state DB hash 일치 확인됨. 상세는 복원 문서 참조.

## 6. 수정 파일 및 변경 사항

| 파일 | 변경 |
|---|---|
| `src/i30_receiver/usb_winusb.py` | 신규. SetupAPI로 present AOA WinUSB 경로 열거, `CreateFileW`/`WinUsb_Initialize`/`QueryPipe`로 AOA endpoint 확인, `ReadPipe`/`WritePipe`를 PyUSB `device.read`/`write` seam으로 제공, native 오류 코드 보존 |
| `src/i30_receiver/usb_pc.py` | Windows + AOA config에 interface 0 외 `ff/42` ADB가 있을 때만 direct AOA handle 사용. 이 경우 libusb `claim_interface` 생략. 단일 interface/비-Windows는 기존 libusb 경로 유지. `UsbLink`가 direct handle 소유 시 자기 `close()` 호출 |
| `tools/gd13my_usb_pc.py` | 진단 로그에 `transport=winusb-direct|libusb`와 native error code 추가. 동작 분기 자체는 변경 없음 |
| `tests/test_gd13my_projection.py` | ADB interface 판별, direct handle 선택/claim 생략, 기존 libusb 경로 유지 테스트 추가 |
| `docs/testing/USB_WINUSB_INTERFACE_BINDING_FIX_20261129.md` | 호스트 바인딩 진단과 최소 수정 기록 |
| `docs/PROJECT_STATUS.md`, `docs/NEXT_TASKS.md`, `docs/HANDOFF.md` | 현재 상태/다음 작업 반영 (최종 갱신 필요) |
| `docs/testing/AARE_REGRESSION_TASK.md` | 본 작업 카드 |

변경하지 않은 것: 게스트 이미지, 펌웨어, 드라이버, AOA manufacturer/model/description/version, 인증서, APK, Google AA 설정, boot로더/파티션/MICOM.

## 7. 시험 결과 및 로그 경로

### 과거 환경 재현

- `build/regression-cross/A/live/A-usb-host-final.log`
- `build/regression-cross/A/live/A-serial-final.log`
- 결과: 순정 UI readiness 후 첫 bulk OUT `libusb=-1`, errno `5`, `errcode 87`.

### 호스트 진단

- `C:\Users\Admin\AppData\Local\Temp\opencode\pyusb-write-probe-debug.log`
- `C:\Users\Admin\AppData\Local\Temp\opencode\winusb-direct-probe-corrected.log`
- `C:\Users\Admin\AppData\Local\Temp\opencode\aoa-interface-enum.log`
- `C:\Users\Admin\AppData\Local\Temp\opencode\winusb-concurrent-probe.log`
- `C:\Users\Admin\AppData\Local\Temp\opencode\open-aoa-bulk-handle.log`

### winusb-direct 첫 재검증

- `build/winusb-fix-20261129/live/winusb-fix-usb-host-first.log`
- `build/winusb-fix-20261129/live/winusb-fix-serial-first.log`
- 원본: `build/winusb-fix-20261129/live/gd13my-window-20261129-112118-826811.*`
- 결과: `transport=winusb-direct`, descriptor `63 B`, `first_bulk_out_start endpoint=0x01 length=10`, `first_bulk_out_failed ... native=121`.
- 주의: native=121은 아직 소유권 미확정. 재연결 전 AOA 오류 상태 세션이었음.

### winusb-direct 재연결 후 재검증 (live2, 2026-11-29 11:38 시작)

사용자가 물리 USB를 분리/재연결한 뒤 normal `04e8:6860`에서 세션을 시작했다.

- 로그: `build/winusb-fix-20261129/live2/gd13my-window-20261129-113840-713932.*`
- normal descriptor `136 B` → AOA START → AOA descriptor `63 B` 재열거 VERIFIED.
- `accessory_claimed address=10 interface=0 config=1 bulk_in=0x81 bulk_out=0x01 transport=winusb-direct` VERIFIED.
- `first_bulk_out_start ... length=10` → `first_bulk_out_ok ... written=10` VERIFIED.
- `version_response ... hex=000300080002000100070000` VERIFIED. 과거 성공 세션과 동일한 AAP Version Response다.
- 초기 사이클에서는 `TxCSR_H_Error at EP 1, clear it` → `i30 CE TLS USB write interrupted`로 TLS가 끊기고 `native=121`이 재현됐다. 이는 호스트 WinUSB 잘못된 바인딩과 별개의 후속 증상이며 아직 단일 원인으로 확정하지 않는다.
- 이후 cycle에서 serial log에 `TLS 1.2 authenticated`, `Android Auto AUTH_COMPLETE sent`, `encrypted service discovery request received`, `authenticated service discovery completed`, `video channel opened`, `H.264 video stream started`, `projection frame presented`가 모두 기록됐다. VERIFIED.
- 화면 캡처 `gd13my-window-20261129-113840-713932.png`(11:47:42)에 투사 화면이 존재한다. AARE 첫 프레임까지 실폰 연결 복구 VERIFIED.
- Google AA `통신 오류 16` 문구는 이번 세션 로그에 나타나지 않았다. 다만 휴대전화 화면 자체를 직접 재확인한 것은 아니므로 이 문구의 부재는 로그 기준 UNKNOWN으로 구분한다.

### focused test

```powershell
$py='C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe'
& $py -m py_compile src/i30_receiver/usb_pc.py src/i30_receiver/usb_winusb.py tools/gd13my_usb_pc.py tests/test_gd13my_projection.py
& $py -m unittest tests.test_gd13my_projection tests.test_phase2
git diff --check
```

- `py_compile`: exit 0
- 36 tests: OK
- `git diff --check`: LF→CRLF 경고만 존재

## 8. 남은 작업

1. 복구 수정과 실폰 증거는 `876f3c6`으로 커밋·푸시했다. AARE 전용 정리는 별도 커밋으로 분리했다.
2. AARE 전용 정리 범위를 코드 근거로 확정했다. Google AA 앱 제어 분기는 없었고, 레거시 인증 선택기·CA gate·UI 문구 분기만 제거했다. AARE AOA/AAP/TLS/영상/입력과 순정 UI 통합 경로는 유지했다.
3. 입력 경로는 이번 세션에서 결정적 터치 로그를 얻지 못했다. 필요하면 기존 실폰 터치 절차를 재사용해 한 번만 확인하고, 아니면 UNKNOWN으로 명시한다.
4. Google AA `통신 오류 16`은 이번 세션 로그에 없었지만 휴대전화 화면을 독립 확인하지 못했다. 사용자에게 한 번만 확인을 요청하거나 UNKNOWN으로 유지한다.
5. `native=121` 초기 cycle의 소유권은 여전히 UNKNOWN이다. 추가 변형 시험 없이 호스트 전송 설정 근거만 문서화한다.
6. 최종 문서 갱신, focused test, 커밋, 푸시. `main` 병합 금지.

## 9. 다음 실행할 작업

실폰 복구 커밋 `876f3c6`과 AARE 전용 정리 커밋을 분리해 커밋·푸시했다. 남은 순서:

1. 필요 시 사용자에게 휴대전화에 `통신 오류 16`이 남아 있는지 한 번만 확인을 요청한다. 응답이 없으면 UNKNOWN으로 유지한다.
2. 입력 경로 결정적 로그는 이번 세션에서 얻지 못했다. 기존 AARE 터치 절차를 재사용할지 여부는 별도 판단으로 남긴다.
3. CE 소스 정리 이후 이미지 재빌드와 실폰 재검증은 별도 승인 사항이다. B/C/D 변형은 계속 실행하지 않는다.

## 10. 작업 제한 사항

- 사용자가 직접 닫은 창 재실행 금지. 현재 에이전트가 종료한 시험 세션은 필요한 경우 새로 실행 가능.
- Google AA 강제 종료·비활성화·설정 변경 금지.
- 앱 데이터 삭제 금지.
- 근거 없는 AOA 식별자 변경 금지. manufacturer 후보는 빌드만 하고 보류.
- 인증서 변경 및 전용 APK 개발 보류.
- 불필요한 반복 시험과 전체 빌드 금지. B/C/D는 1차 실폰 실패 후 실행하지 않는다.
- 실제 내비게이션 기록 금지.
- `main` 병합 금지.
- 개인키, APK 원본, 대용량 로그, 펌웨어 이미지, state DB GitHub 업로드 금지.
- native 오류 하나로 폰 측을 단정하지 않는다. 실폰+에뮬레이터 결과를 실차 성능으로 확장하지 않는다.

## 11. 컨텍스트 복원 규칙

컨텍스트 압축이 발생하면 가장 먼저 이 문서를 다시 읽고 현재 상태를 확인한다. 커밋/브랜치/git status를 재확인한 뒤 "다음 실행할 작업"부터 이어간다. 목표를 임의로 축소하거나 기존 조사를 반복하지 않는다.
