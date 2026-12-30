// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <stdint.h>
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    uint32_t target, w, h, spp;
    float *data;
    size_t bytes;
    float *rgba;
    uint64_t *stats;
    double seconds;
} MCJob;

int mc_probe(int target);
int mc_schedule(MCJob *job);
int mc_submit(MCJob *job);

#ifdef __cplusplus
}
#endif
