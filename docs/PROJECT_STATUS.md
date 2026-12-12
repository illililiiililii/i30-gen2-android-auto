# 현재 프로젝트 상태

2026-12-12 [역공학 재검증](testing/GD13MY_ASTRA_RECHECK.md) · **설치 HOLD**. 기존 FAT32 설치·복원 합격 취소. 별도 대조군에서 renew-27 적용·복원 후 USB 없는 메뉴 부팅 확인. 응급 복구 시 축소 지속. CE 57개 검사 통과, 독립 진입 미확인. VendorCo 읽기 불일치 재현. 진단본 배포 금지.

2026-12-12 [독립 감사](testing/GD13MY_ASTRA_AUDIT.md) · **실기·매체 기록 HOLD**. renew-27 보존. 기존 VendorCo 재독 불일치, 독립 진입 미확인, DiskA 축소 지속. CE 검사기와 AA 수정본은 시험 전용이다.

## renew-27 설치 장애 재시험

APP 적용 중단과 USB 읽기 오류를 WinCE에서 재현했다. 설치 준비 중 DiskA3에 신규 캐시와 로그가 기록됐고 APP 적용 단계의 변경은 DiskA에 한정됐다. [장애 재시험](testing/GD13MY_RENEW27_FAULT_RECHECK.md)

renew-27의 47ecf8a 후방 복귀 수정 두 파일은 최종 벤치 APP에서 확인했다. 새 OEM 설치, 공식 복원, USB 없는 두 콜드 부팅을 WinCE에서 검증했다. 개인 본체에 대한 쓰기와 승인된 USB 제작은 HOLD 상태다. [최신 해시와 결과](testing/GD13MY_RENEW27_BENCH.md)

`renew-26`의 .061 OEM 설치와 공식 순정 복원은 FAT32 32KiB 가상 매체에서 통과했다. 삼성폰은 기존 로컬 신뢰 자료에서 30분 연속 영상과 TMAP 경로·터치를 확인했다. 별도 DLL 수정 사본은 가상 후방 해제 뒤 실폰의 투사 복귀를 두 번 검증했다. 배포 인증 자료와 실제 오디오·마이크, 수정 사본의 OEM 시험이 남아 물리 USB 제작 및 실제 본체 쓰기는 HOLD다. [renew-26 검증](testing/GD13MY_RENEW26_PHYSICAL_PHONE.md)

