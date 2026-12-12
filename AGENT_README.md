# GD13MY Android Auto 에이전트 인계

2026-12-12 [역공학 재검증](docs/testing/GD13MY_ASTRA_RECHECK.md) · **설치 HOLD**. 기존 FAT32 설치·복원 합격 취소. 별도 대조군에서 renew-27 적용·복원 후 USB 없는 메뉴 부팅 확인. 응급 복구 시 축소 지속. CE 57개 검사 통과, 독립 진입 미확인. VendorCo 읽기 불일치 재현. 진단본 배포 금지.

2026-12-12 [독립 감사](docs/testing/GD13MY_ASTRA_AUDIT.md) · **실기·매체 기록 HOLD**. renew-27 보존. 기존 VendorCo 재독 불일치, 독립 진입 미확인, DiskA 축소 지속. CE 검사기와 AA 수정본은 시험 전용이다.

## renew-27 개인 본체 시험 후보

WinCE 벤치의 `--recovery-preflight`는 손상된 매체와 다른 모델을 게스트 시작 전에 거부한다. 실기 자동 기동과 DiskA 길이 보존은 미해결이므로 `renew-27`과 HOLD를 유지한다. [사전 검사 및 파티션 재생성](docs/testing/GD13MY_RENEW27_RECOVERY_PREFLIGHT.md)

손상된 비상 복구 매체는 순정 설치기의 오류 반환 전에도 DiskA에 기록됐다. 자동 복구는 승인 조건을 충족하지 못해 `renew-27`과 실기 HOLD를 유지한다. [손상 매체와 DiskA 재생성 시험](docs/testing/GD13MY_RENEW27_AUTOMATIC_RECOVERY_GATE.md)

USB 읽기 실패와 FAT 차이 사본의 강제 복구를 확인했다. APP 전체 누락 사본에서 중단한 비상 복구의 재시도도 공식 APP 119개를 복원했다. 실제 강제 진입 절차는 미확인으로 설치는 HOLD다. [독립 복구 후속 검증](docs/testing/GD13MY_RENEW27_RECOVERY_FOLLOWUP.md)

APP 적용 중단 사본은 로더 생성 뒤 시스템 장애 상태에 머물렀다. USB 읽기 오류에서도 부분 기록이 남았다. 실기 설치는 HOLD다. [장애 주입·보호 영역·복구 재개 기록](docs/testing/GD13MY_RENEW27_FAULT_RECHECK.md)

