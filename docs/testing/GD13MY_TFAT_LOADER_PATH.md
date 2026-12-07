# GD13MY 비상 복구의 DiskA 등록과 순정 로더 경로

후속 추적에서 드라이버가 거부한 DiskA 상대 LBA 4113 쓰기 버퍼를 관찰했다. 그 버퍼에는 클러스터 6을 가리키는 `Application` 루트 엔트리가 들어 있었다. [직접 관찰과 파티션 생성 경계](GD13MY_RECOVERY_WRITER_AND_VIDEO.md)

2026-12-07. 정상 PC 대조는 `build/recovery/media/stock-diska.img`와 기존 내부 이미지다. 비상 복구 대조는 이전에 보관한 `build/accel-recovery-trial/restored/merged.img`다. 두 이미지를 읽기 전용으로 열었다. 비상 USB 설치를 다시 실행하지 않았다.

## 부트 레코드와 포맷터

| 항목 | 정상 DiskA | 비상 복구 DiskA |
| --- | --- | --- |
| MBR 유형, 시작, 길이 | `0x0c`, 2048, 524288 | `0x06`, 1, 524287 |
| BPB 유형 표식과 섹터 크기 | FAT32, 512 B | TFAT32, 512 B |
| 클러스터, 예약 구간, FAT 하나 | 1, 32, 4065섹터 | 16, 3072, 512섹터 |
| 데이터 클러스터 수 | 516126 | 32511 |
| BPB 숨은 섹터, 확장 플래그, 버전 | 모두 0 | 모두 0 |
| 백업 부트 위치와 내용 | 6, 주 부트 섹터와 동일 | 0, 백업 미지정 |
| FSInfo | 상대 섹터 1, 서명 정상, 힌트 516125와 2 | 상대 섹터 1, 서명 정상, 힌트 두 개 모두 `0xffffffff` |
| FAT 루트 체인 | 클러스터 2 | 클러스터 2 → 3 |
| 루트의 디렉터리 짧은 이름 | `APPLICAT`, `SHARED` | `SHARED` |

