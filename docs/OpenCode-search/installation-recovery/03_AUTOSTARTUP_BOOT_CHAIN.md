# GD13MY OEM 설치/복구 리서치 — 03 AutoStartUp 부팅 체인

> **문서 ID**: IR-03
> **상태**: 정적 분석 (CE ROM 모듈 재구성 + ARM 디스어셈블리)
> **대상**: `AutoStartUp.exe` (CE ROM 내부 모듈)
> **기준 커밋**: `0e7cb1c`
> **증거 산출물**: `build/gd13my-oem-recovery-20261204/AutoStartUp.exe.img`, `.layout.json`, `.asm`

---

## 1. 재구성 방법

`AutoStartUp.exe` 는 일반 파일이 아니라 `firmware/extracted/GD13MY/BSP/0002dfc7_kernel`
CE BIN 안에 들어 있는 모듈이다. 기존 `tools/phase1_rom.py` + `tools/vendor/wince-decompr`
경로로 평탄 이미지를 재구성했다.

| 항목 | 값 | 등급 |
|------|-----|------|
| E32 오프셋 | `0x56428f` | **VERIFIED** |
| ImageBase | `0x00010000` | **VERIFIED** |
| Entry | `0x00012160` (RVA `0x2160`) | **VERIFIED** |
| VirtualSize | 20,480 B | **VERIFIED** |
| Subsystem 버전 | 6.0 | **VERIFIED** |
| Stack reserve | 65,536 B | **VERIFIED** |

| 섹션 | RVA | VirtualSize | 저장 바이트 | 압축 | 플래그 |
|------|-----|-------------|-------------|------|--------|
| 0 | `0x1000` | 5,464 | 5,632 | 아니오 | `0x60000020` |
| 1 | `0x3000` | 160 | 512 | 아니오 | `0xc0300040` |
| 2 | `0x4000` | 136 | 512 | 아니오 | `0x40300040` |

> 재구성 이미지는 **파일 오프셋 = VA − 0x10000** 로 인덱싱한다.
> 이는 RVA 기반 평탄 매핑이며, 섹션별 파일 오프셋과 다를 수 있다.

---

## 2. 실행 진입 체인

```text
0x12160  E32 entry
   ├─ 0x121f4  CRT/전역 초기화
   └─ 0x120e8  WinMain 계열
        ├─ 0x123fc  초기화
        └─ 0x11cf8  부팅/복구 분기 본문
             ├─ 0x12370  종료 처리
             └─ 0x12388  종료 처리
```

`0x12160` 은 원래 인자 4개(`r0`~`r3`)를 보존했다가 `0x120e8` 에 그대로 넘긴다.

---

## 3. 부팅 분기 본문 `0x11cf8`

```asm
0x11d00  ldr  r0, =0x11840        ; "CheckForceformat  "
0x11d04  bl   0x11fd0             ; 디버그 출력
0x11d08  bl   0x11b90             ; writable.cgf / 파티션 보호
0x11d0c  bl   0x11894             ; GPIO 강제 업데이트 검사
0x11d10  cmp  r0, #1
0x11d14  bne  0x11e0c             ; != 1 → 정상 부팅 경로
```

| 단계 | 호출 | 의미 | 등급 |
|------|------|------|------|
| 1 | `0x11fd0` | `"CheckForceformat  "` 출력 | **VERIFIED** |
| 2 | `0x11b90` | `writable.cgf`/파티션 보호 설정 | **VERIFIED** (호출), 세부 **PARTIAL** |
| 3 | `0x11894` | GPIO 4바이트 읽기 | **VERIFIED** |
| 4 | `0x11d10` | 반환값이 정확히 `1` 일 때만 강제 업데이트 | **VERIFIED** |

---

## 4. GPIO 강제 업데이트 검사 `0x11894`

```asm
0x1189c  ldr  r0, =0x112cc        ; "GIO1:"
0x118d0  bl   0x11fe0             ; CreateFileW 계열
0x118d8  cmn  r5, #1
0x118dc  bne  0x118ec             ; 열기 성공
0x118e0  ldr  r0, =0x11294        ; "GPIO Driver Open Failed!!"
0x118e4  bl   0x11fd0
0x118e8  b    0x11930

0x118ec  ldr  r1, =0x00220c0c     ; IOCTL 코드
0x118f8  mov  r3, #4
0x11900  mov  r0, r5
0x11914  bl   0x11fc0             ; DeviceIoControl 계열
0x1191c  bne  0x1192c
0x11920  ldr  r0, =0x11264        ; "GPIO GET BIT Failed!"
0x1192c  ldr  r4, [sp,#0x10]      ; 4바이트 결과
0x11938  mov  r0, r4
```

