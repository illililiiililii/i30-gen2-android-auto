# GD13MY .061 콕핏 UI 검증

리뉴얼 브랜치는 `10c4c38`에서 분기한다. 기존 배포 후보와 Windows 런처의 승인 프로필은 별도 보관한다. 리뉴얼 APP은 PC 검증용이며 실기 설치 판정은 HOLD다.

## 디자인 기준

- ccNC에서 수평으로 정렬된 메뉴와 기능 중심의 화면 구성을 참고했다. 메인 메뉴를 동일한 간격의 두 열로 재배치하고, 내비 설정·경로 기능·시스템 정보의 아이콘을 800×480용 선화로 그렸다. [현대 ccNC 홈 화면](https://ownersmanual.hyundai.com/ivi/ccNC/AVNT/EUR/Korean/Systemoverview_home.html)
- One UI 6 빠른 설정에서 관련 동작을 같은 면에 모으고 상태를 직접 읽을 수 있게 하는 방식을 참고했다. AA 설정의 자동 실행·소리·영상은 별도 영역에 배치했다. 익숙한 한글 글꼴을 사용하고 제목과 본문의 크기·굵기로 계층을 구분한다. [삼성 One UI 6](https://news.samsung.com/global/samsungs-one-ui-6-beta-program-offers-galaxy-s23-series-users-a-sneak-peek-at-new-enhancements)
- UI/UX Pro Max의 `a3cceff753ff78e86908584bf1c36e4fbfb4365b`에서 MIT 라이선스와 Python 검색 엔진을 확인했다. 표준 라이브러리와 로컬 CSV만 읽도록 검토한 CLI로 디자인 시스템과 터치, 대비, 한글, 지도 지침을 검색했다. 웹 방문 페이지와 애니메이션 추천은 차량에 맞지 않았다. 주요 조작의 44픽셀 이상 크기, 8픽셀 이상 간격, 명확한 눌림·비활성 상태, 고대비 한글 산세리프 기준을 적용했다. [스킬 소스](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/tree/a3cceff753ff78e86908584bf1c36e4fbfb4365b) · [MIT 라이선스](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/a3cceff753ff78e86908584bf1c36e4fbfb4365b/LICENSE)

## 후보 생성

WinCE ARM 빌드의 `i30aa.exe`와 `i30nav.dll`, 내비·AV·전화의 GCF 자원을 교체한다. 메인 메뉴에서 이미 확인한 순정 컨트롤과 텍스트 레코드의 위치만 갱신한다. 기존 이벤트 ID, 버튼 크기, 앱 실행 로직, 영상 세션 코드와 인증 자료를 보존한다. 순정 GCF의 후진·주차 관련 AV 자원과 부팅 경고의 그림·문구 영역을 바이트 단위로 대조한다.

```powershell
$env:PYTHONPATH='tools;src'
python tools/retheme_gd13my_gcf.py <동결-APP-폴더> <새-build-폴더> --aa-ui <검증용-CE-빌드>
python tools/gd13my_install_space.py archives D:/i30_2013/GD13MY <새-APP-폴더>
```

설치·복원·시각·실폰 검증은 최종 해시에 각각 연결한다. 배포 검증 이전에는 기존 런처 승인 후보를 유지한다.

| PC 후보 | 결과 |
| --- | --- |
| APP 125개 설치 후 합계 | 165,436,163바이트. 이전 후보보다 512바이트, 공식 APP 119개보다 390,921바이트 증가 |
| 압축 APP 볼륨 | 19,206,432바이트. 이전 후보보다 3,071,268바이트 감소 |
| APP.hdr SHA-256 | `c0a626208a7d5bdc1a831f48389fb3ddeebc13edea708575a8a068bf972e7881` |
| APP.spd.000 SHA-256 | `a7bd7116403a328ee1d56dc93db7bbc5818ec848b40731fb59bac8333cdc3d92` |
| 매체 | OEM USB 44개와 보존 복구 USB 57개를 매니페스트와 대조 |
| 자동 회귀 | 262개 실행, 259개 통과, 환경 의존 항목 3개 건너뜀 |
