# 통합·실폰 시험 준비 검증 기록 — Phase 4

작성 시점: 2026-11-30. 이 문서는 `experiment/integrated-real-phone-test`에서 수행한 정적 검증, 단위 시험, ARM/API 시험, 가상폰 A/B/C 비교와 실폰 준비 상태를 기록한다. 실폰 연결은 사용자 승인 전까지 `NOT RUN`이다. 가상폰·ARM/API 결과를 실제 차량 성능 측정으로 확대 해석하지 않는다.

## 1. 범위와 환경

| 항목 | 값 |
|---|---|
| 작업 경로 | `F:\i30-integrated-real-phone-test` |
| 브랜치 | `experiment/integrated-real-phone-test` |
| 베이스(TLS) | `c9c28dad8da66c23dc9fcdc59a5a1c4522062880` |
| 베이스(AOA/AAP) | `8aee7ee1a0872ed7910f02ca5e5f116d7178959e` |
| 병합 커밋 | `7a36cf9935c9a1421b4112998db59309888fe8ec` |
| 검증 기준 HEAD | `d5483530ecc61be43fff6071203bf5f3dd847e59` |
| Python | `C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe` |
| ARM GCC | `C:\Users\Admin\AppData\Local\i30-phase5-tools\arm-gnu-14.2\bin\arm-none-eabi-gcc.exe` |
| OpenSSL | `C:\Program Files\Git\usr\bin\openssl.exe` |
| BearSSL | `F:\i30-gen2-android-auto\build\ce-tls-dependency\bearssl-0.6` |
| h264bsd | `F:\i30-gen2-android-auto\build\ce-video-dependency\h264bsd` |
| 순정 AARE 네이티브 앱 | `F:\i30-gen2-android-auto\build\aare-only-v8-rebuild\navigation\GDdNavi.exe` |

## 2. P0 — 병합

- 병합 충돌은 `tools/emulate_ce_usb.py`의 `main()` USB fixture 블록 한 곳에서 발생했다.
- TLS 측 변경은 local-mTLS/custom 프로필에서 기본 USB fixture를 건너뛰는 조건이고, AOA/AAP 측 변경은 PID·descriptor·version 확장 fixture다. 수동 해결 결과 두 조건을 모두 유지한다. `ours`/`theirs` 일괄 선택은 사용하지 않았다.
- 두 원본 SHA가 병합 커밋의 조상임을 `git merge-base --is-ancestor`로 확인했다.
- `git diff --check` PASS.

## 3. P1 — 통합 빌드와 회귀

- P1 병합 시점 단위 시험은 실제 발견된 128개만 실행했다. 120개와 122개를 합산하지 않았다. 실패 0, skipped 11.
- P1 ARM 빌드·ARM/API 6종 PASS: default, knownkey, registered-key/rsa, registered-key/ecc, ca-chain, extract-only.
- 기본 프로필: 확장된 24개 USB fixture, AARE 상호 TLS, wrong pin/bad chain/key mismatch/fingerprint 거부, 31개 영상 항목, 30라운드 stress, 순정 입력·복귀 확인.
- knownkey mTLS PASS, custom 4종 PASS. EXTRACT_ONLY는 인증·서비스 탐색 성공을 기대하지 않고 인증 거부 진단만 확인했다.
- 3개 산출물의 import/export 이름이 기준과 일치하고 custom 빌드에 새 import가 없다.
- 기본 `i30usb.dll`에 커스텀 검증 문자열이 없다.
- 요약: `build/integrated/verification/summary-p1.json`.
- P3/P4/수정 시도 1 반영 후 집중 단위 13개, 전체 단위 133개, 실패 0, skipped 11: `build/integrated/verification/unit-focused-final.log`, `unit-full-final.log`.
- 동일 시점 7개 ARM 프로필 빌드와 ARM/API를 모두 다시 실행했고 종료 코드 0이었다. 결과는 `build/integrated/verification/final-arm-*.json`에 있다.
- 감사 후 공통 `success()` expectation 완화를 `accept-any` 전용으로 범위를 좁히고 ARM/API 7개를 다시 실행했다. 기존 프로필은 원래의 마지막 debug 줄 엄격 검사를 유지한다.

