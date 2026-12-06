# GD13MY .061 첫 실기 후보 판정

**HOLD.** 첫 시험 후보는 지정 클라이언트 신원을 보존한 GDI 기본 출력의 APP 125개다. 순정 UI가 없어도 복구 설치기에 진입하는 것은 WinCE에서 관측했지만, 보유한 공식 매체로 로더를 복원하는 데에는 실패했다. 차량에 쓸 수 있는 독립 복구 수단은 미확보다. 아래의 MHz와 시간은 가상 보드 설정과 게스트 측정값이다.

## 후보와 USB

아래 경로는 `D:\gd13my-h264-neon` 기준이다. 후보 USB와 순정 복구 USB는 서로 다른 로컬 디렉터리다.

| 용도 | 로컬 경로 | 구성 |
|---|---|---|
| 첫 시험 후보 | `build/oem-first-gdi/app-only/` | APP.hdr와 APP.spd.000 |
| 후보 매체 | `build/oem-first-gdi/final-media/USB/` | 44개 파일. 같은 상위 폴더의 usb-files.json에 경로·크기·SHA-256·출처 수록 |
| 순정 복구용 대조 매체 | `build/oem-first-gdi/stock-recovery/USB/` | 공식 원본 44개와 경로·내용 일치. 상위 폴더에 usb-files.json |
| 119개 순정 APP 복원 쌍 | `build/oem-app-candidate-20261206/stock-app-restore/` | 공식 GD13MY APP 두 파일과 각각 바이트 단위 일치 |
| DirectDraw 선택 프로필 | `build/oem-app-client-identity/app-only/` | b53fe5b 당시 지정 신원 포함 125개 기준 후보 |

두 USB의 루트 파일은 AVNRecovery.exe, i30_2013.ver, install.exe, install.md5다. COMMON에 4개, GD·GD13MY·GD14MY에 각각 12개가 있다. 후보와 공식본의 차이는 루트 i30_2013.ver 및 GD13MY의 APP.hdr, APP.spd.000, install.ini, install.crc 다섯 파일이다. 후보 FAT 이미지를 읽기 전용으로 다시 열어 **모든 경로와 파일 전체 바이트**를 로컬 원본 또는 지정 오버레이와 대조하고 USB 디렉터리로 추출했다. 순정 복구용은 공식 INI 그대로여서 일반 OEM 설치에서도 BSP·MICOM 등 APP 외 구성요소를 선택할 수 있다.

새 프로필은 빌드 옵션 `--ddraw-provider … --gdi-default`로 구성했다. 기존 로더는 i30ddraw.dll이라는 정확한 이름만 로드한다. GDI 후보는 같은 공급자 바이트를 i30ddraw.bak에 보관한다. 두 125개 아카이브를 해제해 이 경로 변경 외에 모든 파일 내용이 같은지 확인했다. 선택 기능은 이미 검증한 DirectDraw 프로필로 벤치에서 비교할 수 있다. GDI 후보의 APP.hdr SHA-256은 `e6aa1570f70699be0ce99e9676c79dc06381a5cbd865afea459cd4cc9e10172e`, 압축 볼륨은 `a25547cd4e4093d3cbdb15fb1624e9eca7a58545d5243ee35df5e581d6f3bd88`이다. 순정 ARM의 정상·손상 CRC 판정과 APP 단독 선택 기록은 `build/oem-first-gdi/arm.json`에 있다.

## 후진 화면 선점

지정 인증서와 같은 CE 빌드, 순정 UI, 12프레임 요청, 재생 및 재시작, 가상 후진, 순정 지도 복귀 시나리오를 사용했다. 각 셀은 한 실행이다. 성공 시 하네스가 복귀 확인용 두 프레임을 추가한다.

