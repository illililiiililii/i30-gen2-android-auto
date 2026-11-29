# GD13MY AOA/AAP 호환성 하드닝 1차 패치 상태

작성일: 2026-11-30. 이 문서는 1차 패치의 범위, 커밋 분리, 검증 상태와 남은 작업을 요약한다. 정적 조사 원본은 `F:\i30-aoa-aap-research\docs\research\aoa-aap-compatibility\`의 `01`~`04` 문서이며, 조사 커밋은 `ef14efdd9eeb61162c9c6bfdad13772f3a3fd218`다.

## 1. 기준과 커밋

| 항목 | 값 |
|---|---|
| 조사 기준 SHA | `47d16aed15aeda9d0f1596b2952c0bc5bda9e721` |
| 작업 기준 SHA | `47d16aed15aeda9d0f1596b2952c0bc5bda9e721` |
| 조사 브랜치 / worktree | `research/aoa-aap-compatibility` / `F:\i30-aoa-aap-research` |
| 패치 브랜치 / worktree | `feature/aoa-aap-compatibility-hardening` / `F:\i30-aoa-aap-hardening` |
| USB 커밋 | `fa80c95fef469947bad2f6d0dc670fa3f71cba10` — `Harden AOA accessory discovery` |
| 버전 협상 커밋 | `785053405ec5329e999744c647a8857af30c9dcc` — `Harden AAP version response handling` |
| 최종 코드 커밋 | `785053405ec5329e999744c647a8857af30c9dcc` |

문서 커밋은 위 코드 커밋 위에 별도로 만든다. 자기 참조 SHA 문제를 피하기 위해 문서 내부에는 최종 코드 SHA를 기록하고, 최종 branch tip SHA는 push 후 보고서에서 확인한다. base branch로의 merge는 하지 않았다.

## 2. 변경 범위

### 2.1 USB / AOA (`fa80c95`)

- CE 재열거 PID 게이트를 `0x2d00/0x2d01`에서 `0x2d00/0x2d01/0x2d04/0x2d05`로 넓혔다. Android 공식 AOAv2 문서상 오디오 전용 `0x2d02/0x2d03`은 AAP 데이터 인터페이스가 없으므로 제외했다.
- base host도 이미 네 개의 데이터 PID만 허용했고 `0x2d02/0x2d03`은 `Device.accessory`가 아니었다. 이번 커밋은 host PID 집합을 바꾸지 않았고, audio-only 제외 근거를 주석으로 명시했다.
- CE는 attach callback이 넘긴 interface 번호를 신뢰하지 않고 active configuration 소속 여부를 확인한 뒤, descriptor에서 alt-0 vendor class, ADB subclass 제외, 유효한 Bulk IN/OUT 한 쌍을 가진 가장 낮은 번호의 interface를 선택한다. interface 수 32, endpoint 수 16으로 상한을 두었다.
- host도 같은 규칙으로 `(0,0)` 하드코딩을 제거했고, WinUSB 직접 경로는 선택된 interface의 endpoint를 사용한다. ADB가 먼저 나오는 구성에서 ADB pipe를 열지 않는다.
- Samsung `04e8:6860` MTP 트리거는 유지했다. 비-Samsung 폰의 AOA 시작 조건은 기존 설계를 바꾸지 않았다.
- registry는 decimal `11520/11521/11524/11525`와 Samsung LoadClients key, 그리고 `Drivers\USB\ClientDrivers\I30_AA_DRIVER_ID`를 등록한다.
- AOA identity 문자열(`i30 Research`, `Android Auto`, description, `1.0`)과 AOA control request `51/52/53`은 변경하지 않았다.

### 2.2 AAP Version Response (`7850534`)

- Version Request는 `00 03 00 06 00 01 00 01 00 06` 그대로, 제안 버전은 `1.6`으로 유지했다.
- CE는 4-byte frame header를 먼저 정확히 읽고 payload 길이를 검사한 뒤 body를 정확히 읽는다. 응답은 major `1`, minor `6`/`7`, status `0`만 허용한다.
- trailing `VersionResponseOptions`는 최대 64Byte까지 허용하지만 공개 스키마의 중첩 필드만 bounded protobuf 검사를 통과해야 한다. 알 수 없는 필드·잘린 필드는 거부한다.
- option이 붙은 응답을 읽은 뒤에도 `read_size`를 TLS용 512Byte로 복원하므로 다음 프레임 경계가 어긋나지 않는다.
- host도 payload 6~70Byte, minor `6`/`7`, status `0`, bounded nested options를 검사하고 `Stage.VERSION`에서는 단일 `BULK` frame만 허용한다.
- nonzero status는 그대로 실패로 처리한다. 관측/공개 구현 근거가 없는 `1.5` 이하와 `1.8` 이상은 의도적으로 거부한다.

### 2.3 변경하지 않은 영역

- TLS 인증서/pin/자격증명 선택 정책, AARE 상태 신호, AOA identity 문자열, Service Discovery 메시지와 build option, 펌웨어 이미지, bootloader/BSP/kernel/partition/MICOM은 변경하지 않았다.
- WinCE에서 추정 OEM API를 호출하지 않았고, host PC `winusb-direct` 경로와 CE driver logic은 계속 분리되어 있다.

## 3. `POTENTIAL_ISSUE` 처리

| 조사 항목 | 상태 | 이번 patch |
|---|---|---|
| AOA VID/PID 범위 (CE `2d04/2d05` 누락) | 해결 | CE를 데이터 PID 네 개로 확장, 오디오 전용은 양쪽 미허용. base host는 이미 네 개만 허용했으므로 host 집합은 변경하지 않았다. 비-Samsung 트리거 제약은 기존 설계로 유지. |
| AOA interface/endpoint 하드코딩 | 해결 | descriptor 기반 탐색, ADB 제외, Bulk IN/OUT 쌍 검증, 상한 적용. |
| Version status/minor 거부 정책 불일치 | 완화/정렬 | CE·host 모두 근거 있는 `6`/`7`만 허용. 구형 minor는 명시적 미지원으로 남김. |
| Trailing `VersionResponseOptions` / 12Byte 고정 읽기 | 해결 | bounded option 파싱과 정확한 frame 읽기, 다음 TLS 프레임 경계 보존. |
| Service Discovery 6개 항목 | 미해결 | 이번 patch에서는 동작 변경 없음. SD `POTENTIAL_ISSUE` 6개 행 중 video 선택 필드 누락 1행을 3개로 분리하고 `AARE_SPECIFIC` `ui_config` 1개를 더한 9개 후속 항목으로 별도 제안 이관. |
| `UNKNOWN` 2건 | 미해결 | 공식 AAP 규격 부재와 런타임 캡처 부재로 판정 유보. |

SD 9개 후속 항목은 `AOA_AAP_COMPATIBILITY_HARDENING_VERIFICATION.md`에 정리했다.

## 4. 검증 상태

상세 조건·명령·결과는 `AOA_AAP_COMPATIBILITY_HARDENING_VERIFICATION.md`를 참조한다.

- focused unit: `tests.test_gd13my_projection` + `tests.test_phase2`, 42 tests OK.
- full unit: zipapp 재빌드 후 `unittest discover -s tests`, 120 tests OK, skipped 11.
- 기본 ARM 빌드: 성공. `i30usb.dll` SHA-256 `ea6a945045538e62c88e443f50b94bde7e388da6a5a9a91158a11ebc06f18588`.
- ARM/API USB fixture: 추가 PID/ADB-first/extra-endpoints는 수락, audio-only/missing-bulk/malformed-interface/malformed-endpoint/unrelated-vendor는 거부, 신규 registry key 개수 확인.
- ARM/API version fixture: options 수락, truncated/overlength/status/unsupported/old-minor 거부.
- AARE/TLS, 서비스 탐색, 첫 영상/입력, graceful close는 ARM/API 에뮬레이터 범위에서 확인했다. 가상폰 12MHz 실행은 version 교환까지 도달했으나 TLS·투사·재연결 지표에는 도달하지 않아 부분 결과로 기록했다. 실폰 수치는 없다.

## 5. 한계와 다음 작업

- 실폰·실 헤드유닛 검증은 별도 승인 전까지 하지 않았다. 따라서 실폰 호환성 개선을 VERIFIED로 주장하지 않는다.
- Service Discovery 확장은 하지 않았다. 9개 항목은 전화기 캡처·런타임 검증 근거가 모인 뒤 별도 patch로 제안한다. pinned protobuf schema 자체는 이미 확보되어 있다.
- 공식 AAP 규격이 공개되어 있지 않아 AAP 결론은 고정 SHA 공개 구현에 기반한 추론이다.
- 가상폰은 `--rom` 누락, 64MHz `time_limit`, 12MHz `time_limit` 순으로 세 번 실행했다. 12MHz 실행은 version=true까지 도달했지만 TLS·투사·재연결은 미도달이므로 성공 회귀가 아닌 부분 결과로 남긴다. 자세한 조건과 지표는 검증 문서에 있다.

## 6. 재현 명령

```powershell
git -C F:\i30-aoa-aap-hardening status --short --branch
git -C F:\i30-aoa-aap-hardening log -3 --format='%H %D %s'
git -C F:\i30-aoa-aap-hardening diff --check
```