로컬 신뢰 자료로 케이블 조작 없이 실제 삼성폰을 두 번 연결하고, 가상 후방 해제 뒤 같은 TLS 세션의 새 영상을 확인했다. 재생 지연과 WaveOut의 음악 PCM 미수신이 남았다. 소프트웨어 USB 분리 직후의 자동 전환은 미확인이며, 순정 현위치 입력 후에는 표시권이 돌아왔다. [실폰 음향·복귀 결과](docs/testing/GD13MY_RENEW27_BENCH.md#새-실폰-재시험)

## renew-26 통합 홈 기준과 이전 시험

`renew-26` OEM 설치본의 삼성폰 시험에서 로컬 CA·핀을 적용해 AOA 2, AAP 1.7, TLS 1.2, 서비스 검색, 800×480 투사와 TMAP 터치를 확인했다. 가상 후방 화면은 정상 선점했으나 해제 후 기존 투사가 종료됐다. 케이블을 유지한 수동 재실행은 TLS 응답 대기에서 멈췄고 물리 재연결로 복구했다. 제공된 공개 인증서는 기존 수신기 인증서와 일치했으며 상대 CA와 핀은 제공 자료에 없었다. 배포 승인은 확인되지 않아 물리 USB와 본체 쓰기는 HOLD다. [실폰과 인증 자료 검증](docs/testing/GD13MY_RENEW26_PHYSICAL_PHONE.md)

같은 `renew-26` 실폰 연결에서 1,801.256초 동안 GDI 영상이 유지됐고 TMAP 경로를 시작하고 종료했다. DirectDraw UYVY와 VID1 요청 후 소프트웨어 폴백을 실폰에서 확인했다. WinCE는 NEON 능력을 보고하지 않아 CPU 가속 선택에서 소프트웨어로 표시했다. 기존 승인을 받은 ADB의 일시 USB 모드 변경으로 케이블을 뽑지 않고 재인증했다. 별도 DLL 수정 사본에서 가상 후방 선점 뒤 같은 삼성폰 세션의 새 영상이 두 번 돌아왔다. 기존 OEM APP에는 적용하지 않았다. [연속 시험·가속·후방 복귀](docs/testing/GD13MY_RENEW26_PHYSICAL_PHONE.md)

`renew-26`의 .061 WinCE에서 방향·축척 패널, 모젠 TPEG 메뉴, 지도 복귀를 확인했다. TPEG 버튼 테두리를 통과하던 지도 픽셀은 불투명한 네이비 가장자리로 가렸다. `renew-23` 대비 APP 설치 할당량은 같고 압축 페이로드는 95,244B 줄었다. 32KiB FAT32 가상 USB로 OEM 설치, 공식 APP 119개 복원과 각각의 USB 없는 콜드 부팅을 마쳤다. 승인된 배포용 상대폰 CA와 인증서 핀이 없어 물리 USB와 실기 쓰기는 **HOLD**다. [화면과 삼성폰 시험](docs/testing/GD13MY_NATIVE_UI_RENEWAL.md#renew-26의-지도-보조-패널과-모젠-tpeg) · [최신 OEM 결과](docs/testing/GD13MY_NATIVE_UI_RENEWAL.md#renew-26의-32kib-fat32-oem-시험)

같은 `renew-26` 설치본의 가상폰에서 3,604.693초, 영상 ACK 1,755/1,755, 후방 선점·복귀 6회 및 USB 재연결 5회를 확인했다. 수동 재실행의 추가 영상과 PCM도 확인했다. 게스트 가용 RAM 최저는 106.703MiB였다. [장시간 시험 범위](docs/testing/GD13MY_NATIVE_UI_RENEWAL.md#renew-26-설치본의-android-auto-장시간-시험)

`renew-23`은 모젠 TPEG 표시 중 지도 홈 버튼이 제목 위에 겹치는 문제를 수정했다. APP 125개 중 `GDdNavi.exe`만 변경됐다. ARM 홈·AV 34건과 WinCE 설치본의 홈·지도 24회, FM→CLOCK→홈 4회, TPEG와 전체 지도 및 홈 복귀를 확인했다. 새 해시의 OEM 적용과 공식 APP 119개 복원, 개조 파일 6개 삭제 및 두 USB 없는 콜드 부팅을 검증했다. 같은 설치본의 가상폰 연속 시험은 605.041초, 영상 262/262, 후방 선점·복귀 4회와 수동 재실행 1회를 통과했다. 물리 USB 제작과 실기 설치는 HOLD다. [화면 검증](docs/testing/GD13MY_NATIVE_UI_RENEWAL.md#renew-23의-tpeg-화면-표시권) · [최신 설치·복원](docs/testing/GD13MY_NATIVE_UI_RENEWAL.md#renew-23-oem-설치-일반-복원과-저장-공간) · [최신 AA 연속 시험](docs/testing/GD13MY_NATIVE_UI_RENEWAL.md#renew-23-oem-설치본의-android-auto-연속-시험)

`renew-22`의 OEM 적용본으로 주·야간 지도, 메인 메뉴, 내비 설정, 통합검색 키보드, FM, DMB 무수신과 iPod 연결 대기를 확인했다. CLOCK의 시계 선택을 같은 WinCE의 시동 끄기·켜기 이후 기타 탭 마지막 행에서 다시 확인했다. 읽기 전용 실기 사전 검사는 안전 모드 및 시험용 UTC 마커를 첫 설치 차단 조건으로 검사하고 RAM 객체 저장소를 조회한다. 실제 삼성폰의 재연결과 승인된 상대폰 신뢰 구성은 미검증 상태다. 실기 설치용 USB 제작은 보류한다. [매체 규격과 설치 준비 조건](docs/testing/GD13MY_FINAL_INSTALL_SAFETY.md#renew-23의-실기-및-usb-준비-조건)

`renew-22`에서 800×480 순정 지도의 상단 즐겨찾기·홈·시계, 하단 동작·현위치 띠를 재배치했다. 실제 WinCE에서 지도↔홈 24회, FM→CLOCK→홈 4회와 지도 지점 등록 진입을 확인했다. OEM 설치본의 가상폰을 605.326초 동안 동작시켜 네 세션의 영상 263/263, 후방 선점·복귀, USB 재연결과 PCM을 확인했다. 순정 메뉴에서 재실행한 세션은 영상 12개를 더 확인했다. OEM APP 125개 적용과 공식 119개 일반 복원, 두 USB 없는 콜드 부팅이 통과했다. 실폰의 후방 해제 뒤 새 프레임·재연결과 실기 독립 복구는 미확인이다. 실기 설치 **HOLD**. [지도 UI와 계측](docs/testing/GD13MY_NATIVE_UI_RENEWAL.md#renew-22의-전체-지도-조작부) · [설치본의 AA 연속 검증](docs/testing/GD13MY_NATIVE_UI_RENEWAL.md#oem-설치본의-android-auto-연속-동작) · [최종 OEM WinCE 시험](docs/testing/GD13MY_NATIVE_UI_RENEWAL.md#renew-22의-oem-설치와-공식-복원)

`renew-19`에서 남아 있는 홈 패널 창만으로 순정 FM의 표시권을 판단하던 조건을 수정했다. 동일 WinCE 세션에서 홈·지도 20회와 FM→CLOCK→홈 5회를 확인했다. 연속 전환 시험 초반에는 빌드 및 ARM 검증이 병행됐으므로 성능 비교에는 쓰지 않는다. 실기 설치 **HOLD**. [반복 시험과 삼성폰 진단](docs/testing/GD13MY_NATIVE_UI_RENEWAL.md#renew-19의-fm-표시권과-실폰-진단)

`renew-18`의 .061 WinCE 콜드 부팅에서 첫 CLOCK 입력 한 번으로 홈에 진입했다. 초기 전경 지도 창은 0×0이었고 같은 순정 지도 렌더러에는 800×480이 설정돼 있었다. 홈의 위치는 현재 지도 창의 화면 원점에 고정하며 표시권이 확인되고 지도 크기가 준비될 때만 처리한다. APP 125개를 대조했고 `renew-16`에서 바뀐 APP 멤버는 `GDdNavi.exe` 하나다. 같은 후보의 반복 시험과 OEM 검증을 이어간다. 실기 설치 **HOLD**. [콜드 부팅 근거](docs/testing/GD13MY_NATIVE_UI_RENEWAL.md#renew-18의-콜드-부팅-clock)

`renew-16`은 지연된 순정 CLOCK 요청의 수신과 적용에 동일한 만료 시간을 사용한다. .061 WinCE에서 FM에서 보낸 첫 MICOM CLOCK 입력 한 번으로 홈에 진입했다. 홈과 전체 지도 왕복 4회의 첫 표시 중앙값은 지도 2.351초와 홈 2.042초였고, 탐색 아이콘까지 표시한 홈의 중앙값은 3.397초였다. 최소 여유 RAM은 108.645MiB였다. 최신 APP의 순정 USB 승인, 전체 CRC와 APP MD5, MICOM 인계, APP 125개 적용, 개조 6개 삭제와 공식 119개 복원, 두 USB 없는 콜드 부팅을 확인했다. 설치 중 최소 여유는 DiskA 92.01MiB, DiskA3 62.74MiB다. 실기 설치 **HOLD**. [화면·계측·OEM 근거](docs/testing/GD13MY_NATIVE_UI_RENEWAL.md#renew-16의-순정-oem-시험)

설치본의 첫 지도에서 WinCE의 전경 창 크기가 0×0인 조건에는 순정 지도가 유지된다. 순정 메뉴에서 현위치로 복귀하면 800×480 전경 창으로 전환돼 CLOCK으로 홈을 열 수 있음을 확인했다. 연결된 삼성폰은 AOA 전환과 AAP 버전 요청까지 관측됐고 버전 응답은 시간 초과였다. 오류 화면에서 순정 메뉴로 돌아왔으며 실폰 투사·오디오 및 실기 검증은 보류 상태다. [실폰과 초기 지도 진단](docs/testing/GD13MY_NATIVE_UI_RENEWAL.md#renew-16의-실폰-및-설정-재확인)

`build/native-home-renew-15/app/GD13MY`는 목적지와 등록지점추가의 집·사무실·특별 지점 여섯 버튼을 120×61px로 정렬하고 미등록 상태의 순정 대체 아이콘까지 갱신했다. WinCE에서 새 버튼 경계의 집 등록 이벤트와 두 화면을 확인했다. 검색과 경로 조작 및 설정의 주·야간 복원은 `renew-11`에서 검증했다. `renew-15`의 첫 표시 중앙값은 지도 2.487초와 홈 2.124초였다. 좌우 탐색 아이콘을 포함한 홈 전체 조작부는 3.488초였으며 최소 여유 RAM은 108.637MiB였다.

`build/native-home-renew-11/app/GD13MY`는 `renew-10`에서 순정 USB·DMB 정보를 반영하고 늦게 시작한 AV 상태에도 홈에서 연결하는 개발 후보다. APP 125개와 8KiB 설치 할당량을 PC DiskA에서 재검증했고 홈·AV ARM 시험은 29건을 통과했다. `renew-10`은 실제 WinCE와 가상폰의 두 세션에서 TLS 1.2, 투사, USB 재연결, 후방카메라 선점 및 투사 복귀를 확인했다. 수동 재실행 영상, 최신 해시의 화면별 WinCE 검증과 OEM 설치·복원, 실폰과 실기 성능은 추가 검증 대상이다. 실기 설치 **HOLD**. [후보 해시와 검증 범위](docs/testing/GD13MY_NATIVE_UI_RENEWAL.md#renew-10과-renew-11의-순정-av-상태)

`build/native-home-renew-07b/app/GD13MY`는 `renew-05`를 보존한 홈 입력·부분 갱신 후보이다. WinCE에서 저장된 CLOCK 설정으로 FM·AM에서 홈을 열고, 홈에서 FM 94.5→101.1 탐색과 빈 프리셋 슬롯 표시를 확인했다. 홈↔지도 12회에서 첫 표시 중앙값은 지도 2.762초, 홈 2.271초였다. 홈 조작부 전체 표시의 중앙값은 3.852초다. 조작부 그리기 비용과 AV 소스 확대를 다음 후보에서 검증한다. 실기 설치 **HOLD**. [시험 조건과 계측](docs/testing/GD13MY_NATIVE_UI_RENEWAL.md#renew-07b의-홈-부분-갱신과-전환)

`build/native-home-renew-05/app/GD13MY`는 r5와 별도의 UI 및 성능 검증 후보이다. `renew-04`에서 WinCE 표시를 대조했고 `renew-05`에서 기타 행을 순정 체크박스 명령에 연결했다. 승인 네이비 바탕, 래스터 아이콘, FM·AM의 3×2 프리셋 배치, 기타 스크롤 마지막의 실제 CLOCK 행을 표시한다. WinCE에서 CLOCK 값 변경과 물리 입력을 모사한 홈 진입을 확인했고 후속 시험 이미지에서 재부팅 후 저장값 적용을 확인했다. r5보다 설치 할당량이 1,540,096바이트 줄었다. `renew-03`의 전체 버튼 DIB는 표시 결함, `renew-06`의 색 띠 방식은 전환 지연으로 시험 기록에 보존했다. `renew-05`는 지도 2.638초·홈 2.431초의 중앙값을 기록했다. 홈 응답과 전면 리뉴얼 검증이 남아 있다. 기존 r5는 OEM 설치·복원까지 검증한 후보로 유지한다. 실기 설치는 **HOLD**다. [리뉴얼 체크포인트와 계측 범위](docs/testing/GD13MY_NATIVE_UI_RENEWAL.md)

`build/native-home-settings-r5/app/GD13MY`는 통합 홈 v4를 보존한 별도 설정 개발 후보이다. 내비의 네 탭과 안내 하위 설정, 시스템정보 GPS·S/W, 순정 음향, Bluetooth 자산과 Android Auto 화면을 갱신했다. NAV GCF의 실제 탭·완료·시스템 버튼과 Android Auto의 픽셀·터치 좌표를 함께 변경했다. .061 WinCE에서 OEM 적용 125개, 공식 복원 119개·개조 파일 6개 제거, 양쪽 USB 없는 콜드 부팅, 설정 탭과 AA 오디오 저장·재열기를 확인했다. 실기 설치 **HOLD**. [설정 화면 변경과 검증](docs/testing/GD13MY_SETTINGS_RENEWAL.md)

`8d597c5`의 별도 APP은 `build/native-home-qualification-v4/app/GD13MY`다. 지도 400px와 소스별 미디어를 유지하고 우측 패널과 버튼을 승인된 네이비 디자인으로 통일했다. 면책 동의 버튼과 실제 터치를 15px 올렸다. 내비설정 → 기타 → 시계 버튼 기능에서 기본 시계나 홈을 선택한다. WinCE에서 실제 MICOM과 같은 짧은 패킷이 전체 지도·FM에서 홈을 열었으며 길게 누르기와 후방 우선권을 보존했다. WinCE 지도·홈 왕복 12회에서 지연 증가를 관측했다. 실기 설치는 **HOLD**다. [화면·성능·설치 적합성 근거](docs/testing/GD13MY_HOME_QUALIFICATION.md)

기존 PC 검증 후보는 `build/native-faces-lcd/app/GD13MY`다. 기준 `8676313`에서 NAV·AV·전화 비트맵 286장을 갱신했다. APP 125개를 PC 이미지에서 대조했고 압축 APP은 142,435바이트 줄었다. 실기 설치는 **HOLD**다. [화면별 근거와 재현](docs/testing/GD13MY_NATIVE_FACES.md)

지도 시계와 라디오 프리셋에 네이비 알약형을 적용하고 AV 시계의 AM·PM을 글자만 남긴 PC 후보는 `build/native-capsules-release/app/GD13MY`에 있다. APP 125개, 순정 ARM CRC와 설치 용량 보존을 확인했다. 실기 설치는 **HOLD**다. [시계와 프리셋](docs/testing/GD13MY_NATIVE_ICONS.md#지도av-시계와-라디오-프리셋)

FM·AM과 DMB의 공통 시계를 알약형으로 바꾼 PC 후보는 `build/native-av-clock-release/app/GD13MY`에 있다. AV 배경 비트맵 한 장만 교체했고 APP 125개와 순정 ARM CRC를 확인했다. 실기 설치는 **HOLD**다. [시계 변경과 재현](docs/testing/GD13MY_NATIVE_ICONS.md#라디오dmb-상단-시계)

순정 네이티브 아이콘 후속 후보에서 NAV·AV·전화 비트맵 143개를 갱신했다. APP 125개, 순정 ARM CRC와 터치·투명색 보존을 확인했다. 전화 오류 보호와 DMB 제어는 PC 옵션으로 관리하며 실기 설치는 **HOLD**다. [아이콘과 재현 범위](docs/testing/GD13MY_NATIVE_ICONS.md)

Hallmark를 프로젝트에 고정하고 `DESIGN.md` 기준을 추가했다. 실제 ARM UI 후보에서 NAV·AV·전화 비트맵 387개와 AA UI 두 모듈을 갱신했다. APP 125개 대조와 순정 ARM CRC 검사를 통과했고 전화 등 일부 상태는 실제 렌더 미확인이다. 실기 설치는 **HOLD**다. [화면별 범위](docs/testing/GD13MY_NATIVE_HMI_HALLMARK.md)

첨부 동의 버튼의 네이비 음영과 푸른 테두리를 2열 메뉴와 순정 조작부, Android Auto 화면에 적용했다. NAV·AV·전화 비트맵 454개와 AA UI 모듈 두 개가 변경됐고 터치 레코드와 카메라·USB 자원을 보존했다. APP 125개·ARM CRC를 검증했다. 실기 설치는 **HOLD**다. [공통 디자인](docs/testing/GD13MY_NATIVE_NAVY_LAYOUT.md#동의-버튼-계열의-공통-디자인)

후속 네이비 APP에 순정 볼륨·음소거 팝업, 음향 화살표와 DMB 검색 UI를 적용했다. AV·전화 GCF의 비트맵 11개가 변경됐고 설치 후 용량과 입력 레코드는 직전과 같다. WinCE 표시와 APP 125개·ARM CRC를 검증했다. 전체 OEM 설치·복원과 실기 설치는 **HOLD**다. [팝업과 DMB](docs/testing/GD13MY_NATIVE_NAVY_LAYOUT.md#볼륨음소거-팝업과-dmb-검색)

확정 네이비 디자인의 후속 후보에 순정 음향 설정, S/W 정보의 USB 업데이트 버튼과 AA 연결 대기·설정의 시각 개선을 적용했다. CE UI 모듈 두 개만 다시 빌드하고 USB·TLS 드라이버는 이전과 같다. APP 125개·ARM CRC를 검증했고 8KiB 클러스터 할당 증가는 0바이트다. 새 해시의 OEM 전체 설치·복원과 실기 설치는 **HOLD**다. [후속 후보](docs/testing/GD13MY_NATIVE_NAVY_LAYOUT.md#음향업데이트android-auto-화면-후속)

사용자가 네이비 2열 UI를 최종 디자인으로 승인했다. `experiment/native-navy`의 확정 후보는 동의 버튼과 터치 영역을 직전보다 10px 위로 이동했다. 목적지 버튼, 경로·S/W 정보와 미디어·전화 화면의 배경을 같은 스타일로 맞췄다. APP 125개, 설치 후 크기와 ARM CRC를 검증했고 새 해시의 OEM 전체 적용과 순정 복원은 남아 있다. 실기 설치는 **HOLD**다. [확정 디자인과 검증](docs/testing/GD13MY_NATIVE_NAVY_LAYOUT.md#확정-디자인의-하위-화면-적용)

별도 `experiment/native-navy` PC 후보에 승인된 네이비 2열 메인 메뉴와 부팅 경고를 적용했다. 부팅 경고 바깥 여백은 상하 각각 25px이고 동의 버튼과 실제 터치 영역을 12px 올렸다. 작은 버튼은 모서리 라운드, Android Auto 진입과 FM 프리셋은 알약형을 적용했다. 지도 도구막대, 목적지·경로, 내비 설정, AV·전화와 정보 화면에 순정 GCF 자원을 사용한다. APP 125개를 검증했고 기준 대비 설치 후 파일은 2,112바이트 줄었다. 새 해시는 PC WinCE 화면과 순정 ARM CRC까지 검증했다. 새 해시의 OEM 전체 적용과 일반 순정 복원, 실기 설치는 **HOLD**다. [최종 해시와 검증 범위](docs/testing/GD13MY_NATIVE_NAVY_LAYOUT.md)

네이비 디자인은 별도 `experiment/native-navy` PC 후보로 관리한다. 네 개의 UI 자원 파일만 바꿔 APP 설치 후 크기, 기존 터치 및 순정 경고 문구, 후방카메라 보호 자원을 보존했다. 최종 APP 125개의 OEM 적용, USB 없는 콜드 부팅 및 공식 119개 복원과 순정 메뉴 복귀를 확인했다. 실기 설치는 **HOLD**다. [빌드와 검증](docs/testing/GD13MY_NATIVE_NAVY.md)

`experiment/native-ui-completion`은 `4d83c63`에서 분기한 별도 PC 후보이다. 목적지 메뉴 8개 이벤트를 3열로 옮겼고 지도·검색·경로·내비 설정·AV·전화 GCF와 부팅 경고 바탕을 작업했다. APP 125개의 길이와 후방카메라 원본 리소스를 보존했다. 최종 해시로 가상폰 두 세션, 후방카메라 선점·복귀, OEM APP 125개 적용·콜드 부팅과 공식 APP 119개 복원·콜드 부팅을 확인했다. 실폰은 USB AOA로 열거됐으나 AAP 버전 요청에 응답하지 않았다. 실기 설치는 **HOLD**다. [화면별 검증과 최종 후보 해시](docs/testing/GD13MY_REMAINING_UI.md)

`experiment/native-ui-renewal`은 `10c4c38`에서 분기한 별도 PC 후보이다. ccNC의 기능 그리드와 One UI 6의 조작 그룹을 참고해 3열 순정 메뉴, 344×62 AA 진입 버튼, AA 설정·연결 화면을 구성했다. GCF에 맞춰 ARM 터치 처리기의 AA 영역을 갱신했다. 최종 해시로 가상폰 두 세션의 TLS·최종 LCD·PCM과 후진 선점·복귀, OEM APP 125개 설치·콜드 부팅 및 공식 APP 119개 복원·개조 파일 6개 제거를 확인했다. 새 OEM USB 44개와 독립 복구 USB 57개를 해시 대조했다. 기존 승인 APP과 Windows 기본 런처 프로필을 보존한다. 실폰 재검증과 독립 복구의 실기 진입은 남아 있으며 실제 설치는 **HOLD**다. [디자인 기준과 후보 검증](docs/testing/GD13MY_COCKPIT_UI.md)

`6aee528` 배포 APP을 동결했다. 설치 후 파일은 순정 대비 390,409바이트 늘고 512바이트 클러스터 할당은 391,168바이트 늘었다. .061 WinCE에서 적용 중 DiskA 최대 167,013,888바이트와 준비 중 DiskA3 최대 266,752바이트를 계측했다. 256 KiB 여유에서 순정 설치기가 로더의 백업 이동을 오류 112로 중단했고 APP 119개와 설치 마커가 남았다. 별도 읽기 전용 사전 검사와 영상 계측을 추가했다. 배포 APP의 상대폰 CA·핀, 실제 본체의 UTC와 승인된 독립 복구는 설치 차단 조건이며 실기는 **HOLD**다. [실기 사전 검사와 계측](docs/testing/GD13MY_FIELD_INSTALL_PREFLIGHT.md)

`3072108`의 실폰 시험에서 WinUSB 전달과 호스트 UTC를 복구했다. 기존 엄격 TLS 자료로 삼성폰 첫 영상, 물리 재연결, AA 종료·수동 재실행을 확인했다. Windows 바탕화면의 **GD13MY WinCE**에서 순정, 가상폰, 실폰 모드를 선택할 수 있다. 새 APP의 800×480 설정·접속 화면과 VID1 UYVY 표시 경로를 정리했고, 12프레임 가상폰 시험에서 두 세션의 최종 LCD, 비무음 PCM과 VID1 반환을 검증했다. 새 OEM 매체는 44개, 독립 복구 매체는 57개를 해시 대조했다. 실기 설치는 **HOLD**다. [제품 검증, 런처와 최종 APP 해시](docs/testing/GD13MY_PRODUCT_AND_LAUNCHER.md)

최종 `efa20d46` APP 헤더로 새 OEM 업데이트를 시작해 전체 CRC, MICOM 인계, APP 헤더 MD5와 125개 적용을 확인했다. USB 없는 콜드 부팅에서 순정 메뉴가 표시됐다. 같은 사본에 정상 OEM 복원을 실행해 공식 APP 119개, 개조 파일 제거 6개 및 USB 없는 순정 부팅을 확인했다. [최종 OEM 설치와 복원](docs/testing/GD13MY_PRODUCT_AND_LAUNCHER.md#최종-app의-oem-설치)

최종 후보도 Windows 런처의 실폰 모드에서 삼성 AOA, AAP 1.7, 엄격 TLS 1.2 및 첫 영상 픽셀까지 확인했다. 기존 WinUSB 바인딩을 사용했다. 후진 시험을 위한 기존 가상 카메라 입력을 런처에 연결했다. [실폰 검증과 남은 경계](docs/testing/GD13MY_PRODUCT_AND_LAUNCHER.md#실제-삼성폰)

`c95dfb1`의 APP 125개를 기준으로 800×480 AA 설정·연결 화면과 수동 USB 초기화 실패 후 순정 화면 복귀를 개선했다. 새 후보의 ARM 설치기 CRC와 APP 전용 범위를 검증했다. .061 ROM에서는 강제 복구 입력이 GPIO와 연결되고 MICOM `MIM1:`·`MIM2:`의 통신은 UART1로 연결된다. PCB의 입력 배선, 승인된 실기 TFAT16 진입과 실제 VID1 성능 검증이 남아 설치는 **HOLD**다. [후보 해시, 화면과 복구 근거](docs/testing/GD13MY_NATIVE_AA_POLISH.md)

최신 APP 125개의 순정 업데이트 승인, 전체 CRC, APP 헤더 MD5, MICOM 인계, OEM 적용과 USB 없는 순정 메뉴를 확인했다. 공식 APP 119개와 잔존 개조 파일 0개로 일반 복원했고, 준비·APP 교체·완료 직전 중단 사본을 콜드 부팅으로 검증했다. 가상 강제 부팅의 Explorer와 TFAT16 USB로 멈춘 로더 및 비상 복구 중단 사본을 복원했다. 가상폰 재시험에서 후방 선점·복귀, AA 재실행과 두 번째 PCM STOP까지 확인했다. 실기 설치는 **HOLD**다. [최종 설치 안전성과 실기 벤치](docs/testing/GD13MY_FINAL_INSTALL_SAFETY.md)

.061 배포용 APP 125개에서 `i30usb.dll`만 갱신했다. VID1 표시 단계에서 실패하면 H.264 기록을 소프트웨어 디코더에 전달하고, 핸들을 반환하지 못한 세션은 새 VID1 접근을 차단한다. OEM 설치 USB 44개와 순정 TFAT16 복구 USB 57개의 파일 읽기 검사를 마쳤다. 중단된 가상 DiskA에서 순정 비상 설치, 두 FAT의 공식 APP 119개, USB 없는 콜드 부팅의 순정 메뉴 픽셀을 확인했다. 실기 설치는 **HOLD**다. [배포 매체, 독립 복구와 VID1 검증](docs/testing/GD13MY_DEPLOYMENT_RECOVERY_AND_VID1.md)

두 번째 AA 세션의 오디오 실패는 후방카메라 선점이 가상폰의 PCM 재시작 시험을 중단하면서 발생했다. PCM과 STOP을 확인한 뒤 화면 소유권을 바꾸고, 재연결과 수동 재실행의 개별 시험음을 호스트 WAV로 검증한다. PC 뷰어에 DMA 취소 시 포트별 큐 초기화와 명시적인 가상 버튼음을 적용했다. [재연결과 오디오 안정화](docs/testing/GD13MY_SECOND_SESSION_AUDIO.md) · 실기 설치 **HOLD**

Windows 뷰어의 순정 오디오 상태 응답 `D0 59`를 .061 V850 기본값과 필드 순서에 맞췄다. 기본 `00` 음소거 응답을 `01`로 바로잡고, 순정 미디어와 PC 출력을 독립 제어한다. AV를 먼저 연 뒤 순정 지도에 들어가도 F2 및 후방 제어를 활성화한다. 가상폰 WaveOut 캡처에서 400 Hz 비무음 PCM과 D3D11VA 54/54프레임, 두 후방 선점·복귀, VID1 오류 0건을 확인했다. 두 번째 오디오 재시작은 시험 판정을 통과하지 못했다. [이번 조작·회귀 기록](docs/testing/GD13MY_VIEWER_USABILITY_REGRESSION.md) · 실기 설치 **HOLD**

## 2026-12-08 COM4·버튼음과 통합 안정화

DirectDraw 가상폰 6,900.566초 연속 부하에서 USB 여섯 세션의 영상 26,212/26,212 ACK, 순정 카메라 DMA/IRQ24 238/238회, 후진 선점·복귀, AA 수동 종료와 재실행 첫 프레임을 확인했다. 전체 10,800초 연속 시험과 실폰은 미검증이다. [통합 시험 기록](docs/testing/GD13MY_AUTONOMOUS_STABILIZATION.md#통합-시험-실행)

최신 VID1 회차는 WinCE D3D11VA 48/48프레임과 두 슬롯 반환 및 순정 메뉴 복귀를 기록했다. WaveOut 캡처는 무음이었고 두 번째 DSP 세션의 카메라 선점이 시험 통과 조건을 만족하지 못했다. 시험기의 USB 분리 완료 판정은 순정 포트 변경과 대기 전환 경로도 검사한다. [짧은 PCM·DSP 시험](docs/testing/GD13MY_AUTONOMOUS_STABILIZATION.md#무음-호스트-pcm-시험)

실행 중인 PC 뷰어에서 순정 FM2 화면의 101.1 → 107.7 MHz 변경, 현위치 F3로 순정 지도 복귀, GPS1 속도 펄스 27,189/27,189개 확인, 순정 DMB 화면 진입을 기록했다. 전체 WinCE DMB의 채널 등록·SPI3 영상과 GPS 위치 fix는 남았다. [장치별 검증](docs/testing/GD13MY_AUTONOMOUS_STABILIZATION.md)

순정 COM4의 UART 레지스터와 GPIO28 인터럽트, GPIO92 리셋을 모델링했다. .061 WinCE에서 기동 알림 아홉 바이트를 읽고 Bluetooth 정상 기동 분기에 들어갔으며 폰 메뉴 초기화 완료는 계속 조사한다. 가상 MICOM의 `D0 59` 상태 응답으로 순정 버튼음 설정과 `D0 E1 01` 요청을 확인했다. 가상 WinCE VID1의 D3D11VA 디코드 40프레임과 최종 LCD 출력, 순정 카메라의 CCDC·IRQ24와 주차선이 겹친 카운트다운을 확인했다. 저장된 TFAT16 저널 두 개에서 각 512바이트의 파티션 감소를 재검사했다. 실기 설치는 HOLD다. [근거, 한계와 재현](docs/testing/GD13MY_AUTONOMOUS_STABILIZATION.md)

Windows 로컬 Bluetooth 라디오와 COM4 상태를 뷰어에 추가했다. 가상 FM/AM은 순정 MICOM 상태 교환을 구현한다. .061 DMB ARM 표면과 VID1 경계에 시험 MPEG-TS를 공급해 D3D11VA 300/300프레임을 확인했다. 가상 I2C1 튜너에서는 순정 ARM 검색이 181.280 MHz의 시험 영상 채널을 찾았다. 전체 WinCE DMB 표시와 SPI3 영상 경로는 확인 중이다. [DMB·라디오 상세](docs/testing/GD13MY_AUTONOMOUS_STABILIZATION.md#dmb-영상과-가상-라디오)

.061 DMB의 순정 TS 파서가 카운트다운을 352×240으로 읽도록 시험 스트림을 맞췄다. 가상 GNB의 GPIO1 리셋과 COM2 기동 메시지에서 순정 ARM 파서가 ROM 버전 506을 읽었다. GPS1 속도 펄스는 수신기와 독립적으로 제어하며 게스트 확인 횟수를 표시한다. `-CaptureGuestPcm wave|dma`는 가상폰 PCM을 스피커 없이 캡처하는 도구다. 순정 지도 위치 적용과 실제 안내·AA 동시 출력은 추가 검증이 필요하다. [GPS와 PCM 검증 경계](docs/testing/GD13MY_AUTONOMOUS_STABILIZATION.md)

VID1의 UYVY 변환기를 재사용하고 게스트 메모리에 쓸 중간 Python 복사를 없앴다. 800×480 D3D11VA 변환·복사 중앙값은 0.609 → 0.487 ms였고 비교 픽셀 해시와 피치 패딩을 보존했다. 뷰어의 선택형 가상 라디오 시험 PCM도 미디어 및 안내 우선순위에 연결했다. 순정 비프 요청은 별도 MICOM 오디오 DSP로 전달되는 것을 V850에서 확인했다. [영상과 오디오 경로](docs/testing/GD13MY_AUTONOMOUS_STABILIZATION.md)

800×480의 불투명 VID2 키 합성 중앙값은 93.388 → 10.561 ms로 줄었고 비교 픽셀이 일치했다. 뷰어는 LCD 캡처부터 Tk 제출까지의 지연과 같은 프로세스의 최대 GPU 엔진 사용률을 표시한다. TFAT16 PC 복구 USB의 파일 56개와 순정 설치기 체크섬을 보존했으며 확인한 두 TFAT16 사본의 데이터 클러스터는 모두 32,747개였다. [계측과 복구 검사](docs/testing/GD13MY_AUTONOMOUS_STABILIZATION.md)

## 2026-12-08 PC 하드웨어·순정 오디오 후속

.061 `SAFPlayer.exe`가 순정 안내 ADPCM을 PCM으로 만든 뒤 WaveOut에서 승인하는 것을 추적했다. 안내는 McBSP2 `0x49022008`, 기존 AA/미디어는 McBSP1 `0x48074008`을 사용한다. 두 전송을 독립 진행하도록 수정하고 순정 가상주행에서 DMA 완료 355회, 호스트 비무음 PCM 블록 813개와 WAV를 확인했다. I2C2 Epson RTC의 순정 읽기, Intel UHD WGL과 호스트 투사의 D3D11VA·DXVA2도 확인했다. 가상 COM2 NMEA는 유효한 순정 GPS fix까지 확인되지 않았다. 실기 설치는 HOLD다. [시험 결과와 재현 조건](docs/testing/GD13MY_EMULATOR_HARDWARE_FIDELITY.md)

## 2026-12-08 DirectDraw 최종 LCD 출력 복구

뷰어가 DISPC VID2 UYVY를 합성하고, 별도 DirectDraw 공급자가 표시권을 가진 창에 순정 GFX 색상 키를 적용한다. 기존 공급자는 VID2 원시 적색을 기록했으나 최종 LCD가 바뀌지 않았다. 새 공급자로 최종 LCD 적색→녹색, ACK 14/14, 후진 선점·복귀 및 순정 메뉴를 확인했다. 실기 설치는 HOLD다. [호출 근거와 픽셀 결과](docs/testing/GD13MY_EMULATOR_HARDWARE_FIDELITY.md)

## 2026-12-08 `28cae52` 실폰 Android Auto 뷰어 복구

모의 투사 뷰어를 실폰 WinUSB 전달로 교체하고 `--host-filetime`을 추가했다. 기존 엄격 GAL 신뢰 자료, AA USB 오디오 설정 및 APP 125개를 사용해 실제 Samsung AOA, AAP 1.7, TLS 1.2, 115바이트 서비스 응답, 첫 프레임과 TMAP을 확인했다. WinUSB 엔드포인트 재개방만으로 폰의 이전 세션이 종료되지 않아 실제 케이블 분리·재연결 뒤 영상 복귀를 검증했다. AA 종료 후 순정 메뉴에서 다시 실행하고 케이블 재연결 뒤 세 번째 실폰 세션의 첫 프레임을 확인했다. 실기 설치는 HOLD다. [실폰 로그와 실행 조건](docs/testing/GD13MY_PHYSICAL_GAL_AUDIO_DISCOVERY.md#2026-12-08-28cae52-실폰-재검증)

## 2026-12-08 종료·복귀 안정성 및 3시간 시험 준비

AA PCM STOP에서 WaveOut을 반환하고 다음 PCM에 다시 연다. 가상 Windows 뷰어는 LCD·지도 프레임 대기를 제한하고, 후진 중 기존 투사 입력을 지우며, DiskA3 설정을 SQLite에 보관한다. 일시적 AOA 실패는 한 번 재시도하며 재열거 기한을 표시한다. 새 PC용 OEM 후보 APP 125개 중 이전 대비 `i30usb.dll`만 바뀌었고 순정 복원 119개를 원본과 대조했다. 3시간 시험은 `tools/run_gd13my_virtual_phone.ps1 -Stress -PlanOnly`에서 시작 조건을 확인한다. 실기 설치는 HOLD다. [결함 재현과 검증](docs/testing/GD13MY_FINAL_STABILITY.md)

## 2026-12-08 순정 영상과 MICOM 입력 계측

30초 번호 영상의 H.264 참조물과 RGB565 표시 기준 신호를 추가했다. ARM h264bsd와 PC LCD 모델은 각각 300/300프레임을 확인했다. 가상 후진의 AA 포커스 선점 61 ms, 해제 후 포커스 복귀 254 ms, 투사 픽셀 재확인 1665 ms를 기록했다. 순정 DMB의 튜너 검출, VID1, 화면 갱신은 별도 경계로 기록한다. 폰·iPod 미디어·DMB·라디오에 대한 MICOM 소스/표시 전환과 순정 메뉴 복귀를 PC에서 재생할 수 있다. 실기 설치는 HOLD다. [계측 도구, 근거 수준과 재현](docs/testing/GD13MY_NATIVE_VIDEO_INPUT_OBSERVATION.md)

## 2026-12-08 WinCE 셸 TFAT16 복구와 정상 업데이트

손상 DiskA에서 순정 `UComH_New.EXE` 실행이 실패하자 ROM의 WinCE 셸이 열렸다. Explorer에서 USB의 별도 PC 시험 도구 `TFAT16.EXE`를 실행해 `FormatFatVersion=16`을 읽어 확인한 뒤, 같은 세션에서 원래 `AVNRecovery.exe`를 열었다. 공식 119개와 USB 없는 순정 콜드 부팅을 확인했다. TFAT16에 비상 복구를 한 번 더 시작하면 524,286 → 524,285섹터가 됐고, 정상 OEM APP 적용은 524,286섹터를 유지했다. 서비스용 실행 파일의 실제 장치 승인과 실기 부팅은 미확인이라 HOLD다. 새 내비 훅은 투사 창이 없을 때 순정 터치를 Android Auto로 전달하지 않는다. [실행 절차와 증거](docs/testing/GD13MY_TFAT16_SERVICE_FOLLOWUP.md)

## 2026-12-08 TFAT16 독립 복구와 메뉴 장애 격리

이전 비상 복구가 만든 손상 DiskA 사본에서, 순정 WinCE 레지스트리 API로 `HKLM\System\StorageManager\Profiles\moviDisk\FATFS`의 `FormatFatVersion=16`을 공급했다. 원래 AVNRecovery와 설치기가 TFAT16을 생성하고 고정 루트를 LBA 289–320에 기록했다. 공식 APP 119개, 순정 로더, USB 없는 새 WinCE의 순정 메뉴를 확인했다. 실기에서 순정 UI 없이 같은 값을 설정할 승인된 서비스 진입점은 미확인이라 설치는 HOLD다. 새 PC 후보 `build/gd13my-final-recovery/app`은 자동 시작이 꺼진 순정 화면에서 `i30nav.dll`을 불러오지 않는다. OEM 적용 125개, USB 없는 콜드 부팅, 가상폰 수동 투사와 후방카메라 선점·복귀를 확인했다. [시험과 재현](docs/testing/GD13MY_TFAT16_RECOVERY.md)

## 2026-12-07 순정 포맷 프로필과 OEM 전체 설치

`ed282ba` 후보의 USB CRC 검사, MICOM 인계, 순정 설치기 APP 125개 적용과 USB 없는 콜드 부팅 메뉴를 순서대로 확인했다. 일반 순정 복귀 사본에서 OEM `[del]`로 잔존 파일 여섯 개를 삭제했고 두 FAT에서 공식 APP 119개 및 USB 없는 순정 메뉴 부팅을 확인했다. PC 사본 전용 정리 도구도 추가했다.

`moviDisk0\FATFS`의 `FormatClusterSize`는 실제 비상 포맷 경계에 전달된다. .061의 FATUTIL 두 버전은 FAT32에 고정 클러스터 표를 사용해 16 KiB 요청에서도 8 KiB를 선택했다. 독립 순정 복구는 미입증이라 실기 설치는 HOLD다. [검증과 재개 조건](docs/testing/GD13MY_OEM_RECOVERY_QUALIFICATION.md)

## 2026-12-07 가속 마무리와 OEM 설치·복구

실험 VID1에 SPS·PPS와 슬라이스 검증을 추가했다. 지원 밖 입력은 h264bsd로 전환하며 DMA 완료가 불명확하면 기존 버퍼 격리 정책을 유지한다. DirectDraw의 일시 점유에는 GDI로 출력한 뒤 다시 가속을 시도한다. 64 MHz 가상 WinCE에서 후방카메라 선점과 투사 복귀를 확인했다. DSP는 기본 비활성화다.

별도 125개 APP과 OEM 매체 검증은 `build/gd13my-accel-recovery-focus/`에 있다. 이전 OEM 준비 인계를 재사용해 순정 설치기의 APP 적용과 USB 없는 콜드 부팅 순정 메뉴를 확인했다. 정상 DiskA에서 공식 119개로 복귀한 뒤에도 메뉴가 부팅됐고 후보 전용 파일 6개가 잔존했다. 순정 ARM 포맷 산술에서 16 KiB 클러스터는 첫 일반 루트 쓰기를 보호 범위 밖인 4129로 옮겼다. 확인한 순정 moviDisk 비상 분기는 클러스터 크기를 지정하는 포맷 호출을 건너뛰며, 독립 복구는 아직 입증되지 않았다. 실기 설치는 HOLD다. [시험 및 재개 조건](docs/testing/GD13MY_ACCEL_RECOVERY_FOCUS.md)

## 2026-12-07 순정 BT 호환 및 런타임 가속

순정 BT 우선에서 USB 오디오·마이크 채널을 협상하고 WaveOut은 획득하지 않는다. 가상 WinCE에서 115바이트 응답, 영상 ACK 14개 및 순정 화면 복귀를 확인했다. Windows 뷰어는 AAP 버전 무응답 시 동일 액세서리의 파이프에 한해 최대 두 번 복구한다. 순정 AA 설정에서 소프트웨어, NEON, DirectDraw, 실험 DSP를 선택할 수 있으며 다음 AA 세션에 적용한다. DSP 기본 비활성화와 실기 설치 HOLD를 유지한다. [검증과 설정](docs/testing/GD13MY_BT_COMPAT_RUNTIME_ACCEL.md)

## 2026-12-07 WinCE 게스트 오디오

순정 .061 WaveOut 드라이버가 승인한 PCM을 Windows 기본 재생 장치로 연결했다. 뷰어에 PC 음량과 음소거를 추가했고, McBSP 오디오 DMA의 프레임 완료를 가상 OMAP에서 처리한다. 실폰 TLS·TMAP 화면과 초기 PCM 제출을 확인했다. 실기 HOLD다. [오디오 경로 및 시험 기록](docs/testing/GD13MY_GUEST_AUDIO.md)

## 2026-12-07 뷰어 실행 중 임시 WinUSB와 복원

새 실폰의 장치 인스턴스에 기존 WinUSB를 적용해 디버깅 없이 AOA 2d00, 상호 TLS와 첫 영상을 확인했다. 뷰어 종료 감시가 일치하는 USB 포트를 재열거하고 원래 드라이버를 다시 연결한다. 폰이 AOA에 남는 경우 케이블 재연결 뒤 자동 복원을 검증했다. 현재 Windows는 원래 Samsung·MTP 드라이버를 사용한다. [실폰 및 복원 검증](docs/testing/GD13MY_WINDOWS_USB_BINDING.md#뷰어-실행-중에만-winusb-사용)

## 2026-12-07 새 실폰 Windows USB 바인딩

새 폰은 포트 1-2의 04e8:6860으로 열거됐고 캐시 설명자는 읽혔다. 활성 구성 조회 전 libusb_open이 -5를 반환했다. 현재 이 폰은 MTP와 모뎀에 연결돼 WinUSB 경로가 없다. 명시한 포트의 새 제조사 폰을 호스트에서 AOA로 전환하고 등록된 WinUSB 인터페이스를 선택하도록 개선했다. USB 디버깅 없이 시험하려면 PC의 대상 기능에서 USB 제어 전송 경로를 확보해야 한다. WinCE 펌웨어와 폰 설정은 보존했다. [바인딩 비교와 재검증](docs/testing/GD13MY_WINDOWS_USB_BINDING.md)

## 2026-12-07 Google Android Auto 실폰 영상 복구

같은 APP과 엄격한 GAL 인증에서 순정 BT 우선은 서비스 응답 76바이트 뒤 채널 열기 없이 2회 종료됐다. 시험 게스트에서 AA USB 오디오를 선택하니 과거 30분 성공과 같은 응답 115바이트, 영상·PCM 채널 열기, Video Focus 및 첫 프레임을 확인했다. 대시보드·TMAP·앱 목록을 캡처했다. 실차 HOLD와 소스 기본값을 유지했다. [실폰 순서 및 재개 조건](docs/testing/GD13MY_PHYSICAL_GAL_AUDIO_DISCOVERY.md)

## 2026-12-07 순정 루트 쓰기 추적·TLS 영상 수신

가상 순정 드라이버가 거부한 DiskA 상대 LBA 4113 쓰기 버퍼에 `Application` 루트 엔트리와 시작 클러스터 6이 직접 기록돼 있었다. 설치기가 요청한 524,288섹터는 파티션 계산을 거쳐 시작 1, 길이 524,287로 포맷터에 전달됐다. ROM에서 USB 장치 모드와 RAPI 구성 요소를 확인했으며 물리 포트, 실제 서비스 정책과 권한은 미확인이다. 최신 별도 PC APP은 `build/gd13my-recovery-writer-and-video/app`이다. 영상 수신에서 평문 복사를 줄이고 빈 Bulk IN 뒤 읽기 기한 진단을 수정했다. 64 MHz 가상 WinCE와 순정 APP 검증을 통과했다. 독립 복구 미확보로 실기 HOLD다. [복구 캡처와 후보 검증](docs/testing/GD13MY_RECOVERY_WRITER_AND_VIDEO.md)

## 2026-12-07 복구 가설·런타임 성능 검증

최신 별도 PC APP은 `build/gd13my-autonomous-recovery-and-runtime/app`이다. 기존 125개 중 USB DLL 하나가 다르다. TLS 전 ZLP 처리, 필요한 크기로 영상 수신 버퍼 예약, 기본 GDI의 불필요한 DirectDraw 스테이징 생략을 검증했다. 별도 DSP 빌드에서는 폴백 이력을 64 KiB부터 증가시킨다. 64 MHz 가상 USB에서 영상 ACK 20개·후진 선점·순정 메뉴 복귀를 확인했다. 복구 저널 세 개는 4113의 이전 FAT 데이터를 남겼다. 실기 HOLD다. [가설과 결과](docs/testing/GD13MY_AUTONOMOUS_RECOVERY_RUNTIME.md)

## 2026-12-07 비상 복구 DiskA 등록과 로더 조회

정상과 비상 이미지 모두 순정 FAT 승인, DiskA 등록 및 초기화를 통과했다. 비상 사본은 상대 4113의 이전 FAT 데이터가 남은 루트에서 Application을 탐색할 수 없어 순정 로더를 열지 못했다. 순정 포맷터가 TFAT 비트를 설정하고 백업 위치 0과 FSInfo를 만드는 ARM 구간을 검증했다. 공식 파일 119개의 하위 클러스터 일치와 루트 경로를 별도로 판정한다. 실기 HOLD다. [새 검증](docs/testing/GD13MY_TFAT_LOADER_PATH.md)

## 2026-12-07 독립 검토 수정본 OEM 적용

`build/independent-safety-oem/candidate.img`의 44개 파일을 대조했다. 새 매체의 준비 WinCE는 900초에 파일 CRC 검사 중 종료됐다. 기존 검증된 준비 저널을 재생한 뒤 새 매체를 순정 WinCE에 적용해 125개와 마커 삭제를 확인했다. USB 없는 콜드 부팅은 기존 MICOM 응답 및 RAM 쓰기 조건에서 순정 메뉴까지 확인했다. 독립 실기 복구는 HOLD다. [검증 범위·재생 방법·복구 대안](docs/testing/GD13MY_INDEPENDENT_OEM_FOLLOWUP.md)

## 2026-12-07 독립 안전성 검토

최신 기본 APP은 `build/independent-safety-review/app`이다. 순정 119개에서 4개 교체·6개 추가, 직전 후보에서는 USB DLL 하나가 바뀌었다. USB 주소와 기한 만료 진단, 별도 DSP 빌드의 짧은 할당 처리를 수정했다. ARM USB 사례 26개, VID1 사례 15개와 OEM APP 검증을 통과했다. 전체 회귀 195건 중 192건 통과, 3건 생략이다. 독립 복구는 실기 미입증이며 HOLD를 유지한다. [설치 위험 비교·TFAT 교차 대조·판정 기준](docs/testing/GD13MY_INDEPENDENT_SAFETY.md)

먼저 `git status --short --branch`와 `git log -6 --oneline`을 확인한다. 현재 통합 작업 루트는 `D:\gd13my-h264-neon`, 브랜치는 `experiment/internal-temp-stability`다. 이전 기준 작업 경로 `G:\i30-gen2-android-auto`와 C: 작업 폴더는 보존한다. 주요 단계 완료 또는 중단 시 판정, 증거 경로와 재개 지점을 갱신한다. [문서 인덱스](docs/INDEX.md)에서 필요한 항목을 찾는다.

## 2026-12-07 무인 안정화

Windows 직접 WinUSB 제어 요청은 시간 초과 또는 대기 실패 뒤 실제 I/O 완료를 확인하고 이벤트와 버퍼를 반환한다. 관련 시험 31건과 이미 연결된 폰의 읽기 전용 제어 요청 8회를 확인했다. 실기 설치는 HOLD다. [가설·변경·검증](docs/testing/GD13MY_AUTONOMOUS_STABILITY.md)

WinCE 진단 표본은 회전 경계에서 한 번에 쓰고, 헤드리스 진단 시험은 64 MiB 설정 파티션의 변경 섹터만 RAM 오버레이에 시드한다. 호스트 WinUSB 함수 바인딩을 재사용한다. 엄격한 TLS는 LF와 CRLF PEM을 모두 읽고 틀린 피어 핀을 거부했다. `mspart.dll`의 기본 유형 선택에서 복구 길이 524,287섹터가 `0x06`을 반환하는 것을 확인했다. [시험과 남은 복구 조건](docs/testing/GD13MY_AUTONOMOUS_STABILITY.md)

최신 PC용 APP은 `build/gd13my-autonomous-20261207/app-stability/`다. 직전 125개에서 `i30usb.dll`만 바뀌었고 매니페스트와 OEM ARM 검증이 있다. PC 검증은 버전·모델 목록의 항목과 순서까지 순정본에 대조한다. 헤드리스 시험은 입력 이미지의 표시 DLL 해시를 확인하고, 유효한 가상 시각이 없거나 CA가 올바르지 않아 TLS가 중단되면 원인을 남긴다.

최종 PC 후보의 64 MHz 헤드리스 WinCE에서 CRLF 시험 신원으로 상호 TLS, 영상 ACK 20개, 터치, 가상 후방카메라 선점·복귀와 순정 메뉴 반환을 확인했다. USB 분리 뒤 메뉴에서 다시 실행해 두 번째 상호 TLS와 첫 영상 ACK를 확인했다. 정상 진단 표본 6개를 읽었고, PC 분석기는 잘린 마지막 줄을 제외한다. 실제 폰의 전체 투사, 실기 가속·BT, 독립 순정 복구는 미확인이다.

## 2026-12-07 순정 누름 표시·실폰 TLS·TFAT 초기화

`build/gd13my-native-press-final/`에 최종 PC 후보를 보관한다. 주 메뉴 Android Auto 항목을 경로정보와 겹치던 ID `31`에서 `0x7f01`로 옮겼다. 헤드리스 순정 WinCE에서 청록색 누름, 영역 밖 해제 취소와 유효한 탭의 리스너 시작을 확인했다. 전체 APP 125개 중 내비 실행 파일과 GCF만 바뀌었으며 OEM USB 44개 SHA-256과 목록 43개 순정 ARM CRC가 통과했다.

이전 실폰 첫 영상 성공에는 로컬 진단 프로필이 사용됐다. 같은 기존 신뢰 파일을 쓰던 엄격 검증 후보는 실제 폰의 핀과 불일치했다. 현재 지정 신원을 유지하며 해당 폰의 승인된 CA·핀 확보 뒤 재개한다. 순정 ARM 포맷터는 시작값을 0으로 두고 메타데이터 4,096섹터를 산출했다. 기존 비상 MBR의 시작 1에서 두 번째 루트 클러스터가 보호 섹터 4113에 걸린다. 순정 비상 MBR 생성과 콜드 부팅이 미확인이므로 실기 설치는 HOLD다. [검증 결과와 재개 지점](docs/testing/GD13MY_NATIVE_MENU_TLS_TFAT.md)

## 2026-12-07 이전 내비 버튼 및 실폰 USB 후속

`build/gd13my-menu-refresh-verified/`에 새 내비 메뉴 버튼을 넣은 125개 후보가 있다. 최신 통합 APP과 비교해 내비 실행 파일과 GCF만 바뀌었다. 가상 순정 내비에서 메뉴 표시, 새 영역의 터치와 실폰 AAP 1.7 응답을 확인했다. 누르는 동안 강조 표시는 미완성이다. ADB는 미승인이고 폰 신뢰 CA가 없는 후보는 TLS에서 중단했다. 프로브의 엔드포인트 구성과 직접 WinUSB 핸들 반환을 수정했다. OEM 벤치는 마커 삭제·MMC 쓰기 실패를 완료로 집계하지 않는다. 독립 복구 실패로 실기 설치는 HOLD다. [화면·실폰·복구 근거](docs/testing/GD13MY_MENU_USB_FOLLOWUP.md)

## 2026-12-07 OEM 설치 및 순정 TFAT 판정

상대 LBA 4113의 쓰기 거부는 순정 `moviDisk.dll` ARM 분기에서 재현했다. 절대 LBA 135183으로 전송한 에뮬레이터 MMC 대조는 완료됐다. `mspart.dll`의 `SkipSector1`을 내부 저장소 설정으로 공급한 가상 복구에서도 시작은 1이었고 기본값 시험과 저널 326,759건이 전부 일치했다. 공식 119개 원시 내용 일치와 정상 배치 PC 대조의 순정 UI 근거는 각각 구분한다. 공식 외부 복구 결과의 콜드 부팅은 실패해 실기 설치 HOLD다. [설치·복구 판정과 USB 구성](docs/testing/GD13MY_OEM_RELEASE_CHECK.md)

최신 후보는 순정 OEM 전체 검증·MICOM 인계, 새 WinCE에서의 APP 125개 적용과 `install.a` 삭제, USB 없는 콜드 부팅과 순정 메뉴 픽셀 대조를 통과했다. 적용 직후 FAT 두 사본의 2,048개 엔트리가 달랐으나 두 사본 모두 후보 파일 125개가 일치했다. 동일 후보의 중단 사본은 부분 APP과 `install.a`를 남겼고 순정 비상 복구 사본은 재부팅 실패가 반복됐다. 원시 자료와 자원 표본은 `build/oem-neon-bt-qualification/`에 있다. 기존 1시간 시험은 재사용했다. `tools/summarize_gd13my_field_log.py`로 실기 로그를 PC에서 집계한다.

## 2026-12-07 순정 BT·가속 통합 후보

`build/gd13my-neon-bt-integrated/`에 APP 125개와 OEM USB 44개를 별도로 검증했다. 기본값은 GDI·h264bsd·순정 BT 우선이다. GDI NEON BGRA는 DiskA3 마커와 WinCE 기능 응답이 필요하고, 비활성 DirectDraw 공급자를 선택하면 기능 응답에 따라 NEON UYVY를 사용할 수 있다. DiskA3 진단에는 표시 드롭과 의도적인 선점, USB 기한·상태·세션 종료를 추가했다. 실기 설치는 HOLD다. [최신 검증과 재개 지점](docs/testing/GD13MY_NEON_BT_FINAL.md)

Windows 자원 고갈 뒤 가상 WinCE 한 개와 `tools/monitor_gd13my_host.py`로 60분 7.751초, 여섯 세션, 영상 ACK 1,856개와 순정 메뉴 복귀를 검증했다. `build/gd13my-neon-bt-isolated-soak-64/`에 종료·호스트 증거가 있다. 최종 USB는 44개 SHA-256 및 목록 43개 CRC의 순정 ARM 비교를 통과했다. 다음 WinCE 부팅이 가능한 독립 순정 복구는 여전히 HOLD 조건이다. [호스트 작업 기준](docs/testing/GD13MY_NEON_BT_FINAL.md#호스트-자원-및-재개)

## 2026-12-06 통합 후보·실기 진단·복구 재검증

`build/gd13my-final-integrated/`에 별도 APP 125개 및 OEM USB 44개를 구성했다. 기본은 GDI·h264bsd·순정 BT 우선이다. AA USB 오디오의 온전한 PCM 블록 복사를 한 번 줄였고 DiskA3에 선택형 128 KiB 진단을 추가했다. 가상폰 장시간·재연결, 매체 감사 및 실기 체크리스트는 [통합 검증](docs/testing/GD13MY_INTEGRATION_QUALIFICATION.md)에 있다.

`moviDisk.dll`의 고정 보호 범위가 비상 포맷의 첫 TFAT 루트 클러스터보다 한 섹터 뒤에서 끝난다. 순정 USB 복구가 다음 루트 클러스터의 첫 쓰기를 거부하는 이유다. 공식 APP 119개를 정상 MBR이 있는 PC 사본에 겹치면 USB 없이 순정 메뉴를 확인할 수 있다. 외부 USB 경로의 DiskA 콜드 부팅은 여전히 실패하므로 실기 HOLD를 유지한다. [복구 증거](docs/testing/GD13MY_RECOVERY_RECHECK.md)

## 2026-12-06 순정 블루투스 우선 오디오 후보

`build/stock-bt-audio-candidate/`의 125개 별도 후보는 기본값 순정 블루투스 우선과 선택형 AA USB 오디오를 제공한다. DiskA3의 선택값을 다음 서비스 검색에서 읽고, BT 우선에서 USB PCM·마이크 없이 영상과 터치를 연다. 최종 화면·음성의 물리 라우팅과 BT 자동 폴백에 필요한 프로필 상태는 실기 확인 대상이다. 기존 GDI·NEON·DSP 후보와 GDI·DSP USB 해시를 확인했다. 실기 HOLD. [오디오 선택과 확인 항목](docs/testing/GD13MY_STOCK_BT_AUDIO.md)

## 2026-12-06 순정 VID1 DSP 실험 후보

`--video-decoder dsp`가 순정 VID1 초기화·H.264 제출·UYVY 표시·종료를 사용한다. 13개 ARM 대역으로 호출·재생 기반 h264bsd 전환·실패 자원 격리를 검증했다. 선택형 NEON UYVY를 DirectDraw에 연결했다. 별도 125개와 USB는 `build/stock-vid1-final-candidate/`에 있다. 기존 GDI·NEON 기준의 해시를 재확인했고 복구 실패 때문에 실기 HOLD다. [후보·실행 계약·시험](docs/testing/GD13MY_VID1_EXPERIMENT.md)

## 2026-12-06 DSP 수명 계약과 TFAT 루트 누락

실험용 H.264 프레임 계약에서 입출력 캐시 가시성, DMA, 출력 버퍼와 DPB 참조 반환을 분리하고 실패 스트림 재사용을 차단했다. 순정 H.264 첫 프레임 초기화와 별도 SPS 조회는 확인했으며 실제 DMA·DPB 종료 신호가 없어 배포 후보는 h264bsd를 사용한다. 기존 GDI·NEON 해시는 유지했다. 복구 TFAT 루트의 상대 LBA 4113에 이전 FAT 데이터가 남고 첫 MBR 유형이 바뀌었다. 실기 HOLD다. [DSP, 성능, 복구 증거](docs/testing/GD13MY_DSP_OWNERSHIP_TFAT.md)

## 2026-12-06 순정 119개 복원 시험과 선택형 NEON 후보

외부 복구가 파티션을 재생성하고 순정 119개 내용을 썼다. USB 분리 후 새 WinCE 부팅에서 DiskA 순정 로더를 열지 못해 실기 HOLD다. `build/oem-first-gdi/` 기준점과 USB 44개를 보존했다. 별도 `build/accel-opt-candidate/`의 변경 멤버는 i30usb.dll 하나이며 기본 출력은 GDI다. 최종 ARM 바이너리의 NEON 정확성, DirectDraw 포커스 반환 순서와 DSP 실험용 버퍼 계약을 검증했다. DirectDraw는 선택형, DSP는 비활성이다. [수치·재현 명령·실기 판정](docs/testing/GD13MY_ACCEL_RECOVERY_RESUME.md)

## 2026-12-06 첫 실기 후보와 독립 복구 판정

지정 신원 125개를 유지한 첫 시험 후보는 `build/oem-first-gdi/`이며 GDI가 기본이다. 두 125개 USB 모두 순정 전체 검증을 통과했다. GDI는 준비 상태의 재부팅 후 순정 설치 완료와 디스크 파일 125개 전부 일치를 확인했다. 설치 USB를 분리한 콜드 부팅에서 기존 내비 시작 보조와 저장 보정 인식을 사용해 Android Auto 버튼이 있는 순정 메뉴를 확인했다. 적용 단계 RAM 쓰기는 APP 331,019섹터였고 지도·설정은 0이었다. 동일 64 MHz에서 GDI는 통과하고 DirectDraw는 후진 포커스 응답을 놓쳤다. 순정 로더 누락 상태에서 외부 복구기·/emergency 진입을 관측했으나 보유한 원본 USB의 루트 install.ini가 없어 복원이 멈췄다. 물리 복구 진입과 119개 복원 완료가 미확인이라 실기 HOLD다. [최신 증거·USB·중단 기준](docs/testing/GD13MY_FIRST_UNIT_GATE.md)

## 2026-12-06 APP 전용 벤치 후보와 오디오 선점

사용자가 지정한 클라이언트 신원까지 넣은 최신 로컬 후보는 `build/oem-app-client-identity/app-only/`(125개)다. 기존 123개 멤버와 내용이 같고 PEM 두 파일이 추가됐다. 가상 상대편에서 최종 CE 바이너리의 클라이언트 인증서를 확인했고 잘못된 휴대폰 핀은 거부됐다. 지정 신원 GDI 시험은 후진 선점·복귀 및 순정 UI 복원까지 통과했다. DirectDraw 시험은 인증·영상·터치·오디오 뒤 후진 포커스 응답 제한 시간을 넘겼다. 실제 폰의 CA·핀 등록과 상호 TLS는 별도 확인 대상이다. 123개 기준 후보의 전체 순정 설치기 실행은 재시작 준비 화면까지 통과했다. 그 시점의 APP 파일 변경은 install.a 추가 하나이고 지도 쓰기는 0섹터였다. 후속 단계와 복구가 미확인이라 실기 HOLD다. [근거와 후속 시험](docs/testing/GD13MY_OEM_APP_AUDIO_BENCH.md)

인증 파일을 분리한 123개 기준 후보는 `build/oem-app-audio-final/app-only/`, 검사용 메타데이터는 `bench-metadata/`다. 순정 119개 복원 쌍은 기존 위치에 있다. 123개 후보의 모든 배포 CRC와 APP 청크 MD5, 손상 볼륨 거부, 실제 INI 키로 얻은 APP 전용 플래그·디스패치를 대조했다. 순정 UI 미디어 검증 진입만으로 실제 포맷·복구 성공을 판단할 수 없다. 순정 권한 호출자와 AA 수신 대기 중 포커스 반납을 검증했다. 일반 실폰 신뢰 등록, 외부 복구, 보호 영역 쓰기 범위 때문에 실기 HOLD다. [통합 결과와 복구 기준](docs/testing/GD13MY_OEM_APP_AUDIO_BENCH.md)

## 2026-12-06 MICOM 버전 조회 재개

- 순정 MICOM 0x4061a→0x4033a의 e0 21 92 응답과 버전 필드 32바이트를 복원했다. version payload는 공식 이미지의 GD13_I.K0R.SOP.150226.013과 0 패딩이다. --micom-stock-dir D:/i30_2013/GD13MY를 지정한 oem-micom-retry 실행에서 순정 SysMag는 e0/92를 처리했고 GDdNavi는 해당 펌웨어 버전을 출력했다. oem-micom-install의 순정 설치기가 버전 파싱 후 verifying...를 기록했다. 재개 지점은 0x20af4 및 그 이후 CRC·MD5 완료와 RAM MMC 저장소 기록의 대조다. [MICOM 근거](docs/OpenCode-search/installation-recovery/07_RISKS_UNKNOWNS_AND_NEXT.md#2026-12-06-순정-micom-버전-응답)

## 2026-12-06 순정 업데이트 메뉴 송신자

- 순정 GDdNavi 가상 터치로 시스템정보 → SW정보 → USB 업데이트 → 예를 처리했다. oem-ui-gl.json에서 준비·승인, Temp 설치기 CreateProcessW, UComH 0x15c00의 0xe4 추가와 upgrade 등록을 확인했다. 기존 내비 시작 보정과 GLES 모델을 사용했다. 순정 설치기에서 모델 검사 0x1d71c를 거쳐 MICOM 버전 조회로 갔으며 CRC 상위 0x20af4에는 도달하지 못했다.
- 다음 재개 지점은 install.exe 0x1d8e0의 MIM e0 01 82 요청, 0x1d978 읽기 반환 및 기대 응답 e0/92의 0x1da28이다. 기존 가상 MICOM의 호스트 시험에서는 전송 ACK만 나왔다. 순정 응답 근거와 게스트 읽기를 대조하고 설치기 검증을 계속한다. APP 123개 후보와 실기는 HOLD다. [UI·등록 및 MICOM 근거](docs/OpenCode-search/installation-recovery/07_RISKS_UNKNOWNS_AND_NEXT.md#2026-12-06-순정-업데이트-ui-송신-경로)

## 2026-12-06 순정 UComH 설치 시작 계약

- PATH_Av 등록 뒤 설치기를 직접 실행한 순정 WinCE에서 UComH 0x18104의 요청 ID 0xe4와 장치 목록 30개를 확인했다. 목록에 0xe4가 없고 0x18df4에서 등록이 실패했다. 두 WM_COPYDATA는 0을 반환했고 순정 매니페스트 검사 0x20af4에는 도달하지 않았다.
- 순정 경로 재개 지점은 UComH 0x22298 → 0x1da18의 App 0x60/0x61 USB 준비 요청과 ReadyUpgrade/WinOff의 App 0xd4/0x62 승인이다. 순정 코드는 DiskB 설치기를 Temp로 복사한 뒤, 승인 경로에서 Temp 설치기를 시작하고 장치 0xe4를 추가한다. 해당 App 이벤트의 실제 송신자와 UI 입력을 확인한다. 가상 USB 삽입이나 외부 CreateProcess를 정상 경로의 증거로 확장하지 않는다.
- 원본 Model.bin을 쓰는 ARM 시험에서 GD13MY는 통과, GD와 GD14MY는 거부됐다. 이 시험에서 stdio만 대역으로 공급했다. 순정 전체 설치의 동일 버전, CRC·MD5 순서, 쓰기·복구는 미확인이고 123개 후보는 HOLD다. [순정 등록 및 모델 근거](docs/OpenCode-search/installation-recovery/07_RISKS_UNKNOWNS_AND_NEXT.md#2026-12-06-순정-ucomh-설치-시작-계약)

## 2026-12-06 MUSB Mode 1 RX와 순정 설치기 로드

- Mode 1 RX의 다중 패킷 DMA와 완료 IRQ를 구현했다. 호스트 시험과 순정 WinCE mode1-lba-proof.json의 LBA 5173088에서 4,096바이트 데이터와 별도 13바이트 CSW를 검증했다. 순정 WinCE의 launcher-mode1-readonly.json에서는 Mode 1 RX 248건 완료, CreateProcessW 성공, 순정 install.exe의 프로그램 시작과 정상 모드를 확인했다. 탐침이 UComH_New.exe 자리를 사용한 조건에서는 순정 설치기가 u-com 핸들러를 찾지 못했다.
- 순정 UComH_New.exe를 유지한 시험의 마지막 화면은 첫 터치 보정 표식이었다. 기존 보정 입력을 재생하자 순정 코드의 DiskA3 LBA 7999504 쓰기 요청이 읽기 전용 MMC에서 거부됐다. 설정 파티션에만 RAM 쓰기를 허용하면 보정 저장과 순정 LibUSB 마운트가 된다. 순정 UComH를 유지한 명시적 실행에서 install.exe 0x3964c, FindWindowW 성공과 두 WM_COPYDATA 반환을 확인했으나 CStateStandBy에서 0xe4 등록 실패가 기록됐다. 다음 재개 지점은 UComH 0x18df4 및 0x18104의 장치 목록과 순정 설치기 시작 문맥이다. 설치기의 모델·버전·CRC·MD5와 저장소 호출은 전체 순정 경로에 도달한 뒤 확인한다. APP 123개 후보는 HOLD다. [DMA 및 설치 근거](docs/OpenCode-search/installation-recovery/07_RISKS_UNKNOWNS_AND_NEXT.md#2026-12-06-musb-mode-1-rx와-순정-설치기-로드)

## 2026-12-06 순정 OEM 전체 실행 재개 지점

- WinCE에서 읽기 전용 가상 USB MSC를 열거했다. 순정 USBMSC는 장치 용량과 FAT32 섹터를 읽었고, 임시 DiskA의 탐침은 순정 API로 Model.bin 59바이트를 읽었다. 64 MHz 장시간 실행에서 DiskB의 순정 설치기 MZ, 버전 파일, CRC 목록을 읽었다. WinCE CreateProcessW가 호출됐으나 반환이나 설치기 엔트리는 관측하지 못했다. 내부 쓰기 명령은 0건이다.
- 다음 분석은 DiskB 설치기 로드 중 파일 오프셋 0x4b000에 대응하는 LBA 5173088의 8섹터 READ(10)와 CSW 타임아웃 1460이다. launcher-bot-dma.json에서 4,096바이트 요청마다 데이터 1,536바이트에서 멈추고 CSW 0바이트, MUSB Mode 1 RX 오류 21건을 기록했다. tools/gd13my_musb.py의 service_dma에서 Mode 1 RX를 일괄 거부하는 조건부터 재개한다. 다중 패킷이 DMA_COUNT 0까지 진행하고 CSW가 다음 IN 전송으로 분리되는지 확인한 뒤 순정 CreateProcessW 반환과 설치기 엔트리를 추적한다. 실행 이후에만 RAM MMC 오버레이 쓰기와 독립 중단·복원을 시험한다. 123개 APP 후보는 HOLD다. [USB 실행 근거 및 재현 경로](docs/OpenCode-search/installation-recovery/07_RISKS_UNKNOWNS_AND_NEXT.md#2026-12-06-순정-wince에서-oem-usb-미디어-연결)

## 2026-12-06 소프트웨어 출력과 OEM APP 검증

- OEM 안전성 후속에서 순정 매니페스트 CRC 반환을 상위 분기에 직접 연결했다. 순정 APP 포맷 워드 검사 및 포맷·보호 API 인자를 별도 검증했다. `171|1` 사용, 동일 버전 허용 및 실제 쓰기 범위는 미확인이다. 후보는 HOLD다. [설치기 검증과 재개 조건](docs/OpenCode-search/installation-recovery/07_RISKS_UNKNOWNS_AND_NEXT.md#2026-12-06-재입수-원본과-app-후보-판정)
- .061 WinCE ROM에서 로더를 제거한 DiskA 사본으로 부팅해 `0x11f60 → 0x11f64`의 Explorer 호출 및 반환값 1을 관측했다. `install.a`와 `.up`의 삭제·이동, 부팅 시 `Part00/Part02` 보호 요청, AVNRecovery의 `/emergency` 전달을 순정 ARM/API 대역으로 확인했다. 다음은 OEM 전체 쓰기·보호 트랜잭션과 실제 중단 후 외부 복구이며, 순정 시작·Explorer 관측으로 설치를 승인하지 않는다. [중단 및 복구 시험](docs/OpenCode-search/installation-recovery/07_RISKS_UNKNOWNS_AND_NEXT.md#순정-시작복구-런처의-중단-상태-대조)
- 순정 `D:/i30_2013` 재확보. 기존 복구 DiskA의 119개와 새 APP의 경로·크기·SHA-256이 전부 일치했다. MAP 전체 CRC 3개와 블록 CRC 76개를 검증했고 무변경 APP 재구성은 순정 헤더·압축 볼륨과 바이트 단위로 동일하다. 원본 `.ver`는 `171|1`이며 설치 영향은 미확인이다.
- 직렬 WinCE 가상폰에서 선택형 DirectDraw와 공급자 생략 GDI 폴백이 각각 ACK 14, 색상 변화, 모의 카메라 선점·복귀, 순정 지도 복귀를 통과했다. NEON BGRA·크로마는 함께 켠 격리 CE ARM 빌드와 기존 바이트 비교를 통과했다. 설치 준비 후보의 디코더는 스칼라 h264bsd이며 DSP와 NEON 실험은 기본 비활성이다. [가상폰과 ARM 검증](docs/hardware/hardware-acceleration/CE_DDRAW_OUTPUT.md#dsp-없이-쓸-소프트웨어-후보)
- APP 후보는 `build/oem-app-candidate-20261206/app-only/`, 순정 APP 복원 쌍은 `stock-app-restore/`다. 후보는 기존 4개 교체, `i30ddraw.dll`을 포함한 4개 추가로 123개다. 후속은 P4의 동일 버전 수용, 실제 쓰기 범위와 무부팅 복구 근거다. 새 검증 환경에서는 먼저 `oem-arm-gates.json`의 CRC 계산과 주입 분기를 구분하고 쓰기·복구를 계측한다. 기존 ARM 대역 결과로 실기 설치를 승인하지 않는다. [후보와 남은 검증](docs/OpenCode-search/installation-recovery/07_RISKS_UNKNOWNS_AND_NEXT.md#2026-12-06-재입수-원본과-app-후보-판정)

## 2026-12-05 순정 H.264 픽셀 완료와 버퍼 반환

- `866b2b6` 이후 .061 순정 ROM의 OAL 등록을 기존 에뮬레이터에서 관측했다. `nk.exe!0x0b008` 콜백 `+0x4c`는 `kernel.dll!0x05ef0`이며 `0x05f1c`에서 현재 VM `KData+0x8c`를 받는다. `--trace-oal-attributes`로 재현한다. 다음 증거는 DMB Lock VA에 대한 `0x05f1c`의 실제 VM과 전후 PTE다. EDMA·L3·D-cache 실동작은 현재 모델의 범위 밖이므로 같은 정적 경로를 재조사하지 않고 새 캡처나 모델이 들어올 때 재개한다. [실행 근거](docs/hardware/hardware-acceleration/GD13MY_H264_FRAME_CONTRACT.md#gwes-호출-모드와-dmb-표면-가시성)
- `f6fbeca` 이후 BSI `0x4c860`의 STOP `2`를 MAF 상태 4에서 소비하는 경로를 연결했다. 화면 상태 `[0x00272714] != 0`에서 `0x56e40`은 overlay를 숨기고 COM 객체 세 개를 Release한다. Lock 포인터는 지우며 호출 내 명시적 Unlock은 없다. ARM 대역으로 재로드 플래그와 화면 상태 네 조합을 확인했다. Bridge `0x1025784c` 및 `0x102575e8`의 모의 MMIO 시험에서 리셋 해제 비트가 0이어도 부트 응답이 들어오면 성공을 반환했다. [타임아웃 뒤 STOP과 리셋 상태](docs/hardware/hardware-acceleration/GD13MY_H264_FRAME_CONTRACT.md#타임아웃-뒤-stop과-리셋-상태)
- .061 `KernelLibIoControl`의 Win32 슬롯 40 선택기를 순정 ARM으로 실행했다. 특권은 `kernel.dll!0x19de0`, 사용자는 `0x19fe8`이다. 커널 모드 GWES는 특권 진입으로 추정하며 그 내부의 활성 프로세스 전환은 VM 프로세스를 유지한다. [GWES 호출 모드와 DMB 표면 가시성](docs/hardware/hardware-acceleration/GD13MY_H264_FRAME_CONTRACT.md#gwes-호출-모드와-dmb-표면-가시성)
- 독립 백엔드는 보류다. 입력·출력·DPB의 마지막 접근 증거가 있을 때만 기존 `i30_dsp_frame_quiesced`를 연결한다. 새 하드웨어 근거나 충실한 모델이 확보되면 `bridge!0x1025784c` 직전 선택된 EDMA CC의 `CCSTAT` 및 대상 채널 완료, 마지막 L3 접근, `DMB!0x56ec0`의 실제 표면 참조 수를 대조한다. 기존 ARM 재현은 `build/dsp-frame-contract/cache-stop-reset/report.json`에 있다. [구현 준비 판정](docs/hardware/hardware-acceleration/GD13MY_H264_FRAME_CONTRACT.md#p2-독립-arm-테스트-골격)
- `df57a48` 이후 공급자 0 풀의 `0x604` 초기 PTE C/B=0과 후속 write-through(`C=1, B=0`)를 순정 ARM 코드 대역에서 검증했다. 출력 래퍼의 CPU/전송 분기 및 픽셀 전후 DSP L2 처리도 연결했다. DMB 프로세스의 표면 alias와 ARM DMA 가시성은 미확인이다. [PTE 및 출력 분기](docs/hardware/hardware-acceleration/GD13MY_H264_FRAME_CONTRACT.md#virtualsetattributes-이후-pte)
- `20a3e26` 이후 `DisplayInit`의 `SurfaceMgr` DWORD 쓰기와 `VirtualSetAttributes`의 PTE 갱신을 확인했다. 로더 기본값은 1, .061 ROM `default.hv`의 설정값은 0이다. 공급자 0 풀이 속성 변경에 성공하면 `kernel.dll!0x101ac`가 ARM PTE C를 1로 설정하고 B를 보존한다. 다음은 `kernel.dll!0x0860c`의 `VirtualCopyEx`에서 `0x604`로 생성한 초기 B 비트와 실제 DMB 매핑을 대조하는 작업이다. 타임아웃 추적은 DMB `0x5c0ec` 및 `videodev!0x1000b274`에서 재개한다. [주소와 근거](docs/hardware/hardware-acceleration/GD13MY_H264_FRAME_CONTRACT.md#061-공급자-선택-초기화)
- `d9a0d1a` 이후 .061 `ddi.dll`의 HAL Lock `0x2fe28`, Unlock `0x2fe44` 및 UYVY 할당 `0x2fbac → 0x7e04`를 연결했다. 공급자 0은 `0xfcdc`의 물리 연속 8 MiB 초기 비캐시 매핑에서 Lock 표면을 할당한다. 실제 공급자 확인은 `0x6ec8`이 읽는 RVA `0x3e990`의 초기화·쓰기 경로, 최종 캐시 속성은 `0xfd18`의 `VirtualSetAttributes(…, 8, 8, NULL)` 이후 PTE가 재개 지점이다. 공급자 1의 할당은 `0x10b44`다. 덤프는 `build/dsp-frame-contract/ddi.dll.rva.arm`에 있다. [표면 매핑 근거](docs/hardware/hardware-acceleration/GD13MY_H264_FRAME_CONTRACT.md#directdraw-표면-주소와-arm-캐시)
- `08586de` 이후 DMB 잠금 표면 VA를 `videodev!0x1000a8f8`에서 COREDLL `LockPages`로 물리 주소화하는 경로와 별도 버퍼 할당 `0x1000d8a4`의 `VirtualCopyEx(..., 0x604)`를 확인했다.
- `f2604fb`에서 순정 프레임 처리·소비량 반환, EDMA PaRAM 설정, 완료 비트와 추가 하드웨어 상태 폴링을 추적했다. 선정된 픽셀 전송 분기는 두 대기를 거친 뒤 DSP 응답을 보낸다. ARM CPU의 픽셀 가시성과 타임아웃 뒤 DMA 정지는 미확인이다.
- 순정 DMB의 UYVY 표면 생성, pitch·입출력 주소 전달 및 입력 큐 반환을 연결했다. 순정 ARM 구간을 API 대역으로 실행해 정상 응답 뒤 `Unlock`, `0x80004001`에서 정상 `Unlock` 앞 오류 분기를 확인했다. 오류 뒤 해당 표면의 최종 수명은 미확인이다.
- 독립 ARM 프레임 수명 시험은 조기 픽셀 접근 및 이전 요청 번호를 거부했고, 격리 뒤 접근 종료 확인과 DirectDraw→GDI 콜백 폴백을 검증했다. 기존 h264bsd 표시 회귀는 네 크기에서 각 3프레임을 통과했다. 재개 조건은 PaRAM 완료 모드, .061 ARM 매핑·캐시 동기화, 실패 뒤 남은 전송 및 DPB 정리다. [주소, 한계와 재현](docs/hardware/hardware-acceleration/GD13MY_H264_FRAME_CONTRACT.md)

## 2026-12-05 TI 코덱과 순정 H.264 대조

- TI 설치 래퍼 8개를 정적으로 추출했다. Linux `.bin`은 i386 런처이며 실제 코덱은 TAR 내 C6000 COFF2 `.l64P`다. 운영체제별 TAR와 내부 파일 해시가 일치했다. 로컬 작업물은 `build/ti-codec-static/`에 보관한다.
- GNU tic6x로 순정 `0x0802/0x0803` 디스패치, 알고리즘 테이블 `0x83d3509c`와 처리 진입 `0x83e28e60`을 연결했다. `0x0a00`의 정적 기능값 `0x0003a1f9`는 타입 6 게이트와 비트 0이 겹친다. `0x3c`는 응답 버퍼 길이다. 순정 테이블과 TI IVIDDEC2의 호출 ABI는 다르며 TI 2.01.007과의 코드 동일성은 미확인이다.
- 실폰 로그에 원본 H.264 스트림이 없어 SPS/PPS 수치는 미확인이다. 현재 AAP 설정은 Baseline 800×480/30을 광고한다. 해당 코딩 크기의 30fps는 Level 3.0의 MaxMBPS를 넘는다. TI의 WVGA 30fps 환산은 EVM의 개별 샘플 계측이다. PC 기존 디코더는 TI QCIF 참조 30프레임과 바이트가 일치했다.
- DSP 응답 버퍼 캐시 처리와 영상 픽셀의 DMA 완료·재사용을 구분한다. 재개 지점은 확인된 순정 알고리즘의 출력 및 타임아웃 뒤 반환 경로다. [정적 근거와 재현](docs/hardware/hardware-acceleration/TI_GD13MY_CODEC_COMPARISON.md)

## 2026-12-05 D: DSP H.264 실행 조건

- `c9fe165`에서 이어서 DMB 순정 APP과 .061 ROM의 좁은 종료·완료 구간을 대조했다. `0x220810`은 `+0x74`의 디코더 슬롯을 정리하고 `0x22081c`는 `+0x18c`의 별도 슬롯 경로다. Bridge의 완료 응답 처리와 픽셀 DMA 반환은 구분한다. 실제 H.264 기능 응답, 픽셀 완료, 캐시 일관성, 부분 실패나 타임아웃 후 안전한 반환은 미확인이다.
- `c13fc16`의 독립 CE SDK 진단은 `build/dsp-admission-ce/`에 있다. `--admission`은 `VID1:`, `DSP1:` 등록 조회와 검색 핸들 반환만 한다. 실제 CE ARM PE의 API 대역 7개 및 프레임 비교 단위 시험 2개가 통과했다. `--video-decoder dsp` 빌드는 산출물 생성 전에 차단된다. `build/dsp-baseline-ce/`의 기존 h264bsd 빌드 세 파일은 기준과 해시가 일치했다.
- `build/dsp-contract-c9fe165/`에 정적 근거, 네 크기의 Annex B 입력·기준 I420 및 검증 보고서를 보관한다. 소프트웨어 I420 16프레임과 패딩 포함 UYVY 16프레임의 검증, 잘못된 순서와 길이 거부를 확인했다. 이어서 순정 코드가 자연스럽게 수행한 버전 응답과 디코더 슬롯 정상 반환을 관측한다. DMA 중단·버퍼 반환이 검증된 경우에만 독립 디코딩과 기존 GDI/DirectDraw 출력 연결을 진행한다. [DSP 실행 조건과 재현](docs/hardware/hardware-acceleration/DSP_H264_ADMISSION.md)

## 2026-12-05 D: CE DirectDraw UYVY 출력

- DSP 가속 보류 후 스칼라 h264bsd + 선택형 DirectDraw 후보를 `build/ddraw-software-closeout/`에 빌드했다. `WM_COPYDATA` 버퍼는 실제 페이로드 크기로 캐시하며 영구 GDI 전환에서 반환한다. ARM 송신 재사용·할당 실패·성장·폴백과 기존 공급자 9개 대역 시험을 통과했다. 기존 NEON은 격리 벤치에서 출력이 일치했고 움직이는 800×480의 디코드 명령 수가 2.42% 감소했다. [비용과 재현](docs/hardware/hardware-acceleration/CE_DDRAW_OUTPUT.md#dsp-없이-쓸-소프트웨어-후보)
- 실험 옵션 `--directdraw-output`은 h264bsd의 I420을 CE 네이티브 투사 창으로 보낸다. CE SDK로 링크한 `i30ddraw.dll`이 UYVY 비디오 메모리 표면을 관리한다. 기본 h264bsd + GDI와 기존 선택형 NEON은 유지했다. 표면·표시권 확보가 실패하면 GDI로 이어간다. 코드 기준은 `ded0d6d`다.
- 실제 ARM PE는 `build/ddraw-integration-ce-r2/`, SDK 출력 DLL 및 9개 ARM 호출 대역 검증은 `build/ddraw-sdk-provider-final/`에 있다. 가속 OFF 빌드 `build/ddraw-baseline-ce/`의 세 바이너리는 `build/integration-ce/`와 해시가 일치했다.
- WinCE 가상폰 시험 `build/ddraw-win-ce-scanout/virtual-phone.json`은 직접 UYVY VID2 면의 적색·녹색, 영상 ACK 14, 터치 순서, 모의 후방카메라 선점·복귀 및 순정 메뉴 반환을 통과했다(`2c4df37`). DLL을 뺀 GDI 폴백은 기존 12 MHz 게스트 USB 클록으로 동일 항목을 통과했다(`build/ddraw-win-ce-fallback-12mhz/virtual-phone.json`). 64 MHz 폴백 시험의 중앙 탭 중복은 별도 기록에 남겼다. Python 92개가 통과했다. 실제 차량 색상·FPS·CPU·후방카메라 연동은 미검증이다.
- 실기 단계는 독립 320×240 DirectDraw 진단과 DSP 장치 등록 조회부터 시작한다. DSP H.264 동작, 버퍼 소유권·완료, 캐시 및 오류 뒤 정리 규약이 확인되기 전에는 DSP 두 출력 조합을 활성화하지 않는다. 실폰과 인증 이슈는 아래 인계에 남긴다. [구성·재현·실기 독립 진단](docs/hardware/hardware-acceleration/CE_DDRAW_OUTPUT.md)

## 2026-12-05 D: 실폰 비교 및 독립 진단 준비

- `aa35886`의 WinCE 빌드를 `build/phone-candidate-aa35886/candidate.img`로 분리했다(`d54e0d7`). 이미지 전체 SHA-256과 FAT 129개 파일을 대조해 CE 바이너리 세 개만 교체했음을 확인했다. `tools/prepare_gd13my_phone_retest.ps1`는 기본값으로 기존 실폰 기준 이미지를, `-Candidate build/phone-candidate-aa35886`에서 후보를 열며 각 실행은 새 상태 DB를 사용한다.
- 기존 실폰 기준의 두 번째 게스트 시작에서 USB AOA, AAP 1.7, TLS 1.2, 서비스 탐색과 첫 화면을 확인했다. 로그는 `build/phone-retest-20261205-104354-276/`의 `gd13my-window-20261205-104540-185036.*`이다. 케이블을 뺀 뒤 호스트 USB 핸들 반환을 확인하고 후보로 전환했다.
- Google Android Auto의 최신 후보는 USB 재열거와 AAP 1.7에 성공했다. 현재 등록된 피어 핀과 다른 단말 인증서가 제시되어 TLS 오류 62에서 중단됐다. 후보 첫 프레임·앱 전환·30분 안정성은 여기서 막혔다. 기준 이미지는 별도의 기존 로컬 인증 진단 프로필을 사용했다. 후보 인증 정책은 유지한다. 후보 로그는 `build/phone-retest-candidate-20261205-104814-352/`다.
- 기준 이미지의 별도 실행은 물리 재연결 한 번 후 자동으로 다시 투사했다. 첫 프레임 관측부터 30분 동안 같은 USB 연결과 출력 패킷 카운터의 증가를 확인했다. 최신 후보의 장시간·3회 재연결·수동 종료 및 재실행, 지도 복귀와 음악 병행은 미해결로 분리했다. [기준 이미지 30분 관측](docs/testing/GD13MY_PHYSICAL_INTEGRATION_AA35886.md#실폰-관측)
- DirectDraw·DSP CE6 ARM 진단은 해시를 대조해 `build/phone-physical-diagnostics-aa35886/`에 분리했다. .061 공식 APP 배포 원본 및 검증된 무부팅 복구 절차는 미확보다. [실폰 절차 · 측정 범위 · 순정 단말 독립 진단](docs/testing/GD13MY_PHYSICAL_INTEGRATION_AA35886.md)

## 2026-12-05 D: 통합 개발 및 WinCE 시험

- `4d36a5e`에서 시작했다. 기존 C: 캐시의 .061 ROM, 순정 GDdNavi, ROM export, 복구 APP 및 지도 이미지, 실폰 기준 이미지를 D:의 `firmware/extracted/GD13MY/`, `research/evidence/phase1-rom.json`, `build/recovery/`로 복사하고 각 SHA-256을 대조했다. 순정 디스크 첫 파티션 사본 `build/recovery/media/stock-diska.img`에서는 내비 실행 파일 해시가 순정 입력과 일치하며 AA 구성 요소 세 개가 없음을 확인했다. 기존 ARM GCC, Python, BearSSL, h264bsd, libusb는 C: 설치를 그대로 재사용하고 신규 대용량 자료와 임시 빌드 파일은 D:에 둔다.
- **CE6 SDK 및 VS2008** (`a404d00`). 사용자 승인 후 Toradex CE6 2.1 SDK를 내려받고 D:로 관리 추출했다. Microsoft VS2008 Professional 평가판 ISO에서 원본 Microsoft 서명 MSI 및 해당 CAB의 ARM 도구를 선별 추출했다. SDK는 `build/integration-tools/ce6-sdk/Toradex_CE600`, ARM 도구는 `build/integration-tools/vs2008-tools/VC/ce`다. ARM 컴파일러 15.00.20720과 링크 9.00.21022.08로 DirectDraw 및 DSP SDK 프로브를 빌드했다. `build/ce6-diagnostics/abi.json`에서 두 PE 모두 `0x01c2`, CE 6.0 GUI를 확인했다. DirectDraw는 `coredll.dll`과 `ddraw.dll`, DSP는 `coredll.dll`만 사용하며 모든 import는 GD13MY .061 export와 대조했다. DSP는 등록 조회와 검색 핸들 반환 범위이다. 프로브는 별도 실행 파일로 보관했고 장치 실행과 설치는 미수행이다. [Toradex SDK](https://developer.toradex.com/windows-ce/knowledge-base/windows-embedded-compact-sdk/) · [VS2008 다운로드 안내](https://developer.toradex.com/windows-ce/knowledge-base/visual-studio-2008/)
- **통합 후보** (`5413056`). `build/integration-ce/`에 기본 스칼라 BGRA, WaveOut/WaveIn, 야간 센서와 제한된 진단을 포함해 재빌드했다. `tools/verify_gd13my_virtual_phone.py --ce-build build/integration-ce`는 SHA-256과 ROM import 목록을 검사하고 일회용 APP 사본에만 바이너리를 교체한다. 원본 이미지나 실폰 기준 이미지는 덮어쓰지 않는다. 벤치 전용 NEON과 기존 소프트웨어 폴백의 구분을 유지한다.
- **순정과 집중 검증**. 순정 디스크의 내비 준비 및 경고 화면을 기본 Python 타이머와 기존 C 블록 타이머로 각각 확인했다. 내비 준비까지 925.406초 및 226.430초였다. D:의 `build/gd13my-block-clock.dll`은 기존 호스트 소스를 재빌드한 것이다. 자료는 `build/integration-stock/`, `build/integration-stock-fast/`에 있다. `build/integration-arm-projection-r5.json`의 ARM API 대역에서 TLS, 3회 연결, 영상 ACK와 후방카메라 선점·복귀를 확인했고 각 연결 종료 후 추적 메모리 잔류는 0이었다. WaveOut/WaveIn 오류 및 반복 반환 대역은 `build/integration-wave-host/result.txt`에 있다. 기존 스칼라 대 NEON 크로마 비교를 다시 실행해 18개 I420 프레임의 해시가 일치했다(`build/integration-neon-compare/report.json`). 실제 WinCE 하드웨어에서 NEON은 실행하지 않았다.
- **전체 WinCE 통합**. `build/integration-native-replug-fast/virtual-phone.json`(395.083초, 종료 코드 0)에서 USB 3세션 모두 상호 TLS, 터치, 영상 ACK(14/4/4), 화면 반환을 통과했다. 모의 후방카메라 이벤트에서 터치 차단과 투사 복귀를 확인했다. 순정 메뉴 복귀 후 수동 재실행에서도 새 영상 ACK를 받았다. 별도 재생 시험 `build/integration-native-audio-fast/virtual-phone.json`(232.950초, 종료 코드 0)은 WinCE WaveOut 큐 등록, PCM 재시작 ACK, 수동 종료와 재실행을 통과했다. 드라이버 버퍼 반환·실패 복구는 위 호스트 대역 결과이며 차량 음향 출력과 실제 드라이버의 버퍼 반환은 미확인이다. `test_gd13my*.py` 90개와 `test_aare_neon_bgra.py` 1개가 통과했다.
- **실폰 준비** (`9a11398`). D:의 물리폰 기준 이미지와 지도 디스크, ROM, Python, libusb를 `tools/prepare_gd13my_phone_retest.ps1` 사전 점검으로 확인했다. 이후 확인한 USB 포트가 있을 때만 `-Launch -UsbPort BUS-PORT`로 이전 실폰 기준 이미지의 별도 에뮬레이터 세션을 연다. 이번 통합 후보와 기존 실폰 기준 이미지는 용도가 다르며 이번 작업에서 실폰은 연결하지 않았다.
- **재개 지점**. 미확인 항목은 이전 실폰 기준 이미지의 실제 USB 재연결, 통합 후보의 실폰 동작, 실제 CE DirectDraw 표면 수명, DSP 디코딩 및 버퍼 소유권, 실제 후방카메라 우선권과 NEON 호환성이다. 독립 프로브와 기본 스칼라 경로부터 유지한다. 미복구 순정 APP 배포 파일의 상태는 아래 복구 기록을 따른다. 종료 직전 여유 공간은 D: 91.66 GiB, C: 6.88 GiB였다.

## 2026-12-05 D: h264bsd 디코더 실험

- 현재 임시 작업 폴더는 `D:\gd13my-h264-neon`이다. `experiment/internal-temp-stability`의 `f2341af`에서 로컬 얕은 복제로 이어갔다. 기존 C: 작업 폴더와 도구·h264bsd 캐시는 보존했다. SDK, 펌웨어 및 전체 에뮬레이터 이미지는 확보하거나 다시 생성하지 않았다.
- `--h264-neon-chroma`는 가상 LCD 시험 전용이다. h264bsd 내부의 화면 경계에 닿지 않는 8×4 및 8×8 크로마 양축 분수 보간만 실험 대상이다. 스칼라 디코더, 경계 처리, BGRA 및 배포 기본값은 유지한다. 라이선스 검토와 계측 조건은 [h264bsd 최적화 결과](docs/android-auto/aare/H264_OPTIMIZATION_RESULTS.md#9-2026-12-05-cortex-a8-크로마-보간-실험)에 있다. 실제 GD13MY WinCE의 NEON 사용 가능 여부와 실기 FPS는 미확인이다.
- `tools/verify_h264_neon_chroma.py`로 정지·이동 합성 스트림 18프레임의 I420 전체 해시를 대조했다. 800×480 이동 영상의 디코더 모의 명령 슬롯은 218,397,485 → 211,884,992 (-2.98%)였고, 피크 힙은 양쪽 5,122,666바이트였다. 계측 훅을 끈 3회 벽시계 중앙값은 6.19초 → 5.75초로, 스칼라 측 편차가 컸다. 결과와 시험 PE는 `D:\gd13my-h264-neon\build\h264-chroma-report\`에 저장했다. 정지 영상은 기존 경로만 실행했다.
- 코드 커밋은 `561957b`다. GD13MY 및 기존 NEON BGRA Python 시험은 81개 통과·9개 건너뜀이었고, 가상 LCD 시험 플래그 없이 새 NEON 옵션을 켜면 빌드가 거부된다. 실기 검증 전에는 기본값을 바꾸지 않는다. 재개 시 같은 D: 폴더의 보고서와 기존 fast-copy 결과를 먼저 확인한다.

## 2026-12-05 오디오·영상·USB 소프트웨어 안정화

- C: 임시 브랜치 `experiment/internal-temp-stability`의 `aa40b16`에서 이어갔다. 기존 Python/Unicorn·ARM GCC·MSVC·h264bsd/BearSSL을 재사용했다. 작업 폴더 약 35 MiB 중 빌드 산출물은 약 0.9 MiB이며 C: 여유 공간은 약 2.98 GiB다.
- **P0 오디오** (`a66b544`, `1927718`). 이전에는 세션 마지막 close가 실패하면 드라이버가 가진 헤더와 PCM 버퍼의 포인터를 잃었다. 이제 DLL에서 재생·캡처 각각 하나의 소유권을 관리한다. reset → 준비된 헤더 반환 → close 성공 뒤에만 메모리를 해제한다. 드라이버가 실패를 반환하면 그 방향의 버퍼를 보존하고 다음 시작에서 남은 정리를 재시도한다. 영구 실패 중에는 해당 방향의 새 오디오를 열지 않는다. Windows 호스트 대역 `tests/test_ce_wave.c`는 재생 중 분리, 양방향 reset·헤더 반환·close 오류, 부분 준비·큐·시작 실패, 실패 후 12번 재연결을 통과했다. Visual Studio 개발자 셸에서 `cl /std:c11 /D_WINMM_ /Isrc/ce tests/test_ce_wave.c src/ce/ce_wave.c`로 재현한다. 실제 드라이버에서 영구 오류가 날 때의 복구와 DLL 재로드는 미확인이다.
- **P1 영상** (`c0aec81`). 디코더의 I420 출력에서 재사용 BGRA 버퍼로 직접 변환한다. 버퍼는 코딩 크기가 커질 때만 증가하며 할당 실패를 반환한다. 기본 h264bsd와 스칼라 BGRA, 선택형 RGB565 및 폴백은 유지한다. 기존 ARM 계측의 비용은 H.264 디코드 88.057ms, BGRA 변환 36.611ms였다. 이번에는 Cortex-A8 Unicorn에서 실제 h264bsd C 변환과 NEON을 4개 크기의 전 픽셀로 대조했다. 800×480의 실행 블록 명령 슬롯은 17,282,901 → 3,222,268이었고 픽셀은 동일했다. 이 수치는 컨버터만 측정한 것으로 실기 시간이나 FPS는 미확인이다. `--neon-bgra`는 `--virtual-lcd-bench`에서만 사용 가능하다. 320×240 및 800×480 RGB565 거부→BGRA와 BGRA 할당 오류의 ARM 대역 확인도 통과했다. [기존 h264bsd 비용 분석](docs/android-auto/aare/H264_OPTIMIZATION_RESULTS.md)
- **P2 USB** (`29651bc`). 실제 USB 데이터 링크를 PC 수신기로 넘길 때 읽기 작업을 마치고 실행기를 종료한 뒤 별개 제어 핸들을 반환한다. 로그 기록이 실패해도 정리하고, 넘기지 못한 데이터 링크는 닫는다. UI 수동 닫기는 cancel 신호 후 네이티브 워커의 종료를 확인해 창을 제거한다. 관련 Python 단위 시험과 기존 반복 종료 시험은 통과했다. G:가 돌아오면 아래 3세션 가상폰 시험과 실제 CE 드라이버 종료 동작을 별도 확인한다.
- **검증 범위:** Python 87개 통과·9개 건너뜀, WaveOut/WaveIn 호스트 오류 시험 통과, ARMv4T 재생 전용과 재생·캡처 오브젝트 컴파일 성공. `build/low-storage-mock-import-neon-bench/`는 모의 import 번호로 ARM 링크한 검증물이다. `build/low-storage-p0/bench-link.log`에 기존 h264bsd 및 newlib wchar 경고가 남아 있다. 이미지 복구, CE SDK 설치, 신규 실폰·실기 시험은 수행하지 않았다.

## 2026-12-05 내부 저장장치 임시 개발

- G:를 사용할 수 없어 C:의 Codex 작업 폴더 `gd13my-internal`에 원격 최신 `7325954`를 깊이 1로 복제했다. 사용자가 기록한 `5101468` 이후 두 선행 커밋이 원격에 있었다. 임시 브랜치는 `experiment/internal-temp-stability`다. 클론과 빌드 산출물을 합쳐 약 34 MiB, 빌드만 약 0.4 MiB였다. 시작 여유 공간은 3.27 GiB였고 검증 후 약 3.01 GiB였다. 기존 Python/Unicorn, ARM GCC, h264bsd와 두 로컬 사본의 해시가 일치한 `aasdk.pb`를 재사용했다. 펌웨어 및 이미지 다운로드·복원 없이 수행했다.
- **가상 터치와 USB:** 기존 C: 로그 `../work/replug-3-timeout-fix/virtual-phone.json`에서 첫 세션의 다섯 제스처와 807ms 홀드, 중간 UP 없는 드래그, 처음 두 세션의 영상 ACK 12/4와 분리 후 표시 해제를 확인했다. 이전 3회 전체 시험은 980초에서 종료했다. 직렬 로그에서 세 번째 Vbus ON이 이전 USB 콜백 반환과 순정 USB 분리 상태보다 앞섰다. `1a009e8`은 한 제스처씩 보내고 영상 버스트 이후 홀드·드래그에 별도 시간을 부여한다. 새 연결은 같은 세션의 투사 해제와 순정 USB 분리 로그를 모두 기다린다. 수동 재실행은 리스너가 준비된 뒤 새 가상폰을 붙이며, 성공 판정은 새 TLS와 영상 ACK·화면을 요구한다. 새 코드의 단위 경로는 검증했고 3세션 전체와 수동 재실행의 에뮬레이터 종단간 결과는 미확인이다.
- **SDK와 진단:** Toradex CE 6.0 SDK 후보의 다운로드 약관과 VS2005/2008 CE ARM 도구가 필요하다. Microsoft VS2008 평가판 ISO의 응답 크기는 3,554,287,616바이트로 현재 여유 공간을 넘었다. 로컬 VS18/Windows 10 데스크톱 SDK를 사용해 DirectDraw 소스를 x64 GUI로 컴파일·링크했다. CE ABI 검사기는 이를 거부했다. DSP는 `VID1:` 등록 검색과 검색 핸들 닫기만 수행한다. 성공·미등록·닫기 실패의 호스트 대역 시험 3개가 통과했다. `0d501b2`에서 정리 오류 기록을 추가했다. 실제 CE 컴파일·링크는 사용 가능한 CE6 ARMV4I SDK와 레거시 `VC/ce`를 확보한 뒤 `tools/build_ce_sdk_probes.py build`로 재개한다. [공급사 SDK](https://developer.toradex.com/windows-ce/knowledge-base/windows-embedded-compact-sdk/) · [레거시 도구](https://developer.toradex.com/windows-ce/knowledge-base/visual-studio-2008/)
- **영상·오디오:** `3283fde`에서 선택형 RGB565의 GDI 블릿이 거부되면 해당 스트림의 16비트 버퍼를 반환하고 다음 프레임부터 BGRA만 변환한다. 기본 h264bsd/BGRA와 실험 비활성화 정책을 유지한다. 320×240과 800×480의 ARM/Unicorn API 대역에서 각 3프레임을 검증했다. RGB565 허용 시 3회 16비트 블릿, 거부 시 16비트 1회 뒤 기본과 일치하는 BGRA 3회였고 추적 자원 잔류는 0이었다. 모의 import 실행 파일과 재현 스크립트는 `build/internal-rgb565-check/`에 있으며 CE 배포용으로 사용하지 않는다. 오디오는 wave reset→unprepare→close 성공 뒤 메모리를 해제한다. 드라이버가 종료를 계속 거부할 경우 세션 종료 뒤 반환을 보장하는 경로가 없어 후속 검증 대상으로 남겼다.
- **시험·병합 재개:** `test_gd13my*.py` 78개 통과·9개 건너뜀. G:가 돌아오면 원격 임시 브랜치를 fetch해 작업 단위별 커밋을 대조한다. 원래 G:에 있던 미커밋 시험 수정과 `tools/verify_gd13my_virtual_phone.py`가 겹칠 수 있으므로 그 차이를 먼저 확인한다. 기존 복구 이미지로 `--stream-frames 12 --cycles 3 --restore-map --stock-ui --auto-preferences off --reopen`을 실행해 세 번째 새 세션과 수동 종료·재실행을 확인한다. 미복구 OEM APP 자료와 실제 차량 작업은 아래 기록을 따른다.

## 2026-12-04 저장장치 복구

- 작업 루트는 `G:\i30-gen2-android-auto`다. G:는 SanDisk Cruzer Blade USB이며 NTFS `GD13MY_DEV`로 복구했다. 기존 문서의 E:/F: 절대 경로와 이전 `build/` 폴더명은 시험 당시 기록이다. 현재 명령에는 아래 복구 경로를 사용한다. 파손된 E:/F:는 복구 입력으로 사용하지 않는다.
- 원격 기준 `c10e0b0`에서 복제했고 미푸시 DirectDraw SDK 진단 커밋 `3ebc8cf432010831e964eaf4182604befffd30f2`를 세션에서 Git 객체까지 복원했다. OpenCode 스냅샷에서 미커밋 파일 80개를 복구했다. 기존 추적 변경의 34개 파일, 2,524 삽입 및 162 삭제가 유실 직전 기록과 일치한다. 파일 목록은 `build/recovery/integrated-snapshot-files.txt`다. 미추적 자료 전체의 동일성은 확인되지 않았다.
- .061 순정 커널과 GDdNavi.exe, 119개 APP 파일을 포함한 순정 eMMC 시험 이미지, 이전 실폰 시험과 가상폰에 쓰인 APP 파티션 사본을 C: 캐시에서 찾았다. 기존 ARM GCC·protoc·Python·BearSSL·h264bsd는 `%LOCALAPPDATA%`에서 재사용한다. 고정 AASDK 스키마, ROM 해제 스크립트 및 ROM export를 복원했다. 공식 배포 원본 `APP.hdr`·`APP.spd.000`과 최종 PC 설치 후보의 원본 패키지는 미확보다. [현대차 구형 내비게이션 업데이트 종료 공지](https://update.hyundai.com/KR/KO/updateNoticeView/bWj0vy)
- 재빌드한 `i30aa.exe`, `i30nav.dll`, `i30usb.dll` 세 파일의 SHA-256은 이전 최종 PC 후보 기록과 각각 일치했다. 복구본의 단위 시험은 146개 통과, 5개 건너뜀이었다. ARM 모의 P1 진단은 4개 해상도에서 통과했다. 실제 CE SDK 링크와 실폰·실차 시험은 미확인이다.
- 순정 전용 이미지의 부팅은 WinCE LCD와 터치 보정 화면까지 확인했다. 순정 전용 시험은 지도 준비 전에 대기 상태에 머물렀다. 재생성한 Android Auto 시험 이미지는 1차에 520초 제한으로 버전 교환까지만 진행했고, 재시험은 545.055초에 종료 코드 0으로 끝났다. 순정 내비 메뉴, 상호 TLS, H.264 첫 프레임·영상 ACK, VIDEO STOP 뒤 순정 지도와 USB 콜백 종료를 확인했다. 진단 옵션을 끈 빌드 문제를 수정한 뒤 ARM/API 모의 TLS 및 투사도 통과했고, 진단을 켠 세 바이너리의 SHA-256은 그대로였다. 증거는 `build/recovery/stock-test.log`, `ce-fixture-profile-r2-arm.log`, `rebuilt-aa-virtual-r2/virtual-phone.json`이다.
- 원본 캐시와 G:의 4,094,689,280바이트 순정·지도 이미지 SHA-256이 일치했다. 복구 이미지의 매니페스트에 용도를 명시했다. C: 원본 캐시와 G: 복구본을 독립 사본으로 보존하고, 원본 배포 패키지를 되찾으면 같은 백업 목록에 추가한다.
- 다음 재개 지점은 복원한 기본 동작의 검증 결과를 바탕으로 기존 재연결 시험을 이어가고, 원본 패키지 백업을 찾은 뒤 이전 APP 무결성 검증을 복구하는 것이다. 신규 기능과 내비게이션 업데이트는 보류한다.

### 2026-12-05 OEM 설치 준비

- 순정 full/compact DiskA를 읽기 전용으로 확인했다. 양쪽 모두 파일 119개이며 `Model.bin`은 기존 배포 CRC와 일치했다. 공식 배포 APP 쌍·설치기·매니페스트는 미확보이며, repacker는 원본 SHA-256 쌍을 요구한다. 같은 HW의 원본 `APP.hdr`, `APP.spd.000`과 패키지 매니페스트를 확보하면 `ARCHIVE_HASHES`부터 대조한다. APP 외 쓰기 범위 및 APP 부팅 불가 시 공식 복구가 확인될 때까지 설치는 보류한다. [원본 목록과 재개 조건](docs/OpenCode-search/installation-recovery/07_RISKS_UNKNOWNS_AND_NEXT.md#2026-12-05-원본-및-복구-준비-대조)

### GitHub 외 별도 백업 대상

| 자료 | 현재 위치 |
| --- | --- |
| 순정 GD13MY ROM과 내비 PE | `firmware/extracted/GD13MY/BSP/0002dfc7_kernel`, `firmware/extracted/GD13MY/APP/00d12869_GDdNavi.exe` |
| 순정 앱·지도, 이전 시험 이미지 및 SHA-256 매니페스트 | `build/recovery/media/`, `build/recovery/aa-phone-reference/`, `build/recovery/aa-virtual/` |
| 재빌드한 CE 수신기, PC 가상폰 이미지와 복구 재현 증거 | `build/recovery/ce/`, `build/recovery/rebuilt-aa.img`, `build/recovery/rebuilt-aa.json`, `build/recovery/` 시험 로그 |
| 다시 확보할 자료 | 동일 .061 OEM 전체 패키지와 OEM APP 파일 쌍. 비공개 인증 자료는 출처·보관 위치만 기록하고 내용과 개인키는 공유하지 않는다. |

## 환경과 구현

- 개인 소유 2013년형 현대 i30 표준형 2세대 순정 내비게이션 GD13MY(.061 한국형)에 Android Auto를 추가하고 영상 성능을 개선한다. 대상은 WinCE 6.0 ARM/OMAP 계열이다. 호스트는 Windows, PowerShell, Python과 Unicorn 기반 WinCE 에뮬레이터를 사용한다.
- WinCE 쪽에 AOA USB, TLS, AAP 투사, 터치·오디오, 순정 메뉴 진입 및 지도 복귀 경로가 있다. 최종 PC 후보는 Android Auto 수동 실행을 지원하며 자동 실행·자동 동의는 기본 OFF다. 배포 기본 영상 경로는 소프트웨어 h264bsd와 BGRA/GDI다.
- 유실 전 최신 PC 후보와 상당량의 소스·시험 작업은 로컬에 있었다. 기준 HEAD는 `0ea958f`였다. 기존 미커밋 변경은 USB/TLS/AAP·화면/오디오·에뮬레이터·패키징과 관련 문서 및 시험을 포함한다. 이어서 검증할 때 이 상태와 Git 기준을 구분한다.

## P0 설치 준비 및 회귀

- **이번 재검증:** 순정 119개와 후보 122개 파일 검증 통과. 후보는 순정 115개 동일, 4개 교체·3개 추가다. 기존 빌더로 후보 구성 파일을 재패킹한 결과는 고정 매니페스트와 바이트 단위 해시가 일치했다. 순정·후보 각각 헤더 1바이트와 압축 볼륨 1바이트를 변경한 독립 사본 4개를 모두 종료 코드 1로 거부했다. GD13MY 단위 시험 78개 통과·1개 건너뜀, APP 출력 경로 시험 1개 통과. 증거는 `build/p0-handoff-20261204/`의 `preflight-*.json`, `corruption-results.json`이다.
- **이번 순정 WinCE 부팅:** 기존 `build/gd13my-boot/diska.img`의 전체 FAT 파일 119개를 순정 APP 매니페스트와 읽기 대조했다. 4.5 MHz 게스트 클록 및 기존 에뮬레이터 보정으로 첫 LCD 10.198초, 순정 내비 준비 110.246초와 경고 화면을 확인했다. 동일 조건의 메뉴 시험에서는 경고 화면에 에뮬레이터 터치를 입력한 뒤 NAVIMENU 응답 및 지도를 확인했다. 초기 기본 클록 시험은 제한 내 내비 준비에 도달하지 못했다. `stock-reference-r4-boot-result.json`, `stock-reference-r5-menu-result.json`, 대응 PNG와 `run-stock-reference-r5.py` 참고.
- **이번 가상폰 통합 1차:** 480초 제한에 도달해 종료 코드 1. 순정 부팅·메뉴, TLS, 터치, PCM 재시작 ACK, 카메라 선점·복귀와 카메라 중 터치 억제를 관측했다. 영상 ACK는 5/12였으며 순정 UI 복귀까지 완료하지 못했다. `candidate-integration/virtual-phone.json`의 종료 상태는 `time_limit`이다.
- **이번 가상폰 통합 재시험:** 동일 후보, 720초 한도에서 205.144초 만에 종료 코드 0. 순정 메뉴 수동 진입·TLS, 영상 12/12 ACK, 복합 터치, PCM 재시작 ACK, 카메라 선점·복귀 및 터치 억제, 투사 창 해제를 확인했다. 세션 후 순정 지도 픽셀 판정은 이 시나리오의 통과 조건에 포함되지 않았다. `candidate-integration-r2/virtual-phone.json` 참고.
- **기존 검증:** 같은 PC 후보의 WinCE 가상폰에서 순정 메뉴 수동 진입, TLS, 영상 12/12 ACK, 터치, PCM 재시작, 후방카메라 선점·복귀를 관측했다. 별도 VIDEO STOP·MUSB OUT 정체 시험에서 순정 지도 반환을 관측했다. 3세션 가상 재연결은 영상과 창 반환을 확인했으나 첫 세션의 복합 터치 순서 실패로 전체 FAIL이다. 이전 실폰+에뮬레이터 시험에서는 물리 재연결 후 수동 실행 3/3 성공, 자동 재개 0/3이었다. 앱 목록의 종료와 음악 자동 일시정지는 미해결이며 최종 후보의 실폰 결과는 미확인이다. [기존 시험 증거](docs/testing/GD13MY_GPT_HANDOFF_20261203.md#최종-pc-app-후보와-oem-설치기-검증)
- **순정 USB 적용성:** 순정 업데이트 경로는 우선 검토 대상으로 유지한다. OEM 설치 단위는 APP 같은 컴포넌트다. 기존 정적·ARM/API 모의 연구는 무결성 거부 분기와 상태 파일·쓰기 보호·포맷 분기를 확인했다. 이 근거로 실제 저장장치 쓰기 범위, APP 외 영역 보존 또는 복구 성공을 확정할 수 없다. 순정 USB 실기 적용 판정은 **보류**다. [설치 및 복구 연구](docs/OpenCode-search/installation-recovery/00_OVERVIEW.md)
- **복원과 설치 전 조건:** 같은 HW 리비전·부품 번호·순정 버전과 공식 복원 세트를 대조한다. .061 순정 APP 헤더/압축 볼륨 및 매니페스트를 오프라인 보관한다. 실제 설치 판단에는 APP 이외 영역 미기록, 독립적인 공식 USB/SD 복구(순정 APP 부팅 불가 포함), 설정·지도 백업/복원 및 전원 중단 복구, 별도 사용자 승인에 대한 근거가 필요하다. 모두 실기 미확인이다. [복원 안전 조건](docs/safety/PHASE6_BRICK_RISK_ASSESSMENT.md)
- **다음 P0:** 최종 후보의 `replug`을 새 출력 경로에서 재현한다. `final-replug/virtual-phone.json`의 `cycles[0].touches`에서 첫 드래그 중 (550,350) 이동점 전에 (250,170)에서 UP→DOWN이 들어온 지점부터 입력 큐·ACK 타임라인을 단일 `integration`과 대조한다. 원인은 미확인이다. 통합 회귀 후 공식 복구 조건 및 보호 영역 근거를 검토한다. 실폰 인증·앱 종료·장시간 음성·실차 카메라 우선권은 승인된 후속 시험으로 남긴다.

## P1 하드웨어 가속

- 고정 ARM 실험은 `src/ce/experiments/`에 있다. `ce_dsp_h264_probe.c`는 DSP 요청 크기, 슬롯, 입력 범위, 오류별 정리 순서를 모의 실행한다. `ce_ddraw_uyvy_probe.c`는 UYVY 화소, 피치·용량 거부, 표면 손실 복구, 반환 및 점유 전환을 모의 실행한다. 진단 PE에는 실기 `VID1:`·DirectDraw 호출이 없다.
- 영상 코어는 실험 매크로와 스트림별 `i30_video_set_overlay` 호출을 모두 사용한 경우에 UYVY 출력을 선택한다. 기존 h264bsd가 디코딩하고, 모의 오버레이 불가 시 같은 프레임을 BGRA/GDI로 출력한다. 점유가 없으면 표시를 거부하며 입력 중 표시권 상실, 디코드 오류, 명시적 반환과 종료에서 표면을 해제한다. 실험 빌드는 기존 AA 배포 또는 APP 빌드에 연결하지 않았다. [순정 가속 연구](docs/Antigravity-search/hardware-acceleration/06_CODEX_HANDOFF.md) · [가속 인계](docs/hardware/hardware-acceleration/FINAL_HANDOFF.md)
- 2026-12-04 ARM/Unicorn 검증에서 DSP 32개 수명주기·2개 입력 경계, DirectDraw 36개 수명주기 시험을 통과했고 추적 자원 잔류는 0이었다. 320×240, 480×272, 640×360, 800×480 합성 30fps 입력을 해상도별 30프레임씩 BGRA·모의 UYVY·강제 GDI 경로에 공급해 프레임 수, 픽셀 및 UYVY 패딩을 대조했다. 전체 Python 단위 시험 150개 통과·1개 건너뜀. 실험 옵션을 끈 ARM BGRA 프로브는 동일 빌드 조건에서 이전 커밋과 바이트 단위로 일치했다. 실행 파일, `report.json`과 `baseline-parity.txt`는 로컬 `build/p1-accel-20261204-final/`에 있다.
- 다음 재개 지점은 승인된 시험에서 DSP 출력 버퍼의 소유권·완료·동기화 및 실제 CE DirectDraw 표면 수명과 지도·DMB·후방카메라 우선권을 확인하는 것이다. 실기 제공자 구현과 DSP 디코더 전환은 이 계약이 확인된 뒤 진행한다. 800×480 30 FPS 실측과 CPU 절감은 미확인이다.

재현은 프로젝트 루트에서 실행한다. 출력 경로는 매 실행 새 디렉터리를 지정한다.

```powershell
$cc = "$env:LOCALAPPDATA/i30-phase5-tools/arm-gnu-14.2/bin/arm-none-eabi-gcc.exe"
python tools/verify_gd13my_accel.py --compiler $cc --h264-source build/ce-video-dependency/h264bsd --output build/p1-accel-replay --frames 30
```

### CE SDK 독립 진단

- **DirectDraw:** `src/ce/experiments/ce_ddraw_sdk_probe.cpp`는 CE 6.0 SDK의 `windows.h`와 `ddraw.h`를 직접 사용한다. 기존 모의 진단은 오류와 자원 반환을 재현한다. 이 소스는 실제 SDK 호출에서 얻을 정상 협력 모드, 미표시 320×240 UYVY 표면의 생성·읽기 전용 잠금·피치 및 HRESULT를 디버그 출력에 기록하도록 준비했다. 표면에 픽셀을 쓰거나 표시하지 않는다. [CE DirectDrawCreate](https://learn.microsoft.com/en-us/previous-versions/windows/embedded/aa451583(v=msdn.10)) · [CE 6.0 BSP 호출 예시](https://community.nxp.com/pwmxy87654/attachments/pwmxy87654/imx-processors/9897/1/481-WCE600_MX51_ER_1104_ReferenceManual.pdf#page=111)
- **빌드 재개:** ARM 대상 CE 6.0 SDK Win32 애플리케이션 프로젝트에 위 단일 소스를 넣고 SDK의 `coredll.lib`와 `ddraw.lib`를 연결한다. 산출물은 별도 `build/` 디렉터리에 둔다. 현재 PC에서는 CE SDK를 찾지 못해 CE 바이너리의 컴파일·링크와 GD13MY 동작은 미확인이다. APP 및 Android Auto 배포 설정과 기존 설치 후보는 그대로다.
- **집중 검증:** PC 호출 대역으로 성공·실패 및 정리 순서 11개를 통과했다. CE ABI 검증은 별도 단계다. 로컬 증거는 `build/p1-sdk-probe-check/result.txt`에 있다.
- **DSP:** 기존 모의 수명주기 시험을 유지한다. 초기화 성공과 슬롯 반환의 계약, 부분 초기화 실패 후 정리 책임, 매핑의 소유자·수명 및 DMA 완료 시점을 확인한 뒤 실제 프로브를 구성한다. 모의 종료 시 강제 자원 회수는 시험 대역의 동작이며 순정 드라이버의 보장이 아니다. 이번에는 실제 드라이버 호출을 추가하지 않았다.

## 필요한 파일만 열기

| 대상 | 경로 |
| --- | --- |
| WinCE AAP·USB·TLS·표시·오디오 | `src/ce/ce_aa_projection.c`, `ce_aa_usb_client.c`, `ce_aa_tls.c`, `ce_aa_native_display.cpp`, `ce_wave.c` (모두 `src/ce/`) |
| 호스트 USB·WinCE 구동 | `src/i30_receiver/usb_winusb.py`, `tools/gd13my_usb_pc.py`, `tools/view_gd13my.py`, `tools/verify_gd13my_virtual_phone.py` |
| APP 도구 | `tools/build_gd13my_app_archive.py`, `tools/verify_gd13my_app.py`, `tools/build_gd13my_diska.py` |
| 기존 상태와 증거 | [상태](docs/PROJECT_STATUS.md) · [다음 작업](docs/NEXT_TASKS.md) · [기존 인계](docs/HANDOFF.md) |
| 유실 전 최종 PC 후보·순정 복원 자료·검사법(기록 경로) | `build/gd13my-final-app-20261204/release-pc/`의 `PC-RELEASE-NOTES.md`, `Verify-PC-APP.ps1`, `pc-app-candidate/`, `pc-app.img`, `stock-app-restore-pc/`, 두 무결성 매니페스트. 상위 `run-candidate.ps1`에서 시나리오 인자 확인 |
| OEM 연구 원본/산출물 | `docs/OpenCode-search/installation-recovery/`, 로컬 `build/gd13my-oem-recovery-20261204/` |
| 원본 및 시험 지도 입력(로컬) | `firmware/original/`, `firmware/extracted/GD13MY/`, `%LOCALAPPDATA%/i30-gd13my/codex-auth-map-cache/gd13my-media-v2.img` |

기준 커밋은 `0ea958f`(OpenCode 설치·복구), `b9010d3`(Antigravity 하드웨어 가속), `0e7cb1c`(Codex ARM 게이트 및 APP 복원 검증), `1d0acac`(TLS/AOA/AAP 통합)이다. 이 인계 자체의 커밋은 `git log -1 -- AGENT_README.md`로 찾는다.

## 개발 방식과 안전 범위

- 기존 코드·시험·연구를 재사용한다. 필요한 변경과 시험만 수행하고 과설계·반복 분석을 줄인다. 가능한 작업은 자율적으로 진행하고 사용자 개입이 필요한 경우만 요청한다. 주요 단계에서 간결히 보고하고 정적 관측, 추론, ARM/API 모의, 가상폰, 에뮬레이터 연결 실폰, 실기기 결과를 구별한다. 검증된 변경만 선별하여 GitHub에 반영한다.
- `rg`, Git, Python/Unicorn, 기존 ARM GNU 툴체인 및 LeanREA를 사용한다. 복구 시작 시 Serena, Code Review Graph, RTK, Ponytail, Caveman은 CLI PATH에서 찾지 못했다. 이전 RTK 실행 파일도 복구본에서 미확보다. Serena(심볼 탐색), Code Review Graph(의존성·영향), RTK(출력 압축), Ponytail(실용적 구현), Caveman(간결한 보고)은 설치 및 지원 여부를 먼저 확인해 유용할 때 사용한다. 미지원 도구는 강제 설치하지 않는다.
- PC와 에뮬레이터로 한정한다. 원본 펌웨어 변경·삭제, 기존 미커밋 변경 초기화, 승인 범위 밖 저장장치 포맷·삭제·쓰기와 실제 기기 업데이트·하드웨어 제어 금지. 이번 복구에는 식별한 G: 포맷과 복구본 쓰기 승인이 있었다. 부트로더와 기존 설치기 보호·무결성 검사를 수정하지 않는다. BSP·커널·MICOM·파티션 변경을 금지한다.
- 인증서·개인키 등 민감한 자료와 원본 펌웨어를 업로드하지 않는다. 미검증 결과를 성공으로 보고하지 않고 무관한 파일을 일괄 커밋하지 않는다. 기존 연구를 새 근거 없이 처음부터 반복하지 않는다. 새 시험 출력 경로와 독립 게스트 상태를 사용한다.

## 레이아웃 확장 개발 후보

`0e72c4f`의 기존 APP은 `build/native-faces-lcd/app/GD13MY`에 보존한다. `tools/probe_gd13my_native_layout.py`는 이 APP 두 파일의 해시를 확인한 뒤 별도 경로에 시험 APP을 생성한다. `--probe-directory`는 등록 시험용으로만 사용한다. 메인 메뉴에서 기존 순정 이벤트·자막을 유지하며 부모 컨트롤의 위치와 상태별 비트맵을 함께 재배치한다. 시스템 정보 레코드의 복사본을 120번째 슬롯으로 옮겨 기존 GUID 조회와 슬롯 조회를 구별한다. 독립 화면의 새 이벤트 처리기는 별도 검증 대상이다. 실기 설치 HOLD.

이 작업은 사용자 요청에 따라 화면 유무와 관계없이 WinCE 인스턴스 하나만 실행한다. 다음 이미지를 부팅하기 전에 이전 게스트의 종료를 확인한다. 최초 경고창은 내비 프로세스 등록이 끝난 뒤 활성 동의 버튼을 확인하고 한 번 입력한다. 이후 지도 로딩 중에는 대기한다.

## 실기 타당성 우선

사용자 참고 이미지의 통합 홈은 실시간 순정 지도, 현재 소스의 AV 정보와 제어, 하단의 순정 바로가기가 동시에 보이는 화면이다. 별표 빠른 메뉴 및 새 메뉴 버튼 배치는 별도 연구다. 개발 후보를 순정 부팅 기본값이나 설치 매체로 승격하지 않는다. 대상 본체의 RAM·저장공간 및 CPU/GPU 부하, 안전 화면의 선점·복귀에 대한 근거가 필요하다. 지도 뷰포트 연구는 폐기용 APP을 사용하고 기준 APP은 보존한다.

폭 400 진단에서 지도는 왼쪽에 표시됐으나 오른쪽 터치가 지도 선택으로 처리됐다. 재현과 게스트 계측값은 `docs/testing/GD13MY_NATIVE_LAYOUT_PROBE.md`를 참조한다. PC 전용 진단 APP은 `build/native-viewport-observed/app/GD13MY`이고 실기 설치는 HOLD다.

순정 내비 재배치 후보는 `tools/reflow_gd13my_native_pages.py`로 별도 출력한다. WinCE에서 새 목적지 배치와 주소·한글 검색 진입, 시스템 정보, 지도 별표 바로가기 배열을 확인했다. 모든 하위 이벤트와 주야 모드 조합은 추가 검증 대상이다.

## 통합 홈 개발 재개 지점

[WinCE 통합 홈 시험](docs/testing/GD13MY_NATIVE_HOME_TRIAL.md)에서 왼쪽 실시간 순정 지도, 탭으로 전체 지도 복귀, FM1·FM2·AM과 DMB·iPod 소스, 순정 라디오 동작과 가상 후방 선점을 확인했다. PC 개발 APP 빌더는 `tools/build_gd13my_home_trial.py`이고 정상 후보 `0e72c4f`를 보존한다. CPU·GPU와 독립 복구의 실기 근거가 확보될 때까지 설치는 HOLD다.

이전 PC 검증 APP은 `build/native-home-stable/app/GD13MY`에 있다. 초기 동의와 현위치 지도 표시가 완료된 뒤 지도 시계 한 번으로 시험 홈을 연다. 홈의 두 바로가기는 전체 메뉴와 목적지를 열고, 마이 메뉴는 순정 지도 별표로 연다. 새 주소 선택, 소프트웨어 정보, 내비 설정 탭과 FM·AM 프리셋은 각각의 순정 이벤트를 보존한다. 후보 FAT와 APP 멤버 125개, OEM ARM 무결성과 설치·복원 시험 범위는 위 시험 문서에서 확인한다.

기준 `5c1942d`를 보관하고 `build/native-home-controls-v3/app/GD13MY`에 최신 PC 개발 후보를 만들었다. 전체 지도 별표 옆의 집 아이콘이 홈을 열고, 홈의 마이 메뉴는 같은 순정 별표 이벤트를 사용한다. 홈의 시작 화면 선택은 사용자 레지스트리에 쓴다. WinCE에서 즉시 반영을 확인했고 전원 차단 뒤 유지 여부는 미확인이다. 선택값이 없거나 읽을 수 없으면 전체 지도로 시작한다. 오른쪽 미디어에는 현재 순정 소스에서 읽을 수 있는 정보와 조작을 표시한다. [홈 조작·미디어와 설치 검증](docs/testing/GD13MY_HOME_CONTROLS.md)
