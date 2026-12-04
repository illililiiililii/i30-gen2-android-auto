# GD13MY OEM 설치/복구 리서치 — 00 개요

> **문서 ID**: IR-00
> **상태**: 1차 정적 분석 (실기기/가상기기 실행 미검증)
> **대상**: `firmware/original` 의 GD13MY OEM 설치 패키지
> **기준 커밋**: `0e7cb1c` — Verify GD13MY OEM installer gates and APP bench recovery
> **작성일**: 2026-12-04
> **증거 디렉터리**: `build/gd13my-oem-recovery-20261204/`
> **안전 범위**: 읽기 전용. 플래싱, 부트로더, BSP, 커널, 파티션, MICOM 변경 및 실기기 조작 없음.

---

## 1. 목적

이 문서군은 GD13MY 순정 OEM 설치 패키지가 **무엇을 검사하고, 어떤 순서로 파티션을 포맷하며,
어떤 파일을 어디에 복사하고, 복구 모드에서 어떤 실행 파일을 띄우는지**를 정적 증거로 설명한다.

목표는 다음 네 가지다.

1. `install.exe` / `AVNRecovery.exe` / `AutoStartUp.exe` / `install.ini` 의 역할과 호출 관계를 주소 단위로 정리한다.
2. 패키지 무결성 구조(`i30_2013.ver`, `install.crc`, `install.md5`)를 실제 파일과 대조해 검증한다.
3. 부팅 → 강제 업데이트 → 복구 앱 → 설치 모드로 이어지는 체인을 조건과 함께 도식화한다.
4. **파일 단위 설치(부분 교체)가 순정 설치기로 가능한지**를 증거에 근거해 판정한다.

이 문서는 복구 성공률, 벽돌 위험 확률, 실기기 호환성을 주장하지 않는다. 그 항목은 실측 없이는
`UNKNOWN` 이며, 07 문서에서 미확인 항목으로 분리한다.

---

## 2. 핵심 결론 요약

| # | 결론 | 등급 |
|---|------|------|
| C-01 | 패키지는 이중 무결성 구조다. `i30_2013.ver` 는 43개 파일의 CRC32/크기를, `install.crc` 는 15개 파일 CRC 와 본문 CRC(`da46babf`)를 담는다. | **VERIFIED** |
| C-02 | `install.exe` 는 ARM PE32(Thumb 아님, machine `0x1c2`)이며 COREDLL ordinal 299개와 `FATUTIL.dll!FormatVolumeEx` 1개를 임포트한다. | **VERIFIED** |
| C-03 | `install.exe` 는 인자 문자열을 `normal` / `emergency` / `source` 와 `_wcsicmp` 로 비교해 모드(1/2/3)를 설정하는 분기를 가진다. | **VERIFIED** (분기), 호출자 **UNKNOWN** |
| C-04 | `install.exe` 전체에서 `FormatVolumeEx` 호출은 `0x136b8` 한 곳뿐이며, `0x133e8` 포맷 헬퍼 안에 있다. | **VERIFIED** |
| C-05 | `AutoStartUp.exe` 는 `GIO1:` GPIO 값을 IOCTL `0x00220c0c` 로 읽어 1이면 강제 업데이트로 분기한다. | **VERIFIED** (분기), GPIO 비트 의미 **UNKNOWN** |
| C-06 | `AVNRecovery.exe` 는 `MIM1:` 에 `E0 01 64` 3바이트를 쓰고 3000 ms 대기한 뒤, `\DiskB\install.exe` → `\DiskA\install.exe` 순서로 `\temp\install.exe` 에 복사하고 `/emergency` 로 실행한다. | **VERIFIED** (복사/인자), 바이트 의미 **UNKNOWN** |
| C-07 | 부팅 체인은 `AutoStartUp → (GPIO=1) → AVNRecovery → install.exe /emergency` 이다. | **PARTIAL** (`/emergency` → `emergency` 정규화 미확인) |
| C-08 | 순정 설치기는 APP/ACC/MAP 에 대해 `format=1` 이므로 **파일 단위 교체형 설치기가 아니다.** | **VERIFIED** (설정/포맷 경로), 우회 가능성 **UNKNOWN** |

