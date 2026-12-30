/* The few libnx names that agent/session.c needs, for native tests. */
#ifndef STUB_SWITCH_H
#define STUB_SWITCH_H
#include <pthread.h>
#include <stdalign.h>
#include <stdbool.h>
#include <stdint.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef u32 Result;
typedef pthread_mutex_t Mutex;
#ifdef STUB_SHA256
#include <openssl/evp.h>
typedef struct { EVP_MD_CTX *digest; } Sha256Context;
static inline void sha256ContextCreate(Sha256Context *context)
{
    context->digest = EVP_MD_CTX_new();
    EVP_DigestInit_ex(context->digest, EVP_sha256(), NULL);
}
static inline void sha256ContextUpdate(Sha256Context *context, const void *data, size_t size)
{
    EVP_DigestUpdate(context->digest, data, size);
}
static inline void sha256ContextGetHash(Sha256Context *context, void *out)
{
    EVP_DigestFinal_ex(context->digest, out, NULL);
    EVP_MD_CTX_free(context->digest);
}
#endif
#define mutexLock pthread_mutex_lock
#define mutexUnlock pthread_mutex_unlock
#endif
