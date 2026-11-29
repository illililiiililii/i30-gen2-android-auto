#ifndef I30_TLS_CREDS_H
#define I30_TLS_CREDS_H

#include "bearssl.h"

#define I30_LOCAL_TEST_CREDS 1

/* Phase 2: replace these declarations with locally generated throwaway test credentials only. */
#define I30_TEST_CLIENT_CHAIN_LEN 1U

extern const br_x509_certificate I30_TEST_CLIENT_CHAIN[I30_TEST_CLIENT_CHAIN_LEN];
extern const br_rsa_private_key I30_TEST_CLIENT_KEY;
extern const br_rsa_public_key I30_TEST_SERVER_KEY;

#endif
