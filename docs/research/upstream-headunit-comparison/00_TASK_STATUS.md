# 00 · 작업 상태 — 오픈소스 Android Auto 헤드유닛 구현 비교 (2026-11-29)

## 범위와 제한

- 목적: GD13MY WinCE 수신기의 자체 구현과 공개 Android Auto 헤드유닛의 **실제 소스**를 함수·모듈 단위로 비교해 재사용 근거를 남긴다. 조사·문서화 전용이며 제품 코드는 수정하지 않는다.
- 기준: `feature/aare-auto-connect` HEAD `47d16aed15aeda9d0f1596b2952c0bc5bda9e721` (`e457356`의 후손임을 `git merge-base --is-ancestor`로 확인). 조사 브랜치 `research/upstream-headunit-comparison`, 독립 worktree `F:\i30-research-headunit`. 원본 작업 디렉터리 `F:\i30-gen2-android-auto`, 다른 worktree 및 브랜치는 변경하지 않는다.
- 대상 OS/CPU/TLS/decoder: Windows CE 6.0, ARM Cortex-A8 계열, BearSSL, h264bsd, 목표 800×480@30FPS.
- 금지: 제품 소스 수정, 펌웨어 빌드, 에뮬레이터 실행, 실폰 시험, 인증서·개인키 추출, 인증 우회, 원본 펌웨어 변경, 외부 저장소 전체 커밋, 다른 에이전트 작업 파일 변경.
- 라이선스/인증: 인증 검증을 끄는 구현은 재사용 후보에서 제외한다. 인증서·개인키 재사용 연구는 하지 않는다(기존 `04_OPEN_SOURCE_CROSS_VALIDATION.md` 참조).

## 시작 전 확인한 기존 연구

읽음: `docs/android-auto/ANDROID_AUTO_PORTING.md`, `docs/archive/PORTING_STATUS.md`, `docs/authentication/authentication-deep-research/04_OPEN_SOURCE_CROSS_VALIDATION.md`, `docs/research/genesis-premium-gen2/11_OPEN_SOURCE_IMPLEMENTATION_COMPARISON.md`, `docs/android-auto/aare/COMPATIBILITY_ANALYSIS.md`, `docs/android-auto/aare/TMAP_DISPLAY_IMPLEMENTATION.md`, `docs/testing/AARE_ONLY_FIRMWARE_BUILD_VERIFICATION_20261129.md`, `docs/PROJECT_STATUS.md`, `docs/NEXT_TASKS.md`, `docs/HANDOFF.md`, `docs/INDEX.md`.

일반 프로젝트 소개·인증서 연구·OS 비교는 반복하지 않고, 위 문서에 없는 **함수/모듈 단위 구현 차이**에 집중한다.

## 도구 가용성 (2026-11-29 확인)

- 사용 가능: `git`, Python 3.15, PowerShell, `webfetch`/`websearch`, LeanREA 스킬 지침(소스 텍스트 분석에는 코드 인벤토리 원칙만 적용).
- CLI 미설치: `gh`, `rg`, `serena`, `code-review-graph`, `rtk`, `ponytail`, `caveman`, `leanrea`. MCP 도구 목록에도 Serena/Code Review Graph는 없음 → **UNKNOWN/미사용**으로 기록하고, `git` + 선택적 파일 다운로드 + `Select-String`/`grep`으로 대체한다.
- 로컬 기존 종속성: `build/aare-upstream/`, `build/betterauto-upstream/`은 원본 작업 디렉터리에 존재하며 참조만 한다(이 브랜치에 커밋하지 않음).

## 조사 항목 및 진행 상황

| # | 항목 | 상태 | 산출물 |
|---|---|---|---|
| 0 | 범위 기록·worktree 분리 | DONE | 이 문서 |
| 1 | 소스 인벤토리(URL/커밋 SHA/라이선스/안정 릴리스) | DONE | `01_SOURCE_INVENTORY.md` (9개 저장소 + AARE v1.6.0 비교용) |
| 2 | USB 및 연결 안정성 | DONE | `02_USB_SESSION_COMPARISON.md` (14행, 인용 검증 완료) |
| 3 | AAP 프로토콜 | DONE | `03_AAP_PROTOCOL_COMPARISON.md` (15행, 인용 검증 완료) |
| 4 | TLS 세션 | DONE | `04_TLS_SESSION_COMPARISON.md` (18행, 인용 검증 완료) |
| 5 | 영상·화면 | DONE | `05_VIDEO_DISPLAY_COMPARISON.md` (19행, 인용 검증 완료) |
| 6 | 입력 | DONE (17행, 인용 검증 완료) | `06_INPUT_COMPARISON.md` |
| 7 | 오디오·차량 연동 | DONE (25행, 인용 검증 완료) | `07_AUDIO_VEHICLE_COMPARISON.md` |
| 8 | WinCE 이식성 매트릭스 | DONE | `08_WINCE_PORTABILITY_MATRIX.md` (정적 의존성 기준; CE 실행 검증 UNKNOWN) |
| 9 | 누락 기능·잠재 결함 | DONE (06·07 요약 통합, 상세는 06·07 참조) | `09_MISSING_FEATURES_AND_BUGS.md` — 누락 15 + 잠재 결함 10 |
| 10 | 재사용 후보 분류 A/B/C/D/UNKNOWN | DONE (06·07 통합 완료) | `10_REUSE_CANDIDATES.md` — A 0, B 9, C 22+, D 15+, UNKNOWN 6 |
| 11 | Codex 인계 | DONE | `11_CODEX_HANDOFF.md` — 프로젝트 9+1, 108행, 111파일, A 0/B 9, WinCE 장애 7 |
| 12 | 커밋·푸시 | DONE | 문서 커밋 `8efd9727cd1568fcde90286ed6101cdc58f45731`, 후속 SHA 기록 커밋 후 `origin/research/upstream-headunit-comparison`에 푸시 완료 |

## 조사 대상(1차)

f1xpl/OpenAuto, OpenCarDev/aasdk, average-web-dev/OpenHU, andreknieriem/open-headunit, f-io/LIVI, blakereuben/pi-auto-headunit, prototux/AARE, simoneluconi/BetterAuto. 관련성이 높은 추가 구현은 발견 시 `01`에 근거와 함께 추가한다.

## 증거 규칙

- 모든 외부 주장에 **저장소 URL + 커밋 SHA + 파일 경로 + 줄 번호 + 함수/클래스명**을 붙인다.
- GD13MY 쪽도 `src/...` 경로와 함수명을 붙인다. 확인 실패는 `UNKNOWN`으로 명시한다.
- "외부에 기능이 있다"를 "우수하다"로 바꾸지 않는다. 정적 소스 관측과 실행 검증을 분리한다.
- 컨텍스트 압축 후에는 이 문서를 가장 먼저 다시 읽고 완료된 항목은 반복하지 않는다.
