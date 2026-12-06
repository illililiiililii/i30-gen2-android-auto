# GD13MY 순정 BT·가속 통합 검증

**실기 설치 HOLD.** 외부 복구로 재생성된 DiskA는 다음 WinCE 부팅에서 열리지 않는다. 공식 APP 119개와 정상 파티션 배치를 사용한 PC 대조 사본에서 순정 메뉴 복귀를 확인했다. 순정 외부 복구는 로더 누락, 손상, 루트 `/install.a`가 남은 중단 상태에서 반복했다. 부팅 불능이 재현됐고 실제 기기에 설치하지 않았다. [복구 시험과 보호 범위](GD13MY_RECOVERY_RECHECK.md)

## 가속과 오디오

`build/gd13my-neon-bt-integrated/`에 별도 통합 후보를 둔다. 기본은 GDI, h264bsd, 순정 BT 우선이다. AA USB 오디오 설정은 기존대로 다음 연결에 반영한다.

- CE 빌드 `--neon-bgra-opt-in`은 `\DiskA3\i30-aa-neon-bgra.opt` 파일과 WinCE의 ARM NEON 기능 응답을 모두 요구한다. 어느 조건이 충족되지 않으면 GDI 스칼라 변환을 사용한다. 앱 설치 뒤에도 마커가 없으면 스칼라가 기본이다.
- GDI 800×480 BGRA 커널의 최종 ARM 바이너리를 검증했다. 네 가지 크기의 출력이 스칼라와 바이트 단위로 동일했다. 800×480 변환의 명령 수는 17,282,901개에서 3,222,268개로 줄었다. 이 수치는 변환 커널에 한정되며 실기 FPS·CPU·메모리 대역폭과 구분한다. 증거는 `build/gd13my-unified-linked-bgra.json`이다.
- DirectDraw 공급자는 비활성 파일명으로 둔다. 선택형 공급자에서는 WinCE가 NEON을 광고할 때만 기존 NEON UYVY 패킹을 쓴다. 순정 카메라의 선점·복귀 경로와 소프트웨어 GDI 폴백을 유지한다. 순정 VID1 DSP 실패·버퍼 격리와 h264bsd 폴백은 실험 빌드에서 검증한다. 실험 DSP는 이 APP에 포함하지 않았다. [가속 기준과 실기 항목](GD13MY_VID1_EXPERIMENT.md)
- USB PCM에서 온전한 블록의 중간 복사를 한 번 줄였다. 분할 PCM과 WaveOut 반환은 기존 버퍼 계약을 쓴다. 블루투스 음악·통화 및 실제 출력 장치, 네비게이션 안내와 마이크, BT 연결 해제 뒤 출력 전환은 실제 폰에서 확인한다. [순정 BT 경로](GD13MY_STOCK_BT_AUDIO.md)

## 진단 모드

`\DiskA3\i30-aa-diagnostics.opt` 파일을 두고 AA를 재연결하면 `\DiskA3\i30-aa-diagnostics.log`가 기록된다. 파일을 제거하고 재연결하면 비활성이다. 로그 한도는 128 KiB다. 한도를 넘기기 전 같은 파일을 새로 시작하며 쓰기 실패 시 해당 세션의 파일을 닫는다.

| 기록 | 해석 |
| --- | --- |
| `perf_ms_frames`, `decode_calls_ms` | 각 표본의 경과 ms·실제 표시 프레임 수 및 디코더 호출 횟수·처리 ms. FPS는 프레임 수 × 1000 ÷ 경과 ms다. |
| `display_dropped_suppressed` | 디코딩된 출력의 표시 실패 수와 정상 선점·화면 부재로 표시를 건너뛴 수. 디코딩 전 유실된 휴대폰 프레임과 DSP 폴백 이력 재생은 포함하지 않는다. |
| `system_busy_ms_ram_free`, `ram_total_va_free` | WinCE 전체 CPU 사용 시간(ms), 가용 물리 RAM, 전체 물리 RAM 및 가용 프로세스 가상 주소 공간. idle 값을 제공하지 않는 OAL에서는 CPU 시간 필드가 4294967295다. |
| `usb_accessory_open`, `usb_auth_end`, `usb_accessory_end` | 액세서리 세션 시작, 인증 결과, 파이프 닫기까지의 결과. |
| `usb_transfer_status`, `usb_deadline`, `usb_gate_cancelled`, `usb_projection_interrupted` | CE USB 상태 코드, 기한 만료, 리스너 취소, 투사 출력 오류에 따른 수신 중단. 하드웨어 분리 여부는 순정 USB 상태와 함께 판정한다. |
| `route_stock_bt`, `route_aa_usb`, `aa_audio_focus` | 선택된 오디오 정책, PCM·마이크 광고, 포커스 요청과 승인. 실제 A2DP/HFP 연결 상태는 별도 계측한다. |
| `neon_bgra`, `dsp_fallback` | NEON 상태 0은 꺼짐, 1은 사용, 2는 요청했으나 WinCE가 기능을 확인하지 못함. 실험 DSP에서는 폴백 원인, DMA 가능 버퍼 격리 여부와 드라이버 상태도 기록한다. |

