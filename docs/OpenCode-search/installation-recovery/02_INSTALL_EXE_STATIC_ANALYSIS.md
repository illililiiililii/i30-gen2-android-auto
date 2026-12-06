# GD13MY OEM 설치/복구 리서치 — 02 install.exe 정적 분석

> **문서 ID**: IR-02
> **상태**: 정적 분석 (Capstone ARM 디스어셈블리 + PE 임포트 해석)
> **대상**: `firmware/original/install.exe`
> **SHA-256**: `cfe2ea0e84f2bc4fce518315e7e432a89321e2935bc413b0bcaef6774735272a`
> **기준 커밋**: `0e7cb1c`
> **증거 산출물**: `build/gd13my-oem-recovery-20261204/install.annotated.asm`

---

## 1. PE 기본 사실

| 항목 | 값 | 등급 |
|------|-----|------|
| 파일 크기 | 346,112 B | **VERIFIED** |
| MD5 | `bfc1bc95fa72ff12d47f94b4faa1bf02` | **VERIFIED** |
| SHA-256 | `cfe2ea0e84f2bc4fce518315e7e432a89321e2935bc413b0bcaef6774735272a` | **VERIFIED** |
| Machine | `0x01c2` (ARM) | **VERIFIED** |
| Subsystem | 9 (Windows CE GUI), 버전 6.0 | **VERIFIED** |
| ImageBase | `0x00010000` | **VERIFIED** |
| AddressOfEntryPoint | `0x0003964c` | **VERIFIED** |
| SizeOfImage | `0x0005b000` | **VERIFIED** |
| CheckSum | 0 | **VERIFIED** |
| Security directory | 없음 (0) | **VERIFIED** |
| 임포트 | `COREDLL.dll` ordinal 299개 + `FATUTIL.dll!FormatVolumeEx` | **VERIFIED** |
| `FormatVolumeEx` IAT | `0x000584b0` (thunk 호출 `0x3ec78`) | **VERIFIED** |

> 디스어셈블리는 Capstone ARM 모드로 수행했다. 머신 값이 ARM 이므로 기존 분석 관례를 따랐으나,
> ARM/Thumb 혼용 여부는 정적으로 확정하지 않았다 (07 문서 U-01).

### 1.1 실행 진입 체인

```text
0x3964c  PE entry
   └─ 0x395d4  CRT 초기화
        └─ 0x44528  WinMain thunk (bl 0x445e0)
             └─ 0x445e0  실제 WinMain 본문
```

`0x445e0` 초반에서 `0x27b68`(명령줄/전역 초기화 추정)과 `0x2dc60` 을 호출한다.
`0x44558` 은 `GetModuleFileNameW` + `_wcsicmp` 로 실행 파일 경로를 비교하는 보조 함수다.

---

## 2. 전역 상태와 경로 문자열

`install.exe` 는 경로/모드를 전역 변수에 캐시한다. `.data` 의 실제 값을 읽어 확인했다.

| 전역 | 값(문자열/의미) | 설정 지점 | 등급 |
|------|------------------|-----------|------|
| `0x59cbc` | `\DiskA` | `0x44a08` | **VERIFIED** |
| `0x59cc0` | `UComH_new` | `0x44a28` | **VERIFIED** |
| `0x59cc8` | `bootloader`, `flasher` (포인터 배열) | `0x44a70` | **VERIFIED** |
| `0x59d10` | `\DiskB` | 초기화 | **VERIFIED** |
| `0x59d14` | `StopSPI2.exe` | 초기화 | **VERIFIED** |
| `0x59d18` | `install.ini` | 초기화 | **VERIFIED** |
| `0x59d1c` | `install.crc` | 초기화 | **VERIFIED** |
| `0x59d20` | `/Deck` | 초기화 | **VERIFIED** |
| `0x59d24` | `MIM1:` | 초기화 | **VERIFIED** |
| `0x59cfc` | 실행 상태 정수 (1/2/3/4) | `0x1c4c0` 계열 | **VERIFIED**(값), 의미 **PARTIAL** |
| `0x59d34` | 설치기 싱글턴 객체 | 생성자 | **VERIFIED** |

싱글턴 객체 `0x59d34` 의 관찰된 필드 오프셋:

