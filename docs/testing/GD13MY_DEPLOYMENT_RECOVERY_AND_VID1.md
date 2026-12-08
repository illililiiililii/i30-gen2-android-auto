# GD13MY .061 배포 후보와 독립 복구

기준은 `818d97a`다. 차량 및 실제 내비게이션 설치는 **HOLD**다. 배포 후보와 복구 세트는 로컬 저장소에서 준비하고 읽기 검사를 마쳤다. ROM, MICOM, 지도, 순정 원본과 기존 복구 저널은 보존했다.

## 로컬 매체와 검증 경계

| 구성 | 변경 및 검사 |
| --- | --- |
| 일반 OEM 설치 USB | 44개 파일. 이전 APP 125개 가운데 `/Application/NAVI/i30usb.dll` 하나를 갱신했다. 공식 설치기와 `install.md5`를 보존하고, 일반 APP 적용만 선택하고 포맷을 요구하지 않는 기존 구성을 유지했다. 공식 버전 목록, 전체 파일과 32 MiB 블록 CRC, 후보 APP 헤더 및 페이로드, 설치기 MD5를 확인했다. 순정 ARM 검사에서 정상 자료는 승인됐고 손상 자료는 거부됐다. |
| 독립 복구 USB | 57개 파일. 이미 검증한 비상 매체의 순정 설치기와 복구 실행 파일, 공식 APP, 루트 및 모델별 경로 메타데이터를 그대로 복사했다. 별도 `TFAT16.EXE`는 WinCE 셸에서 사용자가 동의하면 활성 저장소의 `FormatTFAT=1`을 확인하고 `FormatFatVersion=16`을 기록해 읽어낸다. 같은 세션에서 원본 `AVNRecovery.exe`를 실행하는 PC 절차가 근거다. |

두 매체의 별도 `manifest.json`에서 파일별 크기와 SHA-256을 확인할 수 있다. `tools/stage_gd13my_media.py check <manifest.json> <USB 폴더>`는 같은 크기의 변조와 추가 파일도 거부한다. 원본과 기존 후보는 읽기 전용으로 사용한다. 스테이징 명령 자체에는 USB에 쓰거나 디스크를 포맷하는 동작이 없다.

일반 OEM 세트는 `build/gd13my-deployment-hold-818d/`에 있고 ARM 검사 결과도 같은 디렉터리에 있다. 독립 복구 세트는 이 채팅 로컬 작업 디렉터리 하위의 `work/gd13my-autonomous-hardware/recovery-hold-818d/`에 있다. 두 세트에서 `USB/`가 매체 파일이며 상위의 HOLD 매니페스트와 검사 결과는 로컬 증거다. 두 세트의 파일을 서로 섞으면 OEM 경로와 파일 인벤토리가 달라진다. 인증 자료가 든 APP과 매체 이미지는 Git에 올리지 않는다.

## 설치 실패와 복구

| 장애 | 증거와 남은 범위 |
| --- | --- |
| APP 중단 및 로더 누락 | 기존 독립 복구는 손상된 DiskA에서 순정 로더 시작 오류 2와 ROM 셸 진입을 기록했다. 셸에서 먼저 프로필을 설정하고 원래 AVNRecovery와 비상 설치기를 실행했다. 고정 루트 LBA 289–320, 공식 APP 119개 및 두 FAT 읽기, USB 제거 후 콜드 부팅의 로더와 메뉴 픽셀을 확인했다. |
| 로더 PE 손상, DLL 누락 또는 초기화 실패 | 순정 ARM 대역에서 로더 시작 실패 193(잘못된 PE) 및 126(의존 모듈 미발견)에 Explorer가 호출됐다. 로더 프로세스 생성이 성공한 뒤 멈춘 조건에서는 자동 Explorer 진입이 관측되지 않았다. 손상 DLL 종류별 실제 WinCE 복구와 셸 접근 불가는 별도 시험 대상이다. |
| 포맷 및 전원 손실 | 비상 포맷 쓰기의 PC 저널은 MBR과 DiskA에 한정됐다. 정상 APP 업데이트는 보존한 TFAT16을 포맷 없이 유지했다. 실물 eMMC의 섹터 단위 손상과 기록 순서, 설치 중 전원 차단 시 저장장치 동작, WinCE ROM 또는 MICOM이 시작되지 않는 상황은 실기 증거가 필요하다. |

