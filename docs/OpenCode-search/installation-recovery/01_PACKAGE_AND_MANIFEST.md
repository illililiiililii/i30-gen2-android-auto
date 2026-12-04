# GD13MY OEM 설치/복구 리서치 — 01 패키지 구조와 매니페스트

> **문서 ID**: IR-01
> **상태**: 정적 분석 (파일/CRC 직접 대조)
> **대상**: `firmware/original/`, `firmware/original/GD13MY/`
> **기준 커밋**: `0e7cb1c`
> **안전 범위**: 읽기 전용. 파일 수정/생성 없음.

---

## 1. 디렉터리 트리

```text
firmware/original/
├─ install.exe            346,112 B   OEM 설치기
├─ AVNRecovery.exe          7,168 B   복구 런처
├─ install.md5                 16 B   install.exe raw MD5
├─ i30_2013.ver             2,215 B   43개 파일 CRC/크기 매니페스트
├─ COMMON/
│  ├─ MAP.hdr              75,008 B
│  ├─ MAP.spd.000   1,063,906,489 B
│  ├─ MAP.spd.001   1,069,777,105 B
│  └─ MAP.spd.002     393,880,506 B
├─ GD/                      (일반 GD 변종)
│  ├─ ACC.hdr 368 B, ACC.spd.000 0 B
│  ├─ APP.hdr 10,264 B, APP.spd.000 23,779,858 B
│  ├─ BSP.hdr 464 B, BSP.spd.000 13,246,777 B
│  ├─ MICOM.hdr 360 B, MICOM.spd.000 173,308 B
│  ├─ bkgnd.bmp 768,054 B, model.bin 60 B
│  ├─ install.ini 2,497 B, install.crc 1,107 B
├─ GD13MY/                  (본 문서의 대상 변종)
│  ├─ ACC.hdr 368 B, ACC.spd.000 0 B
│  ├─ APP.hdr 10,192 B, APP.spd.000 23,456,390 B
│  ├─ BSP.hdr 464 B, BSP.spd.000 13,246,777 B
│  ├─ MICOM.hdr 360 B, MICOM.spd.000 138,993 B
│  ├─ bkgnd.bmp 768,054 B, model.bin 59 B
│  ├─ install.ini 2,497 B, install.crc 1,107 B
└─ GD14MY/                  (별도 변종)
```

> `install.exe`, `AVNRecovery.exe`, `install.md5`, `i30_2013.ver` 는 루트에 1벌만 존재하고,
> 변종별 차이는 `GD*/` 하위의 컴포넌트 이미지와 `install.crc`/`install.ini`/`model.bin` 에 있다.

---

## 2. `install.md5` — 16바이트 raw MD5

`install.md5` 는 텍스트가 아닌 **바이너리 16바이트**다. 파일을 그대로 읽으면 다음과 같다.

```text
bf c1 bc 95 fa 72 ff 12 d4 7f 94 b4 fa a1 bf 02
```

`install.exe` 의 MD5 와 일치한다 (VERIFIED).

| 항목 | 값 |
|------|-----|
| `install.md5` raw | `bfc1bc95fa72ff12d47f94b4faa1bf02` |
| `install.exe` MD5 | `bfc1bc95fa72ff12d47f94b4faa1bf02` |
| `install.exe` SHA-256 | `cfe2ea0e84f2bc4fce518315e7e432a89321e2935bc413b0bcaef6774735272a` |
| `install.exe` CRC32 | `4cead4ab` |

즉, `install.md5` 는 별도 매니페스트가 아니라 설치기 자기 자신의 무결성 값이다.

---

## 3. `i30_2013.ver` — 43개 파일 매니페스트

### 3.1 형식

```text
+|14156|GD13MY.KOR.SOP.00.061|HM|i30_2013|171|0
i30_2013|AVNRecovery.exe|217076|-1777293601|7168|1
i30_2013\COMMON|MAP.hdr|217077|-1499286805|75008|1
i30_2013\GD13MY|APP.hdr|217095|-749495628|10192|1
i30_2013|install.exe|217117|1290458283|346112|1
i30_2013|install.md5|217118|-716063171|16|1
```

