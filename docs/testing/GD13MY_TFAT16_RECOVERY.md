# GD13MY .061 TFAT16 비상 복구와 메뉴 장애 격리

기준 커밋은 `3004461`이다. 이전 비상 복구가 `Application`을 잃은 내장 이미지로 시작해서 외부 USB의 순정 복구, 공식 APP 119개, USB를 제거한 별도 WinCE 콜드 부팅의 순정 메뉴까지 확인했다. 이 시험에서는 순정 설치기가 저장소를 재생성하기 전에 PC 벤치가 WinCE의 실제 레지스트리 API로 FAT 유형을 설정했다. 같은 설정을 순정 UI 없이 공급할 GD13MY 실기 서비스 진입점은 확인하지 못했다. 실기 설치 판정은 **HOLD**다.

## 독립 기술 검토와 원인

`install.exe`의 비상 APP 분기 `0x143e8`은 `0x133e8` 저장소 재생성을 호출한다. `moviDISK` 분기에서는 기존 파티션을 마운트 해제하고 삭제한 뒤 `0x135a8`의 `CreatePartition`으로 현재 파티션에서 읽은 길이를 다시 요청한다. 이 경로는 다른 저장소용 `FormatVolumeEx` 분기를 건너뛴다. 생성 뒤 순정 저장소 관리자가 `exfat.dll!FSD_FormatVolume`을 호출하고, `0xc02c373c`의 프로필 조회가 `FormatFatVersion`을 포맷터에 전달한다. 첫 복구의 524,288 → 524,287섹터에 이어 실패 사본을 재생성한 이번에는 524,287 → 524,286섹터를 관측했다. 재시도할 때마다 용량이 같다고 가정하면 재생성된 볼륨을 추적하는 조건부터 어긋날 수 있다.

FAT32에서 `FormatClusterSize=16384`는 최종 선택을 바꾸지 않았다. 순정 ARM의 `k.fatutil.dll` 호출 `0xc02f301c`에서 용량과 섹터 크기로 클러스터를 다시 선택했고, 이 볼륨에서는 16섹터에 머물렀다. 32섹터 수동 입력을 받아들인 앞선 계산 시험은 이 선택보다 뒤에서 시작했다. `SkipSector1` 공급과 MBR 유형만 교체한 대조도 이전 WinCE 시험에서 같은 원인으로 실패했다. [순정 포맷터 산술과 기존 대조](GD13MY_OEM_RECOVERY_QUALIFICATION.md) · [저장소 가드 및 MMC 대조](GD13MY_OEM_RELEASE_CHECK.md)

FAT32 비상 사본의 DiskA 등록과 MMC의 같은 절대 LBA 쓰기는 별도 대조에서 성공했다. 순정 `moviDisk.dll`의 ARM 분기는 장치 상대 LBA 4098–4113을 검사하고, 4113의 일반 디렉터리 쓰기를 거부했다. 거부 버퍼에 `Application` 엔트리가 있었으므로 관측한 실패 지점은 순정 소프트웨어의 레이아웃 충돌이다. 이 PC의 MBR은 합성 이미지에서 시작했고 MMC 쓰기는 메모리 저널로 모델링한다. 실기 eMMC의 초기 파티션·드라이버 보고값과 전원 차단 시 쓰기 내구성은 별도 증거가 필요하다. [DiskA 등록과 순정 로더 조회](GD13MY_TFAT_LOADER_PATH.md)

## FAT16 경로와 시험 결과

`HKLM\System\StorageManager\Profiles\moviDisk\FATFS`를 실제 `RegOpenKeyExW`로 열고 `RegSetValueExW`로 `FormatFatVersion` DWORD 16을 설정했다. `RegCloseKey`까지 성공했고, 순정 `FSD_FormatVolume`의 실제 조회가 1을 반환하면서 값 16을 받았다. 원시 문자열 스캔의 `moviDisk0`는 다음 필드의 `0x30`을 포함했다. 그 이름을 사용한 실제 `RegOpenKeyExW`는 오류 2를 반환했다. WinCE 시험에서 레지스트리 설정 후 순정 설치기, 포맷터, 드라이버와 검증 경로가 처리했다.

| 항목 | 기존 FAT32 실패 사본 | WinCE 레지스트리로 설정한 TFAT16 |
| --- | --- | --- |
| DiskA 시작과 볼륨 길이 | 1, 524,287섹터 | 1, 524,286섹터 |
| MBR 유형 | `0x06` | `0x06` |
| 클러스터 크기 | 8 KiB | 8 KiB |
| 루트 | 다음 클러스터의 첫 쓰기 4113에서 거부 | 고정 루트 LBA 289–320 |
| 공식 APP | `Application` 누락, 하위 클러스터에서 119개 원시 대조 | 루트에서 공식 119개 전부 바이트 일치, 추가 파일 0개 |
| 콜드 부팅 | DiskA 등록 뒤 로더 경로 탐색 실패 | USB 없음, `UComH_New.EXE` 실행, 순정 메뉴 픽셀 일치 |

