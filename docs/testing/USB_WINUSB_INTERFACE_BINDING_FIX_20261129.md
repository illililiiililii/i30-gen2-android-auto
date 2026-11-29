# Windows AOA/ADB WinUSB 바인딩 진단과 수정 후보 — 2026-11-29

## 범위와 상태

이 문서는 실폰 AAP 버전 요청 실패의 **pre-TLS 전송 계층** 진단과 최소 수정을 기록한다. 폰에서 확인된 `통신 오류 16`의 정확한 의미, 과거 성공 세션의 원본 `55 B` descriptor, 실차 성능은 여전히 UNKNOWN이다. 이 문서만으로 실폰 복구를 주장하지 않는다.

- 대상 분기: `feature/aare-auto-connect`
- 과거 정상 소스 기준: `f004f6f3f2949f55956ce16d3c8b2bba1fb5fed7`
- 진단 소스 기준: `b88ece708c3e2e490904337039d1c562fa13e231` 및 현재 HEAD
- 변경 대상: 호스트 전송 어댑터만. 게스트 USB/TLS/AAP, 펌웨어, 드라이버, AOA 식별자, 인증서는 변경하지 않는다.

## 확인된 실패 경로

과거 정상 이미지와 `f004f6f` 소스를 같은 폰/호스트에서 다시 실행한 Test A에서 순정 내비까지 부팅한 뒤 같은 지점이 재현됐다.

1. AOA START 후 `18d1:2d01`로 재열거.
2. 전체 Configuration Descriptor HEX(expanded):

   ```text
   09023f00020104c0000904000002ffff000507058102000200070501020002000904010002ff42010507050202000200070582020002000824800c00010001
   ```

   interface 0은 `ff/ff/00`, bulk IN `0x81`, bulk OUT `0x01`. interface 1은 `ff/42/01`, ADB endpoint `0x02`/`0x82`다.
3. WinCE가 첫 AAP Version Request `00030006000100010006`을 endpoint `0x01`로 보낼 때 `libusb=-1`, errno `5`, `USB I/O failed: [Errno 5] Input/Output Error`로 실패.
4. TLS, `AUTH_COMPLETE`, discovery, 첫 프레임은 시작되지 않았다. 따라서 인증서/TLS 회귀가 아니다.

## 근거: libusb가 AOA 대신 ADB 핸들을 interface 0으로 사용

`LIBUSB_DEBUG=4` 로그에서 다음이 확인됐다(VERIFY).

```text
extra GUID: {C3516FF6-1B2B-426D-A2D9-7A1B1634AA0A}   // AOA
extra GUID: {F72FE0D4-CBCB-407D-8814-9ED673D0DD6B}   // ADB
[set_composite_interface] failure to read interface number for USB\VID_18D1&PID_2D01&MS_COMP_MTP&SAMSUNG_Android
[set_composite_interface] interface[0] = \\?\USB#VID_18D1&PID_2D01&MS_COMP_MTP&SAMSUNG_Android#...
[set_composite_interface] failure to read interface number for USB\VID_18D1&PID_2D01&ADB\...
[set_composite_interface] interface[0] = \\?\USB#VID_18D1&PID_2D01&ADB#...
[winusbx_submit_bulk_transfer] matched endpoint 01 with interface 0
[winusbx_submit_bulk_transfer] writing 10 bytes
[windows_handle_transfer_completion] ... errcode 87, length 0
```

두 custom-GUID interface 모두 interface 번호를 읽지 못해 `interface[0]`으로 기록되고, 나중에 열거된 ADB 경로가 AOA 경로를 덮어쓴다. PyUSB가 같은 endpoint `0x01`로 10바이트를 쓰면 동일하게 실패한다.

같은 시점에 AOA 경로를 직접 연 WinUSB `ctypes` probe는 다음과 같이 성공했다(VERIFY).

```text
QueryPipe 0 ... address 0x81
QueryPipe 1 ... address 0x1
WritePipe: 1 error 0 written 10
```

SetupAPI로 GUID `{C3516FF6-...}`의 present interface를 열거하면 현재 AOA 경로 하나가 나오고, 기존 PyUSB/libusb 핸들이 열려 있어도 AOA 경로를 동시에 열고 pipe table을 조회할 수 있었다. 따라서 드라이버 미바인딩, 잘못된 endpoint 번호, WinUSB 자체 결함은 이 증거에서 제외된다.

과거 성공 세션은 `55 B` AOA descriptor였고 현재 실패 세션은 `63 B`다. `63 B`에는 위 ADB interface가 포함된다. 원본 `55 B` payload가 없으므로 descriptor 길이 자체의 인과는 INFERRED이며, 직접 확인된 원인은 **두 WinUSB interface의 libusb composite interface 매핑 충돌**이다.

## 최소 수정

- `src/i30_receiver/usb_winusb.py` 추가
  - SetupAPI로 present WinUSB interface path를 열거한다.
  - AOA GUID `{C3516FF6-...}` 경로 중 현재 VID/PID와 일치하고 ADB가 아닌 경로를 선택한다.
  - 선택한 경로를 `CreateFileW` + `WinUsb_Initialize`로 열고 endpoint table을 확인한 뒤 `WinUsb_ReadPipe`/`WritePipe`를 `PyUSB`의 `device.read`/`device.write`와 같은 모양으로 노출한다.
  - pipe timeout을 설정하고, native 오류 코드를 메시지와 예외 속성에 남긴다.