| 오프셋 | 관찰 | 등급 |
|--------|------|------|
| `+0x18` | 모드 정수 (1/2/3), `0x19428` 파서가 기록 | **VERIFIED** |
| `+0x1b0` | 하위 객체/상태 | **UNKNOWN** |
| `+0x1b8` | 플래그 | **UNKNOWN** |
| `+0x1b9` | `/Deck` 관련 플래그로 추정 | **HYPOTHESIS** |
| `+0x1ba` | 플래그 | **UNKNOWN** |
| `+0x1d0`..`+0x1d6` | 상태 | **UNKNOWN** |
| `+0x1da` | 플래그 | **UNKNOWN** |

---

## 3. 명령줄 파서 `0x19428`

```asm
0x19428  push {r4,r5,lr}
0x1943c  ldr  r0, =0x498f8    ; "normal"
0x19444  str  #0, [r4,#0x18]
0x19448  bl   _wcsicmp
0x19450  moveq r3,#1
0x19454  streq r3,[r4,#0x18]

0x1945c  ldr  r0, =0x498e4    ; "emergency"
0x19464  bl   _wcsicmp
0x1946c  moveq r3,#2
0x19470  streq r3,[r4,#0x18]

0x19478  ldr  r0, =0x498d4    ; "source"
0x19480  bl   _wcsicmp
0x19488  moveq r3,#3
0x1948c  streq r3,[r4,#0x18]
```

| 인자 문자열 | 모드 값 | 등급 |
|-------------|:-------:|------|
| `normal` | 1 | **VERIFIED** |
| `emergency` | 2 | **VERIFIED** |
| `source` | 3 | **VERIFIED** |
| 그 외/미지정 | 0 (초기값) | **VERIFIED** |

- 비교는 `_wcsicmp`(대소문자 무시)이다.
- `AVNRecovery.exe`는 `/emergency`를 넘긴다. `0x26e6c–0x26e8c`는 슬래시 또는 하이픈을 떼고 옵션 플래그를 세운다. ROM과 별도인 설치기 vtable `0x498c4+0xc`의 `0x19428`이 `emergency`를 옵션 구조체 `+0x18`의 값 2로 기록한다. OS 토큰화와 문자열 비교만 대역으로 제공한 순정 ARM 시험에서 확인했다. 이 옵션 값과 전역 설치 단계는 별개다.

### 3.1 사전 상태 계산 `0x1c4c0`

`0x19428` 과 별개로, 명령줄 처리 직전 `0x1c4c0` 이 전역 `0x59cfc` 를 계산한다.

```asm
0x1c4c4  ldr  r1, =0x4a3f8        ; "\Temp"
0x1c4c8  mov  r3, #3
0x1c4d4  str  r3, [r4]            ; 기본값 = 3
0x1c4d8  bl   _wcsnicmp           ; 모듈 경로 vs "\Temp"
0x1c4e8  moveq r3, #4
0x1c4f0  streq r3, [r4]           ; \Temp 로 시작하면 4

0x1c4dc  ldr  r2, =0x4a3e0        ; "/install.a"
0x1c4e0  ldr  r1, =0x59cbc        ; "\DiskA"
0x1c4f4  bl   0x13f10             ; 경로 결합
0x1c4fc  bl   GetFileAttributesW  ; \DiskA\install.a
0x1c504  cmn  r0, #1
0x1c508  moveq r2,#1              ; 없음(-1) → r2=1
0x1c510  movne r2,#0
0x1c51c  and  r6, r2, #0xff
0x1c538  cmp  r6, #0
0x1c53c  movne r3,#2
0x1c540  strne r3,[r4]            ; install.a 없음 → 2

0x1c58c  ldr  r3, [fp,#-0x22c]    ; 옵션 객체 +0x18, 파서가 기록한 옵션 값
0x1c590  cmp  r3, #1
0x1c594  beq  0x1c5a8             ; 1개 → r3=4
0x1c598  cmp  r3, #2
0x1c59c  bne  0x1c5b0
0x1c5a0  mov  r3, #1
0x1c5ac  str  r3, [r4]            ; 2개 → 1
```

정리하면 `0x59cfc` 는 다음 순서로 덮어써진다.

