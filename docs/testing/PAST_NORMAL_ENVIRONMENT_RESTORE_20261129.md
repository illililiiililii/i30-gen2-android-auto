# 2026-11-29 과거 정상 환경 복원 · 실행 의존성 점검

이 문서는 `regression/past-normal-f004f6f` worktree의 **실행 환경**만 다룬다. firmware, 인증서, Google Android Auto 설정, partition, MICOM, 현재 브랜치의 코드는 변경하지 않았다. 환경 구성 실패를 firmware 회귀나 USB 연결 실패로 해석하지 않는다.

## 1. 관측된 실패

사용자가 과거 정상 환경 Viewer에서 다음 오류와 자동 종료를 확인했다.

```text
[Errno 2] No such file or directory:
F:\i30-regression\past-normal-f004f6f\tools\vendor\wince-decompr\wincedecompr.py
```

이 경로는 Git 추적 대상이 아닌 `tools/vendor/` 아래의 고정 ROM decoder이며, `tools/phase1_rom.decoder()`가 부팅 추적용 ROM 모듈 정보를 읽을 때 사용한다. 누락 자체는 호스트 실행 의존성 문제이며 AAP/TLS 증상이 아니다.

## 2. Git 및 외부 의존성 비교

| 항목 | 기존 프로젝트 `f838325` | 복원 worktree `f004f6f` | 판정 |
|---|---|---|---|
| Branch/HEAD | `feature/aare-auto-connect` / `f838325ff4fc5b41abe5829ec2127a7d84e6ccbb` | `regression/past-normal-f004f6f` / `f004f6f3f2949f55956ce16d3c8b2bba1fb5fed7` | VERIFIED |
| `.gitmodules` / submodule | 없음 / 없음 | 없음 / 없음 | VERIFIED |
| 추적 파일 상태 | clean | 진단용 `usb_pc.py`, `gd13my_usb_pc.py`, `test_gd13my_projection.py` 3개만 수정 | VERIFIED; 호스트 진단 복사본 |
| `tools/vendor/` | `wince-decompr` 외 node/ghidra 아카이브 포함 | 에뮬레이터에 필요한 `wince-decompr`만 복원 | VERIFIED; 불필요한 아카이브는 실행 경로에 없음 |
| `wincedecompr.py` | SHA-256 `42693ba5e756f664d2405bdaa2f6f9bc5671b5956439aeed581c8e7e89f2e72d` | 동일 | VERIFIED; 문서의 고정 해시와 일치 |
| `LICENSE` | SHA-256 `DB027561C4C1AF9FEEFFCF248A606B488E4FF66C9768387F418031F89F1C86E4` | 동일 | VERIFIED |
| ROM kernel | `0002dfc7_kernel`, SHA-256 `272B17F4...` | 동일 | VERIFIED |
| Software GL APP | `00d12869_GDdNavi.exe`, SHA-256 `9BD1CC48...` | 동일 | VERIFIED |
| App volume image | `gd13my-aa-autostart.img`, SHA-256 `982D07FF...` | 동일 | VERIFIED |
| `image.json` | SHA-256 `D638A7E9...` | 동일 | VERIFIED |
| Media disk | `E:\i30-gd13my-images\gd13my-media-v2.img`, 4,094,689,280 B | 동일 경로/크기 | VERIFIED |
| State DB | v8 baseline `E85A1FFD...` | Test A 사본도 `E85A1FFD...` | VERIFIED |
| Python | `%LOCALAPPDATA%\i30-phase2-venv\Scripts\python.exe`, 3.15.0b3 | 동일 | VERIFIED |
| `PYTHONPATH`/`I30_*` | 별도 설정 없음 | 별도 설정 없음 | VERIFIED |

기존 프로젝트의 `firmware/extracted/GD13MY/`에는 129개 추출 파일이 있으나, worktree의 viewer 실행 경로가 직접 읽는 파일은 ROM kernel과 `GDdNavi.exe` 두 개다. 나머지 127개는 이 실험의 viewer 호출에 인자로 전달되지 않는다.

## 3. 복원 원칙

- 현재 브랜치의 emulator 코드를 과거 커밋 위에 덮어쓰지 않았다.
- Git 추적 파일의 과거 버전은 그대로 유지하고, Git 미추적 의존성만 기존 프로젝트에서 복사했다.
- 호스트 진단 코드 3개는 현재 브랜치에서 가져와 별도 표시했으며 firmware 이미지나 인증 자료는 바꾸지 않았다.
- 오류가 난 Viewer 프로세스는 모두 종료했고, 같은 실패 조건에서 창을 반복 띄우지 않았다.
- 실패 로그는 `build/regression-cross/A/live/invalid-first-launch/`와 `invalid-second-launch/`에 보존했다.

## 4. CLI 사전 점검 결과

사용 스크립트는 `C:\Users\Admin\AppData\Local\Temp\opencode\preflight_regression_env.py`이며 결과는 `preflight-main.json`, `preflight-worktree.json`에 저장했다.

- 두 workspace 모두 `ok=true`.
- 필수 파일 9개 존재 및 해시 확인.
- `view_gd13my`, `emulate_gd13my`, `phase1_rom`, `gd13my_trace`, `gd13my_usb_pc`, `i30_receiver.usb_pc` 등 viewer 관련 모듈 import 전부 성공.
- `phase1_rom.decoder()`가 `CEDecompressROM`을 반환.
- `texture2ddecoder`의 ETC1/PVRTC 함수 존재 확인.
- `python tools/view_gd13my.py --help`, `python tools/emulate_gd13my.py --help` 모두 CLI 파싱 성공.

추가로 실제 kernel로 ROM 전개를 실행했다.

```powershell
$py = 'C:\Users\Admin\AppData\Local\i30-phase2-venv\Scripts\python.exe'
# phase1_rom.collect(kernel.read_bytes(), temp_output)
```

결과: `PHASE1_OK 21 6`, 종료 코드 0. `boot.hv`, `default.hv`, `user.hv`, `dsp_bridge.dll`, `videodev.dll`, `AComH_New.exe`가 임시 출력 디렉터리에 생성됐다.

Bounded headless boot도 실행했다.

```powershell
python tools\emulate_gd13my.py --image <kernel> --disk <media> --disk-start-lba 131070 --mmc-slot 1 --layout gd13my --periphery boot --guest-exceptions --virtual-timer --timer-irq --boot-trace --seconds 10 --frame <png>
```

결과: 종료 코드 0, `error: null`, `fault: null`, 예외 0. CE kernel entry, OEM table, TTBR0/MMU 설정, 1 MiB high-RAM zeroing, UART 커널 메시지까지 확인했다. `stop=instruction_limit`이므로 이 실행만으로 내비 UI 도달을 주장하지 않는다.

## 5. GUI 확인 상태

GUI 검증은 위 CLI 점검 이후 한 번만 시작한다. 순정 내비 UI 도달 여부는 화면 OCR/serial 로그로 확인한 뒤 이 문서에 기록한다. 그 전에는 실폰 USB/AAP 시험을 진행하지 않는다.

## 6. 분류

- **VERIFIED** — 누락 원인, vendor 해시, 필수 파일 해시, Python 환경, CLI import/ROM 전개/headless boot.
- **INFERRED** — 누락 decoder가 사용자 화면의 자동 종료를 만들었을 가능성은 높지만, GUI traceback은 아직 확보 전이다.
- **UNKNOWN** — 순정 내비 UI 도달, PhonePort/AAP 동작, 실폰 결과. GUI 확인 후 갱신한다.
