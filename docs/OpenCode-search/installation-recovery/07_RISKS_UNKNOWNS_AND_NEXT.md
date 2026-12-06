# GD13MY OEM 설치/복구 리서치 — 07 위험, 미확인 항목, 다음 단계

> **문서 ID**: IR-07
> **상태**: 정적 분석 결과 정리
> **기준 커밋**: `0e7cb1c`
> **관련 문서**: 00~06, EVIDENCE_VERIFICATION.md
> **주의**: 이 문서는 확률/성공률/벽돌 위험 수치를 주장하지 않는다.

---

## 1. 안전 경계

이 리서치는 다음을 **수행하지 않았다.**

- 실기기/가상기기 플래싱, 부트로더 진입, 파티션 재작성
- `install.exe`, `AVNRecovery.exe`, `AutoStartUp.exe` 실행
- USB/ADB/상태 DB 조작
- MICOM 명령 전송
- 인증 우회, 보안 기능 비활성화, 인증서/개인키 추출

모든 결론은 **파일 바이트, 디스어셈블리, 해시/CRC 대조**에 근거한다.

---

## 2. 위험 분류 (정성)

| ID | 위험 | 근거 | 등급 |
|----|------|------|------|
| RK-01 | `format=1` 로 APP/ACC/MAP 파티션이 포맷되어 사용자 데이터가 사라질 수 있음 | `install.ini`, `0x143e4`→`0x133e8` | **VERIFIED** (포맷 경로), 실제 손실 **UNKNOWN** |
| RK-02 | 백업이 실패하거나 복원되지 않으면 데이터가 복구되지 않을 수 있음 | `/temp/upd_bk/backup%02d.upd` (`0x12eb0`), 복원 미확인 | **PARTIAL** |
| RK-03 | 변종 교차 설치 시 CRC/모델 불일치로 설치가 중단되거나 비호환 상태가 될 수 있음 | 변종별 CRC/이미지 차이 | **PARTIAL** (차이 VERIFIED, 결과 UNKNOWN) |
| RK-04 | `MIM1:` 3바이트 기록의 의미를 모른 채 실행하면 MICOM 상태가 바뀔 수 있음 | AVNRecovery `0x113b8` | **VERIFIED** (기록), 영향 **UNKNOWN** |
| RK-05 | `SetPartitionAttributes(attrs\|2)` 가 파티션 속성을 바꿀 수 있음 | AutoStartUp `0x11c70` | **VERIFIED** (호출), 의미 **UNKNOWN** |
| RK-06 | 강제 업데이트 진입 조건(GPIO=1)을 오작동으로 만족하면 의도치 않은 복구가 시작될 수 있음 | `0x11d10` | **PARTIAL** |
| RK-07 | 검증 생략 분기(`0x59cfc==2`)가 변조 패키지를 허용할 수 있음 | `0x1f4e4` | **VERIFIED** (분기), 악용 가능성 **UNKNOWN** |
| RK-08 | 복구 실패 시 자동 롤백이 없을 수 있음 | 롤백 코드 미확인 | **UNKNOWN** |
| RK-09 | `explorer.exe` 대체 실행이 복구 실패를 사용자에게 숨길 수 있음 | AVNRecovery `0x114d0` | **VERIFIED** (분기) |

> 위험의 **발생 확률**과 **결과 심각도**는 실측 없이 수치화하지 않는다.
> 기존 `docs/safety/PHASE6_BRICK_RISK_ASSESSMENT.md` 의 프레이밍을 따른다.

---

## 3. 미확인 항목 통합 목록

### 3.1 설치기 (`install.exe`)

| ID | 항목 | 상태 |
|----|------|------|
| I-01 | ARM/Thumb 혼용 및 함수 경계 | UNKNOWN |
| I-02 | `/emergency` → `emergency` 정규화 | UNKNOWN |
| I-03 | `0x59cfc` 값 1/2/3/4 의 업무적 의미 | PARTIAL |
| I-04 | `0x59cfc==2` 검증 생략의 설계 의도 | UNKNOWN |
| I-05 | `format=0` 의 실제 포맷 스킵 | PARTIAL |
| I-06 | `partitioning=0` 의 실제 효과 | UNKNOWN |
| I-07 | `KernelIoControl(0x20580)` IOCTL 코드/효과 | UNKNOWN |
| I-08 | 백업/복원 순서와 실패 롤백 | UNKNOWN |
| I-09 | `install.a` 생성/판독 시점과 의미 | PARTIAL |

### 3.2 부팅 (`AutoStartUp.exe`)

| ID | 항목 | 상태 |
|----|------|------|
| A-01 | E32 임포트 이름 해석 | PARTIAL |
| A-02 | `GIO1:` IOCTL `0x00220c0c` 비트 정의 | UNKNOWN |
| A-03 | GPIO=1 의 물리적 트리거 | UNKNOWN |
| A-04 | `SetPartitionAttributes` 속성 비트 2 | UNKNOWN |
| A-05 | `writable.cgf` 생성 주체 | UNKNOWN |
| A-06 | `install.a` 존재 확인 목적 | UNKNOWN |
| A-07 | `UComH_New.EXE` 정체 | UNKNOWN |
| A-08 | 강제 업데이트 실행 인자 | UNKNOWN |

### 3.3 복구 (`AVNRecovery.exe`)

| ID | 항목 | 상태 |
|----|------|------|
| R-01 | 리소스 문자열 103/106/109 내용 | UNKNOWN |
| R-02 | `E0 01 64` 프로토콜 의미 | UNKNOWN |
| R-03 | `Sleep(3000)` 목적 | UNKNOWN |
| R-04 | explorer 대체 실행 시 `/emergency` 유지 | **VERIFIED** |
| R-05 | `/emergency` → 모드 2 | PARTIAL |
| R-07 | 창 표시 여부 | `ShowWindow` 없음 (VERIFIED), 비표시 **HYPOTHESIS** |

### 3.4 패키지/설치 단위

| ID | 항목 | 상태 |
|----|------|------|
| M-01 | `.ver` 선두 `14156` 의미 | UNKNOWN |
| M-02 | `.hdr`/`.spd` 내부 포맷 | UNKNOWN |
| M-03 | `MAP.spd` 블록 CRC 재계산 | PARTIAL |
| M-04 | `partitioning=0` 효과 | UNKNOWN |
| M-05 | 백업/복원 순서 | UNKNOWN |
| M-06 | `install.crc` 검사 시점/순서 | PARTIAL |
| P-01 | `.hdr`/`.spd` 내부 파일 목록/압축 | UNKNOWN |
| P-02 | `install.crc` 누락 파일 처리 | UNKNOWN |
| P-03 | `i30_2013.ver` 를 설치기가 읽는지 | UNKNOWN |
| P-04 | `format=0` 덮어쓰기 | UNKNOWN |
| P-05 | 백업 복원/롤백 | UNKNOWN |
| P-06 | 이미지 재패킹 도구/포맷 | UNKNOWN |

---

## 4. 검증 등급별 결론

