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
