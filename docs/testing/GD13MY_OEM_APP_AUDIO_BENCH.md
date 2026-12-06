# GD13MY .061 APP 설치 및 오디오 통합 검증

이 문서는 b53fe5b까지의 기준 기록이다. 후속 125개 전체 매체, 재부팅 후 실행, 독립 복구 실험과 첫 후보는 [최신 판정](GD13MY_FIRST_UNIT_GATE.md)에 있다.

## 실기 판정

**HOLD.** 차량 설치와 물리 장치 조작은 수행하지 않았다. 설치기에서 동일 버전 갱신을 끝까지 수용하는지, APP 외 영역이 보존되는지, 순정 UI가 실행되지 않는 상태에서 USB 복원이 가능한지 확인해야 한다. 일반 Android Auto 실폰과의 인증도 독립적인 차단 조건이다.

## 설치 후보와 무결성

사용자가 지정한 헤드유닛 인증서를 포함하는 최신 **로컬 125개 후보**는 `build/oem-app-client-identity/app-only/`에 있다. 같은 상위 폴더의 `bench-metadata/`에는 이 후보 전용 매니페스트가 있다. 아래 123개 기준 후보와 123개 멤버의 경로·크기·SHA-256이 모두 같으며 NAVI 디렉터리에 클라이언트 인증서와 키 두 파일을 추가했다. 125개 후보의 APP.hdr SHA-256은 `3a5bb873e3cd50f5d2715369ca0fdb4cfcf1313bfecaa517bd55fa0675563a5d`, APP.spd.000은 `a25547cd4e4093d3cbdb15fb1624e9eca7a58545d5243ee35df5e581d6f3bd88`이다. 전체 CRC 인벤토리·APP 청크 MD5, 순정 ARM에서 헤더와 볼륨 승인·손상 볼륨 거부, INI의 APP 단독 선택을 확인했다. 전체 순정 USB 실행 로그는 123개 기준 후보를 대상으로 한다.

