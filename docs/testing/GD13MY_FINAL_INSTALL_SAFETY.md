# GD13MY .061 최종 설치 안전성

기준은 `6424de7`의 배포 패키지다. 실제 기기 쓰기·설치는 **HOLD**다. 아래 검증에서 내부 이미지와 USB 캐리어는 읽기 전용으로 열고 WinCE가 기록한 섹터는 RAM과 PC 저널에서만 사용한다.

## 첫 설치 후보

일반 설치 파일 44개는 `build/gd13my-deployment-hold-818d/USB`에 있다. 별도 복구 세트 57개는 이 채팅의 로컬 작업 경로 `work/gd13my-autonomous-hardware/recovery-hold-818d/USB`에 있다. 두 디렉터리의 상위 `manifest.json`을 별도로 보관한다. `tools/stage_gd13my_media.py check <manifest.json> <USB>`로 기록하거나 복사한 파일을 다시 읽어 확인한다.

| SHA-256 | 일반 설치 후보 | 공식 독립 복구 |
| --- | --- | --- |
| `GD13MY/APP.hdr` | `83dd3282d649c36abb17317175576ae90e22044631ab962544dfb13c38bb234d` | `1aaac7c063ce65b480bb67a05e49838aefd0af2026609216efc1b8aa86438bf7` |
| `GD13MY/APP.spd.000` | `23858a13d2d6810f72d045e6b5d0ba724b1837dded449fb7b81379c7f0440924` | `491ddb63c33d7c83a954a3d3e4096053837f9c85415ed440187bb81578938d61` |
| `install.exe` | `cfe2ea0e84f2bc4fce518315e7e432a89321e2935bc413b0bcaef6774735272a` | 동일 |

최초 설치 기본값은 AA 자동 시작 OFF와 GDI·소프트웨어 디코딩이다. 공장 상태의 저장소에는 `i30auto.opt`, `i30boot.opt`, `i30-aa-accel.opt`, 이전 NEON 호환 마커가 없어야 이 기본값이 적용된다. 기존 시험 설정이 남은 장치는 그 설정을 확인한다. NEON, DirectDraw와 VID1은 설정으로 선택할 수 있다. 실제 배포 APP에서 추출한 내비 EXE로 ARM 대역 10조건을 시험했다. 기본 상태는 AA 모듈을 읽기 위해 `LoadLibraryW`를 호출하지 않았고, 명시적으로 실행한 뒤 DLL 로드·export 조회 실패가 발생해도 순정 메시지 디스패치로 돌아왔다. 동일 프로세스에서 성공적으로 초기화된 뒤 일어나는 임의 런타임 예외는 별도 위험이다.

공식 APP 대비 수정된 순정 파일은 `GDdNavi.exe`, `nfdNaviGui_lit.gcf`, `LibSystem.dll`, `LibVideo.dll`이다. PE 세 개의 DLL import 목록에 새 의존성은 없었다. 추가 위험은 수정된 순정 모듈의 동작, AA를 실행한 뒤의 같은 프로세스 자원, 개조 파일 관리다. OEM 정상 복원 중 삭제와 교체의 원자성, 보호 상태 재적용, 전원 차단과 저장 매체의 재기동 동작은 순정에도 해당한다.

## PC 시험 방법과 일반 복원

최신 설치 USB를 검증된 FAT 캐리어 위에 읽기 전용 오버레이로 연결한다. 캐리어를 새로 통째로 복제하는 대신 다른 파일만 RAM에서 변경하고, WinCE에 연결하기 전에 FAT로 읽은 전체 44개 파일을 스테이지 매니페스트와 대조한다. 들어오는 최신 업데이트는 순정 지도에서 시스템 정보, SW 정보, USB 업데이트, 승인 순서를 거친다. 이전 후보 준비 저널은 투입하지 않는다.

