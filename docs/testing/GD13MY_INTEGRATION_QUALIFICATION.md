# GD13MY 통합 후보와 검증

**실기 설치 HOLD.** 외부 USB로 복원한 DiskA에서 부팅이 끊긴다. 물리 진입과 해당 기종의 공식 복구 방식이 확보된 뒤에 아래 체크리스트를 적용한다. [순정 복구 재검증](GD13MY_RECOVERY_RECHECK.md)

## P1 가상폰 연속 구동

64 MHz 가상 USB, 순정 메뉴, 지정 클라이언트와 상호 TLS, GDI에서 `--stream-frames 12 --gearhead-startup request --gearhead-av both --audio-route aa-usb --camera --restore-map`를 사용했다. 새 `--cycles 6 --soak-seconds 3600 --seconds 4350 --field-log`는 첫 투사 이후 호스트 시간으로 6구간을 편성한다. WinCE를 재부팅하지 않고 USB 장치를 재연결하며 매번 TLS, 영상 ACK, 터치 응답, 오디오 시작·정지·재시작 및 마이크 열기·닫기, 후진 선점·복귀와 분리 후 표시 반환을 검증한다. 마지막에 순정 메뉴 복귀를 확인한다. 가상 카메라는 순정 표시 우선권과 터치 억제를 시험한다. 실제 영상 센서나 전화 통화 경로는 사용하지 않는다.

단기 대조에서는 영상 ACK 14개와 12개, 두 번의 후진 선점·복귀 및 터치 억제, 두 번의 USB 분리, 마지막 순정 메뉴 복귀를 통과했다. 가상폰은 두 세션에서 USB PCM 및 마이크 제어를 확인했다. WinCE가 기록한 로그는 1,758바이트였다. 세션 중 호스트 RSS와 열린 핸들을 1분 간격으로 기록할 수 있고, 게스트 진단으로 시스템 전체 RAM과 종료 이벤트를 확인한다. WinCE 프로세스별 핸들 수와 DMA 소유권은 실기에서 별도로 검사한다.

증거는 `build/phase-p4-integrated-smoke/`의 `virtual-phone.json`, `virtual-phone.progress.jsonl`, `field-diagnostics.log`에 있다. 자세한 직렬 추적을 켠 기존 오디오 후보에서는 표시 패킷 90개까지 기록한 뒤 호스트 CPU와 직렬 로그가 함께 멈췄다. 마지막 직렬 메시지는 TLS USB OUT 제출이었다. 첫 재연결 전 중단했으며 이 위치에서 게스트 교착의 원인까지 판단할 수 없다. `build/phase-p1-soak-1h/stall-summary.json`에 남겼다. 자세한 직렬 추적을 끄고 DiskA3 집계를 켠 1시간 시험의 로컬 경로는 `build/phase-p4-qualified-soak/`이다.

가상폰은 첫 세션의 TLS 증거를 검증 종료까지 보관한다. 호스트 x264 컨텍스트도 같은 객체에 남아 재연결 때 핸들이 14개 늘었다. 격리 시험에서 두 인코더가 같은 폭으로 각각 14개 핸들·스레드를 사용하고 각 컨텍스트 해제 직후 해당 수치가 돌아왔다. 시험 도구는 ACK를 모두 받은 세션에서 인코더를 즉시 해제하도록 바꿨다. 이미 실행 중인 1시간 시험에서 관측한 호스트 증가폭에는 이 대역의 자원 보유가 포함된다.

## P2 검토 및 변경

- USB 수신·분리와 CE 오디오 리스를 검토했다. WaveOut이 호출 시점에 드라이버 소유 슬롯으로 복사하는 것을 확인했다. 온전한 PCM 블록은 기존 중간 버퍼 복사를 한 번 줄이고, 분할 블록에는 기존 스테이징을 사용한다. ARM 회귀에서 온전한 블록과 분할 결합의 첫·마지막 바이트, 선점 중 ACK, 반환과 재획득을 검증했다.
- GDI·DirectDraw 전달은 영상 버퍼를 소비하는 호출과 마감 순서를 검토했다. 동기화나 렌더러 스케줄을 임의로 변경하지 않았다. 순정 VID1은 디코딩 호출 실패 뒤 DMA 가능성이 있는 버퍼를 격리한다. NEON과 DirectDraw는 기존 실험 후보의 기능을 사용하며, 장치별 속도나 출력 향상 주장은 실기 계측에 둔다.

## P3 실기 진단

`\DiskA3\i30-aa-diagnostics.opt` 빈 파일이 있는 상태에서 AA를 새로 연결하면 `\DiskA3\i30-aa-diagnostics.log`에 기록한다. 파일이 없으면 설정을 읽은 뒤 진단 출력을 열지 않는다. 지우고 재연결하면 진단이 중지된다. 로그는 128 KiB 전에 현재 파일을 새로 시작한다. 쓰기 실패 또는 짧은 쓰기에는 그 세션의 로그 핸들을 닫는다. 키·인증서·피어 데이터·PCM 내용은 로그 입력에 포함하지 않는다.

