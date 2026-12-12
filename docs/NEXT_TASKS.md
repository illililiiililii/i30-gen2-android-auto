# 다음 작업

2026-12-12 [역공학 재검증](testing/GD13MY_ASTRA_RECHECK.md) · **설치 HOLD**. 기존 FAT32 설치·복원 합격 취소. 별도 대조군에서 renew-27 적용·복원 후 USB 없는 메뉴 부팅 확인. 응급 복구 시 축소 지속. CE 57개 검사 통과, 독립 진입 미확인. VendorCo 읽기 불일치 재현. 진단본 배포 금지.

2026-12-12 [독립 감사](testing/GD13MY_ASTRA_AUDIT.md) · **실기·매체 기록 HOLD**. renew-27 보존. 기존 VendorCo 재독 불일치, 독립 진입 미확인, DiskA 축소 지속. CE 검사기와 AA 수정본은 시험 전용이다.

`renew-27` 실기 설치는 HOLD다. 해당 본체에서 승인된 독립 복구 입력과 복구 매체, 전원 차단 시 쓰기 내구성, 복원 뒤 콜드 부팅을 확인해야 한다. [장애 재시험과 남은 검증](testing/GD13MY_RENEW27_FAULT_RECHECK.md)

renew-27의 일반 OEM 적용과 순정 복원은 WinCE에서 확인했다. 개인 벤치의 실제 오디오·마이크, 상대폰 신뢰 등록과 물리 USB 승인, 본체 RTC·전원·저장장치·독립 복구 조건을 확인한다. 실제 본체 쓰기는 HOLD다. [최초 벤치 설치 안내](testing/GD13MY_FIRST_BENCH_INSTALL.md)

`renew-26` 실폰 시험에서 음악·안내 음성과 음성 인식을 추가 확인한다. 별도 후방 복귀 DLL은 실폰과 가상 후방 입력에서 검증했다. 이 DLL을 채택할 새 APP은 승인 신뢰 자료와 함께 확정한 뒤 최종 OEM으로 재검증한다. 같은 기존 APP의 60분 가상폰 시험과 FAT32 32KiB OEM 설치·순정 복원은 기존 결과를 재사용한다. 승인된 배포 신뢰 자료를 확인하기 전에는 물리 USB와 본체 쓰기를 보류한다. [실폰 시험 기록](testing/GD13MY_RENEW26_PHYSICAL_PHONE.md)

