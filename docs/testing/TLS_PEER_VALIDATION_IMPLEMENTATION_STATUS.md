# TLS 상대방 검증 구현 상태 — Phase 3

작성 시점: 2026-11-30. 이 문서는 컨텍스트 압축 후 재진입 시 먼저 읽는 진행 상태 문서다. 완료 단계마다 갱신한다.

## 1. 기준과 작업 환경

| 항목 | 값 |
|---|---|
| 원본 프로젝트 | `F:\i30-gen2-android-auto` |
| 기준 브랜치 / SHA | `experiment/tls-credential-separation` / `14fbc28d44f99f7f9adb86f2fe9ed58e585b860b` |
| 신규 브랜치 | `experiment/tls-peer-validation` |
| 구현 worktree | `F:\i30-tls-peer-validation-impl` |
| 연구 브랜치 / SHA | `research/tls-peer-validation-design` / `7322723f79e84072b374faf1c0363e19747a59d2` |
| 연구 worktree | `F:\i30-tls-peer-validation` (변경 없음) |
| BearSSL | `F:\i30-gen2-android-auto\build\ce-tls-dependency\bearssl-0.6` |
| 대상 | Windows CE 6.0 / ARM / freestanding C99 |

AOA/AAP 호환성 브랜치 `8aee7ee1a0872ed7910f02ca5e5f116d7178959e`는 병합하지 않는다. 해당 브랜치의 가상폰 타임아웃은 별도 문제로 남긴다.

## 2. 도구 가용성

| 도구 | 상태 |
|---|---|
| Serena | NOT FOUND |
| Code Review Graph | NOT FOUND |
| RTK | NOT FOUND |
| Ponytail | NOT FOUND |
| Caveman | NOT FOUND |
| LeanREA CLI | NOT FOUND |

설치 강제하지 않고 표준 Git/Python/ARM CLI와 BearSSL 고정 소스를 사용한다.

## 3. 범위

- 기존 기본 AARE `configure()`와 로컬 mTLS `configure_local_test()` 프로필을 유지한다.
- `I30_CUSTOM_PEER_VALIDATION` 플래그에서만 커스텀 X.509 어댑터를 활성화한다.
- 정책은 `REGISTERED_KEY`, `CA_CHAIN`, `EXTRACT_ONLY` 세 가지로 제한한다.
- 별도 승인 UI, 영속 등록소, 새 표준 라이브러리 링크 의존성, malloc, 새 파일 I/O는 구현하지 않는다.
- TLS 인증서 정책 기본값, AOA/AAP, 영상·입력 경로는 변경하지 않는다.

## 4. 단계 상태

| # | 단계 | 상태 | 비고 |
|---:|---|---|---|
| 1 | 기준 SHA·worktree·선행 문서 확인 | DONE | 위 1·2절 |
| 2 | BearSSL 0.6 API 및 기존 코드 대조 | DONE | `br_x509_decoder_push()`는 void, 오류는 `br_x509_decoder_last_error()`, pkey는 디코더 내부 버퍼를 가리킴 |
| 3 | 커스텀 검증기와 컴파일 플래그 구현 | DONE | `CustomValidator`, 정책별 콜백, 정확한 `#error` 가드, 기본 AARE/로컬 mTLS 분기 유지 |
| 4 | 빌드 옵션 및 시험 자격 증명 확장 | DONE | `--custom-peer-validation`, `--custom-key-type`, 별도 출력 접미사, ABI 메타데이터, 생성기 심볼 확장 |
| 5 | 공개키·메모리 수명 시험 | DONE | RSA A/B·ECDSA 등록키 성공, 미등록·키 변경·타입 불일치 거부, deep-copy·경계·체인 깊이·세션 초기화 검증 |
| 6 | 로컬 mTLS 정책별 시험 | DONE | registered-key(rsa/ecc), ca-chain, extract-only ARM 빌드 및 ARM/API 시험 PASS |
| 7 | 기존 회귀·import/export·크기 측정 | DONE | 기본/knownkey/custom ARM·API, 단위 122개, import/export 3종 비교, Session·이미지 크기 델타 |
| 8 | 검증 문서·커밋·푸시 | DONE | 검증 문서 작성, 구현 커밋 완료, 문서 커밋·푸시 완료 |

현재까지의 실행 근거:

- `tools/generate_local_tls_creds.py --force`: RSA A/B, ECC, CA, reject-CA, 클라이언트 자격 증명 생성 완료. 생성 헤더와 개인키는 Git에서 제외된다.
- 커스텀 ARM 빌드 4종: `registered-key/rsa`, `registered-key/ecc`, `ca-chain`, `extract-only` 모두 exit 0.
- 커스텀 ARM/API 시험 4종: `build/tls-peer-validation/verification/custom-*.json`에 정책별 결과 기록.
- 집중 단위 시험 `tests/test_tls_peer_validation.py` 8개 PASS.
- worktree에 없던 `research/evidence/phase1-rom.json`, `src/i30_receiver/aasdk.pb`, `build/i30-receiver.pyz`는 원본 저장소에서 복사해 하네스·단위 시험 실행에만 사용했다. 제품 소스 변경은 아니다.
- 생성 자격 증명을 마지막으로 재생성한 뒤 knownkey·custom 4종 바이너리를 다시 빌드하고 모든 ARM/API 시험을 재실행했다.
- 기본 AARE ARM/API: 상호인증, service discovery, 30라운드 영상 스트레스, 순정 입력·복귀, wrong pin·bad chain·key mismatch·fingerprint 거부 모두 기존 기대값 유지.
- 전체 단위 시험 122개 PASS(skipped 11), import/export 이름 목록 3종 일치, 기본 바이너리에 커스텀 검증기 문자열 없음.
- `Session` 크기 108,136 → 118,584 bytes(+10,448), `i30usb.dll` PE image 225,280 → 212,992 bytes(-12,288), 나머지 두 산출물 크기 변화 없음.

## 5. 재진입 명령

```powershell
git -c safe.directory='*' -C F:\i30-tls-peer-validation-impl status --short --branch
git -c safe.directory='*' -C F:\i30-tls-peer-validation-impl log -1 --format='%H %D %s'
Get-Content F:\i30-tls-peer-validation-impl\docs\testing\TLS_PEER_VALIDATION_IMPLEMENTATION_STATUS.md
```