- 1행: `+|…|버전 문자열|HM|i30_2013|171|0` 형태의 헤더.
- 2행부터 43행: `기준경로|파일명|ID|CRC32|크기|플래그` 의 파이프 구분 레코드.
- CRC32 는 **부호 있는 32비트 10진수**로 기록된다. 예: `-1777293601` = `0x9610A6DF`.
- ID 는 `217076`~`217118` 로 1씩 증가한다.
- 마지막 플래그는 전부 `1`.

### 3.2 헤더

| 필드 | 값 |
|------|-----|
| 버전 | `GD13MY.KOR.SOP.00.061` |
| 리전/빌드 | `HM` |
| 패키지 루트 | `i30_2013` |
| 리비전 | `171` |
| 예약 | `0` |
| 선두 값 | `14156` (의미 **UNKNOWN**) |

### 3.3 대조 결과

| 구분 | 결과 | 등급 |
|------|------|------|
| 총 레코드 수 | 43 (헤더 제외) | **VERIFIED** |
| CRC/크기 일치 (MAP.spd 3개 제외 40개) | 40/40 일치 | **VERIFIED** |
| MAP.spd.000/001/002 | 크기 일치, CRC 미재계산(대용량) | **PARTIAL** |
| 파일명 매핑 | `기준경로` + `\` + `파일명` 으로 실제 파일과 1:1 대응 | **VERIFIED** |
| 변종 블록 | `GD`, `GD13MY`, `GD14MY` 각 12개 + 루트 7개 | **VERIFIED** |

검증 스크립트(요지):

```python
import zlib, os
rows = [l.split('|') for l in open('firmware/original/i30_2013.ver', encoding='utf-8').read().splitlines()[1:]]
for base, name, _id, crc, size, _flag in rows:
    rel = base.replace('i30_2013', '').strip('\\')
    p = os.path.join('firmware/original', rel, name)
    if 'MAP.spd' in name:      # 대용량, 별도 검증
        continue
    data = open(p, 'rb').read()
    assert len(data) == int(size)
    assert (zlib.crc32(data) & 0xFFFFFFFF) == (int(crc) & 0xFFFFFFFF)
