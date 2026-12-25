# Public maintainer, contact and ownership research (not sent)

**Prepared:** 25 December 2026. **Status:** desk research only; no issue, PR, email, direct message or social post was sent. This is not legal advice. Public profile/package metadata can change and is not an authoritative list of current employees or decision-makers.

## 1. OpenAI Agents SDK repositories

| Item | `openai/openai-agents-js` | `openai/openai-agents-python` |
| --- | --- | --- |
| Legal/repository owner | OpenAI (`github.com/openai` org; MIT licence; package author `OpenAI <support@openai.com>`) | OpenAI (`github.com/openai` org; MIT licence; PyPI author `OpenAI <support@openai.com>`) |
| Code ownership handle | `* @openai/sdks-team` in `.github/CODEOWNERS` | `* @seratch @rm-openai @openai/sdks-team` in `.github/CODEOWNERS` |
| Public contribution route | GitHub Issues; **PRs are limited to collaborators; non-collaborators are explicitly asked to open an issue instead** (`CONTRIBUTING.md`) | GitHub Issues; same collaborator-only PR policy and issue-first guidance (`CONTRIBUTING.md`) |
| Public discussion feature | GitHub Discussions not enabled (`has_discussions: false`) | GitHub Discussions not enabled (`has_discussions: false`) |
| Security/private route | OpenAI Coordinated Vulnerability Disclosure policy / `cdn.openai.com/security.txt`; never a public issue/PR (`SECURITY.md`) | Same private route (`SECURITY.md`) |
| Recent public commit authors (sample of latest 100 commits via GitHub API) | `seratch` (77), `markstuart-oai` (11), bot accounts plus `marcuswood-oai`, `jbeckwith-oai` | `seratch` (67), `markstuart-oai` (22), bots plus `marcuswood-oai` |
| Package registry maintainers/role accounts | npm `@openai/agents` has a large OpenAI maintainer list including `openai-publisher`, `seratch-openai`, `jbeckwith-oai`; metadata author `OpenAI <support@openai.com>` | PyPI `openai-agents` lists author/email `OpenAI <support@openai.com>` and repository URL |

### Likely public maintainer contacts (for addressing a public issue, not unsolicited private contact)

- **`@openai/sdks-team`** — CODEOWNERS team handle for **both** repositories; public membership is not visible without GitHub org authentication. This is the most appropriate team-level address.
- **Kazuhiro Sera (`@seratch`)** — public GitHub profile lists OpenAI and “Developer Experience at OpenAI”; Python CODEOWNERS; most frequent author in the sampled recent commits of both repositories.
- **Rohan Mehta (`@rm-openai`)** — Python CODEOWNERS handle; public profile lists `@openai`.
- **Mark Stuart (`@markstuart-oai`)** — recent commit author in both repositories and a Python release author; public profile lists OpenAI.
- **Justin Beckwith (`@jbeckwith-oai`)** — recent JS commit author; public profile lists OpenAI; listed npm maintainer.
- **Marcus Wood (`@marcuswood-oai`)** — recent commit author in both sampled histories (public profile does not state an employer).

**Preferred route:** open one concise public GitHub issue on the relevant repository addressed to `@openai/sdks-team` / maintainers, respecting `CONTRIBUTING.md` (issue, not a cold PR). Do not use private email/DMs scraped from package metadata. For any security issue, use OpenAI's private CVD route instead. A pilot proposal should make clear it is an independent, unofficial experiment and requires no official publication change or secrets.

### Draft issue / pilot proposal (not sent)

**Title:** `[Discussion/proposal] Independent Nift publication parity experiment — read-only parallel CI pilot?`

**Body:**

> Hi maintainers — I ran an independent, unofficial experiment migrating the Agents SDK documentation to Nift v4.20.0 while keeping this repository's pinned source and docs authoritative. This is not an OpenAI-endorsed project, and I am not asking to replace your current documentation deployment.
>
> The experiment publishes the same route inventory as the pinned upstream build, compares TypeScript API output at symbol/signature level against TypeDoc's reflection model and the published HTML, and compares Python reference output with mkdocstrings. Reports include explicit limitations (for example, presentation differences, one historical Python heading-ID gap, and non-English API pages that are verified structurally rather than object-by-object). No benchmark result is presented as an OpenAI-runner or production-hosting measurement.
>
> I have drafted a non-authoritative GitHub Actions pilot that would run beside your existing docs job, install a checksum-pinned Nift binary, build only as `contents: read`, run the verification gate, and upload a preview artifact without touching official Pages output. The workflow has not been run on a GitHub-hosted runner; its cost is unmeasured.
>
> Would a read-only parallel pilot on a test branch (or a small issue-only review of the verification method) be useful to the maintainers? I can adapt it to your workflow conventions; I will not open a PR here unless invited, given the repository's collaborator-only PR policy. If this is not a priority, please feel free to close or ignore this issue.
>
> Repositories/reports: `nift-experiments/openai-agents-js` and `nift-experiments/openai-agents-python` (independent organisation; no OpenAI affiliation). Draft workflow: `examples/github-actions/nift-parallel-docs.yml`; procedure: `investigation/CI-PILOT.md`.

