# 06 · 인계

이 작업은 설계·API 조사만 수행했다. 제품 코드, TLS 정책, 인증서·개인키, 빌드 산출물, 다른 worktree는 변경하지 않았다. 실제 커스텀 검증기 구현은 하지 않았다.

## 1. 기준

| 항목 | 값 |
|---|---|
| 기준 브랜치/SHA | `experiment/tls-credential-separation` / `14fbc28d44f99f7f9adb86f2fe9ed58e585b860b` |
| 연구 브랜치 | `research/tls-peer-validation-design` |
| worktree | `F:\i30-tls-peer-validation` |
| BearSSL 소스 | `F:\i30-gen2-android-auto\build\ce-tls-dependency\bearssl-0.6` (읽기 전용) |

## 2. 핵심 인계 사실

| 항목 | 판정 | 근거 문서 |
|---|---|---|
| 기본 AARE = `br_x509_minimal_context` + CA anchor + 시간 + optional `PinnedChain` | VERIFIED | `01` |
| 로컬 mTLS = `br_x509_knownkey_context` + 고정 RSA 키, 인증서/CA/이름/시간 검사 없음 | VERIFIED | `01`, `02` |
| `br_x509_decoder_push()`는 `void`, 오류는 `last_error()`로 관측 | VERIFIED | `02` |
| decoder pkey는 decoder 내부 버퍼 별칭이므로 커스텀 검증기는 즉시 복사해야 함 | VERIFIED | `02`, `04` |
| 0.6에 없는 요청 API 4개는 실제 이름으로 대체 | VERIFIED | `02` |
| 32-bit ARM `sizeof` 추정: decoder 1,112 B, minimal 3,036 B, knownkey 28 B | STATIC DERIVE | `04` |
| 권장 구조: `peer_key_extract` + `trust_policy` + `x509_adapter` | DESIGN | `03` |
| 후보 A~D 중 즉시 전환 결정은 하지 않음 | DESIGN | `03` |
| 실폰·실차·빌드·런타임 결과 | UNKNOWN | `05` |

## 3. 설계 주의점

1. `br_ssl_engine_set_x509()`에는 `x509_adapter` 하나만 연결한다. 추출기와 정책기를 각각 직접 연결할 수 없다.
2. `PinnedChain::end_chain()`은 CA 성공 시 pin 불일치를 덮어쓴다. 다중 기기 정책에서 AND/OR 의미를 명시적으로 재정의해야 한다.
3. peer name은 현재 코드에서 로드되지 않는다. hostname-only 분사를 그대로 가정하지 않는다.
4. 등록 키 테이블과 추출 키 사본은 모두 정적 저장소에 두고, `start_chain()`에서 매 handshake 초기화한다.
5. "최초 연결 승인(TOFU)"는 저장소·승인 동선이 정해지기 전까지 설계 항목으로만 유지한다.

## 4. 후속 순서 제안

1. ARM 타깃에서 `sizeof(br_x509_decoder_context)`, `sizeof(br_x509_minimal_context)`, `sizeof(br_ssl_client_context)`를 측정해 `04`의 추정치를 교체한다.
2. 후보 B(다중 등록 키)의 `x509_adapter`를 별도 빌드 프로필에서만 구현한다.
3. `05`의 1~8번 신규 시험을 ARM/API 환경에서 수행한다.
4. 기본 AARE 프로필로 9~12번 회귀를 유지한다.
5. 실폰 단계는 별도 승인 후 진행한다.

## 5. 미확인 사항

- BearSSL 0.6 소스상 `BR_USE_WIN32_TIME` 경로가 GD13MY WinCE 빌드에서 실제 활성화되는지는 빌드 설정 확인이 필요하다.
- 특정 Android Auto 전화기의 인증서 체인 깊이·키 종류·UTCTime 형식은 정적으로 확정할 수 없다.
- 등록소의 영속 저장 위치·동시성·복구 정책은 사용자 승인 전 설계하지 않았다.
- `STATIC DERIVE` 크기는 컴파일 측정값이 아니다.
- 커밋·푸시 SHA는 이 문서에 넣지 않고 최종 보고서에 기록한다.

## 6. 문서 목록

- `00_TASK_STATUS.md`
- `01_CURRENT_VALIDATION_ARCHITECTURE.md`
- `02_BEARSSL_X509_API_REFERENCE.md`
- `03_MULTI_DEVICE_TRUST_DESIGN.md`
- `04_MEMORY_AND_LIFETIME_CONSTRAINTS.md`
- `05_FUTURE_TEST_PLAN.md`
- `06_CODEX_HANDOFF.md`

재현 명령:

```powershell
git -c safe.directory='*' -C F:\i30-tls-peer-validation status --short --branch
git -c safe.directory='*' -C F:\i30-tls-peer-validation log -1 --format='%H %D %s'
git -c safe.directory='*' -C F:\i30-tls-peer-validation diff --check
```