| 가상 USB | 출력 | 후진 요청 → 포커스 양보 | ACK | 후진 중 터치 억제·해제 후 복귀·종료 후 순정 UI |
|---|---|---:|---:|---|
| 12 MHz | GDI | 232 ms | 14 | 통과 |
| 12 MHz | DirectDraw | 224 ms | 14 | 통과 |
| 64 MHz | GDI | 27 ms | 14 | 통과 |
| 64 MHz | DirectDraw | 10 게스트 초 이내 응답 없음 | 12 | 미확인 |

**VERIFIED.** 네 실행 모두 순정 LibVideo가 후진 표시 요청을 받았고, TLS 인증·PCM 재생 재시작이 성공했다. 실패한 실행은 LibVideo의 후진 표시 이후 보존된 직렬 로그에서 AA 진단 이벤트가 0개다. 성공한 세 실행에는 같은 지점 이후 AAP 송수신이 있다. 성공한 세 실행의 포커스 양보부터 재획득까지는 가상 후진 유지 시간을 포함해 약 10.0–10.2초다. **INFERRED.** 실패 구간은 순정 카메라 이벤트 수신과 상대폰 포커스 응답 사이로 좁혀졌다. **UNKNOWN.** 스레드 대기 지점, 드라이버와 USB 타이밍의 인과관계, 실제 장치에서의 지연은 특정할 수 없다. 이 때문에 GDI를 기본값으로 선택했다. 기존 오디오 선점·재획득·신뢰 정책과 스칼라 디코더를 그대로 사용한다.

## 재시작 전후의 순정 경로

**VERIFIED, 두 125개 후보의 전체 OEM 매체.** 각각 순정 UI, 동일 .061 버전 및 해당 후보 전용 USB 사본으로 실행했다. 두 게스트 모두 설치기의 전체 파일 루프 0x1f79c, 준비 완료 처리 0x204cc, 첫 송신 성공 반환 1 및 두 번째 송신 호출 0x20558에 도달했다. 파일 CRC 거부는 없었다. 기준 DirectDraw USB의 준비 단계 APP·지도·설정 고유 RAM 섹터는 4·0·10,372, GDI USB는 4·0·10,369였다. GDI 준비 기록 38,834건은 모두 완료됐다. 실제로 저장한 GDI 섹터를 재생한 APP FAT에서 순정 119개가 전부 일치했고 1바이트 install.a만 추가됐다. 직렬 로그는 4 MiB에서 잘렸고 전체 검증 판정은 설치기 명령 체크포인트와 저장소 기록을 사용했다. 원본 로그는 두 후보 디렉터리의 final-media.json에 있다.