---

## 3. 증거 등급 정의

| 등급 | 의미 | 이 문서에서의 사용 |
|------|------|--------------------|
| **VERIFIED** | 바이너리 바이트, 디스어셈블리, 파일 해시/CRC 를 직접 확인해 재현 가능한 사실 | 주소, 상수, 문자열, 파일 크기/CRC |
| **PARTIAL** | 일부 조건/경로만 확인되었거나, API 이름을 사용 패턴으로 추정한 경우 | 임포트 이름 추정, 체인 일부 |
| **HYPOTHESIS** | 구조/의미를 정황으로 해석한 경우. 반증 가능 | 객체 필드 의미, 모드 값 의미 |
| **UNKNOWN** | 정적/실행 증거가 없어 판단 불가 | 실기기 동작, GPIO 의미, 성공률 |

원칙: **추론을 사실로 승격하지 않는다.** `PARTIAL`/`HYPOTHESIS` 는 관련 표에서 명시한다.

---

## 4. 산출물과 읽는 순서

| 문서 | 내용 |
|------|------|
| [00_OVERVIEW.md](00_OVERVIEW.md) | 목적, 결론, 증거 등급, 재현 방법 |
| [01_PACKAGE_AND_MANIFEST.md](01_PACKAGE_AND_MANIFEST.md) | 패키지 트리, `.ver`/`.crc`/`.md5`, `install.ini`, 변종 차이 |
| [02_INSTALL_EXE_STATIC_ANALYSIS.md](02_INSTALL_EXE_STATIC_ANALYSIS.md) | `install.exe` PE 사실, 전역 경로, 검증/포맷/플래그/리셋 파이프라인 |
| [03_AUTOSTARTUP_BOOT_CHAIN.md](03_AUTOSTARTUP_BOOT_CHAIN.md) | `AutoStartUp.exe` 재구성, GPIO 강제 업데이트, 정상 부팅 |
| [04_AVNRECOVERY_STATIC_ANALYSIS.md](04_AVNRECOVERY_STATIC_ANALYSIS.md) | `AVNRecovery.exe` 윈도우, MICOM 기록, 복사/실행 |
| [05_BOOT_AND_RECOVERY_FLOW.md](05_BOOT_AND_RECOVERY_FLOW.md) | 전체 체인 도식과 단계표 |
| [06_FILE_LEVEL_INSTALL_FEASIBILITY.md](06_FILE_LEVEL_INSTALL_FEASIBILITY.md) | 파일 단위 설치 가능성 판정 |
| [07_RISKS_UNKNOWNS_AND_NEXT.md](07_RISKS_UNKNOWNS_AND_NEXT.md) | 위험, 미확인 목록, 다음 단계 |
| [EVIDENCE_VERIFICATION.md](EVIDENCE_VERIFICATION.md) | 주장별 증거 검증표, 해시, 재현 명령 |

처음 읽는 경우 **00 → 05 → 06 → 07** 순서를 권한다. 세부 주소가 필요하면 02/03/04 를 참조한다.

---

## 5. 대상 파일과 식별자

| 파일 | 크기 | SHA-256 | 역할 |
|------|------|---------|------|
| `install.exe` | 346,112 B | `cfe2ea0e84f2bc4fce518315e7e432a89321e2935bc413b0bcaef6774735272a` | OEM 설치기 |
| `AVNRecovery.exe` | 7,168 B | `3da922bf687d5574f1890bbbc05e41192b06d964a0f0bf45e25b5dbd90e4f770` | 복구 런처 |
| `install.md5` | 16 B | `48af6031…4108e` (파일 해시) | `install.exe` 의 raw MD5 값 보관 |
| `i30_2013.ver` | 2,215 B | `70d8068c…c28c6ac` | 43개 파일 CRC32/크기 매니페스트 |
| `GD13MY/install.crc` | 1,107 B | — | 15개 파일 CRC + 본문 CRC |
| `GD13MY/install.ini` | 2,497 B | — | 설치/포맷/백업 플래그 |

