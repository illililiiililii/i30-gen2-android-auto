#ifndef I30_TLS_CREDS_H
#define I30_TLS_CREDS_H

#include "bearssl.h"

#define I30_LOCAL_TEST_CREDS 1

/* Locally generated throwaway test credentials only; never enroll in AARE. */
#define I30_TEST_CLIENT_CHAIN_LEN 1U
#define I30_TEST_KEY_RSA_A 0
#define I30_TEST_KEY_RSA_B 1
#define I30_TEST_KEY_ECC 2
#define I30_TEST_REGISTERED_KEY_COUNT 3U

extern const br_x509_certificate I30_TEST_CLIENT_CHAIN[I30_TEST_CLIENT_CHAIN_LEN];
extern const br_rsa_private_key I30_TEST_CLIENT_KEY;
extern const br_rsa_public_key I30_TEST_SERVER_KEY;
extern const br_x509_pkey I30_TEST_REGISTERED_KEYS[I30_TEST_REGISTERED_KEY_COUNT];
extern const br_x509_trust_anchor I30_TEST_CA_ANCHOR;

#endif