`renew-23`의 삼성폰 시험은 잠금 해제와 물리 케이블 재연결이 가능한 시점에 AOA·AAP부터 재개한다. 후방 해제 뒤 첫 새 영상, 장시간 영상과 실제 음악·안내·마이크, 수동 재실행을 같은 후보에서 확인한다. 기존 `/Temp` 조회 지점은 선택 글꼴 처리에 속한다. 설치 중 `/Temp`와 RAM 객체 저장소의 최고 점유를 확인하려면 설치 단계의 별도 연속 계측이 필요하다. 실기 설치는 HOLD다. [매체와 실기 승인 조건](testing/GD13MY_FINAL_INSTALL_SAFETY.md#renew-23의-실기-및-usb-준비-조건)

통합 홈에서 실폰 AA·Bluetooth 연결과 오디오 소유권, 실제 USB·iPod 재생 정보, DMB 방송 영상, 경로 안내 중 미리보기의 장시간 갱신을 확인한다. 실기 CPU·GPU·메모리 여유와 승인된 독립 복구는 현재 HOLD의 해제 조건이다. [통합 홈의 검증 범위](testing/GD13MY_NATIVE_HOME_TRIAL.md)

최신 APP의 순정 적용을 더 긴 한도에서 완료했고 두 FAT 뷰의 125개 파일을 대조했다. 적용 사본의 USB 없는 콜드 부팅과 홈을 확인했다. 일반 순정 복원은 공식 APP 쓰기 중 510초에 종료됐다. 다음 PC 검증은 보존한 설치 마커 사본에서 쓰기 진행을 계측하며 1,120초 한도로 복원을 완료하고, 두 FAT의 공식 119개 파일 및 USB 없는 순정 콜드 부팅을 확인한다. 홈 시작 설정의 전원 차단 뒤 유지와 USB의 곡 넘김은 별도 검증 항목이다. [최신 설치와 조작 근거](testing/GD13MY_HOME_CONTROLS.md)

새 후보의 미확인 연결·통화·방송·경로 상태와 게스트 메모리 피크는 [화면별 검증 기록](testing/GD13MY_NATIVE_FACES.md)에 따라 재현한다. 실기 설치는 HOLD다.

공통 네이비 디자인의 최종 해시로 OEM USB 설치·콜드 부팅·일반 순정 복원을 검증한다. [새 후보](testing/GD13MY_NATIVE_NAVY_LAYOUT.md#동의-버튼-계열의-공통-디자인)

볼륨·DMB 후속 후보의 새 해시로 전체 OEM USB 적용·일반 순정 복원을 검증한다. 실제 DMB 방송 잠금과 통화 음량은 실기 검증이 필요하다. [팝업 후속 후보](testing/GD13MY_NATIVE_NAVY_LAYOUT.md#볼륨음소거-팝업과-dmb-검색)

네이비 후속 APP의 전체 OEM 설치·USB 없는 콜드 부팅·일반 순정 복원을 검증한다. 순정 볼륨·음소거 오버레이의 그리기 경로를 확인한다. [후속 후보](testing/GD13MY_NATIVE_NAVY_LAYOUT.md#음향업데이트android-auto-화면-후속)

확정 네이비 APP의 새 해시로 OEM 전체 적용, USB 없는 콜드 부팅 및 일반 순정 복원을 검증한다. [최종 해시](testing/GD13MY_NATIVE_NAVY_LAYOUT.md#확정-디자인의-하위-화면-적용)

네이비 후보의 실기 화면 대비와 주·야간 밝기, 기존 AA 투사와 후방 선점은 승인된 벤치 테스트에서 확인한다. [네이비 후보](testing/GD13MY_NATIVE_NAVY.md)

후속 UI 후보는 실제 삼성폰의 정상 USB 모드에서 AOA 전환부터 새 TLS와 영상까지, 케이블 재연결과 세션 재실행까지 확인해야 한다. DMB 실제 채널·영상, Bluetooth 페어링, USB·AUX 미디어와 순정 음향·볼륨 팝업의 전체 상태 검증을 남긴다. [PC 화면별 검증](testing/GD13MY_REMAINING_UI.md)

실제 본체의 승인된 셸에서 읽기 전용 사전 검사를 실행하고 파티션 프로필·가용 공간, 남은 설치 마커와 UTC를 확인한다. 해당 본체의 PCB 리비전과 독립 서비스 진입을 입증하고, 순정 UI 없이 공식 복원과 USB 없는 콜드 부팅을 확인한다. 배포 APP의 상대폰 CA·핀은 승인된 등록 절차를 통해 별도로 해결한다. [실기 중단 기준](testing/GD13MY_FIELD_INSTALL_PREFLIGHT.md)

실기 설치는 승인된 독립 복구와 순정 콜드 부팅을 해당 본체에서 입증할 때까지 HOLD다. 초기 AA는 자동 시작 OFF와 GDI로 확인한 뒤 전원 전환, 후진 우선권, 순정 안내·AA 소유권과 USB 재열거를 검증한다. 별도 VID1 시험에서 DMA·캐시·DPB·표면 반환과 영상 지연을 계측한다. [우선순위와 검출 방법](safety/GD13MY_PRODUCT_FMEA.md)

실기 복구 검증은 본체 리비전에 맞는 GPIO1 입력 2의 배선과 승인된 TFAT16 서비스 절차부터 확인한다. 최초 AA 실기 시험은 자동 실행 OFF와 GDI로 시작하고, 표시권과 DMA·DPB 반환의 실기 근거를 확보한 뒤 가속을 비교한다. 실행 중 임의 예외를 격리할 별도 프로세스 경계는 순정 창과 입력·영상 소유권을 실기에서 확인해야 한다. [현재 근거와 한계](testing/GD13MY_NATIVE_AA_POLISH.md)

실물에서는 본체 부품 번호와 리비전부터 확인해 전장 회로도 및 하네스를 확정한다. 승인된 읽기 전용 서비스 진입과 복원 가능 범위를 확보할 때까지 설치는 HOLD다. 로더 대기 사본에 대한 PC 독립 복구와 최신 OEM 설치 기록은 [최종 설치 안전성](testing/GD13MY_FINAL_INSTALL_SAFETY.md)에 있다.

배포 우선순위는 같은 제품의 승인된 순정 UI 독립 셸 접근, 복구 매체 검증, USB 없는 순정 메뉴 콜드 부팅이다. 확인 후 VID1 DMA·캐시·DPB, 후방카메라 선점·복귀와 800×480 30 FPS 목표를 실기에서 측정한다. 관련 없는 가상 하드웨어 작업은 보류한다. [현재 배포 게이트](testing/GD13MY_DEPLOYMENT_RECOVERY_AND_VID1.md)

실폰이 연결된 환경에서 USB 재연결 뒤 PCM과 순정 안내의 동시 발생을 검증한다. 순정 외부 DSP의 실제 버튼음 파형은 확보 대기다. [가상폰과 PCM 시험 범위](testing/GD13MY_SECOND_SESSION_AUDIO.md)

순정 외부 오디오 DSP에서 버튼음·경고음의 파형을 확보하고, 실제 스마트폰의 USB 음악과 순정 안내 동시 출력을 확인한다. 순정 Bluetooth 페어링, GPS 위치 fix, DMB 전체 WinCE 채널은 실험 상태다. [최신 회귀 증거](testing/GD13MY_VIEWER_USABILITY_REGRESSION.md)

COM4 기동 뒤 순정 Bluetooth 앱의 완료 이벤트, DMB 튜너와 SPI 데이터 인계, GPS1의 실제 지도 fix를 조사한다. 후방 시험 영상과 가상 VID1의 LCD 출력이 확보됐으며 실폰과 실장치 상태 전환은 별도로 검증한다. [현재 증거](testing/GD13MY_AUTONOMOUS_STABILIZATION.md)

수정 DirectDraw 공급자의 실폰 WinUSB 출력, Trimble의 순정 GPS fix 조건, AA와 순정 안내의 실폰 동시 출력과 순정 버튼음·라디오·미디어를 검증한다. 순정 안내 WAV는 PC에서 확인했다. [이번 계측](testing/GD13MY_EMULATOR_HARDWARE_FIDELITY.md)

DirectDraw 6,900.566초의 USB 여섯 세션과 종료·재실행을 확인했다. 최신 하드웨어 변경을 포함한 10,800초 연속 시험이 남아 있다. [검증 기록](testing/GD13MY_AUTONOMOUS_STABILIZATION.md#통합-시험-실행) · [실행과 중지 조건](testing/GD13MY_FINAL_STABILITY.md#2026-12-09-무인-스트레스-준비)

순정 영상 후속은 승인된 관측 환경에서 실제 카메라 신호와 수신 가능한 DMB 서비스를 확보한 뒤 입력–표시 지연, 갱신 누락 및 선점·복귀를 계측한다. 실제 버튼의 MICOM 접점·해제와 AA 동시 사용도 하드웨어 검증 항목이다. [가상 시험 기준값](testing/GD13MY_NATIVE_VIDEO_INPUT_OBSERVATION.md)

가상 GD13MY의 WinCE 셸에서 USB의 별도 프로필 도구를 명시적으로 실행하고 순정 복구를 완료했다. 실기에서 동일 부품의 셸 진입과 승인된 도구 실행 여부, 옵션 설정 뒤 순정 복구 및 USB 없는 부팅을 서비스 절차로 확인한다. 정상 업데이트는 기존 TFAT16을 유지했고 반복 비상 복구는 한 섹터를 줄였다. [후속 검증](testing/GD13MY_TFAT16_SERVICE_FOLLOWUP.md)

PC에서는 `moviDisk\FATFS`에 `FormatFatVersion=16`을 공급하면 순정 USB 비상 복구와 콜드 부팅이 성립한다. 다음 실기 게이트는 순정 UI 없이 같은 저장소 프로필을 설정할 GD13MY용 승인된 서비스 진입점, 순정 매체 배치, 재부팅 후 로더·메뉴 확인이다. 이 작업에서는 실기 설치를 하지 않았다. [복구 재현과 실기 항목](testing/GD13MY_TFAT16_RECOVERY.md)

일반 APP 복귀는 정상 볼륨에서 공식 파일 확인과 OEM `[del]` 삭제 결과 확인을 각각 수행한다. 가속의 남은 실기 증거는 VID1의 DMA·캐시·DPB 반환과 카메라 선점 계측이다. [일반 OEM 적용과 복귀 시험](testing/GD13MY_OEM_RECOVERY_QUALIFICATION.md)

## 이전 항목

순정 BT에 연결된 실폰에서 음악의 A2DP 출력, HFP 통화, AA 음성 안내와 음성인식 라우팅을 각각 확인한다. 실차 가속 시험은 기존 설치 HOLD가 해결된 뒤 진행한다. [실폰 및 가속 확인 조건](testing/GD13MY_BT_COMPAT_RUNTIME_ACCEL.md)

Windows 뷰어에서 실폰 음악과 TMAP 안내 및 순정 안내를 각각 재생하고 DMA 완료·PCM 블록·Windows 출력 레벨을 비교한다. [오디오 재개 조건](testing/GD13MY_GUEST_AUDIO.md)

복구의 새 근거는 순정 도구가 실제로 생성한 동일 부품의 비상 파티션 배치 또는 승인된 서비스 복원 자료다. 확보되면 일반 루트 쓰기가 4113의 보호 구간과 겹치는지 확인하고 USB를 분리한 콜드 부팅에서 `Application`과 순정 UI를 확인한다. USB 장치 모드는 물리 포트 역할, 호스트 지원 및 승인된 접근을 각각 확인해야 한다. [검증된 쓰기 거부와 서비스 조건](testing/GD13MY_RECOVERY_WRITER_AND_VIDEO.md)

동일 부품의 비상 배치 또는 서비스 복원 수단이 확보되면 실제 Application 루트 경로 복원부터 검증한다. USB 기능 모듈 재고는 확인했으며 물리 진입과 승인된 접근은 미확인이다. [독립 복구 연구](testing/GD13MY_AUTONOMOUS_RECOVERY_RUNTIME.md#독립-복구)

복구는 DiskA 등록 이후의 루트 초기화와 순정 Application 경로 복원에 초점을 맞춘다. [정상 복구 재개 지점](testing/GD13MY_TFAT_LOADER_PATH.md#정상-복구-재개-지점)

새 USB 자체의 완전한 준비·인계 시험에는 기준 실행의 벽시계 소요를 반영한다. 실기 설치 재판정에는 순정 UI 없이 가능한 동일 부품 복원 또는 서비스 근거가 필요하다. [재검토 결과](testing/GD13MY_INDEPENDENT_OEM_FOLLOWUP.md)

복구의 다음 증거는 동일 부품의 실제 비상 배치와 UI 독립 복원·콜드 부팅 또는 모델별 서비스 복원 근거다. [재판정 범위](testing/GD13MY_INDEPENDENT_SAFETY.md)

실폰 시험은 해당 폰의 승인된 CA와 리프 핀이 등록된 뒤 TLS부터 이어간다. 복구는 해당 모델의 순정 비상 MBR 생성 경로를 확보한 뒤 파티션 시작·유형과 첫 마운트를 검증한다. 새 메뉴와 USB 무결성 증거는 최종 PC 후보에 있다. [재개 조건](testing/GD13MY_NATIVE_MENU_TLS_TFAT.md)

최신 USB의 OEM 검증·MICOM 인계, 다음 부팅의 APP 설치, USB 없는 순정 메뉴 진입을 확인했다. `SkipSector1`만으로는 복구 배치와 4113 거부가 바뀌지 않았다. 해당 기종의 공식 비상 매체와 진입 절차 또는 포맷터의 파티션 시작값을 설명할 새 근거가 들어오면 마운트 검증을 잇는다. 원시 근거는 `build/oem-neon-bt-qualification/`에 있다. [재개 지점](testing/GD13MY_OEM_RELEASE_CHECK.md)

단일 에뮬레이터의 1시간 가상폰과 최종 USB 무결성 검증을 마쳤다. 순정 설치기 UI의 재시작 준비, 물리 독립 복구 진입 및 실제 순정 콜드 부팅이 남아 있다. [통합 후보 검증](testing/GD13MY_NEON_BT_FINAL.md)

독립 복구는 기종용 공식 비상 매체와 진입 조건을 확보한 뒤 재생성 결과의 MBR·TFAT 배치 및 보호 구간 일치, 콜드 부팅을 확인한다. 실제 설치는 HOLD다. [복구 판정](testing/GD13MY_RECOVERY_RECHECK.md)

실기 오디오 계측은 순정 A2DP·HFP와 AA 화면의 동시 사용, 안내·음성인식 경로, BT 해제·USB 재연결 순서다. [확인 항목](testing/GD13MY_STOCK_BT_AUDIO.md)

순정 VID1 실험 후보의 실기 계측 범위는 성공 프레임, 타임아웃과 DMA·DPB 반환, WinCE의 캐시·화면 동작이다. 독립 복구가 검증될 때까지 실기 설치 HOLD를 유지한다. [실험 후보와 확인 범위](testing/GD13MY_VID1_EXPERIMENT.md)

DSP는 실제 공급자의 DMA 종료, 출력 CPU 가시성, DPB 참조 반환이 필요하다. 독립 복구는 최초 마운트의 MBR 분류와 루트 4113의 읽기·쓰기 경로를 추적한다. [재개 지점](testing/GD13MY_DSP_OWNERSHIP_TFAT.md)

순정 복구의 TFAT 커밋·마운트와 다음 부팅의 DiskA 이름부터 확인한다. 실기 설치 HOLD를 유지하며, DSP의 DMA 종료·CPU 캐시 가시성 및 실제 카메라 첫 화면은 별도 계측한다. [재개 지점](testing/GD13MY_ACCEL_RECOVERY_RESUME.md)

우선 과제는 해당 .061의 독립 복구 매체·진입 근거와 순정 119개 복원·재부팅의 입증이다. [차단점과 후속 계측](testing/GD13MY_FIRST_UNIT_GATE.md)

2026-12-06 이후에는 [최신 실기 판정 기준](testing/GD13MY_OEM_APP_AUDIO_BENCH.md#첫-실기-판정-기준)에 따라 .061 설치 완료, 쓰기 범위, 무응답 상태에서의 외부 복구, 승인된 일반 실폰 인증을 확인한다. 아래는 이전 작업 기록이다.

2026-12-06 순정 USB 설치 검증은 원래 UComH와 터치 보정이 포함된 OEM 시작 경로에서 재개한다. 이후 동일 버전, 실제 쓰기 범위와 중단 뒤 복구를 확인한다. DSP는 새 하드웨어 근거 확보 시 재개한다. [루트 인계](../AGENT_README.md#2026-12-06-musb-mode-1-rx와-순정-설치기-로드)

**우선 순위 변경(2026-11-29 사용자 지시):** 아래 기존 로드맵(순정 지도 자원, UYVY/DSP)보다 먼저 연결 안정화와 티맵 화면을 다룬다. 완료된 빌드·인증서 연구·오류 16 조사·과거 환경 복원은 반복하지 않는다. [작업 카드](testing/AARE_CONNECT_STABILITY_TASK.md), [검증 기록](testing/AARE_CONNECT_STABILITY_VERIFICATION_20261129.md).

1. **사용자 승인 대기**: 연결 안정화 이미지 `build/connect-stability-20261129/gd13my-connect-stability.img`로 실폰 재연결, 시동 OFF→ON, 앱 목록/터치, 후방카메라 시험을 진행할지 승인을 받는다. 승인 전에는 요청하지 않는다. 기존 성공 이미지와 상태 DB는 그대로 보존한다.
2. **티맵 증상 원인 확정**: 실폰/가상폰 같은 세션에서 discovery 지오메트리, `0x8009`/`0x800A` 트래픽, GD13MY 실제 safe area(픽셀), 터치 좌표 기준을 함께 캡처한다. 측정값이 나온 뒤에만 `--ui-config-content`/`--ui-config-stable` 인셋을 정하고 단일 변수 이미지로 재검증한다. 임의 좌표·DPI·인셋으로 해결을 보고하지 않는다. UiConfig 와이어 경로 자체는 이미 ARM/API와 가상폰에서 검증됐다.

기존 로드맵은 위 두 항목의 승인·측정 이후에 진행한다. 실제 차량 기록은 별도 안전 검증 전 금지한다.

**별도 실험 분기 대기(2026-11-29):** TLS 자격 증명 분리 Phase 1은 완료했고 Phase 2는 시작하지 않았다. `experiment/tls-credential-separation`에서 `tls_creds.h`에 자체 생성 더미 자격 증명을 채우고 로컬 시험 서버·mTLS 연결까지 검증하는 작업은 사용자 지시 후에만 진행한다. [Phase 1 상태와 인계](testing/TLS_CREDENTIAL_REFACTOR_STATUS.md).

1. 순정 WinCE에서 프로세스·스레드 CPU와 힙·핸들 계측을 확보한다. 같은 지도 상태에서 협력적 렌더링 일시 중지 후보를 찾은 뒤 A/B를 비교한다. 지도 종료 C는 독립 투사와 복구 계약이 확보되면 검토한다. [A 기준 및 의존성](testing/AARE_STOCK_RESOURCE_BASELINE.md)
2. HAL이 UYVY를 광고한다. 800×480 표면의 Create·Lock 결과와 Flip 완료, 후방카메라의 점유 반환을 실제 드라이버에서 확인한 뒤 선택형 출력에 연결한다. CE6 호출 계약과 실패 처리는 별도 명세를 따른다. [출력 근거 및 ARM 비교](testing/AARE_STOCK_RESOURCE_BASELINE.md#hal과-arm-성능-대조), [UYVY 구현 명세](android-auto/aare/UYVY_DIRECTDRAW_IMPLEMENTATION_SPEC.md)
3. 순정 H.264의 새 캡처 또는 모델이 확보되면 최종 DMB PTE, ARM 픽셀 가시성 및 타임아웃 뒤 DMA·DPB의 접근 종료를 확인한다. 이 조건이 충족되면 `ce_dsp_frame_lease`에 순정 이벤트를 연결하는 작업을 재개한다. [프레임 완료와 버퍼 반환](hardware/hardware-acceleration/GD13MY_H264_FRAME_CONTRACT.md)
4. 물리 USB에서는 새 폰의 AARE 및 등록 인증서 설정 후 첫 영상·터치·분리·재연결을 확인한다. 기존 AOA 상태로 시동할 때의 최초 타임아웃, 자동 실행 옵션 나머지 조합과 실기 카메라·비정상 종료 복구도 남아 있다. [기존 실폰 결과](testing/AARE_PHYSICAL_USB_RECOVERY.md)
5. 실차 설치 전에는 보드 식별, 쓰기 범위, 원본 백업, 독립 복구, 업데이트 실패를 별도 검증한다. [안전](safety/PHASE6_BRICK_RISK_ASSESSMENT.md)
6. AARE 1.6.0 설치는 완료됐다. 다음은 사용자가 스마트폰에서 앱을 열고 P12 가져오기와 수신기 지문 승인을 수행한 뒤 첫 영상·터치·분리·재연결을 확인하는 것이다. ADB 점유는 이미 해제했다. [설치 기록](android-auto/aare/AARE_APK_INSTALL_ATTEMPT.md)
7. 티맵 분할 화면은 가설만 정리됐다. AARE 1.6.0 기준 `0x8009`는 HU→phone request, `0x800A`는 phone→HU reply임을 확인했고 GD13MY에는 양쪽 경로가 없다. 원인 확정을 위해 discovery의 margin/density/UiConfig, `0x8009`/`0x800A` 트래픽, GD13MY 실제 safe area를 같은 세션에서 캡처한다. 임의 좌표·DPI·인셋 변경으로 해결을 보고하지 않는다. [방향 재확인](android-auto/aare/TMAP_DISPLAY_UPSTREAM_CROSSCHECK.md)

현재 P0는 진단 증거 수집까지 완료했다. AOA 2 후 bulk OUT AAP version request가 `[Errno 5]`로 실패하고 `AUTH_COMPLETE` 전에 멈춘 것은 v2/OAP 공통이다. 과거 수동 성공 이미지도 현재 폰/호스트에서 같은 지점에서 실패했다. 설치 APK filter, Android resolve 이벤트, accessory preference, CE→host USB 오류 경로, 과거 성공 이미지 인증 자료를 정리해 커밋한다. v2/OAP 과거 세션과 03:07 재실행 세션의 앱 소유권·FD 이벤트는 `UNKNOWN`이고, 02:34·02:35 완충 로그를 다른 세션에 확장하지 않는다. manufacturer 후보는 빌드만 하고 보류한다. 상위 수준 판단 전까지 새 firmware/APK 변형, 재연결 요청, 사용자 종료 창 재실행을 하지 않는다. Google AA 강제 종료·비활성화는 최종 흐름에 넣지 않는다. 그 전에는 P1·P2 실폰 캡처를 BLOCKED로 유지한다. [진단 근거](android-auto/aare/USB_OWNERSHIP_DIAGNOSIS_20261129.md#8-과거-성공-이미지를-현재-폰호스트에서-재실행), [자동 연결 작업 상태](android-auto/aare/AARE_AUTO_CONNECT_STATUS.md), [최신 추적](testing/AARE_PHYSICAL_USB_RECOVERY.md#2026-11-29-과거-수동-성공-이미지-재실행)

완료 판단은 재현 가능한 시험과 결과를 기준으로 한다. 미검증 항목은 통과 처리하지 않는다.

P0 실폰 연결 복구는 2026-11-29 11:38 세션에서 VERIFIED다. AAP Version Response, TLS 1.2 상호인증, `AUTH_COMPLETE`, 서비스 탐색, H.264 첫 프레임까지 확인했다. 복구 커밋과 AARE 전용 소스 정리 커밋을 분리해 푸시했다. 다음은 휴대전화 오류 화면 확인(필요 시 한 번), 입력 경로 결정적 로그 필요 여부 판단이다. CE 소스 정리 이후 이미지 재빌드와 실폰 재검증은 별도 승인 사항이다. 초기 cycle의 `native=121` 원인은 아직 UNKNOWN이며 B/C/D 변형을 실행하지 않는다. [바인딩 진단과 수정](testing/USB_WINUSB_INTERFACE_BINDING_FIX_20261129.md), [AARE 전용 정리](android-auto/aare/AARE_ONLY_RECEIVER_CLEANUP_20261129.md), [작업 카드](testing/AARE_REGRESSION_TASK.md).

AARE 전용 `2200e25` 재빌드와 신규 바이너리 기본 검증은 완료했고, 같은 이미지로 실폰 연결·첫 프레임까지 VERIFIED했다. Google AA `통신 오류 16`은 사용자 확인상 표시되지 않았다. 남은 실폰 항목은 사용자 범위 때문에 미확인: 앱 목록 터치, USB 분리→순정 복귀, 재연결, 시동 OFF→ON, 후방 기어 선점. 가상폰 자동 재연결은 PASS, 스트리밍/카메라는 하네스·셸 오류로 자동 판정 미확정이며 문서에 반영했다. [빌드·검증 기록](testing/AARE_ONLY_FIRMWARE_BUILD_VERIFICATION_20261129.md).
