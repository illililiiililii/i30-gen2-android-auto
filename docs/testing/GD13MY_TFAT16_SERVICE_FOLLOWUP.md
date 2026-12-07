# GD13MY .061 WinCE 셸 복구와 TFAT16 후속 검증

이전 `c7d7b17`의 손상 DiskA 이미지와 성공 저널을 기준점으로 보존했다. 성공 저널 SHA-256은 `a506ddd2915eff761a5b45af845411c2091cc3c2fd8f20156266ec9d9d9cacbe`로 재확인했다. 새 경로는 순정 내비 UI와 기존 APP을 읽지 못하는 상태에서 WinCE 셸과 외부 USB를 사용한다. 실기 설치 판정은 HOLD다. [이전 복구 기준점](GD13MY_TFAT16_RECOVERY.md)

## 순정 셸에서 복구 옵션 공급

가상 복구 GPIO를 누르지 않고 이전 실패 이미지를 부팅했다. 순정 `AutoStartUp`이 `DiskA\Application\UComH_New.EXE` 실행에 오류 2를 남긴 뒤 ROM의 WinCE 바탕화면으로 진행했다. 순정 Explorer에서 `DiskB`를 열고 USB에 추가한 `TFAT16.EXE`를 명시적으로 실행했다. 이 시험 도구는 사용자 확인 뒤 기존 `moviDisk\FATFS` 키에서 `FormatTFAT=1`을 읽고 `FormatFatVersion` DWORD 16을 기록한 뒤 다시 읽는다. 같은 세션에서 USB의 원래 `AVNRecovery.exe`를 직접 실행했다. 직렬 로그 순서가 `Not Exec` → `FormatFatVersion readback 16` → `MICOM FACTORY MODE` → `Running \temp\install.exe` → `emergency mode`임을 확인했다. 이번 시험은 설치기 실행 중 레지스트리 값을 주입하는 기존 ARM 추적 도구를 호출하지 않았다.

USB 사본에 추가한 파일은 `TFAT16.EXE` 한 개다. 포맷 옵션을 설정하는 이 도구의 SHA-256은 `879d264afbe04fb9bd47511e20436006c44e4dc9f227f800d3705fd7dae7a1d9`다. 원래 복구 EXE 두 개와 공식 APP의 해시를 확인했고, PC 구조의 기존 파일 56개를 추가 전후에 각각 SHA-256으로 대조했다. WinCE가 기존 OEM 경로로 APP을 적용하고 `install.a`를 지웠다. 고정 루트 LBA 289–320, 일치하는 FAT 두 개, 공식 APP 119개와 순정 로더 경로를 확인했다. MBR 및 DiskA 저널은 322,930섹터였고 지도와 설정 파티션은 바뀌지 않았다. USB를 연결하지 않은 새 WinCE를 부팅해 `UComH_New.EXE` 실행과 순정 메뉴 픽셀을 확인했다.

