# GD13MY Windows USB 열거와 새 휴대폰 바인딩

2026-12-07. PC의 libusb·WinUSB 호스트 경로를 확인했다. WinCE 펌웨어와 기존 시험 이미지는 변경하지 않았다. 실차 설치는 HOLD다.

## 같은 VID/PID에서 달라진 드라이버

연결된 새 Samsung 폰은 포트 `1-2`, 일반 모드 `04e8:6860`, USB 2.0 High-Speed로 열거됐다. 캐시된 구성 설명자는 읽혔다. 활성 구성 조회에서 PyUSB가 먼저 호출한 `libusb_open`이 `LIBUSB_ERROR_NOT_FOUND (-5)`와 `errno=2`를 반환했다. AOA 제어 요청 51 이전에 실패했다.

| 항목 | 새 폰 일반 모드에서 관찰 | 기존 실폰 성공 로그 |
| --- | --- | --- |
| 일반 모드 | `04e8:6860`, 캐시 구성 1개 | `04e8:6860`, WinCE가 구성 설명자와 AOA 2 응답 수신 |
| USB 인터페이스 | 0은 MTP, 1·2는 CDC 모뎀 제어·데이터 | AOA 재열거 이후 AOA와 ADB가 별도 기능으로 노출 |
| Windows 서비스 | 부모 `dg_ssudbus`, 자식 `WUDFWpdMtp`와 `Modem`. 현재 WinUSB 자식 없음 | AOA 데이터와 ADB가 각각 WinUSB에 연결 |
| 성공 지점 | 장치 열거와 캐시 설명자까지 | `18d1:2d01` 재열거, AAP 1.7, TLS 및 영상 |

마지막 열은 기존 폰의 UART·호스트 로그와 당시 바인딩 기록이다. 예전 장치에 남은 비활성 WinUSB 등록과 현재 폰의 실제 바인딩을 구분했다. [기존 실폰 성공 기록](GD13MY_PHYSICAL_GAL_AUDIO_DISCOVERY.md) · [Windows 인터페이스 혼동 검증](USB_WINUSB_INTERFACE_BINDING_FIX_20261129.md)

## 호스트 변경과 검사

- `probe_gd13my_phone.py --list`는 USB 포트를 일반적으로 표시한다. `--inspect 1-2`는 장치 ID, 캐시된 인터페이스·엔드포인트와 Windows 장치 열기 결과를 출력한다. Inspect는 AOA 전환 요청을 보내지 않는다.
- 명시적으로 지정한 포트의 다른 제조사 폰은 호스트가 AOA 1/2 응답을 확인한 후 GD13MY와 동일한 액세서리 식별자로 전환한다. WinCE에는 재열거되고 데이터 인터페이스가 열린 AOA 기기를 전달한다. USB 저장소·허브는 제외하고, 자동 포트 선택은 기존에 아는 장치만 대상으로 삼는다.
- Windows AOA+ADB 구성에서는 USB 설명자가 지정한 AOA 인터페이스 번호와 Windows에 등록된 해당 WinUSB 경로를 맞춘다. Samsung의 기존 별도 인터페이스 GUID도 유지한다. 동일 VID/PID 후보가 여럿이면 잘못된 장치를 열지 않도록 중단한다. 등록 경로 시험에서는 표준 MI_00, Samsung 전용 경로 및 ADB 제외를 대조했다.
- 새 폰의 실측은 `libusb_open`에서 같은 오류를 반환했다. 이 시점에는 호스트에서 사용할 USB 제어 전송 경로가 필요하다. 새 폰에서 AOA·AAP 전체 연결을 검증하지 못했다.

## USB 디버깅 없이 시험할 때

