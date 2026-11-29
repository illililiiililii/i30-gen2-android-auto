# 01 · 현재 TLS 검증 구조 — 기본 AARE vs 로컬 mTLS

정적 분석만 수행했다. 실제 개인키 파일 내용은 보지 않았고, 빌드·실행·실폰 시험은 하지 않았다. 경로 접두사 `C=` `src/ce/ce_aa_tls.c`, `H=` `src/ce/ce_aa_tls.h`, `E=` `src/ce/tls_creds.example.h`, `G=` `tools/generate_local_tls_creds.py`, `S=` `docs/testing/TLS_CREDENTIAL_REFACTOR_STATUS.md`, `U=` `src/ce/ce_aa_usb_client.c`, `W=` `src/ce/aa_wire.c` (모두 research worktree 기준, 1-based line).

## 1. 프로필 선택

| 조건 | 선택 함수 | 근거 |
|---|---|---|
| `I30_LOCAL_MTLS_TEST == 0` | `configure()` | `C:14-32,1194-1218` |
| `I30_LOCAL_MTLS_TEST == 1` | `configure_local_test()` | `C:105-109,1194-1218` |
| 외부 자격 증명은 test 모드 전용 | `USE_EXTERNAL_TLS_CREDS` → `tls_creds.h`, `I30_LOCAL_TEST_CREDS == 1` 요구 | `C:21-32` |

## 2. 정책 비교

| 항목 | 기본 AARE (`configure()`) | 로컬 mTLS (`configure_local_test()`) |
|---|---|---|
| CA anchor | `i30-aare-ca.der`/`.pem` → `s->ca` → `br_x509_decoder_*` → `s->anchor` 1개 | 없음 (`br_ssl_client_init_full(...,0,0)`) |
| 서버 검증기 | `br_x509_minimal_context` + option `PinnedChain` | `br_x509_knownkey_context` |
| 서버 키 | CA 체인에서 파생 + leaf pin 파일 | `I30_TEST_SERVER_KEY` 고정 RSA 공개키 |
| leaf pin | `i30-aare-peer-sha256.txt`, 64 hex → 32 B | 없음 |
| peer name | 코드상 `name_size=0`이라 비활성, pin이 있으면 reset 이름 `0` | 없음 (`reset(...,0,0)`) |
| 시간 검증 | guest UTC 필수, `br_x509_minimal_set_time()` | 없음 |
| 클라이언트 인증서 | `i30-aare-client.der`/`.pem`, chain max 4 | 컴파일 타임 `I30_TEST_CLIENT_CHAIN` (len 1) |
| 클라이언트 개인키 | `i30-aare-client-key.der`/`.pem`, `matches_key()` 비교 | 컴파일 타임 `I30_TEST_CLIENT_KEY` |
| 클라이언트 체인 사전검사 | issuer별 CA/validity/prefix minimal 검증 | 없음 |
| TLS 버전/버퍼/entropy | TLS 1.2 전용, `s->io`, 32 B `CeGenRandom()` | 동일 |
| 검증 결과 | CA + (pin 래퍼) → `AUTH_COMPLETE` 또는 AARE alert 48/49 | knownkey 일치 → `AUTH_COMPLETE`, 불일치 시 BearSSL 오류 |
| 증거 수준 | 기존 기본 회귀 (`S:230-239`) | ARM PE/Unicorn 시험 (`S:206-215`), 실폰 아님 |

## 3. `PinnedChain` 구성

| 콜백 | 구현 | 동작 |
|---|---|---|
| vtable | `C:172-174` | `br_x509_class` 7개 콜백, 첫 필드 `sizeof(PinnedChain)` |
| `start_chain` | `C:120-128` | `count/matched/rejected=0`, SHA-256 초기화, minimal validator에 위임 |
| `start_cert` | `C:130-134` | 길이만 전달, 해시는 `append`에서 시작 |
| `append` | `C:136-142` | `count==0`일 때만 leaf DER을 SHA-256에 누적, 항상 위임 |
| `end_cert` | `C:144-156` | 첫 인증서에서 32 B digest 계산, `expected`와 XOR 차분 비교 후 `matched` 설정 |
| `end_chain` | `C:158-164` | 위임 결과를 얻고 `rejected = !result && !matched`, 그 경우에만 `BR_ERR_X509_NOT_TRUSTED` 반환 |
| `get_pkey` | `C:166-170` | minimal validator의 키를 그대로 전달 |

