# AARE 전용 펌웨어 빌드·기본 검증 결과 — 2026-11-29

작업 카드: [AARE_BUILD_TASK](AARE_BUILD_TASK.md). 이 문서는 `2200e25`의 AARE 전용 CE 소스로 만든 별도 시험 이미지와 신규 바이너리의 빌드·검증 근거를 기록한다. 오래된 v8 바이너리 결과를 새 바이너리 결과로 대체하지 않았다.

## 1. 빌드 결과

기준: `feature/aare-auto-connect`, HEAD `2200e25` (`2200e250d8e00d383a3358e95fa6205ae85041ce`). 작업 시작 시 작업 트리는 clean이었고, 현재 문서/하네스 변경만 추적된다.

도구: Python 3.15.0b3 venv, Arm GNU Toolchain 14.2.1, BearSSL 0.6, h264bsd, Git OpenSSL. 디스크 여유는 시작 시 F 4.0 GB, E 67.1 GB였다.

빌드 명령 요약:

```powershell
$py='C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe'
$cc='C:\Users\Admin\AppData\Local\i30-phase5-tools\arm-gnu-14.2\bin\arm-none-eabi-gcc.exe'
& $py tools/build_ce_usb.py build/aare-only-v8-rebuild/ce --compiler $cc `
    --bearssl-source build/ce-tls-dependency/bearssl-0.6 `
    --h264-source build/ce-video-dependency/h264bsd
& $py tools/patch_gd13my_settings.py build/aare-only-v8-rebuild/navigation --compiler $cc --native-projection
& $py tools/patch_gd13my_display.py build/aare-only-v8-rebuild/display --compiler $cc
& $py tools/patch_gd13my_startup.py build/aare-only-v8-rebuild/uComH_New.exe --compiler $cc
& $py tools/build_gd13my_aa_lab.py `
    'C:\Users\Admin\AppData\Local\i30-gd13my\codex-auth-map-cache\gd13my-media-v2.img' `
    build/aare-only-v8-rebuild/gd13my-aare-only.img `
    --settings build/aare-only-v8-rebuild/ce/i30aa.exe `
    --usb-client build/aare-only-v8-rebuild/ce/i30usb.dll `
    --native-projection build/aare-only-v8-rebuild/ce/i30nav.dll `
    --navigation-patch build/aare-only-v8-rebuild/navigation `
    --stock-display build/aare-only-v8-rebuild/display `
    --startup-patch build/aare-only-v8-rebuild/uComH_New.exe `
    --compact --emulator-utc --aare-identity build/aare-tools/identity `
    --enable-usb-auto --enable-boot-auto
```

인증서는 기존 `build/aare-tools/identity`를 재사용했다. 새로 생성하지 않았고 개인키 내용은 문서에 기록하지 않았다.

### SHA-256

| 파일 | SHA-256 | 비고 |
|---|---|---|
| `build/aare-only-v8-rebuild/ce/i30usb.dll` | `1d484b9db03edeec184b064c76a1cae8344644877662a4797287d6ad66fdd8fa` | 이전 v8 `dc2e2934…`와 다름 |
| `build/aare-only-v8-rebuild/ce/i30nav.dll` | `a40b1a40cf3de72c41f7e7513ee349d14b34f6752b426e9a49b59dd3a292c33d` | 이전 v8 `bcd1ea83…`와 다름 |
| `build/aare-only-v8-rebuild/ce/i30aa.exe` | `f9aa3474adb8b2c364d0156273d788b0eb892031f292fa84f9579f25913fe9f5` | 이전 v8 `d9ffb37d…`와 다름 |
| `build/aare-only-v8-rebuild/navigation/GDdNavi.exe` | `70bfaddebf2c6a8a759b167889ed75323700aa35cc658d19184959bc2dc48df8` | v8 패치 결과와 동일 |
| `build/aare-only-v8-rebuild/uComH_New.exe` | `61bd27a793289ce59a940564eafcd4403b9b103c3993db243c34b2ab289c75a2` | v8 시작 패치와 동일 |
| `build/aare-only-v8-rebuild/gd13my-aare-only.img` | `4c79b4968cf9419b03cf7d567979a1d3bfbe37d66343969a903635b98b7dea05` | 269,484,032 bytes |

이미지 매니페스트 `build/aare-only-v8-rebuild/image.json`은 `tls_profile=aare`, `usb_connect=true`, `boot_wait=true`, `compact_diska=true`, `emulator_utc_offset=170360320`를 확인했다. 빌드 경고가 stdout에 섞여 들어간 것을 제거해 JSON 본문만 남겼고 이미지 내용은 변경하지 않았다.