```

> 3개의 `MAP.spd.*` 는 각각 약 1.06 GB / 1.07 GB / 0.39 GB 로, 크기 필드는 일치하지만
> 전체 CRC 재계산은 이번 분석에서 생략했다. `install.crc` 에는 이들을 위한 **블록 CRC**가 따로 있다(4절).

---

## 4. `install.crc` — 컴포넌트 CRC + 본문 CRC

### 4.1 형식

`install.crc` 는 16행이다.

```text
da46babf
ACC.hdr	368	36033f9c
ACC.spd.000	0	
APP.hdr	10192	d3539ab4
APP.spd.000	23456390	f10d17ac
bkgnd.bmp	768054	061666d6
BSP.hdr	464	ed281134
BSP.spd.000	13246777	82214142
install.ini	2497	fe08fa3f
../COMMON/MAP.hdr	75008	a6a2b2eb
../COMMON/MAP.spd.000	1063906489	3c7057a9 82379c7b 5ac7db55 … (31개)
../COMMON/MAP.spd.001	1069777105	6ada0365 d8dbf114 047f3337 … (31개)
../COMMON/MAP.spd.002	393880506	118a4171 72fc7834 43dd510b … (11개)
MICOM.hdr	360	c70d27c0
MICOM.spd.000	138993	795a3c72
model.bin	59	bb818e47
```

- 1행: **본문 전체의 CRC32**. `install.crc` 의 첫 줄 이후 바이트를 CRC32 한 값이
  `da46babf` 와 일치한다 (VERIFIED, 직접 계산).
- 2행부터: `파일명<TAB>크기<TAB>CRC32` 구조. `MAP.spd.*` 는 CRC 뒤에 블록 CRC가 이어진다.
- 경로는 `GD13MY` 디렉터리 기준 상대 경로다 (`../COMMON/...`).

### 4.2 대조 결과 (GD13MY)

| 파일 | 크기 | CRC32 | 일치 |
|------|------|-------|------|
| `ACC.hdr` | 368 | `36033f9c` | ✅ |
| `ACC.spd.000` | 0 | (빈 값) | ✅ |
| `APP.hdr` | 10,192 | `d3539ab4` | ✅ |
| `APP.spd.000` | 23,456,390 | `f10d17ac` | ✅ |
| `bkgnd.bmp` | 768,054 | `061666d6` | ✅ |
| `BSP.hdr` | 464 | `ed281134` | ✅ |
| `BSP.spd.000` | 13,246,777 | `82214142` | ✅ |
| `install.ini` | 2,497 | `fe08fa3f` | ✅ |
| `MICOM.hdr` | 360 | `c70d27c0` | ✅ |
| `MICOM.spd.000` | 138,993 | `795a3c72` | ✅ |
| `model.bin` | 59 | `bb818e47` | ✅ |
| `../COMMON/MAP.hdr` | 75,008 | `a6a2b2eb` | ✅ |
| `MAP.spd.000/001/002` | 대용량 | 블록 CRC 31/31/11 | **PARTIAL** (블록 미재계산) |

`install.crc` 가 포함하지 않는 파일: `install.exe`, `install.md5`, `install.crc` 자기 자신,
`AVNRecovery.exe`. 이들은 `i30_2013.ver` 가 커버한다.

### 4.3 무결성 이중 구조

| 매니페스트 | 범위 | 특징 |
|------------|------|------|
| `i30_2013.ver` | 패키지 전체 43개 | 전 변종 + 루트 실행 파일, 크기/CRC |
| `install.crc` | 설치 대상 15개 | 변종별 컴포넌트 + 모델 파일, MAP 블록 CRC |
| `install.md5` | `install.exe` 1개 | raw MD5 |

즉, 패키지를 수정하면 `install.crc`(그리고 필요 시 `.ver`)를 함께 갱신해야 한다.
`install.exe` 가 어느 매니페스트를 어떤 순서로 검사하는지는 02 문서 6절 참조.

---

## 5. `install.ini` — 설치/포맷/백업 플래그

### 5.1 전체 플래그

```ini
[bsp]
install=1

[app]
install=1
format=1
backup=1
back01=/DiskA/model.bin

[acc]
install=1
format=1
backup=43
back01=/DiskA3/SYSTEM/CALIB.CGF
… back43=/DISKA3/Navi/TPEG/POI_CT.dat

[map]
install=1
format=1

[micom]
install=1

[bluetooth]
install=0

