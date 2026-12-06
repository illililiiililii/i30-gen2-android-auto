# GD13MY 순정 BT·가속 통합 검증

**실기 설치 HOLD.** 외부 복구로 재생성된 DiskA는 다음 WinCE 부팅에서 열리지 않는다. 공식 APP 119개와 정상 파티션 배치를 사용한 PC 대조 사본에서 순정 메뉴 복귀를 확인했다. 순정 외부 복구는 로더 누락, 손상, 루트 `/install.a`가 남은 중단 상태에서 반복했다. 부팅 불능이 재현됐고 실제 기기에 설치하지 않았다. [복구 시험과 보호 범위](GD13MY_RECOVERY_RECHECK.md)

같은 후보의 후속 OEM 실행과 USB 구성, TFAT ARM·MMC 대조 및 로그 집계는 최신 점검에서 이어간다. [설치와 복구 최종 점검](GD13MY_OEM_RELEASE_CHECK.md)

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
- OEM 배포 목록, CRC·MD5, USB FAT 이미지 경로·해시 및 순정 ARM APP 디스패치를 대조했다. 최종 매체의 `.ver`에 나열된 43개 파일은 PC에서 읽어 계산한 CRC를 순정 ARM 비교 분기에 전달해 모두 통과했고, 목록 자체를 포함한 USB 44개는 별도로 SHA-256을 대조했다. 증거는 `build/gd13my-neon-bt-integrated/arm-full-inventory.json`이다.
- 기존 통합 후보를 실행한 순정 설치기는 `COMMON/MAP.spd.002`의 약 320 MB 위치에서 40분 제한에 도달했다. 이후 네이티브 재시험은 호스트 자원 문제로 완료 보고서를 남기지 못했다. 최신 후보의 순정 UI 재시작 준비 및 재부팅 적용은 미확인이다.
- 64 MHz USB의 실제 WinCE 가상 시험에서 새 후보로 상호 TLS, 순정 BT 우선 채널 1–3, 영상 ACK 14개, 다섯 가지 터치 검사와 후진 선점·복귀, 순정 메뉴 복귀를 통과했다. NEON 마커를 넣었으나 이 WinCE는 기능을 광고하지 않아 스칼라로 동작했다. 진단 로그에서 USB 액세서리 시작·인증·종료와 최종 표본의 표시 드롭 한 개를 읽었다. `build/gd13my-neon-bt-smoke/`에 원시 자료가 있다.
- 전체 회귀 179건 중 176건이 통과했고 3건을 건너뛰었다. 실험 VID1의 연결된 최신 바이너리를 ARM 대역에서 13개 시나리오로 검증했다. 정상 처리, 초기화·할당 실패, 디코드 실패, 실패 시 버퍼 격리·소프트웨어 폴백을 확인했다.
- 실기 체크리스트는 독립 USB 복구 진입과 콜드 부팅이 선행 조건이다. 이후 같은 실폰·클록에서 GDI·NEON·DirectDraw, 후진 우선권과 터치 억제, 순정 A2DP/HFP·음량 복귀, AA USB 오디오, 재연결·장시간 자원 사용을 계측한다. DSP 버퍼 반환·캐시·DPB는 별도 실험 항목이다. [통합 체크리스트](GD13MY_INTEGRATION_QUALIFICATION.md#p4-매체-및-실기-체크리스트)

## 장시간 시험

첫 64 MHz 장시간 시험은 53분 4초에 마지막 표본을 남겼다. 이어진 시험은 첫 세션에서 영상 ACK 198개 및 표시 반환을 기록했다. 두 차례 모두 동시 시험 때 Windows 자원 고갈 이벤트 2004와 작업 호스트 연결 중단이 발생했다. 완료 보고서가 없는 시험은 합격으로 집계하지 않았다. [이전 입력 재현과 자원 분석](GD13MY_INTEGRATION_QUALIFICATION.md#p1-가상폰-연속-구동)

최종 통합 바이너리의 64 MHz 가상 USB·AA USB 오디오 시험은 가상 WinCE 한 개에서 호스트 기준 **60분 7.751초** 동안 실행됐다. 여섯 세션에서 영상 ACK **1,856개**, USB 재연결 다섯 번, 분리 후 표시 반환 여섯 번, 후진 선점·복귀 및 터치 억제 여섯 번을 확인했다. 각 세션의 PCM 시작·정지·재시작과 마이크 열기·닫기, 마지막 순정 메뉴 복귀를 통과했다. 실제 마이크 PCM과 물리 BT 통화는 실기 대상이다. 게스트의 스트림 시간 합계는 2,662.6초였고, 로그의 디코딩 후 표시 실패 집계는 0이었다.

호스트 표본 240개에서 전체 CPU 사용률 중앙값은 12.8%, 최대 17.6%였다. 여유 RAM 최저는 7,688 MiB였고, 시험 프로세스의 private bytes는 554–592 MiB에서 최종 표본 574 MiB, 핸들은 265–277개에서 최종 표본 273개였다. 프로세스는 정상 종료했고 감시 도구도 대상 종료를 확인했다. 게스트 내부 핸들 수와 실기 자원 누수는 물리 시험 범위다. 근거는 `build/gd13my-neon-bt-isolated-soak-64/`의 `qualification-summary.json`, `virtual-phone.json`, `host-watch.jsonl`, `field-diagnostics.log`에 있다.

### 호스트 자원 및 재개

- 가상폰은 GUI 창 없이 실행한다. 헤드리스 드라이버에서 소비자 없는 화면·상태 큐를 없앴고 LCD 샘플링을 최대 약 6.7회/초로 제한했다. 순정 메뉴와 후진 판정에는 필요한 픽셀만 샘플링한다. CLI 출력, 직렬 출력, 진행 상태와 자원 표본은 각 시험의 `build/` 경로에 보관한다.
- `tools/monitor_gd13my_host.py <시험 Python PID> <같은 시험 출력 폴더>`는 15초마다 CPU, 물리 RAM, Windows 커밋 비율, 디스크 여유·전송량 및 대상 프로세스의 RAM·핸들을 기록한다. 기본 우선순위는 정상 이하이며 CPU 90%, 커밋 90%, 가용 RAM 1,536 MiB, 드라이브 여유 2 GiB 또는 표본 간격이 22초를 넘는 호스트 지연에 더 낮은 우선순위를 적용한다.
- 가용 RAM 768 MiB 미만, 커밋 97% 이상 또는 드라이브 여유 896 MiB 미만 상태가 4번 연속이거나 제한 시간이 지나면 일치하는 시험 프로세스만 종료한다. ChatGPT·Codex 및 다른 앱의 프로세스를 제어하지 않는다. 모니터의 기본 제한은 시험 제한에 120초를 더한 값이다.
- 재개 시 `virtual-phone.progress.jsonl`, `host-watch.jsonl`의 마지막 표본과 `virtual-phone.json`의 종료 코드를 확인한다. 장시간 시험 중에는 순정 OEM 설치기 재시험, 큰 아카이브 재작성 및 추가 에뮬레이터를 대기시킨다.
