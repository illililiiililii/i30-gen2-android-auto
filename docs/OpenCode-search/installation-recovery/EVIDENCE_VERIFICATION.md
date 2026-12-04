# GD13MY OEM 설치/복구 리서치 — 증거 검증표

> **문서 ID**: IR-EV
> **상태**: 검증 기록 (읽기 전용)
> **기준 커밋**: `0e7cb1c` — Verify GD13MY OEM installer gates and APP bench recovery
> **작성일**: 2026-12-04
> **증거 디렉터리**: `build/gd13my-oem-recovery-20261204/`

이 문서는 본 보고서군의 각 주장을 **무엇으로 어떻게 확인했는지** 기록한다.
등급 표기: **VERIFIED** / **PARTIAL** / **HYPOTHESIS** / **UNKNOWN**.

---

## 1. 파일 지문 (Fingerprint)

| ID | 파일 | 크기 (B) | MD5 | SHA-256 | 등급 |
|----|------|---------:|-----|---------|------|
| E-01 | `firmware/original/install.exe` | 346,112 | `bfc1bc95fa72ff12d47f94b4faa1bf02` | `cfe2ea0e84f2bc4fce518315e7e432a89321e2935bc413b0bcaef6774735272a` | **VERIFIED** |
| E-02 | `firmware/original/AVNRecovery.exe` | 7,168 | `bb700e4889eb4f81a176d1173b967525` | `3da922bf687d5574f1890bbbc05e41192b06d964a0f0bf45e25b5dbd90e4f770` | **VERIFIED** |
| E-03 | `firmware/original/install.md5` | 16 | — | `48af6031fe2eba6b3df4c9d58bbbab305244eff57b722788f98df1ecfef4108e` | **VERIFIED** |
| E-04 | `firmware/original/i30_2013.ver` | 2,215 | — | `70d8068ce7b4933579313add682a3a7d8410fc918b6b020f776795f52c28c6ac` | **VERIFIED** |
| E-05 | `firmware/original/GD13MY/install.crc` | 1,107 | — | `c7bfc0af14380a7bdf75a8c00b122732e046f5b578f59ff5bbe37250c555eae1` | **VERIFIED** |
| E-06 | `firmware/original/GD13MY/install.ini` | 2,497 | — | `6d1e4a7ab827b00d9ddb4daa39a9348265996d3bba37c4a172c920db83c01f68` | **VERIFIED** |

```powershell
python -c "import hashlib;d=open('firmware/original/install.exe','rb').read();print(len(d),hashlib.md5(d).hexdigest(),hashlib.sha256(d).hexdigest())"
python -c "import hashlib;d=open('firmware/original/AVNRecovery.exe','rb').read();print(len(d),hashlib.md5(d).hexdigest(),hashlib.sha256(d).hexdigest())"
```

---

## 2. `install.md5` = `install.exe` MD5

| 항목 | 값 | 등급 |
|------|-----|------|
| `install.md5` raw (hex) | `bfc1bc95fa72ff12d47f94b4faa1bf02` | **VERIFIED** |
| `install.exe` MD5 | `bfc1bc95fa72ff12d47f94b4faa1bf02` | **VERIFIED** |

```powershell
python -c "print(open('firmware/original/install.md5','rb').read().hex())"
```

텍스트 파일이 아니라 **16바이트 바이너리**임을 확인했다.

---

## 3. `install.crc` 본문 CRC

| 항목 | 값 | 등급 |
|------|-----|------|
| 첫 줄 | `da46babf` | **VERIFIED** |
| 첫 줄 이후 바이트 수 | 1,097 | **VERIFIED** |
| 첫 줄 이후 CRC32 | `da46babf` | **VERIFIED** |
| 첫 줄 개행 포함 CRC32 | `37acbc2e` (불일치) | 참고 |

```powershell
python -c "import zlib;d=open('firmware/original/GD13MY/install.crc','rb').read();i=d.index(b'\n')+1;print(d[:i].strip().decode(),format(zlib.crc32(d[i:])&0xffffffff,'08x'))"
```