이번 준비 실행에서 USB 연결 후 순정 화면에서 업데이트를 승인했다. 모델과 MICOM을 확인하고 OEM 매니페스트 및 전체 파일 CRC, MICOM 첫 송신 반환 1과 두 번째 송신 호출을 관측했다. RAM 변경은 DiskA 4섹터, DiskA3 10,521섹터였으며 지도 쓰기는 없었다. 두 FAT에서 원래 공식 APP 119개와 설치 마커 1바이트를 확인했다. 실제 MICOM 전원 차단은 PC에서 새 게스트 부팅으로 재현했다.

같은 회차의 기록과 동일한 최신 USB로 OEM 적용을 끝냈다. 순정 ARM APP 헤더 MD5 승인 분기 `0x17c10`과 포맷 생략, 마커 제거를 기록했다. 완료 후 두 FAT에서 최신 APP 125개가 각각 일치했다. FAT 엔트리 258,304–260,351의 2,048개 차이도 기존 정상 후보에서 관측한 위치와 일치했다. USB를 제거한 새 게스트에서 기존 PC 내비 기동 보조와 순정 MICOM 대역을 사용해 800×480 순정 메뉴를 확인했다.

현행 시험에서 새로 생성한 준비 기록과 APP 기록은 `--update-journal`을 순서대로 전달한다. MBR, 지도 또는 원래 APP·설정 영역 밖 쓰기를 포함한 일반 저널은 재생기가 거부한다. `audit_gd13my_oem_app.py`로 두 FAT를 각각 파일 경로 및 APP 원본 바이트와 대조하고, 준비 단계에서만 한 바이트의 `install.a`를 예상한다. 적용 중간 상태는 MMC가 실제로 완료한 기록만 캡처한다. PC에서 캡처한 기록은 실제 eMMC의 부분 섹터 및 쓰기 캐시를 모델링하지 않는다.

최신 정상 적용 중에 캡처한 두 상태의 결과다.

| 체크포인트 | 디스크에서 직접 읽은 상태 |
| --- | --- |
| APP 교체 중, 전체 완료 쓰기 1,055건 | `install.a`와 `ucomh_new.up`가 남았다. `LibMMCodec.dll`과 후보 전용 파일 6개의 경로가 비어 있었고, 공식 APP과 일치하는 파일이 118개였다. |
| 마커 삭제 전, 전체 완료 쓰기 11,815건 | 최신 APP 125개가 모두 일치했고 `install.a`와 `ucomh_new.up`가 남아 있었다. |

최신 후보에 추가되는 파일은 `i30aa.exe`, `i30nav.dll`, `i30usb.dll`, `i30ddraw.dll`과 두 AA 신원 파일이다. OEM 일반 복원 패키지는 공식 APP 119개와 이 경로 여섯 개의 OEM 삭제 항목을 사용한다. 삭제 성공 여섯 건과 복원 파일 목록 일치는 별도로 확인한다. 순정 설치기는 삭제 항목을 APP 파일 처리보다 먼저 처리하므로 그 사이 전원 손실은 여전히 설치 위험이다.

## 로더가 실패하거나 멈췄을 때

순정 `AutoStartUp` ARM 실행에서 로더 없음 2, 손상 PE 193, 의존 모듈 시작 실패 대역 126 뒤 Explorer 호출을 확인했다. 로더 프로세스 생성에 성공하면 순정 시작 코드는 UI 응답을 기다리는 감시 루프를 실행하지 않는다. 시험에서는 정상 PE가 로더 위치에 있어도 가상 보드의 강제 복구 조건이 이를 실행하기 전에 처리됐다. OEM 복구 실행 파일을 DiskB와 DiskA에서 모두 찾지 못한 분기는 순정 Explorer를 실행한다. DiskB에 해당 파일이 있으면 순정 AVNRecovery가 먼저 열리므로 TFAT16 프로필 설정 전에 포맷이 시작될 수 있다.