| 사실 | 등급 |
|------|------|
| 디바이스 이름 문자열 `GIO1:` | **VERIFIED** |
| IOCTL 코드 `0x00220c0c` | **VERIFIED** |
| 4바이트 입출력 버퍼 사용 | **VERIFIED** |
| 열기 실패 시 `"GPIO Driver Open Failed!!"` 출력 후 0 반환 | **VERIFIED** |
| IOCTL 실패 시 `"GPIO GET BIT Failed!"` 출력 | **VERIFIED** |
| 반환값이 GPIO 비트/레지스터 값이라는 해석 | **HYPOTHESIS** |
| 어떤 물리 버튼/핀이 이 비트인지 | **UNKNOWN** |

> `GIO1:` 은 CE 스트림 디바이스 이름이며, `0x00220c0c` 는 드라이버별 IOCTL 이다.
> 코드 값만으로는 "강제 업데이트 스위치"라는 의미를 증명할 수 없다. 문자열과 분기 구조가
> 정황 근거다 (**PARTIAL**).

---

## 5. 강제 업데이트 경로 (GPIO == 1)

```asm
0x11d18  ldr  r0, =0x11800        ; "ChkMode:AVN_Force_Update!!!!"
0x11d24  bl   0x120d0             ; Sleep 계열
0x11d2c  ldr  r4, =0x1306c        ; 경로 포인터 테이블
0x11d30  ldr  r1, [r4,#0x14]      ; \Temp\AVNRecovery.exe
0x11d34  ldr  r0, [r4,#0x0c]      ; \DiskB\AVNRecovery.exe
0x11d38  bl   0x120c0             ; CopyFileW 계열

0x11d40  bne  0x11d8c             ; 복사 성공
0x11d48  bl   0x12040             ; GetLastError 계열
0x11d54  bl   0x11fd0             ; "AVNRecovery.exe copy error %d"
0x11d58  ldr  r1, [r4,#0x14]      ; \Temp\AVNRecovery.exe
0x11d5c  ldr  r0, [r4,#0x10]      ; \DiskA\AVNRecovery.exe
0x11d64  bl   0x120c0             ; 두 번째 시도

0x11d8c  ldr  r6, [r4,#0x14]      ; \Temp\AVNRecovery.exe
0x11d90  ...                       ; SHELLEXECUTEINFO 구성 (cbSize 0x3c)
0x11de8  bl   0x120b0             ; ShellExecuteEx 계열
0x11dec  bne  0x11e04             ; 성공 → "Run %s"
0x11df4  bl   0x12040
0x11df8  ldr  r0, =0x11764        ; "System Rescue mode!!!"
0x11dfc  bl   0x11fd0
0x11e00  b    0x11f58             ; explorer.exe 로 대체 실행
```

### 5.1 경로 포인터 테이블 `0x1306c`

`.data` 실제 값:

| 주소 | 값 | 문자열 |
|------|-----|--------|
| `0x1306c` | `0x11160` | `\DiskA\Application\UComH_New.EXE` |
| `0x13070` | `0x11120` | `\DiskA\Application\UComH_New.up` |
| `0x13074` | `0x110fc` | `\DiskA\install.a` |
| `0x13078` | `0x110cc` | `\DiskB\AVNRecovery.exe` |
| `0x1307c` | `0x1109c` | `\DiskA\AVNRecovery.exe` |
| `0x13080` | `0x11070` | `\Temp\AVNRecovery.exe` |
| `0x13084` | `0x1103c` | `\Windows\AVNRecovery.exe` |
| `0x13088` | `0xffffffff` | 종료 마커 |

| 사실 | 등급 |
|------|------|
| 테이블/문자열 7개 + 종료 마커 | **VERIFIED** |
| `DiskB` → `Temp` 먼저, 실패 시 `DiskA` → `Temp` | **VERIFIED** |
| `Temp` 사본을 `ShellExecuteEx` 로 실행 | **VERIFIED** |
| 실행 인자 유무 | **UNKNOWN** (이 경로에서 파라미터 설정 미확인) |
| `UComH_New` 항목의 사용처 | **UNKNOWN** (본 분기에서 미참조) |
| 실행 실패 시 `\Windows\explorer.exe` 로 대체 | **VERIFIED** |

> `AVNRecovery.exe` 가 `/emergency` 인자를 받는 것은 **AVNRecovery 내부**에서 설정한다
> (04 문서). 여기서는 인자를 넘기지 않는다.

### 5.2 `writable.cgf` / 파티션 보호 `0x11b90`

