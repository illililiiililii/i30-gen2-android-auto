# 00 · 작업 상태 — BearSSL 0.6 다중 기기 TLS 서버 검증 확장 설계

| 항목 | 값 |
|---|---|
| 프로젝트 | `F:\i30-tls-cred-sep` |
| 기준 브랜치 | `experiment/tls-credential-separation` |
| 기준 SHA | `14fbc28d44f99f7f9adb86f2fe9ed58e585b860b` |
| 연구 브랜치 | `research/tls-peer-validation-design` |
| 연구 worktree | `F:\i30-tls-peer-validation` |
| 작성 시점 | 2026-11-30 |
| 분석 범위 | 정적 소스/헤더 조사 및 설계안 |
| 제외 | 검증기 구현, TLS 정책 변경, 인증서·개인키 생성/교체, 빌드·실행 시험, 다른 worktree 변경 |

## 산출물 상태

| # | 문서 | 상태 | 내용 |
|---:|---|---|---|
| 1 | `01_CURRENT_VALIDATION_ARCHITECTURE.md` | DONE | 기본 AARE vs 로컬 mTLS 검증 정책, `Session`, `PinnedChain`, 상태 전이 |
| 2 | `02_BEARSSL_X509_API_REFERENCE.md` | DONE | BearSSL 0.6 실제 선언·반환값·오류·소유권 |
| 3 | `03_MULTI_DEVICE_TRUST_DESIGN.md` | DONE | 후보 A~D 비교, 공개키 추출/신뢰 정책 분리 모듈 |
| 4 | `04_MEMORY_AND_LIFETIME_CONSTRAINTS.md` | DONE | 32-bit ARM 크기 추정, 버퍼 상한, 수명/초기화 |
| 5 | `05_FUTURE_TEST_PLAN.md` | DONE | 등록/미등록/키변경/DER/RSA·ECC/재연결/회귀 시험 설계 |
| 6 | `06_CODEX_HANDOFF.md` | DONE | 증거 요약, 미확인 사항, 후속 인계 |

## 공통 판정 규칙

- `VERIFIED`: 고정 SHA의 BearSSL 0.6 헤더/소스 또는 프로젝트 소스에서 직접 확인.
- `STATIC DERIVE`: 구조체 선언과 32-bit ARM 정렬 규칙으로 계산한 값. 실제 컴파일 측정값이 아님.
- `DESIGN`: 이번 작업에서 제안하는 설계. 구현/시험 증거 아님.
- `UNKNOWN`: 정적 분석으로 확정할 수 없는 값 또는 런타임 동작.

## 재현 명령

```powershell
git -c safe.directory='*' -C F:\i30-tls-peer-validation status --short --branch
git -c safe.directory='*' -C F:\i30-tls-peer-validation log -1 --format='%H %D %s'
git -c safe.directory='*' -C F:\i30-tls-peer-validation diff --check
```

최종 커밋 SHA는 푸시 후 최종 보고서에 기록한다. 문서에는 자기 참조 SHA를 넣지 않는다.
