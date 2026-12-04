# GD13MY OEM 설치/복구 리서치 — 04 AVNRecovery.exe 정적 분석

> **문서 ID**: IR-04
> **상태**: 정적 분석 (전체 디스어셈블리 + COREDLL ordinal 해석)
> **대상**: `firmware/original/AVNRecovery.exe`
> **SHA-256**: `3da922bf687d5574f1890bbbc05e41192b06d964a0f0bf45e25b5dbd90e4f770`
> **기준 커밋**: `0e7cb1c`
> **증거 산출물**: `build/gd13my-oem-recovery-20261204/AVNRecovery.annotated.asm`

---

## 1. PE 기본 사실

| 항목 | 값 | 등급 |
|------|-----|------|
| 파일 크기 | 7,168 B | **VERIFIED** |
| MD5 | `bb700e4889eb4f81a176d1173b967525` | **VERIFIED** |
| SHA-256 | `3da922bf687d5574f1890bbbc05e41192b06d964a0f0bf45e25b5dbd90e4f770` | **VERIFIED** |
| ImageBase | `0x00010000` | **VERIFIED** |
| AddressOfEntryPoint | `0x000118b4` | **VERIFIED** |
| SizeOfImage | `0x00005000` | **VERIFIED** |
| CheckSum | `0x0000b718` | **VERIFIED** |
| Security directory | 없음 (0) | **VERIFIED** |
| 임포트 | `COREDLL.dll` ordinal 33개 (전부 이름 해석) | **VERIFIED** |

---

## 2. 실행 진입 체인

```text
0x118b4  PE entry
   ├─ 0x11948  보안 쿠키 초기화
   └─ 0x1183c  WinMain 계열
        ├─ 0x11b50  초기화
        ├─ 0x115e0  실제 메인 (윈도우 생성/메시지 루프)
        ├─ 0x11ac4  종료 처리
        └─ 0x11adc  종료 처리
```

`0x1183c` 는 `0x115e0` 반환값을 저장한 뒤 종료 루틴 두 개를 호출한다.

---

## 3. 메인 `0x115e0`

```asm
0x115f0  ldr  r4, =0x120a0
0x115f4  mov  r3, #0x64            ; 버퍼 길이 100
0x115f8  mov  r1, #0x67            ; 리소스 문자열 103
0x115fc  add  r2, r4, #0xc8        ; 창 제목 버퍼
0x11600  bl   LoadStringW

0x11604  mov  r3, #0x64
0x11608  mov  r2, r4               ; 클래스 이름 버퍼
0x1160c  mov  r1, #0x6d            ; 리소스 문자열 109
0x11610  mov  r0, r6
0x11614  bl   LoadStringW

0x11618  mov  r0, r6
0x1161c  bl   0x1155c              ; RegisterClassW
0x11620  mov  r1, r5
0x11624  mov  r0, r6
0x11628  bl   0x11234              ; CreateWindowExW
0x1162c  cmp  r0, #0
0x11634  beq  0x11694              ; 실패 시 종료
0x11638  bl   LoadAcceleratorsW
```

| 사실 | 등급 |
|------|------|
| 리소스 문자열 103 = 창 제목, 109 = 클래스 이름 | **VERIFIED** (instruction) |
| 두 문자열의 실제 내용 | **UNKNOWN** (RT_STRING 디코드 미확정) |
| `RegisterClassW` 는 `0x1155c` | **VERIFIED** |
| `CreateWindowExW` 는 `0x11234` | **VERIFIED** |

### 3.1 윈도우 클래스 `0x1155c`

```asm
0x11568  ldr  r3, =0x112ac        ; lpfnWndProc
0x1156c  mov  r1, #3              ; style = CS_HREDRAW|CS_VREDRAW
0x11584  str  r3, [sp,#4]
0x115a0  bl   GetStockObject      ; hbrBackground
0x115b4  str  r3, [sp,#0x24]      ; lpszClassName = 0x120a0
0x115c0  bl   RegisterClassW
```

| 필드 | 값 |
|------|-----|
| `style` | 3 |
| `lpfnWndProc` | `0x112ac` |
| `hbrBackground` | `GetStockObject(...)` 결과 |
| `lpszClassName` | `0x120a0` (리소스 109) |
| `hInstance` | 인자 `r0` |

### 3.2 윈도우 생성 `0x11234`

```asm
0x11244  mov  r6, #0x1e0           ; 높이 480
0x11248  mov  r7, #0x320           ; 폭 800
0x1127c  str  r5, [sp,#4]
0x11284  bl   CreateWindowExW
0x11288  cmp  r0, #0
0x11290  movne r0, #1
```

| 사실 | 등급 |
|------|------|
| 창 크기 800 × 480 (`0x320` × `0x1e0`) | **VERIFIED** |
| 성공 시 1, 실패 시 0 반환 | **VERIFIED** |

---

## 4. 윈도우 프로시저 `0x112ac`