| 조건 | 값 | 등급 |
|------|:---:|------|
| 기본 | 3 | **VERIFIED** |
| 모듈 경로가 `\Temp` 로 시작 | 4 | **VERIFIED** |
| `\DiskA\install.a` 가 없음 | 2 | **VERIFIED** |
| `/normal` 파싱 결과 1 | 4 | **VERIFIED** |
| `/emergency` 파싱 결과 2 | 1 | **VERIFIED** |

> 각 숫자가 사용자 관점에서 어떤 "모드"인지는 정적으로 단정하지 않는다. 특히 2는
> `install.a` 부재 상태와 연동되어 있어, `emergency` 모드(2)와 동일 개념인지 **UNKNOWN** 이다 (U-03).

---

## 4. 패키지 검증 `0x1f4e4`

`0x1f4e4` 는 `"verifying... "`(`0x4c008`)를 출력하고 `install.crc`(`0x59d1c`)를 읽는 검증 진입점이다.

```asm
0x1f4f8  ldr  r3, =0x59cfc
0x1f500  cmp  r3, #2
0x1f504  moveq r3, #1
0x1f508  movne r3, #0
0x1f510  beq  0x1f830            ; 0x59cfc == 2 → 즉시 return 1
0x1f514  ldr  r1, =0x4c008       ; "verifying... "
0x1f51c  bl   0x1b89c            ; 로그
0x1f524  bl   0x1a738            ; 경로/문자열 준비
0x1f534  bl   0x13f10            ; 경로 결합
0x1f544  bl   0x13e40            ; install.crc 로드
...
0x1f830  mov  r0, #1             ; 성공 반환
```

| 사실 | 등급 |
|------|------|
| `0x59cfc == 2` 이면 `install.crc` 를 읽지 않고 `1` 을 반환하고 종료 | **VERIFIED** (명령) |
| 그 외에는 `"verifying... "` 출력 후 `install.crc` 로드 | **VERIFIED** |
| 반환값 `1` = 성공, `0` = 실패 | **PARTIAL** (호출자 해석 기반) |
| `0x59cfc==2` 의 업무적 의미(검증 생략이 정상인지) | **UNKNOWN** |

### 4.1 CRC 비교 지점

`0x1dd10` 에서 계산 CRC(`r4`)와 기대 CRC(`r0`)를 비교한다.

```asm
0x1dd10  cmp  r4, r0
0x1dd14  beq  0x1dd58              ; 일치 → 1 반환
0x1dd18  ldr  r1, =0x4b280         ; "does not match the verify checksum... "
0x1dd20  bl   0x1b89c             ; 로그
0x1dd50  mov  r0, #0               ; 불일치 → 0 반환
...
0x1dd58  ...                       ; 참조 카운트 해제
0x1dd80  mov  r0, #1               ; 일치 → 1 반환
```

| 지점 | 동작 | 등급 |
|------|------|------|
| `0x1dd58` | CRC 일치 수용 경로 | **VERIFIED** |
| `0x1dd18` | CRC 불일치 거부 + 문자열 출력 | **VERIFIED** |
| `0x1dd80` | 일치 시 반환값 1 | **VERIFIED** |
| `0x1dd50` | 불일치 시 반환값 0 | **VERIFIED** |

> 기존 `tools/verify_gd13my_oem_gate.py` 는 이 지점에 반환값을 주입해 분기 배치를 검증했다.
> 이는 **분기 도달성 증거**이며, 실제 CRC 실패/성공이나 저장소 쓰기 증거가 아니다.

### 4.2 검증 이후 분기

| 주소 | 내용 | 등급 |
|------|------|------|
| `0x1f3f0` | 쓰기 보호 준비(`\DiskA`, 조건부 `/DiskA2`) | **PARTIAL** |
| `0x1cad8` | `<root>/install.a` `CreateFileW` (access `0xc0000000`, disposition 2) | **VERIFIED** |
| `0x19568` | 검증 결과 분기 허브 | **VERIFIED** |
| `0x204cc` | 성공 측 후속 처리 | **PARTIAL** |
| `0x217d8` | 실패 측 후속 처리 | **PARTIAL** |

---

## 5. 포맷/파티션 경로

### 5.1 포맷 헬퍼 `0x133e8`

`FormatVolumeEx` 호출은 **전체 바이너리에서 단 한 곳** `0x136b8` 이다.