이번에는 이전 설치 중단으로 `UComH_New.EXE`가 빠진 별도 compact DiskA 사본을 사용했다. 시간 기반 패널 재생은 순정 WinCE 바탕화면에 도달했으나 복구 도구를 시작하지 못했다. 같은 사본을 다시 부팅해 보이는 Explorer 화면에서 도구를 차례로 실행했다. `FormatFatVersion readback 16`, MICOM Factory Mode, 순정 비상 설치 진입, APP 적용 완료와 마커 삭제를 기록했다. 복원된 두 FAT에서 공식 APP 119개와 로더를 모두 확인했다.

이 PC 사본의 원래 DiskA 시작점은 LBA 2048이었다. 순정 설치기는 앞쪽 빈 영역을 포함해 LBA 1부터 524,287섹터의 TFAT16을 만들었다. MBR에서 DiskA 엔트리 외의 바이트는 같았고 지도에는 쓰기가 없었다. 원시 RAM 저널 322,932개 중 MBR과 새 DiskA가 322,928개다. 나머지 네 곳은 설치기에 들어가지 않은 대조 부팅에서도 나타난 DiskA3 터치 보정 기록이었다. 두 섹터는 동일했고, 나머지 차이는 `CALIB.CGF`의 디렉터리 항목과 좌표 데이터였다. 콜드 부팅에는 원래 중단 DiskA와 MBR·DiskA 저널만 사용했다.

PC 감사 도구는 관측한 .061 256 MiB FAT32→TFAT16 재배치만 인정한다. 나머지 MBR과 다른 파티션을 보존하는지 확인하고 새 DiskA 바깥 쓰기는 거부한다. `audit_gd13my_fat16_recovery.py --disk`는 복구 때 사용한 compact 사본을 읽으므로, 복구 전 바이트를 별도의 정상 이미지에서 가져오는 오류를 피한다. 원시 증거는 로컬 작업 폴더의 `interrupted-tfat16-818d-live/`에 보관했다. `writes.bin`은 전체 저널이며 `relocated-app-writes.bin`은 감사 및 콜드 부팅에 사용한 MBR·DiskA 저널이다.

새 사본의 첫 읽기 전용 콜드 부팅에서는 USB 없이 `UComH_New.EXE`와 순정 시스템 매니저가 실행됐으나 메뉴 판정은 시간 한도를 넘었다. 원래 설정 파티션이 비어 있었고 가상 MICOM 버전 응답을 공급하지 않은 조건이었다. 재시험에서는 같은 복구 저널, RAM 쓰기, 순정 MICOM 버전 응답과 기존 PC 내비 기동 보조로 USB 없이 콜드 부팅했다. 순정 로더 실행과 800×480 순정 메뉴 픽셀을 확인했다. 콜드 부팅 중 RAM 쓰기는 DiskA3의 1,339섹터였고 DiskA와 지도는 바뀌지 않았다. 두 설정을 함께 바꿨으므로 첫 실패의 설정별 영향은 미분리다. 최종 증거는 `cold-stock-report.json`과 `cold-stock.png`이며 PNG SHA-256은 `da7348cf93aecd4637896f42d363f485560d547babb8a51a5fb60002425d72d4`다.

같은 조건을 재현할 때 `$work`에는 이 저널을 보관한 로컬 폴더를 지정한다.

```powershell
$media = 'build/recovery/media/gd13my-media-v2.img'
$diska = 'build/accel-recovery-trial/interrupted-repeat/interrupted-app.img'
$journal = "$work/relocated-app-writes.bin"
python tools/audit_gd13my_fat16_recovery.py $media $journal --geometry-only
python tools/verify_gd13my_oem_media.py --media $media --disk $diska --recovery-journal $journal --without-usb --stock-launcher --calibrate --boot-clock-mhz 4.5 --assist-navigation --micom-stock-dir D:/i30_2013/GD13MY --volatile-writes --software-gl-app build/gd13my-final-recovery/stock-GDdNavi.exe --frame "$work/recheck.png" --seconds 360
```