*Use only after a maintainer has not already declined such proposals; do not repost the same issue in multiple repos at once. No outreach is authorised by this document.*

## 2. Reusable client/maintainer identification methodology

1. **Name the question narrowly.** Distinguish legal owner, repository owner, code owner, release approver, day-to-day committer, package publisher and support channel; one person/team may hold several roles.
2. **Prefer primary public records.** Repository metadata, `CODEOWNERS`, `CONTRIBUTING.md`, `SECURITY.md`, release author/history, package registry metadata (`author`, `maintainers`, `repository`), organisation/profile pages, and official corporate/government governance pages. Record URLs and access date. Treat scraped email addresses as public data but not as consent to contact; prefer role addresses and public issue/security channels.
3. **Separate evidence from inference.** A commit author is a contributor, not necessarily a decision-maker; a CODEOWNERS team is an ownership route, not proof of individual membership; a package maintainer list can include automation or shared role accounts.
4. **Check policy before proposing a workflow.** Read contribution rules (here: issue-only for non-collaborators; no public security reports; Discussions disabled) and avoid contacting named people privately or creating unsolicited PRs.
5. **Resolve legal entity/governance for ownership questions.** For companies use official terms/about pages, SEC/Companies House/state filings and tax/charity filings where applicable. For public institutions use charter/statute, official legal-history pages and governance boards; distinguish a legal entity from brands, subsidiaries, museums, revenue arms and domains.
6. **Record an evidence table** (`field`, `claim`, `source URL`, `source type`, `access date`, `confidence`, `what it does not prove`) and keep raw API/registry responses where permitted. Avoid copying personal data beyond the public role evidence needed.
7. **Check for conflicts/aliases** (team handles vs user handles, renamed packages, institutional units). Report uncertainty and re-check before any outreach.
8. **Document contact limits:** no bulk outreach, no personal contact details, no pressure, one respectful public issue/channel, clear opt-out, and security vulnerabilities only through the published private process.

## 3. Smithsonian ownership research (methodology worked example)

**Question:** Who legally owns/governs the Smithsonian Institution, and how does that map to its websites/museums?

- The Smithsonian Institution was established by an Act of Congress in 1846 as an **independent federal trust instrumentality** (a unique public-private partnership), not an executive-branch agency and not a conventional private company. It is recognised by the IRS as a **501(c)(3) tax-exempt educational organisation** and files Form 990. [Smithsonian Office of General Counsel, Legal History](https://www.si.edu/ogc/legalhistory); [Smithsonian, Our Organization](https://www.si.edu/about/organization)
- Administration is vested in a **Board of Regents**: the Chief Justice, the Vice President, three Senators, three House members and nine citizen Regents (17 total); the Board appoints the Secretary, who leads day-to-day operations. [Smithsonian, Our Organization](https://www.si.edu/about/organization); [20 U.S.C. §§ 41–44](https://uscode.house.gov/us/usc/t20/chapter3-subchapterI.html); [Congressional Research Service IF12718](https://www.congress.gov/crs-product/IF12718)
- The Smithsonian receives congressional appropriations plus “trust funds” from gifts, revenue-generating activities and investments. The Smithsonian, Smithsonian Enterprises and constituent museums/units are **one legal entity**; museums and units (including Smithsonian Enterprises) have no separate independent legal status, although individual units may have boards of overseers. [Smithsonian Office of General Counsel, Legal History](https://www.si.edu/ogc/legalhistory)
- **Practical conclusion:** for ownership/contact questions, the legal/governance owner is the Smithsonian Institution (Board of Regents/Secretary), while `si.edu` sites and individual museums are institutional communications surfaces—do not infer separate company ownership from a museum brand or hostname. Verify the specific site/page contact and terms before outreach; do not contact named staff privately.
- **Limits:** this establishes public-law governance/ownership character, not title to any particular object, image, trademark or domain; those require collection/rights records or legal review. Access to si.edu pages was checked via public search results because direct automated requests returned HTTP 403; official URLs are cited rather than copied content.

## 4. Source snapshot

Machine-readable profile/repository/package metadata and access timestamps are recorded in `maintainer-research-evidence.json` alongside this note.