새 이미지 실행 명령(별도 상태 DB):

```powershell
$env:I30_USB_DIAGNOSTICS='1'
& 'F:\i30-gen2-android-auto\tools\run_gd13my_phase78.ps1' `
  -UsbPort auto `
  -DiskPath 'C:\Users\Admin\AppData\Local\i30-gd13my\codex-auth-map-cache\gd13my-media-v2.img' `
  -StockProjectionImage 'F:\i30-gen2-android-auto\build\aare-only-v8-rebuild\gd13my-aare-only.img' `
  -Seconds 1800 -GuestClockMHz 4.5 -UsbClockMHz 12 -BootTrace -LivePng `
  -OutputDirectory 'F:\i30-gen2-android-auto\build\aare-only-v8-rebuild\live' `
  -StatePath 'F:\i30-gen2-android-auto\build\aare-only-v8-rebuild\live-aare-only-final.sqlite3'
```

로컬 실행 정책과 기본 DiskA 경로 문제 때문에 `build/aare-only-v8-rebuild/live/launch.ps1` 래퍼에서 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File`과 위 `-DiskPath`를 사용했다. `tools/run_gd13my_phase78.ps1` source는 변경하지 않았다.

## 2. 자동 시험 결과 (신규 바이너리)

실행 대상은 위 표의 신규 `i30usb.dll`/`i30nav.dll`/`i30aa.exe`다. 명령:

```powershell
$py='C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe'
$ssl='C:\Program Files\Git\usr\bin\openssl.exe'
& $py -m py_compile src/i30_receiver/usb_pc.py src/i30_receiver/usb_winusb.py tools/gd13my_usb_pc.py tools/emulate_ce_usb.py tools/verify_gd13my_virtual_phone.py tests/test_gd13my_projection.py
& $py -m unittest tests.test_gd13my_projection tests.test_phase2 -v
& $py tools/emulate_ce_usb.py build/aare-only-v8-rebuild/ce --tls-openssl $ssl `
    --projection --stress-rounds 30 `
    --navigation build/aare-only-v8-rebuild/navigation/GDdNavi.exe
