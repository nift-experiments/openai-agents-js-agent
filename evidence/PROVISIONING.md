# Linode provisioning investigation and infrastructure

## Previous limitation and findings

During the ACL Anthology experiment, larger instances could not be provisioned. This campaign inspected the exact Linode v4 API response and account/region state before selecting hardware.

- API instance list at start: no existing Linodes (`GET /linode/instances` → `[]`).
- Region availability for `ap-southeast` (Sydney) reported `g6-dedicated-8: true`, `g6-dedicated-16: true`, `g6-standard-8: true`, `g6-standard-16: true`, `g6-standard-6: true`, `g7-highmem-1: true`, `g7-highmem-4: true`.
- Provisioning attempts with `g6-dedicated-8`, `g6-dedicated-16`, `g6-standard-8`, `g6-standard-16` (Sydney) and `g6-dedicated-8` (Melbourne) returned:
  - Sydney plans: HTTP 400 `{"errors":[{"reason":"A limit on your account is preventing the deployment of the selected Linode plan. To request access to the plan, please contact Support and provide the Linode plan name."}]}`
  - Melbourne: `Resource creation in this region is currently restricted. Please select another region.`
- Since region availability is true while the API returns an account plan-limit error, this is an **account plan entitlement limit**, not Sydney capacity or a stale CLI token (the same token successfully created/listed/deleted probes and the final instance). The CLI version warning (API 4.242 vs CLI 4.229.1) did not affect authenticated API calls.
- Allowed 16 GiB probe: `g6-standard-6` (6 vCPU, 16 GiB, 320 GB SSD) succeeded; `g7-highmem-1` (24 GiB, 2 vCPU, 20 GB disk) also succeeded but was unsuitable for build storage; `g7-highmem-4` was denied. Earlier 8 GiB experiments therefore used `g6-dedicated-4`, the largest permitted dedicated plan under this account entitlement; the 16 GiB limit was not permanent but an account plan restriction on the larger dedicated/high-memory classes.
- Selected final instance: `g6-standard-6` in `ap-southeast` (Sydney), 6 shared vCPU, 16 GiB RAM, 320 GB SSD, Ubuntu 24.04.5 LTS; price $0.144/hour ($96/month list). Shared CPU rather than dedicated is the documented deviation required by the account plan limit; all benchmarks were sequential on this single identical host. No artificially memory-constrained build was run.
- Created: 2026-12-23T14:29:02Z; deleted after evidence retention (see final campaign report). All probe instances and the campaign instance were deleted; the final campaign report records the deletion timestamp and cost estimate.

## Round-two hosts

- `nift-openai-docs-r2`: Linode g6-standard-6, Sydney (`ap-southeast`), created 2026-12-23T17:03:29Z, used for baseline rebuilds, repeated benchmarks, browser/axe, dev/HMR, nginx/wrk/Lighthouse and evidence retention; deleted after retrieval (see campaign report for deletion timestamp and cost).
- `nift-openai-docs-r2b`: Linode g6-standard-2 (2 vCPU, 4 GiB), created 2026-12-23T18:17:09Z, isolated cross-machine portability target at `/root/ported/repos`; deleted after result retrieval. No account-plan failures occurred for the selected sizes; Nift v4.20.0 binary copied unmodified and verified (`nift --version`).
- All measurements sequential on one host at a time; no Nift core changes; credentials never exposed.
## Certification campaign hosts (2026-12-24)

The final certification campaign used two Linode `g6-standard-6` instances in Sydney (`ap-southeast`): primary `nift-openai-docs-cert` (id 114663895, created 2026-12-24T08:44:02Z, deleted 2026-12-24T13:54:46Z) for sequential publication benchmarks, semantic/anchor verification and differential tests; and isolated secondary `nift-openai-docs-serve` (id 114673378, created 2026-12-24T11:17:05Z, deleted 2026-12-24T13:54:55Z) for serving, browser/axe, Lighthouse, search, portability, upstream optimisation and concurrent scripted task suites. Dedicated-CPU plan requests were denied by account plan entitlement; `g6-standard-6` was used consistently for comparative publication measurements. Both hosts were deleted; the Linode API instance list returned `[]` immediately afterward. Estimated list cost 7.81 host-hours × $0.144/h = ~$1.12 (invoice authoritative; see `evidence/certification/cleanup.json`). Earlier round-two host notes above are historical and do not refer to the final certification campaign. Task-suite tooling timings were collected with four repository suites running concurrently on the secondary host and are indicative rather than isolated-run timings.
