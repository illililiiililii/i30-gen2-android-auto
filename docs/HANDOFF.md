# 최신 인계 진입점

2026-12-12 [역공학 재검증](testing/GD13MY_ASTRA_RECHECK.md) · **설치 HOLD**. 기존 FAT32 설치·복원 합격 취소. 별도 대조군에서 renew-27 적용·복원 후 USB 없는 메뉴 부팅 확인. 응급 복구 시 축소 지속. CE 57개 검사 통과, 독립 진입 미확인. VendorCo 읽기 불일치 재현. 진단본 배포 금지.

2026-12-12 [독립 감사](testing/GD13MY_ASTRA_AUDIT.md) · **실기·매체 기록 HOLD**. renew-27 보존. 기존 VendorCo 재독 불일치, 독립 진입 미확인, DiskA 축소 지속. CE 검사기와 AA 수정본은 시험 전용이다.

`renew-27`의 강제 복구 벤치는 `--recovery-preflight`로 고정된 구조의 USB 이미지를 검증할 수 있다. 사용 조건, 시험 기록, 미해결 실기 시작 경로는 [복구 사전 검사](testing/GD13MY_RENEW27_RECOVERY_PREFLIGHT.md)에 있다.

`renew-27` 유지. APP 부재 상태의 강제 복구 및 재시도 검증과 실기 진입 전 확인 사항은 [독립 복구 후속 기록](testing/GD13MY_RENEW27_RECOVERY_FOLLOWUP.md)에 있다.

`renew-27` 설치 중단 사본은 정상 UI에 진입하지 못했다. 같은 사본에서 가상 강제 복구로 공식 APP 119개를 복원하고 USB 없는 콜드 부팅을 확인했다. [시험 조건과 원시 기록 위치](testing/GD13MY_RENEW27_FAULT_RECHECK.md)

renew-27은 D:/GD13MY-Dev-Interim의 Workspace/work/renew-27-oem-preflight/USB에 있다. 설치·복원 저널, 실제 APP SHA-256과 세 매니페스트는 Reports/renew-27-*와 시험 폴더에 남겼다. 정확한 실폰 사본에는 APP 125개와 PC에서만 쓴 신뢰 자료 두 파일이 있다. [최신 인계](testing/GD13MY_RENEW27_BENCH.md)

보존한 renew-26 OEM 기준 설치본은 `Workspace/work/renew-26-oem-native/installed.img`다. 삼성폰 시험용 DiskA 사본의 파일 125개를 같은 APP에 대조했고, 로컬 상대폰 인증 자료 두 파일만 별도 적용했다. 시험 사본과 설치 매체는 각각의 해시를 유지한다. [실폰 시험 기록](testing/GD13MY_RENEW26_PHYSICAL_PHONE.md)