```asm
0x112d4  mov  r3, #0x64
0x112d8  add  r2, sp, #0xa0
0x112e0  mov  r1, #0x6a            ; 리소스 문자열 106
0x112e4  bl   LoadStringW
0x112e8  cmp  r4, #1               ; WM_CREATE
0x112ec  beq  0x1137c
0x112f0  cmp  r4, #2               ; WM_DESTROY
0x112f4  beq  0x11370
0x112f8  cmp  r4, #0x0f            ; WM_PAINT
0x11300  beq  0x11324
0x11310  bl   DefWindowProcW
```

| 메시지 | 처리 | 등급 |
|--------|------|------|
| `WM_CREATE` (1) | `0x1137c` 로 분기 | **VERIFIED** |
| `WM_DESTROY` (2) | `PostQuitMessage(0)` | **VERIFIED** |
| `WM_PAINT` (0x0f) | `BeginPaint` → `DrawTextW` → `EndPaint` | **VERIFIED** |
| 그 외 | `DefWindowProcW` | **VERIFIED** |

`WM_PAINT` 는 리소스 문자열 106 을 `DrawTextW` 로 그린다 (배경 안내 문구로 추정, 내용 UNKNOWN).

---

## 5. `WM_CREATE` `0x1137c` — 핵심 복구 동작

```asm
0x1137c  ldr  r0, =0x11200        ; "MIM1:"
0x11390  mov  r1, #0xc0000000     ; GENERIC_READ|GENERIC_WRITE
0x11388  mov  r3, #0              ; OPEN_EXISTING
0x11394  str  r5, [sp,#8]         ; template = NULL
0x11398  str  r5, [sp,#4]         ; security = NULL
0x113a0  bl   CreateFileW
0x113a8  cmn  r4, #1
0x113b8  mov  r3, #0xe0           ; 0xE0
0x113c0  mov  r1, #0x64            ; 0x64
0x113c4  strb r3, [sp,#0xc]        ; buf[0] = 0xE0
0x113c8  strb r2, [sp,#0xd]        ; buf[1] = 0x01
0x113cc  strb r1, [sp,#0xe]        ; buf[2] = 0x64
0x113d8  add  r1, sp, #0xc
0x113d4  mov  r2, #3
0x113e4  bl   WriteFile
```

| 사실 | 등급 |
|------|------|
| `MIM1:` 을 `GENERIC_READ|GENERIC_WRITE`, share 0, `OPEN_EXISTING` 으로 연다 | **VERIFIED** |
| 3바이트 `E0 01 64` 를 쓴다 | **VERIFIED** |
| 실패 시 `"micomm ERROR = 0x%X"` 출력 | **VERIFIED** |
| `E0 01 64` 의 프로토콜 의미 | **UNKNOWN** |

### 5.1 대기 후 install.exe 복사

```asm
0x113e8  ldr  r0, =0x111a0        ; "MICOM FACTORY MODE !!!"
0x113ec  bl   OutputDebugStringW
0x113f0  mov  r3, #0xb00
0x113f4  orr  r0, r3, #0xb8        ; 0xBB8 = 3000
0x113f8  bl   Sleep
0x113fc  ldr  r5, =0x12088
0x11404  ldr  r1, [r5,#8]          ; \temp\install.exe
0x11408  ldr  r0, [r5]             ; \DiskB\install.exe
0x1140c  bl   CopyFileW
0x11410  cmp  r0, #0
0x11414  bne  0x11454              ; 성공
0x11428  ldr  r1, [r5,#8]
0x1142c  ldr  r0, [r5,#4]          ; \DiskA\install.exe
0x11434  bl   CopyFileW             ; 두 번째 시도
```

| 사실 | 등급 |
|------|------|
| `"MICOM FACTORY MODE !!!"` 출력 | **VERIFIED** |
| `Sleep(3000)` (`0xBB8`) | **VERIFIED** |
| `\DiskB\install.exe` → `\temp\install.exe` 먼저 시도 | **VERIFIED** |
| 실패 시 `\DiskA\install.exe` → `\temp\install.exe` | **VERIFIED** |
| 성공 로그 `"install.exe copy OK "` / 실패 `"install.exe copy error %d"` | **VERIFIED** |

### 5.2 경로 테이블 `0x12088`

| 주소 | 값 | 문자열 |
|------|-----|--------|
| `0x12088` | `0x11088` | `\DiskB\install.exe` |
| `0x1208c` | `0x11060` | `\DiskA\install.exe` |
| `0x12090` | `0x1103c` | `\temp\install.exe` |
| `0x12094` | `0xb064` | (쿠키) |
| `0x12098` | `0xffff4f9b` | (쿠키 보조) |
| `0x1209c` | `0x0` | 종료 |

### 5.3 `ShellExecuteEx` 실행

