# GD13MY .061 읽기 전용 검사기 진입 조건

2026-12-13 KST. 9ae4cf0 이후 추가 검토. **독립 자동 복구와 실기 배포는 HOLD**다. 순정 Explorer가 이미 열렸을 때만 수동으로 사용할 수 있는 별도 매체 진단본을 PC에서 시험했다. UI 응답이 멈춘 본체를 재부팅하면 자동으로 실행되는 경로를 확보하지 못했다. [기존 CE 게스트 결과](GD13MY_READER_RECHECK.md)는 기본 검사기에만 해당한다.

## ROM에서 확인한 경로

[신규 재현 시험](../../tests/ce_recovery_entry.py)은 해시를 고정한 .061 BIN의 TOC에서 default.hv, initobj.dat, startup.ini를 읽고 필요할 때 압축을 해제한다. 아래 오프셋은 해제한 default.hv 안의 값 이름 위치다. 실제 본체의 가변 레지스트리 내용은 확인하지 않았다.

- `Launch25` 0x30e36은 AVNSysInit.exe, `Launch60` 0x30f7a는 servicesStart.exe, `Launch100` 0x30eaa는 AutoStartUp.exe다. `Depend100` 0x30e7e의 WORD는 30이다. `Launch50` 0x30f22는 문자열 형식에 길이 2바이트, 값은 NUL뿐이다. 이름이 있다는 이유로 Explorer가 부팅 때 항상 실행된다고 볼 수 없다.
- `StartUp` 0x21f3a는 `\Windows\StartUp`이다. initobj.dat에서 StartUp 관련 활성 행은 디렉터리 생성 한 건이다. startup.ini는 셸 표시 이름을 ceshell.dll 리소스에 연결한다. 프로그램 실행 지시나 복구 USB 진입 규칙을 찾지 못했다. boot.hv의 AutoLoad 주변에는 ObjectStore 마운트 설정이 있다.
- `UploadClient` 0x21ca2는 `\DISKA3\Dw.exe`를 가리킨다. 같은 영역의 DumpEnabled와 DumpDirectory, DwXfer.dll의 WatsonEventDumpFileReady 및 WatsonUploadClientReady 문자열은 오류 보고 용도와 부합한다. 일반 UI 무응답을 판정하고 복구를 호출하는 승인 서비스라는 증거는 없다. 오류 유발·실행 파일 교체·레지스트리 변경은 하지 않았다.

순정 AutoStartUp ARM을 격리 실행하고 스토리지·로더·강제 입력은 대역으로 제공했다. 6개 조건에서 로더 없음과 손상은 Explorer, 로더 실행 성공은 복구 매체 유무와 무관하게 추가 셸 요청 없음, 강제 입력은 루트 AVNRecovery 복사 실패 시 Explorer, 성공 시 Temp의 AVNRecovery를 요청했다. 이는 API 호출 분기의 시험이다. 실제 PCB 입력과 Explorer 화면 접근, CE에서 수동 실행 허용 여부는 별도 확인이 필요하다. 실행 성공 뒤 UI 장애는 이 방법으로 구별되지 않는다.

## 기존 검사기 빌드 재현성 수정

[빌드 스크립트](../../tools/build_ce_recovery_reader.py)는 동일한 크기의 파일을 Python 집합 순서로 나열했다. 재빌드 PE는 35,840바이트였지만 full2 PE와 712바이트가 달랐다. 두 파일에서 코드가 아닌 경로와 테이블 배치 차이를 확인했다. 기존 full2 PE의 파일 테이블 57행을 경로·크기·SHA-256으로 고정 매니페스트와 대조하고 이 순서를 명시했다. 새 경로나 누락도 거부한다.

