# GD13MY 외부 복구 재검증

후속 순정 WinCE 계측에서는 비상 복구 DiskA의 볼륨 등록이 성공하고 Application 아래의 순정 로더 조회가 실패했다. [마운트와 경로 탐색 판정](GD13MY_TFAT_LOADER_PATH.md)

**실기 설치 HOLD.** 공식 APP 119개를 정상 파티션 레이아웃의 PC 사본에 넣으면 WinCE 부팅과 순정 UI가 돌아온다. 순정 외부 USB 설치기가 재생성한 DiskA에서는 USB 분리 후 기동이 실패한다. 독립 복구 패키지의 합격 조건은 순정 UI 없이 진입해 공식 파일을 복원하고, 같은 복원 결과로 재부팅해 DiskA와 순정 UI를 확인하는 것이다.

상대 LBA 4113의 순정 ARM 거부를 재현하고, 같은 절대 섹터가 에뮬레이터 MMC에서 정상 기록되는 대조를 추가했다. `mspart.dll`의 `SkipSector1` 분기 실험과 사용자용 USB 절차는 최신 판정에 있다. [순정 TFAT 쓰기 검증](GD13MY_OEM_RELEASE_CHECK.md#1-tfat-쓰기-거부)

## 실패 위치

- 공식 44파일 USB에는 `GD13MY/install.ini`가 있으며 루트 INI가 없다. 보유한 순정 복구기는 `/DiskB/install.ini`를 먼저 열었다. 가상 보드에서는 모델 디렉터리의 12파일을 루트에도 둔 사본으로 이 단계를 진행했다. 루트와 모델 경로의 INI·CRC 및 루트 배포 목록은 APP 단독 시험값으로 검증했다. 공식 APP 쌍은 원본 바이트를 유지했다. 복구 진입에는 기존 가상 입력을 사용했다. 물리 입력과 최소 루트 파일 목록은 미확인이다.
- INI는 `[bsp]`, `[app]`, `[acc]`, `[map]`, `[micom]`, `[bluetooth]`, `[option]`, `[string.0x0412]` 구획을 쓴다. 파일 백업 경로는 WinCE 볼륨을 포함하는 절대 경로다. 벤치 INI에서 APP만 선택하고 `format=0`, `partitioning=0`이어도 `/emergency`에서 설치기는 DiskA를 재생성했다. [외부 복구 시험과 INI 경로](GD13MY_ACCEL_RECOVERY_RESUME.md)
- 기존 DiskA MBR 항목은 유형 `0x0c`, 시작 2048, 길이 524288섹터였다. 비상 복구에서는 `0x06`, 시작 1, 길이 524287로 기록됐다. 복구된 내부 BPB는 FAT16 크기 0, FAT32 크기 512, 루트 클러스터 2, 섹터/클러스터 16과 `TFAT32` 표식을 가진다. 다른 MBR 항목은 그대로였다. [WinCE 파티션 유형](https://learn.microsoft.com/en-us/previous-versions/windows/embedded/ms891423(v=msdn.10))
- 순정 `install.exe`의 `0x135a8` 재생성 호출은 저장소, 파티션명, 64비트 섹터 수를 `CreatePartition`에 넘긴다. 유형은 이 호출의 인자가 아니다. 복구 BPB의 실제 데이터 클러스터는 `(524287 − 3072 − 2 × 512) ÷ 16`을 내림한 32,511개다. 일반 FAT 판정 기준으로는 FAT16 범위이고, 기록된 BPB 필드는 FAT32 형식이다. 이 불일치는 루트 쓰기 실패와 별도로 마운트에 영향을 줄 수 있다. [Microsoft FAT 형식 명세](https://www.scs.stanford.edu/~zyedidia/docs/_other/fat.pdf#page=14)
- `mCtrl_DoWriteSector`는 TFAT 루트 첫 클러스터의 포맷을 기록했다. 설치 플래그 생성 직후 다음 클러스터 첫 섹터의 10회 쓰기 요청에 `root dir Write error`가 이어졌고 `DoDiskWrite`는 내부 이미지 기준 LBA 4113에 `0x800003ec`를 반환했다. 정상 종료한 MMC 저널의 누락은 이 거부와 일치한다. 원시 이미지에서 그 섹터에는 이전 FAT 내용이 남고 바로 다음 섹터에는 새 Shared 엔트리가 있었다. 두 TFAT 사본은 일치했다.
- 순정 ROM에서 압축 해제한 `moviDisk.dll`의 `mCtrl_DoWriteSector` RVA `0x119f0–0x11a48`은 DiskA 쓰기 시작 섹터 `0x1002–0x1011`을 고정 검사하고 버퍼 첫 6바이트가 `TFAT  `일 때만 이 보호 구간의 쓰기를 진행한다. 불일치 분기는 `0x11b6c`를 거쳐 `0x800003ec`를 반환한다. 비상 복구 볼륨의 첫 루트 클러스터는 실제로 `0x1001–0x1010`이다. 포맷 배치와 보호 범위가 한 섹터 어긋나 다음 루트 클러스터의 첫 일반 쓰기가 보호 구간에 들어간다. 드라이버나 보호 분기를 변경 없이 원인을 특정했다. 정상 MBR 배치의 순정 APP 사본으로 PC 복원을 입증했다. 비상 설치기의 올바른 파티션 재생성은 여전히 필요하다.
- 원시 클러스터에서 공식 119개의 경로와 SHA-256을 검증했다. 그러나 원래 저널을 재생한 뒤 USB 없는 콜드 부팅은 `OpenPartition fail (err:2)`와 `Not Exec \\DiskA\\Application\\UComH_New.EXE(2)`를 기록했다. 도구의 순정 포맷 대역이나 Explorer만으로는 성공을 판정할 수 없다.
- 폐기용 VM 사본에서 복구 결과의 MBR 유형 한 바이트만 RAM으로 `0x0c`로 바꾼 대조 시험도 150초 안에 LCD 초기화나 메뉴에 도달하지 못했다. 유형 단독 수정으로는 부팅 복원을 입증할 수 없었다. MBR의 시작 위치와 BPB·루트 상태도 달라, 다음 WinCE 부팅에서 최초로 실패한 마운트 분기는 별도로 남아 있다.
- 기존 복구에서는 APP 경계 밖에서도 MBR과 옛 APP 시작 전 영역에 RAM 쓰기가 있었다. 지도와 설정 파티션에는 RAM 쓰기가 없었다. 비상 재생성이 파티션 보호나 별도 플래시를 언제 갱신하는지 실기에서 확인해야 한다.

## 복원 대조와 장애 반복

| 시험 | 관측 |
| --- | --- |
| 공식 APP로 PC 사본 복원 | `build/recovery/media/stock-diska.img`의 119개를 공식본과 일치시켰다. 정상 MBR 및 저장 보정이 있는 매체에 APP만 겹쳐서 USB 없이 부팅했다. 기존 가상 내비 시작 보조와 순정 GLES 대역에서 동의, `NAVIMENU`, `CreateShot(24)`, 800×480 순정 화면을 확인했다. |
| 로더 없음, 순정 외부 USB 실행 | `/emergency`에서 위 오류 후 설치 완료를 표시했다. USB 분리 후 DiskA·순정 로더를 열지 못했다. |
| 로더 손상, 순정 외부 USB 반복 | 같은 LBA와 코드를 재현했다. 400초에서 종료하여 `upgrade: completed`는 관측하지 않았다. 초기 파티션 기준 APP 상대 영역 323,219섹터가 RAM에서 바뀌었고 지도·설정은 0이었다. |
| 루트 `/install.a`가 있고 로더가 없는 중단 상태 | 두 번째 외부 복구에서 같은 쓰기 오류와 설치 완료를 기록했다. 최초 로더 누락 시험과 저널 LBA 326,759개가 모두 일치했다. 그중 326,758개는 전체 바이트가 같고 차이는 FAT 디렉터리 생성 시각 한 바이트였다. 이 저널과 같은 장애 사본을 사용해 USB 없이 다시 부팅해도 DiskA 및 순정 로더를 열지 못했다. |
| 순정 ARM 런처 대역 11종 | 설치 중단, 로더 없음·손상·종속성 없음, 폴더 부재, staged 이동 실패, 보호 복원 실패를 포함했다. 정상 로더 호출과 오류별 Explorer, 강제 입력·이동식 매체가 있는 경우의 임시 AVNRecovery 실행을 구분했다. 실제 정전 및 부트 영역 손상 뒤 독립 복원은 확인해야 한다. |

로컬 증거는 `build/accel-recovery-trial/`의 `recovery.serial.log`, `launcher-repeat.json`, `damaged-repeat.json`, `damaged-repeat/recovery.serial.log`, `interrupted-repeat.json`, `interrupted-repeat/{recovery.serial.log,coldboot.json}`, `restored/{boot,official-app-boot,type-only-boot}/`에 있다. 파일과 원시 저널의 감사에는 `tools/verify_gd13my_oem_recovery.py` 및 `tools/audit_gd13my_recovery_clusters.py`를 사용했다.

## 순정 파일 확인과 중단 조건

1. PC에서 공식 USB 트리 44개와 `GD13MY/APP.hdr`·`APP.spd.000`을 원본과 SHA-256 대조한다. 순정 APP 119개의 독립 PC 대조본은 `tools/build_gd13my_diska.py`로 새 이미지에 생성한다.
2. WinCE 대조는 정상 MBR과 저장 보정이 있는 **이미지 사본**의 DiskA에 이 APP 볼륨을 겹친다. USB를 분리하고 순정 앱과 메뉴를 확인한다. 이 방법의 복구 범위는 PC의 이미지 사본이다.
3. 독립 순정 복구에는 물리 진입 입력과 해당 기종용 공식 매체, 백업된 파티션 배치가 필요하다. UI 없이 진입한 뒤 재생성·쓰기 결과, 보호 복원, 콜드 부팅까지 관측한다. 출처·해시 불일치, 예상 밖 파티션 변경, 루트 쓰기 실패 및 DiskA 마운트 불능은 중단 기준이다. 루트 INI가 있는 로컬 시험 사본은 실제 매체로 쓰지 않는다.