`install.md5` 는 텍스트가 아니라 **16바이트 raw MD5** 이며 값은
`bfc1bc95fa72ff12d47f94b4faa1bf02` 로 `install.exe` 의 MD5 와 일치한다 (VERIFIED).

자세한 대조 결과는 01 문서 3~5절 참조.

---

## 6. 재현 방법

모든 명령은 저장소 루트(`F:\i30-gen2-android-auto`)에서 실행한다. 산출물은 이미
`build/gd13my-oem-recovery-20261204/` 에 생성되어 있으므로, 재생성은 선택 사항이다.

```powershell
# 1) 해시 확인
python -c "import hashlib;print(hashlib.sha256(open('firmware/original/install.exe','rb').read()).hexdigest())"
python -c "import hashlib;print(hashlib.sha256(open('firmware/original/AVNRecovery.exe','rb').read()).hexdigest())"

# 2) PE 요약
python build/gd13my-oem-recovery-20261204/analyze_pe.py

# 3) install.exe 전체 디스어셈블리(캐시)
python build/gd13my-oem-recovery-20261204/disasm_pe.py firmware/original/install.exe build/gd13my-oem-recovery-20261204/install.asm

# 4) 임포트 주석 부착
python build/gd13my-oem-recovery-20261204/annotate_imports.py

# 5) CE ROM 모듈 재구성(AutoStartUp/AVNSysInit)
python tools/phase1_rom.py  # 기존 산출물 사용 시 생략
```

기존 산출물:

- `install.asm`, `install.annotated.asm`, `install.thunks.json`
- `AVNRecovery.asm`, `AVNRecovery.annotated.asm`, `AVNRecovery.thunks.json`
- `AutoStartUp.exe.img`, `AutoStartUp.exe.layout.json`, `AutoStartUp.exe.asm`
- `AVNSysInit.exe.img`, `AVNSysInit.exe.layout.json`
- `oem-imports.json`, `pe-summary.json`

---

## 7. 비목표와 제한

- **비목표**: 실기기 플래싱, 부트로더 진입, 파티션 재작성, MICOM 명령 실행, USB/ADB 상태 조작.
- **비목표**: 복구 성공 확률, 벽돌 위험 수치, 특정 모델 하드웨어 지원 판정.
- **제한**: `install.exe` 는 Capstone 에서 ARM 모드로 디스어셈블되었다. PE 머신은 `0x1c2`(ARM)이며
  기존 분석 관례를 유지했다. Thumb 혼용 여부는 미확인이다.
- **제한**: `AutoStartUp.exe` 는 CE ROM 에서 평탄 이미지로 재구성했고, E32 임포트 이름은 해석되지 않았다.
  호출 대상 API 이름은 사용 패턴으로 추정했다(PARTIAL).
- **제한**: 모든 판정은 **오프라인 정적 분석**이다. 기존 `tools/verify_gd13my_oem_gate.py` 의 ARM/Unicorn
  분기 테스트는 게이트 배치 증거로만 인용하며, 실제 저장소 쓰기 증거가 아니다.

---

## 8. 관련 기존 자료

- `docs/PROJECT_STATUS.md`, `docs/NEXT_TASKS.md`, `docs/HANDOFF.md`
- `docs/firmware/FIRMWARE_PACKAGING.md` — 패키지/적용/복구 기준선
- `docs/safety/PHASE6_BRICK_RISK_ASSESSMENT.md` — 위험 프레이밍
- `docs/research/DEEP_REVERSE_ENGINEERING.md` — 부팅/복구 문자열 주소
- `docs/testing/GD13MY_GPT_HANDOFF_20261203.md` — OEM 게이트/벤치 선행 결과
- `tools/verify_gd13my_oem_gate.py` — CRC/포맷/컴포넌트 분기 ARM 테스트
