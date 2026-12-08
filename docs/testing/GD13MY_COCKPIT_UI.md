# GD13MY .061 콕핏 UI 검증

리뉴얼 브랜치는 `10c4c38`에서 분기한다. 기존 배포 후보와 Windows 런처의 승인 프로필은 별도 보관한다. 리뉴얼 APP은 PC 검증용이며 실기 설치 판정은 HOLD다.

## 디자인 기준

- ccNC에서 수평으로 정렬된 메뉴와 기능 중심의 화면 구성을 참고했다. 800×480 메인 메뉴를 3열로 구성했다. 첫 줄에서 내비 설정, 등록지점, 시스템 정보에 접근하고, 둘째 줄에는 경로 상태에 따라 활성화되는 조작을 모았다. Android Auto는 아래쪽 독립 버튼으로 배치했다. [현대 ccNC 홈 화면](https://ownersmanual.hyundai.com/ivi/ccNC/AVNT/EUR/Korean/Systemoverview_home.html)
- One UI 6 빠른 설정에서 관련 동작을 같은 면에 모으고 상태를 직접 읽을 수 있게 하는 방식을 참고했다. AA 설정의 자동 실행·소리·영상은 별도 영역에 배치했다. 익숙한 한글 글꼴을 사용하고 제목과 본문의 크기·굵기로 계층을 구분한다. [삼성 One UI 6](https://news.samsung.com/global/samsungs-one-ui-6-beta-program-offers-galaxy-s23-series-users-a-sneak-peek-at-new-enhancements)
- UI/UX Pro Max의 `a3cceff753ff78e86908584bf1c36e4fbfb4365b`에서 MIT 라이선스와 Python 검색 엔진을 확인했다. 표준 라이브러리와 로컬 CSV만 읽도록 검토한 CLI로 디자인 시스템과 터치, 대비, 한글, 지도 지침을 검색했다. 웹 방문 페이지와 애니메이션 추천은 차량에 맞지 않았다. 주요 조작의 44픽셀 이상 크기, 8픽셀 이상 간격, 명확한 눌림·비활성 상태, 고대비 한글 산세리프 기준을 적용했다. [스킬 소스](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/tree/a3cceff753ff78e86908584bf1c36e4fbfb4365b) · [MIT 라이선스](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/a3cceff753ff78e86908584bf1c36e4fbfb4365b/LICENSE)

## 후보 생성

WinCE ARM 빌드의 `i30aa.exe`와 `i30nav.dll`, 내비·AV·전화의 GCF 자원을 교체한다. 메인 메뉴에서 확인한 순정 컨트롤과 텍스트 레코드의 위치·크기를 갱신한다. 각 터치 영역이 화면 안에 있고 서로 겹치지 않는지 검사하며 기존 이벤트 ID, 영상 세션 코드와 인증 자료를 보존한다. Android Auto 버튼의 3개 비트맵을 344×62로 확장하고 기존 GCF 리소스 GUID를 유지한다. 순정 GCF의 후진·주차 관련 AV 자원과 부팅 경고의 그림·문구 영역을 바이트 단위로 대조한다.

메뉴의 기존 ARM 터치 처리기는 GCF와 별도로 AA 실행 좌표를 비교한다. GCF 버튼을 옮긴 첫 시험에서 새 위치의 탭이 투사를 시작하지 못했다. 원본 .061 실행 파일로 이전 ARM 패치를 재빌드해 동결 후보와 바이트 일치시킨 뒤, 같은 빌더로 새 위치를 적용했다. 화면의 GCF 컨트롤과 ARM 처리기가 하나의 영역을 공유한다. 가상폰이 새 버튼으로 실행되어 엄격한 TLS와 첫 화면까지 진행하는 결과를 확인했다.

```powershell
$env:PYTHONPATH='tools;src'
python tools/retheme_gd13my_gcf.py <동결-APP-폴더> <새-build-폴더> --aa-ui <검증용-CE-빌드> --stock-navi <순정-GDdNavi.exe> --compiler <ARM-GCC>
python tools/gd13my_install_space.py archives D:/i30_2013/GD13MY <새-APP-폴더>
```

설치·복원·시각·실폰 검증은 최종 해시에 각각 연결한다. 배포 검증 이전에는 기존 런처 승인 후보를 유지한다.

| PC 후보 | 결과 |
| --- | --- |
| APP 125개 설치 후 합계 | 165,497,351바이트. 이전 승인 후보보다 61,700바이트, 공식 APP 119개보다 452,109바이트 증가 |
| APP 125개 파일 할당량 | 512바이트 클러스터 165,516,800바이트. 8 KiB 클러스터 166,117,376바이트 |
| 압축 APP 볼륨 | 19,141,277바이트. 이전 승인 후보보다 3,136,423바이트 감소 |
| APP.hdr SHA-256 | `b3827c424bc67289ccd976c82fe4f5ef9573ecfb8a9159f26c112712033a6d5d` |
| APP.spd.000 SHA-256 | `c5ba31229904b82a18e52252882fa14a765e381a27f9115e3800c19d71457467` |
| 매체 | OEM USB 44개와 보존 복구 USB 57개를 매니페스트와 대조 |
| 자동 회귀 | 263개 실행, 260개 통과, 환경 의존 항목 3개 건너뜀 |

가상폰 통합 벤치에서는 `--native-menu-touch 400 399`로 이 후보의 AA 진입 버튼을 두 번의 세션에 사용한다. 기존 후보의 좌표는 변경하지 않는다.