- 기준은 `bbb2e6d`의 `experiment/internal-temp-stability`다. 중단됐다고 알려진 MICOM 버전 응답과 순정 설치기 실행 결과는 이미 커밋돼 있었다.
- 이전 후보와 순정 APP 복원 쌍은 각각 `build/oem-app-candidate-20261206/app-only/`와 `build/oem-app-candidate-20261206/stock-app-restore/`에 있다. 새 벤치 후보는 `build/oem-app-audio-final/app-only/`, 설치 메타데이터는 같은 상위 폴더의 `bench-metadata/`다. 복원 쌍은 순정 APP 파일 119개와 일치한다. 외부 복구에 필요한 전체 순정 배포 세트는 `D:/i30_2013`이다.
- **VERIFIED, 파일 대조.** 새 후보 123개에서 순정 대비 교체한 파일은 GDdNavi.exe, nfdNaviGui_lit.gcf, LibSystem.dll, LibVideo.dll이다. 추가한 파일은 i30aa.exe, i30nav.dll, i30usb.dll, i30ddraw.dll이다. 이전 후보 대비 바뀐 멤버는 i30usb.dll 하나다. 디코더는 스칼라 h264bsd이고 DirectDraw UYVY와 GDI 폴백을 유지했다. DSP·NEON 실험은 꺼져 있다.
- **VERIFIED, 메타데이터.** 순정 배포 세트 전체를 기준으로 GD13MY의 APP 쌍과 INI에 해당하는 행을 다시 계산했다. install.crc의 본문 CRC, 탭·개행, 빈 ACC 볼륨, 32 MiB 지도 블록과 모든 파일 행을 검증했다. 루트 .ver의 부호 있는 CRC와 파일 크기를 대조했고 모델·버전 헤더와 행 ID를 보존했다. install.md5는 원본 install.exe의 MD5 16바이트와 일치한다. APP 헤더의 MD5와 압축 해제한 청크의 MD5도 기존 아카이브 판독기로 검증했다.
- **VERIFIED, 순정 ARM 구간 시험.** `arm.json`의 `candidate_manifest_arm_checks`에서 매니페스트 CRC 비교 후 다음 행 처리로 진행했다. 헤더·볼륨 CRC 일치는 0x1e5e8, 볼륨 중간 한 바이트 손상은 0x1e64c로 갔다. 순정 설치기와 순정 CRC·헤더 비교 명령을 사용했다. 매니페스트 상위 시험의 파일 I/O 객체와 숫자 파싱, 파일별 비교의 레코드 구성은 대역이다.
- **VERIFIED, INI 읽기와 분기.** 순정 0x1fbc0–0x1ff08은 bsp, app, acc, map, micom, bluetooth의 install 값을 읽어 6개 플래그를 쓴다. 호스트가 실제 후보 INI에서 키 값을 돌려줬고 순정 ARM이 만든 플래그로 별도 순정 디스패치 구간을 실행하자 APP만 선택됐다. APP·ACC·MAP의 format과 option/partitioning은 0이다. 원본 INI는 BSP·APP·ACC·MAP·MICOM을 활성화한다.
- **VERIFIED, 모드별 포맷 차이.** 일반 경로는 APP format=0이면 포맷 호출을 건너뛰는 분기를 탔다. 모드 1에서는 0x143d0의 비교 후 0x143e8에서 포맷 처리 함수 0x133e8을 먼저 호출한다. 별도 ARM/API 시험에서 일반 저장소는 dismount → format → mount를 요청했고 특수 저장소 대역은 파티션 삭제와 생성을 요청했다. 별도 FormatStore 코드도 존재한다. 현재 후보의 정상 UI 실행이 어떤 모드와 저장소를 거쳐 부팅을 완료하는지 **UNKNOWN**이다. INI 옵션으로 무포맷을 보장할 수 없다.
- **VERIFIED, 기존 순정 게스트 로그 재해석.** `build/oem-full-execution/oem-micom-install.json`은 순정 0x20af4 진입을 22,502,400틱에 기록했다. 제한 시간에 마지막으로 기록된 1 MiB 읽기 LBA 635086은 원본 USB FAT 체인의 COMMON/MAP.spd.000 오프셋 317,718,528에 해당한다. 읽은 구간은 원본 파일과 바이트 단위로 일치했다. 설정 파티션의 RAM 오버레이 2,922섹터는 설치 쓰기 범위를 나타내지 않는다. 마지막 MICOM 질의를 반복하거나 새로운 OMAP 주변장치를 구현할 근거는 발견되지 않았다.

**VERIFIED, 후보 전체 매체로 순정 WinCE 실행.** 순정 USB 이미지의 폐기용 사본에서 APP 쌍, install.ini, install.crc, i30_2013.ver만 교체했다. `build/oem-app-audio-final/guest.json`에서 순정 UI의 동일 버전 승인, Temp 설치기 실행과 MICOM 버전 조회 뒤, 후보 매니페스트 본문 승인(0x1f694), 목록 파싱 성공(0x1f74c), 파일 순회(0x1f780), 개별 CRC 일치(0x1e5e8)를 관측했다. 최초 CRC 일치는 길이 368바이트인 ACC 헤더에 해당한다. 570초 실행 마지막 1 MiB 읽기 LBA 1714382는 COMMON/MAP.spd.000 오프셋 870,318,080이며 원본과 바이트가 일치했다. MAP 설치 플래그가 0이어도 이 전체 매니페스트의 지도 파일을 검증한다. APP, 지도, 설정 파티션 RAM 오버레이 섹터 수는 각각 0, 0, 4700이었다. 이 시험에서는 설정 파티션에만 RAM 쓰기를 허용했다. 64 MHz 예비 시험은 터치 보정 화면에서 끝났고 이전 성공 로그와 같은 4.5 MHz 조건에서 UI 재생에 성공했다.

**VERIFIED, 순정 APP 디스패치의 호출 순서.** APP 생성자 0x1b4e0은 0x49d34 가상 함수 테이블을 설치한다. 공통 처리 함수의 0x181b4는 테이블 +8의 0x143b0(포맷 판단)을 호출한다. 성공 시 0x181c4의 분할 파일 처리 뒤 0x181dc가 테이블 +0x0c의 0x1a010을 호출한다. 이 함수는 헤더 +0x100의 디렉터리 수와 +0x120에서 시작하는 레코드를 따라 테이블 +0x10의 0x21b84로 전달한다. 포맷 판단이 멤버 처리보다 앞선다는 정적 근거다. 실제 매체의 flush 경계와 중단 후 원자성은 미확인이다.

