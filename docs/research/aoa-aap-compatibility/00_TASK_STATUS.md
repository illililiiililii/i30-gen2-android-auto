# 00 · 작업 상태 — GD13MY AOA/AAP 프로토콜 호환성 정적 조사

작성 시점: 2026-11-30. 이 문서는 조사 범위·기준·증거 규칙·진행 상태를 기록한다. 제품 코드는 수정하지 않는다.

## 1. 범위와 제한

- 목적: 현재 AARE 기반 `i30usb.dll`의 AOA/AAP 구현을 공개 Android Auto 헤드유닛 및 Android 공식 AOA 문서와 비교하고, AARE 전용 변경과 일반 AAP 구현을 구분한다.
- 기준 브랜치: `feature/aare-auto-connect`, HEAD `47d16aed15aeda9d0f1596b2952c0bc5bda9e721`.
- 연구 브랜치: `research/aoa-aap-compatibility`. 독립 worktree: `F:\i30-aoa-aap-research`.
- TLS 실험 기준: `experiment/tls-credential-separation` 최종 `14fbc28d44f99f7f9adb86f2fe9ed58e585b860b`. 이 작업에서는 해당 worktree를 변경하지 않는다.
- 금지: 제품 코드 수정, 펌웨어·파티션·MICOM 변경, 환경설정 변경 상태로 남기기, 인증서·개인키 추출, 인증 우회, 다른 worktree 변경.
- 시험: 원칙적으로 정적 코드 분석만 사용한다. 정적 판정이 불가능한 AOA/AAP 반응이 남으면 별도 준비된 실폰 경로를 사용할 수 있으나, 이 작업에서는 실행하지 않았고 실행 결과를 근거로 사용하지 않았다.
- 판정: `SAME`, `COMPATIBLE`, `AARE_SPECIFIC`, `POTENTIAL_ISSUE`, `UNKNOWN` 다섯 가지로 분류한다.
- AAP는 완전한 공식 공개 규격이 없다. AAP 관련 결론은 공개 구현과 GD13MY 소스 간 대조에서 나온 **추론**임을 문서마다 명시한다. AOA는 Android 공식 문서를 1차 규격으로 사용한다.

## 2. 재사용한 기존 연구

기존 브랜치 `research/upstream-headunit-comparison`의 다음 문서를 먼저 읽었다.

- `01_SOURCE_INVENTORY.md`: 저장소 URL, 고정 SHA, 라이선스, 파일 묶음.
- `02_USB_SESSION_COMPARISON.md`: AOA 문자열·순서, usb 전송 경계, 재연결.
- `03_AAP_PROTOCOL_COMPARISON.md`: 프레이밍, 상태 전이, 제어 채널, 버전 처리.
- `05_VIDEO_DISPLAY_COMPARISON.md`: 영상 설정·UiConfig 필드.
- `11_CODEX_HANDOFF.md`: 기존 연구의 범위와 미확인 사항.

일반 프로젝트 소개, 전체 모듈 재비교, TLS/인증 연구는 반복하지 않는다. 이번 작업은 AOA, AAP 버전 협상, Service Discovery 세 영역만 좁혀 실제 값·바이트·protobuf 필드를 확인한다.

## 3. 조사 대상과 고정 SHA