- **순정 ARM과 API 대역.** install.exe 0x1c4b0부터 실행하면 명령행 옵션이 없고 install.a도 없을 때는 Temp 및 DiskB 경로 모두 단계 2가 된다. 마커가 있으면 Temp 실행은 단계 4, DiskB 실행은 단계 3이다. 단계 2는 전체 검증 뒤 보호 해제·마커 생성·재시작 준비로 가고, 후속 실행은 0x20b8c 쪽에서 구성요소를 처리한다. 단계 번호는 INI의 reset mode와 별개다. 경로 접두 비교, 속성 조회 및 임시 문자열은 대역이며 분기 명령은 순정이다.
- **재시작 전달.** 후보의 `[option] reset mode=0`은 0x20048의 INI 읽기 후 +0x1b0에 저장된다. 0x204cc의 ARM 시험에서 해당 설정은 두 번 송신 헬퍼를 호출했고 첫 송신 실패 시 0을 반환했다. reset mode=1은 이 함수에서 성공 즉시 반환, 2는 첫 송신 성공 뒤 KernelIoControl(0x0101003c) 경로다. 이 증거는 호스트의 API 대역에서 수집했다. 실제 제어기의 재시작 응답이나 전원 전환을 대체하지 않는다.
- **마커와 부팅 모드.** 순정 UComH는 0x156b0에서 /DiskA/install.a 속성을 검사한다. 준비된 사본의 4.5 MHz 부팅은 실제로 CStateUpgrade USB MODE에 진입한 뒤 오류 0x11로 갔다. 0x162a4부터는 USB 모드에서 /DiskB의 디렉터리 속성을 요구한다. 조건을 만족하면 0x162c8에서 USB의 install.exe를 Temp로 복사하고 0x16330에서 실행을 요청한다. 복사 반환값을 검사하지 않고 다음 단계에 진입하므로 복사와 프로세스 실행을 각각 확인해야 한다.
- **123개 기준 사본의 재현.** 직전 작업의 재시작 준비 상태를 사용했고 USB와 APP 사본은 동일한 기준 후보에서 왔다. 32 MHz 부팅에서 순정 디렉터리 속성 0x110, USB 복사 성공 반환 1, Temp 실행, e4 등록, 모델·MICOM 검사, APP 분기와 0x1a010 파일 처리를 관측했다. 170초 시점의 APP 고유 RAM 섹터는 90,454개, 지도·설정은 0개였다. 가상 클록 조건이 달라졌으며 4.5 MHz 실패 때의 정확한 디렉터리 속성 반환값은 기록되지 않았다.
- **포맷·파일 교체·보호.** 일반 APP 경로에서 format=0이면 포맷 호출을 건너뛴다. 강제 복구의 /emergency는 별도 단계 1로 들어가 포맷 판단이 INI보다 앞선다. 구성요소 처리 전 0x1ecd0은 보호 속성 비트 2를 지우며 MAP 비활성 시 대상은 DiskA다. APP 파일 처리 이후 일반 정리 경로가 마커와 .up 삭제를 요청한다. 성공 경로도 0x217d8을 지날 수 있어 이 주소 하나로 검증 실패를 판정하면 안 된다. 다음 부팅에서 AutoStartUp은 DiskA3/writable.cgf가 없으면 Part00·Part02의 속성에 비트 2를 다시 설정하려 한다. 기준 게스트에서는 OpenPartition 오류 2를 관측했다. 실제 보호 복원·비휘발성 flush·전원 중단 시 원자성은 **UNKNOWN**이다.

**최종 125개 적용 결과 — VERIFIED, 순정 WinCE와 디스크 사본.** GDI 준비 단계에서 보존한 섹터를 원래의 읽기 전용 입력에서 만든 새 사본에 재생하고 같은 후보 USB로 32 MHz 콜드 부팅했다. 가상 MICOM에는 기존 순정 버전 응답 모델을 사용했다. 추가 UI 입력 없이 UComH가 DiskB에서 설치기를 복사·실행했다. 순정 설치기가 보호 속성 0x10을 요청했고 일반 APP 포맷 판단을 통과했다. 포맷 헬퍼 진입은 관측되지 않았다. APP 구성요소와 파일 처리, install.a 삭제 성공(반환 1), 완료 상태를 차례로 기록했고 직렬 로그에 `upgrade: completed... 00:03:09`가 남았다. 준비 직후의 디스크 내용을 보존해 재부팅한 시험이며 차량 MICOM의 실제 전원 전환은 미확인이다.

적용 단계 RAM 쓰기 11,837건이 모두 완료됐다. APP 파티션 고유 331,019섹터, 지도 0, 설정 0, 파티션 밖 0이다. 재구성 FAT에는 후보 125개 파일만 존재했고 경로·SHA-256 전부 일치했다. 준비 상태 대비 4개 변경, 6개 추가, install.a 삭제 하나였다. 설정 파일 해시와 경로도 준비 시점과 일치했다. 확인 범위는 모델에 연결된 저장소이며 실제 하드웨어의 별도 플래시·저장장치 보호 성공을 증명하지 않는다. 원본은 `build/oem-first-gdi/post-reset.json` 및 `post-reset/installed-file-audit.json`이다.

