# GD13MY AARE 전용 펌웨어 빌드 및 기본 검증 작업 카드

작성: 2026-11-29. 이 문서는 현재 지시서의 범위·완료 조건·제한을 작업 전에 고정하기 위한 단일 진입점이다. 각 단계 완료 시 상태를 갱신한다. 컨텍스트 압축 이후에는 이 문서를 다시 읽는다.

## 1. 목표와 기준

- 현재 `feature/aare-auto-connect` 브랜치의 구현을 실제 사용 가능한 AARE 전용 펌웨어 이미지로 준비하고 기존 기능을 검증한다.
- 새 기능 설계나 복잡한 문제 해결이 아니다. 이미 구현된 코드를 빌드·검증·문서화하는 작업이다.
- 기준 커밋: USB 복구 `876f3c6`, AARE 전용 코드 정리 `2200e25`. 작업 시작 시 HEAD와 작업 트리 상태를 먼저 확인했다.
- 원본 펌웨어, 기존 성공 이미지와 로그, 상태 DB, 사용자 로컬 변경은 보존한다. 기존 이미지를 덮어쓰지 않는다.

## 2. 작업 범위

### A. 빌드

1. 기존 빌드 스크립트와 외부 의존성을 확인한다.
2. `2200e25`의 AARE 전용 CE 소스로 DLL 및 관련 실행 파일을 빌드한다.
3. 기존 v8 자동 실행 설정을 유지한 별도 시험 이미지를 생성한다.
4. 새 이미지와 주요 바이너리의 SHA-256을 기록한다.
5. 빌드 출력 경로는 기존 이미지와 분리하고, 충분한 디스크 여유 공간을 확인한다.

### B. 기본 자동 시험

새로 빌드한 바이너리를 대상으로 아래를 실행한다.

1. AARE TLS 상호 인증.
2. 잘못된 인증서 및 peer pin 거부.
3. AAP 버전 협상.
4. 서비스 탐색.
5. 영상 수신.
6. 터치 입력.
7. USB 분리 및 재연결.
8. 순정 UI 복귀.
9. 기존 바이너리의 시험 결과를 새 바이너리 결과로 대체하지 않는다. 각 항목의 실행 대상과 결과를 명시한다.

### C. 에뮬레이터·실폰 시험

새 이미지와 별도 상태 DB를 사용한다.

1. 순정 내비게이션 부팅.
2. 기존 자동 실행 기능 확인.
3. 실폰 USB 연결.
4. AARE 인증 및 첫 프레임 출력.
5. 터치 및 앱 목록 확인.
6. USB 분리 후 순정 화면 복귀.
7. USB 재연결.
8. 시동 재시작 후 연결 확인.
9. 후방카메라 우선 전환 기능 확인.
10. 휴대전화 화면에서 Google Android Auto `통신 오류 16` 발생 여부를 확인한다. 직접 확인할 수 없으면 사용자에게 한 번만 질문한다.

### D. 정리와 인계

1. 새 이미지 실행 명령과 이미지 경로, 빌드 결과를 문서화한다.
2. 기존 실행 스크립트를 재사용한다. 단순 경로 오류만 필요한 경우 수정한다.
3. 확인된 결과와 미확인 항목을 구분한다.
4. GitHub 커밋 및 푸시한다.
5. Codex 인계 작업을 명시한다.

## 3. 완료 조건

- 새 이미지와 신규 바이너리 SHA-256이 문서에 기록됨.
- 자동 시험 항목 B1~B8의 통과/실패 수와 근거 로그가 기록됨.
- 에뮬레이터·실폰 시험에서 확인/미확인 항목이 구분됨.
- 물리 사용자 작업은 가능하면 한 번의 요청으로 묶이고, 사용자가 닫은 창은 재실행하지 않음.
- 커밋 SHA와 푸시 결과가 보고됨.
- 개인키, 펌웨어 이미지, 상태 DB, 대용량 로그는 GitHub에 커밋하지 않음.

## 4. 제한 사항

수행하지 않는다: USB 통신 구조 재설계, AOA 식별자 변경, TLS 인증 방식 변경, 티맵 화면 문제 수정, UiConfig 실험 브랜치 병합, DirectDraw·UYVY 브랜치 병합, 영상 디코더 최적화, 블루투스·오디오 신규 구현, AARE APK 수정, Google AA 설정 변경·강제 종료·비활성화, B/C/D 교차 시험 재개, 실제 내비게이션 기록, `main` 병합.

