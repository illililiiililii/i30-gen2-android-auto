# GD13MY OEM 설치와 순정 복구 판정

후속 순정 WinCE 계측에서는 비상 복구 DiskA의 볼륨 등록이 성공하고 Application 아래의 순정 로더 조회가 실패했다. [마운트와 경로 탐색 판정](GD13MY_TFAT_LOADER_PATH.md)

**실기 설치 HOLD.** 현재 확인한 외부 USB 복구 결과는 USB를 빼고 콜드 부팅하면 DiskA와 순정 로더를 열지 못한다. 이 문서의 실험은 PC의 읽기 전용 원본과 폐기 가능한 RAM 저널에 한정한다.

## 1. TFAT 쓰기 거부

순정 `moviDisk.dll`의 `mCtrl_DoWriteSector`가 상대 LBA `0x1002–0x1011`에서 버퍼 맨 앞의 `TFAT  ` 6바이트를 검사한다. 기존 외부 복구가 재생성한 파티션은 LBA 1에서 시작하고 첫 TFAT 루트 클러스터가 `0x1001–0x1010`을 차지했다. 그 다음 클러스터의 디렉터리 쓰기가 보호 범위의 마지막 섹터인 `0x1011`에 걸렸다.

- 순정 ROM에서 꺼낸 ARM 명령을 실행했다. 일반 디렉터리 데이터는 4098, 4112, 4113에서 `0x800003ec`로 실패하고 4097, 4114에서는 이 검사를 통과했다. 포맷 표식 대조군은 같은 검사를 통과했다. 독립 ARM 시험에서는 디버그 출력 호출만 대역을 썼고 실제 복구에는 바이너리나 보호 로직을 수정하지 않았다.
- 같은 디렉터리 데이터에 대한 실제 에뮬레이터 MMC의 `CMD24`는 절대 LBA 135183에서 시작·완료 1건과 RAM 내용 일치를 기록했다. 기존 순정 복구의 직렬 로그는 동일 상대 섹터에서 10회 거부를 기록했다. RAM 저널 326,759개 섹터에는 그 양옆이 있고 해당 섹터가 빠져 있었다.
- 순정 `mspart.dll`의 `PD_OpenStore`는 `SkipSector1`을 조회한다. 단독 ARM에서 RVA `0x3164–0x317c`에 시작 후보 1을 넣으면 이 설정이 후보를 2로 옮긴다. 보유 ROM의 `boot.hv`, `default.hv`, `user.hv`에서는 이 값 이름을 찾지 못했다.
- 별도 가상 실행에서 해당 DWORD를 내부 `moviDisk`의 순정 조회 결과에만 공급했다. `mspart` 배치 분기에서 플래그 4를 확인했지만 OEM 재생성 결과는 시작 1, 유형 `0x06`, 루트 4097–4112였고 4113 거부는 다시 10회 발생했다. USB 설정과 드라이버 보호 로직은 그대로였다. 기본 설정의 장애 사본과 이 시험의 저널 326,759건은 주소와 바이트가 전부 일치했다. 같은 결과의 콜드 부팅 재시험은 기존 증거를 사용했다. 근거는 `profile-skip-sector1/{geometry-audit,comparison-audit}.json`에 있다.
- 비상 복구 MBR의 `0x06`과 BPB의 TFAT32 필드는 서로 다른 FAT 계열을 가리킨다. `0x06`만 `0x0c`로 바꾼 이전 폐기용 대조 사본도 정상 부팅하지 못했다. 포맷 직전 두 경우 모두 순정 드라이버의 미지원 IOCTL `0x71c54`와 포맷터의 `ulPartStartLBA=(0,0)`가 기록됐다. 두 표식의 인과관계, 최초 마운트 실패 분기와 해당 모델용 올바른 포맷 경로는 미확인이다. [복구 원시 섹터와 부팅 근거](GD13MY_RECOVERY_RECHECK.md) [WinCE MBR 파티션 엔트리](https://learn.microsoft.com/en-us/previous-versions/windows/embedded/ms891423%28v%3Dmsdn.10%29)

재현은 `tools/probe_gd13my_tfat_guard.py`에 `build/accel-recovery-trial/writes.bin`과 `build/accel-recovery-trial/recovery.serial.log`를 차례로 넘긴다. 이 결과는 `build/accel-recovery-trial/tfat-guard-arm-mmc.json`에 있다.

## 2. 순정 APP 복원과 콜드 부팅

공식 APP 119개가 비상 복구 결과의 원시 클러스터에서 모두 일치했다. 동일 복구 사본을 USB 없이 새 WinCE에서 다시 실행했을 때 `OpenPartition fail!!! (err:2)`와 `Not Exec \DiskA\Application\UComH_New.EXE(2)`가 재현됐다. 정상 파티션 배치에 공식 119개를 겹친 별도 PC 대조군에서는 USB 없이 순정 동의 입력, 메뉴 이벤트 및 800×480 순정 화면을 확인했다. 이번 외부 복구 실패 재실행 근거는 `recovery-cold-boot/` 아래에 저장했다. [콜드 부팅과 장애 반복](GD13MY_RECOVERY_RECHECK.md)

일반 설치의 콜드 부팅에서도 자동 시작 프로그램의 `OpenPartition` 오류 2는 기록될 수 있다. 일반 설치에서는 그 뒤 DiskA의 순정 로더가 실제로 실행되고 메뉴를 표시했다. 외부 복구 판정에는 로더 실행 여부와 화면 증거를 함께 사용했다.

## 3. 최신 통합 후보의 일반 OEM 설치

통합 후보 USB 44개의 SHA-256 및 매니페스트에 나열된 43개 CRC의 순정 ARM 비교는 통과했다. 같은 `candidate.img`의 OEM WinCE 전체 실행은 별도 폴더에서 단계별로 저장한다. 준비 완료 기준은 순정 파일 검증 완료, MICOM 인계와 순정 119개 및 `install.a` 확인이다. 적용 완료 기준은 새 WinCE에서 원래 설치기의 APP 적용과 마커 삭제, 저장 저널을 재생한 FAT 125개 전체 바이트 대조다. 마지막으로 USB 없는 콜드 부팅에서 순정 로더·메뉴 렌더링을 확인한다. 앞선 GDI 후보에서 이 흐름을 확인했다. [GDI 정상 설치 증거](GD13MY_FIRST_UNIT_GATE.md)

최신 통합 USB의 실행 증거와 재개 지점은 `build/oem-neon-bt-qualification/` 아래에 저장한다. 준비는 `prepare/`의 `report.json`, `writes.bin`, `oem.serial.log`, `host-watch.jsonl`로 판정한다. 게스트 직렬 파일은 4 MiB 상한이 있으므로 완료 표식이 잘리면 순정 ARM 체크포인트와 RAM 저널을 확인한다.

최신 후보의 준비 단계는 순정 UI 입력 일곱 개를 게스트 틱으로 재생했다. 모델·MICOM 버전·전체 파일 검증, 첫 인계의 성공 반환과 두 번째 인계 호출을 확인했다. 준비 저널의 38,721건 MMC 쓰기는 모두 끝났고, DiskA 4섹터와 DiskA3 10,340섹터가 바뀌었다. 지도와 파티션 밖 변경은 0섹터다. 저널을 재생한 DiskA의 파일은 공식 119개와 `install.a` 한 개였다. 순정 리셋 인계 뒤 가상 CPU가 대기하면서 틱이 멈춘 경우에는 이미 검증된 체크포인트에서 정상 종료하여 저널을 저장한다.

준비 기록을 재생한 새 32 MHz WinCE에서 순정 UComH가 USB 설치기를 복사하고 Temp에서 실행했다. 설치기는 일반 APP 포맷 생략 분기를 거쳤고, 파일 적용 완료 처리와 `install.a` 제거 성공을 기록했다. 11,835건 MMC 쓰기가 모두 끝났다. 변경된 고유 섹터는 DiskA 331,015개이며 지도·설정 및 파티션 밖은 0개였다. 적용 저널을 재생한 DiskA는 후보 APP 125개와 전부 일치했다. `apply/oem.checkpoints.jsonl`, `apply/audit.json`에 결과를 남겼다.

적용 결과의 FAT 사본 두 개는 엔트리 2,048개가 달랐다. 이전 GDI 적용 결과에서도 동일 엔트리가 달랐다. 두 사본을 각각 읽어 후보 파일 125개 전체 바이트 일치를 확인했고 파일 체인이 사용한 불일치 엔트리는 0개였다. `apply/fat-copies-audit.json`에 두 읽기 결과를 저장했다. 실기에서는 MMC 쓰기 완료, FAT 사본 동기화 및 다음 부팅의 마운트를 별도로 확인해야 한다.

같은 적용 사본을 USB 없이 새 4.5 MHz 가상 WinCE에서 기동했다. 기존 내비게이션 시작 보조와 순정 GLES 대역을 사용했다. 순정 동의·지도 화면과 메뉴 키 이벤트를 확인했고, 별도 실행에서 메뉴 제목과 시스템 정보 영역의 픽셀까지 대조했다. 마지막 800×480 화면에는 순정 메뉴와 Android Auto 버튼이 있다. `cold-boot-menu/report.json`과 `cold-boot-menu/oem.png`에 증거를 보관한다.

## 4. 실기 진단 확인

기존 바이너리는 `\DiskA3\i30-aa-diagnostics.opt` 파일을 둔 뒤 AA를 재연결하면 `\DiskA3\i30-aa-diagnostics.log`를 기록한다. 마커를 제거하고 재연결하면 진단이 꺼진다. 128 KiB에서 로그를 다시 시작한다. 로그는 FPS 환산에 필요한 표시 수와 경과 시간, 디코딩 호출·시간, 표시 실패와 억제, WinCE CPU·메모리, USB 상태, 오디오 정책 및 실험 DSP 폴백 정보를 담는다. [기록별 의미](GD13MY_NEON_BT_FINAL.md#진단-모드)

PC에 복사한 로그를 `python tools/summarize_gd13my_field_log.py <로그>`로 집계한다. 기존 1시간 시험 로그에서 온전한 표본 474개, 실제 표시 1,856개, 표시 실패 0개를 다시 확인했다. 표시 FPS에는 대기와 복귀 시간이 포함되며, 표시 실패 수에는 디코딩 전 입력 유실이 포함되지 않는다. 블루투스 이벤트는 정책과 포커스이며 실제 A2DP·HFP 연결과 소리를 확인하려면 실폰이 필요하다. 최종 바이너리에는 실험 DSP가 포함되지 않아 DSP 실패 기록은 실험 바이너리에서 확인한다. 로그 집계 결과는 `build/oem-neon-bt-qualification/field-log-summary.json`에 있다.

## 5. 비정상 중단과 반복

최신 후보의 같은 준비 사본에서 일반 설치를 반복하고 APP 쓰기 초기에 가상 실행을 중단했다. `install.a`가 남고 APP 파일 120개 가운데 최신 후보와 같은 파일은 114개였다. 완료나 마커 삭제 명령은 관측되지 않았다. DiskA 8,235섹터가 바뀌었으며 지도·설정 및 파티션 밖은 0개였다. `interrupted/audit.json`에 부분 설치 증거를 저장했다.

순정 로더 누락 및 손상, 루트 `install.a`가 남은 시험에서 외부 복구를 반복했다. 4113 거부가 재현됐고 완료 메시지가 남은 결과도 USB 없는 콜드 부팅에서 실패했다. 시험에서 바뀐 범위는 MBR과 APP 및 기존 APP 시작 전 영역이었다. 지도·설정은 바뀌지 않았다. 실제 정전, MMC 내부 쓰기 완료, 물리 데이터 보호 복원은 여전히 확인 대상이다. 앞서 통과한 1시간 가상폰 시험은 재사용했다. [중단 사본과 재복구 결과](GD13MY_RECOVERY_RECHECK.md) [장시간 시험 증거](GD13MY_NEON_BT_FINAL.md#장시간-시험)

WinCE는 한 번에 하나씩 실행하고 콘솔과 직렬 로그를 파일에 저장했다. 호스트 표본 135개에서 전체 CPU는 최대 33.5%, 가용 RAM은 최소 6,551 MiB였다. 시험 프로세스 private bytes 최대는 659 MiB였고 심한 자원 압박 표본은 0개다. 시험과 감시는 종료했다. 전체 회귀 183건 중 180건이 통과했고 3건을 건너뛰었다. 요약은 `host-summary.json`과 `regression-release.log`에 있다.

## 6. USB 구성과 사용자 절차

| 용도 | PC의 로컬 파일 | 상태 |
| --- | --- | --- |
| 통합 APP 설치 후보 | `build/gd13my-neon-bt-integrated/USB/`, `candidate.img`, `usb-files.json` | APP 125개, USB 44개. 후보와 개인키는 로컬에 보관한다. |
| 공식 순정 업데이트 매체 | `build/oem-first-gdi/stock-recovery/USB/`, `usb-files.json` | 공식 배포 44개. 순정 UI에서 쓰는 공식 업데이트 원본이며 모델 설정에 따라 APP 외 구성요소도 포함한다. |
| 순정 APP 파일 대조·PC 복원 | `D:/i30_2013/GD13MY/APP.hdr`, `APP.spd.000`과 `build/recovery/media/stock-diska.img` | 공식 119개와 정상 배치 PC 대조군. |
| 외부 복구 시험 매체 | `build/accel-recovery-trial/rescue.img` | 가상 보드 전용. 루트 모델 설정을 추가했으며 콜드 부팅에 실패했다. |

두 정상 배포 트리는 루트 4개(`AVNRecovery.exe`, `i30_2013.ver`, `install.exe`, `install.md5`), `COMMON` 지도 4개, `GD`, `GD13MY`, `GD14MY` 각 12개다. 두 배포 트리의 차이는 `i30_2013.ver` 및 `GD13MY`의 `APP.hdr`, `APP.spd.000`, `install.ini`, `install.crc` 다섯 파일이다. 정확한 경로·크기·SHA-256은 각 `usb-files.json`을 사용한다. 공식 매체의 `install.ini`는 각 모델 하위 폴더에 있다. `rescue.img`의 루트 INI 구성은 외부 복구 시험에 한해 사용했다.

두 USB 폴더의 파일 개수, 파일별 크기와 SHA-256을 다시 대조했다. 양쪽 모두 44개가 일치했다. 집계는 `build/oem-neon-bt-qualification/usb-folders-sha256.json`에 있다.

1. PC에서 후보와 공식 배포 트리를 별도 디렉터리에 두고 각각의 목록, 파일 크기와 SHA-256을 대조한다. 차량 모델과 공식 버전이 일치하는지 확인한다. 파일 누락, 해시 불일치, 인증·검증 오류가 나오면 준비를 중단한다.
2. 실기 설치를 보류한다. 설치 승인 전에는 해당 모델의 공식 비상 매체와 물리 진입 조건을 확인하고, 순정 UI를 쓸 수 없는 상태에서 공식 119개를 복원한 뒤 USB 제거, 완전 전원 재인가, DiskA 마운트와 순정 UI까지 확인해야 한다.
3. 위 조건이 충족된 이후에만 별도의 실기 승인과 함께 정상 OEM 업데이트 순서를 사용한다. 순정 UI와 동일 모델 확인, 미디어 검증, 정상 리셋, 설치 완료, USB 제거 후 콜드 부팅을 체크한다. 모델·버전·검증 실패와 예기치 않은 파티션 변경은 진행을 멈출 조건이다. 쓰기가 시작된 뒤에는 오류 확인을 위해 임의로 전원을 차단하지 않는다.
4. 부팅 실패 시 외부 USB 복구 시험 사본을 실제 장치에 사용하지 않는다. 확인된 해당 모델용 공식 절차가 확보되기 전에는 실기에서 복구 시험을 시작하지 않는다. PC 사본은 공식 APP와 기존 정상 MBR 배치를 겹친 뒤 USB 없는 콜드 부팅으로 재검증한다.
5. 승인 후 실기에서는 순정 카메라·물리 버튼·음량·BT A2DP/HFP·AA USB 오디오와 실제 앱의 신뢰 등록을 확인한다. NEON, DirectDraw 및 실험 DSP는 기존 선택 조건에 따라 따로 계측한다.

PC에서 USB 폴더를 확인할 때는 `$kit`을 표의 해당 상위 폴더로 지정하고 다음 명령을 실행한다.

```powershell
$records = Get-Content (Join-Path $kit 'usb-files.json') -Raw | ConvertFrom-Json
$tree = Join-Path $kit 'USB'
$present = @(Get-ChildItem -LiteralPath $tree -Recurse -File -Force)
if ($records.Count -ne 44 -or $present.Count -ne 44) { throw 'USB 파일 수를 확인하세요.' }
foreach ($record in $records) {
    $path = Join-Path $tree $record.path
    $file = Get-Item -LiteralPath $path -ErrorAction Stop
    if ($file.Length -ne $record.size -or (Get-FileHash -LiteralPath $path).Hash -ine $record.sha256) {
        throw "크기 또는 SHA-256 불일치 $($record.path)"
    }
}
```