```asm
0x13680  mov  r3, #0x3c
0x13684  mov  r2, #0x38
0x13690  str  r3, [fp,#-0x278]     ; 구조체 크기/필드
0x13698  mov  r3, #0x200
0x136ac  bl   memset
0x136b8  bl   0x3ec78              ; FATUTIL.dll!FormatVolumeEx
0x136bc  cmp  r0, #0
0x136c0  beq  0x136e8              ; 성공
0x136c4  bl   GetLastError
0x136c8  ldr  r1, =0x46d50         ; "can't format volume... %s(err:%lu)"
0x136dc  bl   CloseHandle
```

| 사실 | 등급 |
|------|------|
| `FormatVolumeEx` 는 `0x133e8` 내부 `0x136b8` 1회만 호출 | **VERIFIED** |
| 실패 시 `"can't format volume... %s(err:%lu)"` 출력 후 핸들 닫고 복귀 | **VERIFIED** |
| `0x133e8` 의 인자(대상 경로/파티션) 구성 | **PARTIAL** (호출부 `0x143e4` 는 `\DiskA` 전달) |

### 5.2 관련 API 호출 지점

| API | 주소 | 문맥 | 등급 |
|-----|------|------|------|
| `FormatVolumeEx` | `0x136b8` | `0x133e8` 내부 | **VERIFIED** |
| `SetPartitionAttributes` | `0x1edcc` | 속성 `&~2` 로 클리어 | **VERIFIED** |
| `CreatePartition` | `0x135a8` | `0x133e8` 계열 | **VERIFIED** |
| `CreatePartition` | `0x24dd0`, `0x24e5c` | 별도 파티션 경로 | **VERIFIED** |
| `FormatStore` | `0x24d18` | 스토어 포맷 | **VERIFIED** |
| `KernelIoControl` | `0x20580` | IOCTL 1회 | **VERIFIED** (호출), 코드 **UNKNOWN** |
| `CreatePartition` 오류 문자열 | `0x4b810` `"can't set partition attributes... %s/%s(err:%lu)"`, `"can't create partition... %s/%s(err:%lu)"`, `"can't open target partition... %s/%s(err:%lu)"` | `0x133e8` 계열 | **VERIFIED** |

### 5.3 APP 포맷 분기 `0x143b0`

```asm
0x143c4  ldr  r3, =0x59cfc
0x143d0  cmp  r3, #1
0x143e0  beq  0x1440c              ; 0x59cfc != 1 → INI 조회 경로
0x143e4  ldr  r1, =0x59cbc         ; "\DiskA"
0x143e8  bl   0x133e8              ; 포맷/파티션
0x143f0  beq  0x147f4
0x143f8  ldr  r0, =0x59d34
0x143fc  bl   0x1cad8              ; install.a 생성
0x14404  mov  r0, #1
0x1440c  bl   0x13ff4
0x14418  ldr  r1, =0x47220         ; "format" INI 키
```

| 사실 | 등급 |
|------|------|
| `0x59cfc == 1` 이면 INI `format` 조회 없이 `0x133e8` 포맷 경로 수행 | **VERIFIED** |
| 그 외에는 `0x13ff4` 후 `"format"` 키를 읽어 분기 | **VERIFIED** |
| `format=0` 일 때 포맷을 건너뛰는지 | **PARTIAL** (키 읽기만 확인) |

---

## 6. 컴포넌트 디스패치와 생성자

| 주소 | 대상 | 등급 |
|------|------|------|
| `0x18190` | 디스패치 실패/스킵 시 `0` 반환 | **VERIFIED** |
| `0x181b4` | 가상 함수 `[vtable+8]` 호출 | **VERIFIED** |
| `0x181b8` | 호출 결과 검사 | **VERIFIED** |
| `0x1b460` | BSP 컴포넌트 생성자 | **VERIFIED** (순서 기반) |
| `0x1b4e0` | APP 생성자 | **VERIFIED** (순서 기반) |
| `0x1b548` | ACC 생성자 | **VERIFIED** (순서 기반) |
| `0x1b5b0` | MAP 생성자 | **VERIFIED** (순서 기반) |
| `0x1b620` | MICOM 생성자 | **VERIFIED** (순서 기반) |
| `0x1b688` | BLUETOOTH 생성자 | **VERIFIED** (순서 기반) |

> "순서 기반"이라 함은 `install.ini` 섹션 순서와 생성자 호출 순서가 일치함을 근거로 한 매핑이다.
> 각 생성자 내부에서 어떤 파일을 다루는지는 전부 추적하지 않았다 (PARTIAL).