| 이벤트 | 수치 해석 |
| --- | --- |
| `perf_ms_frames` | 직전 간격의 ms와 실제 표시된 프레임 수. FPS는 프레임 수 × 1000 ÷ 간격 ms |
| `decode_calls_ms` | 디코더 호출 횟수와 누적 시간. 디코딩과 별도로 일어나는 GDI·DirectDraw 그리기 시간은 제외한다. 순정 VID1의 측정값에는 동기 IOCTL 대기가 포함된다. |
| `system_busy_ms_ram_free` | 시스템 전체 사용 ms와 가용 물리 RAM 바이트. CPU 비율은 같은 구간의 시간으로 나눈다. OAL이 idle counter를 제공하지 않으면 시간 필드는 4294967295다. [WinCE idle counter](https://learn.microsoft.com/en-us/previous-versions/windows/embedded/ms904322(v=msdn.10)) |
| `ram_total_va_free` | 시스템 물리 RAM 총량과 프로세스 가용 가상 주소 공간. [WinCE MEMORYSTATUS](https://learn.microsoft.com/en-us/previous-versions/ms931202(v=msdn.10)) |
| `route_stock_bt`, `route_aa_usb` | 세션의 오디오 경로와 PCM·마이크 광고 상태. 정확한 실제 재생 장치와 A2DP·HFP 프로필의 활성 상태는 스마트폰과 차에서 확인한다. |
| `aa_audio_focus`, `aa_microphone`, `waveout_*`, `wavein_*` | 포커스 요청·응답, 마이크 요청·허용, Wave 종료 또는 오류 코드 |
| `dsp_fallback`, `dsp_decode_status` | 원인 번호와 격리 여부, 드라이버 반환과 DSP 상태. 원인 1~8은 각각 입력 미지원, 이력 제한/할당, 입력 한도, 랜덤 액세스 없음, 초기화 실패, 디코딩 실패, 상태 할당 실패, 종료 격리다. |
| `video_focus`, `projection_exit`, `projection_cleanup` | 디스플레이 반납·복귀, 수신 종료 원인과 자원 정리 경계. 순정 메뉴 화면은 가상 시험 또는 실기에서 별도로 확인한다. |

ARM 시험은 마커가 없거나 디렉터리일 때 비활성, 용량 경계에서 재시작, 짧은 쓰기 뒤 다시 기록하지 않는 경우를 검증했다. 단기 WinCE 시험에서는 DiskA3 기록에서 화면·오디오 전환과 두 세션의 정리 이벤트를 읽었다.

## P4 매체 및 실기 체크리스트

통합 후보는 로컬 `build/gd13my-final-integrated/`에 있다. APP 125개는 이전 BT 후보 대비 `i30usb.dll`만 바뀌었다. 기본 출력은 GDI, 디코더는 h264bsd, 오디오 기본값은 순정 BT 우선이다. DirectDraw는 비활성 이름으로 보관하며 기존 DSP·NEON 후보를 별도로 보존했다. 시험 중인 가속 옵션은 현장 기본값에 넣지 않았다.

`USB/`와 마운트 가능한 PC 이미지 `candidate.img`는 각각 경로·SHA-256 44개를 검증했다. APP MD5, 배포 CRC, 모델 INI 검사와 APP 단독 선택은 순정 ARM 검사로 대조했다. 파일 목록은 `usb-files.json`이다. 공식 복원 USB 44개는 원본과 일치했고 그 안의 APP는 공식 119개다. GDI·NEON·DSP 기준 후보와 기존 USB 해시도 재확인했다. 전체 회귀 178건 중 175건이 통과했고 3건을 건너뛰었다.

1. 순정 UI가 뜨지 않은 상태에서 독립 복구 진입, 공식 119개 복원, 정상 콜드 부팅, 순정 지도·오디오·설정 복귀를 입증한다. 파티션 형식·경계·보호 및 RAM 밖 실제 쓰기를 확인한다.
2. 해당 폰의 기존 신뢰 등록과 상호 TLS, 재연결, 장시간 스트리밍을 확인한다. 연결 중단이나 신뢰 실패 시 순정 기능으로 돌아오는지 확인한다.
3. 순정 A2DP 음악·AVRCP·HFP 통화와 AA 터치, 음량 도메인, 전화 종료 뒤 출력 복귀를 확인한다. 안내와 음성인식, BT 해제 후 USB 모드 선택·재연결도 같은 조건에서 계측한다.
4. 후진 때 카메라 영상·경고·터치 억제를 먼저 확인하고 복귀 시간을 기록한다. GDI·DirectDraw·DSP 비교는 같은 클록·입력에서 진행해 실제 프레임, 캐시·DMA·DPB, 출력 지연을 계측한다.
5. 독립 복구 미확보, 해시 불일치, 예상 밖 포맷·보호 변경, 후진 화면·순정 통화 우선권 상실 중 하나라도 있으면 설치나 투사 검증을 진행하지 않는다.