**VERIFIED, 123개 후보의 재시작 전 전체 검증 완료.** 동일 .061 조합, 위 전체 후보 USB, 모든 내부 쓰기를 RAM으로 수용한 `transaction.json`에서 순정 설치기가 전체 파일 루프를 완료했다(0x1f79c, 205444924틱). 이어 0x204cc에 진입했고 LCD에 ‘업그레이드 준비 완료 / 리셋후 업그레이드가 계속 됩니다’가 표시됐다. 순정 오류 분기 0x217d8와 파일 CRC 거부는 기록되지 않았다. 이 상태와 체크포인트를 확인한 뒤 호스트 모니터를 종료하고 RAM 섹터를 보존했다. 직렬 로그는 4 MiB에서 잘렸으며 마지막 판정은 네이티브 체크포인트, LCD, 저장소 대조에 근거한다.

**VERIFIED, 실제 게스트 쓰기 대조.** `transaction/partition-audit.json`의 RAM 쓰기 40,799건 중 APP은 고유 4섹터, 지도는 0섹터, 설정은 10,866섹터였다. 파티션 밖 기록은 없었다. APP의 119개 기존 파일은 크기·내용이 유지됐고 /install.a가 추가됐다. 초기 설정 파티션의 파일 수는 0이었으며 보정·내비·BT·진단 등을 포함해 18개가 생겼다. 실제 사용자의 기존 설정 보존이나 재부팅 후 쓰기 범위는 여기서 판정할 수 없다. 이 관측은 재시작 전 준비 단계까지의 동일 버전 수용을 입증한다.

**VERIFIED, 준비 상태에서의 일반 재부팅.** 준비 완료 시점의 RAM 쓰기를 폐기용 이미지 사본에 반영하고 같은 USB로 200초간 일반 부팅했다. 순정 SysMag가 `\DiskA\install.a exist`를 기록했고, UComH_New.up 파일을 찾지 못한 뒤 UComH_New.EXE를 실행했다. 이후 CStateSystemFault 타이머가 반복됐다. MICOM 지시로 진입하는 업데이트 부팅 모드는 재현하지 못했다. 재시작 이후 APP 교체 완료와 외부 복구 가능성은 **UNKNOWN**이다. 근거는 `build/oem-app-audio-final/ordinary-reboot.json`과 `ordinary-reboot/boot.serial.log`다.

## 기준 후보 123개 SHA-256

| 멤버 또는 파일 | 바이트 | SHA-256 |
|---|---:|---|
| `/Application/Av/LibSystem.dll` | 27,648 | `eff356fa853088b5e94a8b638eb2f2a74ff4a3da6214ee405ef626a2d9d11a56` |
| `/Application/Av/LibVideo.dll` | 41,984 | `95a201507f584a829767ffd3db8ae78e6a1c41662b3e9e44aaf393d5494e66b1` |
| `/Application/NAVI/GDdNavi.exe` | 4,568,064 | `70bfaddebf2c6a8a759b167889ed75323700aa35cc658d19184959bc2dc48df8` |
| `/Application/NAVI/i30aa.exe` | 11,264 | `af305ffe16e52111215e5ecb0385583f1254e8fd36f82891c4e9ecc28703cc95` |
| `/Application/NAVI/i30ddraw.dll` | 5,632 | `1a8ed468beed3732efc3c5fb06562dcef0c25e17dcc75b421ddc73a96bb81614` |
| `/Application/NAVI/i30nav.dll` | 24,576 | `0fa945f664d5ed1697a02fbb2bf5101f8d72f785f2790c3d590dd8d0f8f177b2` |
| `/Application/NAVI/i30usb.dll` | 222,720 | `77d5333de634b1f0d768ef2846db9cab91906201647f498db64ce6bca7193490` |
| `/Application/NAVI/nfdNaviGui_lit.gcf` | 48,482,263 | `4a4f0c583238ce6eb0fdca576e7d77b75e01e6d857c585a80c05170ecfbe4925` |
| `APP.hdr` | 10,448 | `a193572929be9b43a1e12c770b7e83bc3265a5953e913ce8d77bdecbbaf56cfb` |
| `APP.spd.000` | 22,264,405 | `5afbb0cafc17aacbb5791e5cea3d08e947dd4687e2297b04e1d6188eb7f3831e` |

