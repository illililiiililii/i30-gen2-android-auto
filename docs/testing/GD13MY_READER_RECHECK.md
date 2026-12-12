# .061 복구 실행 경로와 WinCE 검사기 재검증

기준 커밋은 `63987c7`이다. **자동 복구와 실기 설치는 HOLD**다. 아래 진단은 별도 실험이며 OEM 파일, 실제 부팅 체인, 설치·복구 패키지는 변경하지 않았다. [이전 네이티브 검사](GD13MY_CE_RECOVERY_READER.md)의 57개 패키지와 이전 PC 부팅 시험에 쓰인 56개 이미지의 차이를 유지한다.

## ARM 코드와 ROM 검증

[독립 경로 시험](../../tests/ce_recovery_paths.py)은 고정 .061 ROM과 외부 AVNRecovery.exe의 해시를 확인한다. CE BIN의 체크섬과 TOC를 읽어 O32별 주소를 E32 기준 주소와 대조하고 압축된 데이터 섹션은 해제한다. AVNRecovery.exe의 ARM 주소 0x1137C 이상 0x11524 미만 코드와 진입 RVA 0x18B4가 외부 PE와 일치했다. ROM IAT 33곳의 값이 외부 PE에서 같은 위치에 지정한 COREDLL 서수의 실제 ROM 실행 주소와 각각 일치했다. 외부 파일 전체와 ROM 섹션 전체가 동일하다는 주장은 하지 않는다.

- **P0. 복사 실패만으로 실행 중단을 보장하지 못한다.** Capstone으로 읽은 순정 AVNRecovery의 0x1140C와 0x11434에서 DiskB, DiskA 순서로 설치기를 복사한다. 두 번 모두 실패한 분기도 0x11450에서 0x1145C로 합류해 0x114B8에서 `\temp\install.exe /emergency`를 요청한다. 이 실행마저 실패하면 0x114DC에서 Explorer를 요청한다. 기존 [ARM 대역](../../tools/verify_gd13my_oem_recovery.py)의 복사 성공과 실행 가능 조건을 분리했다. 기존 Temp 파일이 실행 가능하다고 가정한 대역에서는 Explorer를 요청하지 않았다. 실기에서 같은 세션의 임시 파일이 실제로 남는지, 전원 재인가 후 보존되는지는 미확인이다. 자동 재시도 전에 대상 파일의 신뢰와 수명을 별도로 입증해야 한다.
- **실기 강제 복구 입력 미확인.** 순정 AutoStartUp.exe의 ARM 함수 0x11894부터 반환까지와 호출자의 0x11D10 비교, 0x11D14 분기를 Unicorn에서 실행했다. GIO1:에 대한 4바이트 논리 입력 2와 명령 0x220C0C를 확인했다. 조회 성공과 반환값 1일 때만 0x11D18로 갔다. 0, 2, 0xFFFFFFFF, 열기 실패, 조회 실패에서는 0x11E0C로 갔다. gpio.dll의 GIO_IOControl 주소 0xC07D1B8C와 명령 분기, 0xC07D1CD4에서 0xC07D16F4로의 호출도 대조했다. 논리 입력 번호를 PCB 핀이나 사용자 버튼으로 해석할 근거는 없다.
- **독립 실행 한계.** default.hv의 0x30E36과 0x30EAA에서 Launch25 AVNSysInit과 Launch100 AutoStartUp을 확인했다. AVNSysInit은 DiskA3 보정 파일을 참조한다. AutoStartUp의 강제 분기는 APP 시동 전에 입력을 한 번 판단한다. UI 초기화 완료나 응답성을 기다리는 정책을 이 분기에서 찾지 못했다. loader가 시작된 뒤 UI가 멎는 경우에 Explorer가 자동으로 뜬다고 볼 수 없다. ROM 안에 AVNRecovery가 있어도 AutoStartUp의 두 복사 실패 분기에서 선택되는 주소 0x11794는 Explorer 문자열이다. ROM 문자열 존재만으로 실행을 판정하지 않는다.
- **DiskA 밖 식별 자료 부족.** .061 ROM의 모듈과 파일을 풀어 ASCII 및 UTF-16LE에서 `GD13MY`, `SOP.00.061`, `Model.bin`을 검색했으나 본체와 펌웨어를 증명할 고정 표식을 찾지 못했다. MICOM 응답·서비스 입력의 실제 호환성도 따로 확인해야 한다. DiskA가 없을 때 USB에 적힌 모델만으로 본체를 승인하지 않는다.