빌드 오류·누락 의존성·단순 경로 문제는 자율 해결한다. 복잡한 코드 결함이나 통신 문제는 임의 수정하지 않고 증거와 소스 위치를 기록한다. 그 문제와 독립적인 나머지 작업은 계속한다.

Serena, Code Review Graph, RTK, Ponytail, Caveman, LeanREA는 설치·지원 여부를 확인한 뒤 활용한다. Open Computer Use는 필요한 GUI 시험에만 활용한다. 불필요한 반복 빌드, 동일 조건 반복 시험, 기존 연구 재조사를 하지 않는다.

## 5. 진행 상태

| 단계 | 상태 | 비고 |
|---|---|---|
| 0. 기준/작업 트리 확인 | 완료 | `feature/aare-auto-connect`, HEAD `2200e25`, 작업 트리 clean. F 4.0 GB, E 67.1 GB 여유 |
| 0b. 도구/장치 상태 | 완료 | Python 3.15.0b3 venv, ARM GCC 14.2.1, BearSSL 0.6, h264bsd, Git OpenSSL 확인. Serena/CRG/RTK/Ponytail/Caveman CLI 없음, Open Computer Use 설치됨. ADB 프로세스 없음, 에뮬레이터 없음, 폰은 현재 `18d1:2d01` AOA 상태 |
| A. 빌드 | 완료 | `2200e25` CE 소스로 `i30usb.dll`/`i30nav.dll`/`i30aa.exe` 빌드, 패치 산출물 및 v8 자동 실행 설정 이미지 생성. 아래 해시 참조 |
| B. 기본 자동 시험 | 완료 | 신규 `i30usb.dll` 대상 ARM/API 8/8 항목 통과, 단위 36/36 통과. 아래 결과 표 참조 |
| C. 에뮬레이터·실폰 시험 | 완료(범위 제한) | 가상폰 자동 재연결 PASS, 스트리밍/카메라 1차는 하네스 터치 판정 실패·재실행은 셸 오류로 미확정, 실폰 연결/첫 프레임 VERIFIED |
| D. 문서화·커밋·푸시 | 완료 | 문서와 하네스 수정만 커밋·푸시(`f1d6365`), 이미지·인증서·상태 DB는 로컬 보존 |

## 6. 증거 경로

새 빌드 산출물, 해시, 테스트 로그, 에뮬레이터 로그와 스크린샷 경로를 아래에 기록한다. 로그·이미지·상태 DB는 로컬에만 보존하고 GitHub에는 커밋하지 않는다.

### 빌드 산출물 (SHA-256)

기준: `feature/aare-auto-connect`, HEAD `2200e25`. 출력 루트 `build/aare-only-v8-rebuild/`.

| 파일 | SHA-256 | 비고 |
|---|---|---|
| `ce/i30usb.dll` | `1d484b9db03edeec184b064c76a1cae8344644877662a4797287d6ad66fdd8fa` | 기존 v8 `dc2e2934…`와 다름 |
| `ce/i30nav.dll` | `a40b1a40cf3de72c41f7e7513ee349d14b34f6752b426e9a49b59dd3a292c33d` | 기존 v8 `bcd1ea83…`와 다름 |
| `ce/i30aa.exe` | `f9aa3474adb8b2c364d0156273d788b0eb892031f292fa84f9579f25913fe9f5` | 기존 v8 `d9ffb37d…`와 다름 |
| `navigation/GDdNavi.exe` | `70bfaddebf2c6a8a759b167889ed75323700aa35cc658d19184959bc2dc48df8` | v8 패치 결과와 동일 |
| `uComH_New.exe` | `61bd27a793289ce59a940564eafcd4403b9b103c3993db243c34b2ab289c75a2` | v8 시작 패치와 동일 |
| `gd13my-aare-only.img` | `4c79b4968cf9419b03cf7d567979a1d3bfbe37d66343969a903635b98b7dea05` | 269,484,032 bytes, 별도 신규 이미지 |

`image.json` 확인: `tls_profile=aare`, `usb_connect=true`, `boot_wait=true`, `compact_diska=true`, `emulator_utc_offset=170360320`. 인증서는 기존 `build/aare-tools/identity`를 재사용했으며 새로 생성하지 않았다.

