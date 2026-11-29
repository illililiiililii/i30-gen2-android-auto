# 03 · 다중 기기 검증 및 커스텀 검증기 분리 설계

이 문서는 설계안이다. 실제 C 콜백 구현, 빌드, 시험은 하지 않았다. BearSSL 0.6 호출 근거는 `02_BEARSSL_X509_API_REFERENCE.md`, 크기·수명은 `04_MEMORY_AND_LIFETIME_CONSTRAINTS.md`를 따른다.

## 1. 후보 비교

| 후보 | 검증 단위 | BearSSL 경로 | 장점 | 단점 | 구현 난이도 | 보안 특성 |
|---|---|---|---|---|---|---|
| A. 현재 고정 공개키 | 단일 RSA 키 | `br_x509_knownkey_context` / `br_x509_knownkey_init_rsa()` | 최소 코드·메모리, CA/시간/이름 검사 없음, 현재 로컬 시험에서 검증됨 | 기기 추가·회전 불가, 키 1개 고정, 다른 서버 거부 | 낮음 | 고정 pin. 위조 키는 거부되지만 키 분실 시 복구 불가 |
| B. 다중 공개키 등록 | 키 테이블 | 커스텀 `br_x509_class` + 등록 키 비교 | 여러 기기 지원, 회전 항목 추가 가능, CA 의존 없음 | 테이블·비교 로직 직접 구현, DER 파싱/수명 관리 필요 | 중간 | 등록 키만 허용. 최초 등록 주체가 신뢰 경계 |
| C. 기기별 최초 신뢰 등록 | 기기 ID + 키 | 커스텀 `br_x509_class` + 영속 등록소 + 승인 | TOFU, 현장 기기 증가에 대응 | 쓰기 가능한 저장소·승인 UI/호스트 계약 필요, 최초 연결이 약점 | 높음 | 등록 후 pin.최초 승인이 타협되면 이후 모두 신뢰 |
| D. CA 기반 검증 | 인증서 체인 | `br_x509_minimal_context` + trust anchors | 표준 PKI, 체인·이름·시간 검증, 기본 AARE 프로필과 동일 계열 | 0.6 시간 파서의 비표준 UTCTime 제약, anchor/이름 관리 필요 | 중간~높음 | 체인 신뢰. CA 타협이 전체에 영향 |

현재 상태: 기본 AARE는 D + leaf pin, 로컬 mTLS는 A다. 후속 확장의 현실적 순서는 A → B → (C 또는 D 병행)이며, 이번 작업에서는 어느 후보도 구현하지 않는다.

## 2. 모듈 분리

`br_x509_class` 콜백은 TLS 엔진이 직접 호출하므로, 공개키 추출과 신뢰 정책을 완전히 독립적인 두 컴포넌트로 두고 그 사이에 얇은 어댑터를 둔다.

| 모듈 | 책임 | 입력 | 출력 | 금지 사항 |
|---|---|---|---|---|
| `peer_key_extract` | DER 인증서 수신, `br_x509_decoder_push()`, RSA/ECC 구분, 공개키 값 복사 | `start_cert(len)`, `append(bytes,len)`, `end_cert()` | `br_rsa_public_key` 또는 `br_ec_public_key` 뷰 + 오류 코드 | 신뢰 여부 판정, TLS 정책 결정 |
| `trust_policy` | CA 체인 검증, 등록 키 비교, 최초 연결 승인, 거부 사유 | 추출된 키, 기기 ID, 세션 상태, 등록소 | `ALLOW` / `DENY` + reason | DER 바이트 직접 파싱, BearSSL 디코더 상태 변경 |
| `x509_adapter` | `br_x509_class` 7개 콜백 구현, 두 모듈 호출 순서 관리 | TLS 엔진 콜백 | `end_chain()` 결과, `get_pkey()` | 정책을 하드코딩, 추출 로직 중복 |
| `registry` (C/D에서만) | 키/CA/승인 상태 저장·조회·초기화 | 고정 레코드 배열 + 영속 저장소 | 등록 여부/레코드 인덱스 | malloc, 파일 I/O를 TLS 콜백 안에서 수행 |