FAT16은 고정 루트를 사용한다. 이 볼륨은 예약 32섹터와 각각 128섹터인 FAT 두 개 뒤에 루트 32섹터를 기록했다. 8 KiB 클러스터, TFAT 표식, 보호 코드를 사용한 상태로 디렉터리 쓰기 거부가 발생하지 않았다. 순정 설치기가 완료하고 `install.a`를 지웠다. 저널은 MBR 및 원래 DiskA의 322,930섹터이고 지도·설정 파티션 변경은 0섹터였다. 두 FAT 사본은 바이트가 같았고 두 사본에서 접근 가능한 APP 경로와 내용을 모두 확인했다. 새 WinCE는 같은 저널과 입력 이미지를 사용했다. 가상 복구 신호, MICOM 응답, 순정 내비 시작·GLES 보조는 기존 PC 벤치 조건이었다.

PC 콜드 부팅에는 지원되는 `--recovery-journal` 인자를 추가했다. 이 인자는 MBR의 첫 파티션 엔트리와 원래 DiskA의 기록만 받아들이며 USB 없는 새 부팅에서 순정 로더와 메뉴를 확인해야 성공한다. 레지스트리를 공급하는 벤치는 순정 설치기 해시를 확인하고 PC에서만 실행한다. 승인된 서비스 도구로 같은 키를 수정할 수 있다면 정상 UI와 DiskA의 파일 경로에 의존하지 않는 서비스 후보가 된다. 순정 부트로더의 USB 다운로드, 장치 모드 RAPI 쓰기 권한과 복구 전 레지스트리 설정 수단은 실기 근거가 없다. 일반 APP 복원과 오프라인 청소는 정상적으로 접근 가능한 볼륨을 복원하는 별도 경로다.

## 개조 APP의 장애 격리

직전 시험 후보에서 바뀐 파일은 `GDdNavi.exe` 한 개다. 순정 화면의 페인트와 타이머 이벤트는 부팅 또는 USB 자동 시작 파일이 있을 때만 아직 로드되지 않은 `i30nav.dll`을 불러온다. 안전 모드가 켜져 있으면 자동 로드하지 않는다. 자동 활성화 중 로드가 실패하면 1초에 한 번만 재시도하고 순정 메시지 처리로 돌아간다. Android Auto 버튼으로 수동 실행하는 경로는 계속 동작한다. 기존 CoreDLL의 파일 속성과 타이머 import를 사용했다.

PE import 비교에서 순정 `GDdNavi.exe`, `uComH_New.exe`와 미디어 실행 파일은 Android Auto DLL을 정적으로 import하지 않았다. `GDdmedia.exe`는 개조 대상인 `LibSystem.dll`과 `LibVideo.dll`을 정적으로 import하고, `LibSystem.dll`도 `LibVideo.dll`을 import한다. 이 두 파일의 손상은 미디어 쪽 순정 경로에 직접 영향을 줄 수 있다. `GDdNavi.exe`와 GCF가 손상된 경우에는 순정 내비 자체가 영향을 받을 수 있다. 명시적으로 투사를 켠 뒤 `i30nav.dll` 내부에서 발생하는 임의 예외는 여전히 내비와 같은 프로세스에 있다. USB 작업과 표시·오디오 우선권은 기존 인터페이스를 유지한다.