- 이미지: `build/aare-only-v8-rebuild/gd13my-aare-only.img`, 매니페스트 `build/aare-only-v8-rebuild/image.json`
- 상태 DB: `build/aare-only-v8-rebuild/live-aare-only-final.sqlite3` (실폰 뷰어용, 별도 경로)
- 자동 시험 로그: `build/aare-only-v8-rebuild/verification/`
- 실폰/에뮬레이터 로그: `build/aare-only-v8-rebuild/live/` 및 `build/aare-only-v8-rebuild/verification/`
- 커밋 SHA: 작업 완료 후 기록

### B. 기본 자동 시험 결과 (신규 바이너리)

대상: `build/aare-only-v8-rebuild/ce/i30usb.dll` (`1d484b9d…`), `i30nav.dll` (`a40b1a40…`), `i30aa.exe` (`f9aa3474…`). 이전 v8 DLL 결과는 사용하지 않았다. 실행 명령은 `tools/emulate_ce_usb.py build/aare-only-v8-rebuild/ce --tls-openssl <openssl> --projection --stress-rounds 30 --navigation build/aare-only-v8-rebuild/navigation/GDdNavi.exe`이며 결과는 `verification/arm-api-regression.json`, stderr는 `verification/arm-api-regression.stderr.log`에 있다. 단위 시험은 `py_compile` 0, `unittest tests.test_gd13my_projection tests.test_phase2` 36/36 OK, `git diff --check` 0이었다.

| 항목 | 결과 | 근거 |
|---|---|---|
| B1 AARE TLS 상호 인증 | PASS | `native_tls.mutual_tls`, `aare_profile`, TLS 1.2/49199 또는 49200, `AUTH_COMPLETE` |
| B2 잘못된 인증서·peer pin 거부 | PASS | `wrong_pin`, `bad_client_chain`, `client_chain`, `key_mismatch`, `aare_profile` |
| B3 AAP 버전 협상 | PASS | `client.version` 요청 `00030006000100010006`, `settings.version-ok` 및 timeout/disconnect 경로 |
| B4 서비스 탐색 | PASS | `i30 CE authenticated service discovery completed.` |
| B5 영상 수신 | PASS | 15/24/30 fps 각각 8/8 ACK·paint, `projection frame presented`, 잘못된 프레임 거부 |
| B6 터치 입력 | PASS | 스트레스 제스처 down/move/up 동일, `stock_touch_route` 11개 경로 |
| B7 USB 분리·재연결 | PASS | 30회 attach 체크포인트, 5개 비정상 종료 지점, live allocation 0 |
| B8 순정 UI 복귀 | PASS | `projection yielded to the stock display`, 재개, 비포인터 억제, 화면 해제 |

 이상은 **ARM/API 시험**이다. 실폰 또는 실차 성능을 의미하지 않는다.

### 시험 하네스 경로·픽스처 수정

AARE 전용 정리 이후 기존 하네스가 구 자격증명 이름과 구 경로를 가정해 실패했다. 제품 코드, 인증서, AOA 식별자, TLS 방식은 변경하지 않고 시험 하네스만 수정했다.

- `tools/emulate_ce_usb.py:1320`: 설정 소유자 시나리오에서 `i30-aare-ca.der`/`.pem` 경로를 허용.
- `tools/emulate_ce_usb.py:1549`, `:1718`: 스트레스·연속 영상 픽스처를 AARE 자격증명 이름과 일치하는 pin으로 교체.
- `tools/verify_gd13my_virtual_phone.py:16`, `:718`: 임시 인증서에 맞는 AARE pin을 기록하고, 압축 FAT의 기존 체인을 덮어쓰지 않도록 disposable 이미지에서 AARE 파일을 먼저 제거.
- `tools/verify_gd13my_virtual_phone.py:414`, `:771`: 부팅 자동 경로에서도 내비 전면화용 NAVIMENU 하드키를 누르되 투 실행 런처 터치는 생략하도록 수정. USB 클록 보고가 CPU 클록으로 잘못 표시되던 보고 버그도 수정.
- `tools/verify_gd13my_virtual_phone.py:448`, `:826`: 네이티브 재연결 시나리오의 분리/재연결 판정을 활성 scanout 픽셀 색상 대신 UART 첫 프레임과 phone ACK로 판정. 투사 창이 순정 지도 위에 있어 active layer가 순정일 수 있기 때문.
- `tools/verify_gd13my_virtual_phone.py:539`, `:570`: 모든 스트리밍 사이클에서 같은 터치 제스처를 보내고, 코너 좌표 검사 인덱스를 실제 전송 순서(5번째·6번째 down)에 맞춤. 제품 코드 변경 없음.
- `build/aare-only-v8-rebuild/image.json`: 빌드 경고가 앞에 섞여 들어간 것을 JSON 본문만 남도록 정리. 이미지 내용은 변경하지 않음.
- 실폰 뷰어 실행 스크립트는 실행 정책과 기본 DiskA 경로 문제 때문에 `build/aare-only-v8-rebuild/live/launch.ps1`에서 `-ExecutionPolicy Bypass`와 기존 캐시 DiskA 경로를 지정했다. `tools/run_gd13my_phase78.ps1` source는 수정하지 않았다.

