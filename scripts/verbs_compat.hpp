#pragma once
#include <infiniband/verbs.h>
#include <linux/types.h>
#include <cerrno>
// Build-only compatibility for OFED without thread domains. No data-path API
// is emulated. Unsupported optional allocation returns ENOTSUP, as a provider
// without thread-domain support would do. Runtime strategy is explicitly none.
#ifdef NHPC_NO_IBV_TD
struct ibv_td;
struct ibv_td_init_attr { unsigned int comp_mask; };
struct ibv_parent_domain_init_attr {
  ibv_pd* pd;
  ibv_td* td;
  unsigned int comp_mask;
};
static inline ibv_td* ibv_alloc_td(ibv_context*, ibv_td_init_attr*) {
  errno = ENOTSUP;
  return nullptr;
}
static inline ibv_pd* ibv_alloc_parent_domain(ibv_context*, ibv_parent_domain_init_attr*) {
  errno = ENOTSUP;
  return nullptr;
}
static inline int ibv_dealloc_td(ibv_td*) { return ENOTSUP; }
// The same inspected OFED headers also predate standard MR prefetch advice and
// implicit ODP. These modes are explicitly disabled; reject accidental use.
#define IBV_ODP_SUPPORT_IMPLICIT 0
#define IBV_ODP_SUPPORT_SRQ_RECV 0
enum ibv_advise_mr_advice {
  IBV_ADVISE_MR_ADVICE_PREFETCH,
  IBV_ADVISE_MR_ADVICE_PREFETCH_WRITE,
  IBV_ADVISE_MR_ADVICE_PREFETCH_NO_FAULT
};
static inline int ibv_advise_mr(ibv_pd*, ibv_advise_mr_advice, unsigned int,
                                ibv_sge*, unsigned int) { return ENOTSUP; }
#endif