일반 순정 복귀에서 OEM `[del]`과 공식 119개를 사용한 PC 시험은 정확히 6개 추가 파일 제거와 순정 메뉴를 입증했다. 삭제는 설치기 내부에서 APP 교체보다 먼저 실행되므로 중간에 중단되면 일관성이 깨질 수 있다. 순정 APP 119개가 대조된 정상 볼륨에는 `clean_gd13my_rollback_image.py`로 새 PC 사본을 만들고 두 FAT와 결과를 다시 감사할 수 있다. [OEM 삭제와 오프라인 청소 검증](GD13MY_OEM_RECOVERY_QUALIFICATION.md#일반-순정-app-복귀-뒤-잔존-파일)

## 최신 PC 후보와 회귀

새 APP 125개와 USB 44개를 대조했다. 순정 ARM의 APP 헤더·페이로드·매니페스트 및 INI CRC 비교와 손상 대조를 통과했다. 직전 검증 단계에서 저장한 `install.a` 및 DiskA3 인계를 재사용하고, 이번 후보의 USB 변경분을 순정 WinCE에서 직접 적용했다. 포맷을 생략한 적용에서 DiskA 331,177섹터만 바뀌었다. FAT32 사본 두 곳의 2,048개 엔트리 차이가 직전 후보와 같은 위치에 있었고, 각각으로 읽은 파일 125개가 전부 일치했다. 마커가 삭제됐고 USB 없는 별도 부팅에서 순정 메뉴를 확인했다. 이번 후보에 대해 준비 화면부터 MICOM 인계까지 새로 실행하지 않았다.

Python 회귀는 205건 중 202건 통과, 3건 생략이다. 새 내비 PE의 ARM 시험 7건은 기본값, 자동 시작 파일 대신 디렉터리, 안전 모드, 로드 실패의 재시도 주기, export 누락, 이미 로드된 모듈 및 수동 버튼을 포함한다. 최신 후보의 VID1과 h264bsd 폴백 ARM 시험 19건과 비지원 입력 4건, DirectDraw 생명주기 9건, 점유·선점 및 NEON 콜백 대조가 통과했다. 이전 VID1 바이너리는 현재 짧은 입력 회귀 시험에서 실패했다. 최신 후보에 포함된 DLL로 같은 시험을 실행해 통과를 확인했다.

자동 시작 파일 두 개를 켜고 `i30nav.dll`을 잘못된 PE로 바꾸고 `i30usb.dll`을 뺀 폐기용 사본도 USB 없는 순정 메뉴를 표시했다. 그 실행에서 DLL 로더 반환 계측 파일이 생성되지 않아 실제 `LoadLibraryW` 반환에 대해서는 ARM 대역 시험을 근거로 삼았다. 폐기용 사본은 시험 뒤 제거했다.

정상 `i30nav.dll`과 누락된 `i30usb.dll`을 둔 별도 WinCE 시험에서는 수동 버튼을 누른 뒤에도 순정 화면이 유지됐고 USB 리스너가 시작되지 않았다. DLL 누락 로그가 두 번 있었으나 자동 재시도 중지 로그가 관측 시간 안에 나오지 않아 기존 벤치의 전체 합격 조건은 충족하지 못했다. [로컬 증거 위치](#재현과-남은-실기-확인)

정상 모듈을 사용한 첫 수동 투사 시험은 순정 메뉴 버튼, 투사 창, USB 버전 협상까지 도달한 뒤 유효하지 않은 가상 RTC로 TLS를 중단했다. 정확한 호스트 UTC를 가상 FILETIME에 제공한 재시험은 64 MHz 가상폰 상호 TLS, 영상 ACK 14개, 후방카메라 선점과 투사 복귀, 카메라 화면의 터치 차단, 최종 표시 자원 반환을 통과했다. 종료 뒤 순정 메뉴를 다시 여는 동작은 이 회차에서 입력하지 않았다. 실행은 `native-manual-host-utc/virtual-phone.json`에 있다.

순정 복구 사본, 직전 개조 후보, 새 후보의 가상 콜드 부팅에서 `GDDMedia.exe` 활성 컨텍스트의 동일 `ddi.dll+0x4e04` 예외와 `btHAbigP.exe`의 동일 CoreDLL 예외가 각각 기록됐다. 내비 메뉴는 세 실행에서 열렸다. 이 결과는 해당 예외가 새 내비 훅 이전에도 재현된다는 근거이고, 실기 순정 AV와 블루투스의 정상 동작 여부는 별도 판정 대상이다.

## 재현과 남은 실기 확인

`build/gd13my-final-recovery/`의 `fat16-stock-profile/oem.registry.jsonl`, `oem.checkpoints.jsonl`, `report.json`, `filesystem-audit.json` 및 `cold-stock-profile/report.json`과 `oem.png`를 보관했다. 앞선 FAT 유형 조회 대역 시험과 실제 API 시험은 저널 SHA-256이 `a506ddd2915eff761a5b45af845411c2091cc3c2fd8f20156266ec9d9d9cacbe`로 같았다. 중복된 대역용 저널을 제거하고 실제 API 시험 저널을 보관했다. 에뮬레이터는 한 번에 하나를 실행했고 관측한 D: 최저 여유는 8.67 GiB였다.

```powershell
$case = 'build/gd13my-final-recovery/replay'
$failed = 'build/accel-recovery-trial/restored/merged.img'
$usb = 'build/accel-recovery-trial/rescue.img'
$stock = 'D:/i30_2013/GD13MY'
$navi = 'build/gd13my-final-recovery/stock-GDdNavi.exe'
New-Item -ItemType Directory $case
python tools/verify_gd13my_fat16_profile.py --media $failed --usb-disk $usb --stock-launcher --calibrate --boot-clock-mhz 32 --virtual-recovery-input --trace-installer D:/i30_2013/install.exe --micom-stock-dir $stock --volatile-writes --ram-journal "$case/writes.bin" --stop-after applied --frame "$case/restore.png" --seconds 840 > "$case/restore.json"
python tools/audit_gd13my_fat16_recovery.py $failed "$case/writes.bin" "$case/restore.json" --stock $stock
python tools/verify_gd13my_oem_media.py --media $failed --without-usb --recovery-journal "$case/writes.bin" --stock-launcher --calibrate --assist-navigation --software-gl-app $navi --micom-stock-dir $stock --volatile-writes --boot-clock-mhz 4.5 --frame "$case/cold.png" --seconds 255 > "$case/cold.json"
```

실기 재판정에는 같은 부품에서 비상 진입이 가능한 서비스 경로, 정확한 내부 파티션과 파일 시스템 형식, 레지스트리 설정 권한 및 타이밍, USB 제거 후 순정 부팅이 필요하다. 가속은 VID1의 실제 DMA·캐시·DPB 계약, 후방카메라의 전환 시간과 표시 반환, 실폰 BT/HFP 및 순정 오디오 우선권을 계측해야 한다. VID1 기본 비활성화와 현재 실기 HOLD를 유지한다.
