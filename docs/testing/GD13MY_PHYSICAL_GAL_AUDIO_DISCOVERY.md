# GD13MY 실제 Android Auto 폰의 서비스 탐색 비교

2026-12-07. 순정 .061 WinCE 에뮬레이터, 같은 Samsung USB 포트, Google Android Auto 18.1.664444-release로 확인했다. 별도 로컬 시험 이미지에서만 설정을 적용했다. 실차 설치는 HOLD다.

## 인증과 서비스 탐색

Open Headunit 3.3.0과 그 전신은 헤드유닛 인증서·키로 TLS 연결을 구성하며 휴대폰 체인 검증을 생략한다. 현재 GD13MY의 검증 단계는 유지했다. 로컬 APP의 헤드유닛 바이너리와 신원 파일을 바이트 단위로 보존하고, 앱 버전과 일치하는 공개 CarService 리프의 핀과 이미 대조한 공개 Google Automotive Link 루트만 별도 이미지에 등록했다. PC에서 리프의 체인과 서버 용도를 검사했다. 실폰이 제시한 리프가 등록된 핀과 일치했고 양쪽 TLS 1.2 Finished가 완료됐다. 게스트 기본 시계가 1601년으로 잡히는 문제는 기존 테스트용 호스트 UTC 공급으로 해결했다. 인증 자료와 이미지는 로컬에 보관한다. [Open Headunit 3.3.0 TLS 경로](https://github.com/andreknieriem/open-headunit/blob/v.3.3.0/app/src/main/java/com/andrerinas/openheadunit/aap/AapSslContext.kt)

| 단계 | 12월 5일 실폰 영상 기준 | 현재 순정 BT 우선 | 현재 AA USB 오디오 |
| --- | --- | --- | --- |
| AOA와 AAP 버전 교환 | 18d1:2d01, 1.7 | 동일 | 일반 USB에서 AOA 재열거, 1.7 |
| TLS와 AUTH_COMPLETE | TLS 1.2, 완료 | TLS 1.2, 검증 성공 후 완료 | 같은 인증 설정으로 완료 |
| 서비스 요청과 응답 | 응답 평문 115바이트 | 응답 평문 76바이트 | 응답 평문 115바이트 |
| 채널 초기화 | 영상 3 및 PCM 4·5 열림 | 보호된 다음 AAP 메시지 없이 대기 기한 만료 | 영상 3 및 PCM 4·5 열림 |
| 영상 초점과 첫 프레임 | Video Focus, 첫 프레임 표시 | 프레임 0 | Video Focus, 첫 프레임 표시 |

12월 5일의 30분 성공 근거는 `aa35886` 인계 문서가 가리키는 로컬 기준 이미지와 UART에 있다. 기준 이미지에서 첫 프레임 관측 뒤 1,800.046초 구간에 660개 표시 패킷을 확인했다. 이 기준 이미지는 진단용 피어 정책을 사용했고 이번에 실행하지 않았다. 과거 로그에서 응답 이후 최초의 보호된 메시지는 채널 3 열기 요청이었다. 현행 BT 모드에서는 이 요청이 두 세션 모두 도착하지 않았다. [기존 실폰 시험](GD13MY_PHYSICAL_INTEGRATION_AA35886.md)

`1eeebff`가 추가한 BT 우선 모드는 PCM 싱크 4와 마이크 5를 서비스 응답에서 제외한다. 두 설명자의 길이 20·19바이트는 115와 76의 차이와 일치한다. 비교 시험은 같은 `041413f` 기반 APP·USB DLL·인증 입력·64 MHz USB 조건에서 진행했다. 기존 AA USB 오디오 설정을 에뮬레이터의 별도 DiskA3 오버레이 3개 섹터로 적용하고 두 채널을 다시 광고하자 실폰이 영상 채널을 열었다. 후속 영상 초점·디코딩 코드나 TLS 정책의 변경은 필요하지 않았다. 다른 전화 또는 실제 BT 연결에서의 협상은 미확인이다.

오류 뒤 남은 AOA 세션에서는 첫 Bulk OUT이 Windows 오류 121로 멈추기도 했다. USB 가상 포트 재연결과 스마트폰의 활성 USB 기능 재열거 뒤 일반 Samsung 장치에서 다시 AOA로 진입했다. ADB가 Windows의 일반 USB 구성 조회를 점유한 경우에는 시험에서 시작한 ADB 서버를 종료한 뒤 전환했다. 폰의 기본 USB 설정과 개인 데이터는 변경하지 않았다.

이번 실폰에서 순정 메뉴, Android Auto 대시보드, TMAP, 앱 목록을 캡처했다. 새 30분 시험은 이번 결과에 포함하지 않았다. 뷰어는 검증된 로컬 USB 오디오 구성으로 유지했다. 저장한 비교 로그는 `build/physical-phone-gal-20261207-195008-716`의 `host-utc` 및 `usb-audio`에 있다. 배포 후보의 소스 오디오 기본값은 변경하지 않았다.

## 2026-12-08 `28cae52` 실폰 재검증

처음 켜져 있던 뷰어는 `--projection-mock`으로 실행돼 실제 USB를 WinCE에 전달하지 않았다. 경로를 실폰 `--usb-port 1-2 --usb-on-test`로 바꾸자 Samsung `04e8:6860` WinUSB, 순정 AOA 전환 후 `18d1:2d01`의 직접 WinUSB 벌크 인터페이스 0, AAP 1.7을 확인했다. 그다음 WinCE가 1601년을 반환해 엄격 TLS가 연결을 거부했다. 단독 `--host-utc-offset`은 APP의 예약 파일만 갱신하며 이 후보의 수동 메뉴 경로에서는 게스트 시계를 초기화하지 않았다. 이전 실폰 성공의 로컬 뷰어 래퍼는 WinCE `GetSystemTimeAsFileTime`에 호스트 UTC를 공급했다.

PC 시험 뷰어는 `--host-filetime`을 지정하면 기존 UTC 공급기를 사용한다. `--usb-port 1-2 --usb-on-test --host-filetime`과 기존 엄격 GAL CA·핀·헤드유닛 신원이 있는 별도 APP 사본, DiskA3의 AA USB 오디오 설정으로 실행한다. APP 125개를 `28cae52` 후보와 바이트 대조했다. 실제 WinCE TLS 인증, `AUTH_COMPLETE`, 115바이트 서비스 응답, 영상 3 및 PCM 4·5 개방, 첫 프레임과 TMAP 화면을 확인했다. 진단 자료는 로컬 `build/physical-28cae52-retest/`에 있다.

뷰어의 `USB 다시 연결`로 기존 AOA 인터페이스를 닫고 다시 열었으나 폰이 이전 세션에 머물러 AAP 응답이 오지 않았다. 같은 액세서리의 엔드포인트 초기화·AAP 재시도 두 번으로도 회복하지 않았다. 이 기종의 순정 AOA 전환에서는 `28cae52`의 새 범용 호스트 AOA 전환 분기를 타지 않는다. 강제 분리 중 송신 감시자가 화면을 반환하는 시점에 WinCE 임시 USB 등록 정리 경고가 한 차례 발생했다. 새 리스너는 기동했고, 사용자가 같은 포트에 케이블을 다시 꽂은 뒤 Samsung 일반 모드에서 AOA로 재열거하여 새 AAP·TLS와 첫 프레임을 확인했다.

두 번째 투사의 종료에서 `projection_peer_ended_map_return`과 리스너 종료를 확인했고 그때는 등록 정리 경고가 없었다. 순정 Android Auto 메뉴에서 새 리스너를 열고, Windows에서 사라졌던 폰을 같은 포트에 다시 연결해 세 번째 AAP·엄격 TLS·첫 프레임을 확인했다. 케이블을 연결한 채 종료 직후 다시 실행되는지는 이번 시험에서 확인되지 않았다. 뷰어·재연결·실폰 프로브·투사 Python 회귀 65건을 통과했다. 실기 설치 판정은 HOLD다.