| 결론 | 등급 | 근거 문서 |
|------|------|-----------|
| 패키지는 이중 무결성(`.ver` + `install.crc` + `install.md5`) 구조다 | **VERIFIED** | 01 |
| `install.exe` 는 ARM PE32, COREDLL 299 + `FATUTIL!FormatVolumeEx` | **VERIFIED** | 02 |
| `FormatVolumeEx` 호출은 `0x136b8` 1회 | **VERIFIED** | 02 |
| `normal`/`emergency`/`source` → 1/2/3 파서 | **VERIFIED** | 02 |
| `AutoStartUp` 은 GPIO=1 일 때만 강제 업데이트 | **VERIFIED** | 03 |
| `AVNRecovery` 는 `MIM1:` 기록 후 DiskB→DiskA 순서로 install 복사 | **VERIFIED** | 04 |
| `install.exe /emergency` 실행 | **VERIFIED** | 04 |
| 부팅 체인 전체 연결 | **PARTIAL** | 05 |
| 파일 단위 설치 불가 | **VERIFIED** | 06 |
| 복구 성공/실기기 호환성 | **UNKNOWN** | 05, 07 |

---

## 5. 다음 단계

### 2026-12-05 원본 및 복구 준비 대조

이 절의 원본 미확보 기록은 아래 2026-12-06 재입수 및 검증 전 상태를 보존한다.

| .061 배포 세트의 위치 | 기대 파일 | 로컬 상태 |
|---|---|---|
| `i30_2013/` | `install.exe`, `AVNRecovery.exe`, `install.md5`, `i30_2013.ver` | 4개 배포 원본 미확보 |
| `i30_2013/GD13MY/` | `APP.hdr`, `APP.spd.000`, `BSP.hdr`, `BSP.spd.000`, `MICOM.hdr`, `MICOM.spd.000`, `ACC.hdr`, `ACC.spd.000`, `bkgnd.bmp`, `install.ini`, `install.crc`, `model.bin` | `Model.bin` 59바이트와 CRC32 `bb818e47`은 두 순정 FAT 백업에서 기존 배포 기록과 일치했다. 나머지 11개 파일은 배포 원본 미확보다. `ACC.spd.000`의 기대 길이는 0이다. |
| `i30_2013/COMMON/` | `MAP.hdr`, `MAP.spd.000`, `MAP.spd.001`, `MAP.spd.002` | 추출된 지도 백업은 있으나 배포용 네 파일은 미확보 |

