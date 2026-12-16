// Dynamically load only the two app-owned signed fixtures. No user-provided code.
#include <stdint.h>
#ifndef ORCHID_FACTOR
#error "compile with ORCHID_FACTOR"
#endif
__attribute__((visibility("default"))) int32_t orchid_witness_value(int32_t x) {
    return x * ORCHID_FACTOR;
}