### C. 에뮬레이터·실폰 시험 상태

- `virtual-menu-replug` (`--seconds 240`, 이후 1800): 종료 코드 1은 시간 제한. 순정 내비·메뉴·동의, 표시 게시자, 네이티브 Z-order, 상호 TLS, 서비스 탐색, 첫 프레임, media ACK 1개는 확인. 자동 부팅 투사가 메뉴 스샷/터치보다 먼저 첫 프레임을 만들어 `projection_tap_sent=false`, 분리/재연결 단계에는 진입하지 못했다. 제품 결함으로 단정하지 않고 시나리오 불일치로 기록했다.
- `virtual-auto-replug` (최초): 하네스가 NAVIMENU 하드키를 생략해 순정 지도가 전면화되지 않았고 CE USB 대기 단계에 진입하지 못했다.
- `virtual-auto-replug-2`: 하드키 수정 후 자동 투사·TLS·첫 프레임까지 도달했으나 픽셀 색상 기반 분리 트리거가 발동하지 않았고 셸 오류로 최종 JSON이 남지 않았다.
- `virtual-auto-replug-3`: PASS(exit 0, `stop=guest_stopped`, 183.775초). 부팅 자동, 순정 내비·메뉴·동의, 표시 게시자, native Z-order, 상호 TLS, 서비스 탐색, 첫 프레임, 케이블 분리, `display_released`, 재연결 TLS, 재연결 첫 프레임과 media ACK 1개를 확인. 픽셀은 분리 전 `[255,0,198]×3`, 재연결 후 `[0,255,0]×3`로 변경됨.
- `virtual-stream-camera` (1차): exit 1. 3사이클 모두 버전/TLS/서비스/30·4·4프레임 ACK, 표시 해제, 후방카메라 선점→터치 억제→복귀, 최종 순정 지도 복귀를 확인. 실패 원인은 하네스의 터치 판정 오프바이원(코너 좌표 인덱스)과 3번째 사이클에서 터치를 보내지 않은 조건이었다. 제품 결함 증거는 없음.
- `virtual-stream-camera-2`: 셸 결합 실행 문제로 부팅 직후 종료, 유효 결과 없음. 래퍼만 단독 실행하는 방식으로 변경.
- `virtual-stream-camera-2`, `-3`: 모두 `Shell.NotFoundError`로 부팅 직후 종료, 유효 결과 없음. 반복 재시도하지 않고 하네스 수정만 반영한 채 미확정으로 종료.
- 스트리밍 통합 판정: 제품 로그(30/30 ACK, 재연결 4/4 ACK, 카메라 선점/복귀, 순정 복귀)는 PASS 근거이나 `touch_cases_passed` 자동 판정은 하네스 오류로 미확정. 터치 자체는 ARM/API와 1·2차 터치 로그로 확인됨.
- 실폰 뷰어(신규 이미지, 별도 상태 DB `live-aare-only-final.sqlite3`): `gd13my-window-20261129-135100-529015.*`에서 `transport=winusb-direct`, `first_bulk_out_ok`, `version_response ... hex=000300080002000100070000`, TLS 1.2 상호인증(leaf pin 일치), `AUTH_COMPLETE`, 서비스 탐색, H.264 스트림 시작, `i30 CE projection frame presented.`를 확인. 새 바이너리로 실폰 첫 프레임까지 도달했다. 사용자 응답(한 번 질문)은 진행 `가능`, 확인 범위 `연결/영상만`이었다.
- 사용자 응답 중 Google Android Auto `통신 오류 16`은 `표시되지 않음`. 이는 사용자가 휴대전화 화면에서 확인한 진술이며 도구 직접 관측은 아니다. 오류 자체의 정확한 의미는 계속 UNKNOWN.
- 터치·분리·재연결·시동 재시작·후방카메라는 사용자가 요청 범위에서 제외해 미확인이다. `native=121`과 `TxCSR_H_Error at EP 1, clear it`의 소유권도 UNKNOWN이다.
