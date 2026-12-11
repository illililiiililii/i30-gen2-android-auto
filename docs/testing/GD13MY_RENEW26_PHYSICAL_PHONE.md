# GD13MY renew-26 삼성폰과 설치 매체 검증

2026-12-11 한국시간 기준 `4a8a712`의 .061 OEM 설치본을 시험했다. 로컬 시험 이미지의 APP 125개는 배포 APP과 바이트 단위로 일치한다. 이전 삼성폰 시험에서 승인한 상대 CA와 리프 핀 두 파일을 시험 사본에 추가했다. 수신기 인증서와 키, 인증 검사, 배포 APP은 그대로 사용했다. WinCE 한 인스턴스에 삼성폰의 `1-2` USB 포트를 전달했다. 호스트 UTC 주입을 사용했으므로 초기 순정 화면의 시계와 TLS 검증 시각은 서로 다른 관측값이다.

## 삼성폰 연결과 조작

| 시험 | renew-26 관측 |
| --- | --- |
| 첫 연결 | 일반 USB `04e8:6860`의 WinUSB를 확인했다. 첫 실행에서 호스트는 장치를 열었으나 WinCE 설명자 요청과 AOA는 관찰되지 않았다. |
| 새 WinCE 인스턴스 | 같은 케이블을 연결한 상태에서 뷰어를 정상 종료하고 USB 계측을 켜 새 WinCE를 실행했다. 순정 메뉴에서 AA를 시작한 뒤 AOA 2, `18d1:2d01` 재열거, WinUSB bulk IN/OUT, AAP 1.7, TLS 1.2 인증, 서비스 검색, 첫 800×480 LCD 영상을 확인했다. |
| 대시보드와 앱 | 삼성폰의 대시보드와 앱 목록, TMAP 지도·설정·안내 볼륨 페이지, YouTube Music의 앱 화면을 LCD에서 확인했다. WinCE 터치에 따라 페이지가 바뀌었다. |
| 후방 화면 | 가상 후방 영상 위에 순정 경고와 주차선이 표시됐다. WinCE가 AA에 표시권 양보를 알렸다. 해제 뒤 새 AA 영상은 표시되지 않았고, 영상 정지 유예 경로가 투사 세션을 닫아 순정 메뉴로 복귀했다. |
| 케이블을 연결한 채 수동 재실행 | AAP 1.7 응답을 두 번 받았다. TLS ClientHello를 보낸 뒤 폰의 첫 TLS 레코드를 기다리다 시간 초과가 발생했다. 인증서 검증 단계까지 도달하지 않았다. |
| 물리 분리 뒤 재연결 | 케이블을 약 5초 분리한 뒤 같은 포트에서 AOA→AAP 1.7→TLS 1.2→서비스 검색→영상까지 다시 확인했다. 이 세션은 순정 설정에서 USB 오디오를 선택했다. |
| 실폰 음악 | 사용자가 음악 재생이 도중에 멈추고 폰에서 소리가 나지 않았다고 보고했다. 44.1kHz, 2채널, 16비트 WaveOut에서 151개 버퍼와 618,496바이트를 읽었다. 48kHz 호스트 캡처의 898,560바이트 중 소리가 있는 블록은 시작 160ms의 가상 버튼음뿐이었다. 음악·안내 음성은 검증을 통과하지 못했다. |
| 마이크 | 폰이 PCM 마이크 채널을 열었고 LCD에서 마이크 터치 강조 상태가 나타났다. 실제 음성 샘플 전달과 인식은 미확인이다. |

로그는 D: 개발 환경의 `Images/Scratch/renew-26-profile-renew-26-profile-20261211-201254`에 있다. 연속 시험의 샘플은 `Reports/renew-26-physical-usb-soak.csv`에 있다. 시각·USB 진단·자원 수치는 PC에서의 물리폰 전달 시험 결과다.

## 배포 신뢰 자료와 매체

사용자가 지정한 `build/local-tls-fixtures`에는 README와 수신기용 공개 인증서·키가 있다. 공개 인증서가 기존 APP의 수신기 인증서와 Open Headunit의 공개 인증서에 각각 일치했다. 이 디렉터리에는 상대폰 검증에 필요한 CA와 핀이 없다. Open Headunit 유지관리자는 수신기 자격 증명을 Android Studio DHU에서 추출했다고 설명했으며 별도의 배포 허가는 알지 못한다고 답했다. 로컬 시험에서 검증에 성공했다는 사실은 설치용 자격 증명과 상대폰 등록 요건을 충족하지 않는다. [제공된 디렉터리](https://github.com/illililiiililii/i30-gen2-android-auto/tree/main/build/local-tls-fixtures) · [Open Headunit의 출처 답변](https://github.com/andreknieriem/open-headunit/discussions/637) · [Google DHU 문서](https://developer.android.com/training/cars/testing/dhu)

| 역할 | 파일 | 매니페스트 SHA-256 |
| --- | ---: | --- |
| 개조 APP 설치 | 44 | `61deeeebbc288cdbdf173dd795262acb7b9e05484c2504e224df459273c389c7` |
| 공식 순정 일반 복원 | 44 | `817f8e727c245fa673c2cb896b5576301b090d39e9d445adf6c946ed5c591838` |
| 독립 비상 복구 | 57 | `a20699142efc22b8765c793bcd1ed49ee49bccbfa5ea7e5824705e0319fa7fcc` |

세 원본의 경로 및 파일 크기와 매니페스트 해시를 대조했다. 이전 FAT32 32KiB 시험에서 사용한 `renew-26` APP의 `APP.hdr` SHA-256은 `50026812ddf9f26662651e7af4ef19e599acc12fa3b91337702c323128a72b4e`이고, `APP.spd.000`은 `911a3f609d9ed447de766aaf1300854f8773aecab9709c24b5316ff07c5616c4`다. 별도 원본을 보존했으며 물리 USB 제작과 본체 쓰기는 HOLD다. [설치·복원과 본체 사전 검사](GD13MY_FINAL_INSTALL_SAFETY.md#renew-26의-실기-및-usb-준비-조건)