기존 검사기를 PYTHONHASHSEED 42, 69로 각각 빌드한 결과 모두 full2의 `436fab4c263b1c2c295ab25e8c2ab1d10c35fdb9339c00d02a81b4c3a44f9e06`와 동일했다. 기본 검사기는 전체 59바이트 DiskA 모델 파일을 계속 요구한다. ARM 기본 장애 대역 7건도 모두 거부했다. 링크 시 newlib의 메모리 함수 3개에 대한 기존 wchar_t 폭 경고는 남았다.

## 수동 매체 진단 실험

`--manual-inventory`는 [별도 ARM 실행 파일](../../src/ce/experiments/ce_recovery_reader.c)을 만든다. 이 빌드에는 설치 승인 상태가 없다. 가정한 수동 진단 레이아웃은 `\DiskB\USB` 하위에만 57개 파일이 있고 별도 실행 파일이 바깥에 있는 형태다. 검사 대상이 OEM 자동 진입 경로와 섞이지 않도록 했다. 원래 복구 매체 루트에 추가 파일을 넣지 않았고 물리 패키지를 만들지 않았다. 이 프로그램은 루트 안전성을 검증하지 않으며 일반 설치·복구 매체로 사용할 수 없다.

- 본체 파일을 읽지 않고 매체만 확인한다. 전체 일치 시에도 본체 미확인과 HOLD를 디버그 출력으로 남기고 코드 10으로 종료한다. 매체 손상·열기 실패·읽기 실패는 별도 오류 코드를 반환한다. 설치기 실행, 쓰기, 재부팅 API는 없다.
- PE 35,328바이트 SHA-256은 `1cea788ea7156e8cde28baeffea3e2bdcd4db23c97e695efb8b24538f4b139b2`다. [Unicorn ARM 대역](../../tests/ce_recovery_reader_arm.py)은 검사 경로 바깥 접근과 쓰기 가능한 핸들을 거부한다. 모델 파일 끝 손상, 필수 파일 누락, 헤더 손상, 읽기 오류, 페이로드 손상, APP 119개 해제 직후 읽기 오류까지 6건을 거부했다. 마지막 시험에서 파일 열기와 닫기는 각각 57회, 힙 최대 동시 요청량은 149,696바이트였다.
- [x64 대역](../../tests/ce_recovery_reader_host.py)에서 공식 57개 전체를 읽은 결과 코드 10이었다. 헤더·페이로드 손상, 누락, 잘못된 읽기 핸들, APP 두 번째 읽기 중 변경 5건도 거부했다. 이 별도 빌드는 실제 CE 게스트나 본체에서 실행하지 않았다. 서비스 셸에서 직접 호출하는 과정과 본체 식별, 검증 후 매체 고정, 후속 설치·복구를 입증하지 않는다.

## PC 재현

이전 [빌드 환경](GD13MY_CE_RECOVERY_READER.md#재현)의 `$common`, `$i`와 기존 로컬 도구를 사용한다. ARM과 호스트 빌드는 각각 새 디렉터리에 출력한다.

```powershell
. ../Ops/Enter-GD13MY.ps1
$root = 'C:/Users/Admin/astra27/rc28/reader'
& $env:GD13MY_PYTHON tests/ce_recovery_entry.py D:/gd13my-h264-neon/firmware/extracted/GD13MY/BSP/0002dfc7_kernel
python tools/build_ce_recovery_reader.py @common --gcc $env:GD13MY_HOME_CC --rom ../Tools/phase1-rom.json --output "$root/arm-new" --manual-inventory
python tests/ce_recovery_reader_arm.py "$root/arm-new/ce-inventory.exe" ../Tools/phase1-rom.json $i.tree --manual-inventory --archive
python tools/build_ce_recovery_reader.py @common --output "$root/host-new" --manual-inventory --host
python tests/ce_recovery_reader_host.py "$root/host-new/host-inventory.exe" $i.tree --manual-inventory
```

결과는 `C:/Users/Admin/astra27/rc28/reader`의 entry-audit.json, strict-fixed, strict-seed2, strict-regression.json, inventory-fixed, arm-fixed.json, host-fixed.log에 있다.
