# 04 · 메모리·수명 제약

모든 크기는 **STATIC DERIVE**다. 32-bit ARM에서 포인터/`size_t`/`int`/`uint32_t` 4 B, 최대 정렬 4 B, `uint64_t` 8 B로 가정했다. 컴파일 측정은 하지 않았다. BearSSL 명시 상수만 `VERIFIED`로 표기했다.

## 1. BearSSL 컨텍스트 크기 추정

| 타입 | 근거 | 크기(B) | 등급 |
|---|---|---:|---|
| `br_rsa_public_key` | `BR\inc\bearssl_rsa.h:154-170` = ptr+size+ptr+size | 16 | STATIC DERIVE |
| `br_ec_public_key` | `BR\inc\bearssl_ec.h:238-248` = int+ptr+size | 12 | STATIC DERIVE |
| `br_x509_pkey` | `BR\inc\bearssl_x509.h:225-238` = tag+pad+union(16) | 20 | STATIC DERIVE |
| `br_x509_certificate` | `BR\inc\bearssl_x509.h:1098-1103` = ptr+size | 8 | STATIC DERIVE |
| `br_x509_trust_anchor` | `BR\inc\bearssl_x509.h:245-262` = name(8)+flags(4)+pkey(20) | 32 | STATIC DERIVE |
| `br_x509_knownkey_context` | `BR\inc\bearssl_x509.h:479-486` = vtable(4)+pkey(20)+usages(4) | 28 | STATIC DERIVE |
| `br_x509_decoder_context` | `BR\inc\bearssl_x509.h:915-972` | 1,112 | STATIC DERIVE |
| `br_x509_minimal_context` | `BR\inc\bearssl_x509.h:628-734` + 중첩 hash context | 3,036 | STATIC DERIVE |
| `BR_X509_BUFSIZE_KEY` | `BR\inc\bearssl_x509.h:554-555` | 520 | VERIFIED |
| `BR_X509_BUFSIZE_SIG` | `BR\inc\bearssl_x509.h:554-555` | 512 | VERIFIED |
| `BR_SSL_BUFSIZE_INPUT` | `BR\inc\bearssl_ssl.h:60-72` | 16,909 | VERIFIED |
| `BR_SSL_BUFSIZE_OUTPUT` | `BR\inc\bearssl_ssl.h:60-72` | 16,469 | VERIFIED |
| `BR_SSL_BUFSIZE_BIDI` | input + output | 33,178 | VERIFIED |

`br_x509_minimal_context` 추정에는 2×`uint32_t[32]` T0 stack(256 B), `pad[256]`, `ee_pkey_data[520]`, `pkey_data[520]`, `cert_sig[512]`, multihash(388 B), 3×DN hash(64 B)가 포함된다. ABI가 `uint64_t`를 8 B 정렬하면 실제 `sizeof`는 달라질 수 있다.

## 2. 현재 Session 정적 버퍼

근거: `src/ce/ce_aa_tls.c:39,47,78-103`.

| 버퍼/필드 | 크기 | 용도 | 다중 기기 함의 |
|---|---:|---|---|
| `client` | `br_ssl_client_context` | TLS 엔진 | 그대로 유지 |
| `validation` | 약 3,036 B 추정 | CA minimal validator | anchor 배열/키는 링크이므로 등록소 수명 주의 |
| `cert`, `client_decoder` | 1,112 B ×2 | DER 파싱 | 새 추출 모듈은 기존 필드 재사용 가능 |
| `test_server_validation` | 28 B 추정 | knownkey (test 전용) | 다중 키 테이블로 대체 시 커스텀 context 필요 |
| `identity[4]` | 8 B ×4 | client chain 링크 | 기본 프로필 전용 |
| `io[BR_SSL_BUFSIZE_BIDI]` | 33,178 B | TLS record buffer | 기존 크기 유지 |
| `wire[0x4200+6]` | 16,902 B | AAP 프레임 | 기존 크기 유지 |
| `control[0x4000]` | 16,384 B | control reassembly | 기존 크기 유지 |
| `ca[4096]`, `dn[512]` | 4,608 B | CA DER/DN | anchor 후보 수 제한 |
| `client_cert[8192]`, `key_der[4096]` | 12,288 B | client 자격 증명 | 기본 프로필 전용 |
| `encoded[12289]` | 12,289 B | 파일/PEM 중간 버퍼 | DER 상한과 일치 |
| `peer[256]` | 256 B | server name | 현재 미사용 |
| `PinnedChain.expected[32]` | 32 B | leaf pin | 단일 pin만 보유 |

