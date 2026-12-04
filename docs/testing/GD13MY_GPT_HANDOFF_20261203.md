# 새 GPT에 복사할 GD13MY 프로젝트 인계

작업 폴더는 `F:\i30-gen2-android-auto`, GitHub는 `illililiiililii/i30-gen2-android-auto`다. 기준은 `experiment/integrated-real-phone-test`의 보고서 커밋 `1477e23`이다. 해당 커밋에는 보고서만 있다. 빌드에 쓰인 작업 트리에는 여러 시점의 미커밋 변경이 있으므로 보존하고, 한 번에 커밋하거나 원격으로 덮어쓰지 않는다. 새 산출물은 F드라이브의 `build/`에 둔다.

## 통합 구조와 인증

- GD13MY 순정 WinCE의 메뉴와 설정에서 Android Auto를 연다. `i30nav.dll`은 순정 지도 위 투사 창, 터치, 화면 우선권과 자동 시작을 담당한다. `i30aa.exe`는 설정과 시작 경로를 제공한다. `i30usb.dll`은 AOA/AAP, BearSSL TLS, 서비스 탐색, 센서·오디오·마이크, H.264 소프트웨어 디코딩과 GDI 출력을 담당한다. PC의 WinUSB와 MUSB 모델은 실폰 USB를 WinCE 게스트에 전달한다.
- 과거 오류 07의 직접 증거는 자체 시험용 헤드유닛 신원을 보냈을 때 폰 Conscrypt가 `Trust anchor for certification path not found`를 기록한 것이다. 인증서 파일 로딩과 UART 진단을 개선했고, 공식 DHU 성공과 자체 신원 실패를 별도 대조했다. 공개 DER 파싱 실패 역시 별개였다. 이후 Google 순정 실폰 투사는 기존 로컬 진단 인증 프로필에서 성공했다. 배포용 신뢰 경로, 자격 증명 사용 권한과 실기 수락은 미검증이다. 인증서·키·인증 정책은 수정 또는 업로드하지 않는다. [오류 07 증거](../authentication/resolution/RESEARCH_VALIDATION.md#오류-07과-과거-실폰-증거)
- Discovery 정체는 센서·오디오·마이크 서비스를 보강한 뒤에도 재현됐다. 이후 채널 4 SETUP 뒤 초기 Video Focus를 알리고, 자동 실행 창이 보이기 전에 첫 프레임이 소비되던 경로를 수정해 첫 화면과 대시보드를 확인했다. [실폰 분석](STOCK_AA_2131_GEARHEAD_STALL_ANALYSIS.md)

## 성공 기준과 남은 시험

- 로컬 이미지 `F:\i30-gen2-android-auto\build\stock-aa-final-20261203\physical-image\gd13my-stock-aa-recovery.img`, SHA-256 `97efe6b7ac9b167fd827cc42e97b9137f77d0189c080adfff2e4d8177937eea0`. 같은 폴더 상위의 `launch-stock-aa-final.ps1`을 `-UsbPort 1-2 -Seconds 14400`으로 실행하면 독립 SQLite를 사용한다.
- 최신 성공 근거는 실폰 자동 투사, TMAP·대시보드·앱 전환 및 20분 22초 연속 구동이다. 기존 AOA는 버전 타임아웃 두 번 뒤 차단됐고 순정 지도에 돌아갔다. 수동 리스너와 실제 케이블 재연결로 회복했다. 한 번은 스트리밍 도중 분리 뒤 마지막 화면이 남았고 Windows가 새 장치를 열어도 WinCE에서 새 EP0 시작이 없었다. MUSB가 미처리 RX/TX 완료 인터럽트를 지우는 결함을 격리 재현·수정했고 Python 46개 및 가상폰 재연결이 통과했다. 실폰에서 수정 효과, 연속 재연결 3회, 수동 종료·재실행과 1시간 시험은 추가 확인 대상이다. [최종 검증](GD13MY_FINAL_VALIDATION_20261203.md)
- 자동 시작 실패 차단과 세이프 모드는 실제 WinCE 메뉴 경로에 연결돼 있다. 데스크톱 자식 프로세스용 supervisor의 heartbeat·강제 종료는 순정 내비 프로세스 내부 작업 스레드에 연결돼 있지 않다. 프로세스 전체 충돌 복구, 게스트 힙·핸들 누수 및 실제 최대 FPS는 미검증이다.
- 기본 BGRA와 기존 RGB565 폴백을 유지한다. fast-copy의 지속적인 CPU 개선은 확인되지 않았다. OpenCode 07–11번과 원시 디컴파일은 있고 12–17번 문서는 로컬에서 찾지 못했다. DSP H.264 호출 계약과 DirectDraw 표면 인계는 실기 미검증이며 하드웨어 가속이 적용 준비의 선행 조건은 아니다.

## 2026-12-03 수정 호스트 실폰 재시험

- 17:31 폰이 빠진 상태에서 뷰어를 시작했다. 연결 후 Windows가 일반 USB 모드 장치를 열고 가상 포트에 붙였지만 게스트 EP0 열거가 시작되지 않았다.
- 17:38 같은 이미지와 별도 SQLite로 폰을 연결한 채 뷰어를 시작하니 AOA 전환, 인증, 발견, 영상 표시까지 성공했다. 물리 분리 시 마지막 대시보드가 남았다. 마지막 영상 ACK의 TLS 쓰기에는 기대 길이 39바이트가 기록됐고 실제 쓰기 결과는 남지 않았다.
- 미처리 DMA 완료 인터럽트를 분리 시 지우는 MUSB 결함을 단위 시험에서 재현했다. 분리 중 손실된 전송에 DMA 오류 완료를 전달하도록 수정했다. 관련 호스트 단위 시험 47개가 통과했다.
- 같은 DMA 수정 호스트의 가상폰 단독 시험은 분리 1회, 순정 화면 반환, 새 TLS, 재연결 후 영상 ACK 1개 및 녹색 프레임까지 통과했다. 결과는 `build/stock-aa-final-20261203/host-dma-virtual/virtual-phone.json`이다.
- 17:45부터 새 DMA 후보에서 공기계가 다시 대시보드를 표시했다. 17:49 PC에서 가상 포트를 분리·재연결하자 WinUSB는 같은 AOA 주소 53을 다시 열었다. 분리 직전 DMA/TX/RX 대기 IRQ와 보류 읽기는 모두 비어 있었다. 재연결 시 게스트의 MUSB `DEVCTL=0`, USB IRQ 0이었고 새 AAP 버전 요청이 없었다. 마지막 대시보드는 약 2분 뒤에도 남았고 앱 목록 터치에 반응하지 않았다. Android Auto 로그는 17:49:16에서 멈췄지만 순정 UART 로그는 17:55 이후에도 계속 기록됐다. 실제 정지 지점이 DMA라고 판정할 근거는 없다.
- Windows에서 공기계는 여전히 물리 포트 2에 AOA 장치로 등록돼 있었다. Windows 포트 자체의 전원 재시작은 관리자 권한이 필요한데 현재 작업 환경은 일반 권한이다. 뷰어의 가상 재연결, Windows 포트 전원 재시작, 실제 케이블 재연결 결과를 각각 기록한다. [Microsoft USB 포트 전원 제어](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/usbioctl/ni-usbioctl-ioctl_usb_hub_cycle_port)
- 실폰 물리 분리·재연결 성공은 0/3이다. 수동 종료·재실행과 새 호스트의 1시간 연속 시험은 미검증이다. 이전 실폰 20분 22초 결과는 별도로 유지한다. 호스트만 변경했고 새 게스트 이미지나 실기 설치 패키지는 생성하지 않았다.
- 최신 로그와 화면은 `build/stock-aa-final-20261203/phone-runs/20261203-174515-901f35aaecac4aa9a9fde5811ca3d3bc/`에 보존했다. 다음 재현 시 WinCE USB OUT의 제출·완료와 제거 콜백, MUSB의 SESSION 재설정, 순정 화면 반환 지점을 함께 계측한다.

## 패키징과 실기

- 실기 화면에서 S/W `GD13MY.KOR.SOP.00.061`, Firmware `GD13_I.KOR.SOP.150226.013`, NAVI APP `GD13MY.KOR.SOP.250107.13`, MAP `KOR.18.42.62`를 확인했다. 부품 번호·HW 리비전은 미확인이다. 쇼트 우려가 제기된 상태이며 임의 배선·분해·전원 재인가를 요구하지 않는다.
- PC에서 OEM APP 재구성과 재추출 검증, 실폰 성공 이미지에서 변경 모듈 두 개를 되돌린 뒤 FAT 파일 129개 일치를 확인했다. 순정 `install.ini`에는 APP 설치 전 DiskA 포맷 설정이 있고, 실제 쓰기·검사 순서와 독립 USB/SD 복구는 검증되지 않았다. `AVNRecovery.exe` 경로 문자열만으로 무부팅 복구를 보장할 수 없다. PC 시험 패키지와 설치 승인 패키지를 분리한다. [기존 패키징](../firmware/FIRMWARE_PACKAGING.md)
- 최초 실기 후보는 메뉴 수동 실행, 부팅·USB 자동 실행과 경고 자동 동의 기본 OFF, 순정 우선권 유지다. BSP·커널·MICOM·부트로더·지도 영역은 변경하지 않는다. 실기 쓰기는 독립 복구 확인과 별도 승인 이후에만 진행한다. G드라이브는 연구 저장 매체이며 백업과 별도 명시적 포맷 승인 전까지 읽기 전용으로 조사한다.

## 설치 사전 검사 진입점

`tools/verify_gd13my_app.py`는 원본 .061 APP 쌍과 비교해 헤더·멤버 MD5, 전체 CRC32·MD5·SHA-256 및 변경 경로를 점검한다. 동일 버전 순정 APP 파일 쌍은 F드라이브 `build/stock-aa-install-preflight-20261203/stock-app-reference/`에 보존했다. 119개 파일이 일치했고 변경한 헤더는 거부됐다. 이 디렉터리는 PC 복원 검사용이며 OEM 설치 매체를 구성하지 않는다.

```powershell
python tools/verify_gd13my_app.py build/stock-aa-install-preflight-20261203/stock-app-reference --expected build/stock-aa-install-preflight-20261203/original-app-integrity.json
```

순정 GD13MY `install.crc` 첫 줄 `da46babf`는 후속 원시 바이트의 CRC32와 일치하며, 순정 `install.md5`도 `install.exe`와 일치했다. 이 비교만으로 설치기의 검사 순서나 실패 후 복구 동작을 확정할 수 없다. OEM 설정은 APP·ACC·MAP 포맷과 BSP·MICOM 설치를 활성화한다. APP 전용 설정을 실기가 수락하고 보호 영역을 그대로 두는지는 미검증이다. G:는 약 16GB SanDisk Cruzer Blade FAT32이며, 읽기 전용 확인 시 점유량 약 15.24GB가 F: 여유 약 14.70GB를 넘었다. 전체 보존에는 다른 저장 공간이 필요하다.

## USB OUT 정체 시 순정 화면 반환 후속

이전 실폰 로그에는 마지막 TLS 송신의 예상 길이만 남았다. 이제 진단 빌드는 USB OUT 제출 직전·반환 직후·전송 닫기 직전을 기록하며 호스트는 MUSB SESSION 변경을 기록한다. 기존 WinCE 클라이언트는 USB 제거 콜백을 등록하지 않고 `USBDeviceAttach` 안에서 세션을 동기 처리한다. 순정 USBD의 제거 시점과 오래된 실폰 정체를 양쪽에서 상호 확인하려면 새 실폰 로그가 필요하다. [WinCE USB 제거 콜백](https://learn.microsoft.com/en-us/previous-versions/windows/embedded/ms902162%28v%3Dmsdn.10%29)

투사 창의 기존 타이머가 미완료 TLS OUT 전송만 감시한다. 1차 장애 주입에서는 기존 USB 유휴 제한 20초가 화면 감시기보다 먼저 만료됐다. 화면 반환은 USB 유휴 제한과 독립적으로 동작하도록 기존 TLS 예산과 같은 8초로 설정했다. 정적인 영상이나 새 프레임 간격은 판단에 사용하지 않는다. 화면을 먼저 숨기고 기존 취소 이벤트를 신호하며 자동 실행은 차단한다. USB 세션 정리가 끝난 후 순정 메뉴에서 수동 시작할 수 있다.

ARM 진단 빌드, 호스트 단위 시험 47개, 가상폰 전용 시험 이미지 재추출 검증을 완료했다. 결과 경로는 `build/stock-aa-out-stall-20261203/`이다. 1차 UART 로그와 두 시험 이미지의 해시는 각각의 실행 폴더와 `image.json`에서 확인할 수 있다. 8초 후보의 격리 장애 주입 명령은 `build/stock-aa-out-stall-20261203/run-virtual.ps1 -Scenario stall -Revision '-r2'`다.

8초 후보는 가상폰 첫 프레임과 ACK 후 bulk OUT 완료 IRQ를 억제하는 시험을 통과했다. WinCE UART에서 화면 반환 및 숨김이 USB 전송 닫기보다 먼저 기록됐고, 가상 USB 케이블을 연결한 채 순정 지도 픽셀이 다시 나타났다. `virtual-stall-r2/virtual-phone.json`과 UART를 보존했다. 이미지 SHA-256은 `f394ce41d68d58df93efea03a307dd7f10f8347baf27eb0193040fac9e21f657`이다. 실폰 재연결과 OEM 설치 안전성은 별도 검증 대상으로 남는다.

같은 8초 후보의 일반 가상폰 재연결 시험도 통과했다. 분리 후 표시 반환, 재연결 후 새 TLS, 영상 ACK 1개 및 녹색 픽셀 3개를 `virtual-replug-r2/virtual-phone.json`에서 확인했다.

별도 실폰 시험용 에뮬레이터 이미지 `build/stock-aa-out-stall-20261203/physical-image/gd13my-stock-aa-recovery.img`의 SHA-256은 `f6c0db66c093b0e97e376a77dafab551ad51adde119f4e9b8f7d6764c78b6d80`이다. 이전 성공 이미지 사본에 USB·투사 DLL 두 개를 넣고 재추출했다. 기존 로컬 진단 인증 옵션과 외부 등록 파일, 센서·오디오·마이크 설정을 대조했다. 런처 사전 검사까지 통과했다. `build/stock-aa-out-stall-20261203/launch-stock-aa-out-stall.ps1 -UsbPort 1-2 -Seconds 7200`은 독립 상태 DB를 사용한다. 기존 뷰어를 유지 중이며 이 후보의 실폰 연결은 미검증이다.

## 실폰 오디오 재시작과 최초 APP 후보

실폰 시험 `20261203-205400-782382b125af4a7e9f7fc5f8ba995534`에서 첫 영상과 USB 분리 후 8초 감시기, 투사 창 숨김, 순정 지도 표시를 확인했다. 후속 장시간 시험 `20261203-215511-4be137bcf80f4ef4aee1049e68989f3c`에서 첫 영상과 PCM 큐 진입은 성공했다. 같은 오디오 채널의 SETUP 한 번 뒤 START → STOP → START가 왔고, 두 번째 START에서 `projection_rejected`, 종료 코드 10이 기록됐다. 장시간 시험은 중단됐다. 첫 일시정지의 발단은 미확인이다. WinCE 오디오 채널은 이제 STOP 뒤에도 협상 완료 상태를 유지한다.

순정 `install.exe`의 ARM 포맷 경로는 테스트용 API 응답에서 `FormatVolumeEx` 성공 후 `MountPartition`을 호출했고 포맷 실패 후에는 마운트하지 않았다. `AVNRecovery.exe`의 ARM 복사·실행 분기는 DiskB의 설치 파일, DiskA의 설치 파일 순으로 시도하고 임시 파일을 `/emergency`로 실행했다. 두 파일이 없으면 순정 Explorer로 넘어갔다. 이 시험은 CE API를 모의 처리했으며 물리 USB/SD, MICOM 및 실제 쓰기 호출은 실행하지 않았다. OEM 설치 전체의 APP 전용 쓰기 순서와 독립 복구는 미확인이다.

PC 검증 자료는 `build/gd13my-first-app-20261203/`에 저장했다. 동일 버전 순정 복원용 APP 파일 119개와 독립 진단 앱의 ARM 모의 실행을 확인했다. 설치·복구 확인 순서는 그 폴더의 `PC-CHECKLIST.md`에 있다. 설치용 매체 작업은 독립 복구와 보호 영역 쓰기 방지 검증 이후 단계다.

수정한 ARM 오디오 핸들러 시험에서 두 번째 START 뒤 세션 37의 PCM ACK를 확인했다. PC APP `pc-app-audio-r2/`는 122개 파일을 재추출했다. 순정 파일 115개가 동일했고 네 개의 교체와 세 개의 추가만 관측됐다. 체크섬과 .061 ROM import 검사 결과는 `pc-app-audio-r2-integrity.json`에 있다. 순정 DiskA 사본과 대조한 PC 이미지 SHA-256은 `55a53dc49ebd4d1bf594e31390218a651da7c0e532266999de8d63eb691686b0`이다. 이 이미지에는 자동 실행·동의 옵션과 시험용 자격 증명 파일이 없다.

새 실폰 시험용 에뮬레이터 이미지 SHA-256은 `02f5576d1fa00d5606c378e9f7758b336ecf1101717c237a01ed74a086e11afc`이다. `launch-audio-restart-phone.ps1`은 기존 진단 인증 옵션을 유지한 시험 이미지를 별도 SQLite로 실행한다.

정확한 PC 패키지 이미지로 순정 부팅, 지도와 순정 메뉴, Android Auto 수동 진입, AAP 버전 응답까지 확인했다. 에뮬레이터가 `TLS guest UTC unavailable or invalid`를 기록해 해당 시험에서 TLS·영상으로 진행하지 못했다. 검증용 UTC 파일과 시스템 관리자 보조 패치를 PC APP에 넣지 않았다. 손상된 APP 헤더와 압축 볼륨은 PC 사전 검사에서 각각 거부됐다.

새 실폰 시험 `20261203-225805-67eec3e4365f4f6abe8664c0bcc2b0ca`에서 첫 화면, 첫 PCM 큐 진입, 채널 4의 STOP → START → STOP 처리와 이후 영상 갱신을 확인했다. 같은 재시작 뒤 이전의 채널 거부나 세션 종료가 발생하지 않았다. 해당 패킷 구간에서 두 번째 START 뒤 곧바로 STOP이 들어왔고 그 사이 PCM은 확인되지 않았다. 자동 일시정지의 발단과 1시간 연속 재생은 별도 검증 대상이다. 소스 범위와 저장 장치 오버레이 단위 시험 49개가 통과했다.

같은 이미지로 물리 USB 분리·재연결 세 차례, 순정 지도 반환, WinUSB 핸들 반환과 WinCE 연결 콜백 종료를 확인했다. 자동 재개는 세 번 모두 시작되지 않았고, 순정 메뉴에서 수동 실행한 뒤 세 번 모두 새 TLS와 첫 영상이 확인됐다. 앱 목록의 종료에서는 영상 채널 STOP 이후 USB IN 응답 시간이 반복해서 초과됐고 정상 종료 메시지나 순정 지도 반환은 확인하지 못했다. 음악은 여전히 자동 일시정지했다. 기록된 PCM 344,064바이트는 48 kHz 스테레오 기준 약 1.8초 분량이며 게스트 시간 약 18.4초에 걸쳐 도착했다. 파일 공급원이나 호스트 실행 조건을 바꾼 대조가 필요하다.

## 최종 PC APP 후보와 OEM 설치기 검증

`build/gd13my-final-app-20261204/release-pc/`에 OEM APP 헤더·압축 볼륨, .061 순정 복원용 APP, 무결성 매니페스트, 검사기, ARM 진단 도구와 절차를 모았다. 재추출한 후보 122개 파일의 체크섬, .061 ROM import, 변경 이외 순정 115개 파일 동일성을 확인했다. 순정 복원용은 119개가 일치했다. 후보 DiskA SHA-256은 `b6e228d445bca086e2831b6d07f780912d7cbbe18e36850024450b78f592ec1c`이다. 자동 실행과 경고 자동 동의는 기본 OFF다. 호스트 FILETIME 시험 보정과 시험용 자격 증명은 후보에 포함되지 않는다.

후보 기반 WinCE 가상폰 시험에서 순정 부팅과 수동 실행, TLS, 영상 12/12 ACK, 터치, PCM 재시작 및 후방카메라 우선 전환을 확인했다. 별도 VIDEO STOP 시험에서 USB 연결이 유지된 상태로 순정 지도 픽셀과 WinCE USB 연결 콜백 종료를 확인했다. 초기 연결과 가상 재연결 2회에서 영상 ACK와 투사 창 해제를 모두 확인했으며 첫 세션 복합 터치 순서 불일치로 재연결 시험 전체는 실패로 기록됐다. ARM/API 모의 시험에서는 정상 연결 5회, TLS 및 영상 장애, VIDEO STOP/START 뒤의 추적 드라이버 자원 잔류가 0개였다. 최종 후보 실폰 인증·앱 종료, WinCE 전체 장시간 누수, 실차 경고 우선권은 미검증이다.

`tools/verify_gd13my_oem_gate.py`는 순정 ARM 설치기에서 손상된 전체 CRC와 APP MD5 거부 분기를 재현한다. 검증 모드 2의 CRC 실패 분기는 설치 상태 파일 생성에 도달하지 않는다. 성공하면 쓰기 보호 해제 뒤 DiskA 설치 상태 파일을 생성하는 경로로 가며, 지도 플래그에 따라 DiskA2도 쓰기 보호 해제 대상에 들어간다. 적용 모드 1은 동일한 전체 CRC 검증을 건너뛰며 APP 포맷 함수에는 `[app] format` 조회보다 먼저 포맷 호출에 도달하는 분기가 있다. 실제 저장장치 최초 쓰기 시점과 보호 영역의 미기록은 이 ARM/API 시험으로 입증되지 않았다. `AVNRecovery.exe`의 복사·실행 분기는 기존 ARM 시험 범위에서 확인됐고 순정 APP이 실행되지 않는 상태의 독립 USB/SD 복구와 전원 중단 복구는 미확인이다. 이 후보는 PC 검증 전용으로 보관한다.

별도 수동 실행 경로에서 첫 영상 이후 MUSB Bulk OUT 완료 인터럽트를 막았고 가상 USB 연결 상태에서 순정 지도가 약 8초(게스트) 뒤 돌아왔다. 집중 단위 시험 72개가 통과했다. 재현은 F드라이브 시험 폴더의 `run-candidate.ps1` 및 `run-out-stall-manual.ps1`과 `release-pc/PC-RELEASE-NOTES.md`를 참고한다.
