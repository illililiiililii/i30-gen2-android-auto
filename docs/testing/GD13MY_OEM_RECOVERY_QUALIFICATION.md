# GD13MY 순정 포맷 프로필과 OEM 업데이트 검증

기준 후보는 커밋 `ed282ba`의 `build/gd13my-accel-recovery-focus/app`이다. 실제 기기 설치는 HOLD다.

후속 시험에서 실제 WinCE 저장소 키가 `moviDisk\FATFS`임을 확인했다. 같은 8 KiB 클러스터를 유지하고 FAT 유형만 16으로 지정해 비상 복구와 USB 없는 콜드 부팅을 이어서 검증했다. [TFAT16 복구와 남은 실기 조건](GD13MY_TFAT16_RECOVERY.md)

## 순정 FAT 포맷 설정

.061 ROM의 `exfat.dll!FSD_FormatVolume`(`0xc02c33c8`)은 내부 함수 `0xc02c36ac`에서 FSDMGR를 통해 저장소 프로필을 조회한다. `0xc02c372c`에서 `FormatClusterSize`, `0xc02c373c`에서 `FormatFatVersion`을 읽는다. `0xc02c37ac`은 클러스터 바이트 수를 60바이트 `FORMAT_PARAMS`의 `fo.dwClusSize`에 저장하고 `0xc02c3878`에서 같은 저장소 핸들과 이 구조체를 전달한다. 미지정 값은 0이며 포맷터가 선택한다. [FORMAT_OPTIONS](https://learn.microsoft.com/en-us/previous-versions/windows/embedded/ms890413%28v%3Dmsdn.10%29)

ROM의 `default.hv`에서 `StorageManager → Profiles → moviDisk → FATFS`와 `Part00 → Folder=DiskA`를 확인했다. `moviDisk` 레코드의 하위 키 인덱스 `0x662`는 `FATFS`를 가리킨다. 원시 문자열 추출에서 보였던 끝 문자 `0`은 바로 다음 필드의 `0x30`이 붙은 결과다. 이 프로필에 `FormatTFAT=1`과 `Flags=0x14`가 있으며 `FormatClusterSize` DWORD는 기본 하이브에서 발견되지 않았다. 16 KiB 시험에서는 `FormatClusterSize=0x4000`을 공급하고 FAT 형식 대조에 `FormatFatVersion=32`를 사용했다. 일반 파일 시스템 설정과 저장소별 재정의는 CE 저장소 프로필 규약을 따른다. [Windows Embedded CE 저장소 프로필](https://www.bitsavers.org/pdf/microsoft/windows_CE/X14-95994_Pavlov_-_Windows_Embedded_CE_6.0_Fundamentals_2008.pdf#page=161)

순정 ARM 포맷 진입점을 실행하고 레지스트리 및 최종 디스크 포맷 API 경계에 대역을 공급했다. 같은 저장소 핸들로 `dwClusSize` 0·8192·16384를 각각 확인했다. FAT32 지정 대조의 `dwFatVersion=32`와 FAT 두 개, 기존 TFAT 플래그도 확인했다. 가상 WinCE의 순정 비상 복구에서 기존 모델별 설정을 유지하고, 재생성된 첫 파티션의 FSDMGR 조회에 위 두 DWORD를 공급했다. 순정 코드가 `[60, 16384, 512, 32, 2, 22]`를 포맷터로 넘겼으나 FAT32 산술 직전에 기록된 값은 클러스터당 16섹터, 즉 8 KiB였다.

직접 원인은 .061 FATUTIL의 고정 클러스터 선택이다. `k.fatutil.dll`의 `0xc02f301c`는 FAT 유형, 용량에 해당하는 512바이트 섹터 수, 한 섹터의 바이트 수만 `0xc02f2b1c`에 넘긴다. 그 반환값을 `0xc02f3050`에서 BPB의 `SectorsPerCluster`에 저장한다. 레지스트리에서 받은 `dwClusSize`는 이 선택 함수의 입력에 포함되지 않는다. 순정 커널·사용자 모드 FATUTIL 두 버전의 실제 ARM 분기를 524,287섹터와 경계 전후에서 실행했다. 두 버전 모두 512바이트 섹터에서 FAT32 클러스터 후보가 16·64·128섹터였다. 이 포맷 경로에는 16 KiB에 해당하는 32섹터 선택이 없다. 공식 모델별 서비스 포맷터나 독립 APP 복원 접근은 추가 근거가 필요하다.

16 KiB 프로필 시험의 최종 BPB에서도 8 KiB, MBR 시작 1·길이 524,287·유형 `0x06`을 확인했다. 드라이버 상대 4113 쓰기가 `0x800003ec`로 열 번 거부됐고 `install.a` 삭제 반환은 0이었다. 완성 저널을 읽기 전용으로 합쳐 탐색했을 때 `Application`과 순정 로더 경로가 열리지 않았고, 공식 파일 목록 중 정상 경로에서 일치하는 파일은 7개였다. 이전 비상 실패 저널과 비교한 기록 326,757개는 동일했고 2개 값과 새 기록 1개가 달랐다. 4113의 쓰기 기록은 양쪽 저널에 없었다. 앞선 사본에서 확인한 부팅 장애와 동일한 루트 경로에서 중단됐으므로 이 사본의 콜드 부팅은 재실행하지 않았다.

다음 검증은 순정 보호가 작동하는 상태에서 정상 배치를 만드는 모델별 OEM 서비스 경로와 장치 접근을 확보하는 것부터 시작한다. 이후 기존 포맷 기록과 실제 `Application` 생성, 공식 119개 무결성, USB 제거 후 독립 콜드 부팅을 연결해서 검증한다. 위치와 폴더 이름만 맞는 PC 사본이나 정상 UI를 필요로 하는 복귀는 독립 복구의 근거와 구분한다.

## 일반 순정 APP 복귀 뒤 잔존 파일

일반 순정 복귀 사본을 읽기 전용으로 열고 공식 APP 119개의 해시, 후보 아카이브에 있는 개조 파일 6개의 해시와 전체 파일 목록을 확인했다. `tools/clean_gd13my_rollback_image.py`는 새 compact DiskA 사본에서 일치한 6개만 제거한다. 결과를 공개하기 전에 MBR·주 부트 레코드·두 FAT와 순정 119개 파일을 재검증한다. 원본 복귀 사본을 보존하고, 파일 목록 불일치·두 FAT 불일치·기존 출력 경로를 각각 거부했다. FAT에서 경로를 제거하는 작업이며 저장 매체의 잔존 바이트를 지우는 절차는 별도다.

```powershell
python tools/clean_gd13my_rollback_image.py build/gd13my-accel-recovery-focus/apply-stock-rollback-disk/app.img build/gd13my-accel-recovery-focus/app build/gd13my-recovery-qualification/clean-stock --stock D:/i30_2013/GD13MY
```

순정 설치기의 `[del]` 키도 확인했다. `0x1fad0`은 `[del]`의 `install`을 읽고, `0x20d0c`는 `filecount`, `0x20dec`는 `File%02d`를 읽는다. `0x20e1c`에서 `DeleteFileW`를 호출한 뒤 결과를 출력하고 계속 진행한다. 따라서 전체 설치 성공 표시와 잔존 파일 제거 성공은 각각 감사해야 한다. 순정 APP과 정확히 여섯 경로를 지정한 PC 매체를 별도로 구성하고, OEM 두 파일 목록의 크기·CRC와 실제 USB 44개 파일을 대조했다. 정상 순정 복귀 사본에서 순정 설치기의 삭제 성공 6회와 마커 삭제, 포맷 없이 완료한 APP 적용을 확인했다. DiskA 변경은 329,544섹터였고 지도와 설정 파티션은 0섹터였다. 두 FAT 사본으로 읽은 순정 파일 119개가 각각 일치했고 파일 6개는 디렉터리에서 사라졌다. 이 사본은 USB 없는 새 가상 부팅에서 순정 메뉴를 표시했다.

## 최신 후보 OEM 설치

동일한 125개 후보를 순정 DiskA와 최신 USB의 변경 블록으로 준비했다. 순정 UI에서 USB 검사와 모델·MICOM 확인, 매니페스트와 전체 파일 CRC 검사, 순정 MICOM 재부팅 인계를 순서대로 통과했다. 준비 단계 MMC 쓰기 요청 38,865건이 완료됐다. 변경 섹터는 DiskA 4개와 DiskA3 10,377개였고 지도 파티션은 0개였다. 기록을 재생한 준비 사본에는 순정 APP 119개와 한 바이트의 `install.a`가 있었다.

이 실행의 준비 기록과 DiskA3 변경분을 순정 WinCE의 다음 부팅에 재생했다. 포맷 없이 APP만 적용했으며 331,176개 변경 섹터는 모두 DiskA에 있었다. `install.a` 삭제와 완료 반환을 확인했고 후보 125개가 모두 일치했다. 별도 새 WinCE 프로세스에서 USB를 연결하지 않고 순정 메뉴 픽셀을 확인했다. 적용 사본의 두 FAT에는 기존과 같은 위치의 2,048개 엔트리 차이가 있었고, 두 사본을 각각 사용한 파일 대조에서 모두 125개가 일치했다. PC는 기존 순정 MICOM 응답 대역과 내비 시작·GLES 보조를 썼다. 재부팅 경계는 이번 시험의 저장소 기록과 설정 저널을 재생해 넘겼다.

일반 OEM 복귀의 `[del]` 경로는 APP 멤버 처리 전에 실행된다. 이미 순정 APP 내용이 확인된 정상 볼륨을 시험 입력으로 사용했다. 먼저 개조 실행 파일을 지운 뒤 순정 APP 교체가 중단되면 기존의 개조 메뉴가 없는 DLL을 요청할 수 있으므로 현장에서는 공식 파일과 파일 경로의 상태를 독립적으로 확인해야 한다.

같은 검증 도구가 공식 APP 페이로드의 순정 기준 비교도 처리하도록 수정했다. 최신 후보와 삭제 시험 매체 모두 순정 ARM에서 매니페스트·APP 헤더·APP 내용·`install.ini` CRC 비교가 통과했고 손상 APP 대조는 거부됐다.

## 회귀 및 자원

전체 Python 회귀는 204건 중 201건 통과, 3건 생략이다. 가상 WinCE는 한 번에 하나를 헤드리스로 실행했다. 자원 표본 133개에서 전체 CPU 최고 33.6%, 가용 RAM 최저 5,487 MiB, D: 여유 최저 9,706 MiB였고 자원 압박 표본은 없었다. 임시 삭제 시험 준비 사본을 제거하고 순정 원본, 기존 후보, 새 검증 사본과 로그를 보존했다. 큰 내부 디스크의 전체 사본은 생성하지 않았다.

## 증거

`build/gd13my-recovery-qualification/`에 `registry-literals.json`, `exfat-format-registry-path.txt`, `fat-profile-arm.json`, `installer-delete-branch.txt`, `cleanup-negatives.log`, `clean-stock/cleanup.json`, `stock-delete-usb.log`, `fat-mirrors.json`, `recovery-journal-comparison.json`, `qualification-summary.json` 및 단계별 실행 자료를 보관한다. 기존 가속 후보와 공식 펌웨어는 원래 경로에 보관한다.
