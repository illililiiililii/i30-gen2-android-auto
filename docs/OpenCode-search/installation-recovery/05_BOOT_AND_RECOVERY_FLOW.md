# GD13MY OEM 설치/복구 리서치 — 05 부팅/복구 흐름

> **문서 ID**: IR-05
> **상태**: 정적 분석 기반 흐름 재구성 (실행 미검증)
> **기준 커밋**: `0e7cb1c`
> **관련 문서**: 02(install.exe), 03(AutoStartUp), 04(AVNRecovery)

---

## 1. 전체 체인 개요

```text
[전원 인가]
   │
   ▼
[CE 부팅]
   │
   ▼
AutoStartUp.exe  (0x12160 → 0x120e8 → 0x11cf8)
   │
   ├─ 0x11b90  writable.cgf / DSK1: Part00·Part02 보호 설정
   │
   ├─ 0x11894  GPIO(GIO1:, IOCTL 0x00220c0c) 읽기
   │
   ├── GPIO == 1 ─────────────────────────────────────────────┐
   │        │                                                  │
   │        ▼                                                  │
   │   "ChkMode:AVN_Force_Update!!!!"                          │
   │   Sleep(2000)                                            │
   │   Copy \DiskB\AVNRecovery.exe → \Temp\AVNRecovery.exe    │
   │     └─ 실패 시 \DiskA\AVNRecovery.exe → \Temp\...        │
   │   ShellExecuteEx(\Temp\AVNRecovery.exe)                  │
   │     └─ 실패 시 "System Rescue mode!!!" → explorer.exe    │
   │        │                                                  │
   │        ▼                                                  │
   │   AVNRecovery.exe                                        │
   │     ├─ 800×480 창 생성                                   │
   │     ├─ WM_CREATE:                                        │
   │     │    MIM1: ← E0 01 64                                │
   │     │    "MICOM FACTORY MODE !!!"                        │
   │     │    Sleep(3000)                                     │
   │     │    \DiskB\install.exe → \temp\install.exe          │
   │     │      └─ 실패 시 \DiskA\install.exe → \temp\...     │
   │     │    ShellExecuteEx(\temp\install.exe, "/emergency") │
   │     │      └─ 실패 시 explorer.exe                       │
   │     │    CloseHandle(MIM1:) → WM_CLOSE                   │
   │     ▼                                                     │
   │   install.exe  (모드 2 = emergency?)                      │
   │     ├─ "emergency mode... "                              │
   │     ├─ 0x1f388(installer, 1)                             │
   │     └─ 반환값 != 0 이면 PostMessageW(0x1403)
   │                                                          │
   └── GPIO != 1 ─────────────────────────────────────────────┘
            │
            ▼
       0x11958  HKLM\HARDWARE\DEVICEMAP\TOUCH\CalibCheck
            │
            ├─ 0 → Touch_Calib.EXE 실행 (실패 시 explorer.exe)
            │
            ▼
       0x11a18  \DiskA\install.a 및 UComH_New.up 확인 후 조건부 실행 파일 교체
            │
            ▼
       \DiskA\Application\UComH_New.EXE 실행
            └─ 실패 시 \Windows\explorer.exe ("open")
            │
            ▼
       [정상 UI]
```

---

## 2. 단계별 조건표

| # | 단계 | 진입 조건 | 근거 | 등급 |
|---|------|-----------|------|------|
| 1 | `AutoStartUp` 실행 | CE 부팅 시 자동 실행 | 모듈 존재/이름 | **PARTIAL** (레지스트리/부팅 스크립트 미확인) |
| 2 | `writable.cgf` 검사 | 항상 | `0x11ba4` | **VERIFIED** |
| 3 | 파티션 보호 설정 | `writable.cgf` 없음 | `0x11bac` 분기 | **VERIFIED** |
| 4 | GPIO 읽기 | 항상 | `0x11894` | **VERIFIED** |
| 5 | 강제 업데이트 | GPIO 반환값 == 1 | `0x11d10` | **VERIFIED** (분기) |
| 6 | `AVNRecovery` 복사 | 강제 업데이트 | `0x11d38` | **VERIFIED** |
| 7 | `AVNRecovery` 실행 | 복사 성공(또는 DiskA 대체 성공) | `0x11de8` | **VERIFIED** |
| 8 | `MIM1:` 기록 | `AVNRecovery` `WM_CREATE` | `0x1137c` | **VERIFIED** |
| 9 | `install.exe` 복사 | `Sleep(3000)` 이후 | `0x113f8`~`0x11434` | **VERIFIED** |
| 10 | `install.exe /emergency` 실행 | 복사 시도 후 무조건 | `0x114b8` | **VERIFIED** (실행 시도) |
| 11 | emergency 모드 진입 | `/emergency` 파싱 | 02 문서 | **PARTIAL** |
| 12 | 정상 UI | GPIO != 1 | `0x11e0c` 이후 | **VERIFIED** |

---

## 3. 정상 부팅 세부

```text
GPIO != 1
  └─ 0x11958  CalibCheck 조회
       ├─ 0 (미설정) → Touch_Calib.EXE
       │     ├─ \DiskA\Application\Touch_Calib.EXE 우선
       │     └─ 실패 시 \Windows\explorer.exe
       └─ 1 (설정) → 건너뜀
  └─ 0x11a18  \DiskA\install.a 존재 확인
       ├─ 존재: "%s exist"
       ├─ 없음(오류 2): 무출력
       └─ 기타 오류: "%s File Error(%d)"
  └─ \DiskA\Application\UComH_New.EXE 실행
       ├─ 성공: "Run %s"
       └─ 실패: "ERROR!!! Not Exec %s(%d)" → explorer.exe
```