## 4. P2 — 가상폰 A/B/C 비교

### 4.1 조건

세 실행 모두 동일한 기본 AARE 프로필을 사용했다. 커스텀 검증 프로필, 타임아웃 연장, sleep, 무한 재시도, 시계 조작, 검증 약화, 기대값 변경은 하지 않았다.

| 실행 | 이미지 | 이미지 SHA-256 | `i30usb.dll` SHA-256 | 시간 제한 | 클럭 |
|---|---|---|---|---|---|
| A 알려진 양호 | `F:\i30-gen2-android-auto\build\aare-only-v8-rebuild\gd13my-aare-only.img` | `4c79b4968cf9419b03cf7d567979a1d3bfbe37d66343969a903635b98b7dea05` | `1d484b9db03edeec184b064c76a1cae8344644877662a4797287d6ad66fdd8fa` | 600 s | 부트 4.5 MHz / USB 12 MHz |
| B AOA/AAP 하드닝 | `F:\i30-aoa-aap-hardening\build\aoa-aap-hardening\gd13my-aoa-aap-hardening.img` | `e49c92ec22080fb452825c256532ae3bce929d57c4c87f1b239edfa42402b56c` | `ea6a945045538e62c88e443f50b94bde7e388da6a5a9a91158a11ebc06f18588` | 600 s | 부트 4.5 MHz / USB 12 MHz |
| C 통합 | `build/integrated/image/gd13my-integrated.img` | `3782b218e777402bcd3bfa9cc5a37700b60878b7c0079f8fc4d23697756751d1` | B와 바이트 동일 | 240 s | 부트 4.5 MHz / USB 12 MHz |

### 4.2 관측값

| 지표 | A | B | C |
|---|---|---|---|
| `stop` | `guest_stopped` | `time_limit` | `time_limit` |
| `version` | true | true | false |
| `mutual_tls` | true | false | false |
| `video_service` | true | false | false |
| `audio_released` | true | false | false |
| `media_acks` | 1 | 0 | 0 |
| `lcd_pixels_rgb` | `[255,0,198] ×3` | `null` | `null` |
| `cable_detached` / `display_released` | true / true | false / false | false / false |
| `replug_tls` / `replug_media_acks` | true / 1 | false / 0 | false / 0 |
| `transfers` | OUT 10, IN 12 이후 TLS·영상·재연결 | OUT 10, IN 12만 | 없음 |
| `wall_seconds` | 183.775 | 600.092 | 240.088 |

A는 순정 부트 → AOA/AAP 협상 → TLS 1.2 mTLS → `AUTH_COMPLETE` → 암호화된 서비스 탐색 → 첫 H.264 프레임 → 표시 → USB 분리 복귀 → 재연결 TLS 및 첫 프레임까지 확인했다.

B는 10B Version Request와 12B Version Response까지만 도달했고 TLS ClientHello가 없다. serial log에는 `InterfaceClass = 0xff` 뒤 `i30 CE USB transfer timed out.`가 있고 `i30 CE TLS ...` 줄이 없다.

C는 DLL이 B와 바이트 동일하지만 240 s 실행에서 USB transfer 자체가 없고 `stock_navigation`, `stock_menu`, `stock_display_publisher`, `native_z_order`도 false다. 따라서 C 단독으로 제품 회귀 범위를 확정하지 않는다. A/B의 600 s 조건과 C의 240 s 조건은 직접 비교할 수 없다.

### 4.3 원인 판정과 수정 시도 1