| 대상 | URL | 이 조사에서 사용한 커밋 | 비고 |
|---|---|---|---|
| Android Open Accessory 1.0 | https://source.android.com/docs/core/interaction/accessories/aoa | 문서 확인 시점 2026-11-30 | 요청 51/52/53, 문자열 ID 0~5, VID/PID, endpoint 규정 |
| Android Open Accessory 2.0 | https://source.android.com/docs/core/interaction/accessories/aoa2 | 문서 확인 시점 2026-11-30 | protocol 1/2, PID `0x2D00`~`0x2D05`, request 58, HID 54~57 |
| Android USB accessory overview | https://developer.android.com/develop/connectivity/usb/accessory | 문서 확인 시점 2026-11-30 | 앱 선택은 manufacturer/model/version 기준, version 필터 주의 |
| OpenCarDev/aasdk | https://github.com/opencardev/aasdk | `9bf6adf933665dee26532201719fac14a047ccf1` | 기존 고정 스냅샷 재사용 |
| f1xpl/OpenAuto | https://github.com/f1xpl/openauto | `aa90412bf93b5a5078495ea85ac9270c6297d369` | 기존 고정 스냅샷 재사용 |
| average-web-dev/OpenHU | https://github.com/average-web-dev/openhu | `49c5092a8a4850814866647210faf14d54a54320` | 기존 고정 스냅샷 재사용 |
| andreknieriem/open-headunit | https://github.com/andreknieriem/open-headunit | `7152adf13a1e5a55799da12f841c8016d1f5cfe0` | AGPL-3.0, 설계 대조만 |
| f-io/LIVI | https://github.com/f-io/LIVI | `83f80d558cc83fb11cbbf21f68ae89f981830d0c` | NOTICE 귀속 조건 있음 |
| prototux/AARE HEAD | https://github.com/prototux/AARE | `04030d190b28b90d130eeb1f62296289e3654ca1` | 최신 HEAD 스냅샷 |
| prototux/AARE v1.6.0 | https://github.com/prototux/AARE | `5d726fcdb4df43ba06dc56e52979a0082579a7f0` | 실폰 설치 APK 기준 태그 |

외부 소스 경로 약어: `AA = C:\Users\Admin\AppData\Local\Temp\opencode\aa-research\src`. 각 파일은 `AA\<repo>\<full SHA>\<path>` 아래의 고정 스냅샷을 읽었다. 이 임시 경로는 커밋하지 않는다.

## 4. 증거 규칙

- GD13MY 주장은 `src/...:line`와 함수명을 적는다.
- 외부 주장은 URL + 전체 SHA + 파일 경로 + 줄 번호 + 함수명을 적는다.
- 값은 추측하지 않는다. 로그나 소스에 없으면 `UNKNOWN`으로 둔다.
- "공식 규격상 허용된 차이", "앱 필터 정책 차이", "AARE 구현 차이"를 서로 다른 항목으로 분리한다.
- AARE 도입 전후는 `git log`/`git blame`으로 확인한 커밋만 근거로 삼는다. 문서의 서술만으로 "도입 시 변경"이라고 단정하지 않는다.
- 정적 분석으로 확인할 수 없는 실제 폰 반응은 `UNKNOWN` 또는 `POTENTIAL_ISSUE`로 남긴다.

## 5. 진행 상태

| 단계 | 항목 | 상태 | 산출물 |
|---|---|---|---|
| 0 | 기준 SHA 확인 및 독립 worktree 생성 | DONE | `F:\i30-aoa-aap-research`, `research/aoa-aap-compatibility` |
| 1 | 기존 연구와 공식 AOA 문서 확인 | DONE | 이 문서 2·3절 |
| A | AOA 구현 비교 | DONE | `01_AOA_COMPARISON.md` |
| B | AAP 버전 협상 비교 | DONE | `02_AAP_VERSION_COMPARISON.md` |
| C | Service Discovery 비교 | DONE | `03_SERVICE_DISCOVERY_COMPARISON.md` |
| 4 | 호환성 종합·분류 | DONE | `04_COMPATIBILITY_SUMMARY.md` |
| 5 | 문서 검증, 커밋, 푸시 | DONE | 원격 `research/aoa-aap-compatibility` |

## 6. 인계 메모

- 완료 후 커밋 SHA와 푸시 결과는 최종 보고서에 기록한다. 자기 참조 SHA는 문서에 넣지 않는다.
- 결과 문서만 커밋한다. 제품 소스, 빌드 산출물, 펌웨어 이미지, 인증서, 개인키는 포함하지 않는다.
- 실폰 연결 시험은 하지 않았다. 따라서 앱 선택, 재열거 타이밍, 실제 패킷 수신 순서에 관한 실행 결론은 없다.