- `src/i30_receiver/usb_pc.py`
  - Windows이고 AOA configuration에 interface 0 외의 `ff/42` ADB interface가 있을 때만 위 직접 핸들을 사용한다.
  - 이 경우 libusb `claim_interface`를 호출하지 않아 잘못된 interface 핸들을 사용하지 않는다.
  - 단일 interface 또는 비-Windows 경로는 기존 libusb 경로를 그대로 유지한다.
  - `UsbLink`가 직접 핸들을 소유할 때는 자기 `close()`를 호출하고, libusb 핸들일 때만 기존 `dispose_resources`를 호출한다.
- `tools/gd13my_usb_pc.py`
  - 진단 로그에 `transport=winusb-direct|libusb`와 native 오류 코드를 기록한다. 동작 분기 자체는 변경하지 않는다.
- `tests/test_gd13my_projection.py`
  - ADB interface 존재 여부 판별, 직접 WinUSB 핸들 선택 및 libusb claim 생략, 단일 interface의 기존 경로 유지를 검증한다.

이 수정은 AOA 식별자, manufacturer 문자열, 인증서, 게스트 이미지, 드라이버 바인딩을 변경하지 않는다. AOA control 요청은 기존 libusb 경로를 유지하고, 재열거 후 bulk endpoint만 올바른 AOA interface로 연다.

## 한계

- 현재 호스트에 설치된 Samsung AOA 드라이버 GUID를 상수로 사용한다. 다른 폰/드라이버가 다른 GUID를 쓰면 이 분기는 경로를 찾지 못하고 `InterfaceNotReady`로 실패한다.
- live AOA 경로가 둘 이상이면 임의 선택하지 않고 실패한다. 다중 폰 동시 연결은 이 수정의 검증 범위가 아니다.
- `WinUsb_QueryPipe`가 반환한 `MaximumPacketSize`는 이 호스트에서 0으로 읽혔지만 endpoint 주소는 정확했고 직접 쓰기가 성공했다. 현재 코드는 endpoint 주소만 검증한다.
- 실폰/에뮬레이터 결과와 실차 결과를 혼동하지 않는다. 실차 성능은 미측정이다.

## focused 검증 (2026-11-29)

```powershell
$py='C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe'
& $py -m py_compile src/i30_receiver/usb_pc.py src/i30_receiver/usb_winusb.py tools/gd13my_usb_pc.py tests/test_gd13my_projection.py
& $py -m unittest tests.test_gd13my_projection tests.test_phase2
git diff --check
```

- `py_compile`: exit 0
- `tests.test_gd13my_projection` + `tests.test_phase2`: 36 tests, OK
- `git diff --check`: LF→CRLF 경고만 존재
- 실제 AOA 인터페이스 열기: `OPENED ...#6&2c3ff2bd&0&0000#{c3516ff6-...}`, endpoints `0x81`/`0x01`, `CLOSED` (bulk 전송 없음)

## 첫 실폰 재검증 (2026-11-29 11:21)

`build/winusb-fix-20261129/live/gd13my-window-20261129-112118-826811.*`에서 순정 내비 readiness(`MAIN mode ACK from APP`, `CMAP::OnHardKey_NAVIMENU()`)까지 부팅한 뒤 AAP version request를 다시 보냈다.

- `accessory_claimed ... transport=winusb-direct` — 직접 AOA 핸들 선택 VERIFIED.
- `first_bulk_out_start address=8 endpoint=0x01 length=10 interface=0`
- `first_bulk_out_failed ... error=USB bulk write timed out [native=121]`

기존의 libusb `errcode 87`은 사라졌다. 이 세션은 phone이 이미 AOA 오류 화면 상태로 재열거 없이 시작됐으므로 폰 측 수신 상태는 UNKNOWN이다. B/C/D 변형은 실행하지 않았다.

## 재연결 후 최종 실폰 검증 (2026-11-29 11:38)

사용자가 USB를 분리·재연결한 뒤 normal `04e8:6860`에서 같은 수정으로 세션을 시작했다. `build/winusb-fix-20261129/live2/gd13my-window-20261129-113840-713932.*`에 원본과 `success-*` 사본을 보존했다.

- normal descriptor `136 B` → AOA START → AOA descriptor `63 B` 재열거 VERIFIED.
- `accessory_claimed address=10 interface=0 config=1 bulk_in=0x81 bulk_out=0x01 transport=winusb-direct` VERIFIED.
- `first_bulk_out_ok ... written=10`, `version_response ... hex=000300080002000100070000` VERIFIED.
- serial log에서 `TLS 1.2 authenticated`, `Android Auto AUTH_COMPLETE sent`, `encrypted service discovery request received`, `authenticated service discovery completed`, `video channel opened`, `H.264 video stream started`, `projection frame presented` VERIFIED.
- 초기 cycle에는 `TxCSR_H_Error at EP 1` → `i30 CE TLS USB write interrupted`와 `native=121`이 관측됐다. 재연결 후 후속 cycle에서 성공했으므로 `native=121` 단일 코드로 폰 측 결함을 확정하지 않는다.
- state DB hash는 `build/gd13my-aa-autostart-v8/live-user-diska.sqlite3`와 동일(`STATE_MATCH=True`). 세션은 정상 종료했고 재검증 과정에서 B/C/D 변형이나 외부 의존성 변경은 하지 않았다.

결론: 호스트 WinUSB interface 바인딩 수정으로 실폰 AARE 첫 프레임까지 복구됐다. 실차 성능과 Google AA 휴대전화 화면의 독립 확인은 여전히 UNKNOWN이다.
