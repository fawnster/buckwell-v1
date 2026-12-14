// Linux link-time fault injection: refuse exactly the two-slot allocation once.
#include <cuda_runtime.h>
#include <cstdio>
#include "basalt/models/qwen4exp/kernels/hc_fp8_mix.hpp"
static int attempts = 0;
extern "C" cudaError_t __real_cudaMalloc(void**, size_t);
extern "C" cudaError_t __wrap_cudaMalloc(void** ptr, size_t bytes) {
    if (bytes == 2 * (8192 * 256 + 8192 * 2) && ++attempts == 1) {
        *ptr = nullptr;
        return cudaErrorMemoryAllocation;
    }
    return __real_cudaMalloc(ptr, bytes);
}
int main() {
    using namespace basalt::kernels;
    // Registration only: no actual model data is read by these calls.
    unsigned char a = 0, b = 0;
    float scale = 1.f;
    if (hc_fp8_mix_register_nvfp4(&a, &a, &scale, 8192, 256) || attempts != 1 || hc_fp8_mix_has(&a)) return 1;
    if (!hc_fp8_mix_register_nvfp4(&a, &a, &scale, 8192, 256) || attempts != 2 || !hc_fp8_mix_is_nvfp4(&a)) return 2;
    if (!hc_fp8_mix_register_nvfp4(&b, &b, &scale, 256, 8192) || attempts != 2 || !hc_fp8_mix_is_nvfp4(&b)) return 3;
    hc_fp8_mix_unregister(&a);
    if (hc_fp8_mix_has(&a) || !hc_fp8_mix_has(&b)) return 5;
    if (cudaDeviceSynchronize() != cudaSuccess) return 4;
    std::puts("scratch: refusal propagated, no partial registration, retry and two-slot reuse passed");
    return 0;
}