```asm
0x11ba4  ldr  r0, =0x11674        ; "\DiskA3\writable.cgf"
0x11ba8  bl   0x12090             ; GetFileAttributes 계열
0x11bac  cmn  r0, #1
0x11bb0  bne  0x11cb8             ; 이미 존재 → 아무 것도 안 함

0x11bb4  ldr  r0, =0x11668        ; "DSK1:"
0x11bb8  bl   0x12080             ; OpenStore 계열
0x11bdc  ...                       ; "Part00", "Part02"
0x11c10  bl   0x12070             ; OpenPartition
0x11c48  bl   0x12060             ; GetPartitionInfo
0x11c6c  orr  r1, r3, #2
0x11c70  bl   0x12050             ; SetPartitionAttributes
0x11cac  bl   0x11fd0             ; "moviNAND protection succeed."
```

| 사실 | 등급 |
|------|------|
| `\DiskA3\writable.cgf` 가 있으면 즉시 복귀 | **VERIFIED** |
| 없으면 `DSK1:` → `Part00`/`Part02` 열기 시도 | **VERIFIED** |
| `SetPartitionAttributes(handle, attrs \| 2)` 호출 | **VERIFIED** |
| 성공 시 `"moviNAND protection succeed."` 출력 | **VERIFIED** |
| 보호 속성 비트 `2` 의 정확한 의미 | **UNKNOWN** |
| `writable.cgf` 의 생성 주체 | **UNKNOWN** |

> 실패 문자열: `"OpenStore fail!!! (err:%d)"`, `"OpenPartition fail!!! (err:%d)"`,
> `"GetPartitionInfo fail!!! (err:%d)"`, `"SetPartitionAttributes fail!!! (err:%d)"`.

---

## 6. 정상 부팅 경로 (GPIO != 1)

```asm
0x11e0c  bl   0x11958             ; TOUCH CalibCheck 조회
0x11e14  cmp  r0, #0
0x11e18  bne  0x11eb4             ; 이미 캘리브레이션 됨 → 건너뜀
0x11e1c  ...                       ; SHELLEXECUTEINFO 구성
0x11e2c  ldr  r4, =0x11730        ; "Touch_Calib.EXE"
0x11e78  bl   0x120b0             ; ShellExecuteEx
0x11e84  bl   0x12040             ; 실패 시 GetLastError
0x11e90  ldr  r0, =0x116f8        ; "ERROR!!! Not Exec %s(%d)"
0x11e98  ...                       ; explorer.exe 로 대체
```

### 6.1 캘리브레이션 확인 `0x11958`

```asm
0x11960  ldr  r1, =0x11384        ; "HARDWARE\DEVICEMAP\TOUCH"
0x11968  mov  r3, #0xf003f        ; KEY_ALL_ACCESS 계열
0x11974  mov  r0, #0x80000002     ; HKEY_LOCAL_MACHINE
0x1197c  bl   0x12010             ; RegOpenKeyEx 계열
0x11998  ldr  r1, =0x11320        ; "CalibCheck"
0x119c0  bl   0x12000             ; RegQueryValueEx 계열
0x119ec  ldr  r3, [sp,#0x10]      ; 값
0x119f4  bne  0x11990
0x119f8  mov  r0, #1
```

| 사실 | 등급 |
|------|------|
| `HKLM\HARDWARE\DEVICEMAP\TOUCH` 의 `CalibCheck` 조회 | **VERIFIED** |
| 값이 0 이 아니면 1 반환, 0 이면 0 반환 | **VERIFIED** |
| 1 = "캘리브레이션 완료" 해석 | **HYPOTHESIS** |
| 오류 시 `"TOUCH_CALIB:RegQueryValueEx error"`, 키 없음 시 `"TOUCH_CALIB:Not found registry Key"` | **VERIFIED** |

### 6.2 `install.a` 존재 확인 `0x11a18`

```asm
0x11a2c  ldr  r0, [r4,#8]         ; \DiskA\install.a
0x11a38  mov  r1, #0x80000000     ; GENERIC_READ
0x11a48  bl   0x11fe0             ; CreateFileW 계열
0x11a4c  cmn  r0, #1
0x11a50  bne  0x11a74             ; 존재
0x11a54  bl   0x12040
0x11a58  cmp  r0, #2              ; ERROR_FILE_NOT_FOUND
0x11a5c  beq  0x11b5c             ; 없음 → 조용히 복귀
0x11a6c  ldr  r0, =0x114bc        ; "%s File Error(%d)"
0x11a74  ldr  r0, =0x114a4        ; "%s exist"
```

| 사실 | 등급 |
|------|------|
| `\DiskA\install.a` 를 읽기 전용으로 열어 존재 확인 | **VERIFIED** |
| 존재 시 `"%s exist"`, 없음(오류 2) 시 무출력 | **VERIFIED** |
| 두 파일을 이용한 설치 후 실행 파일 교체 | **VERIFIED** |

