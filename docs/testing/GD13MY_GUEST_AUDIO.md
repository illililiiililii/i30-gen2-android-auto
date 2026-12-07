# WinCE 게스트 오디오를 Windows에서 재생

2026-12-07. 순정 .061 ROM과 기존 로컬 APP으로 확인했다. 변경 대상은 PC 뷰어와 가상 OMAP 주변장치다. 실차 설치는 HOLD다.

## 오디오 경로

WinCE WaveOut의 `WODM_OPEN`과 `WODM_WRITE`는 `saf7730wav.dll`의 `IOCTL_WAV_MESSAGE`를 통과한다. .061 순정 DLL의 실행 가능 섹션에서 명령 바이트를 확인하고, 게스트 MMU가 그 ROM 주소로 매핑하며 드라이버의 `MMRESULT`가 성공일 때만 처리한다. 실제 `WAVEHDR`의 PCM을 읽는다. 웨이브 입력이나 저장된 음원은 사용하지 않는다. [Microsoft WODM_WRITE](https://learn.microsoft.com/en-us/previous-versions/windows/embedded/ms923327%28v%3Dmsdn.10%29)

순정 드라이버가 시작한 전송에서 32비트 요소 4,160개와 McBSP1 DXR `0x48074008`을 확인했다. 오디오가 처음 몇 개 `WODM_WRITE`에서 멈출 수 있어, 이 전송 형식에만 적용하는 DMA4 하프 프레임, 프레임 종료 인터럽트 및 링크 진행을 추가했다. 확인된 .061의 44.1 kHz 스테레오 전송률을 기준으로 타이밍을 계산한다. 호스트로 보내는 데이터는 WaveOut에서 승인된 PCM이다. 외부 SAF7730 칩의 물리 믹서, MICOM이 직접 내는 효과음 및 순정 BT 하드웨어는 해당 경로 밖에 있다. [OMAP35x TRM](https://www.ti.com/lit/ug/spruf98y/spruf98y.pdf)

호스트 믹서는 PCM 8비트 또는 16비트, 8–96 kHz, 모노·스테레오를 48 kHz 스테레오 16비트로 맞춘다. WinMM이 Windows의 기본 재생 장치에 20 ms 단위로 제출한다. 스트림당 큐는 최대 2초이며 진단에서 드롭과 부분 블록을 집계한다. 뷰어 하단에서 `PC 스피커 음량`과 `음소거`를 조절할 수 있다. 음소거 중에도 PCM은 소비된다. `--no-guest-audio`로 이 에뮬레이터 기능을 끌 수 있다.

## 검증과 재개

- 순정 WaveOut의 44.1 kHz 2채널 16비트 스트림과 Windows의 Realtek 기본 재생 장치를 확인했다. 순정 안전 안내 확인 버튼은 게스트 UART에 `Faile BEEP`을 남겼다. 해당 효과음과 순정 안내 음성은 미확인이다.
- 실폰에서 기존 엄격 TLS 정책으로 AA 화면과 TMAP을 표시했다. 초기 비교에서는 음악 채널이 열리고 첫 PCM이 제출됐다. 게스트 버퍼 5개, Windows 블록 6개에서 멈췄으며 이 구간의 호스트 믹서 출력은 무음이었다.
- DMA를 적용한 뷰어로 다시 시작하자 전화가 이전 `18d1:2d01` 상태에 남았다. 가상 USB를 재연결해도 AAP 버전 요청에 응답이 없었고 Windows 포트 재열거는 `0x1f`를 반환했다. 케이블을 같은 포트에 다시 연결한 뒤 음악과 TMAP 안내를 별도로 재생하고, 스피커 출력과 큐·드롭을 확인한다.
- `PYTHONPATH=src;tools;tests` 환경에서 `python -m unittest discover -s tests`로 202건을 실행했다. 199건 통과, 3건 건너뜀. DMA 순서와 중지, 44.1→48 kHz 변환, 16 kHz 모노 8비트 혼합, 음소거 및 큐 상한을 포함한다.

로컬 근거는 `build/gd13my-guest-audio/`의 `wave-bench-traced`, `live-phone`, `live-dma`, `regression.log`에 있다. 뷰어는 실행별 `.guest-audio.json`에 형식, 바이트 수, 출력 블록, DMA 진행, 드롭을 저장한다. PCM과 개인 데이터는 기록하지 않는다. 실폰 시험에는 기존 로컬 USB 오디오 설정과 승인된 신뢰 자료를 사용한다. [실폰 구성](GD13MY_PHYSICAL_GAL_AUDIO_DISCOVERY.md)
