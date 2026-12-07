# GD13MY PC 안정화와 순정 장치 검증

2026-12-08 KST. 시작점은 `0e85fc4`이며 순정 .061과 별도 PC 사본을 사용했다. 실기 설치 판정은 **HOLD**다.

## COM4와 순정 버튼음

**VERIFIED · WinCE.** `Uart4`의 `MemBase=0x18000000`, `Gpio=28`, `Irq=156`을 ROM 레지스트리에서 확인했다. `quart.dll`은 COM4에서 2바이트 간격의 8비트 UART 레지스터와 별도 16비트 FPGA 접근을 사용한다. 이전 레지스터 은행은 LSR을 0으로 읽었고 RX, TX 및 인터럽트가 없었다. 순정 `GDDPComH.exe`는 GPIO92를 내렸다가 올렸고, 첫 모형의 반대 극성에서는 수신 0바이트였다. 최종 모형에서는 GPIO28 상승에서 순정 드라이버가 IIR의 RX timeout을 읽고, FIFO에서 `\r\n*PSTU\r\n` 아홉 바이트를 가져간 뒤 인터럽트를 다시 열었다. 전송 재설정 없이 순정 앱이 `Normal Power On Invoked`에 도달했다. 같은 세션의 폰 버튼에는 계속 `BT NOT BT Complete`가 기록됐다. Windows Bluetooth 페어링 및 A2DP·AVRCP·HFP는 검증 대기다. [Parrot 계열 기동 알림 사양](https://fccid.io/m/0d176fd7eb69dd729c2babc684937124cf32d28fa6244616bf273b6f23f50643.pdf#page=19)

**VERIFIED · WinCE.** `Faile BEEP`은 순정 `uComH_New.exe`에서 버튼음 허용 비트가 꺼진 경우였다. 순정 MICOM V850의 `0x597a6 → 0x5913c`는 `D0 49` 요청을 받고, `0x59d66`은 13바이트 `D0 59` 오디오 상태를 구성한다. WinCE `0x16824`가 세 번째 인자의 비트 1을 읽는다. 가상 MICOM이 이 상태를 회신하자 순정 앱의 `setBeepEnable -ON`과 안전 안내 버튼의 `D0 E1 01` 요청 1회를 확인했다. PCM 또는 실제 MICOM 효과음은 이 시험에서 얻지 않았다. 스피커 대신 게스트 UART와 MICOM 요청 횟수를 기록했다.

## 디스크와 복구

D: 여유 공간을 8.47에서 10.82 GiB로 확보했다. 이전 VID1 시험 스테이징의 지도 조각 세 개가 순정 원본 및 최종 후보와 SHA-256까지 일치해 해당 복제본 2,527,564,100바이트를 정리했다. 보관된 복구 저널로 MBR과 BPB를 모두 확인했다. DiskA는 시작 LBA 1을 유지했고, 524,287 → 524,286 → 524,285섹터로 두 차례 각 512바이트 줄었다. 재포맷을 재실행하지 않고 이 결과를 감사할 수 있다. 일반 OEM APP 적용에서 파티션 길이가 유지된 기존 기록과 구분한다. [기존 WinCE 셸 경로와 일반 적용](GD13MY_TFAT16_SERVICE_FOLLOWUP.md)

```powershell
$py = "$env:LOCALAPPDATA/i30-phase2-venv/Scripts/python.exe"
& $py tools/audit_gd13my_fat16_recovery.py build/accel-recovery-trial/restored/merged.img `
  build/gd13my-tfat16-followup/shell-service/writes.bin --geometry-only `
  --next-recovery build/gd13my-tfat16-followup/repeat/writes.bin
```

## 통합 시험 실행

`tools/run_gd13my_virtual_phone.ps1 -Stress`의 기본 연속 부하는 10,800초다. `-SoakSeconds`로 짧은 회차를 분리하고 `-Cycles`로 재시작 횟수를 지정한다. `-Acceleration directdraw`는 색상 키가 수정된 공급자를 사용한다. 결과 JSON의 `soak_requested_seconds`와 `soak_elapsed_seconds`를 함께 확인한다.