## 통합 회귀 및 실기 판정

- 통합 APP 125개에서 이전 BT 후보 대비 `i30usb.dll`과 `i30nav.dll`만 바뀌었다. OEM USB 44개와 공식 순정 USB 44개를 각각 감사했다. 순정 USB는 원본과 일치한다. 기존 GDI·NEON·DSP 후보와 공식 순정 복원 파일을 별도로 보관했고, 승인된 인증 자료가 포함된 후보는 PC 로컬에 둔다.
- OEM 배포 목록, CRC·MD5, USB FAT 이미지 경로·해시 및 순정 ARM APP 디스패치를 대조했다. 기존 통합 후보의 순정 설치기 시험은 40분에 `COMMON/MAP.spd.002`의 약 320 MB 위치에서 시간 제한을 맞았다. 이 상태를 매체 검증 완료로 집계하지 않는다. 새 후보의 네이티브 시험 결과 경로는 `build/gd13my-neon-bt-integrated/oem-execution.json`이다.
- 64 MHz USB의 실제 WinCE 가상 시험에서 새 후보로 상호 TLS, 순정 BT 우선 채널 1–3, 영상 ACK 14개, 다섯 가지 터치 검사와 후진 선점·복귀, 순정 메뉴 복귀를 통과했다. NEON 마커를 넣었으나 이 WinCE는 기능을 광고하지 않아 스칼라로 동작했다. 진단 로그에서 USB 액세서리 시작·인증·종료와 최종 표본의 표시 드롭 한 개를 읽었다. `build/gd13my-neon-bt-smoke/`에 원시 자료가 있다.
- 전체 회귀 179건 중 176건이 통과했고 3건을 건너뛰었다. 실험 VID1의 연결된 최신 바이너리를 ARM 대역에서 13개 시나리오로 검증했다. 정상 처리, 초기화·할당 실패, 디코드 실패, 실패 시 버퍼 격리·소프트웨어 폴백을 확인했다.
- 실기 체크리스트는 독립 USB 복구 진입과 콜드 부팅이 선행 조건이다. 이후 같은 실폰·클록에서 GDI·NEON·DirectDraw, 후진 우선권과 터치 억제, 순정 A2DP/HFP·음량 복귀, AA USB 오디오, 재연결·장시간 자원 사용을 계측한다. DSP 버퍼 반환·캐시·DPB는 별도 실험 항목이다. [통합 체크리스트](GD13MY_INTEGRATION_QUALIFICATION.md#p4-매체-및-실기-체크리스트)

## 장시간 시험

이전 64 MHz 호스트 시험에서 53분 4초, 여섯 번째 세션까지 데이터가 기록됐다. 동시 시험 중 Windows 메모리 할당 오류와 작업 호스트 연결 중단이 발생했다. 완료 보고서가 없어 1시간 합격으로 집계하지 않았다. 새 한 시간 시험은 단기 검증 이외의 동시 시험을 제한하며 `build/gd13my-serial-soak-64/`에서 진행한다. 가상폰 측 x264 핸들은 세션의 마지막 ACK 후 즉시 반환하도록 수정했다. 호스트 RSS와 Windows private bytes는 게스트 RAM·핸들과 구분한다. [이전 시험과 입력 재현](GD13MY_INTEGRATION_QUALIFICATION.md#p1-가상폰-연속-구동)