새 커스텀 검증기가 `Session` 안에 들어갈 때 추가 비용은 대략 `decoder 1,112 B + 키 사본 + 정책 상태`다. 기존 `cert`/`client_decoder`를 재사용하면 decoder 비용을 줄일 수 있으나, 기본 프로필과 동시에 활성화되지 않도록 프로필 분리가 필요하다.

## 3. 상한 설계 (DESIGN)

| 항목 | 제안 상한 | 근거 |
|---|---:|---|
| 인증서 DER 길이 | ≤ 8,192 B | 기존 `client_cert[8192]`와 동일 질서 |
| 체인 깊이 | ≤ 4 | 기존 `CLIENT_CHAIN_MAX=4` |
| 단일 공개키 modulus/point | ≤ 520 B | `BR_X509_BUFSIZE_KEY=520` (RSA-4096 대응) |
| RSA 서명 | ≤ 512 B | `BR_X509_BUFSIZE_SIG=512` |
| 등록 키 레코드 수 | 빌드 상수 `N` | 메모리 = N × (key_type + 4 + 520 + id). 구현 시 결정 |
| 파싱 청크 | ≤ 256 B | TLS 엔진이 `ENG->pad`로 256 B 청크를 전달 (`ssl_hs_common.t0:1330-1338`) |

초과 시 `start_cert()` 또는 `end_chain()`에서 거부하고, 잘린 DER은 `br_x509_decoder_last_error()` 값으로 기록한다.

## 4. 수명 상태 전이

| 상태 | 진입 조건 | 키 소유 | 퇴장/초기화 |
|---|---|---|---|
| `IDLE` | 세션 생성, `br_ssl_client_reset()` 전 | 없음 | `start_chain()` 대기 |
| `CERT_RECV` | `start_cert()` | decoder 내부 `pkey_data` | `append()` 누적 |
| `CERT_END` | `end_cert()` 성공 | decoder 별칭 | Policy가 정적 저장소로 복사 |
| `CHAIN_DECIDED` | `end_chain()` 성공 | Session 정적 키 사본 | `get_pkey()`가 포인터 반환 |
| `HANDSHAKE_DONE` | `AUTH_COMPLETE` 이후 | Session 사본 유지 | 세션 종료 시 wipe |
| `REJECT` | 오류/정책 거부 | 폐기 가능 | 재연결 전 `start_chain()`으로 `IDLE` 복귀 |

decoder가 반환한 `br_x509_pkey`는 복사하지 않고 다음 인증서로 넘어가면 무효해진다. 따라서 커스텀 검증기는 **추출 직후 키 바이트를 Session 정적 저장소로 복사**하고, `get_pkey()`에서는 그 사본을 반환해야 한다.

## 5. WinCE 제약

| 제약 | 근거 | 설계 영향 |
|---|---|---|
| malloc 금지 | `docs/testing/TLS_CREDENTIAL_REFACTOR_STATUS.md:131` | 모든 context/테이블을 zeroed `Session` 또는 전역 정적 영역에 배치 |
| 새 파일 I/O 금지 | 동일 문서, `ce_aa_tls.c:1194-1205` 기본 경로만 허용 | 등록소는 기존 자격 증명 파일 체계의 연장 또는 호스트 승인 경로로 한정 |
| 시계 미동기화 | `ce_aa_tls.c:622-623,702`, BearSSL `BR_ERR_X509_TIME_UNKNOWN` | `br_x509_minimal_set_time()` 명시 호출 유지. TOFU/knownkey는 시간 검사 없음 |
| 단일 세션 | `ce_aa_tls.c:1206,1239-1241` | 연결마다 configure→reset→wipe 반복 |
| RSA/ECC 혼용 | `BR\inc\bearssl_x509.h:785-827,876-893` | minimal에 RSA/ECDSA verifier 명시 설정. RSA 최소 1017 bit 미만은 `WEAK_PUBLIC_KEY` |
| entropy | `BR\inc\bearssl_ssl.h:1833-1865`, `ce_aa_tls.c:703-707,727-731` | OS RNG 미사용 전제로 32 B 주입 유지 |

`STATIC DERIVE` 크기는 설계 시 예산으로만 사용하고, 실제 구현 단계에서 ARM 타깃 `sizeof`를 한 번 측정해야 한다. 이번 작업에서는 측정하지 않았다.