순정 `UComH_New.EXE`의 유일한 PE import DLL은 ROM의 `coredll.dll`이다. 126은 WinCE API 대역에서 주입한 실패다. APP 안의 하위 모듈 장애는 로더가 생성된 뒤 나타날 수 있어, 시작 실패와 생성 후 대기를 별도로 시험한다.

이 분기로 접근하는 PC 시험 순서는 **복구 미디어 없이 강제 부팅, ROM Explorer 확인, USB 연결, 도구에서 TFAT16 확인, 같은 세션에서 원본 AVNRecovery 실행**이다. 이 경로는 ROM의 윈도우와 저장소 초기화가 가능하며 순정 로더 앱만 문제가 있는 경우를 대상으로 한다. 가상 GPIO와 실제 커넥터의 대응 및 승인된 서비스 진입 방법은 미확인이다. [이전 TFAT16 복구와 저장소 보호](GD13MY_DEPLOYMENT_RECOVERY_AND_VID1.md)

실제 WinCE 시험에서 폐기용 DiskA의 로더를 정상 ARM CE PE의 무한 대기로 바꿨다. 일반 부팅은 `CreateProcessW=1`과 대기 진입을 보였고, USB가 열거된 상태에서도 80초 동안 Explorer와 복구 실행 호출이 없었다. 같은 사본의 가상 강제 부팅은 로더를 건너뛰고 먼저 `\Windows\explorer.exe`를 열었다. 빈 설정의 첫 시도에서는 Explorer는 보였지만 터치 조작에 실패했다. 작동을 확인한 터치 보정 파일의 설정 섹터 네 개만 공급한 재시험에서 Explorer를 확인한 뒤 USB를 연결하고 TFAT16 값 16을 읽어냈다. 순정 AVNRecovery와 비상 설치가 완료됐으며, 두 FAT에서 공식 파일 119개 및 순정 로더를 확인했다. 완료 저널 322,928섹터가 MBR의 DiskA 엔트리와 DiskA 데이터 범위에 있었고 지도 및 설정 쓰기는 0이었다.

복구 저널로 USB 없이 새 WinCE를 시작해 순정 로더와 800×480 순정 메뉴를 표시했다. 콜드 부팅 중 쓰기 1,332섹터는 DiskA3의 RAM 기록이었고 DiskA와 지도에는 쓰기가 없었다. ROM과 MICOM 이미지는 이 시험의 기록 대상에 포함되지 않았다. 원시 기록은 로컬 `work/gd13my-final-install-6424de7/`의 `frozen-normal/`, `frozen-service-touch-record/`, `cold-frozen-service/`에 있다.

## 최초 실기 벤치

현대는 i30 2013 표준형 2세대의 대상 SW를 `GD13MY.KOR.SOP.00.061`로 표기한다. 실제 보유 본체의 부품 번호와 리비전용 전장 회로도, 순정 하네스, 전원·접지·ACC·기동 필수 입력과 보호 정격은 실물 대조가 필요하다. [현대 국내 SW 목록](https://update.hyundai.com/KR/KO/updateNoticeView/software-version) · [현대 GSW 전장회로도](https://gsw.hyundai.com/common/policyPop.action?kind=user)

전원 인가 전 본체를 식별하고 OEM 근거와 연결을 대조한다. 이후 순정 기준 부팅, 업데이트 파일 없는 USB 확인, 공식 서비스 진입의 읽기 전용 재현과 복귀, 승인된 도구의 원본 읽기 백업 순서다. 서비스 도구의 APP·지도·설정·부트 영역 지원 범위와 백업 해시를 기록한다. 개조 쓰기 전 순정 UI 없이 독립 복구를 입증하고 사용자 승인을 받는다. 처음에는 수동 AA와 소프트웨어 영상에서 USB·AOA·TLS, 첫 화면, 오디오, 후진 선점·복귀, 재연결·종료를 확인한다. VID1의 DMA·캐시·DPB·표면 확인과 800×480 성능은 실기 항목이다. [읽기 전용 벤치 절차](../safety/PHASE6_BENCH_TEST_GUIDE.md)
