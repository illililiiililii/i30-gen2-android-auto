# 02 · BearSSL 0.6 X.509 API 참조

출처: `F:\i30-gen2-android-auto\build\ce-tls-dependency\bearssl-0.6` (고정 소스, 정적 읽기만). `BR=` 접두사는 이 경로. 모든 줄 번호는 1-based. 실제 컴파일/실행은 하지 않았다.

## 1. 요청한 이름과 0.6 실제 이름

| 요청한 이름 | 0.6 상태 | 실제 API |
|---|---|---|
| `br_x509_decoder_is_cert()` | 없음 | `br_x509_decoder_isCA()` (`BR\inc\bearssl_x509.h:1048-1062`) |
| `br_x509_decoder_get_dn()` | 없음 | `br_x509_decoder_init(..., append_dn, ctx)` 콜백 (`BR\inc\bearssl_x509.h:974-989`) |
| `br_x509_minimal_set_name()` | 없음 | `br_x509_minimal_set_name_elements()` (`BR\inc\bearssl_x509.h:895-913`) |
| `br_x509_minimal_set_anchor()` | 없음 | `br_x509_minimal_init(..., anchors, n)` (`BR\inc\bearssl_x509.h:741-759`) |

## 2. 핵심 시그니처

```c
/* BR\inc\bearssl_x509.h:343-468 */
struct br_x509_class_ {
    size_t context_size;
    void (*start_chain)(const br_x509_class **ctx, const char *server_name);
    void (*start_cert)(const br_x509_class **ctx, uint32_t length);
    void (*append)(const br_x509_class **ctx, const unsigned char *buf, size_t len);
    void (*end_cert)(const br_x509_class **ctx);
    unsigned (*end_chain)(const br_x509_class **ctx);
    const br_x509_pkey *(*get_pkey)(const br_x509_class *const *ctx, unsigned *usages);
};
```