> 즉 첫 줄은 "이후 본문 전체"의 zlib CRC32 다. 개행을 포함하면 값이 달라지므로
> **개행 다음 바이트부터** 계산해야 한다.

---

## 4. `install.crc` 파일별 CRC (GD13MY)

| 파일 | 크기 | 기록 CRC | 실제 CRC | 등급 |
|------|-----:|----------|----------|------|
| `ACC.hdr` | 368 | `36033f9c` | `36033f9c` | **VERIFIED** |
| `ACC.spd.000` | 0 | (빈 값) | `00000000` | **VERIFIED** |
| `APP.hdr` | 10,192 | `d3539ab4` | `d3539ab4` | **VERIFIED** |
| `APP.spd.000` | 23,456,390 | `f10d17ac` | `f10d17ac` | **VERIFIED** |
| `bkgnd.bmp` | 768,054 | `061666d6` | `061666d6` | **VERIFIED** |
| `BSP.hdr` | 464 | `ed281134` | `ed281134` | **VERIFIED** |
| `BSP.spd.000` | 13,246,777 | `82214142` | `82214142` | **VERIFIED** |
| `install.ini` | 2,497 | `fe08fa3f` | `fe08fa3f` | **VERIFIED** |
| `../COMMON/MAP.hdr` | 75,008 | `a6a2b2eb` | `a6a2b2eb` | **VERIFIED** |
| `../COMMON/MAP.spd.000` | 1,063,906,489 | `3c7057a9` + 31 블록 | 미재계산 | **PARTIAL** |
| `../COMMON/MAP.spd.001` | 1,069,777,105 | `6ada0365` + 31 블록 | 미재계산 | **PARTIAL** |
| `../COMMON/MAP.spd.002` | 393,880,506 | `118a4171` + 11 블록 | 미재계산 | **PARTIAL** |
| `MICOM.hdr` | 360 | `c70d27c0` | `c70d27c0` | **VERIFIED** |
| `MICOM.spd.000` | 138,993 | `795a3c72` | `795a3c72` | **VERIFIED** |
| `model.bin` | 59 | `bb818e47` | `bb818e47` | **VERIFIED** |

결과: **12/12 (MAP.spd 제외) 일치, 불일치 0**.

```powershell
python -c "import zlib,os;root='firmware/original/GD13MY';[print(l) for l in open(root+'/install.crc',encoding='utf-8').read().splitlines()[1:] if 'MAP.spd' not in l]"
```

---

## 5. `i30_2013.ver` 대조

| 항목 | 결과 | 등급 |
|------|------|------|
| 레코드 수 | 43 (헤더 제외) | **VERIFIED** |
| CRC/크기 일치 (MAP.spd 3개 제외) | 40/40 | **VERIFIED** |
| CRC 표기 | 부호 있는 32비트 10진수 | **VERIFIED** |
| ID 범위 | 217076 ~ 217118 (연속) | **VERIFIED** |
| 파일명 매핑 | `기준경로` + `\` + `파일명` | **VERIFIED** |
| MAP.spd 3개 | 크기 일치, 전체 CRC 미재계산 | **PARTIAL** |

변환 예:

```text
-1777293601  →  0x9610A6DF  (AVNRecovery.exe)
-1499286805  →  0xA6A2B2EB  (MAP.hdr)
-749495628   →  0xD3539AB4  (GD13MY/APP.hdr)
1290458283   →  0x4CEAD4AB  (install.exe)
-716063171   →  0xD551BE3D  (install.md5)
```

검증 스크립트(요지):

```python
import zlib, os
root = 'firmware/original'
rows = [l.split('|') for l in open(root + '/i30_2013.ver', encoding='utf-8').read().splitlines()[1:]]
bad = ok = 0
for base, name, _id, crc, size, _flag in rows:
    rel = base.replace('i30_2013', '').strip('\\')
    p = os.path.join(root, rel, name)
    if 'MAP.spd' in name:
        continue
    d = open(p, 'rb').read()
    if len(d) != int(size) or (zlib.crc32(d) & 0xFFFFFFFF) != (int(crc) & 0xFFFFFFFF):
        print('MISMATCH', p); bad += 1
    else:
        ok += 1