| 관찰 | 등급 |
|------|------|
| 캘리브레이션 미설정 시 `Touch_Calib.EXE` 실행 | **VERIFIED** (분기), 의미 **HYPOTHESIS** |
| `UComH_New.EXE` 실행이 정상 UI 진입 경로 | **HYPOTHESIS** |
| `install.a` 및 `.up`이 있을 때 실행 파일 교체 | **VERIFIED** |

---

## 4. 복구 모드 세부

### 4.1 진입 조건

- **1차 조건**: `AutoStartUp` 의 GPIO 읽기 결과가 정확히 `1`.
- **2차 조건**: `AVNRecovery` 가 `\DiskB\AVNRecovery.exe` 또는 `\DiskA\AVNRecovery.exe` 를
  `\Temp` 로 복사하고 실행하는 것.
- **3차 조건**: `install.exe` 가 `\DiskB`/`\DiskA` 에서 `\temp` 로 복사되고 `/emergency` 로 실행되는 것.

| 조건 | 등급 |
|------|------|
| GPIO=1 이 유일한 강제 업데이트 트리거 | **VERIFIED** (정적 분기), 물리적 의미 **UNKNOWN** |
| GPIO 값이 1이 아니면 복구 진입 불가 | **VERIFIED** (정적) |
| 복구가 실제로 성공하는지 | **UNKNOWN** |

### 4.2 `install.exe` emergency 처리

`0x24068` 은 emergency 핸들러다.

```asm
0x24068  ...  "emergency mode... "
          bl   0x1f388              ; installer, flag=1
          cmp  r0, #0
          bne  0x240bc              ; != 0 → PostMessageW(hwnd, 0x1403)
          bl   0x23d98              ; == 0 → 후속 처리 후 0 반환
```

`0x1f388` 의 분기:

| 플래그 | 동작 | 등급 |
|--------|------|------|
| 1 | `0x1c5fc` 로 이동 | **PARTIAL** |
| 2 | `/Deck` 경로 + `[obj+0x1b9]=1` | **PARTIAL** |
| 그 외 | `"undefined media... 0x%02x"` | **VERIFIED** |

> `0x24068` 이 어떤 조건에서 호출되는지(명령줄 모드 2 직접 호출인지, 메시지 기반인지)는
> 호출 그래프상 **UNKNOWN** 이다 (02 문서 U-02).

---

## 5. 저장소/파티션 관점

| 동작 | 위치 | 등급 |
|------|------|------|
| `\DiskA3\writable.cgf` 확인 | AutoStartUp `0x11ba4` | **VERIFIED** |
| `DSK1:` `Part00`/`Part02` 속성 보호 | AutoStartUp `0x11bc0`~`0x11c74` | **VERIFIED** (호출), 비트 의미 UNKNOWN |
| APP 포맷 (`format=1`) | install `0x143e4` → `0x133e8` | **VERIFIED** |
| ACC 포맷 (`format=1`) | install.ini + 컴포넌트 경로 | **PARTIAL** |
| MAP 포맷 (`format=1`) | install.ini | **PARTIAL** |
| `MIM1:` 3바이트 | AVNRecovery `0x113b8` | **VERIFIED** |
| `install.a` 생성 | install `0x1cad8` | **VERIFIED** (호출) |

> `partitioning=0` 임에도 포맷이 수행되는 이유는 `format=1` 이 별도 키이기 때문이다.
> 두 키의 상호작용은 **PARTIAL** 이다 (02 문서 I-06).

---

## 6. 흐름상의 공백

| 공백 | 설명 | 등급 |
|------|------|------|
| G-01 | `AutoStartUp` 이 부팅 시 어떻게 실행되는지 | UNKNOWN |
| G-02 | GPIO=1 을 만드는 물리적 조작 | UNKNOWN |
| G-03 | `AVNRecovery` 창이 표시되는지 | UNKNOWN (ShowWindow 없음) |
| G-04 | `MIM1:` 기록 실패 시 진행 | VERIFIED (계속 진행) |
| G-05 | `/emergency` → 모드 2 매핑 | PARTIAL |
| G-06 | `install.a` 의 생성 시점과 재부팅 영향 | UNKNOWN |
| G-07 | 복구 완료 후 자동 재부팅 여부 | UNKNOWN |
| G-08 | 실패 시 재시도/롤백 정책 | UNKNOWN |

---

## 7. 체인 신뢰도 요약

| 구간 | 등급 | 비고 |
|------|------|------|
| AutoStartUp → GPIO 분기 | **VERIFIED** | 명령/분기 직접 확인 |
| GPIO 분기 → AVNRecovery 복사/실행 | **VERIFIED** | 경로/호출 직접 확인 |
| AVNRecovery → MIM1/복사/`/emergency` | **VERIFIED** | 명령 순서 직접 확인 |
| `/emergency` → install 모드 2 | **PARTIAL** | 슬래시 정규화 미확인 |
| install 모드 2 → 포맷/설치 | **PARTIAL** | emergency 핸들러 상세 미확인 |
| 실제 설치 성공/복구 성공 | **UNKNOWN** | 실행/실기기 증거 없음 |