| API | 시그니처 / 반환 | 근거 | 핵심 의미 |
|---|---|---|---|
| `br_x509_decoder_init` | `void (br_x509_decoder_context *, void (*)(void *,const void *,size_t), void *)` | `BR\inc\bearssl_x509.h:987-989` | 전체 context 0 초기화, DN 콜백 등록. `append_dn==0`이면 DN 무시 (`BR\src\x509\x509_decoder.c:82-99`) |
| `br_x509_decoder_push` | `void (br_x509_decoder_context *, const void *, size_t)` | `BR\inc\bearssl_x509.h:1001-1002`, `BR\src\x509\x509_decoder.c:101-109` | **반환값 없음**. 오류는 `last_error()`로 관측. 청크 포인터는 호출 중에만 사용 |
| `br_x509_decoder_get_pkey` | `static inline br_x509_pkey *(br_x509_decoder_context *)` | `BR\inc\bearssl_x509.h:1016-1017` | `decoded && err==0`이면 `&ctx->pkey`, 아니면 `NULL` (`:1004-1024`) |
| `br_x509_decoder_last_error` | `static inline int (br_x509_decoder_context *)` | `BR\inc\bearssl_x509.h:1036-1037` | `ctx->err`, 미완료면 `BR_ERR_X509_TRUNCATED`, 정상이면 0 (`:1026-1046`) |
| `br_x509_decoder_isCA` | `static inline int (br_x509_decoder_context *)` | `BR\inc\bearssl_x509.h:1058-1059` | Basic Constraints CA 여부만 보고 |
| `br_x509_minimal_init` | `void (ctx, const br_hash_class *dn_hash, const br_x509_trust_anchor *, size_t)` | `BR\inc\bearssl_x509.h:757-759` | anchor 배열을 **링크**함. 이후 hash/RSA/ECDSA 구현 설정 필수 (`:749-750`) |
| `br_x509_minimal_set_hash` | `void (ctx, int id, const br_hash_class *)` | `BR\inc\bearssl_x509.h:778-783` | id 1~6, `NULL`이면 해당 hash 제거 |
| `br_x509_minimal_set_rsa` | `void (ctx, br_rsa_pkcs1_vrfy)` | `BR\inc\bearssl_x509.h:797-802` | `0`이면 RSA 검증 비활성 |
| `br_x509_minimal_set_ecdsa` | `void (ctx, const br_ec_impl *, br_ecdsa_vrfy)` | `BR\inc\bearssl_x509.h:821-827` | `iecdsa`는 ASN.1 ECDSA verifier여야 함 |
| `br_x509_minimal_set_time` | `void (ctx, uint32_t days, uint32_t seconds)` | `BR\inc\bearssl_x509.h:868-874` | days since 0000-01-01, seconds 0~86400 UTC. 미설정 시 direct trust 외 실패 가능 (`:843-867`) |
| `br_x509_minimal_set_name_elements` | `void (ctx, br_name_element *, size_t)` | `BR\inc\bearssl_x509.h:907-913` | 호출자 배열을 링크, 매칭 문자열을 버퍼에 복사 |
| `br_x509_knownkey_init_rsa` | `void (ctx, const br_rsa_public_key *, unsigned usages)` | `BR\inc\bearssl_x509.h:506-507` | 인증서 내용 무시, 등록 키만 반환 (`:476-477`) |
| `br_x509_knownkey_init_ec` | `void (ctx, const br_ec_public_key *, unsigned usages)` | `BR\inc\bearssl_x509.h:522-523` | EC 버전. 키 포인터는 링크 (`:515-516`) |
| `br_ssl_engine_set_x509` | `void (br_ssl_engine_context *, const br_x509_class **)` | `BR\inc\bearssl_ssl.h:1287-1291` | peer 인증서 검증기 교체. 엔진은 peer chain만 검증 (`:1052-1057`) |
| `br_ssl_client_reset` | `int (br_ssl_client_context *, const char *server_name, int resume_session)` | `BR\inc\bearssl_ssl.h:2844-2845` | `1` 성공/`0` 실패. `NULL`은 SNI·이름매칭 없음, knownkey 대체 검증에 적합 (`:2814-2845`) |
| `br_ssl_client_set_single_rsa` | `void (ctx, const br_x509_certificate *, size_t, const br_rsa_private_key *, br_rsa_pkcs1_sign)` | `BR\inc\bearssl_ssl.h:2882-2884` | 자체 인증서 체인·키를 **링크**, 연결 동안 유지 필요 (`:2862-2884`) |
| `br_ssl_engine_set_buffer` | `void (ctx, void *iobuf, size_t len, int bidi)` | `BR\inc\bearssl_ssl.h:1807-1808` | 버퍼 포인터 링크, reset 전 호출. bidi=1은 `BR_SSL_BUFSIZE_BIDI` (`:1777-1808`) |
| `br_ssl_engine_inject_entropy` | `void (ctx, const void *, size_t)` | `BR\inc\bearssl_ssl.h:1864-1865` | 호출 누적, DRBG에 즉시 혼합 (`BR\src\ssl\ssl_engine.c:535-551`) |

## 3. 키 구조체

```c
/* BR\inc\bearssl_x509.h:225-238 */
typedef struct {
    unsigned char key_type;                 /* BR_KEYTYPE_RSA=1 / EC=2, :283-286 */
    union { br_rsa_public_key rsa; br_ec_public_key ec; } key;
} br_x509_pkey;

/* BR\inc\bearssl_rsa.h:154-170 */
typedef struct {
    unsigned char *n; size_t nlen;          /* modulus, BE */
    unsigned char *e; size_t elen;          /* exponent, BE */
} br_rsa_public_key;

/* BR\inc\bearssl_ec.h:238-248 */
typedef struct {
    int curve; unsigned char *q; size_t qlen;  /* uncompressed point */
} br_ec_public_key;
```

Usage 비트: `BR_KEYTYPE_KEYX=0x10`, `BR_KEYTYPE_SIGN=0x20` (`BR\inc\bearssl_x509.h:288-307`).

## 4. 오류 조건