print('ok', ok, 'bad', bad)   # ok 40 bad 0
```

> **주의**: 레코드 순서를 손으로 가정해 파일과 짝지으면 불일치가 발생한다.
> 반드시 레코드의 `기준경로` 필드를 사용해야 한다 (초기 시도에서 순서 가정 매핑이 실패했다).

---

## 6. `install.exe` PE/임포트

| 항목 | 값 | 근거 | 등급 |
|------|-----|------|------|
| Machine | `0x01c2` | PE 헤더 | **VERIFIED** |
| Subsystem / 버전 | 9 / 6.0 | PE 헤더 | **VERIFIED** |
| ImageBase | `0x10000` | PE 헤더 | **VERIFIED** |
| Entry | `0x3964c` | PE 헤더 | **VERIFIED** |
| SizeOfImage | `0x5b000` | PE 헤더 | **VERIFIED** |
| CheckSum | 0 | PE 헤더 | **VERIFIED** |
| Security dir | 0 | PE 헤더 | **VERIFIED** |
| COREDLL ordinal | 299개 전부 이름 해석 | `research/evidence/phase1-rom.json` | **VERIFIED** |
| `FATUTIL!FormatVolumeEx` | IAT `0x584b0`, thunk `0x3ec78` | 디스어셈블리 | **VERIFIED** |

```powershell
python -c "import pefile;pe=pefile.PE('firmware/original/install.exe');print(hex(pe.FILE_HEADER.Machine),hex(pe.OPTIONAL_HEADER.ImageBase),hex(pe.OPTIONAL_HEADER.AddressOfEntryPoint),hex(pe.OPTIONAL_HEADER.SizeOfImage))"
```

디스어셈블리 산출물: `build/gd13my-oem-recovery-20261204/install.annotated.asm` (53,962 insn, 832 문자열).

---

## 7. `AVNRecovery.exe` PE/임포트

| 항목 | 값 | 근거 | 등급 |
|------|-----|------|------|
| ImageBase | `0x10000` | PE 헤더 | **VERIFIED** |
| Entry | `0x118b4` | PE 헤더 | **VERIFIED** |
| SizeOfImage | `0x5000` | PE 헤더 | **VERIFIED** |
| CheckSum | `0xb718` | PE 헤더 | **VERIFIED** |
| COREDLL ordinal | 33개 전부 이름 해석 | ROM export 표 | **VERIFIED** |

디스어셈블리 산출물: `AVNRecovery.annotated.asm` (822 insn, 18 문자열).

---

## 8. 주요 주장별 증거

| ID | 주장 | 증거 | 등급 |
|----|------|------|------|
| C-01 | `FormatVolumeEx` 호출은 `0x136b8` 1회 | 전체 asm 검색 | **VERIFIED** |
| C-02 | `0x133e8` 는 포맷 헬퍼 | `0x136b8` 포함, 오류 문자열 | **VERIFIED** |
| C-03 | `0x19428` 모드 파서 (`normal`/`emergency`/`source`) | 명령 + 문자열 주소 `0x498f8`/`0x498e4`/`0x498d4` | **VERIFIED** |
| C-04 | `0x59cfc` 기본 3, `\Temp` → 4, `install.a` 없음 → 2 | `0x1c4c0`~`0x1c5ac` | **VERIFIED** |
| C-05 | `0x1f4e4` 는 `0x59cfc==2` 이면 즉시 `1` 반환 | `0x1f4f8`~`0x1f510` | **VERIFIED** |
| C-06 | CRC 일치 `0x1dd58`, 불일치 `0x1dd18` | 명령 | **VERIFIED** |
| C-07 | `0x143e4` APP 포맷 분기 | `0x143b0`~`0x14404` | **VERIFIED** |
| C-08 | 컴포넌트 생성자 6개 매핑 | `0x1b460`~`0x1b688` | **PARTIAL** |
| C-09 | 백업 경로 `/temp/upd_bk/backup%02d.upd` | `0x12eb0` | **VERIFIED** |
| C-10 | 자기 복사 `/temp/installer.exe` | `0x24150` | **VERIFIED** |
| C-11 | `AutoStartUp` GPIO=1 강제 업데이트 | `0x11894`/`0x11d10` | **VERIFIED** |
| C-12 | IOCTL `0x00220c0c` | `0x118ec` | **VERIFIED** |
| C-13 | AVNRecovery DiskB→DiskA 순서 | `0x11400`~`0x11434` | **VERIFIED** |
| C-14 | AVNRecovery `lpParameters=/emergency` | `0x11470`/`0x11498` | **VERIFIED** |
| C-15 | `MIM1:` 3바이트 `E0 01 64` | `0x113b8`~`0x113e4` | **VERIFIED** |
| C-16 | `0x1306c` 경로 테이블 7개 + 종료 마커 | `.img` 데이터 | **VERIFIED** |
| C-17 | `ShowWindow` 임포트 없음 | 33개 ordinal 전체 검색 | **VERIFIED** |

### 8.1 `0x59cfc` 설정 명령 발췌

```asm
0x1c4c8  mov  r3, #3
0x1c4d4  str  r3, [r4]         ; 기본 3
0x1c4e8  moveq r3, #4
0x1c4f0  streq r3, [r4]        ; "\Temp" prefix → 4
0x1c538  cmp  r6, #0
0x1c53c  movne r3, #2
0x1c540  strne r3, [r4]        ; install.a 없음 → 2
0x1c5a0  mov  r3, #1
0x1c5ac  str  r3, [r4]         ; 토큰 2개 → 1
0x1c5a8  mov  r3, #4           ; 토큰 1개 → 4
```

### 8.2 `0x1f4e4` 검증 분기 발췌

```asm
0x1f4f8  ldr  r3, =0x59cfc
0x1f500  cmp  r3, #2
0x1f504  moveq r3, #1
0x1f508  movne r3, #0
0x1f510  beq  0x1f830          ; == 2 → 즉시 반환
0x1f514  ldr  r1, =0x4c008     ; "verifying... "
0x1f51c  bl   0x1b89c
...
0x1f830  mov  r0, #1
```

---

## 9. `AutoStartUp.exe` 재구성 검증

| 항목 | 값 | 근거 | 등급 |
|------|-----|------|------|
| E32 오프셋 | `0x56428f` | `AutoStartUp.exe.layout.json` | **VERIFIED** |
| Entry | `0x12160` (RVA `0x2160`) | layout | **VERIFIED** |
| .text RVA / 크기 | `0x1000` / 5,464 | layout | **VERIFIED** |
| 섹션 3개, 비압축 | — | layout | **VERIFIED** |
| 파일 오프셋 규칙 | VA − `0x10000` | 역산 검증 | **VERIFIED** |

```powershell
python -c "import json;print(json.load(open('build/gd13my-oem-recovery-20261204/AutoStartUp.exe.layout.json')))"
```

문자열 대조(발췌):

| 주소 | 문자열 | 등급 |
|------|--------|------|
| `0x1103c` | `\Windows\AVNRecovery.exe` | **VERIFIED** |
| `0x11070` | `\Temp\AVNRecovery.exe` | **VERIFIED** |
| `0x1109c` | `\DiskA\AVNRecovery.exe` | **VERIFIED** |
| `0x110cc` | `\DiskB\AVNRecovery.exe` | **VERIFIED** |
| `0x110fc` | `\DiskA\install.a` | **VERIFIED** |
| `0x11120` | `\DiskA\Application\UComH_New.up` | **VERIFIED** |
| `0x11160` | `\DiskA\Application\UComH_New.EXE` | **VERIFIED** |
| `0x11674` | `/DiskA3/writable.cgf` | **VERIFIED** |
| `0x11800` | `ChkMode:AVN_Force_Update!!!!` | **VERIFIED** |

---

## 10. `AVNRecovery.exe` 복사/실행 검증

```asm
0x113f0  mov  r3, #0xb00
0x113f4  orr  r0, r3, #0xb8       ; 0xBB8 = 3000
0x113f8  bl   Sleep
0x113fc  ldr  r5, =0x12088
0x11408  ldr  r0, [r5]            ; \DiskB\install.exe
0x11404  ldr  r1, [r5,#8]         ; \temp\install.exe
0x1140c  bl   CopyFileW
0x11414  bne  0x11454
0x1142c  ldr  r0, [r5,#4]         ; \DiskA\install.exe
0x11434  bl   CopyFileW
0x1146c  ldr  r3, [r5,#8]         ; lpFile
0x11470  ldr  r2, =0x11120        ; "/emergency"
0x114b8  bl   ShellExecuteEx
0x114d0  ldr  r3, =0x110f4        ; "\Windows\explorer.exe"
```

| 항목 | 값 | 등급 |
|------|-----|------|
| `Sleep` 인자 | 3000 ms | **VERIFIED** |
| 1순위 소스 | `\DiskB\install.exe` | **VERIFIED** |
| 2순위 소스 | `\DiskA\install.exe` | **VERIFIED** |
| 대상 | `\temp\install.exe` | **VERIFIED** |
| 인자 | `/emergency` | **VERIFIED** |
| 실패 대체 | `\Windows\explorer.exe` | **VERIFIED** |

---

## 11. `AutoStartUp` GPIO/경로 검증

```asm
0x1189c  ldr  r0, =0x112cc        ; "GIO1:"
0x118ec  ldr  r1, =0x00220c0c
0x11900  mov  r0, r5
0x11914  bl   0x11fc0             ; DeviceIoControl
0x11920  ldr  r0, =0x11264        ; "GPIO GET BIT Failed!"

0x11d10  cmp  r0, #1
0x11d14  bne  0x11e0c             ; != 1 → 정상 부팅
0x11d18  ldr  r0, =0x11800        ; "ChkMode:AVN_Force_Update!!!!"
0x11d24  bl   0x120d0             ; Sleep(2000)
0x11d34  ldr  r0, [r4,#0x0c]      ; \DiskB\AVNRecovery.exe
0x11d30  ldr  r1, [r4,#0x14]      ; \Temp\AVNRecovery.exe
0x11d38  bl   0x120c0             ; CopyFileW
```

경로 테이블 `0x1306c` 실제 워드:

```text
0x1306c: 0x00011160  0x00011120  0x000110fc  0x000110cc
0x1307c: 0x0001109c  0x00011070  0x0001103c  0xffffffff
```

| 항목 | 값 | 등급 |
|------|-----|------|
| 강제 업데이트 조건 | 반환값 == 1 | **VERIFIED** |
| 대기 | 2000 ms | **VERIFIED** |
| 1순위 소스 | `\DiskB\AVNRecovery.exe` | **VERIFIED** |
| 2순위 소스 | `\DiskA\AVNRecovery.exe` | **VERIFIED** |
| 대상 | `\Temp\AVNRecovery.exe` | **VERIFIED** |

---

## 12. 변종 동일/차이 검증

| 파일 | GD | GD13MY | GD14MY | 등급 |
|------|----|--------|--------|------|
| `install.ini` SHA-256 앞 16자 | `6d1e4a7ab827b00d` | `6d1e4a7ab827b00d` | `6d1e4a7ab827b00d` | **VERIFIED** (동일) |
| `install.crc` SHA-256 앞 16자 | `94186ce1dfb6f50d` | `c7bfc0af14380a7b` | `a1f6d44b96dc8791` | **VERIFIED** (상이) |
| `APP.spd.000` 크기 | 23,779,858 | 23,456,390 | 23,470,980 | **VERIFIED** |
| `BSP.spd.000` 크기 | 13,246,777 | 13,246,777 | 13,148,396 | **VERIFIED** |
| `MICOM.spd.000` 크기 | 173,308 | 138,993 | 173,590 | **VERIFIED** |
| `model.bin` 크기 | 60 | 59 | 68 | **VERIFIED** |

```powershell
python -c "import hashlib;[print(v,hashlib.sha256(open('firmware/original/'+v+'/install.ini','rb').read()).hexdigest()[:16]) for v in ['GD','GD13MY','GD14MY']]"
```

---

## 13. 검증하지 못한 것 (명시)

| 항목 | 이유 | 등급 |
|------|------|------|
| 실기기/가상기기 설치 실행 | 안전 경계 (플래싱/파티션 변경 금지) | UNVERIFIED |
| 복구 성공률 | 실측 불가 | UNKNOWN |
| 벽돌 위험 확률 | 실측 불가 | UNKNOWN |
| GPIO 비트의 물리적 의미 | 하드웨어 문서/측정 없음 | UNKNOWN |
| `MIM1:` 3바이트 프로토콜 | MICOM 문서 없음 | UNKNOWN |
| `.hdr`/`.spd` 내부 포맷 | 미분석 | UNKNOWN |
| `MAP.spd` 전체 CRC | 대용량, 시간 제약 | PARTIAL |
| `i30_2013.ver` 소비자 | 정적 참조 미확인 | UNKNOWN |
| `/emergency` → 모드 2 | 슬래시 정규화 미확인 | PARTIAL |
| `install.exe` ARM/Thumb 혼용 | 함수 경계 미확정 | UNKNOWN |

---

## 14. 재현 명령 모음

```powershell
# 해시
python -c "import hashlib;[print(p,hashlib.sha256(open(p,'rb').read()).hexdigest()) for p in ['firmware/original/install.exe','firmware/original/AVNRecovery.exe']]"

# install.crc 본문 CRC
python -c "import zlib;d=open('firmware/original/GD13MY/install.crc','rb').read();i=d.index(b'\n')+1;print(d[:i].strip().decode(),format(zlib.crc32(d[i:])&0xffffffff,'08x'))"

# .ver 40개 대조
python build/gd13my-oem-recovery-20261204/check_ver.py

# PE 요약
python build/gd13my-oem-recovery-20261204/analyze_pe.py

# 디스어셈블리 + 주석
python build/gd13my-oem-recovery-20261204/disasm_pe.py firmware/original/install.exe build/gd13my-oem-recovery-20261204/install.asm
python build/gd13my-oem-recovery-20261204/annotate_imports.py
```

> `_check_ver.py` 는 5절 스크립트를 옮긴 검증 도구다. `build/gd13my-oem-recovery-20261204/check_ver.py` 로 실행한다.

---

## 15. 증거 파일 목록

| 파일 | 내용 |
|------|------|
| `build/gd13my-oem-recovery-20261204/install.asm` | 전체 디스어셈블리 |
| `build/gd13my-oem-recovery-20261204/install.annotated.asm` | 임포트/문자열 주석 포함 |
| `build/gd13my-oem-recovery-20261204/install.thunks.json` | 290개 임포트 thunk |
| `build/gd13my-oem-recovery-20261204/AVNRecovery.annotated.asm` | 전체 디스어셈블리 |
| `build/gd13my-oem-recovery-20261204/AVNRecovery.thunks.json` | 33개 임포트 thunk |
| `build/gd13my-oem-recovery-20261204/oem-imports.json` | 심볼/주소 매핑 |
| `build/gd13my-oem-recovery-20261204/AutoStartUp.exe.img` | 재구성 이미지 |
| `build/gd13my-oem-recovery-20261204/AutoStartUp.exe.asm` | 재구성 디스어셈블리 |
| `build/gd13my-oem-recovery-20261204/AutoStartUp.exe.layout.json` | 섹션/엔트리 |
| `build/gd13my-oem-recovery-20261204/AVNSysInit.exe.img` | 재구성 이미지 |
| `build/gd13my-oem-recovery-20261204/pe-summary.json` | PE 요약 |