```

결과: `py_compile` exit 0, 단위 시험 36/36 OK, ARM/API 종합 exit 0. 로그는 `build/aare-only-v8-rebuild/verification/` 아래 `py_compile.log`, `unittest-focused.log`, `arm-api-regression.json`, `arm-api-regression.stderr.log`에 있다.

| 작업 | 결과 | 근거 |
|---|---|---|
| AARE TLS 상호 인증 | PASS | TLS 1.2, `AUTH_COMPLETE`, `aare_profile`, `mutual_tls` |
| 잘못된 인증서·peer pin 거부 | PASS | `wrong_pin`, `bad_client_chain`, `client_chain`, `key_mismatch`, `aare_profile` |
| AAP 버전 협상 | PASS | `00030006000100010006`, `version-ok`, timeout/version-disconnect |
| 서비스 탐색 | PASS | `authenticated service discovery completed` |
| 영상 수신 | PASS | 15/24/30 fps 각각 8/8 ACK·paint, 첫 프레임, 잘못된 프레임 거부 |
| 터치 입력 | PASS | 스트레스 gesture 동일, `stock_touch_route` 11개 경로 |
| USB 분리·재연결 | PASS | 30회 attach 체크포인트, 5개 비정상 종료, live allocation 0 |
| 순정 UI 복귀 | PASS | 화면 양도/재개, 비포인터 억제, 화면 해제 |

_pass/fail_: 8 pass, 0 fail. 이상은 ARM/API 시험이며 실폰·실차 성능이 아니다.

### 시험 하네스 수정

AARE 전용 정리 후 하네스가 구 경로/구 자격증명 이름을 가정해 실패한 단순 문제를 수정했다. 제품 코드·인증서·TLS 방식·AOA 식별자는 변경하지 않았다.

- `tools/emulate_ce_usb.py:1320`: 소유자 시나리오에서 AARE CA 경로 허용.
- `tools/emulate_ce_usb.py:1549`, `:1718`: 스트레스·연속 영상 픽스처를 AARE 자격증명과 pin으로 교체.
- `tools/verify_gd13my_virtual_phone.py:16`, `:718`: 임시 인증서에 맞는 AARE pin 기록, 압축 FAT 기존 체인 회피를 위해 disposable 이미지에서 AARE 파일 선제거.
- `tools/verify_gd13my_virtual_phone.py:414`, `:771`: 부팅 자동 경로에서도 NAVIMENU 하드키를 눌러 순정 지도를 전면화하고, 투 실행 런처 터치만 생략. 잘못 보고되던 USB 클록 값도 수정.
- `tools/verify_gd13my_virtual_phone.py:448`, `:826`: 네이티브 재연결 시 분리/재연결 판정을 active scanout 픽셀 색상 대신 UART 첫 프레임과 phone ACK로 판정. 투사 창이 순정 지도 위에 있어 active layer가 순정일 수 있다.
- `tools/verify_gd13my_virtual_phone.py:539`, `:570`: 모든 스트리밍 사이클에서 동일한 터치 제스처를 보내고 코너 좌표 검사 인덱스를 실제 down 순서에 맞췄다.

## 3. 에뮬레이터·실폰 시험

### 3.1 실폰 (신규 이미지·신규 바이너리)

별도 상태 DB `build/aare-only-v8-rebuild/live-aare-only-final.sqlite3`와 신규 이미지 `gd13my-aare-only.img`로 뷰어를 1800초 실행한 뒤 정상 종료했다. 사용자에게 한 번 질문했고 응답은 진행 `가능`, 범위 `연결/영상만`이었다. 로그 접미사 `gd13my-window-20261129-135100-529015`에서 다음을 확인했다.

| 항목 | 결과 | 로그 근거 |
|---|---|---|
| AOA/WinUSB 직접 경로 | PASS | `device_opened ... vendor=18d1 product=2d01 accessory=True`, `accessory_claimed ... transport=winusb-direct`, `first_bulk_out_ok` |
| AAP 버전 협상 | PASS | `version_response address=22 endpoint=0x81 hex=000300080002000100070000` |
| TLS 상호 인증 | PASS | `negotiated version 771`, cipher 49199, 수신 leaf SHA-256 == `expected phone leaf SHA-256`, `TLS 1.2 authenticated`, `AUTH_COMPLETE` |
| 서비스 탐색·영상 | PASS | `authenticated service discovery completed`, `video channel opened`, `H.264 video stream started`, `projection frame presented` |
| Google AA `통신 오류 16` | 사용자 확인 `표시되지 않음` | 화면 직접 판독 진술, 도구 관측 아님 |

이전 로그의 `control_failed ... request=03`과 `[Errno 32] Pipe error [libusb=-9 errno=32 native=unavailable]`는 이번 세션에도 나타났지만 `winusb-direct` AOA bulk 경로와 첫 프레임을 막지 않았다. 이 메시지만으로 실패를 단정하지 않는다. 초기 cycle의 `native=121`과 `TxCSR_H_Error at EP 1, clear it` 소유권은 UNKNOWN이다. 별도 상태 DB `live-aare-only-final.sqlite3`는 16,384 bytes, SHA-256 `d539c4543308f4f0680fe263ad61b407582ecb111a30d91c2da97a286c746030`이며 로컬에만 보존한다.

### 3.2 가상폰

- `verification/virtual-menu-replug`: 240초 실행은 시간 제한, 1800초 재실행도 `stop=time_limit`. 순정 내비·메뉴·동의, 표시 게시자, native Z-order, 상호 TLS, 서비스 탐색, 첫 프레임, media ACK 1개는 확인. 자동 투사가 메뉴 터치보다 먼저 첫 프레임을 만들면서 `projection_tap_sent=false`, 분리/재연결 단계에는 진입하지 않았다.
- 최초 `verification/virtual-auto-replug`: 하네스가 NAVIMENU 하드키를 생략해 순정 지도가 전면화되지 않았고 `stop=guest_idle`, USB/TLS/영상 지표가 모두 false였다. 제품 결함이 아니라 시나리오 하네스 문제로 판단해 위 하네스 수정을 적용했다.
- `verification/virtual-auto-replug-2`: 하드키 수정 후 자동 투사·TLS·첫 프레임까지 도달했으나 픽셀 색상 기반 분리 트리거가 발동하지 않았고 셸 오류로 최종 JSON이 남지 않았다. 분리 판정을 UART 첫 프레임+ACK 기준으로 바꿨다.
- `verification/virtual-auto-replug-3`: **PASS**, exit 0, `stop=guest_stopped`, 183.775초. `boot_auto`, `stock_navigation`, `stock_menu`, `stock_consent`, `stock_display_publisher`, `native_z_order`, 초기/재연결 `mutual_tls`, 서비스 탐색, 첫 프레임, `cable_detached`, `display_released`, `replug_media_acks=1`를 확인했다. LCD 샘플은 분리 전 `[255,0,198]×3`, 재연결 후 `[0,255,0]×3`로 바뀌었다. 재연결 시 TLS 1.2와 `AUTH_COMPLETE`가 다시 기록됐다.
- `verification/virtual-stream-camera` (1차): exit 1. 세션 1은 30/30 프레임 ACK, 세션 2·3은 4/4 ACK, 세션마다 TLS·서비스·표시 해제를 확인. `camera-preempted` → `camera-returned`(터치 억제) → 최종 `stock-menu-after-close`도 확인. 실패는 `touch_cases_passed`가 세션 1·3에서 false였기 때문이며, 코너 좌표 검사 인덱스 오류와 세션 3에서 터치를 보내지 않은 하네스 조건이 원인이다. 제품 결함 증거는 없다.
- `verification/virtual-stream-camera-2`, `-3`: 모두 `Shell.NotFoundError`로 부팅 직후 종료, 유효 결과 없음. 반복 재시도하지 않고 제품 결함 근거가 없는 미확정 항목으로 종료.
- 스트리밍 통합 판정: 1차 로그에서 30/30·4/4 프레임 ACK, 재연결 3회, 카메라 선점/터치 억제/복귀, 최종 순정 지도 복귀를 확인. 자동 `touch_cases_passed`는 하네스 인덱스 오류로 실패했고 수정 후 재실행은 셸 오류로 미확정이라 최종 PASS로 승격하지 않는다.

### 3.3 판정 요약

| 범위 | pass/fail | 비고 |
|---|---|---|
| ARM/API 신규 바이너리 | 8 pass / 0 fail | TLS, 거부, 버전, 탐색, 영상, 터치, 재연결, 순정 복귀 |
| 단위 시험 | 36 pass / 0 fail | `tests.test_gd13my_projection`, `tests.test_phase2` |
| 가상폰 자동 재연결 | 1 pass / 0 fail | `virtual-auto-replug-3`, 분리→재연결→재인증→첫 프레임 |
| 가상폰 스트리밍/카메라 | 자동 판정 미확정 | 제품 로그는 관측 PASS, runner exit 1은 하네스 오류, 재실행은 셸 오류 |
| 실폰 연결·첫 프레임 | PASS | 신규 이미지·신규 바이너리, 사용자 범위 `연결/영상만` |

## 4. 미확인·제한

- 실폰 범위는 사용자 응답으로 `연결/영상만`으로 제한했다. 터치·분리·재연결·시동 재시작·후방 기어는 미확인이다.
- Google Android Auto `통신 오류 16`은 사용자가 휴대전화 화면에서 `표시되지 않음`이라고 확인했다. 도구 직접 관측은 아니며 정확한 오류 의미는 여전히 UNKNOWN이다.
- `native=121`과 `TxCSR_H_Error at EP 1, clear it`의 소유권은 이전과 같이 UNKNOWN이다.
- 가상폰 스트리밍/카메라 통합 시험의 자동 `touch_cases_passed`는 하네스 오류와 셸 오류로 최종 PASS가 아니다. 제품 동작 로그는 관측됐지만 자동 판정으로 승격하지 않는다.
- 실차 측정은 하지 않았다. 사용자가 닫은 실폰/뷰어는 재실행하지 않았고 추가 재연결도 요청하지 않았다.

## 5. Codex 인계

- 기준 브랜치/HEAD: `feature/aare-auto-connect`, `2200e25`. 새 이미지와 바이너리는 `build/aare-only-v8-rebuild/`에 로컬 보존.
- 신규 바이너리 해시와 빌드 명령은 1절 참조. 인증서는 `build/aare-tools/identity`를 재사용했고 개인키·이미지·상태 DB는 커밋하지 않는다.
- ARM/API·단위·가상폰 자동 재연결·실폰 첫 프레임은 위 표가 최종 판정이다. 스트리밍 카메라 자동 판정은 미확정으로 유지한다.
- 실폰 미확인 항목(터치, 분리→순정, 재연결, 시동 OFF→ON, 후방 기어)은 사용자가 범위를 제외했으므로 다음 세션에서 사용자 승인 없이 다시 시도하지 않는다.
- 하네스 수정은 `tools/emulate_ce_usb.py`, `tools/verify_gd13my_virtual_phone.py` 두 파일에만 있다.제품 코드·AOA 식별자·TLS 방식·인증서는 변경하지 않았다.
- 다음 작업은 기존 로드맵(순정 지도 자원, UYVY/DSP 판별)으로 넘어간다. `통신 오류 16` 의미 규명은 별도 승인 사항이다.

## 6. 커밋

검증 문서와 하네스 수정 커밋: `f1d636507cd2b575e6df9566888626a644e56f72` (`docs: verify AARE-only firmware rebuild and harness fixes`), `feature/aare-auto-connect`에 푸시 완료. 이미지·인증서·개인키·상태 DB·큰 로그는 커밋하지 않았다.