`renew-23`의 .061 WinCE에서 지도용 홈 아이콘의 TPEG 화면 겹침을 수정했다. TPEG 복귀, 지도·홈 반복, OEM APP 125개 적용, 공식 119개 복원과 개조 파일 6개 삭제, 두 USB 없는 콜드 부팅을 확인했다. 실폰 재연결과 실제 본체의 독립 복구가 남아 실기 설치 및 물리 USB 제작은 HOLD다. [최신 검증](testing/GD13MY_NATIVE_UI_RENEWAL.md#renew-23-oem-설치-일반-복원과-저장-공간)

통합 홈 PC 후보에 지도 집 아이콘, 순정 마이 메뉴, 시작 화면 선택, 소스별 미디어 표시와 조작을 추가했다. 최신 PC 빌드는 `build/native-home-controls-v3/app/GD13MY`다. 순정 설치기로 APP 본 적용을 완료했고 두 FAT에서 125개 파일과 USB 없는 콜드 부팅을 확인했다. 순정 복원은 공식 APP 쓰기 중 시간 제한에 닿았다. 실기 설치는 **HOLD**다. [조작·미디어 검증](testing/GD13MY_HOME_CONTROLS.md)

통합 홈 PC 시험에서 살아 있는 순정 지도와 AV 소스, 순정 라디오 명령, 후방 우선권과 지도 복귀를 확인했다. 주소 검색과 네 개 내비 설정 탭, FM·AM 프리셋의 실제 컨트롤을 재배치했다. 정상 기준은 `0e72c4f`다. 실제 본체 설치는 **HOLD**다. [WinCE 화면 및 APP 검증](testing/GD13MY_NATIVE_HOME_TRIAL.md)

메뉴·검색·지도 조작부와 AV·전화 상태를 개선한 PC 후보의 APP 125개 및 ARM CRC 검증을 마쳤다. [화면별 결과](testing/GD13MY_NATIVE_FACES.md)

동의 버튼의 색과 테두리를 순정과 Android Auto의 공통 조작 스타일로 적용했다. 8KiB 클러스터 할당 증가 없이 PC 확인용 APP을 갱신했다. [검증과 해시](testing/GD13MY_NATIVE_NAVY_LAYOUT.md#동의-버튼-계열의-공통-디자인)

순정 볼륨과 음소거 팝업, 음향 방향 화살표와 DMB 검색 화면에 확정 네이비 디자인을 이어서 적용했다. APP 설치 후 용량은 직전과 같다. [검증과 해시](testing/GD13MY_NATIVE_NAVY_LAYOUT.md#볼륨음소거-팝업과-dmb-검색)

순정 음향·USB 업데이트와 Android Auto 대기·설정 화면에 확정 네이비 디자인을 적용했다. 후속 APP의 ARM CRC를 검증했고 실기 설치는 **HOLD**다. [검증과 해시](testing/GD13MY_NATIVE_NAVY_LAYOUT.md#음향업데이트android-auto-화면-후속)

승인된 네이비 UI를 순정 하위 메뉴에 적용한 APP을 별도로 빌드했다. WinCE에서 동의 버튼의 10px 상향과 터치, APP 125개 및 ARM CRC를 확인했다. 실기 설치는 **HOLD**다. [확정 디자인](testing/GD13MY_NATIVE_NAVY_LAYOUT.md#확정-디자인의-하위-화면-적용)

네이비 스킨은 `797c6b0`을 기준으로 분기한 시각 자원 후보다. 최종 APP 125개의 PC OEM 적용 및 USB 없는 콜드 부팅과 공식 119개 PC 복원을 확인했다. [자원 범위와 검증](testing/GD13MY_NATIVE_NAVY.md)

`4d83c63` 후속 PC 후보에서 목적지 3열 그리드, 지도 주·야간 조작, 주소 입력, 경로 정보, 내비 설정, FM1, DMB, iPod 대기와 부팅 경고를 작업했다. 목적지 순정 이벤트 8개의 위치·크기를 읽어 대조했다. APP 파일의 설치 사용량은 기존 후보와 같고 최종 후보로 OEM 적용과 순정 복원 콜드 부팅을 확인했다. 삼성폰 AOA 연결 뒤 AAP에서 응답이 없어 실폰 검증은 미완료다. 실기 설치는 **HOLD**다. [후속 후보와 화면별 검증](testing/GD13MY_REMAINING_UI.md)

`6aee528`의 APP은 동결됐다. DiskA 적용 최대 167,013,888바이트를 .061 WinCE에서 계측하고 공간 부족 오류 112와 마커 잔류를 확인했다. 읽기 전용 WinCE 진단과 별도 가속 계측 빌드를 준비했다. 실제 독립 복구 및 배포 TLS 자격 미확보로 설치는 **HOLD**다. [실기 사전 검사와 계측](testing/GD13MY_FIELD_INSTALL_PREFLIGHT.md)

`3072108`에서 엄격 TLS를 유지한 삼성폰 재연결과 AA 종료 뒤 수동 재실행을 확인했다. Windows 런처를 추가하고 800×480 UI를 정리했다. 최신 APP에서는 VID1 packed UYVY가 지원되는 DirectDraw 공급자로 전달된다. 12프레임 가상폰에서 LCD·PCM·카메라·재실행·자원 반환을 확인했다. 실기 설치는 **HOLD**다. [증거 수준과 배포 매체](testing/GD13MY_PRODUCT_AND_LAUNCHER.md)

최종 APP 125개를 새로운 OEM 준비 단계부터 적용했다. 공식 119개와 개조 파일 제거 6개를 일반 복원에서 확인했고 두 구성 모두 USB 없이 PC WinCE 순정 메뉴를 표시했다. [최종 OEM 설치와 복원](testing/GD13MY_PRODUCT_AND_LAUNCHER.md#최종-app의-oem-설치)

.061 후보의 AA 설정과 연결 화면을 800×480 한글 UI로 정리하고, 수동 초기화 실패 시 USB 스레드를 반환하고 순정 화면 복귀를 안내한다. 새 후보의 APP 125개와 ARM 설치기 CRC를 검증했다. ROM에서 강제 복구 GPIO와 MICOM UART의 분리를 확인했다. 실기 설치는 **HOLD**다. [AA 화면과 강제 복구 신호](testing/GD13MY_NATIVE_AA_POLISH.md)

최신 APP 125개를 새 OEM 업데이트 세션으로 적용한 뒤 USB 없는 순정 메뉴를 재현했다. 정상적으로 생성된 뒤 멈춘 로더의 PC 사본은 강제 부팅과 USB 후삽입으로 공식 119개를 복구했다. 실제 부품의 서비스 진입과 전원·하네스 근거가 남아 설치는 **HOLD**다. [최종 설치 안전성](testing/GD13MY_FINAL_INSTALL_SAFETY.md)

.061 일반 OEM 설치와 독립 TFAT16 복구를 별도의 로컬 USB 파일 세트로 검증했다. 설치 중단 사본에서 외부 USB의 순정 비상 복구, 공식 119개, USB 없는 가상 콜드 부팅의 순정 메뉴를 확인했다. 새 배포용 ARM DLL의 VID1 표시 실패와 핸들 종료 실패를 시험했다. 승인된 실기 독립 복구가 아직 입증되지 않아 설치는 **HOLD**다. [매체와 검증 범위](testing/GD13MY_DEPLOYMENT_RECOVERY_AND_VID1.md)

가상폰의 두 번째 USB 세션과 수동 재실행에서 영상과 비무음 PCM을 확인했다. DirectDraw는 후진 상태에서 USB를 분리·재연결한 뒤 영상과 McBSP PCM을 복원했다. PC 뷰어의 DMA 취소와 가상 MICOM 효과음 회귀를 확인했다. [AA 재연결과 오디오 안정화](testing/GD13MY_SECOND_SESSION_AUDIO.md)

Windows 뷰어에서 MICOM이 순정 앱에 초기 음소거로 응답하던 결함을 수정했다. 순정 미디어와 PC 믹서 음소거, 내비와 미디어 볼륨, 실험 장치 상태를 구분한다. AV 우선 부팅 뒤 순정 지도 진입도 감지한다. [실제 조작과 기능별 현황](testing/GD13MY_VIEWER_USABILITY_REGRESSION.md)

PC용 순정 DMB I2C1 검색, SPI3 DMA 모델과 순정 ARM TS 파서를 분리 검증했다. D3D11VA는 WinCE VID1과 순정 ARM DMB 영상 계약에서 확인했고, 호스트 LCD의 불투명 키 합성을 개선했다. 가상 라디오와 GNB 기동·GPS1 펄스를 뷰어에서 제어할 수 있다. [관측 범위](testing/GD13MY_AUTONOMOUS_STABILIZATION.md)

가상 WinCE VID1 호출 두 세션에서 D3D11VA 출력 40프레임과 최종 LCD 갱신을 확인했다. 순정 CCDC 버퍼와 DISPC를 거친 후방 카운트다운, COM4 기동 및 MICOM 버튼음 요청도 확인했다. 실기 설치 HOLD를 유지한다. [PC 안정화 시험](testing/GD13MY_AUTONOMOUS_STABILIZATION.md)

PC 뷰어의 VID2 합성과 실험 DirectDraw 공급자의 순정 GFX 키 페인트를 고쳤다. 최종 LCD, GDI 폴백, NEON과 실험 DSP의 소프트웨어 복귀를 검증했다. 가상 I2C2 시계의 순정 읽기가 성공했고 호스트 WGL·D3D11VA·DXVA2 선택 경로를 확인했다. [검증과 경계](testing/GD13MY_EMULATOR_HARDWARE_FIDELITY.md)

AA 오디오 STOP의 리스 반환, Windows AOA 재시도 한도, 뷰어 프레임 대기와 DiskA3 설정 저장을 개선했다. 실기 설치는 HOLD이며, 최신 APP과 순정 복원은 PC에서 무결성을 확인했다. [검증 및 장시간 시험 준비](testing/GD13MY_FINAL_STABILITY.md)

순정 영상·입력 계측 도구를 추가했다. 후방 경로는 PC 원시 표시와 WinCE 포커스 전환을, DMB 경로는 H.264 참조 프레임과 순정 앱의 튜너 검출 및 표면 인계 경계를 관측했다. 실제 장치의 영상 성능과 설치 판정은 기존 검증 조건을 따른다. [계측 결과](testing/GD13MY_NATIVE_VIDEO_INPUT_OBSERVATION.md)

손상된 사본에서 ROM의 WinCE 셸로 진입해 외부 USB의 별도 도구로 `FormatFatVersion=16`을 설정하고, 순정 `AVNRecovery.exe`로 복구했다. 공식 119개와 USB 없는 순정 부팅을 확인했다. 일반 APP 적용은 TFAT16을 유지했다. 실기 서비스 경로의 승인 및 동작은 추가 증거가 필요해 HOLD다. [후속 검증](testing/GD13MY_TFAT16_SERVICE_FOLLOWUP.md)

이전 복구 실패 이미지에서 외부 USB와 순정 설치기로 TFAT16 복구, 공식 APP 119개 및 USB 없는 콜드 부팅 순정 메뉴를 확인했다. PC 시험은 WinCE의 실제 레지스트리 API로 `moviDisk\FATFS`의 FAT 형식을 설정했다. 동일 설정을 실기 비상 진입 전에 공급할 승인된 서비스 경로는 미확인이라 설치는 HOLD다. 새 PC 후보는 자동 시작 설정 없이 순정 메뉴를 사용할 때 Android Auto DLL을 로드하지 않는다. [최신 재현과 판정](testing/GD13MY_TFAT16_RECOVERY.md)

현재 가속 후보의 최신 USB OEM 전체 설치와 콜드 부팅을 가상 WinCE에서 확인했다. 일반 순정 APP 복귀 뒤 OEM 삭제를 시험해 119개 공식 파일과 잔존 0개, USB 없는 순정 메뉴를 확인했다. 비상 FAT32 포맷은 16 KiB 조회값을 전달받고도 .061 고정 표에서 8 KiB를 골랐다. 독립 복구는 미입증이고 실기 설치는 HOLD다. [최신 설치·복구 검증](testing/GD13MY_OEM_RECOVERY_QUALIFICATION.md)

별도 가속 후보의 OEM APP 125개 적용과 USB 없는 가상 콜드 부팅 순정 메뉴를 확인했다. 정상 볼륨에서 공식 APP 119개 복귀와 콜드 부팅도 통과했고 후보 전용 파일 6개가 남았다. DirectDraw는 점유 후 GDI와 재시도를 구분하며, 실험 VID1은 지원 범위 밖 H.264 헤더를 h264bsd로 넘긴다. TFAT 16 KiB 조건은 순정 ARM FAT 감지와 4113 충돌 회피 조건을 통과했다. 이를 적용하는 승인된 비상 경로와 독립 복구는 미확인이고 실기 설치는 HOLD다. [현재 후보와 검증 한계](testing/GD13MY_ACCEL_RECOVERY_FOCUS.md)

순정 BT 우선으로 USB 채널 4·5와 영상을 함께 협상하는 경로를 가상 WinCE에서 통과했다. 소프트웨어 기본 가속 선택을 순정 AA 설정에 추가했고 실기 설치 HOLD를 유지한다. [시험 범위](testing/GD13MY_BT_COMPAT_RUNTIME_ACCEL.md)

Windows 뷰어는 순정 .061 드라이버가 승인한 WaveOut PCM을 기본 재생 장치에 출력하며 PC 음량·음소거를 제공한다. [지원 형식과 시험 범위](testing/GD13MY_GUEST_AUDIO.md)

가상 순정 비상 복구에서 `Application` 루트 엔트리를 포함한 상대 LBA 4113 쓰기가 드라이버에서 거부되는 것을 직접 확인했다. USB 장치 모드와 RAPI의 ROM 구성은 확인됐고 포트·권한·복구 가능성은 미확인이다. 별도 APP 125개 후보의 영상 수신 복사와 읽기 기한 진단을 개선해 가상 WinCE 및 순정 APP 검증을 통과했다. 실기 HOLD다. [직접 원인 및 신규 후보](testing/GD13MY_RECOVERY_WRITER_AND_VIDEO.md)

기본 GDI 후보의 영상 수신 예약과 ZLP 처리를 개선해 별도 APP을 만들었다. ARM 동일 첫 프레임에서 살아 있는 할당 요청 합계 최대치가 5,247,508 → 3,166,738바이트였다. [성능과 가상 WinCE 증거](testing/GD13MY_AUTONOMOUS_RECOVERY_RUNTIME.md)

비상 복구 이미지의 DiskA 등록은 성공했다. 루트에서 Application이 열리지 않아 순정 로더 조회가 실패한다. [ARM·WinCE 비교](testing/GD13MY_TFAT_LOADER_PATH.md)

독립 검토 수정본의 USB 44개, 기존 인계 상태에서의 순정 APP 적용 125개 및 USB 없는 콜드 부팅 순정 메뉴를 확인했다. 새 USB 자체의 처음부터 끝까지 이어진 WinCE 준비·인계는 미완료다. [현재 OEM 후보와 검증](testing/GD13MY_INDEPENDENT_OEM_FOLLOWUP.md)

기본 APP의 USB 처리와 별도 DSP의 할당 길이 검사를 수정하고 PC에서 검증했다. 공식 119개와 최신 125개의 차이 및 실기 HOLD 근거는 [독립 안전성 검토](testing/GD13MY_INDEPENDENT_SAFETY.md)에 있다.

최신 PC 후보 `build/gd13my-native-press-final/`의 APP 125개 및 OEM USB 44개를 검증했다. 순정 WinCE에서 Android Auto의 누름 강조와 취소·실행을 확인했다. 현재 폰의 승인된 신뢰 CA와 핀은 미확보다. 순정 포맷터의 고정 정렬과 기존 MBR 배치가 상대 LBA 4113을 만드는 과정은 확인했고, 독립 복구의 콜드 부팅은 미해결이라 실기 HOLD다. [최신 검증](testing/GD13MY_NATIVE_MENU_TLS_TFAT.md)

최신 APP 125개 후보의 일반 OEM 설치와 USB 없는 가상 콜드 부팅을 확인했다. 비상 복구 파티션 시작 1과 순정 드라이버 보호 구간이 어긋나고, ARM·MMC 대조로 상대 LBA 4113의 거부 위치를 분리했다. 공식 외부 복구 후 DiskA 마운트 실패가 재현돼 실제 기기 설치는 HOLD다. [OEM 설치·복구 점검](testing/GD13MY_OEM_RELEASE_CHECK.md)

별도 순정 BT·가속 통합 후보는 `build/gd13my-neon-bt-integrated/`다. 옵션형 NEON BGRA 및 DirectDraw NEON UYVY와 표시 드롭·USB 로그를 포함했다. 외부 USB 복구의 순정 콜드 부팅이 실패해 실기 HOLD를 유지한다. [최신 통합 검증](testing/GD13MY_NEON_BT_FINAL.md)

`build/gd13my-final-integrated/`에 GDI·순정 BT 기본, AA USB 선택 및 선택형 DiskA3 진단을 포함한 별도 APP 125개와 USB 44개를 보관한다. 순정 DiskA의 비상 재생성 뒤 루트 4113이 드라이버의 고정 보호 범위에 걸리므로 실기 HOLD다. [통합 검증](testing/GD13MY_INTEGRATION_QUALIFICATION.md) · [복구 재검증](testing/GD13MY_RECOVERY_RECHECK.md)

순정 BT 우선과 선택형 AA USB 오디오를 별도 125개 후보에 적용했다. 기존 가속 후보를 보존했고 실기 HOLD다. [오디오 검증](testing/GD13MY_STOCK_BT_AUDIO.md)

순정 VID1을 실제 호출하는 선택형 DSP·NEON UYVY 후보 125개를 별도로 제작했다. ARM 환경에서 호출과 폴백을 검증했다. 실기 HOLD. [실험 후보](testing/GD13MY_VID1_EXPERIMENT.md)

DSP 버퍼와 DPB 종료 계약은 ARM 대역에서 검증했다. 기존 GDI·NEON 후보를 보존했고, DiskA 복구는 루트 섹터 4113 누락을 확인한 상태다. 실기 HOLD. [최신 결과](testing/GD13MY_DSP_OWNERSHIP_TFAT.md)

독립 복구 시험에서 순정 APP 119개의 내용은 일치했지만 USB 없는 콜드 부팅에 실패했다. 별도 125개 NEON 후보의 GDI·DirectDraw 가상 시험과 DMA 버퍼 계약을 확인했다. [가속·복구 판정](testing/GD13MY_ACCEL_RECOVERY_RESUME.md)

첫 실기 GDI 기본 후보, OEM 설치 및 순정 UI 독립 복구 결과는 [최신 판정](testing/GD13MY_FIRST_UNIT_GATE.md)에 있다. 실기 HOLD.

2026-12-06 APP 전용 벤치 후보와 오디오 선점 시험 결과는 [최신 통합 검증](testing/GD13MY_OEM_APP_AUDIO_BENCH.md)에 있다. 실기 설치는 HOLD다.

2026-12-06 순정 WinCE에서 USB MUSB Mode 1 RX를 완료해 OEM 설치기 시작을 확인했다. 전체 OEM 설치와 123개 APP 후보의 실기 판정은 HOLD다. [루트 인계](../AGENT_README.md#2026-12-06-musb-mode-1-rx와-순정-설치기-로드). 아래 표는 2026-11-29 당시 상태다.

v8 게스트 자동 실행은 `b912009`에서 추가됐다. 실폰 USB 시험의 소스 기준은 `f004f6f`다.

대상: GD13MY.KOR.SOP.00.061, Windows CE 6.0 ARM. 정확한 SoC SKU 및 실기 클럭은 미확인. 목표는 순정 내비 내부의 USB AARE 투사이며 호스트는 에뮬레이션 및 USB 전달만 담당한다.

| 항목 | 확인 수준 | 근거 |
|---|---|---|
| 순정 지도 부팅 | 에뮬레이터 | [최신 인계](android-auto/aare/FINAL_HANDOFF.md) |
| AARE 800×480 영상·앱 목록 터치 | 이전 실폰+에뮬레이터 | [실폰 기록](android-auto/aare/REAL_PHONE_TEST_RESULTS.md) |
| AARE 1.6.0 APK 실폰 설치 | VERIFIED. 최초 ADB `unauthorized`, 사용자 승인 후 `adb install -r` Success. `net.prototux.aare` 1.6.0 / versionCode 10600, 실행 액티비티 확인. 앱 실행·USB/TLS는 미검증 | [설치 기록](android-auto/aare/AARE_APK_INSTALL_ATTEMPT.md) |
| USB 자동 실행·부팅 연결 대기 | ARM/API 및 v8 가상폰 첫 프레임 | [진행 기록](android-auto/aare/PROGRESS.md) |
| v8 실폰 자동 연결·재연결 | 두 옵션 ON에서 AOA 2, AAP 1.7, 상호 TLS, 첫 프레임, 터치, 순정 지도 복귀 및 재연결 확인. 새 USB DLL은 버전 OUT 실패 주입 뒤 실제 폰 재연결 및 첫 프레임까지 확인했다. 기존 AOA를 유지한 재시동의 첫 OUT 타임아웃은 남아 있다 | [실폰 재연결 시험](testing/AARE_PHYSICAL_USB_RECOVERY.md) |
| 회귀시험 | Python 98개 실행·환경 조건 1개 건너뜀, 관련 4모듈 39개 통과. ARM USB/TLS/투사 fixture 통과 | [실폰 재연결 시험](testing/AARE_PHYSICAL_USB_RECOVERY.md), [UI config 방향 재확인](android-auto/aare/TMAP_DISPLAY_UPSTREAM_CROSSCHECK.md) |
| GPU | WGL 선택 경로; readback 때문에 GDI 기본 유지 | [실지도 벤치](hardware/hardware-acceleration/REAL_MAP_BENCHMARK.md) |
| GPTimer | 전체 guest 처리량 +7.7%, 지도 구간 +0.9%; 체감 개선 미입증 | [실지도 벤치](hardware/hardware-acceleration/REAL_MAP_BENCHMARK.md) |
| 순정 지도 리소스 | 지도와 투사 창은 기존 구조에서 같은 프로세스에 의존한다. 가상폰 투사 구간 지도 swap/복사 0~6회, GPS 재설정 로그 지속, 분리 후 순정 메뉴 응답 확인 | [A 기준 측정](testing/AARE_STOCK_RESOURCE_BASELINE.md) |
| 순정 영상 출력 | 순정 HAL의 UYVY 광고 확인, ARM 메모리 video push 504.58 → 292.90 ms, 실제 표면 조건·후방 점유 미검증 | [영상 출력](testing/AARE_STOCK_RESOURCE_BASELINE.md#순정-영상-출력) |
| UYVY DirectDraw 명세 | CE6 API/호출 계약과 실패 처리 정리. 구현 전, 기본 BGRA/GDI 유지. 활성화 전 caps·CreateSurface·Lock pitch·Flip·카메라 인계 검증 필요 | [구현 명세](android-auto/aare/UYVY_DIRECTDRAW_IMPLEMENTATION_SPEC.md) |
| DSP | DECINIT·DECODE의 556B 입력과 4B 상태, 내장 DSP 실행 이미지와 H.264 디블록 코드 확인. 디코더 등록·기능 비트와 실제 지원은 판별 불가 | [펌웨어 판별](hardware/hardware-acceleration/GD13MY_DSP_PAYLOAD.md) |
| 영상 파이프라인 | 8단계 인벤토리 정리(USB-TLS-AAP-H264-색변환-복사-출력), BGRA 변환 병목 식별 | [파이프라인](android-auto/aare/VIDEO_PIPELINE_INVENTORY.md) |
| H.264 디코더 최적화 | ARM fixture에서 fast-copy 후보 반복 개선 확인, 실기 미검증으로 opt-in 유지; codegen/NEON 기본값 변경 없음 | [최적화 결과](android-auto/aare/H264_OPTIMIZATION_RESULTS.md) |
| 자동 실행 옵션별 실폰 동작 | 두 옵션 ON 검증. USB만 ON, 부팅만 ON, 모두 OFF, 후방카메라 선점 및 비정상 종료 복구 미검증. 약 2초 자동 동의는 v8에 없음 | [실폰 재연결 시험](testing/AARE_PHYSICAL_USB_RECOVERY.md) |
| 티맵 분할 | VideoConfiguration/Insets(미제공) 대조 완료. AARE 1.6.0 기준 `0x8009`는 HU→phone, `0x800A`는 phone→HU로 확인. GD13MY는 margin/insets/ui_config 미전송, 두 경로 모두 미구현, 수신한 `0x8009`는 거부 후 세션 종료. 증상 원인은 UNKNOWN | [티맵 증거](android-auto/aare/TMAP_DISPLAY_EVIDENCE.md), [방향 재확인](android-auto/aare/TMAP_DISPLAY_UPSTREAM_CROSSCHECK.md) |
| 실차 ±5% | 실측 기준 없음 | [가속 인계](hardware/hardware-acceleration/FINAL_HANDOFF.md) |
| 실차 설치 | 승인되지 않음; 복구 경로와 실제 MUSB 동작 미검증 | [실기 점검](android-auto/aare/HARDWARE_READINESS.md), [위험 평가](safety/PHASE6_BRICK_RISK_ASSESSMENT.md) |

이전 순정 Google Android Auto 신뢰 실패와 AARE 등록 인증서 성공은 다른 경로다. 실폰+에뮬레이터 성공은 실차 성공이 아니다. 기존 HARDWARE_READINESS의 자동 연결 설명은 v8 이전 상태이며 최신 자동 실행 상태는 PROGRESS와 FINAL_HANDOFF를 따른다.

2026-11-28 23:52부터 P0 복구 이미지 뷰어에서 AOA 2 전환까지 확인했으나 첫 AAP 버전 요청이 USB I/O 오류로 실패해 `AUTH_COMPLETE` 이전에 멈췄다. 사용자는 폰에서 Google Android Auto의 `통신 오류 16` 화면을 확인했다. v2/OAP 후보도 같은 지점에서 실패했고, 현재 완충 Android 로그에서는 AARE 액티비티가 accessory 이벤트를 받았지만 Google AA는 첫 activity를 띄우지 못했다. v2/OAP 과거 세션의 앱 소유권은 여전히 `UNKNOWN`이다. 2026-11-29에는 과거 수동 성공 이미지도 현재 폰/호스트에서 같은 bulk OUT `[Errno 5]`로 실패했다. Authenticity 자료 차이로 설명되지 않고, 현재 폰/호스트 USB 환경과 재열거 후 descriptor 상태가 남은 차이다. 이 재실행 세션의 AARE/FD 이벤트는 ADB가 device를 보지 못해 `UNKNOWN`이다. 설치 APK filter, 저장 preference, CE→host 오류 경로, 과거 성공 이미지 인증 자료를 진단해 커밋했으며 구현 방향은 상위 판단을 기다린다. manufacturer 후보는 보류하고 재연결·반복 조작을 요청하지 않는다. Google AA 강제 종료·비활성화는 최종 흐름에 포함하지 않는다. [진단 근거](android-auto/aare/USB_OWNERSHIP_DIAGNOSIS_20261129.md#8-과거-성공-이미지를-현재-폰호스트에서-재실행), [자동 연결 작업 상태](android-auto/aare/AARE_AUTO_CONNECT_STATUS.md), [최신 실폰 추적](testing/AARE_PHYSICAL_USB_RECOVERY.md#2026-11-29-과거-수동-성공-이미지-재실행)

사용자 보고: 티맵 분할 화면 차량 아이콘 위치 및 속도계 이상, 체감 성능 부족. 원인 및 수정 여부는 미검증. [다음 작업](NEXT_TASKS.md).

AARE 전용 정리는 복구 커밋과 분리된 소스 정리로 적용했다. Google AA 앱 제어 분기는 코드에 없었고, 레거시 `i30-ca`/`i30-client` 인증 선택기와 순정 메뉴 CA gate, 상태 문구 분기를 제거했다. 검증된 실폰 이미지와 인증서는 재빌드·변경하지 않았다. [AARE 전용 정리](android-auto/aare/AARE_ONLY_RECEIVER_CLEANUP_20261129.md).

2026-11-29 11:21에는 63 B AOA 구성의 두 WinUSB interface가 libusb에서 모두 interface 0으로 매핑되어 ADB 핸들이 AOA bulk에 쓰인 것이 확인됐다. 호스트 전송 어댑터에 AOA 경로 직접 WinUSB 핸들을 적용했고, 11:38 재연결 세션에서 `transport=winusb-direct`로 AAP Version Response → TLS 1.2 상호인증 → `AUTH_COMPLETE` → 서비스 탐색 → H.264 첫 프레임까지 실폰 복구를 VERIFIED했다. 초기 cycle의 `native=121`은 후속 증상이며 단일 폰 측 원인으로 확정하지 않는다. state DB hash는 baseline과 동일했다. [바인딩 진단과 수정](testing/USB_WINUSB_INTERFACE_BINDING_FIX_20261129.md), [작업 카드](testing/AARE_REGRESSION_TASK.md).

2026-11-29 AARE 전용 `2200e25` 재빌드: 신규 `i30usb.dll`/`i30nav.dll`/`i30aa.exe`와 v8 자동 실행 설정 이미지 `build/aare-only-v8-rebuild/gd13my-aare-only.img`를 만들었다. 신규 바이너리 대상 ARM/API 8/8, 단위 36/36 통과. 같은 이미지와 별도 상태 DB로 실폰 뷰어를 실행해 `transport=winusb-direct`, AAP Version Response, TLS 1.2 상호인증, `AUTH_COMPLETE`, 서비스 탐색, H.264 첫 프레임까지 VERIFIED했다. 사용자가 화면에서 확인한 Google AA `통신 오류 16`은 `표시되지 않음`이지만 오류 의미 자체는 UNKNOWN이다. 터치·분리·재연결·시동 재시작·후방카메라는 이번 사용자 범위에서 제외해 미확인이다. [빌드·검증 기록](testing/AARE_ONLY_FIRMWARE_BUILD_VERIFICATION_20261129.md), [작업 카드](testing/AARE_BUILD_TASK.md).

2026-11-29 연결 안정화 후속: 사용자가 기존 인계보다 우선해 지정한 순서(연결 끊김/재연결 개선 → 티맵 화면)로 작업했다. 호스트는 비정상 투사 해제 마커에서 가상 케이블을 세션당 최대 3회 재연결하고, 게스트는 비정상 종료가 남긴 드라이버 등록 키를 재사용하도록 수정했다. 가상폰 재연결 판정에 재인증·재연결 ACK를 포함했다. 기존 성공 이미지는 보존하고 `build/connect-stability-20261129/`와 `build/uiconfig-experiment-20261129/`에 별도 이미지를 만들었다. 단위 114개, ARM/API, 가상폰 재연결(재인증+ACK 포함)이 통과했다. UiConfig는 옵티인 와이어 경로만 이식했고 인셋은 0이며, 실폰 safe area 미측정이라 티맵 증상 해결은 주장하지 않는다. 실폰 재연결·시동·터치·후방카메라는 사용자 승인 대기다. [검증 기록](testing/AARE_CONNECT_STABILITY_VERIFICATION_20261129.md), [작업 카드](testing/AARE_CONNECT_STABILITY_TASK.md).

2026-11-29 TLS 자격 증명 분리 Phase 1: 별도 worktree의 `experiment/tls-credential-separation`에서 로컬 mTLS 시험 프로필만 코드·빌드 옵션으로 분리했다. 기본 AARE 인증 정책과 USB/AOA/AAP/영상 경로는 변경하지 않았고, 자격 증명 생성과 시험 프로필 mTLS 연결은 하지 않았다. 코드 커밋 `5c21644`, 인계 기록 커밋 `f7fdfc6`. 기본 ARM 빌드, 단위 114개(실패 0, skipped 11), ARM/API·정상 TLS·잘못된 pin/인증서 거부·서비스 탐색·영상 회귀가 통과했다. [Phase 1 상태와 Phase 2 인계](testing/TLS_CREDENTIAL_REFACTOR_STATUS.md).