## 오디오

**VERIFIED, 정적.** 외부 연구 13–15, 18–20과 순정 APP의 51개 EXE/DLL을 대조했다. GDdmedia.exe 포함 9개가 LibSound를 직접 임포트한다. GDdmedia 0x240a0은 IAT 0x9f5f8을 통해 수신 프로토콜 핸들러를 호출한다. 0x24300과 0x26398 주변은 각각 인수 0x20과 0x16을 준비해 IAT 0x9f5e4의 lSoundSetSoundAuthority를 호출한다. LibRadio와 LibSystem에도 같은 함수의 참조가 있다. 이 상수의 AA용 소스 의미, MICOM 메시지의 기능, 덕킹 순서는 **UNKNOWN**이다. LibSound의 현재·이전 authority(+0x08/+0x0c), mute(+0x2c), main/BT/navi volume(+0x44/+0x48/+0x4c)은 연구 18·19에서 확인한 문맥 필드다.

**VERIFIED, 구현.** CE 투사 작업자가 표시권 상실을 감지하면 부분 PCM 버퍼와 waveOut 점유를 반납하고 AAP 비요청 포커스 상실을 보낸다. USB 수신 대기 중에도 표시 포커스를 갱신한다. 재획득은 단말의 새 포커스 요청을 거친다. 미리 들어온 오디오 데이터에는 ACK를 보낸다. 가상폰의 채널 초기화는 요청에 대한 응답에서만 시작한다. 기존 supervisor의 stock_audio_priority와 전용 waveIn/Out 수명 관리를 유지했다. 실제 OEM 통화 이벤트를 supervisor에 넣는 생산 코드, 별도 안내 PCM 채널, OEM 라디오 감쇠·복원 호출은 확인되지 않았다.

**VERIFIED, 독립 ARM 회귀.** `tests/test_ce_audio_preemption.py`는 실제 CE 포커스·PCM 핸들러를 ARM으로 컴파일한다. 비어 있지 않은 부분 버퍼의 폐기, 이전 lease 1회 반환, 포커스 상실 1회 통보, 재요청 전 PCM 차단 및 새 요청 승인에 통과했다. wave 장치와 상대편은 대역이다.

**VERIFIED, 최종 WinCE 가상폰.** `build/oem-audio-yield/virtual-phone-r4/virtual-phone.json`에서 상호 TLS, PCM 출력 큐 등록, 재생 중지·재시작 ACK, 마이크 열기·닫기, 영상 14프레임 ACK, 후방카메라 선점 중 터치 억제, 순정 지도 복귀를 확인했다. 마이크가 보낸 샘플은 0바이트다. 첫 두 시도에서는 영상 포커스 상실 통보가 기한 안에 오지 않았다. 수신 대기 중 포커스 갱신을 추가하고 wave 드라이버 반납보다 표시권 양보를 앞에 두었다. 최종 시험에서 후진 이벤트부터 영상 양보까지 게스트 시계로 31 ms, 양보부터 투사 복귀까지 10.03초였다. 이 간격은 가상 후진 유지 시간을 포함한다. 휴대폰에 실제 음성이 전달되는지, 앰프 출력이 언제 멎는지, 실기 복귀에 걸리는 시간은 미확인이다.

**UNKNOWN, 일반 실폰 인증.** 이전 진단 이미지의 첫 화면과 현재 정책을 구분해야 한다. aa35886 계열 실폰 로그에서 이전 진단 프로필은 첫 화면을 표시했다. 핀 검증 후보는 BearSSL 오류 62로 중단됐다. 현재 123개 APP에는 생산 TLS 경로가 읽는 등록 CA와 단말 자격 자료가 포함되지 않는다. `ce_aa_tls.c`는 신뢰 자료가 없으면 I30_AUTH_CONFIG로 반환한다. 승인된 기존 등록 경로와 정상 폰에서의 상호 인증·서비스 탐색·첫 화면을 검증해야 한다. 가상폰은 일회용 이미지와 시험 인증서를 사용했다.