정적 분석만으로 원인을 확정하지 않는다. B의 변경 중 실패 지점에 가장 가까운 것은 version response의 12-byte staged bulk read를 4-byte header + 8-byte payload exact read로 분할한 것이다. harness가 보내는 response는 payload 8, minor 7, status 0이므로 bounds 자체는 통과해야 한다. descriptor 기반 interface 선택, 호스트 `protocol.py`/`usb_pc.py`, Python site-packages 차이는 우선순위가 낮은 `UNVERIFIED` 요인이다. C는 B와 DLL이 같지만 240 s에서 USB transfer 자체가 없어 같은 원인으로 확정하지 않는다.

수정 시도 1은 `src/ce/aa_wire.c`의 최소 version frame을 12-byte 단일 bounded read로 되돌리고, trailing protobuf option이 있을 때만 exact read를 사용한다. `src/ce/ce_aa_usb_client.c`의 초기 `read_size`도 12로 설정한다. PID, descriptor 기반 interface/endpoint, ADB·오디오 제외, version bounds/option validation, 타임아웃, sleep, 재시도, 클럭, 기본 AARE는 유지한다. 최대 2회 수정 시도 중 1회를 사용했다.

### 4.4 수정 후 재검증

`build/integrated/verification/run_final_verification.py`가 7개 ARM/API, 기본 AARE 이미지 재빌드, 240 s replug 시나리오를 순서대로 실행한다. 결과는 `summary-final.json`에 기록한다. 첫 실행에서 fixture가 12-byte version frame을 다 받고도 후속 TLS read를 version body read로 간주해 `assert size == len(version_frame) - 12`가 실패했다. `tools/emulate_ce_usb.py`가 12-byte frame 완료 시 `version_body_sent`를 설정하도록 하네스만 수정하고 단위 시험을 다시 PASS했다. 제품 코드·검증 강도·타임아웃은 변경하지 않았다.

수정 이미지 `build/integrated/final/image/gd13my-integrated-fix1.img`(SHA-256 `aaf812d4478a72386bc5aba207c4dc45deeab2c34b58a036a4e7e075a5321b37`)는 원본 C와 동일한 manifest 필드를 가지며 `i30usb.dll` SHA-256만 `ea6a9450…`에서 `828ba21a…`로 바뀌었다. 240 s 재실행은 `stop=time_limit`, `version=false`, `mutual_tls=false`, `transfers=[]`, serial 236줄로 `Send Request Version Message`에도 도달하지 않았다. 같은 하네스로 원본 C 이미지를 다시 실행한 대조도 `stop=time_limit`, `version=false`, `transfers=[]`, serial 190줄로 동일 단계에서 멈췄다. 원래 C 기준 로그는 3455줄이고 version request 문자열은 있었으나 transfer는 없었다. 따라서 현재 하네스의 부팅/자동 실행 단계가 재현 불안정하고, 수정 DLL이 실패 원인이라고 확정할 수 없다.

최대 2회 수정 시도 중 1회만 사용했다. 원본 C 대조가 수정 이미지와 같은 실패를 보여 두 번째 제품 수정의 근거가 없으므로 추가 수정은 하지 않았다. P2 가상폰 end-to-end는 `FAIL`, 근본 원인은 `UNVERIFIED`로 판정한다.

## 5. P3 — `ACCEPT_ANY` 진단 프로필

- `I30_PEER_ACCEPT_ANY` / `--custom-peer-validation accept-any` 추가.
- leaf 인증서의 RSA/ECC 공개키를 파싱하고 깊은 복사를 수행한다. 구조 오류, DER 길이 초과, 체인 깊이 초과는 거부한다.
- `usages = BR_KEYTYPE_SIGN`으로 설정하고 체인 신뢰 없이 인증을 수락한다.
- `EXTRACT_ONLY` 거부와 기본 AARE 경로는 변경하지 않았다.
- `I30_TLS_DIAG`는 `EXTRACT_ONLY`와 `ACCEPT_ANY` 빌드에서만 컴파일된다. 개인키·세션 비밀·PEM 헤더는 출력하지 않는다.