## 네이티브 검사기 변경

[CE 검사기](../../src/ce/experiments/ce_recovery_reader.c)는 기존 첫 줄만 맞으면 다른 버전 정보도 통과할 수 있었다. 이제 `\DiskA\Model.bin` 전체 59 B와 SHA-256 `bc9b5d912e75de613598723b21d1a71f29ae2108c12b44a7c1119ace2d22022b`를 요구한다. 첫 줄을 유지하고 마지막 바이트만 바꿔도 거부했다. 이는 고정 시험 자료의 일치 여부만 확인한다.

또한 CE 셸에서 USB 열거 전에 실행되면 즉시 실패하는 문제를 수정했다. 최초 DiskB 모델 파일 열기만 500 ms 간격 최대 360회 시도한다. 검사 중 읽기 실패는 재시도하지 않는다. 57개 파일 핸들을 검사 중 공유 읽기 전용으로 유지하고 APP 두 번째 읽기까지 검증한다. 검사기의 종료 후 OEM 설치기가 경로를 다시 열 때는 매체나 데이터가 달라질 수 있다. OEM 서명 검사는 기존 설치기에서 그대로 수행하며 이 진단의 일치 결과로 대체할 수 없다.

ARM PE 35,840 B의 SHA-256은 `436fab4c263b1c2c295ab25e8c2ab1d10c35fdb9339c00d02a81b4c3a44f9e06`이다. [ARM 대역](../../tests/ce_recovery_reader_arm.py)에서 USB 미연결, 본체 모델 부재·불일치·끝 바이트 손상, 필수 파일 누락, 헤더 손상, 읽기 실패, 페이로드 손상, APP 검사 직후 읽기 실패를 모두 거부했다. 최대 동시 힙 요청량은 149,696 B였고 마지막 조건에서 할당·해제 각 176회, 닫기 59회였다. x64 빌드는 57개 2,678,807,408 B와 장애 6건을 통과했다.

## CE 게스트 파일시스템 시험

[시험 하네스](../../tools/verify_ce_recovery_reader.py)는 기존 APP 실행 탐침과 같은 방법으로 C:의 257 MiB 폐기용 DiskA 복사본에서만 UComH 실행 파일 위치에 검사기를 둔다. 원본 ROM과 미디어는 읽기 전용이다. 57개 파일은 PC 쓰기·삭제 공유를 거부한 뒤 FAT32 32 KiB 단일 파티션의 RAM 메타데이터와 읽기 전용 매핑으로 제공한다. 실제 USB가 아니다. TFAT16.EXE는 해시 검사만 하며 GPIO 강제 진입, 설치기 실행, 포맷 프로필 변경을 하지 않는다. 내부 MMC 쓰기 명령은 RAM 오버레이에 허용해 요청과 완료를 모두 계측한다.

- 첫 부팅 `smoke1`에서는 보정 파일을 찾지 못해 Touch_Calib가 실행됐다. 검사 시작 후 175초 제한까지 DiskA3에서 CMD24 쓰기 5건이 있었다. LBA 7999505, 7999507, 7999505, 7997470, 7998487 순서였다. 보정 파일과 관련됐을 가능성이 있지만 명령 발행 스레드를 확인하지 못했다. 이 시험을 무기록 성공으로 처리하지 않는다.
- 저장된 보정이 있는 `full1`은 가상 주소 중복 때문에 속도가 급감해 중단했다. WinCE 프로세스들이 0x10000 기반 주소를 공유한다. 기존 Touch_Calib 진입 계측 주소 0x11968이 이 검사기의 바이트별 CRC 루프와 같다. 보정 앱이 실행되지 않으면 Python 계측기가 매번 실제 물리 주소를 조회한다. AutoStartUp 0x12160도 MD5 코드와 겹친다.
- `full2`는 앞서 검증한 fresh-prepare 저널 중 DiskA3 10,525섹터만 초기 상태로 사용한다. 세 EXE 진입점의 디버그 콜백만 등록하지 않고 기존 지연 USB 연결 방식을 쓴다. MMC와 USB, 커널·COREDLL 계측을 유지했다. 0x11968과 0x12160에서 게스트 명령어는 수정하지 않았다. 이 방법으로 보정된 상태와 보정 파일이 전혀 없는 첫 부팅을 구분한다.