---

## 7. 파일 조작 호출 지점

디스어셈블리에서 확인한 API 호출 횟수와 주소다.

| API | 횟수 | 주소 | 대표 용도 |
|-----|:----:|------|-----------|
| `DeleteFileW` | 8 | `0x12e10` 계열 외 | 임시/백업 정리 |
| `CopyFileW` | 4 | `0x12eb0`, `0x21064`, `0x24150`, 기타 | 백업/자기 복사 |
| `MoveFileW` | 2 | — | 파일 이동 |
| `ShellExecuteEx` | 3 | `0x1d644`, `0x22054`, `0x241dc` | `StopSPI2.exe`/재실행 |
| `CreateFileW` | 다수 | `0x1cad8` 등 | `install.a`, `MIM1:`, 로그 |

### 7.1 관찰된 주요 경로

| 주소 | 동작 | 등급 |
|------|------|------|
| `0x12eb0` | 백업 → `/temp/upd_bk/backup%02d.upd` | **VERIFIED** |
| `0x1d590` | `StopSPI2.exe` → `/temp/` | **VERIFIED** |
| `0x21064` | 일반 복사 + `CopyFile: SUCCESS/FAIL` 로그 | **VERIFIED** |
| `0x24150` | 자기 자신 → `/temp/installer.exe` (`GetModuleFileNameW`) | **VERIFIED** |
| `0x24068` | emergency 핸들러: `"emergency mode... "` 출력 → `0x1f388(installer, 1)` | **VERIFIED** |
| `0x1f388` | 플래그 1 → `0x1c5fc`, 2 → `/Deck` + `[obj+0x1b9]=1`, 그 외 `"undefined media... 0x%02x"` | **PARTIAL** |

### 7.2 INI 키 읽기

`0x1f388` 인근에서 다음 키를 조회한다 (모두 `0x13270` = `_wtol` 기반 정수 리더 사용).

`bsp`, `copy`, `install`, `del`, `micom`, `bluetooth`, `format`, `backup`, `acc`, `map`,
`partitioning`, `option`, `new ui`

| 사실 | 등급 |
|------|------|
| 위 키 문자열이 바이너리에 존재하고 조회된다 | **VERIFIED** |
| 각 키가 어느 분기에 대응하는지 전수 매핑 | **PARTIAL** |
| `partitioning=0` 이 파티션 코드를 실제로 비활성화하는지 | **UNKNOWN** |

---

## 8. 안전/재실행 관련 관찰

- `0x1f3f0` 은 쓰기 보호 준비 단계에서 `\DiskA`(`0x59cbc`)를 요청하고, 맵 플래그가 있으면
  `/DiskA2` 도 요청한다 (PARTIAL).
- `0x24150` 은 실행 중인 자신을 `/temp/installer.exe` 로 복사한다. 복사 후 재실행 여부는
  `0x241dc` 의 `ShellExecuteEx` 와 연관되나 인자 구성은 **PARTIAL** 이다.
- `MIM1:`(`0x59d24`) 은 `install.exe` 에서 직접 쓰기 대상으로 등장하지 않는다.
  MICOM 기록은 `AVNRecovery.exe` 쪽에서 확인되었다(04 문서).

---

## 9. 이 문서의 미확인 항목

| ID | 항목 | 상태 |
|----|------|------|
| I-01 | ARM/Thumb 혼용 및 정확한 함수 경계 | UNKNOWN |
| I-02 | `/emergency` → `emergency` 정규화 지점 | UNKNOWN |
| I-03 | `0x59cfc` 값 1/2/3/4 의 업무적 의미 | PARTIAL |
| I-04 | `0x59cfc==2` 일 때 검증 생략이 의도된 설계인지 | UNKNOWN |
| I-05 | `format=0` 의 실제 포맷 스킵 여부 | PARTIAL |
| I-06 | `partitioning=0` 의 실제 효과 | UNKNOWN |
| I-07 | `KernelIoControl(0x20580)` IOCTL 코드/효과 | UNKNOWN |
| I-08 | 백업/복원 순서와 실패 롤백 | UNKNOWN |
| I-09 | `install.a` 의 생성/판독 시점과 의미 | PARTIAL |