OpenCode가 확인한 순정 `install.exe`의 `FormatVolumeEx` 호출은 `0x136b8`이다. .061 ROM의 `k.fatutil.dll` 내부 `0xc02f2d8c–0xc02f2da0`을 실행해 입력 플래그 0, 1, 2, 3이 각각 2, 3, 2, 3으로 저장되는 것을 확인했다. 이 공통 FAT 포맷 경로는 호출 옵션에 TFAT 비트 `0x02`를 추가한다. `0xc02f2e70–0xc02f2e7c`는 이 비트로 FAT 두 개를 고른다. `0xc02f35ac`는 같은 비트로 TFAT 루트 표식과 `DONT_DEL` 항목을 만드는 쪽을 선택한다. 비상 사본의 루트 첫 클러스터에는 16개 섹터 모두 이 반복 표식이 있다. [OpenCode 설치기 정적 분석](../OpenCode-search/installation-recovery/02_INSTALL_EXE_STATIC_ANALYSIS.md) · [Windows CE FORMAT_OPTIONS](https://learn.microsoft.com/en-us/previous-versions/windows/embedded/ms890413%28v%3Dmsdn.10%29)

순정 포맷터의 `0xc02f3228–0xc02f3288`을 실행했을 때 FAT32 크기·확장 플래그·버전·루트·FSInfo·백업 필드는 각각 `512, 0, 0, 2, 1, 0`으로 기록됐다. `0xc02f3364–0xc02f33c8`은 미상 힌트를 포함한 FSInfo 512바이트 전체를 비상 이미지와 똑같이 만들고 볼륨 상대 섹터 1을 쓰기 대상으로 넘겼다. 이 코드의 출력은 비상 이미지의 백업 미지정과 FSInfo 차이를 설명한다. 앞선 순정 ARM 시험에서 확인한 `mspart.dll`의 기본 유형 `0x06`과 포맷터의 4096섹터 메타데이터 정렬은 별도 선택이다. [유형·메타데이터 분기](GD13MY_NATIVE_MENU_TLS_TFAT.md#tfat-상대-lba-4113)

## 발생 지점 확인

1. 순정 exfat 모듈의 클래식 FAT 검사 `0xc02c3a30`에 두 주 부트 섹터를 각각 공급했다. 두 입력 모두 승인값 1을 반환했다. RAM 대조군에서 서명만 제거했을 때는 0이었다. 순정의 검사 결과는 일반 FAT 도구가 클러스터 수로 분류한 유형과 구분한다.
2. 32 MHz 헤드리스 WinCE에서 원본 이미지를 한 개씩 읽기 전용으로 부팅하고 순정 저장소 진입·반환 주소만 계측했다. 정상과 비상 이미지 모두 첫 MBR 파티션의 BPB 읽기, FAT 볼륨 객체 생성, `DiskA` 이름으로 등록 요청과 0이 아닌 등록 핸들, 볼륨 초기화 성공값 0을 기록했다. 따라서 비상 사본의 `0x06` 유형, 백업 위치 0, FSInfo의 미상 힌트와 32511 클러스터는 이 실행에서 볼륨 등록을 막지 않았다.
3. 비상 사본에서 순정 MMC는 절대 LBA 135183을 읽었다. 이는 복구 설치기가 이미 거부당한 상대 LBA 4113이다. 이 섹터는 두 번째 루트 클러스터의 첫 섹터이며 이전 FAT 바이트가 남아 있다. 루트에서 `Application`은 열리지 않고 다음 섹터의 `Shared`만 디렉터리로 관측된다.
4. 같은 비상 부팅의 `FSD_CreateFileW`는 첫 DiskA 볼륨 객체에서 `\Application\UComH_New.EXE`를 실제로 조회했다. 내부 반환점 `0xc02c2374`에서 값 3을 기록했고, 이후 AutoStartUp은 실행 실패 2를 기록했다. 정상 대조에서는 같은 경로의 순정 로더가 실행됐다. 과거 `OpenPartition fail (err:2)` 로그만으로 비상 사본에서 DiskA 마운트가 실패했다고 본 판정을 정정한다. [Win32 오류 코드 3](https://learn.microsoft.com/windows/win32/debug/system-error-codes--0-499-)

**가상 비상 복구의 직접 부팅 장애는 등록된 DiskA 루트에서 순정 로더 경로를 탐색할 수 없다는 점이다.** 4113 쓰기 거부와 이전 FAT 데이터 잔존, `Application` 루트 엔트리 누락이 같은 사본에서 이어진다. 거부된 요청의 원래 버퍼와 실기의 정상 비상 배치는 미확인이다. 하위 클러스터에서 공식 119개를 확인한 결과는 그대로 유효하다.

## 정상 복구 재개 지점

복구의 우선 조건은 모델에 맞는 순정 복원 경로에서 루트의 `Application`을 만들고, USB 제거 후 순정 로더와 UI까지 실행하는 것이다. 비상 설치기에서 생성되는 MBR 유형만 바꾸거나 백업 부트를 추가해도 관측된 루트 탐색 상태의 복구는 입증되지 않는다. 기존 Explorer와 일반 설치기의 대안은 UComH 창이 필요한 조건을 넘지 못했다. 동일 부품의 공식 비상 배치·포맷 순서 또는 동일 모델의 승인된 서비스 복원 절차가 확보되면, 순정 보호 루틴을 그대로 둔 상태에서 새 루트 체인과 정상 콜드 부팅을 검증한다. 실기 설치는 HOLD다. [일반 설치기의 UComH 의존성](GD13MY_INDEPENDENT_OEM_FOLLOWUP.md#독립-복구-재검토)

## 도구와 증거

- `tools/probe_gd13my_boot_records.py <정상 이미지> <비상 이미지>`는 BPB·MBR·FSInfo·루트 체인과 순정 ARM 포맷 필드를 대조한다.
- 기존 `tools/audit_gd13my_recovery_clusters.py`에 원래 FAT 루트에서 공식 로더까지 읽는 검사와 `--require-loader`를 추가했다. 정상 대조에서는 공식 로더 바이트가 일치했다. 비상 복구에서는 하위 클러스터의 공식 파일 119개가 일치해도 엄격 검사 종료 코드가 1이다. 호스트 읽기는 게스트 실행과 별개다.
- 로컬 `build/gd13my-tfat-mount-triage/`의 `boot-records.json`, `normal-paths.json`, `emergency-paths.json`, `emergency-lookup.json`, `root-loader-strict.json`에 원시 증거를 보관한다. 새 디스크 이미지는 생성하지 않았다. 전체 회귀는 196건 중 193건 통과, 3건 생략이다.
