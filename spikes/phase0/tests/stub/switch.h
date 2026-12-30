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
#define mutexLock pthread_mutex_lock
#define mutexUnlock pthread_mutex_unlock
#endif