| 코드 | 값 | 의미 |
|---:|---:|---|
| `BR_ERR_X509_OK` | 32 | 성공 상태 |
| `TRUNCATED` / `EMPTY_CHAIN` / `BAD_TAG_*` | 34/35/37/38 | DER 구조 오류 |
| `BAD_TIME` / `EXPIRED` / `TIME_UNKNOWN` | 48/54/53 | 시간 인코딩·유효기간·미설정 |
| `WRONG_KEY_TYPE` / `WEAK_PUBLIC_KEY` / `NOT_CA` | 51/60/58 | 키 종류·강도·CA 플래그 |
| `BAD_SIGNATURE` / `DN_MISMATCH` / `BAD_SERVER_NAME` | 52/55/56 | 서명·이름 불일치 |
| `NOT_TRUSTED` | 62 | trust anchor 연결 없음 |

| 동작 | 결과 |
|---|---|
| `decoder_push()` | `void`. 오류는 `last_error()`로만 확인 |
| `decoder_get_pkey()==NULL` | 파싱 미완료/실패 (`BR\inc\bearssl_x509.h:1011-1023`) |
| minimal `end_chain()` | `OK`→0, `err==0`이면 `EMPTY_CHAIN` 또는 `NOT_TRUSTED`, 그 외 기존 오류 (`BR\src\x509\x509_minimal.c:298-314`) |
| minimal `get_pkey()` | `OK` 또는 `NOT_TRUSTED`에서 키 반환, 그 외 `NULL` (`BR\src\x509\x509_minimal.c:316-332`) |
| knownkey `end_chain()` | 항상 0, 인증서 콜백 no-op (`BR\src\x509\x509_knownkey.c:49-82`) |
| knownkey `get_pkey()` | 항상 등록 키 반환, `NULL` 아님 (`BR\src\x509\x509_knownkey.c:84-94`) |

## 5. 소유권·수명

| 대상 | 규칙 | 근거 |
|---|---|---|
| validator/decoder context | 호출자 할당, `start_chain()`에서 재초기화 | `BR\inc\bearssl_x509.h:343-347,365-366` |
| decoder pkey | `&ctx->pkey`, 키 바이트는 `ctx->pkey_data` 별칭. decoder reuse/release 시 무효 | `BR\inc\bearssl_x509.h:1004-1009`, `BR\src\x509\x509_decoder.c:610-633` |
| DN 콜백 버퍼 | 입력 청크를 가리킴. 보존하려면 복사 | `BR\src\x509\x509_decoder.c:708-733` |
| minimal trust anchor·key·name elements | 링크, 복사 안 함 | `BR\src\x509\x509_minimal.c:219-230,1120-1203`, `BR\inc\bearssl_x509.h:907-913` |
| minimal EE pkey | `ctx->ee_pkey_data` 별칭, context 재사용 전까지 유효 | `BR\src\x509\x509_minimal.c:1230-1254` |
| knownkey 키 포인터 | descriptor만 복사, n/e/q 배열은 외부 유지 | `BR\src\x509\x509_knownkey.c:27-47`, `BR\inc\bearssl_x509.h:499-500` |
| client cert/key, I/O buffer | 링크, 연결/재협상 동안 유지 | `BR\inc\bearssl_ssl.h:1783-1784,2871-2874` |
| server name | minimal은 검증 중 포인터 유지, reset은 엔진 내부로 복사 | `BR\inc\bearssl_x509.h:309-316`, `BR\src\ssl\ssl_client.c:64-73` |

## 6. TLS 엔진 호출 순서

```text
start_chain(server_name)
  → start_cert(len) → append(buf,len)* → end_cert()   [인증서 수만큼 반복]
  → end_chain()                                       [0이면 성공]
  → get_pkey(&usages)                                 [성공 후에만 의미 있음]
```

구현: `BR\src\ssl\ssl_hs_common.t0:1250-1352`. 클라이언트가 서버 체인을 읽을 때만 `server_name`을 전달하고 (`:1303-1322`), 청크는 256 B 단위로 `ENG->pad`를 경유한다 (`:1323-1341`). 클라이언트 자신의 인증서는 X.509 검증기로 디코딩하지 않고 `br_ssl_client_set_single_rsa()`로 링크한다 (`BR\inc\bearssl_ssl.h:1059-1064,2862-2884`).