대표 진단 예:

```text
I30_TLS_DIAG policy=ACCEPT_ANY
I30_TLS_DIAG cert.index=0
I30_TLS_DIAG cert.der_len=872
I30_TLS_DIAG leaf.parse=1
I30_TLS_DIAG leaf.decoder_error=0
I30_TLS_DIAG cert_der.sha256=b7e247bb17a962dc96c97b57ec0ac9fc3a90dc12f9ff043814ca7e87b9ad3446
I30_TLS_DIAG key.type=RSA
I30_TLS_DIAG rsa.modulus_bits=2048
I30_TLS_DIAG rsa.exponent_len=3
I30_TLS_DIAG public_key.sha256=c6adc094040c8685af457d1ea2ae483007edb7414c590dc95067897198778e12
I30_TLS_DIAG validation=ACCEPTED_UNVERIFIED_NO_CHAIN_TRUST
I30_TLS_DIAG authentication=ACCEPTED_UNVERIFIED
```

구조 거부 예: `I30_TLS_DIAG authentication=NOT_TRUSTED`. 최종 ARM 보고서에서 `chain_depth_rejection`과 `certificate_bound_rejection`은 모두 `authenticated=false`이고 위 진단을 emit했다. `unregistered_rsa`와 `unregistered_ecc`는 공개키 유형 RSA/EC로 파싱된 뒤 `validation=ACCEPTED_UNVERIFIED_NO_CHAIN_TRUST`, `authentication=ACCEPTED_UNVERIFIED`로 수락됐다. 실제 TLS 서비스 탐색도 완료됐다.

최종 프로필별 `i30usb.dll` SHA-256:

| 프로필 | SHA-256 |
|---|---|
| default | `828ba21af5596de6b9223d5ba9277f10fd34c752f37b2c534691ab62683122a1` |
| knownkey | `5edae57f80f420eeefe66074de25897211304adba04c944d963ede70b3769595` |
| registered-key-rsa | `6cc3ae26c8c1a046256ffb6e128341823df9b243c5a0fc5a538c4d3bce49b349` |
| registered-key-ecc | `bcef5677e173bc693e83b37a022df53ca14b8b9623c64b5ae10d9e559ffe56f7` |
| ca-chain | `5aea79f48857292b8f11822d4d0d9ae5a5a6a981a63f49d4c2551972e7ecc712` |
| extract-only | `6d84719013bc88d66694778d18f5b49769c4e15f69f562c6e54f48f6fb997878` |
| accept-any | `abb3e3c880f2a65ee5cfe4ca54660f11af4f63bcd9e9bd6aafe6fa806bd0d6ba` |

바이너리 문자열 검사: `default`와 `knownkey`에는 `CUSTOM_PEER_VALIDATION`, `I30_TLS_DIAG`, `ACCEPT_ANY`, `EXTRACT_ONLY`, `custom registered key index`, `custom EXTRACT_ONLY`가 모두 없다. `extract-only`와 `accept-any`에는 기대한 진단 문자열만 있고, `accept-any`에는 `ACCEPT_ANY`가 있다. 모든 프로필의 PE machine/subsystem/entry/base/codegen은 `0x01c2` / 9 / `0x19d4` / `0x10000` / `armv4t-os`로 일치한다.

## 6. P4 — 외부 PEM 자격 증명 변환