`install.a`가 있으면 `0x11aa0`이 `\DiskA\Application\UComH_New.up`도 연다. `.up`까지 있으면 `0x11ae0`이 `DeleteFileW(UComH_New.EXE)`를 호출하고, `0x11b24`가 `MoveFileW(UComH_New.up, UComH_New.EXE)`를 호출한다. ROM IAT의 `0x13020`은 COREDLL ordinal 165, `0x1301c`는 ordinal 163이다. 실패한 이동 뒤에도 호출자는 정상 `CreateProcessW` 시도를 이어간다. 이 삭제·이동의 순서는 폐기용 FAT 사본과 ARM API 대역에서 재현했다. 삭제와 이동 사이의 전원 중단이나 실패를 원자적으로 복구하는 경로는 확인되지 않았다.

### 6.3 정상 셸 실행

```asm
0x11eb4  bl   0x11a18             ; install.a 확인
0x11eb8  ldr  r4, =0x1306c
0x11ec4  ldr  r0, [r4]            ; \DiskA\Application\UComH_New.EXE
0x11ee8  bl   0x120a0             ; CreateProcess 계열
0x11eec  bne  0x11f68             ; 성공
0x11ef4  bl   0x12040             ; 실패
0x11f0c  ...                       ; SHELLEXECUTEINFO 구성
0x11f18  ldr  r3, =0x116a0        ; "open"
0x11f3c  ...                       ; lpFile = \Windows\explorer.exe
0x11f60  bl   0x120b0             ; ShellExecuteEx
```

| 사실 | 등급 |
|------|------|
| 정상 경로에서 `\DiskA\Application\UComH_New.EXE` 실행 시도 | **VERIFIED** |
| 실패 시 `"ERROR!!! Not Exec %s(%d)"` | **VERIFIED** |
| 최종 대체로 `\Windows\explorer.exe` (`open`) 실행 | **VERIFIED** |
| `UComH_New.EXE` 가 무엇인지 | **UNKNOWN** (파일 자체 미분석) |

---

## 7. 문자열 주소 요약

| 주소 | 문자열 |
|------|--------|
| `0x11264` | `GPIO GET BIT Failed!` |
| `0x11294` | `GPIO Driver Open Failed!!` |
| `0x112cc` | `GIO1:` |
| `0x112d8` | `TOUCH_CALIB:RegQueryValueEx error` |
| `0x11320` | `CalibCheck` |
| `0x11338` | `TOUCH_CALIB:Not found registry Key` |
| `0x11384` | `HARDWARE\DEVICEMAP\TOUCH` |
| `0x114e4` | `moviNAND protection succeed.` |
| `0x11528` | `SetPartitionAttributes fail!!! (err:%d)` |
| `0x11580` | `GetPartitionInfo fail!!! (err:%d)` |
| `0x115c8` | `OpenPartition fail!!! (err:%d)` |
| `0x1160c` / `0x1161c` | `Part00` / `Part02` |
| `0x1162c` | `OpenStore fail!!! (err:%d)` |
| `0x11668` | `DSK1:` |
| `0x11674` | `/DiskA3/writable.cgf` |
| `0x116a0` | `open` |
| `0x116b0` | `\DiskA\Application\Touch_Calib.EXE` |
| `0x116f8` | `ERROR!!! Not Exec %s(%d)` |
| `0x11730` | `Touch_Calib.EXE` |
| `0x11750` | `Run %s` |
| `0x11764` | `System Rescue mode!!!` |
| `0x11794` | `\Windows\explorer.exe` |
| `0x117c0` | `AVNRecovery.exe copy error %d` |
| `0x11800` | `ChkMode:AVN_Force_Update!!!!` |
| `0x11840` | `CheckForceformat  ` |

---

## 8. 미확인 항목

| ID | 항목 | 상태 |
|----|------|------|
| A-01 | E32 임포트 이름 해석 (호출 API 명칭) | PARTIAL |
| A-02 | `GIO1:` IOCTL `0x00220c0c` 의 비트 정의 | UNKNOWN |
| A-03 | GPIO=1 이 실제로 어떤 스위치/버튼인지 | UNKNOWN |
| A-04 | `SetPartitionAttributes` 속성 비트 2 의 의미 | UNKNOWN |
| A-05 | `writable.cgf` 생성 주체/시점 | UNKNOWN |
| A-06 | `install.a` 존재 확인의 목적 | UNKNOWN |
| A-07 | `UComH_New.EXE` 의 정체 | UNKNOWN |
| A-08 | 강제 업데이트 경로의 실행 인자 | UNKNOWN |