OEM 비상 포맷의 기본 TFAT32 8 KiB 배치에서 최초 일반 루트 쓰기와 순정 저장 영역 보호가 충돌했다. TFAT16은 고정 루트를 LBA 289–320에 두는 방법이며 두 방식 모두 순정 보호 코드는 동일하다. 모델별로 승인된 실기 셸 및 서비스 실행 경로는 확보되지 않았다. 순정의 위험에는 비상 포맷 중 전원 손실과 로더·셸에 모두 접근할 수 없는 상황이 포함된다. 개조의 추가 위험에는 APP 내 네이티브 투사 모듈의 ABI와 의존성, 선택 시 VID1의 공유 자원과 버퍼 수명 문제가 포함된다. 이번 업데이트는 배포 APP의 변경을 USB 모듈 하나로 한정하고 순정 파일의 일반 복원 경로를 보존했다.

보존된 두 비상 저널을 다시 읽었다. 동일 시작 LBA 1에서 MBR과 BPB 길이는 `524287 → 524286 → 524285`섹터였고, 첫 데이터 LBA 321과 8 KiB 클러스터 32,747개를 유지했다. 마지막 사본은 미할당 꼬리 13섹터를 남긴다. 이후에도 한 번에 한 섹터씩 줄고 포맷 기하가 같다면 14번째 복구에서 첫 데이터 클러스터 하나가 줄어든다. 실제 반복은 두 회차만 관측했다. 볼륨이 멀쩡하면 검증한 일반 APP 복원 경로를 사용해 재포맷과 축소를 피할 수 있다. OEM 파티션 크기 로직의 수정이나 임의 확장은 적용하지 않았다.

[기존 WinCE 셸 복구와 정상 업데이트](GD13MY_TFAT16_SERVICE_FOLLOWUP.md) · [TFAT16과 보호 경계](GD13MY_TFAT16_RECOVERY.md) · [OEM 설치와 순정 복원](GD13MY_OEM_RECOVERY_QUALIFICATION.md)

## 배포용 VID1 자원 반환과 화면 폴백

VID1의 디코드가 끝난 뒤 UYVY 표시 단계에서 메모리를 확보하지 못하면 해당 영상 처리가 실패하던 경로를 수정했다. 마지막 다시 시작 지점부터 이미 받은 H.264 기록을 소프트웨어 디코더에 넘긴 뒤 현재 패킷을 한 번 처리한다. 후방카메라 등으로 표시가 선점된 정상 반환값 0은 기존처럼 처리한다. VID1 장치 핸들 또는 독점 획득 핸들의 종료가 실패하면 소유권을 유지하고 새 VID1 세션을 차단한다. 성공적으로 반환한 핸들을 다시 닫지 않으며 정리 재시도는 한정된다.

빌드한 CE 6.0 ARM DLL의 대역 시험에서 320×240부터 800×480까지 네 크기, 분리 SPS/PPS, GDI 표시, 디코드·출력 슬롯·버퍼 실패, 표시용 버퍼 확보 실패, 두 핸들의 종료 실패를 검증했다. 표시 버퍼 실패 시 이미 표시한 하드웨어 프레임 하나 뒤 소프트웨어 프레임 두 개를 관측했고, HAL 해제 순서와 재시도 경계를 확인했다. 이전 DLL은 표시 버퍼 및 장치 핸들 종료 실패 단언을 통과하지 못했다. 독점 핸들 종료 실패 때는 이전 DLL에서도 열린 이름 있는 이벤트가 두 번째 세션을 막았다. 지원 범위 밖인 H.264 네 사례는 장치를 열기 전에 소프트웨어로 전환했다.

VID1은 기존과 같이 선택형이다. 실제 TI DSP의 DMA 완료, 캐시 일관성, DPB 슬롯 반환과 화면 선점은 물리 계측이 필요하다. 배포 장치에서 확인되지 않은 DMA 표면 수명을 가정하지 않도록 기존 복사와 소유권 전환을 유지했다. 실기에서 독립 복구를 먼저 입증한 뒤 후방카메라 선점·복귀, 800×480 30 FPS 목표, 초기 및 지속 지연, 세션 재시작을 검증한다.

최종 Python 회귀는 247건 통과, 3건 생략이다. 새 개조 APP의 검사 범위는 재패키징, 배포 매체 및 순정 ARM 검사까지다. 이번 전체 WinCE 적용은 공식 복구 APP으로 수행했으며 새 개조 APP의 WinCE 전체 재설치는 미확인이다. D:의 최저 관측 여유는 8.33 GiB였고 WinCE는 한 번에 한 인스턴스씩 실행했다.