- `--cert-pem`은 leaf→intermediate 순서의 인증서 1개 이상을 허용한다.
- `--key-pem`은 암호화되지 않은 PKCS#8 `BEGIN PRIVATE KEY`와 PKCS#1 `BEGIN RSA PRIVATE KEY`를 허용한다.
- leaf 공개키와 개인키가 일치하지 않으면 실패한다.
- 생성 헤더의 심볼은 `src/ce/tls_creds.example.h` 계약을 유지하고 `src/ce/tls_creds.h`는 Git에서 제외된다.
- PKCS#8/PKCS#1, 2단계 체인, 불일치 거부, 4개 초과 체인 거부(`CUSTOM_CHAIN_MAX`와 일치), Git 제외를 단위 시험으로 확인했다.
- 외부 인증서는 생성 헤더의 클라이언트 체인과 키에 반영된다. ARM 하네스의 CA 신뢰 파일은 자체 생성 CA이므로 외부 신뢰 경로는 실폰 사용 전 별도 증거로 확인해야 한다.

## 7. 최종 분류

| 항목 | 판정 | 근거 |
|---|---|---|
| P0 수동 병합·조상·diff 검사 | PASS | §2 |
| P1 128개 단위·6개 ARM/API·ABI | PASS | §3, `summary-p1.json` |
| P3 `ACCEPT_ANY` 구현·진단·비밀성 | PASS | §5, 최종 133개 단위와 7개 ARM/API |
| P4 외부 PEM 변환 | PASS | §6, 13개 집중 단위 |
| P2 수정 시도 1 단위·ARM/API·이미지 빌드 | PASS | 133개 단위, 7개 ARM/API, 기본 DLL 문자열/ABI, 이미지 manifest |
| P2 수정 시도 1 가상폰 end-to-end | FAIL | §4.4; 수정 이미지와 원본 C 대조 모두 240 s 내 version/USB/TLS/영상 실패 |
| 실폰 연결·터치·분리·재연결·시동·후방카메라 | NOT RUN | 사용자 명시 승인 전까지 수행하지 않음 |
| 최종 HEAD / 커밋·푸시 | 판정 대기 | 검증 기준 HEAD `d5483530ecc61be43fff6071203bf5f3dd847e59`; 최종 커밋 해시는 제출 메시지에 기록 |

Git 커밋은 자기 해시를 문서에 담을 수 없으므로 최종 커밋 해시는 제출 메시지에 기록한다.

## 8. 제한과 미해결 항목

- 가상폰과 ARM/API 결과는 실제 전화기·차량 성능 측정이 아니다.
- 실폰 연결, 터치, 분리·재연결, 시동 OFF→ON, 후방카메라는 사용자 승인 전까지 수행하지 않았다.
- 자격 증명, 개인키, 펌웨어 이미지, 원시 로그는 Git에 커밋하지 않는다.

## 9. 재현 명령

```powershell
$py = 'C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe'
$cc = 'C:\Users\Admin\AppData\Local\i30-phase5-tools\arm-gnu-14.2\bin\arm-none-eabi-gcc.exe'
$bear = 'F:\i30-gen2-android-auto\build\ce-tls-dependency\bearssl-0.6'
$h264 = 'F:\i30-gen2-android-auto\build\ce-video-dependency\h264bsd'
$ssl = 'C:\Program Files\Git\usr\bin\openssl.exe'

& $py -m unittest discover -s tests -v
& $py tools/build_ce_usb.py build/integrated/final/default/ce --compiler $cc --bearssl-source $bear --h264-source $h264
& $py tools/emulate_ce_usb.py build/integrated/final/default/ce --tls-openssl $ssl --projection --stress-rounds 30 --navigation 'F:\i30-gen2-android-auto\build\aare-only-v8-rebuild\navigation\GDdNavi.exe'
```

`accept-any`는 같은 빌드 명령에 `--local-mtls-test --custom-peer-validation accept-any`를 추가하고, ARM/API에는 `--custom-peer-validation <fixtures>`를 사용한다. 최종 7개 프로필은 `build/integrated/verification/run_final_verification.py`가 순서대로 재현한다. 가상폰 P2는 같은 스크립트가 기본 AARE 이미지를 재빌드한 뒤 `--seconds 240 --boot-clock-mhz 4.5 --usb-clock-mhz 12 --native-auto <GDdNavi.exe> --replug-after-frame`로 실행한다.