- **VERIFIED — 로컬 대조.** `build/recovery/media/gd13my-media-v2.img`와 `stock-diska.img`의 DiskA를 읽기 전용으로 열었다. 양쪽 모두 파일 119개이며 OEM 설치기, 배포 매니페스트, APP 헤더·압축 볼륨은 발견되지 않았다. 저장소의 `firmware`, 복구 빌드, `D:/GD13MY-OEM-Recovery`와 로컬 백업·다운로드 폴더에서 원본 파일명과 패키지명으로 검색했지만 일치하는 APP 쌍을 찾지 못했다. 세 변종 전체 43개 파일의 기준은 [기존 매니페스트 기록](01_PACKAGE_AND_MANIFEST.md#3-i30_2013ver--43개-파일-매니페스트)이다.
- **VERIFIED — 공식 상태.** 현대차 버전표는 i30 2013 표준형 2세대를 `GD13MY.KOR.SOP.00.061`과 지도 `KOR.18.42.62`로 식별한다. 공지의 일반 업데이트 서비스 종료 대상에 포함된다. 확인한 공식 페이지에서 이 패키지의 다운로드는 찾지 못했으며 정비망 보유 여부는 **UNKNOWN**이다. [공식 버전표](https://update.hyundai.com/KR/KO/updateNoticeView/GVgVE4) · [서비스 종료 공지](https://update.hyundai.com/KR/KO/updateNoticeView/bWj0vy)
- **VERIFIED — 기존 도구 재사용 범위.** `tools/build_gd13my_app_archive.py`는 `APP.hdr` 10,192바이트 및 `APP.spd.000` 23,456,390바이트의 고정 SHA-256을 요구한다. 정상 입력이 있으면 `extract_spd.py`와 `app_files`로 재패키징 결과의 파일 단위 라운드트립을 비교한다. 현재는 출력 경로 제한 단위 시험만 실행해 통과했다. 입력 원본이 없어 라운드트립을 실행할 수 없고, 기존 repacker에는 `i30ddraw.dll`을 추가하는 옵션이 없다. 로컬 FAT 백업은 에뮬레이터용 APP 파일의 검증에 계속 사용할 수 있다.
- **UNKNOWN — 설치 및 복구.** 이전 정적 분석에서 쓰기·포맷·백업 경로는 식별됐다. APP 업데이트 중 실제 블록 쓰기가 APP 범위에 한정되는지, 설정과 지도 데이터를 복원하는지, 전원 중단 또는 APP 부팅 실패 후 순정 USB/SD로 복구되는지 미확인이다. 순정 복구 준비를 재개하려면 같은 HW 리비전과 부품 번호의 인증 가능한 배포 세트, 원본 매니페스트 및 별도 공식 비상 복구 자료가 필요하다. 첫 검사는 위 원본 APP 쌍과 `ARCHIVE_HASHES`를 대조하는 오프라인 읽기 전용 검사다. 실제 설치 판정은 보류한다.

### 2026-12-06 재입수 원본과 APP 후보 판정

- **VERIFIED — 원본 및 복구 이미지.** 사용자 재다운로드 `D:/i30_2013`은 읽기 전용으로 사용했다. OpenCode의 전체 파일 SHA-256, 설치기·복구기, MAP 제외 `.ver` 40개 CRC 및 APP 119개 추출을 재사용했다. `stock-diska.img`의 119개는 새 추출본과 경로·크기·SHA-256이 전부 일치했다. 추가 파일은 0개다. MAP의 `.ver` 전체 CRC는 `.000` `ade6f5a9`, `.001` `65a5539f`, `.002` `e2d176f8`이며 셋 다 일치했다. GD13MY `install.crc`의 32 MiB 블록도 각각 32/32, 32/32, 12/12 일치했다. 새 결과는 `build/oem_extract_verify_20261206/codex_remaining_checks.json`에 있다.
- **VERIFIED — 무변경 재구성.** 기존 APP 조립기로 순정 컴포넌트를 다시 조립했다. 원본 압축 스트림을 보존하면서 청크 위치·크기·MD5와 헤더 집계·MD5를 다시 작성했다. `APP.hdr` 10,192바이트와 `APP.spd.000` 23,456,390바이트 모두 원본과 바이트 단위로 일치했다. `verify_gd13my_app.py D:/i30_2013/GD13MY --stock D:/i30_2013/GD13MY --check-stock-rebuild`가 같은 검증을 수행한다.
- **VERIFIED — 원본 버전 필드.** 다시 받은 `i30_2013.ver` 첫 줄은 `+|14156|GD13MY.KOR.SOP.00.061|HM|i30_2013|171|1`이다. 과거 문서의 `171|0` 예시와 다르다. 원본 `install.exe`와 `AVNRecovery.exe`에서 `i30_2013.ver`, `*.ver`, `.ver`의 ASCII 및 UTF-16LE 리터럴을 찾지 못했다. 동적 경로나 다른 구성 요소의 읽기를 배제할 수 없으므로 마지막 필드의 효과와 동일 버전 업데이트 허용 여부는 **UNKNOWN**이다. 원본 매니페스트는 그대로 보존했다.
- **VERIFIED — 오프라인 설치 준비 후보.** `build/oem-app-candidate-20261206/app-only/`에는 APP 헤더와 압축 볼륨만 있다. 추출 결과 123개 중 순정 115개 유지, 기존 UI·화면 연동 4개 교체, `i30aa.exe`, `i30usb.dll`, `i30nav.dll`, `i30ddraw.dll` 4개 추가다. 세 CE 바이너리와 SDK 공급자의 SHA-256을 WinCE 시험에 사용한 파일과 대조했다. 순정 시작 파일, 인증 데이터 및 정책은 변경하지 않았다. WinCE 시험은 기존 일회용 FAT 시험 이미지에서 수행했으며 이 APP 아카이브 자체의 OEM 설치 및 첫 부팅은 **UNKNOWN**이다. `stock-app-restore/`에는 검증된 순정 APP 쌍을 따로 보관했다. BSP·부트로더·MICOM·지도·설정 영역의 배포 파일은 후보에 없다. OEM 설치기나 수정된 배포 매니페스트를 결합하지 않았다.
- **VERIFIED — 무결성 및 시험 범위.** 순정과 후보의 헤더·압축 볼륨에 각각 1바이트씩 바꾼 네 사본을 오프라인 추출 검증기가 모두 거부했다. 순정 `install.exe`의 ARM CRC 함수 `0x3f074`는 `install.crc` 본문의 실제 CRC `da46babf`와 손상본 `16ecba21`을 계산했다. 원본 비교 분기는 각각 `0x1dd58` 수용과 `0x1dd18` 거부로 갔다. APP 압축 볼륨도 같은 ARM 함수가 전체를 읽어 순정 `f10d17ac`, 후보 `dbd1ab19`, 손상 후보 `686f1859`를 계산했다. APP 헤더 비교는 실제 바이트에 MD5를 계산하는 CryptoAPI 대역을 사용했고 순정과 후보를 통과시켰다. 상위 설치 단계 진입, APP 선택 및 포맷·쓰기 분기는 파일시스템 없는 ARM 대역에 결과나 플래그를 주입한 시험이다. `oem-arm-gates.json`에 두 유형을 기록했다.
- **UNKNOWN — 실기 설치 판정.** 순정 `install.ini`는 APP 포맷을 요청하며 BSP·ACC·MAP·MICOM도 선택한다. APP 선택 시험에서도 `/DiskA` 쓰기 보호 준비 및 `install.a` 생성 호출이 관측된다. 필요한 다음 증거는 동일 버전 수용, 검증 성공 직후부터 종료까지의 실제 파티션·파일 쓰기 기록, 의도한 APP 외 영역의 비변경, 중단 지점별 순정 부팅 및 AutoStartUp/AVNRecovery 진입, 순정 APP 복원의 완료와 데이터 복원이다. 현재 별도 순정 APP 쌍과 원본 전체 배포 세트를 보유하지만, 정식 무부팅 복구 실행과 후보의 실기 사용은 보류한다.

#### 순정 시작·복구 런처의 중단 상태 대조

폐기용 DiskA의 파일 상태를 바꿔 순정 `AutoStartUp` `0x11cf8`을 ARM으로 실행했다. 파일 조회·삭제·이동에는 실제 FAT 사본을 사용하고 `CreateProcessW`, 셸, GPIO 및 장치 API 결과는 대역으로 제공했다. 파일 목록과 정상 실행 요청은 관측할 수 있으며 시작된 프로세스 자체와 저장매체의 전원 중단은 이 대역에서 실행하지 않는다.

| 재현 상태 | 관측한 순정 ARM 동작 | 증거 범위 |
|---|---|---|
| 설치 시작 전 상태 | 기존 `UComH_New.EXE` 실행 요청 | **VERIFIED** ARM/API 대역 |
| 포맷 후 APP 부재를 나타내는 빈 `/Application` | 정상 경로는 로더 없음 뒤 Explorer 실행 요청 | **VERIFIED** 파일 상태 대역. 실제 포맷 도중의 섹터 상태는 **UNKNOWN** |
| `install.a`가 남고 로더와 `.up`이 없는 미완료 상태 | 순정 로더 실행 요청 뒤 Explorer | **VERIFIED** ARM/API 대역 |
| 로더 누락·헤더 손상·의존 DLL 오류 | 각각 오류 2·193·126을 제공하자 Explorer 실행 요청 | **VERIFIED** ARM/API 대역. 전체 WinCE PE 로더 동작은 이 시험에서 대역 |
| `CreateProcessW` 성공 뒤 오류 또는 무응답 | 성공 분기가 즉시 시작 코드의 반환점에 도달했다. 실행 후 복구 감시 동작은 미관측 | **VERIFIED** 해당 반환 분기. 실제 오류·정지에서의 복구는 **UNKNOWN** |
| `install.a`와 `.up`이 존재 | 기존 실행 파일 삭제 후 `.up` 이동. 이동 실패 주입 시 로더가 없는 상태에서 Explorer 요청 | **VERIFIED** 순정 ARM 호출과 폐기용 FAT 사본의 삭제. 중간 전원 차단은 **UNKNOWN** |

- **VERIFIED — 강제 복구의 독립성 범위.** APP이 없고 강제 분기를 GPIO 대역이 선택하면 `AutoStartUp`은 `DiskB`의 `AVNRecovery.exe`를 `Temp`에 복사해 실행하도록 요청한다. 외부·내부 소스가 없으면 Explorer 요청으로 끝났다. 순정 AVNRecovery의 별도 WM_CREATE 구간은 `MIM1:` 열기·기록을 대역으로 수행한 뒤 `DiskB`, 실패 시 `DiskA`의 `install.exe`를 `Temp`로 복사하고 `/emergency` 실행을 요청했다. 둘 다 없고 실행도 실패하는 경우에는 Explorer 요청이 뒤따랐다. 같은 `/emergency` 인자의 슬래시 제거와 순정 설치기 옵션 분기까지 연결했지만 실제 GPIO·MICOM 및 USB/SD 부팅은 **UNKNOWN**이다.
- **VERIFIED — 부팅 시 보호 요청.** `writable.cgf`가 없다는 대역 입력에서 `0x11b90`이 `DSK1:`의 `Part00`, `Part02`에 마스크 `0x2`를 더한 속성 `0x12`를 요청했다. `writable.cgf`가 있으면 두 요청을 건너뛰었다. 첫 파티션 속성 적용 실패를 주입해도 두 번째를 시도하고 정상 시작 코드로 복귀했다. 실제 장치 속성 복원과 성공·실패·중단 직후의 보호 상태는 **UNKNOWN**이다.
- **VERIFIED — WinCE ROM 부팅에서 로더 누락.** 원래 APP에서 `UComH_New.EXE`만 삭제한 사본으로 .061 ROM을 부팅했다. 원래 WinCE가 오류 2를 기록했고 `0x11f60`에서 `\Windows\explorer.exe`로 `ShellExecuteEx`를 호출했다. 반환 지점 `0x11f64`에서 값 1을 읽고 중단했다. 부팅 시험에서 MMC 쓰기 명령 24·25는 0회였다. 읽기 전용 실험의 결과이며 OEM 설치 중 보호 영역에 쓰지 않는다는 증거로 사용하지 않는다. Explorer가 요청을 수락한 뒤 OEM 복구가 실제 시작하는지는 **UNKNOWN**이다.
- **VERIFIED — 호스트 복원.** 기존 복원용 APP 쌍으로 새 DiskA를 만든 뒤 119개 파일의 경로 및 SHA-256을 다시 읽어 대조했다. OEM 롤백이나 손상된 FAT의 제자리 복원은 이 시험 범위 밖이다. `tools/verify_gd13my_oem_recovery.py --disk build/recovery/media/stock-diska.img --restore-app build/oem-app-candidate-20261206/stock-app-restore --recovery D:/i30_2013/AVNRecovery.exe --wince-media build/recovery/media/gd13my-media-v2.img`로 재현한다. 로컬 결과는 `build/oem-safety-closeout/recovery-final.json`에 있다.
- **HOLD — 123개 APP 후보.** `build/oem-app-candidate-20261206/app-only/`의 구성은 기존 4개 교체·4개 추가다. 패키징과 Android Auto·인증 동작은 이번에 변경하지 않았다. 승인 전에 전체 OEM 설치 트랜잭션의 승인된 구성, 동일 버전 수용, 보호 영역별 실제 쓰기 기록과 보호 재설정, 포맷·교체·완료 직전 중단에서 무부팅 복구, 외부 복구 미디어를 통한 순정 복원 및 설정 보존을 확인해야 한다. APP 헤더/CRC 통과 및 Explorer 실행 요청으로 실기 사용을 승인할 수 없다.

우선순위 순. 모두 **읽기 전용/오프라인** 범위를 유지한다.

1. **`.hdr`/`.spd` 포맷 분석**
   - `APP.hdr`, `BSP.hdr` 의 헤더 필드와 `*.spd` 조각 연결 규칙 확인.
   - 가능하면 내부 파일 테이블/압축 여부만 정적으로 식별.
   - 성공 기준: 이미지 재패킹 없이 내부 구조를 설명할 수 있음.

2. **`i30_2013.ver` 소비자 확인**
   - `install.exe` 가 `.ver` 문자열/파일명을 참조하는지 정적 검색.
   - 현재는 `install.crc` 만 검증 경로에서 확인됨.
   - 성공 기준: `.ver` 참조 지점 유무를 VERIFIED/부재로 확정.

3. **`0x59cfc` 상태 머신 정리**
   - `install.a` 생성(`0x1cad8`) → 재실행 시 `0x59cfc` 값 변화 추적.
   - 성공 기준: 각 값의 진입 조건과 후속 분기를 표로 확정.

4. **emergency 핸들러 `0x24068` 호출자 추적**
   - `PostMessageW(0x1403)` 및 메시지 루프와의 연결 확인.
   - 성공 기준: `/emergency` → 모드 2 → `0x24068` 경로 VERIFIED.

5. **백업/복원 경로**
   - `/temp/upd_bk/backup%02d.upd` 의 복원 코드 위치 확인.
   - 성공 기준: 복원 함수 주소와 순서 기술.

6. **문서/상태 갱신**
   - `docs/PROJECT_STATUS.md`, `docs/NEXT_TASKS.md`, `docs/HANDOFF.md` 에
     본 문서군 링크와 검증 등급만 추가.
   - 기존 HW 가속 보고서(12~17)와 혼합하지 않는다.

---

## 6. 재현성 체크리스트

- [x] `install.exe`/`AVNRecovery.exe` SHA-256 재계산
- [x] PE 헤더/임포트/엔트리 확인
- [x] COREDLL ordinal → 이름 해석
- [x] `install.crc` 본문 CRC(`da46babf`) 재계산
- [x] `.ver` 40개 파일 CRC/크기 대조 (MAP.spd 3개 제외)
- [x] `install.md5` = `install.exe` MD5 대조
- [x] `AutoStartUp.exe` / `AVNSysInit.exe` 재구성 및 레이아웃 확인
- [x] 주요 문자열/경로 주소 확인
- [x] 분기 주소와 조건 명령 확인
- [ ] 실기기/가상기기 실행 (범위 밖)
- [ ] 물리 복구 성공률 측정 (범위 밖)
- [ ] `.hdr`/`.spd` 내부 포맷 (미완)

---

## 7. 산출물 위치

| 산출물 | 경로 |
|--------|------|
| 보고서 | `docs/OpenCode-search/installation-recovery/00`~`07`, `EVIDENCE_VERIFICATION.md` |
| 디스어셈블리 | `build/gd13my-oem-recovery-20261204/*.asm` |
| 임포트/주소 | `build/gd13my-oem-recovery-20261204/*.json` |
| CE 모듈 이미지 | `build/gd13my-oem-recovery-20261204/AutoStartUp.exe.img`, `AVNSysInit.exe.img` |
| 도구 | `build/gd13my-oem-recovery-20261204/disasm_pe.py`, `annotate_imports.py` |
| 기존 게이트 테스트 | `tools/verify_gd13my_oem_gate.py` |
- **VERIFIED — 순정 CRC의 상위 분기 연결.** `tools/verify_gd13my_oem_gate.py`의 `manifest_crc_native_parent`는 `0x20af4`의 상위 호출에서 시작한다. 파일 I/O 자료와 텍스트 숫자 파싱을 대역으로 채우고 순정 `0x1dc78 → 0x3f074`의 CRC 계산·비교·반환을 그대로 실행했다. 원본은 `0x1dd58 → 0x1f694`에서 다음 매니페스트 처리 단계로 갔다. 손상본은 `0x1dd18 → 0x217d8`로 갔다. 파일 CRC 비교 `0x1e5e0`은 순정 전체 압축 볼륨에는 `0x1e5e8`, 후보와 손상 후보에는 `0x1e64c`를 택했다. 이 시험은 각 볼륨을 순정 CRC 함수로 계산하고 순정 매니페스트의 기대값과 비교한다. 후보에 일치하는 OEM 배포 매니페스트를 제공하는 경우와 민감한 쓰기 단계는 미검증이다.
- **VERIFIED — APP 형식 값과 업데이트 버전.** `0x17b00`의 `APP.hdr+0x20` 비교는 고정 리터럴 `0x01328dcc`를 읽는다. 순정 헤더는 길이·MD5 검사까지 진행했고 형식 워드를 바꾼 헤더는 `0x17b10`에서 거부되어 MD5 호출에 도달하지 않았다. 이는 설치된 SW 버전 비교와 별개인 아카이브 형식 검사다. 새로 확인한 설치기 버전 문자열도 APP 헤더·옵션 형식, 설치기 자체 버전 또는 MICOM 조회와 관련된다. `171|1`을 소비하는 코드, 현재 `.061`과 업데이트 `.061`의 비교 및 동일 버전 수용 조건은 **UNKNOWN**이다.
- **VERIFIED — 저장소 호출 경계.** 순정 `0x133e8`을 USB나 볼륨 없이 실행해 저장소 API 인자를 기록했다. 일반 저장소 구성은 선택된 파티션에 `DismountPartition → FormatVolumeEx → MountPartition`을 호출했다. 포맷이 실패하면 mount를 호출하지 않았고, mount 실패도 실패를 반환했다. `moviDISK` 비교 일치 대역은 `DeletePartition → CreatePartition`으로 갔다. 별도 `0x24c94` 구간의 `FormatStore` 성공·실패 분기도 순정 ARM으로 실행했다. 이 구간을 APP 전용 업데이트가 호출하는지는 **UNKNOWN**이다.
- **VERIFIED — 파일 및 보호.** APP 설치 본체와 별도 파일 처리 구간에는 `CreateFileW` 호출과 `SetFileAttributesW → DeleteFileW → MoveFileW` 호출이 있다. `0x21668` 및 `0x216c8`은 `install.a`와 앱 `.up` 삭제를 시도한다. `0x1ecd0`의 보호 준비는 대역에서 기존 속성 `0x12`를 `0x10`으로 바꿔 전달했고, 성공·실패 모두 열린 핸들을 닫았다. 이 함수가 호출하는 `SetPartitionAttributes`에는 보호 비트를 되돌리는 호출이 없다. 최종 보호 상태, 전체 파일 쓰기 및 섹터 범위, BSP·MICOM·부트로더·지도 영역 비접근은 **UNKNOWN**이다. 기존 MMC 사본 오버레이는 LBA 쓰기를 기록할 수 있지만 OEM 설치기부터 종료까지 실행한 저장소 추적이 없다. 결과는 `build/oem-safety-closeout/gates-complete.json`에 있다.

## 2026-12-06 순정 WinCE에서 OEM USB 미디어 연결

### P0 — 가상 USB와 파일 접근

- **VERIFIED (WinCE 에뮬레이터)** — 기존 MUSB 호스트에 읽기 전용 단일 LUN USB MSC/BOT 장치를 붙였다. 순정 USBMSC가 구성 1을 선택하고 GET_MAX_LUN, SCSI INQUIRY 및 READ CAPACITY를 호출했다. READ(10)은 LBA 0의 MBR, LBA 2048의 FAT32 부트 섹터, LBA 2080부터 이어지는 FAT에 도달했다. 64 MHz 게스트 시계의 75초 실행은 READ(10) 6,040건과 마지막 단일 섹터 요청 LBA 8109를 기록했다. 4.5 MHz의 140초 실행은 READ(10) 6,142건과 LBA 8211을 기록했다. 이 수치는 모델이 수신한 요청 수다. FAT1 끝은 LBA 8218이며 데이터 영역은 14358부터다.
- **VERIFIED (WinCE 에뮬레이터)** — 전체 내부 이미지와 stock DiskA는 읽기 전용으로 열었다. 임시 DiskA의 시작 프로그램 한 개를 탐침으로 교체했다. 순정 AutoStartUp이 탐침을 실행했고, 탐침은 순정 WinCE API로 DiskA의 Model.bin 59바이트를 읽었다. 이 초기 세 실행에서는 탐침의 DiskB 설치기 열기가 성공하지 않았다. 4.5 MHz에서 탐침의 대기 횟수를 늘린 240초 시험에서는 USBMSC가 LBA 2080부터 2,048섹터를 여러 차례 요청했고, BOT CSW 오류 1460과 클래스 리셋 5회를 기록한 뒤 guest_idle로 종료했다. 세 실행에서 내부 MMC 쓰기 명령과 오버레이 섹터는 0건이었다.
- **VERIFIED (WinCE 에뮬레이터)** — 64 MHz에서 같은 탐침을 140초 실행한 결과, 순정 WinCE가 DiskB의 install.exe MZ 헤더, i30_2013.ver, GD13MY/install.crc를 읽었다. WinCE CreateProcessW에는 인수 없이 DiskB의 순정 install.exe가 전달됐다. USBMSC가 LBA 5173088의 READ(10) 8섹터를 반복했고 BOT CSW 타임아웃 1460과 클래스 리셋을 기록했다. FAT 체인에서 이 요청은 install.exe 파일 오프셋 0x4b000이며 첫 1 KiB는 .pdata, 다음은 .rsrc에 속한다. 프로세스 생성 반환이나 설치기 엔트리 도달은 관측하지 못했다. 내부 MMC 쓰기와 오버레이는 모두 0건이다.
- **INFERRED (순정 하이브)** — default.hv에 USBHDProfile (0x23db8), FolderDiskB (0x23de6) 및 인접한 EnableCacheWarm (0x23e86)이 있고 USBDISK6 항목에도 FolderUSB Disk (0x282ce, 0x2855e)가 있다. 탐침 실행의 DiskB 파일 접근은 확인했으며 내부 프로필 선택 과정은 추론 범위다.
- **VERIFIED (WinCE 에뮬레이터)** — 64 MHz 150초 실행의 BOT/MUSB 계측에서 최근 동일한 4,096바이트 READ(10) 재시도 각각이 장치→컨트롤러 1,536바이트에서 멈췄다. 이 READ들의 CSW 송신량은 0바이트이며, 사이에 완료된 TEST UNIT READY와 REQUEST SENSE는 각각 13바이트 CSW를 전송했다. 컨트롤러는 수신 Mode 1 오류 21건과 Mode 0 수신 완료 12,374건을 기록했다. 현재 tools/gd13my_musb.py의 service_dma는 Mode 1 요청에 DMA_BUS_ERROR를 설정한다. 세 USB 파일의 이미지 사본은 순정 입력과 각각 SHA-256이 일치했다.
- **INFERRED** — 순정 로더에 필요한 다중 패킷 Mode 1 RX가 현재 실행의 첫 확인된 구현 공백이다. Mode 1 RX의 다중 패킷 수신과 RXCSR의 자동 요청·자동 제거, DMA_ADDR/DMA_COUNT 진행, 완료 IRQ 및 짧은 패킷 경계를 구현한 뒤 같은 READ(10)에서 4,096바이트와 13바이트 CSW가 분리 완료되는지 확인한다.
- **UNKNOWN** — 순정 OEM 설치기 엔트리, UI, 설치기가 읽는 버전·모델 값 및 설치기가 실제로 호출하는 Storage Manager API. [USB MSC BOT 규격](https://www.usb.org/document-library/mass-storage-bulk-only-10) · [T10 SCSI 명령 목록](https://t10.t10.org/lists/op-num.htm)

### P1–P3 — 전체 설치와 복구 판정

- **UNKNOWN (P1)** — 동일 버전 수용, CRC·MD5의 전체 실행 순서, 파티션 포맷·보호 복구, 쓰기 대상과 재부팅 후 119개 무결성. 현재 0건은 설치기 실행 이전의 관측이다. 설치 실행이 가능해지면 기본 읽기 전용 계측으로 분기를 확인하고, 폐기 시험은 RAM 오버레이로 내부 LBA를 계측한다. 보고서는 실제로 반영된 LBA 범위와 원본 MBR 파티션별 오버레이 섹터를 남긴다. 세션 간 재부팅 검증에는 오버레이를 새 폐기 이미지에 반영하여 다시 연결하는 기능이 필요하다. 내부 디스크 사본은 LBA 131070부터 시작한다. 이 앞의 원본 부트 영역 내용은 관측 범위 밖이며, MICOM이나 부트로더가 사용하는 별도 장치도 별도로 계측해야 한다.
- **HOLD (P2)** — 123개 후보는 오프라인 검증용이다. 공식 GD13MY install.ini는 BSP·APP·ACC·MAP·MICOM을 선택하며 APP·ACC·MAP 포맷이 설정되어 있다. 기존 순정 매니페스트 CRC 시험에서 변경 후보는 불일치했다. 정상 무결성 검증을 통과하는 APP 단독 배포 구성과 대상 범위는 미확인이다. 순정 APP 복원 쌍의 오프라인 검증 상태를 유지한다.
- **UNKNOWN (P3)** — 설치 중단, APP 실패 뒤 외부 복구 미디어 인식, 실제 복원과 119개 파일 대조. 전체 실행 경로가 확보되면 삭제·교체 중과 완료 직전의 MMC 쓰기 지점에 중단을 걸고, 각 오버레이를 독립 폐기 이미지로 보존해 재부팅한다. 순정 복구 코드가 외부 미디어를 열고 순정 파일을 복원한 뒤 119개를 대조해야 판정할 수 있다.

### 재현 자료

- 로컬 build/oem-full-execution의 stock-usb.img는 순정 배포 폴더의 파일 44개를 같은 상대 경로로 복사한 3 GiB MBR/FAT32 이미지다. 초기 JSON은 launcher-readonly.json, launcher-stock-clock.json, launcher-long-readonly.json이다. DiskB 마운트와 CreateProcessW 호출은 launcher-extended-64mhz.json에 있고, 전송·DMA 상세 근거는 launcher-bot-dma.json에 있다.
- tools/verify_gd13my_oem_media.py에 stock-diska.img, gd13my-media-v2.img, stock-usb.img 및 기존 CE ARM 컴파일러를 넘긴다. 기본값은 내부와 외부 모두 읽기 전용이다. --volatile-writes는 내부 MMC를 RAM으로 계측하며 외부 USB와 기존 파일은 계속 읽기 전용이다. DiskB 마운트에 도달한 64 MHz와 호스트 실행 제한 140초를 기본으로 적용했다. 초기 비교에 사용한 느린 게스트 시계는 --boot-clock-mhz 4.5로 설정한다.

## 2026-12-06 MUSB Mode 1 RX와 순정 설치기 로드

- **VERIFIED (호스트 모델)** — MUSB의 수신 DMA가 패킷별로 DMA 주소와 잔여량을 갱신한다. AUTOCLEAR가 설정된 전체 패킷을 비우고 AUTOREQ로 추가 IN을 요청한다. DMA 잔여량이 0이 되면 완료 IRQ를 기록한다. 짧은 패킷은 RXPKTRDY 및 잔여량을 유지하고 endpoint IRQ로 처리하며, 대기 중 취소와 분리는 자동 IN 요청을 해제한다. BOT 시험은 4,096바이트와 별도의 13바이트 CSW를 대조했다. [TI OMAP35x TRM §23.1.4](https://www.ti.com/lit/ug/spruf98y/spruf98y.pdf) · [Linux MUSB host RX](https://github.com/torvalds/linux/blob/master/drivers/usb/musb/musb_host.c#L1404-L1436) · [Linux Inventra DMA](https://github.com/torvalds/linux/blob/master/drivers/usb/musb/musbhsdma.c#L298-L316)
- **VERIFIED (순정 WinCE, 교체 탐침)** — build/oem-full-execution/launcher-mode1-readonly.json에서 Mode 1 RX 완료 248건과 CreateProcessW 성공을 관측했다. 순정 install.exe가 프로그램 시작과 normal mode를 기록했다. mode1-lba-proof.json에서 기존 장애 LBA 5173088의 READ(10) tag 21이 데이터 4,096바이트와 별도 CSW 13바이트를 전송했다. 이어서 u-com handler를 찾지 못했으며 탐침은 설치기 종료를 확인하지 못했다. 내부 MMC 오버레이에 반영된 섹터는 0건이다.
- **VERIFIED (순정 WinCE, 원래 시작 앱)** — mode1-stock-launcher.json에서 순정 UComH_New.exe 시작과 EXT_USB_On을 확인했다. 800×480 마지막 화면은 순정 터치 보정의 첫 십자 표식이었다. 이 시험 동안 설치기 열기 및 MMC 쓰기는 관측하지 않았다. 후속 mode1-stock-calibrated.json은 기존 뷰어의 보정 표식 5개와 확인 탭 1개를 입력했다. 보정 중 내부 MMC CMD24가 LBA 7999504에서 쓰기 보호로 거부됐다. 이 LBA는 DiskA3의 MBR 파티션 2에 속한다. 다음 실행은 해당 파티션에만 RAM 오버레이 쓰기를 허용한다.
- **VERIFIED (순정 시작 및 USB 삽입)** — mode1-stock-late-usb.json에서 순정 보정 저장을 마친 후 USB를 연결했다. 순정 LibUSB가 Mount를 기록했고 설치기는 자동 실행되지 않았다. 내부 MMC에서 RAM의 설정 파티션에만 쓰기 660건이 완료됐고 서로 다른 오버레이 LBA는 228개였다. 같은 실행의 APP·지도 파티션 오버레이는 0개다. 이는 부팅과 보정의 기록이다.
- **VERIFIED (순정 UComH 유지, 명시적 설치기 실행)** — mode1-with-stock-handler의 폐기용 DiskA에서 SAFPlayer 자리만 탐침으로 교체했다. 순정 UComH는 유지했다. 가상 USB 마운트 뒤 탐침의 CreateProcessW가 성공했고 원본 설치기가 정상 모드를 기록했다. 삽입만 수행한 순정 시작 시험과 별도로 취급한다.
- **VERIFIED (Android Auto USB 회귀 범위)** — mode1-aoa-regression-isolated에서 기존 시험 CA를 사용하는 격리 WinCE AOA 버전 교환과 상호 TLS가 완료됐다. 인증 코드 성공 반환도 확인했다. 이 실행의 영상 서비스와 영상 ACK는 미확인이다. Mode 0과 주변장치 단위 시험 34개, USB 저장소 시험 6개, 뷰어 시험 14개를 통과했다.
- **VERIFIED (순정 ARM 계측)** — mode1-native-installer.json의 명령어 바이트 대조로 install.exe 엔트리 0x3964c, FindWindowW 반환 HWND, 0x242c4와 0x24308의 두 WM_COPYDATA 호출 및 두 반환값 0을 확인했다. SysMag는 CStateStandBy에서 등록 실패를 기록한 뒤 DeviceID 0xe4/FunID 0x40을 받았다. 매니페스트 CRC 상위 호출 0x20af4는 관측되지 않았다. MMC 오버레이는 부팅·보정용으로 제한한 DiskA3에만 기록됐다.
- **INFERRED (순정 UComH 정적 분석)** — 등록 실패 로그 분기 0x18df4는 0x18104의 0 반환을 따른다. 0x18104는 [상태 객체+0xd4]의 장치 목록에서 요청 ID와 등록 상태를 검사한다. PATH_Av 등록과 설치기 0xe4 등록은 다른 판정이다. 이 목록의 정상 구성·OEM 시작 문맥이 다음 재개 지점이다.
- **UNKNOWN (정상 OEM 흐름)** — 모델·현재 버전 조회, 동일 버전, 실제 CRC·MD5 순서, MMC 쓰기, 보호 복원 및 중단 후 복구. 순정 시작 앱으로 시험한 뒤 판단한다. 123개 APP 후보는 HOLD이고 순정 무결성 검증 경로를 유지한다.

## 2026-12-06 순정 UComH 설치 시작 계약

- **VERIFIED (WinCE 실행)** — 기존 mode1-after-registration.json을 보존했다. PATH_Av 완료 뒤 재시도해도 CreateProcess 반환, 순정 설치기 엔트리 및 FindWindowW는 성공했고 두 WM_COPYDATA 반환은 0이었다. 새 ucomh-device-table.json에서 순정 UComH 코드 바이트를 확인하고 등록 함수 0x18104의 요청 ID 0xe4 및 장치 목록 30개를 읽었다. 목록에 0xe4가 없었으며 0x18df4의 등록 실패 분기로 갔다. 매니페스트 검사 0x20af4는 관측되지 않았다. 순정 시작 시의 자동 USB 마운트와 SAFPlayer 자리를 탐침으로 사용한 별도 실행을 구분한다.
- **VERIFIED (순정 정적 분석)** — UComH App 디스패처 0x22298은 장치 0x60과 기능 0x61에 0x1da18을 호출한다. 첫 데이터 바이트 1과 DiskB 파일 조회가 충족되면 0x1aa20이 CopyFileW로 DiskB/install.exe를 Temp/install.exe에 복사한다. ReadyUpgrade 0x13948과 WinOff 0x19ba0은 App 0xd4, 기능 0x62, 첫 데이터 바이트 1을 검사한다. 두 경로는 이어서 0x149cc의 CreateProcessW로 Temp/install.exe를 시작한 뒤 0x15c00에 장치 0xe4, 이름 upgrade, 생성된 프로세스 핸들을 전달한다. USB 삽입과 수동 실행 시험에서는 이 순정 준비·승인 경로를 밟지 않았다.
- **VERIFIED (순정 ARM, stdio 대역)** — verify_gd13my_oem_gate.py의 --installed-model은 순정 0x1982c 모델 파일 파서 및 0x1d71c 비교 함수를 실행한다. 설치본과 배포 세 모델 파일에 대해 fopen, fgets, strchr, fclose와 로그 출력만 대역으로 연결했다. 순정 비교 결과는 GD13MY 1, GD 및 GD14MY 0이다. 시험은 모델 검사 플래그를 활성화한 비교 진입점에 한정한다. 같은 변종의 SW 버전 재설치를 판정하는 경로는 미확인이다. 추출한 순정 APP 실행 파일과 DLL에서는 i30_2013.ver 및 i30_2013 고정 ASCII/UTF-16LE 문자열을 찾지 못했다. 이는 문자열 검색 범위이며 동적 경로와 외부 배포 도구의 소비 여부는 미확인이다.
- **UNKNOWN** — 실제 0x60/0x61과 0xd4/0x62 App 이벤트의 송신 프로그램, OEM UI 승인, 설치기 전체 모델·버전 검사, 동일 버전, 실제 CRC·MD5 순서 및 설치 전후 보호와 무결성. 순정 App 이벤트 송신 경로를 재현한 뒤 Temp 설치기 시작과 e4 등록부터 확인한다. 해당 이벤트나 등록 성공값을 주입한 결과는 순정 흐름의 근거로 사용하지 않는다.
- **HOLD** — 최신 실행에서 MMC 쓰기 완료 760건과 오버레이 LBA 252개는 RAM에 허용한 설정 파티션 DiskA3에 속한다. APP과 지도에는 오버레이가 없었다. 이 결과에서 설치기의 실제 쓰기 범위를 판단할 수 없다. APP 전용 매니페스트 수용과 외부 복구는 검증되지 않았다. OpenCode의 로컬 보고서 01–09가 기존 기준이다. 이 경로에 추가 보고서는 없었다.

## 2026-12-06 순정 업데이트 UI 송신 경로

- **VERIFIED (순정 정적 분석)** — GDdNavi.exe의 내부 명령 0x05000000 분기 VA 0xe243c–0xe24a8은 장치 0x60·기능 0x61을 만들고, 인수 1은 USB 준비 값 1로 직렬화한다. 같은 디스패처의 명령 0x05000003 분기 0xe24ac–0xe24ec는 장치 0xd4·기능 0x62 및 전달된 선택 값을 직렬화한다. 양쪽 모두 0xe28f8에서 순정 COREDLL SendMessageW(ordinal 868)로 WM_COPYDATA를 보낸다. LibSystem.dll에도 같은 규약의 lSystemRequestUpgrade 및 lSystemSendUserChoice 래퍼가 있다. 이번 순정 내비 송신 경로는 GDdNavi 자체 명령에서 확인했다.
- **VERIFIED (WinCE 화면·로그)** — 기존 순정 GDdNavi를 게스트에서 실행하고 가상 터치로 주행 주의 화면의 동의 버튼을 눌렀다. SysMag가 BUTTON_PUSH_AGREE_ON을 처리했다. 기존 내비 시작 보정과 호스트 GLES 모델을 사용했다. 순정 내비 로그의 SW 버전은 배포 버전과 같은 GD13MY.KOR.SOP.00.061이다. 버전 표시 대조 범위다.
- 현대의 표준형 1·2세대 안내에 따라 시스템 정보, S/W 정보, USB 업데이트, 확인 팝업 순서로 화면을 찾는다. 실제 순정 화면과 GDdNavi·UComH 계측을 함께 확인한다. [현대 공식 업데이트 안내](https://update.hyundai.com/KR/KO/updateGuide/infotainment)

- **VERIFIED (순정 WinCE, 화면 조작)** — oem-ui-gl 실행에서 주행 주의 동의 이후 NAVIMENU, 시스템정보, SW정보, USB 업데이트 순으로 이동했다. SW 화면은 GD13MY.KOR.SOP.00.061을 표시했다. USB 업데이트 입력에 SysMag가 GDdNavi의 0x60/0x61 및 데이터 1을 처리했고, 환경 검사 안내 후 업데이트 확인 팝업이 표시됐다. 팝업의 예를 눌렀을 때 0xd4/0x62 및 데이터 1이 도착했다. 화면과 입력 목록은 build/oem-full-execution/oem-ui-gl-*에 보관한다.
- **VERIFIED (순정 설치기 등록)** — uComH의 복사 함수 0x1aa20이 실행됐고 BootTrace에서는 DiskB/install.exe 및 temp/install.exe 열기, temp/install.exe CreateProcessW를 기록했다. UComH 0x15c00이 0xe4를 추가했고 0x18104의 실제 장치 목록에 0xe4가 들어갔다. SysMag는 upgrade 등록 완료를 기록했다. 설치기의 두 WM_COPYDATA 호출은 모두 0을 반환했다. 두 번째 메시지의 0xe4/0x40이 순정 준비 상태에 도착한 뒤 순정 설치기는 DiskB를 찾아 INI를 읽고 설치기 모델 검사 0x1d71c를 실행했다. 별도 설치기 실행 탐침과 등록·승인 대역을 사용하지 않았다.
- **VERIFIED (실행 경계 및 MMC)** — 순정 설치기 로그는 모델 검사 다음 get micom version까지 도달했다. 관측 기간에 매니페스트 CRC 상위 0x20af4가 실행되지 않았고 guest_idle로 끝났다. 이 실행의 설정 쓰기 6,654건과 고유 오버레이 LBA 2,230개는 RAM DiskA3 범위다. APP·지도 쓰기는 시험 하네스에서 허용하지 않았다. 현재 .061과 배포 .061의 같은 버전 조합에서 초기 승인은 관측했으며 전체 설치기의 동일 버전 수용은 미확인이다.
- **VERIFIED (정적 분석·호스트 모델)** — install.exe 0x1d8e0은 0x1d82c에서 MIM에 e0 01 82를 쓰고, 읽은 프레임 길이를 확인한 뒤 장치 e0/응답 92에서만 0x1da28의 버전 페이로드로 진행한다. 기존 MicomCdp에 동일 요청 프레임을 준 호스트 시험에서 전송 ACK 16 01 06 07만 반환됐다. 순정 WinCE 시험에 버전 페이로드를 주입하지 않았다. 후속 계측은 0x1d8e0, 읽기 반환 0x1d978 및 페이로드 0x1da28을 기록하고 가상 MICOM의 최근 요청을 보존한다.
- **HOLD** — 다음은 신뢰할 수 있는 순정 MICOM 버전 응답 자료와 게스트 MIM 읽기 상태의 대조다. 실제 CRC·MD5, 저장소 쓰기와 보호 범위, 완료·재부팅 및 외부 복구가 확인돼야 APP 전용 123개 후보의 설치 판정을 진행할 수 있다.

## 2026-12-06 순정 MICOM 버전 응답

- **VERIFIED (원본 패키지·V850 정적 분석)** — stock GD13MY MICOM.hdr와 MICOM.spd.000을 기존 도구로 풀어 헤더와 청크 MD5를 검증했다. 멤버 1개, 1 MiB, SHA-256 5ef895ca4f0b576a3607384dcd3595948a4895e53a736dc361d6b6c39d68a3b8이다. 리셋 벡터의 V850 JR은 0x40b4로 향한다. 데이터 0x3660과 송신 처리부 초기화 0x3ff70–0x40020은 GD13_I.K0R.SOP.150226.013으로 일치한다. 이전 사용자의 순정 정보 사진 기록은 화면 표기를 KOR로 남겼다. 전송용 0 문자는 바이너리 근거로 유지했다. [Renesas V850 명령 규약](https://www.renesas.com/en/document/mah/v850-familytm-architecture?language=en#page=65)
- **VERIFIED (순정 양쪽 코드)** — install.exe 0x1d8e0/0x1d82c는 MIM에 e0 01 82를 쓴다. 순정 MICOM 0x4061a–0x40622의 82 분기는 0x4033a에서 e0 21 92와 32바이트 버전 필드를 만들며, 문자열 뒤를 0으로 채운다. 순정 설치기의 0x1d978 이후 길이 비교는 MIM 데이터가 35바이트일 때 e0/92를 해석하고 0x1da28에서 32바이트를 WCHAR로 넓힌다. CDP 전송은 16 시작, 시퀀스, 데이터, XOR 검사값을 사용한다. MICOM은 0x42ab2에서 수신 XOR을 검사하고, 0x40d52의 제어 응답과 데이터 응답을 별도로 만든다.
- **VERIFIED (호스트 모델)** — OEM 시험의 --micom-stock-dir는 SHA-256이 일치하는 위 순정 멤버에서 읽은 버전 필드만 사용한다. UART 전송 ACK를 유지한 뒤 e0 21 92 응답을 별도 프레임으로 전달한다. 손상된 요청에는 응답이 없고, 동일 시퀀스 재전송에는 ACK만 확인했다. 일반 에뮬레이터 설정에는 이 버전 필드를 추가로 지정하지 않으면 이전 기본 응답이 유지된다.
- 순정 부팅 로그에서 독립 실기 e0/92 원시 캡처는 찾지 못했다. 근거는 순정 송신·수신 코드, 검증된 공식 V850 이미지 및 에뮬레이터 전송이다.

- **VERIFIED (순정 WinCE 부팅)** — oem-micom-retry.json은 순정 게스트의 e0 01 82 요청을 기록했다. 같은 실행의 순정 SysMag가 e0/92 및 시작 바이트 47 44를 처리했고, GDdNavi는 기능 72의 펌웨어 버전 필드로 GD13_I.K0R.SOP.150226.013을 출력했다. 부팅·주변장치·뷰어 집중 시험 56개를 통과했다. 준비 입력 전에 제한 시간이 종료된 이 실행은 설치기 파싱 근거에서 제외한다.

- **VERIFIED (순정 설치기 게스트)** — oem-micom-install 실행의 순정 S/W 정보 화면에 펌웨어 필드가 표시됐다. 순정 팝업에서 예를 눌러 실행한 install.exe가 모델 검사 뒤 ver: GD13_I.K0R.SOP.150226.013, 이어 오디오 설정과 verifying...를 출력했다. oem-micom-install-version.png와 oem-micom-install-verifying.png에 화면을 보관했다. 저장매체는 순정 USB이며 MCU 버전 응답만 검증된 순정 이미지에서 모델링했다. 내부 쓰기는 DiskA3 RAM 범위로 제한했다.