강제 복구 입력을 먼저 넣으면 종전 `AutoStartUp` 경로가 `AVNRecovery.exe`를 직접 시작한다. 순정 로더가 실행 불능인 이번 시험에서는 일반 부팅의 Explorer 대체 경로가 먼저 열렸다. 내비가 실행된 채 멈추거나 WinCE 셸 자체가 뜨지 않는 상태의 접근 여부는 별도다. ROM에는 `explorer.exe`, `repllog.exe`, `rapisrv.exe`가 있으나 별도 `regedit.exe`나 `regimp.exe`는 이 ROM 목록에서 찾지 못했다. RAPI의 표준 원격 레지스트리 API 역시 실기 USB 장치 모드와 승인된 서비스 세션의 증거가 필요하다. 제조사가 이 장치에서 별도 USB 실행 파일을 사용한 서비스 절차를 승인했는지는 확인되지 않았다. [Microsoft CE 셸과 초기화](https://download.microsoft.com/download/8/a/6/8a66a2e1-f2e1-4113-8877-514d6f668fe3/Chapter%203%20-%20Performing%20System%20Programming.pdf#page=16) · [Microsoft RAPI 원격 DWORD 설정](https://learn.microsoft.com/en-us/previous-versions/windows/embedded/aa513400%28v%3Dmsdn.10%29) · [현대 i30 2013 펌웨어 목록](https://update.hyundai.com/KR/KO/updateNoticeView/GVgVE4)

ROM `default.hv`에서 `Launch25=AVNSysInit.exe`와 `Launch100=AutoStartUp.exe`, `boot.hv`에서 `SystemHive=Documents and Settings\system`을 확인했다. 이 기록은 기존 WinCE 초기화 구성을 보여준다. `AVNRecovery.exe`의 import에는 `CopyFileW`, `ShellExecuteEx`와 MICOM 파일 I/O가 있으며 레지스트리 API나 동적 모듈 조회 API는 보이지 않았다. USB의 `.reg` 자동 적용 경로는 확인되지 않았다. 관측한 MICOM Factory Mode 메시지는 Explorer에서 값 16을 읽고 원래 복구 실행 파일을 연 뒤 나왔다.

## 반복 복구와 일반 업데이트

기존 성공 저널로 524,286섹터 TFAT16 상태를 시작한 별도 시험은 순정 비상 설치기의 포맷과 APP 분배 진입까지만 수행했다. MBR과 BPB가 모두 524,285섹터로 한 섹터 더 줄었다. 시작 LBA 1, FAT16, 두 FAT와 8 KiB 클러스터를 유지했다. 이전 `524288 → 524287 → 524286`에 이어 실제 TFAT16 복구 뒤에도 한 섹터 손실이 반복됐다. 이 짧은 시험은 APP 복사 완료를 판정하지 않는다.

일반 OEM 호환 시험은 기준 TFAT16 복구 사본에 앞서 검증한 설치 준비 마커와 DiskA3 인계를 재사용했다. 공식 119개 APP과 `[app] format=0`인 별도 PC 매체로 정상 적용 분기를 실행했다. 비상 포맷 호출 없이 완료했고 마커를 삭제했다. 이번 적용은 DiskA의 322,674섹터만 바꿨다. 524,286섹터 TFAT16의 고정 루트와 두 FAT, 공식 파일 119개를 유지했다. 별도 USB 없는 WinCE에서 순정 로더와 메뉴 부팅도 통과했다. 이 회차의 시작점은 설치 준비 이후이므로 순정 설정 화면에서 USB 확인 및 MICOM 인계 단계는 다시 실행하지 않았다.

## 추가 장애 격리

새 `GDdNavi.exe`는 Android Auto 창이 없으면 순정 터치를 바로 순정 처리로 돌린다. 전에 투사를 사용해 DLL이 프로세스에 남아 있어도 동작한다. Android Auto가 열려 있으면 기존 지도·투사 창의 터치 경로를 유지한다. 안전 모드에서는 수동 버튼도 아직 로드되지 않은 DLL을 불러오기 전에 설정을 확인한다. ARM 대역 시험은 닫힌 투사 창, 지도에 대한 투사 중 터치, 수동 안전 모드를 포함한 10개 조건을 통과했다. Python 회귀는 206건 중 203건 통과, 3건 생략이다. 새 후보 `build/gd13my-tfat16-followup/app-menu-isolation`은 직전 125개에서 내비 EXE 한 개가 바뀌었고, 순정 ARM의 헤더·페이로드 및 후보 매니페스트 검사를 통과했다. 동일 프로세스에서 명시적으로 투사를 시작한 뒤 발생하는 임의 런타임 예외는 여전히 내비에 영향을 줄 수 있다.

직전 OEM 적용 사본에 새 EXE를 올린 별도 PC 시험에서 가상폰 수동 투사, 상호 TLS, 영상 ACK 14개와 터치 응답을 확인했다. 가상 후방카메라 선점 후 터치가 차단됐고 투사 복귀와 표시 자원 반환을 확인했다. 새 125개 전체의 OEM 재설치는 이 회차에서 실행하지 않았다. 두 콜드 부팅, 정상 적용 및 수동 투사는 가상 WinCE 한 개씩 순서대로 실행했다. 관측한 D: 최저 여유는 8.30 GiB였다.

## 로컬 재현

아래 명령은 USB 파일을 읽기 전용으로 열고 `TFAT16.EXE`만 RAM 사본에 추가한다. 소스 디스크, 기존 복구 저널 및 USB 이미지에 쓰지 않는다. 명령을 실행한 뒤 `.live.png`를 보면서 게스트의 `Start > Programs > Windows Explorer`에서 `DiskB`를 선택한다. 항목을 고른 뒤 `File > Open`으로 `TFAT16`을 실행하고 `Yes`를 눌렀다. `FormatFatVersion readback 16`을 본 뒤 같은 Explorer로 돌아가 원본 `AVNRecovery`를 선택해 연다. PC 벤치의 패널 명령 파일에 `tap X Y`를 한 줄씩 추가할 수 있다. Details 목록을 이름 내림차순으로 정렬하면 `TFAT16`을 먼저 찾기 쉽다.

```powershell
$work = 'build/gd13my-tfat16-followup/replay'
$broken = 'build/accel-recovery-trial/restored/merged.img'
$usb = 'build/accel-recovery-trial/rescue.img'
$stock = 'D:/i30_2013/GD13MY'
$gcc = "$env:LOCALAPPDATA/i30-phase5-tools/arm-gnu-14.2/bin/arm-none-eabi-gcc.exe"
New-Item -ItemType Directory $work
python tools/verify_gd13my_oem_media.py --media $broken --usb-disk $usb --stock-launcher --shell-profile-probe --compiler $gcc --calibrate --boot-clock-mhz 32 --ui-control "$work/panel.txt" --trace-installer D:/i30_2013/install.exe --micom-stock-dir $stock --volatile-writes --ram-journal "$work/writes.bin" --stop-after applied --frame "$work/oem.png" --seconds 850 > "$work/report.json"
python tools/audit_gd13my_fat16_recovery.py $broken "$work/writes.bin" "$work/report.json" --stock $stock
```

원시 증거는 `build/gd13my-tfat16-followup/`에 있다. 핵심은 `shell-service/panel.txt`, `shell-service/oem.serial.log`, `shell-service/filesystem-audit.json`, `shell-fixture-regression.json`, `repeat/geometry.json`, `normal-apply/filesystem-audit.json`이다. `--recovery-journal`과 순서대로 공급하는 `--update-journal`을 사용해 같은 외부 복구 사본과 후속 적용 사본을 USB 없는 새 게스트에서 부팅한다. 보호와 무결성 검사는 순정 코드가 수행했다.
