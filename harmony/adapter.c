// SPDX-License-Identifier: GPL-3.0-or-later
// ARM64 little-endian only. One immutable request per asynchronous job.
#include <napi/native_api.h>
#include <CryptoArchitectureKit/crypto_digest.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <stdatomic.h>
#include <time.h>
#include "library_id.h"

extern int mc_cycles_v1(const void *, size_t, float *, size_t);
enum { PREFIX = 128, MAX_WORDS = 131102 };
typedef struct {
    napi_async_work work;
    napi_deferred deferred;
    size_t bytes, result_bytes;
    uint8_t *result;
    uint8_t input[];
} Job;
static atomic_flag busy = ATOMIC_FLAG_INIT;

static int digest(uint8_t *bytes, size_t n, uint8_t *dst) {
    OH_CryptoDigest *ctx = NULL;
    Crypto_DataBlob src = {bytes,n}, out = {NULL,0};
    if (OH_CryptoDigest_Create("SHA256", &ctx) != CRYPTO_SUCCESS) return 0;
    int ok = OH_CryptoDigest_Update(ctx,&src) == CRYPTO_SUCCESS &&
             OH_CryptoDigest_Final(ctx,&out) == CRYPTO_SUCCESS && out.len == 32 && out.data;
    if (ok) memcpy(dst,out.data,32);
    if (out.data) OH_Crypto_FreeDataBlob(&out);
    OH_DigestCrypto_Destroy(ctx);
    return ok;
}

static uint64_t micros(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC,&t)) return 0;
    return (uint64_t)t.tv_sec*1000000u + t.tv_nsec/1000;
}

static void execute(napi_env env, void *data) {
    Job *j = data;
    float dim[2];
    memcpy(dim,j->input+24,sizeof(dim));
    if (!(dim[0]>=1 && dim[0]<=256 && dim[1]>=1 && dim[1]<=144 &&
          (unsigned)dim[0]==dim[0] && (unsigned)dim[1]==dim[1])) return;
    uint32_t words = 32+4*(unsigned)dim[0]*(unsigned)dim[1];
    uint8_t *p = calloc(1,PREFIX+words*4);
    if (!p) return;
    j->result = p;
    memcpy(p,"MCAPP001",8);
    memcpy(p+24,mc_library_id,32);
    if (!digest(j->input,j->bytes,p+56)) return;
    uint64_t start = micros();
    int rc = mc_cycles_v1(j->input,j->bytes/4,(float *)(p+PREFIX),words);
    uint64_t finish = micros();
    if (!start || finish<start) return;
    uint64_t elapsed = finish-start;
    if (rc) words = 0;
    uint32_t fields[4] = {(uint32_t)rc,words,1,0}; // calls, reserved
    memcpy(p+8,fields,sizeof(fields));
    memcpy(p+120,&elapsed,sizeof(elapsed));
    if (words && !digest(p+PREFIX,words*4,p+88)) return;
    j->result_bytes = PREFIX+words*4;
}

static void complete(napi_env env, napi_status status, void *data) {
    Job *j = data;
    napi_value result;
    void *buffer;
    if (status == napi_ok && j->result_bytes &&
        napi_create_arraybuffer(env,j->result_bytes,&buffer,&result)==napi_ok) {
        memcpy(buffer,j->result,j->result_bytes);
        napi_resolve_deferred(env,j->deferred,result);
    } else {
        napi_value label, error;
        napi_create_string_utf8(env,"Invalid packet or application failure",NAPI_AUTO_LENGTH,&label);
        napi_create_error(env,NULL,label,&error);
        napi_reject_deferred(env,j->deferred,error);
    }
    napi_delete_async_work(env,j->work);
    free(j->result);
    free(j);
    atomic_flag_clear(&busy);
}

static napi_value render(napi_env env, napi_callback_info info) {
    napi_value arg, label, promise;
    size_t argc=1, n=0;
    void *bytes=NULL;
    if (napi_get_cb_info(env,info,&argc,&arg,NULL,NULL)!=napi_ok || argc!=1 ||
        napi_get_arraybuffer_info(env,arg,&bytes,&n)!=napi_ok || !bytes ||
        n<62*4 || n>MAX_WORDS*4 || (n-30*4)%(32*4) || memcmp(bytes,"MCINPUT1",8)) {
        napi_throw_error(env,NULL,"Expected an unpadded MCINPUT1 request");
        return NULL;
    }
    if (atomic_flag_test_and_set(&busy)) {
        napi_throw_error(env,NULL,"Renderer busy");
        return NULL;
    }
    Job *j = calloc(1,sizeof(Job)+n);
    if (j) {
        memcpy(j->input,bytes,n);
        j->bytes=n;
        if (napi_create_string_utf8(env,"Maleoon render",NAPI_AUTO_LENGTH,&label)==napi_ok &&
            napi_create_promise(env,&j->deferred,&promise)==napi_ok &&
            napi_create_async_work(env,NULL,label,execute,complete,j,&j->work)==napi_ok &&
            napi_queue_async_work(env,j->work)==napi_ok) return promise;
        if (j->work) napi_delete_async_work(env,j->work);
        free(j);
    }
    atomic_flag_clear(&busy);
    napi_throw_error(env,NULL,"Cannot queue Vulkan render");
    return NULL;
}

static napi_value init(napi_env env, napi_value exports) {
    napi_property_descriptor d = {.utf8name="render", .method=render, .attributes=napi_default};
    return napi_define_properties(env,exports,1,&d)==napi_ok ? exports : NULL;
}
static napi_module module = {.nm_version=1,.nm_register_func=init,.nm_modname="mc_app"};
__attribute__((constructor)) static void register_app(void) { napi_module_register(&module); }