```asm
0x1145c  mov  r2, #0x3c            ; cbSize = 60
0x11468  bl   memset
0x1146c  ldr  r3, [r5,#8]          ; \temp\install.exe
0x11470  ldr  r2, =0x11120         ; "/emergency"
0x11494  str  r3, [sp,#0x24]       ; lpFile
0x11498  str  r2, [sp,#0x28]       ; lpParameters
0x114b8  bl   ShellExecuteEx
0x114c0  cmp  r0, #0
0x114c4  bne  0x114e4              ; 성공
0x114c8  ldr  r0, =0x110cc         ; "Failed running %s"
0x114cc  bl   NKDbgPrintfW
0x114d0  ldr  r3, =0x110f4         ; "\Windows\explorer.exe"
0x114d8  str  r3, [sp,#0x24]       ; lpFile 교체
0x114dc  bl   ShellExecuteEx        ; 재시도
0x114e4  ldr  r0, =0x110b0         ; "Running %s"
0x114e8  bl   NKDbgPrintfW
```

| 사실 | 등급 |
|------|------|
| `SHELLEXECUTEINFO.cbSize = 0x3c` | **VERIFIED** |
| `lpFile = \temp\install.exe` | **VERIFIED** |
| `lpParameters = /emergency` | **VERIFIED** |
| 실패 시 `"Failed running %s"` 후 `lpFile = \Windows\explorer.exe` 로 재시도 | **VERIFIED** |
| 재시도 시 `lpParameters` 가 그대로 `/emergency` 인지 | **VERIFIED** (구조체 재사용, `+0x14` 미변경) |
| `MIM1:` 3바이트 기록이 설치 성공의 전제 조건인지 | **UNKNOWN** |

### 5.4 종료

```asm
0x114ec  cmp  r4, #0
0x114f4  blne CloseHandle          ; MIM1: 핸들
0x114f8  mov  r3, #0
0x11500  mov  r1, #2
0x11504  mov  r0, r6
0x11508  bl   SendMessageW         ; WM_CLOSE
```

| 사실 | 등급 |
|------|------|
| `CloseHandle(MIM1:)` 후 `SendMessageW(hwnd, WM_CLOSE)` | **VERIFIED** |
| `WM_CLOSE` 가 `WM_DESTROY` → `PostQuitMessage` 로 이어져 종료 | **PARTIAL** (표준 동작 가정) |

---

## 6. 복구 시퀀스 요약

```text
윈도우 800×480 생성
  └─ WM_CREATE
       ├─ MIM1: 열기 (GENERIC_READ|WRITE)
       ├─ WriteFile(0xE0, 0x01, 0x64)
       ├─ OutputDebugStringW("MICOM FACTORY MODE !!!")
       ├─ Sleep(3000)
       ├─ CopyFileW(\DiskB\install.exe → \temp\install.exe)
       │    └─ 실패 시 CopyFileW(\DiskA\install.exe → \temp\install.exe)
       ├─ ShellExecuteEx(lpFile=\temp\install.exe, lpParameters="/emergency")
       │    └─ 실패 시 ShellExecuteEx(lpFile=\Windows\explorer.exe)
       ├─ CloseHandle(MIM1:)
       └─ SendMessageW(hwnd, WM_CLOSE)
```

이 시퀀스는 **정적 명령 순서**이며, 실제 실행/성공 여부는 검증하지 않았다.

---

## 7. 문자열 주소 요약

| 주소 | 문자열 |
|------|--------|
| `0x1103c` | `\temp\install.exe` |
| `0x11060` | `\DiskA\install.exe` |
| `0x11088` | `\DiskB\install.exe` |
| `0x110b0` | `Running %s` |
| `0x110cc` | `Failed running %s` |
| `0x110f4` | `\Windows\explorer.exe` |
| `0x11120` | `/emergency` |
| `0x11138` | `install.exe copy OK ` |
| `0x11168` | `install.exe copy error %d` |
| `0x111a0` | `MICOM FACTORY MODE !!!` |
| `0x111d4` | `micomm ERROR = 0x%X` |
| `0x11200` | `MIM1:` |

---

## 8. 미확인 항목

| ID | 항목 | 상태 |
|----|------|------|
| R-01 | 리소스 문자열 103/106/109 의 실제 내용 | UNKNOWN |
| R-02 | `MIM1:` 에 쓰는 `E0 01 64` 의 프로토콜 의미 | UNKNOWN |
| R-03 | 3000 ms 대기의 목적(장치 준비/타임아웃) | UNKNOWN |
| R-04 | explorer 대체 실행 시 `/emergency` 인자 유지 | **VERIFIED** (유지됨) |
| R-05 | `/emergency` 가 `install.exe` 에서 모드 2로 파싱되는지 | PARTIAL (02 문서 U-02) |
| R-06 | `MIM1:` 기록 실패 시 진행 여부 | **VERIFIED** (실패해도 계속 진행 — 분기 없음) |
| R-07 | 창 표시 여부 | `ShowWindow` 임포트/호출 없음 (**VERIFIED**), 실제 비표시 여부 **HYPOTHESIS** |