`br_ssl_engine_set_x509()`에 등록되는 것은 `x509_adapter` 뿐이다. 기본 AARE 프로필의 `br_x509_minimal_context`와 로컬 프로필의 `br_x509_knownkey_context`는 기존 경로로 유지하고, 새 어댑터는 별도 빌드 프로필에서만 선택한다.

## 3. 상태 전이

| 상태 | 이벤트/콜백 | 동작 | 다음 상태 |
|---|---|---|---|
| `IDLE` | `start_chain(name)` | 카운터·오류·키 뷰 초기화, 정책 `begin` 호출 | `CHAIN_START` |
| `CHAIN_START` | `start_cert(len)` | `len <= CERT_MAX` 검사, decoder 초기화 | `CERT_RECV` |
| `CERT_RECV` | `append(bytes,len)` | `br_x509_decoder_push()`; 오류 시 `last_error()` 저장 | `CERT_RECV` / `REJECT` |
| `CERT_RECV` | `end_cert()` | `br_x509_decoder_get_pkey()` 성공 여부 확인, 키를 Session 정적 저장소로 복사, 정책에 등록 | `CERT_END` / `REJECT` |
| `CERT_END` | `start_cert(len)` (다음 인증서) | depth 증가, `depth <= CHAIN_MAX` 검사 | `CERT_RECV` / `REJECT` |
| `CERT_END` | `end_chain()` | 정책 `decide()` 호출. `ALLOW`면 키 준비 완료, `DENY`면 `BR_ERR_X509_NOT_TRUSTED` | `KEY_READY` / `REJECT` |
| `KEY_READY` | `get_pkey(uses)` | Session 저장소의 키 포인터 반환 | `KEY_READY` |
| `KEY_READY` / `REJECT` | `br_ssl_client_reset()` 또는 세션 종료 | decoder·정책·키 뷰 초기화 | `IDLE` |

파싱 오류는 `REJECT`로 수렴하고 TLS 엔진에는 `end_chain()` 실패로만 알린다. `append()` 단계에서 즉시 실패를 반환하는 BearSSL API는 없으므로 오류는 누적 후 `end_chain()`에서 보고한다.

## 4. 공개키 수명 경계

| 항목 | 설계 결정 | 근거 |
|---|---|---|
| `br_x509_decoder_context pkey` | 디코더 내부/참조 포인터로 가정하고 신뢰하지 않음 | BearSSL은 pkey를 디코더 소유로 반환할 수 있음 |
| Session 저장 키 | modulus/exponent 또는 curve/point를 정적 배열로 복사 | 다음 인증서·다음 세션에서 디코더가 재사용되기 전에 분리 |
| `uses` 출력 | TLS 엔진이 `get_pkey()`로 얻는 usage 비트는 그대로 전달 | 커스텀 정책이 사용 용도를 임의로 바꾸지 않음 |
| ECC/RSA 혼용 | 키 종류가 정책 기대와 다르면 `DENY` | 등록 레코드에 키 종류를 포함 |
| 재연결 | `br_ssl_client_reset()` 경로에서 `IDLE`로 되돌림 | 이전 세션의 키·수락 상태가 새 handshake로 새지 않도록 |

## 5. 정책 분리 예시 (구현 아님)

| 정책 | 추출 모듈 결과 사용 | 정책 판정 | 등록소 |
|---|---|---|---|
| 현재 A | 사용 안 함 | `knownkey`가 고정 키로 직접 판정 | 없음 |
| B | leaf 공개키 | 고정 테이블에서 완전 일치 검색 | 정적 키 배열 |
| C | leaf 공개키 + 기기 ID | 미등록이면 승인 요청, 등록이면 키 일치 검사 | 영속 레코드 |
| D | 전체 체인 | BearSSL minimal validator에 위임, 별도 leaf pin 유지 | anchor 목록 |

이 분리로 인증서 파싱 변경은 `peer_key_extract`에, 신뢰 정책 변경은 `trust_policy`에 국한된다. 단, BearSSL 0.6의 `br_x509_class`는 단일 인스턴스만 엔진에 연결되므로 두 모듈을 잇는 어댑터는 필수다.