독립 GDI 폴백 시험 `build/oem-audio-yield/virtual-phone-r4-gdi/`은 같은 CE 빌드에서 DirectDraw 공급자를 생략하고 USB 클록 12 MHz를 사용했다. 게스트의 GDI 전환 로그, PCM 큐와 재시작 ACK, 14프레임, 후방카메라 선점·복귀와 지도 복귀를 확인했다. 공급자를 포함한 시험에서는 VID2, stride 1600과 UYVY 표시를 관측했다.

**VERIFIED, 지정 클라이언트 신원.** 사용자가 지정한 main 커밋 `d5ba7b3e`의 cert.pem과 privkey.pem을 CE 런타임이 읽는 이름으로 준비했다. 인증서 주체는 Google-Android-Reference, 발급자는 Google Automotive Link이며 리프 SHA-256은 `e323cc6dd52d1f2a280360a0e92efa04ab3664dd68fab3dd187f03d663feed6d`다. 최종 CE 바이너리의 ARM TLS 시험에서 이 리프를 등록한 가상 상대편이 인증서와 개인키 소유 증명을 검증했고 TLS 1.2 ECDHE-RSA-AES128-GCM-SHA256, 서비스 탐색과 정상 종료를 관측했다. 다른 휴대폰 핀은 ACCESS_DENIED로 거부됐다. **UNKNOWN, 실폰.** 반대 방향의 휴대폰 CA·핀과 실제 휴대폰의 헤드유닛 인증서 수용은 별도로 검증해야 한다. 지정한 클라이언트 쌍은 확보됐으며 가상폰용 CA·핀은 125개 APP에 넣지 않았다. [사용자가 지정한 클라이언트 자료](https://github.com/illililiiililii/i30-gen2-android-auto/tree/d5ba7b3eaed7811941fefdce9983a748c3a8133e/build/local-tls-fixtures)

**VERIFIED, 지정 키 쌍을 사용한 순정 WinCE 게스트.** 가상폰이 실제 수신한 리프 SHA-256은 위 값과 일치했다. GDI·12 MHz 가상 USB 조건에서 서비스 탐색, 14프레임 ACK, 터치, PCM 재생과 스트림 재시작, 후진 시 화면 선점·터치 억제·해제 후 복귀, 종료 시 순정 UI 복원을 모두 통과했다. DirectDraw·64 MHz 조건에서도 동일 리프 인증, UYVY 표시, 12프레임 ACK, 터치 피드백과 PCM 재시작을 확인했지만, 가상 후진 요청 후 10 게스트 초 안에 네이티브 포커스 응답을 받지 못했고 순정 UI 복원은 확인하지 못했다. 이전 임시 인증서 DirectDraw 통과 이력과 결과가 달라 이 모드의 선점 신뢰도는 미확인이다. 두 실행 사이에는 표시 경로와 가상 USB 클럭 차이가 있어 원인을 특정할 수 없다. 첫 시도는 터치 보정 화면에서 끝났다. 실행 결과는 `build/oem-app-client-identity/identity-gdi/virtual-phone.json`과 `virtual-phone/virtual-phone.json`에 있다.

## 중단과 복구

| 상태 | 순정 동작과 확인 범위 |
|---|---|
| 정상 시작 | AutoStartUp의 Part00/Part02 보호 요청과 UComH_New.EXE 실행을 ARM/API 대역에서 관측했다. 보호가 실제 저장장치에서 적용됐는지는 미확인이다. |
| 파일 교체 도중 중단 | APP 포맷 후 복사 도중이면 로더·DLL·리소스의 일부만 남을 수 있다(INFERRED). .up 이동 실패, install.a 및 백업 파일의 존재에 따라 시작 경로가 갈린다. 실물의 원자적 롤백은 UNKNOWN이다. |
| 로더 누락·손상·의존 DLL 오류 | CreateProcess 실패 뒤 Explorer 호출을 ARM/API 대역에서 확인했다. 로더가 없는 WinCE 게스트에서는 실제 Explorer 실행 요청과 반환값 1을 관측했다. |
| 실행 직후 정지 | CreateProcess 성공 경로는 반환했다. 실행 이후 멈춘 로더를 감지해 복구하는 watchdog은 해당 경로에서 확인되지 않았다. |
| 강제 복구 | 기존 ARM 시험에서 외부 DiskB의 AVNRecovery.exe 복사, 내부 사본 폴백, Temp 실행을 관측했다. 복구기는 DiskB/install.exe를 우선해 Temp로 복사하고 /emergency로 실행을 요청한다. 복구 진입 조건, 볼륨 마운트, 실제 복구 완료는 UNKNOWN이다. |
| APP 복원 | 호스트에서 새 FAT 사본에 순정 119개 파일을 복원해 검증한 이력이 있다. 이는 설치 중단 후 실제 OEM 복구가 성공했다는 증거로 사용할 수 없다. |

**VERIFIED, 교체 순서의 경계.** 후보 아카이브 열거 순서에서 Model.bin은 1번, uComH_New.exe는 4번, LibSystem.dll과 LibVideo.dll은 71·73번, GDdNavi.exe는 85번이다. 기존 부팅 ARM 시험에서는 install.a와 UComH_New.up이 함께 있으면 0x11ae0에서 기존 EXE를 삭제하고 0x11b24에서 .up 이동을 요청했다. 이동 실패 후에도 CreateProcess를 시도했다. 이 두 호출 사이의 전원 중단은 로더가 누락될 수 있는 구체적인 구간이다(INFERRED). 아카이브 순서가 실제 플래시 기록·flush 순서와 일치하는지는 UNKNOWN이다.

**복구 리허설 절차.** 폐기 가능한 저장소 사본에서 정상 상태의 APP 119개와 지도·설정·보호 파티션 해시를 기록한다. 로더 누락과 실행 후 무응답 사본을 각각 준비한다. 외부 매체의 원본 AVNRecovery.exe, install.exe, install.md5, i30_2013.ver, 모델별 디렉터리 및 COMMON을 전체 원본과 대조한다. 순정 UI가 없는 상태에서 복구 진입, DiskB 마운트, Temp 복사, 설치기 실행, 순정 APP 119개 복원, 재부팅 후 지도·오디오·설정 복귀 순서로 관측한다. 단계가 실패하면 해당 사본과 마지막 파일·섹터 로그를 보존한다. 실기의 복구 진입 조작은 확인된 절차가 없다.

## 첫 실기 판정 기준

1. 동일 .061에서 후보의 전체 미디어 검증, 재시작 후 APP 적용·완료와 재부팅을 확인한다. 쓰기 전후 파티션별 LBA와 해시로 APP, 의도한 설정 기록, 보호·지도·부트 영역을 구별한다. 예상 밖의 포맷·스토어 재생성·MICOM/BSP 적용 요청이 관측되면 해당 후보 시험을 중단한다.
2. 로더 소실과 정상 실행 후 무응답 양쪽에서 외부 복구 진입·복원·재부팅 증거를 확보한다. 복구 성공 기준은 파일 119개와 순정 기능의 복귀다. 매체 검증·복원 전원 조건·사용자 데이터 보존이 불명확하면 차량 설치는 HOLD다.
3. 승인된 인증 정책의 일반 실폰으로 첫 영상과 오디오를 확인한다. 영상은 스칼라 h264bsd로 시작한다. 실기에서만 판단할 항목은 기본 라디오 중 안내, AA 음악 중 안내, 순정 BT 통화 선점, 음성인식과 마이크, 후방카메라 선점·복귀 지연, 물리 볼륨 및 분리·오류 뒤 이전 소스 복원이다. 선점 지연·잔류음·볼륨 변경이 관측되면 AA 출력을 종료하고 순정 기준과 대조한다.
4. 파일 단위 복사는 오프라인 FAT 대조에 적합하다. 실기에서 쓰기 권한과 독립 복구 경로가 확보되지 않아 대안 설치 방식으로 채택하지 않았다. 전체 OMAP 에뮬레이션 확장보다 OEM 후보 매체의 검증 반환, 저장소 호출 범위, 실패 후 복원에 한정한 다음 시험이 우선이다.

### 실기 오디오 계측표

각 항목에서 이벤트 전·중·후의 순정 소스, 볼륨 표시, 음소거 상태, 실제 스피커 출력과 AA 포커스 통보 시각을 같은 시간축에 기록한다. 펌웨어에 관측용 호출을 넣기 전에 해당 프로세스와 함수 ABI를 확인한다.

| 시험 상황 | 확인해야 할 관측값 |
|---|---|
| 라디오 청취 중 AA 안내 | 라디오 소스 유지 여부, 안내 시작·종료, 라디오 감쇠와 원래 음량 복귀 시각 |
| AA 음악 중 AA 안내 | 단말이 한 PCM 스트림에 혼합하는지, 별도 안내 스트림을 여는지, 안내 전후 음악 레벨 |
| AA 음악 중 순정 BT 통화 | 착신·통화·종료 시점의 순정 권한과 AA 재생, 통화 중 AA 출력 잔류, 종료 후 새 포커스 요청 |
| 음성 인식 | 순정·AA 마이크 점유, 캡처 성공과 실제 전송 바이트, 음성 세션 종료 후 waveIn 반납 |
| 후진 및 경고 | 카메라 표시·순정 경고음·AA 양보·터치 억제 순서, 후진 해제 이후 복귀 지연 |
| 분리·프로세스 종료 | 출력과 입력 핸들 반환, 순정 지도 및 기존 라디오·BT 소스, 음소거 잔류 여부 |
| 물리 볼륨 조절 | 조작 도중 활성 볼륨 도메인, 안내·통화 종료 뒤 사용자가 선택한 음량 유지 여부 |

## 재현 및 로컬 증거

저장소 루트에서 기존 프로젝트 Python 환경을 사용한다. 아래 메타데이터 출력은 새 디렉터리여야 한다.

```powershell
$py = "$env:LOCALAPPDATA/i30-phase2-venv/Scripts/python.exe"
$env:PYTHONPATH = 'tools/venv/gd13my-disk/Lib/site-packages;src'
$bench = 'build/oem-app-audio-final'
& $py tools/build_gd13my_bench_metadata.py D:/i30_2013 "$bench/app-only" "$bench/recheck"
& $py tools/verify_gd13my_oem_gate.py --source D:/i30_2013 --candidate "$bench/app-only" --candidate-manifest "$bench/recheck/install.crc"
& $py -m unittest discover -s tests -p test_ce_audio_preemption.py
& $py -m unittest discover -s tests -p 'test_gd13my_*.py'
```

- 메타데이터 재생성·전체 인벤토리 확인, 순정 ARM 후보 시험, GD13MY Python 회귀 99개, 별도 PCM 선점 ARM 시험과 아카이브 도구 시험을 통과했다. Windows에서 현 소스를 다시 컴파일해 `tests/test_ce_wave.c`의 드라이버 오류·lease 정리와 `tests/test_ce_host.c`의 BT·통화·경고·후방카메라·워커 비정상 종료를 확인했다. 과거 91개 시험 로그의 SDK 감사 실패는 현재 회귀에서 재현되지 않았다.
- 실기 계측에 앞서 비교할 원본은 `build/oem-app-audio-final/arm.json`, `regression.log`, `build/oem-safety-closeout/recovery-final.json`, `build/oem-audio-yield/virtual-phone-r4/virtual-phone.json`이다. 실행 파일·이미지·시험 자격 자료는 로컬에만 보관했다.
- 도구 가용성은 이 세션의 CLI, 스킬, MCP 목록으로 확인했다. LeanREA, pefile, Capstone, Unicorn, ARM GCC 및 기존 WinCE 하네스를 사용했다. Serena, Code Review Graph, RTK, Ponytail, Caveman은 이 세션에서 호출 가능한 진입점을 찾지 못했다.