주의: `pin_end()`는 **CA 체인 성공 + pin 불일치**를 거부하지 않는다. `matched`가 거부 조건을 덮어쓰는 구조이므로 다중 기기 정책에서 “CA 또는 pin”의 정확한 AND/OR 의미를 재정의해야 한다.

## 4. `Session` 검증 관련 필드

선언: `C:78-103`. 상수: `CLIENT_CHAIN_MAX=4` (`C:47`), `TLS_FRAME_MAX=0x4200` (`C:39`).

| 필드 | 타입/크기 | 기본 | test |
|---|---|---|---|
| `client` | `br_ssl_client_context` | 사용 | 사용 |
| `validation` | `br_x509_minimal_context` | CA anchor + time | 0 anchor로 초기화 후 엔진이 knownkey로 교체 |
| `cert`, `client_decoder` | `br_x509_decoder_context` ×2 | CA DN/key, client leaf/issuer 파싱 | 미사용 |
| `pem`, `decoded` | `br_pem_decoder_context`, `Credential` | PEM 디코드 | 미사용 |
| `anchor` | `br_x509_trust_anchor` | 단일 CA | 미사용 |
| `identity_key` | `br_skey_decoder_context` | 개인키 디코드 | 미사용 |
| `identity[4]` | `br_x509_certificate[4]` | 파일 체인 | 미사용 |
| `pinned` | `PinnedChain` | pin 래퍼 | 미사용 |
| `test_server_validation` | `br_x509_knownkey_context` | 미컴파일 | knownkey |
| `io` | `uint8_t[BR_SSL_BUFSIZE_BIDI]` | 사용 | 사용 |
| `wire` | `uint8_t[0x4206]` | 사용 | 사용 |
| `ca/dn/client_cert/key_der/encoded/peer` | `4096/512/8192/4096/12289/256` | 자격 증명 파싱 | 미사용/0 |

## 5. 상태 전이

| 단계 | 함수/근거 | 전이 |
|---|---|---|
| 버전 협상 | `i30_aa_negotiate_version()` `W:34-58` | AA minor ≥6 확인 (`U:375`) → TLS 진입 |
| 인증 진입 | `i30_ce_authenticate()` `C:1191-1218` | CA 파일 열기 여부 결정 → zeroed `Session` → configure 선택 |
| configure | `C:607-713` / `C:716-737` | 자격 증명·검증기·암호 초기화 → `br_ssl_client_reset()` |
| handshake | `handshake()` `C:1134-1179` | `SENDREC`/`RECVREC` 프레이밍 → 성공 시 `SENDAPP` |
| 실패 | `handshake_error()` `C:1105-1132,1222-1228` | X509/alert/cipher 오류 매핑, pin 거부 시 alert 49 (`C:1181-1189`) |
| 성공 | `discover()` `C:1038-1103` | `{0,3,0,4,0,4,8,0}` `AUTH_COMPLETE` (`C:1041,1049-1051`) |
| 종료 | `C:1229-1241` | `I30_AUTH_ENDED`/`I30_AUTH_MEDIA_FAILED`, Session wipe/free |

## 6. 다중 기기 확장 제약

| 제약 | 근거 | 함의 |
|---|---|---|
| malloc 금지, 새 파일 I/O 금지 | `S:131`, `C:1206` | 고정 `Session`, 정적 레코드 배열 유지 |
| 상한 있는 버퍼 | `C:39,47,93-101,176-185,193-202,220-228` | CA 4096, DN 512, client cert 8192, key 4096, encoded 12289, chain 4 |
| 세션 1회 수명 | `C:1206,1239-1241` | 연결마다 configure→reset 재수행, 재연결 상태 검증 필요 |
| anchor/identity/pin 각각 1개 | `C:85,87,694-696`, `E:9-13` | 다중 기기는 테이블과 선택 로직 필요 |
| name/pin 상호 배타 | `C:624-637,708` | “둘 다 요구” 정책은 현재 불가 |
| peer name 미로드 | `C:624-626,1206` | hostname-only 분사는 사실상 비활성 |
| test profile은 단일 생성 헤더 | `C:27-32`, `E:6-13`, `G:105-145` | 여러 서버 키를 그대로 수용 불가 |

`H:6-11`은 함수 선언만 노출하고 검증 컨텍스트는 `C` 내부에 Private하다.