최신 D: 후보는 `renew-23`이다. 설치본은 `D:/GD13MY-Dev-Interim/Workspace/work/renew-23-oem-native/installed.img`다. `Ops/Start-Home-Trial.ps1 -Version 23 -OemInstalled`로 두 FAT의 APP를 대조하고 WinCE 한 개를 시작한다. [현재 인계](../AGENT_README.md) · [설치·복원 기록](testing/GD13MY_NATIVE_UI_RENEWAL.md#renew-23-oem-설치-일반-복원과-저장-공간)

홈 조작·미디어 개발 후보는 `build/native-home-controls-v3/app/GD13MY`다. 빌더는 `tools/build_gd13my_home_trial.py`를 사용한다. WinCE에서 전체 지도의 집 아이콘으로 홈을 연다. 실기 설치는 **HOLD**다. [후보와 검증](testing/GD13MY_HOME_CONTROLS.md)

통합 홈의 최신 PC 검증 후보는 `experiment/native-navy` 작업 트리의 `build/native-home-stable/app/GD13MY`다. 시험 FAT는 `D:/gd13my-h264-neon/build/gd13my-home-pc-trials/home-stable.img`에 둔다. 순정 화면을 띄운 뒤 현위치 지도 시계를 눌러 진입한다. 한 번에 게스트 하나, 순정 경고의 활성 확인, 실기 설치 HOLD를 적용한다. [APP 재현과 검증](testing/GD13MY_NATIVE_HOME_TRIAL.md)

정상 기준 PC 후보는 `experiment/native-navy` 작업 트리의 `build/native-faces-lcd/app/GD13MY`다. [기준 해시, 재생성 명령 및 WinCE 확인 범위](testing/GD13MY_NATIVE_FACES.md)

공통 버튼 디자인의 PC 후보는 `experiment/native-navy`의 `build/native-navy-consent-polished/app/GD13MY`에 있다. 기존 승인 후보는 별도로 보존한다. [공통 디자인과 검증](testing/GD13MY_NATIVE_NAVY_LAYOUT.md#동의-버튼-계열의-공통-디자인)

볼륨·DMB 후보는 `experiment/native-navy`의 `build/native-navy-details/app/GD13MY`에서 재개한다. 직전 CE UI 빌드와 기존 승인 후보는 별도 보관한다. [변경과 재현](testing/GD13MY_NATIVE_NAVY_LAYOUT.md#볼륨음소거-팝업과-dmb-검색)

음향·업데이트·Android Auto 네이비 후속 후보는 `experiment/native-navy`의 `build/native-navy-polish/app/GD13MY`에 있다. 이전 승인 후보와 복구 자료는 별도 보관한다. [변경과 재현](testing/GD13MY_NATIVE_NAVY_LAYOUT.md#음향업데이트android-auto-화면-후속)

확정 네이비 디자인은 `experiment/native-navy`의 `build/native-navy-approved-final/app/GD13MY`에서 재개한다. 기존 OEM 검증 후보와 자료는 별도로 보관한다. [새 후보 검증](testing/GD13MY_NATIVE_NAVY_LAYOUT.md#확정-디자인의-하위-화면-적용)

네이비 시각 자원 후보는 `experiment/native-navy`에서 재개한다. 기존 `797c6b0` APP과 작업 트리는 보존하고 별도 APP을 생성했다. [재현과 검사](testing/GD13MY_NATIVE_NAVY.md)

나머지 순정 UI 작업은 `experiment/native-ui-completion` 브랜치에서 재개한다. APP 아카이브는 `build/gd13my-ui-native-completion-hold-final/app/GD13MY`에 있다. 이 채팅의 `work/gd13my-ui-remainder/release-4/`에는 44개 OEM USB와 검증 결과를 보관한다. PC 실폰 시험 이미지는 배포 APP과 별도로 유지한다. [빌드와 근거](testing/GD13MY_REMAINING_UI.md)

읽기 전용 WinCE 사전 검사 EXE는 `build/gd13my-field-preflight-6aee-lcd/`에 있다. 영상 계측 전용 ARM 빌드는 `build/gd13my-6aee-final-field-diagnostic/`에 있으며 동결 배포본과 별도로 보관했다. 로컬 `work/gd13my-field-6aee/`에는 OEM 준비·적용의 FAT 최대 사용량과 폐기용 공간 부족·단편화 시험이 있다. [용량·TLS·실기 게이트](testing/GD13MY_FIELD_INSTALL_PREFLIGHT.md)

`build/gd13my-product-final-hold/`의 OEM USB와 `build/gd13my-launcher-assets/product-efa20d46/`의 런처 사본은 [매니페스트 해시](testing/GD13MY_PRODUCT_AND_LAUNCHER.md#최신-app의-가속과-12프레임-회귀)로 식별한다. Windows 바탕화면의 GD13MY WinCE 런처는 로컬 승인 프로필을 확인한다. 이 채팅의 `work/gd13my-product-3072108/`에 엄격 TLS 실폰 로그, 가상폰 PCM·LCD 기록과 신설 OEM 시험 저널이 있다. [차량 FMEA](safety/GD13MY_PRODUCT_FMEA.md)

AA 화면, ARM 빌드, 후보 APP과 WinCE 검증 기록은 이 채팅의 로컬 `work/gd13my-native-ui/`에 있다. 후보와 이전 125개 사이의 변경 범위, 해시와 복구 GPIO 근거는 [AA 화면과 복구 신호](testing/GD13MY_NATIVE_AA_POLISH.md)에 기록했다.

최신 후보의 새 준비·적용 기록, 설치 중단 상태의 섹터 저널, 프로세스 생성 후 대기 중인 로더의 복구 증거는 이 채팅 로컬 `work/gd13my-final-install-6424de7/`에 있다. [최종 설치 안전성](testing/GD13MY_FINAL_INSTALL_SAFETY.md)에 매체 해시와 실기 전제 조건을 기록했다.

`build/gd13my-deployment-hold-818d/`에 일반 OEM 설치 패키지와 ARM 검사 결과를 보관했다. 독립 TFAT16 USB의 로컬 위치, 파일별 읽기 검사, 실기 서비스 진입점과 VID1의 남은 검증은 [배포 후보와 독립 복구](testing/GD13MY_DEPLOYMENT_RECOVERY_AND_VID1.md)에서 재개한다.

두 번째 USB 세션의 오디오 회귀 재현과 WAV는 `build/gd13my-autonomous-stability/second-aa-session/`에 보관했다. 가상폰 시험기의 후방 타이밍, 포트별 큐 초기화, 효과음 경계는 [AA 재연결과 오디오 안정화](testing/GD13MY_SECOND_SESSION_AUDIO.md)에 기록했다.

MICOM 음소거와 AV 우선 진입 회귀는 `tools/gd13my_mmio.py`, `tools/gd13my_guest_audio.py`, `tools/view_gd13my.py`에서 재개한다. PC 전용 VID1 오버레이의 정리 경계와 실제 Windows 조작 기록도 함께 보관했다. [조작과 회귀 기록](testing/GD13MY_VIEWER_USABILITY_REGRESSION.md)

가상 WinCE VID1의 호스트 디코드, 순정 후방 CCDC·DISPC, COM4 기동 및 반복 TFAT16 감사 결과는 `build/gd13my-autonomous-stability/`와 C: 로컬 시험 폴더에서 재개한다. [구간별 검증](testing/GD13MY_AUTONOMOUS_STABILIZATION.md)

DirectDraw LCD 복구와 PC 전용 WGL·영상 디코드, I2C 시계, NMEA, PCM 시험의 인자와 근거를 기록했다. `build/gd13my-ddraw-key-provider/`에 별도 SDK 공급자를 보관한다. 실폰 APP과 설정 기준점 및 시험 캡처는 C:의 로컬 작업 폴더에 있다. [에뮬레이터 시험](testing/GD13MY_EMULATOR_HARDWARE_FIDELITY.md)

`build/gd13my-final-polish/`에 새 CE 빌드, APP·복원 검증, 가상폰 시험 및 장시간 시험용 상세 UART 비활성 빌드를 보관했다. [최종 안정성 점검](testing/GD13MY_FINAL_STABILITY.md)

`build/gd13my-native-observation/`에 30초 영상 검사, 가상 후진 타이밍, 순정 MICOM 입력 재생과 백엔드 ARM 시험을 보관했다. [계측 및 재현](testing/GD13MY_NATIVE_VIDEO_INPUT_OBSERVATION.md)

`build/gd13my-tfat16-followup/`에 WinCE 셸 경유 복구, 반복 복구의 길이 감소, 일반 APP 재적용, 메뉴 장애 격리 검증을 보관했다. 기존 `build/gd13my-final-recovery` 성공 저널을 유지한다. [후속 증거와 실행 절차](testing/GD13MY_TFAT16_SERVICE_FOLLOWUP.md)

`build/gd13my-final-recovery/`의 `fat16-stock-profile`과 `cold-stock-profile`에서 실제 WinCE 레지스트리 경로, 공식 119개 및 콜드 부팅을 재개할 수 있다. `app`은 직전 125개 후보에서 내비 EXE만 변경했다. 실제 설치는 HOLD다. [최신 증거](testing/GD13MY_TFAT16_RECOVERY.md)

`build/gd13my-recovery-qualification/`에 최신 후보의 OEM 검사·인계·적용·콜드 부팅, 여섯 파일을 삭제한 순정 복귀, .061 FAT 프로필과 고정 클러스터 선택 증거가 있다. [순정 포맷과 설치·복귀 결과](testing/GD13MY_OEM_RECOVERY_QUALIFICATION.md)

`build/gd13my-accel-recovery-focus/`에 최신 별도 APP, OEM USB 변경 블록, ARM 가속 시험, 64 MHz 가상 후방카메라 시험과 PC 설치·콜드 부팅 증거가 있다. `qualification-summary.json`에 일반 순정 APP 복귀와 잔존 파일 수를 포함했다. TFAT 조건은 `tfat-native-sweep.json`, FAT 판별 대조는 `tfat-detector-sweep.json`에서 재개한다. 실기 HOLD다. [검증 및 다음 조건](testing/GD13MY_ACCEL_RECOVERY_FOCUS.md)

순정 BT 호환과 런타임 가속은 `build/gd13my-bt-runtime/`에 있다. 이전 후보와 동일한 WinCE에서 선택별 검증을 재개할 수 있다. [설정 및 시험](testing/GD13MY_BT_COMPAT_RUNTIME_ACCEL.md)

가상 WinCE 오디오의 DMA 추적, 실폰 UART 및 Windows 출력 집계는 `build/gd13my-guest-audio/`에 있다. [오디오 경로와 시험](testing/GD13MY_GUEST_AUDIO.md)

`build/gd13my-recovery-writer-and-video/`에 USB DLL만 바뀐 별도 APP 125개, 순정 APP 검증, 64 MHz 헤드리스 시험과 DiskA 쓰기 추적을 보관한다. TFAT부터 다시 조사할 때는 `application-entry-audit.json`과 `allocator-boundaries.jsonl`을 연다. [재현 범위와 보류 근거](testing/GD13MY_RECOVERY_WRITER_AND_VIDEO.md)

`build/gd13my-autonomous-recovery-and-runtime/`에 새 APP, 선택형 DSP, 메모리 대조 및 64 MHz 헤드리스 결과가 있다. 전체 설치 USB는 이전 검증본을 보존한다. [이번 수정과 검증](testing/GD13MY_AUTONOMOUS_RECOVERY_RUNTIME.md)

비상 복구의 DiskA 등록 핸들과 순정 로더 조회 실패를 `build/gd13my-tfat-mount-triage/`에 저장했다. [재현과 판정](testing/GD13MY_TFAT_LOADER_PATH.md)

`build/independent-safety-oem/qualification-summary.json`에 매체, 직접 준비의 한도, 적용·콜드 부팅, 자원 및 여유 공간을 저장했다. [설치 증거와 경계](testing/GD13MY_INDEPENDENT_OEM_FOLLOWUP.md)

최신 기본 APP과 별도 DSP 빌드의 시험은 `build/independent-safety-review/`에 있다. 전체 설치 USB는 기존 검증본을 보존했다. [변경과 검증 범위](testing/GD13MY_INDEPENDENT_SAFETY.md)

최신 PC 후보 `build/gd13my-native-press-final/`에 순정 누름 화면과 입력 검증, APP 아카이브, OEM USB 이미지와 재고를 보관한다. 승인된 휴대폰 신뢰와 독립 순정 복구의 재개 지점은 [최신 시험 결과](testing/GD13MY_NATIVE_MENU_TLS_TFAT.md)에 있다.

일반 OEM 설치 체크포인트와 독립 복구 결과, USB 구성 및 실기 보류 사유는 [최신 설치·복구 판정](testing/GD13MY_OEM_RELEASE_CHECK.md)에 있다. 다음 실행은 `build/oem-neon-bt-qualification/advance-status.jsonl`과 단계별 감사 결과부터 확인한다.

`build/gd13my-neon-bt-integrated/`가 순정 BT와 선택형 가속의 통합 후보다. 매체 감사, 새 진단 필드 및 실기 HOLD 조건은 [최종 검증](testing/GD13MY_NEON_BT_FINAL.md)에 있다.

최신 통합 후보는 `build/gd13my-final-integrated/`다. 가상폰 결과, 진단 파일 경로, 매체 재고 및 실기 체크리스트는 [통합 시험](testing/GD13MY_INTEGRATION_QUALIFICATION.md)에 있다. 실기 설치 HOLD를 유지한다.

순정 블루투스 우선·AA USB 오디오 선택은 `build/stock-bt-audio-candidate/`의 별도 APP 후보에 있다. [설정·오디오 경로](testing/GD13MY_STOCK_BT_AUDIO.md)

순정 VID1 DSP·NEON UYVY 후보는 `build/stock-vid1-final-candidate/`다. 순정 UI·오디오를 포함한 가상 시험과 후보의 실기 한계는 [최신 인계](testing/GD13MY_VID1_EXPERIMENT.md)에 있다.

기존 GDI·NEON 후보를 보존했다. 순정 DSP 종료 근거와 TFAT 루트 섹터 누락은 [최신 시험](testing/GD13MY_DSP_OWNERSHIP_TFAT.md)에서 이어간다.

기존 GDI 후보와 USB는 `build/oem-first-gdi/`, 별도 NEON 125개 후보는 `build/accel-opt-candidate/`다. 순정 복구가 콜드 부팅을 통과하지 못해 실기 HOLD다. [최신 복구·가속 증거](testing/GD13MY_ACCEL_RECOVERY_RESUME.md)

첫 실기 후보 인계는 [GDI 후보, 동일 클록 비교, 설치·복구 게이트](testing/GD13MY_FIRST_UNIT_GATE.md)에서 재개한다.

[APP 전용 벤치 후보·오디오 선점·외부 복구 검증](testing/GD13MY_OEM_APP_AUDIO_BENCH.md)이 최신 인계다. 아래는 이전 단계의 근거다.

최신 결과는 [MUSB Mode 1 RX와 순정 OEM 설치기 로드](../AGENT_README.md#2026-12-06-musb-mode-1-rx와-순정-설치기-로드)에 있다. [스칼라 h264bsd 소프트웨어 후보](hardware/hardware-acceleration/CE_DDRAW_OUTPUT.md#dsp-없이-쓸-소프트웨어-후보)와 [OEM 안전 판정](OpenCode-search/installation-recovery/07_RISKS_UNKNOWNS_AND_NEXT.md#2026-12-06-재입수-원본과-app-후보-판정)을 확인한다.

순정 지도 리소스 및 영상 경로 조사는 [A 기준 계측과 후속 분석 위치](testing/AARE_STOCK_RESOURCE_BASELINE.md)부터 확인한다. 내장 DSP 이미지와 H.264 디블록 코드, 순정 응답 수집 절차는 [DSP 펌웨어 판별](hardware/hardware-acceleration/GD13MY_DSP_PAYLOAD.md)에 있다. UYVY 스테이징과 BGRA 폴백을 ARM에서 대조했다. 실제 오버레이 수명과 카메라 인계는 미검증이다. 기본 CE 바이너리는 기존 P0 복구 이미지와 동일해 물리 USB 대기 뷰어는 현재 이미지로 유지한다. AARE 1.6.0 APK는 2026-11-28에 실폰 설치 성공을 확인했다. 과거 성공 이미지의 인증서 세트는 로컬 `build/aare-tools/identity`와 파일 단위 SHA-256이 일치함을 확인했고 내용이나 개인키는 전송하지 않았다. [설치 기록](android-auto/aare/AARE_APK_INSTALL_ATTEMPT.md)

1. [PROJECT_STATUS](PROJECT_STATUS.md)와 [NEXT_TASKS](NEXT_TASKS.md)를 읽는다.
2. 현재 git status 및 최신 커밋을 확인한다. v8 실폰 시험은 `f004f6f` 소스와 기존 v8 이미지를 사용했다. [실폰 재연결 시험](testing/AARE_PHYSICAL_USB_RECOVERY.md)
3. P0 시험 이미지는 `build/p0-usb-repro/recovery-build/gd13my-aa-autostart-p0.img`다. 별도 DiskA 상태 파일을 사용한다. 2026-11-28 재실행 로그는 `build/p0-usb-repro/live-fresh-agent/gd13my-window-20261128-235207-387221.*`이며 AOA 2 후 첫 AAP 버전 요청이 USB I/O 오류로 실패했다. 폰에는 Google Android Auto의 `통신 오류 16`이 표시됐다. v2/OAP 후보도 같은 지점에서 실패했고, v2/OAP 세션의 앱 소유권은 `UNKNOWN`이다. 2026-11-29에는 과거 수동 성공 이미지도 현재 폰/호스트에서 같은 `[Errno 5]`로 실패했다. 설치 APK filter, Android resolve 이벤트, 저장 preference, CE→host 오류 경로와 과거 성공 이미지 인증 자료 진단을 정리했다. manufacturer 후보는 보류 중이다. OAP/manufacturer viewer는 종료했지만 03:07에 시작한 성공 이미지 viewer는 증거 수집 후에도 남겨 두었다. 사용자가 직접 닫은 창을 재실행하지 않고 재연결도 요청하지 않는다. 실패 후 ADB는 device를 보지 못해 새 로그 덤프는 없다. 구현 방향은 상위 판단을 기다린다. [진단 근거](android-auto/aare/USB_OWNERSHIP_DIAGNOSIS_20261129.md#8-과거-성공-이미지를-현재-폰호스트에서-재실행), [자동 연결 작업 상태](android-auto/aare/AARE_AUTO_CONNECT_STATUS.md), [실행 명령과 인증 절차](android-auto/aare/FINAL_HANDOFF.md), [최신 추적](testing/AARE_PHYSICAL_USB_RECOVERY.md#2026-11-29-과거-수동-성공-이미지-재실행)
4. 성능·DSP·GPU 작업: [가속 인계](hardware/hardware-acceleration/FINAL_HANDOFF.md).
5. 새 환경의 로컬 입력과 과거 재현 명령: [기존 세션 인계](archive/SESSION_HANDOFF.md). 상태 설명은 역사적 기록이다.

TLS 자격 증명 분리 Phase 1은 `experiment/tls-credential-separation`에서 완료했다. 기본 AARE 인증·USB·영상 경로는 그대로이고, 로컬 mTLS 프로필은 빌드 옵션과 헤더 계약만 분리했다. 자격 증명 생성과 시험 프로필 mTLS 연결은 하지 않았다. 코드 `5c21644`, 인계 기록 `f7fdfc6`. Phase 2 시작 전에 [TLS 리팩터 상태](testing/TLS_CREDENTIAL_REFACTOR_STATUS.md)를 먼저 읽는다.

6. 후속 기술 조사 및 시험 산출물 (2026-11-27):
   - 작업 A: [순정 DSP 인터페이스 증거](hardware/hardware-acceleration/DSP_INTERFACE_EVIDENCE.md)
   - 작업 B: [AARE 영상 처리 파이프라인 인벤토리](android-auto/aare/VIDEO_PIPELINE_INVENTORY.md)
   - 작업 C: [에뮬레이터 성능 반복 벤치마크](testing/EMULATOR_REPEATED_BENCHMARK.md)
   - 작업 D: [티맵 분할 화면 증거 자료](android-auto/aare/TMAP_DISPLAY_EVIDENCE.md)
   - 작업 E: [AARE 자동 실행 검증 보고서](testing/AARE_AUTOSTART_VALIDATION.md)
   - 작업 F: [AARE H.264 디코더 최적화 결과](android-auto/aare/H264_OPTIMIZATION_RESULTS.md): 내부 함수 프로파일, codegen 비교, opt-in fast-copy. 기본 배포 경로는 그대로 BGRA/ARMv4T이며 NEON과 Cortex-A8은 실험용이다.
7. 신규 조사·인계 (2026-11-28):
   - [AARE 자동 연결 및 USB 안정성](android-auto/aare/AARE_AUTO_CONNECT_STATUS.md): `feature/aare-auto-connect`의 증거·빌드 옵션·실폰 대기 작업. 기본 AOA 신원은 그대로이고 `2.0` version 후보는 opt-in.
   - [AARE 1.6.0 설치 기록](android-auto/aare/AARE_APK_INSTALL_ATTEMPT.md): 최초 `unauthorized`, 사용자 승인 후 `adb install -r` 성공, 패키지/버전/실행 액티비티 확인, ADB 점유 해제 완료.
   - [티맵 분할 화면 Upstream 재대조](android-auto/aare/TMAP_DISPLAY_UPSTREAM_CROSSCHECK.md): GD13MY는 margin/insets/ui_config 미전송, `0x8009`를 거부하고 세션 종료. 원인은 미검증. 6절에서 AARE 1.6.0의 `0x8009` HU→phone / `0x800A` phone→HU 방향과 GD13MY의 양방향 경로 부재, 회귀시험 결과(관련 39개·전체 98개 통과)를 확인했다. 에뮬레이터 미실행으로 라이브 캡처는 BLOCKED.
   - [UYVY DirectDraw 구현 명세](android-auto/aare/UYVY_DIRECTDRAW_IMPLEMENTATION_SPEC.md): CE6 API 계약, 호출 순서, 실패 처리, 활성화 전 검증 게이트. 기본 경로는 변경하지 않음.

원본 로그와 빌드 이미지는 로컬에 있을 수 있다. 원격에서 존재를 가정하지 않는다. 기존 실행 세션을 확인하고 필요한 경우에만 재부팅한다. 완료 후 최신 시험 이미지를 사용자에게 제공할 때 실폰 연결 가능한 상태와 실행 모드를 명시한다.

2026-11-29 11:38 실폰 복구 VERIFIED: 63 B AOA 구성의 AOA/ADB WinUSB interface가 libusb에서 모두 interface 0으로 매핑되던 문제를 `src/i30_receiver/usb_winusb.py`와 `usb_pc.py`의 Windows 한정 직접 AOA 핸들로 수정했다. `build/winusb-fix-20261129/live2/gd13my-window-20261129-113840-713932.*`에서 AAP Version Response, TLS 1.2 상호인증, `AUTH_COMPLETE`, 서비스 탐색, H.264 첫 프레임을 확인했다. state DB hash는 baseline과 동일하고 세션은 종료했다. 복구 커밋 `876f3c6`과 AARE 전용 소스 정리 커밋을 분리해 푸시했다. 정리 커밋은 기존 v8 DLL로 TLS 회귀를 통과했고 인증서·이미지·winusb-direct는 변경하지 않았다. [진단과 수정](testing/USB_WINUSB_INTERFACE_BINDING_FIX_20261129.md), [AARE 전용 정리](android-auto/aare/AARE_ONLY_RECEIVER_CLEANUP_20261129.md), [작업 카드](testing/AARE_REGRESSION_TASK.md).

2026-11-29 연결 안정화·티맵 작업 인계: 사용자 지시가 기존 로드맵보다 우선한다. 작업 카드는 [AARE_CONNECT_STABILITY_TASK](testing/AARE_CONNECT_STABILITY_TASK.md), 전체 결과는 [검증 기록](testing/AARE_CONNECT_STABILITY_VERIFICATION_20261129.md)이다. 기준 성공 이미지 `build/aare-only-v8-rebuild/gd13my-aare-only.img`(`4c79b496…`)와 인증서·AOA 식별자·winusb-direct는 그대로다. 별도 이미지는 `build/connect-stability-20261129/`(`52fe4ab1…`)와 `build/uiconfig-experiment-20261129/`(`fc09556b…`)에 있다. 호스트는 비정상 투사 해제 시 세션당 최대 3회 재연결, 게스트는 남은 드라이버 등록 키를 재사용한다. UiConfig는 옵티인이며 인셋 0이라 티맵 증상 해결은 미검증이다. 단위 114개·ARM/API·가상폰 재연결(재인증+ACK) 통과. 실폰 재연결·시동·터치·후방카메라는 사용자 승인 대기이며, 승인 전 요청하거나 사용자가 닫은 창을 다시 열지 않는다.

2026-11-29 AARE 전용 재빌드 인계: 신규 바이너리와 이미지는 `build/aare-only-v8-rebuild/`, 해시·명령·결과는 [빌드·검증 기록](testing/AARE_ONLY_FIRMWARE_BUILD_VERIFICATION_20261129.md)에 있다. 신규 바이너리 ARM/API 8/8, 단위 36/36 통과. 실폰 뷰어는 새 이미지와 별도 상태 DB `live-aare-only-final.sqlite3`로 1800초 실행 후 정상 종료했고 `gd13my-window-20261129-135100-529015.*`에서 `transport=winusb-direct`, AAP Version Response, TLS 1.2 상호인증, `AUTH_COMPLETE`, 서비스 탐색, H.264 첫 프레임까지 확인했다. 사용자가 화면에서 확인한 Google AA `통신 오류 16`은 `표시되지 않음`이다(도구 관측 아님, 의미 UNKNOWN). 사용자가 요청 범위를 `연결/영상만`으로 제한해 터치·분리·재연결·시동 재시작·후방카메라는 미확인이다. 하네스 수정(`tools/emulate_ce_usb.py`, `tools/verify_gd13my_virtual_phone.py`)만 로컬에 남아 있고 제품 코드·인증서·AOA 식별자는 변경하지 않았다. 가상폰 자동 재연결은 PASS, 스트리밍/카메라는 제품 로그만 관측하고 자동 판정은 하네스·셸 오류로 미확정이다. 문서 확정 후 커밋·푸시한다. 사용자가 닫은 창은 재실행하지 않는다.