**설치 USB를 분리한 다음 부팅.** 설치 후 저장소 사본에서 순정 UComH가 실행됐고 800×480 안전 안내 화면이 나타났다. 첫 콜드 부팅에서 기존 벤치의 내비 시작 보조는 새 보정 파일 쓰기 메시지를 기다리다가 동작하지 않았다. 이번 사본은 저장된 82바이트 보정 파일에서 78바이트를 읽는다. 벤치의 선택적 시작 보조가 이 경우도 인식하도록 수정하고 4.5 MHz에서 다시 부팅했다. 기존 GLES 모델·내비 시작 보조와 가상 동의·메뉴 입력을 사용해 순정 PATH_Navi 등록, 지도 초기화, NAVIMENU·CreateShot(24)를 관측했다. 실제 LCD 캡처에 시스템정보·내비설정과 Android Auto 버튼이 함께 표시됐다. 차에서의 무보조 기동과 실제 폰 연결은 미확인이다. 두 부팅 모두 보호 파티션 열기 실패가 기록됐다. 화면과 로그는 `build/oem-first-gdi/post-reset/saved-calibration-menu/`에 있다.

## 외부 복구와 중단 기준

1. **매체 확인.** 위 순정 복구 USB 전체를 44행 목록과 대조하고 별도 119개 APP 복원 쌍의 해시가 공식본과 일치하는지 확인한다. 공식 배포본에는 GD13MY/install.ini 등 모델 디렉터리의 설정이 있으며 루트 install.ini는 없다.
2. **순정 UI 없이 진입.** AutoStartUp은 UComH 실행보다 먼저 GIO1의 조회 결과가 정확히 1인지 검사한다. 기본값 게스트에서 이 조회 중 GPIO1 DATAIN(오프셋 0x38) 읽기를 관찰했다. 입력 인자는 2였다. 폐기용 보드에서 이 입력 비트를 올리고 순정 로더를 제거해도 강제 분기, Temp의 AVNRecovery 실행, /emergency 설치기 및 DiskB 인식까지 진행했다. 물리 장치의 버튼·커넥터와 이 입력의 대응은 **UNKNOWN**이다.
3. **복구 차단점.** 이 공식 USB 조합에서는 설치기가 /DiskB/install.ini를 요구한 뒤 읽기 오류를 기록했다. 복구 완료 및 손상된 로더 재생성 증거가 없다. 정상 배포본의 모델별 INI를 루트로 복사한 매체는 검증되지 않았고 강제 모드에는 별도 포맷 경로가 있다. 제조사 확인을 받은 해당 모델 전용 복구 매체·진입 절차 또는 검증된 독립 복원 수단이 필요하다. 제조사의 일반 업데이트 안내는 작동하는 단말에서의 절차를 다룬다. [현대자동차 공식 업데이트 가이드](https://update.hyundai.com/KR/KO/updateGuide/infotainment)
4. **복구 성공 기준.** 정상 UI를 사용할 수 없는 상태에서 독립 진입, 공식 매체 식별, 순정 119개 파일의 복원·해시 일치, 재부팅 후 지도·오디오·설정 복귀까지 확인해야 한다. Explorer 실행, Temp 복사, USB 마운트 각각은 중간 증거다. 먼저 폐기 가능한 사본이나 예비 장치에서 입증한다.
5. **실기 중단 기준.** 복구 수단 미확보, 매체 해시 불일치, 예상 밖 구성요소·파티션 포맷, 원본과 다른 마운트·보호 상태 중 하나라도 발견하면 다음 설치 단계에 진입하지 않는다. 중간 전원 차단으로 되돌리는 절차는 검증되지 않았다. 파일 교체 중단은 새 파일 일부와 이전 파일 일부가 섞이거나 로더가 사라지는 상태를 남길 수 있다. 순정 CreateProcess 실패 시 Explorer 시도는 관측됐으나 정상 실행 후 멎은 로더의 자동 복구는 미확인이다.

실제 복구 게스트의 외부 복사 반환값과 Temp 실행 반환값은 모두 1이었다. 로더 누락 사본과 정상 로더 대조군 모두 순정 설치기 로그에 `can't load ini file... /DiskB/install.ini`가 남았다. 두 경우 APP·지도·설정의 RAM 변경은 각각 0섹터였다. 위치는 `build/oem-first-gdi/force-input-high/` 및 `recovery-stock-control/`이다. 이 결과는 물리 스위치 식별과 실제 순정 복원을 함께 입증해야 하는 이유다.

## 실기에 남은 계측

- 독립 외부 복구 진입과 보유 기종에 맞는 매체의 출처·복원 성공을 먼저 확인한다. 준비 전후 APP·지도·설정·부트 영역을 구분하고 보호 속성 복원·실제 리셋·전원 유지 결과를 기록한다.
- 일반 Android Auto 실폰에서 승인된 신뢰 등록, TLS 상호 인증, 서비스 탐색, 첫 화면을 확인한다.
- GDI로 라디오 청취 중 안내 감쇠·복귀, AA 음악 중 안내, 순정 BT 착신·통화·종료, 마이크 취득·반납, 물리 볼륨과 분리 후 원래 소스를 같은 시간축에 기록한다.
- 정차한 시험 환경에서 후진 화면이 뜨는 시각, AA 터치 억제, 음소거와 화면 복귀 지연을 순정 기준과 비교한다. 순정 경고·후방 영상·통화가 선점되지 않으면 AA 시험을 중단한다.

## 재현 증거

최종 GD13MY 회귀 101개와 별도 아카이브 도구 시험 1개를 통과했다. 저장소의 Python 환경에서 `tools/verify_gd13my_oem_gate.py --source D:/i30_2013`는 마커·모드·송신 성공/실패 네이티브 분기를 검사한다. `tools/verify_gd13my_oem_media.py`의 `--virtual-recovery-input`은 가상 보드에만 적용된다. `--volatile-writes --ram-journal <새 경로>`는 종료 시 LBA32와 512바이트 섹터의 쌍을 기록한다. 원본 파일은 읽기 전용이며 펌웨어와 자격 자료는 로컬에 보관한다. 지정 도구 중 이 세션에서 사용 가능한 LeanREA·Capstone·Unicorn을 사용했다. Serena, Code Review Graph, RTK, Ponytail, Caveman은 로컬 명령·MCP·스킬 목록에서 진입점을 찾지 못했다.

아래는 같은 GDI 준비 상태를 새 디렉터리에 복원해 순정 부팅을 재현하는 PC 전용 명령이다. 재생기는 보고서의 LBA 범위와 파티션별 고유 섹터 수를 대조하며 APP은 compact DiskA, 다른 영역은 전체 내부 매체 사본에 기록한다. 실제 장치 경로나 USB 쓰기 도구는 사용하지 않는다.

```powershell
$py = "$env:LOCALAPPDATA/i30-phase2-venv/Scripts/python.exe"
$env:PYTHONPATH = 'tools/venv/gd13my-disk/Lib/site-packages;src'
$root = 'build/oem-first-gdi'
$copy = "$root/replay-check"
& $py tools/replay_gd13my_ram_journal.py build/recovery/media/stock-diska.img build/recovery/media/gd13my-media-v2.img "$root/final-media/ram-changes.bin" "$root/final-media.json" $copy
& $py tools/verify_gd13my_oem_media.py --disk "$copy/app.img" --media "$copy/internal.img" --usb-disk "$root/final-media/candidate.img" --stock-launcher --boot-clock-mhz 32 --calibrate --frame "$copy/boot.png" --trace-installer D:/i30_2013/install.exe --trace-ucomh --micom-stock-dir D:/i30_2013/GD13MY --volatile-writes --ram-journal "$copy/after.bin" --seconds 1200 > "$copy/boot.json"
```