### full2 완료 결과

저장된 보정이 있는 .061 CE 게스트에서 57개 파일 전체와 공식 APP 119개의 122개 압축 스트림을 확인했다. 게스트 시작부터 호스트 경과 시간은 15.61초에 USB 대기, 21.22초에 검사 시작, 208.96초에 APP 확인, 2,864.72초에 전체 일치였다. 검사 구간은 2,843.50초다. 이 시간은 실기 성능 측정에 사용할 수 없다.

- MMC CMD24·25·28·29·38 요청 0건, 쓰기 결과와 RAM 기록 섹터 모두 0건이다. 가상 USB SCSI READ(10) 42,097건이었으며 쓰기 명령은 없었다. FAT 메타데이터와 재읽기를 포함한 USB 공급량은 2,702,809,088 B다. 입력 패키지 순수 파일 크기와 구분한다.
- `full2/reader.serial.log`의 64, 116, 5914, 330089번 줄에서 네 단계가 확인됐다. 최종 줄은 `GD13MY reader 57 matched HOLD`다. UART 누락 0 B이며 직렬 로그 SHA-256은 `486b10ccaae29c4f3bc75ebcb035fe6b461ea113a04963b17f841fb4168c35d3`다.
- `full2/report.json` SHA-256은 `bc3acf818b347c95fdfe8088d77bd2a3a187ce4a3dccb361413c1df240f5bbf5`다. 실행 후 별도 판정 함수 `verified`로 순서와 완료, 해시, 전체 무기록을 확인했다. 보고서 사본에서 쓰기 발생, 시간 초과 또는 이벤트 누락을 각각 주입하면 모두 거부됐다.
- 성공 범위는 저장된 보정과 시험용 로더가 있는 폐기 이미지에 한정된다. 보정이 없는 최초 부팅, APP이 없는 독립 실행, 실제 본체 식별, 검사 종료 후 매체 고정, 순정 설치기보다 앞선 실행을 보장하지 않는다. 따라서 자동 복구는 활성화하지 않았다.

## 재현과 기록

로컬 결과 경로는 `C:/Users/Admin/astra27/reader` 아래 `paths.json`, `arm3/abi.json`, `arm3/negative-archive.json`, `host3/results.txt`, `smoke1/report.json`, `full1-progress.log`, `full2-progress.log`, `full2/reader.serial.log`다. ARM과 x64 빌드는 [기존 빌드 절차](GD13MY_CE_RECOVERY_READER.md#재현)에서 새 출력 디렉터리를 사용한다. 아래 명령의 `--boot`는 다른 CE 인스턴스를 정상 종료한 후에만 사용한다. 생략하면 가상 FAT32 구성과 사전 읽기만 실행한다.

```powershell
. ../Ops/Enter-GD13MY.ps1
$base = 'D:/gd13my-h264-neon'
$env:GD13MY_CLOCK_DLL = "$base/build/gd13my-block-clock.dll"
$i = (Get-Content ../Reports/renew-27-media-index.json | ConvertFrom-Json).independent_recovery
$root = 'C:/Users/Admin/astra27/reader'
& $env:GD13MY_PYTHON tests/ce_recovery_paths.py "$base/firmware/extracted/GD13MY/BSP/0002dfc7_kernel" D:/i30_2013/AVNRecovery.exe
& $env:GD13MY_PYTHON tests/ce_recovery_reader_arm.py "$root/arm3/ce-reader.exe" ../Tools/phase1-rom.json $i.tree --archive
& $env:GD13MY_PYTHON tools/verify_ce_recovery_reader.py --base $base --bundle (Split-Path $i.manifest) --reader "$root/arm3/ce-reader.exe" --output "$root/repeat" --settings ../Workspace/work/renew-27-oem-native/fresh-prepare/writes.bin --seconds 14400 --boot
```