AOA 1.0은 USB 디버깅을 요구하지 않는다. Google의 Desktop Head Unit은 AOA와 ADB 터널을 별도로 안내하고, Windows AOA에서는 휴대폰에 WinUSB를 바인딩해야 할 수 있다고 명시한다. 따라서 휴대폰에 디버깅 권한을 주지 않고도 Windows 쪽 USB 드라이버로 시험할 수 있다. [Android AOA 명세](https://source.android.com/docs/core/interaction/accessories/aoa) · [Google DHU 안내](https://developer.android.com/training/cars/testing/dhu)

| PC 접근 방식 | 현재 판단 |
| --- | --- |
| PC의 대상 USB 기능에 WinUSB 연결 | 공식 DHU가 안내하는 경로. 변경 대상이 현재 MTP 기능이면 Windows 파일 전송에도 영향을 줄 수 있으므로 기존 바인딩과 복원 절차를 확인한 뒤 벤치에서 시험한다. |
| UsbDk | 기존 WinUSB 외에 libusb가 지원하는 Windows 경로. 이 PC에는 설치되어 있지 않고 libusb 문서는 안정성 문제를 이유로 권장하지 않는다. |
| Linux USB 패스스루 또는 WSL과 usbipd-win | 휴대폰 디버깅을 켤 필요가 없는 별도 벤치. Windows 네이티브 뷰어에서 바로 쓸 수 있는 설정은 아니며, 이 PC에는 usbipd 명령이 없었다. |

휴대폰 설정, ADB 승인, Windows 드라이버를 변경하지 않았다. 재연결 후 첫 확인은 `tools/probe_gd13my_phone.py --inspect 1-2`의 `windows_usb_opened`다. 이어 AOA 재열거와 AAP 버전, 마지막으로 영상 출력을 확인한다. [libusb Windows 드라이버](https://github.com/libusb/libusb/wiki/Windows) · [Microsoft WSL USB 연결](https://learn.microsoft.com/en-us/windows/wsl/connect-usb)

호스트와 기존 에뮬레이터의 회귀 198건 중 195건을 통과했고 3건을 건너뛰었다. 원시 시험 로그는 로컬 build/physical-winusb-generic/regression-final.log에 있다.

## 뷰어 실행 중에만 WinUSB 사용

2026-12-07. 사용자 승인 뒤 PC에 있던 WinUSB 패키지 `oem172.inf`를 선택했다. 해당 패키지와 원래 Samsung 드라이버 `oem196.inf`가 정확히 그 휴대폰 인스턴스에 호환되는지 먼저 읽기 전용으로 확인했다. 드라이버 패키지를 새로 설치하거나 삭제하지 않았다. Windows 관리자 승인은 세션 전환 시 필요하다.

`run_gd13my_phase78.ps1`에 명시적 `-UsbPort`, `-TemporaryWinUsbInstance`, `-TemporaryWinUsbInf`를 함께 주면 뷰어를 연 뒤 관리자 감시 프로세스가 실행된다. 뷰어가 이미 열려 있으면 `watch_gd13my_winusb.ps1`에 `-ViewerProcessId`, `-InstanceId`, `-WinUsbInf`를 준다. 장치 인스턴스에는 장치 관리자의 장치 인스턴스 경로 전체를 사용한다. OEM INF 번호는 이 PC에서 확인한 값이다. 호환 패키지라도 설치된 다른 장치 인스턴스에 일괄 적용하지 않는다.

감시는 드라이버를 바꾸기 전에 `%ProgramData%\GD13MY\PhoneDriverSession`에 복원 상태를 저장한다. 뷰어 프로세스 종료를 감지하면 기존 INF를 복원한다. AOA 모드가 남아 있으면 동일한 일련 식별자, 허브 및 물리 포트가 맞는 경우에만 해당 포트를 한 번 다시 열거한다. 일반 모드가 즉시 돌아오지 않으면 최대 20분간 대기하며, 그동안 같은 포트에 다시 연결되면 기존 드라이버를 복원한다. Windows 재시작이나 감시 프로세스 종료로 대기가 끊기면 호환 폰을 다시 연결하고 `watch_gd13my_winusb.ps1 -Recover`를 실행한다. [Microsoft 장치별 드라이버 적용](https://learn.microsoft.com/en-us/windows/win32/api/newdev/nf-newdev-diinstalldevice) · [USB 포트 재열거](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/usbioctl/ni-usbioctl-ioctl_usb_hub_cycle_port)

| 실폰 확인 | 결과 |
| --- | --- |
| 뷰어 실행 중 일반 USB 장치 열기 | `oem172.inf`와 WinUSB 서비스 적용을 확인했고 기존 `libusb_open` 실패를 통과 |
| USB 디버깅 없이 AOA 및 영상 | `18d1:2d00`, AAP 1.7, TLS 1.2 상호 인증 및 첫 영상 프레임. 영상은 폰에서 Android Auto 초기 설정을 확인하라는 안내까지 표시 |
| 첫 종료 시험 | 뷰어를 닫은 뒤 AOA가 남았다. 확인된 포트를 재열거하자 기존 Samsung 드라이버 복원 |
| 자동 감시 재시험 | 뷰어 종료로 일치하는 포트의 재열거를 자동 수행했다. 폰이 AOA 모드에 남아 케이블을 다시 연결한 뒤 감시가 `oem196.inf`와 MTP 바인딩을 복원 |

마지막 시험 뒤 뷰어는 닫혔고 `dg_ssudbus`와 `WUDFWpdMtp`가 원래 기능에 연결돼 있다. 폰 파일 열기, USB 디버깅 활성화, WinCE 펌웨어 및 실차 변경은 수행하지 않았다.
