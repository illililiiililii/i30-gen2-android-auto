# GD13MY .061 네이비 순정 자원 후보

`797c6b0` APP을 기준으로 800×480 네이비 프리뷰의 어두운 버튼 면, 푸른 테두리와 음영을 WinCE RGB565 비트맵으로 옮겼다. 기존 여섯 메뉴 버튼, Android Auto 진입 버튼과 터치 위치는 동일하다. 순정 지도의 실제 지도 픽셀, 차선 안내, 후방카메라 보호 자원, 경고 문구와 동의 처리를 보존했다. GCF에 순정 코드가 검은 글자를 올리는 설정과 AV 버튼은 밝은 청회색을 유지한다.

| 항목 | 최종 APP 값 |
| --- | --- |
| APP 파일 | 125개, 165,497,351바이트 |
| 기준 후보 대비 설치 후 증가 | 0바이트 |
| 공식 순정 APP 대비 설치 후 증가 | 452,109바이트 |
| 기준 대비 512바이트 및 8KiB 클러스터 사용량 증가 | 각각 0바이트 |
| 최종 압축 볼륨 | 17,307,367바이트, 기준 대비 59,618바이트 증가 |
| 헤더 SHA-256 | `7007b55b241b176781080fec5b61293cfeaf4073b240d66f785434044d1f07e2` |
| 압축 볼륨 SHA-256 | `6079a419000fae4bedc4000a18addcd7f9856bdd86b167c4976835156010a7cb` |

변경 파일은 NAV·AV·전화 GCF와 부팅 BMP 4개다. NAV 330개, AV 70개, 전화 54개 비트맵을 변경했다. GCF의 모든 화면·이벤트·인덱스 바이트, BMP 행 패딩, AV 후방카메라 관련 비트맵 5개와 다른 APP 121개를 대조했다. 부팅 경고 본문과 순정 동의 버튼 영역은 바이트 단위로 일치한다. 볼륨 버튼 스킨은 조정했고 음량 팝업의 위치·동작과 Android Auto 대기·설정 실행 파일은 기존 경로를 사용한다.

## PC 검증

PC WinCE에서 부팅 경고 동의, 순정 지도, 네이비 메뉴, 내비 설정, FM1과 DMB 미수신 화면을 조작했다. 조작 후 경계 부분이 도드라졌던 경고 배경만 부드럽게 다시 처리했고, 최종 후보의 메뉴·설정·FM·DMB 이미지 자원은 이전 검증 시점과 같다. 회귀 5개를 통과했다. 공식 소스와 44개 파일의 로컬 설치 매체에 대한 CRC 및 무결성 대조를 통과했다.

## 재현

Pillow가 있는 Python 환경에서 `PYTHONPATH`에 `tools;src`를 지정한다.

```powershell
python tools/retheme_gd13my_native_navy.py <797c6b0-APP-폴더> build/native-navy-final/app/GD13MY
python tools/gd13my_install_space.py archives D:/i30_2013/GD13MY build/native-navy-final/app/GD13MY
python -m unittest discover -s tests -p 'test_gd13my_native_navy.py'
```

최초 설치 기본값은 기존과 같은 Android Auto 자동 실행 OFF와 GDI·소프트웨어다. 실제 본체에서 승인된 독립 복구와 복원 후 부팅을 확인할 때까지 **실기 설치 HOLD**를 유지한다.