[option]
reset mode=0
partitioning=0
new ui=0
```

| 섹션 | install | format | backup | 비고 |
|------|:------:|:------:|:------:|------|
| `bsp` | 1 | — | — | BSP 이미지 적용 |
| `app` | 1 | 1 | 1 | APP 파티션 포맷 + `model.bin` 1개 백업 |
| `acc` | 1 | 1 | 43 | ACC 파티션 포맷 + 43개 경로 백업 |
| `map` | 1 | 1 | — | MAP 포맷 |
| `micom` | 1 | — | — | MICOM 이미지 적용 |
| `bluetooth` | 0 | — | — | **비활성** |
| `option` | — | — | — | `reset mode=0`, `partitioning=0`, `new ui=0` |

`[option]` 세 값이 모두 0 이므로, 순정 패키지의 기본 동작은 **재설정/재파티셔닝/새 UI 없음**이다.
다만 `partitioning=0` 이 `install.exe` 의 파티션 코드 경로를 실제로 끄는지는 정적으로 확인하지 못했다
(02 문서 7절, 07 문서 U-07).

### 5.2 백업 목록 성격

- APP 백업은 `model.bin` 1개뿐이다. `back01=/DiskA/model.bin`.
- ACC 백업 43개는 캘리브레이션(`CALIB.CGF`), 내비 사용자 데이터, 블루투스 주소/전화번호부,
  TPEG/POI 데이터, 사진첩 등 사용자/차량 고유 데이터다.
- 백업 파일은 `install.exe` 내부에서 `/temp/upd_bk/backup%02d.upd` 이름 규칙으로 복사된다
  (`0x12e78` ~ `0x12eb0`). 백업/복원 순서는 **UNKNOWN**.

---

## 6. `install.ini` 로컬라이즈 문자열

`[string.0x0412]` 섹션에 업그레이드 안내 문구 6개(`string01`~`string06`)가 있다.
한글 텍스트가 포함되어 있으며, 이번 분석의 UTF-8 뷰에서는 일부가 깨져 보인다.
문구 내용은 설치/업그레이드 UI 안내로 추정되나 **HYPOTHESIS** 이며, 이 문서에서는 해석하지 않는다.

---

## 7. 변종 비교 (GD / GD13MY / GD14MY)

| 항목 | GD | GD13MY | GD14MY |
|------|----|--------|--------|
| `install.ini` SHA-256 앞 16자 | `6d1e4a7ab827b00d` | `6d1e4a7ab827b00d` | `6d1e4a7ab827b00d` |
| `install.ini` 크기 | 2,497 | 2,497 | 2,497 |
| `APP.hdr` | 10,264 | 10,192 | 10,192 |
| `APP.spd.000` | 23,779,858 | 23,456,390 | 23,470,980 |
| `BSP.spd.000` | 13,246,777 | 13,246,777 | 13,148,396 |
| `MICOM.spd.000` | 173,308 | 138,993 | 173,590 |
| `model.bin` | 60 | 59 | 68 |
| `install.crc` SHA-256 앞 16자 | `94186ce1dfb6f50d` | `c7bfc0af14380a7b` | `a1f6d44b96dc8791` |

- `install.ini` 는 세 변종이 **완전히 동일**하다 (VERIFIED, SHA-256 동일).
- 차이는 컴포넌트 이미지(`APP`/`BSP`/`MICOM`)와 `model.bin`, `install.crc` 에 집중된다.
- GD 와 GD13MY 는 `BSP.spd.000` 이 동일하다. GD14MY 는 BSP 부터 다르다.
- 따라서 **변종 혼용은 `install.crc`/`.ver` CRC 불일치로 이어질 수 있다.** 실제 차단 동작은 02 문서 6절.

---

## 8. `.hdr` / `.spd.NNN` 의 성격

- `BSP/APP/ACC/MAP/MICOM` 각각 `*.hdr` + `*.spd.000…` 로 분할되어 있다.
- `ACC.spd.000` 은 0바이트이며, `ACC.hdr` 만 368바이트다. ACC 는 별도 대용량 이미지가 없는 것으로 보인다.
- `MAP.spd` 는 000/001/002 세 조각이고, `install.crc` 에 조각별 블록 CRC가 있다.
- `.hdr`/`.spd` 내부 포맷(헤더 필드, 압축/암호화, 조각 연결 방식)은 **UNKNOWN** 이다.
  이번 분석은 파일 크기/CRC 수준까지만 확인했다.

---

## 9. 이 문서의 미확인 항목

| ID | 항목 | 상태 |
|----|------|------|
| M-01 | `.ver` 선두 `14156` 의 의미 | UNKNOWN |
| M-02 | `.hdr`/`.spd` 내부 포맷 | UNKNOWN |
| M-03 | `MAP.spd` 블록 CRC 재계산 | PARTIAL |
| M-04 | `[option] partitioning=0` 의 실제 효과 | UNKNOWN |
| M-05 | 백업/복원 순서와 실패 시 롤백 | UNKNOWN |
| M-06 | `install.crc` 를 읽는 정확한 검사 시점/순서 | PARTIAL (02 문서) |
