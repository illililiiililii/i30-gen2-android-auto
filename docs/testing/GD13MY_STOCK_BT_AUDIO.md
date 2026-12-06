# GD13MY 순정 블루투스 우선과 AA USB 오디오 선택

**실기 설치 HOLD.** 새 오디오 후보는 `build/stock-bt-audio-candidate/`의 APP 125개와 검사 메타데이터다. 기존 GDI·NEON·DSP APP 쌍, GDI·DSP USB 각각 44개를 기존 SHA-256과 대조했다.

## 오디오 출력 결정

| 구간 | 확인한 동작 |
| --- | --- |
| USB 액세서리 연결 | 현재 코드는 USB 벌크 데이터를 통해 Android Auto 세션을 연다. AOA v2의 USB Audio Class `SET_AUDIO_MODE` 요청 58은 사용하지 않는다. 이 별도 오디오 기능은 Android 8.0부터 폐기 예정으로 표시돼 있다. [AOSP AOA v2 오디오](https://source.android.com/docs/core/interaction/accessories/aoa2#audio_support) |
| Android Auto 서비스 검색 | 기존 USB 오디오 모드는 AAP PCM 미디어 싱크 4와 마이크 소스 5를 광고하고 휴대폰의 AAP 포커스 요청에 응답한다. USB 전송 위의 AAP 채널이므로 AOA Audio Class 엔드포인트와 구별된다. |
| 순정 블루투스 | `btHAbigP.exe`에서 스트리밍·AVRCP와 연결 해제 분기의 흔적을 확인했다. `GDdmedia.exe`는 `LibSound`의 권한·음량 API와 `LibSystem`의 BT 모듈 상태를 가져온다. 통화는 휴대폰의 HFP 경로가 맡을 수 있고, 미디어의 A2DP 출력은 휴대폰이 해당 장치를 선택해야 한다. [Android Auto 통화 연결](https://support.google.com/androidauto/thread/2464684/faq-bluetooth-and-android-auto-how-it-works-and-why?hl=en) |

.061 순정 `LibSystem!lSystemGetBTModlStatus`의 RVA `0x1478`은 내부 구조의 `+0xc8`을 읽는다. `0x1023a4–0x1023c4`는 수신 바이트 `[r2+2]`가 1인지 이 칸에 기록하고 이벤트 `0x132`를 돌려준다. 이 관측만으로 미디어 A2DP와 통화 HFP에 대해 어느 휴대폰의 연결·활성 재생·끊김인지 구분할 수 없다. `BTDB.dll`의 전화번호부·통화기록 테이블에도 실시간 프로필 상태를 맡기지 않았다. 미연결·연결 해제 후의 폴백은 아래 설정과 새 AAP 서비스 검색을 사용한다.

## 설정과 적용

- 기본 **순정 블루투스 우선**은 USB PCM·마이크를 광고하지 않고 오디오 포커스 요청에 상실로 응답한다. 영상·터치·센서는 별도로 열리고 영상 포커스는 USB 오디오 준비를 기다리지 않는다.
- **Android Auto USB 오디오**를 저장하면 `\DiskA3\i30-aa-usb-audio.opt`가 생긴다. 다음 AA 연결에서 기존 PCM 미디어 싱크와 마이크를 사용한다. UI에서 순정 BT 우선으로 돌아가면 파일을 삭제한다. 두 자동 실행 설정은 별도 파일이다.
- AA 연결 뒤 휴대폰에서 순정 BT를 쓸 수 없으면 설정을 USB 오디오로 바꾸고 AA를 재연결한다. 진행 중인 AAP 서비스 집합은 세션에 고정돼 있다. 확인되지 않은 BT 모듈 이벤트로 자동 전환하거나 투사를 재시작할 근거가 없다.
- 순정 소스 선택, HFP 통화 우선순위, 볼륨 도메인과 핸들 버튼 처리는 OEM 경로에 둔다. Bluetooth Audio 소스를 켜고 음악을 재생한 상태에서 AA 화면을 여는 방식이 이 모드의 실기 검증 순서다. 통화 UI와 후방카메라는 기존 순정 표시 선점을 적용한다.

## 안내 음성·음성인식과 실기 항목

| 항목 | 확인할 동작 |
| --- | --- |
| BT 음악과 호출 | 동일 폰의 순정 A2DP 음악과 AVRCP 재생·곡 넘김 중 AA 터치. 착신·수신·종료 때 HFP 전환, 음량 도메인과 A2DP 복귀 |
| AA 내비 안내 | BT 우선에서 안내가 A2DP나 휴대폰 스피커로 나오는지, 음악·통화 중 안내가 어떻게 처리되는지 확인한다. 현재 CE USB 모드는 전용 안내 싱크가 없고 BT 덕킹도 계측되지 않았다. 기존 PC 수신기의 안내 채널은 별개다. |
| 음성인식 | BT 우선에서 휴대폰 마이크나 휴대폰이 선택한 통화 장치로 음성인식이 시작되는지 확인한다. USB 모드에는 기존 AAP WaveIn이 있어 명령·응답·통화 중 마이크 우선권을 별도로 계측한다. Android 통화 장치 선택은 플랫폼과 앱 정책의 영향을 받는다. [Android 통화 오디오 라우팅](https://developer.android.com/develop/connectivity/bluetooth/ble-audio/audio-manager) |
| BT 미연결·중간 분리 | 휴대폰의 기본 출력과 AA 화면 유지, USB 오디오를 저장·재연결한 뒤 PCM과 마이크, 순정 BT 재연결 후 기본 모드 복귀 |
| 물리 조작 | 볼륨·음소거·핸들 버튼을 음악·통화·내비 안내에서 대조한다. USB 모드에서 실제 HFP 착신이 AA WaveOut을 반납시키는 타이밍은 실기에서 확인한다. |

BT 음악과 차량 스피커의 안내 음성을 동시에 확보하려면 휴대폰의 분리 라우팅 또는 AA의 별도 안내 싱크와 순정 믹서가 필요하다. 안내 싱크만 추가하는 경우의 실기 확인 항목은 Gearhead의 채널 선택, OEM BT 감쇠·음량 복원, HFP 통화 중 안내 차단이다.

설정 ARM 시험에서 기본 BT, USB 저장·다시 열기·삭제 및 두 자동 실행 설정을 확인했다. 포커스 ARM 시험에서 BT 우선의 WaveOut 미획득과 독립 영상 포커스, USB 모드의 선점·재획득을 확인했다. 전체 회귀 177건 중 174건이 통과했고 3건은 건너뛰었다. 새 오디오 후보는 기존 GDI 125개 중 `i30aa.exe`, `i30nav.dll`, `i30usb.dll` 세 파일만 다르며 APP 단독 디스패치와 순정 ARM 무결성 검사를 통과했다. 승인된 인증 자료를 담은 후보는 로컬에 둔다.

64 MHz 가상 USB의 AA USB 모드에서 채널 1–5와 미디어 포커스, WaveOut 큐, PCM 정지·재시작 ACK를 확인했다. 마이크는 열기 상태 0과 닫기 응답까지 확인했다. 이 시험에서 폰은 마이크를 즉시 닫았고 전송된 PCM 샘플은 0바이트였다. 영상 ACK 14개, 터치, 후진 선점·복귀와 순정 메뉴 복원을 확인했다. 결과는 `build/stock-bt-audio-phone-usb64/virtual-phone.json`에 있다.

같은 클록과 저장 보정 이미지의 BT 우선에서는 터치·센서·영상 채널 1–3, 오디오 포커스 상실 응답, WaveOut 큐 없음, 영상 ACK 14개와 후진 선점·복귀, 순정 메뉴 복원을 확인했다. 터치 응답은 도착했으나 `touch_cases_passed=false`였고, 한 번 주입한 탭이 중복으로 보고됐다. 최초 벤치 상대가 센서 준비 전에 도착한 영상 포커스를 놓친 순서 문제를 수정해 재시험했다. 최종 두 시험은 순정 UI 프로필과 지정 클라이언트의 상호 TLS를 사용했다. BT 우선 결과는 `build/stock-bt-audio-default-final64/virtual-phone.json`에 있다.

기존 가상 폰 검사기에 `--ce-build build/stock-bt-audio-ce --stock-ui --usb-clock-mhz 64 --stream-frames 12 --camera --restore-map`과 저장 보정 이미지, 동일한 로컬 클라이언트 신원을 지정한다. BT 우선은 `--audio-route stock-bt --gearhead-startup await`, USB 오디오는 `--audio-route aa-usb --gearhead-startup request --gearhead-av both`를 사용했다. 시험 도구는 필요할 때만 전체 이미지 사본의 DiskA3 설정을 변경한다.
