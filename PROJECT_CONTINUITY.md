> آخرین گزارش معتبر: [تست و اصلاح نسخه اول](docs/handoffs/2026-10-21-v1-qa-finalization.md) — وضعیت QA، نه تأیید انتشار.

> آخرین ادامهٔ کار: [مدیریت مستقل مسابقه و ثبت حضور توسط مرکز](docs/handoffs/2026-10-21-tournament-workspace.md) — نصب QA و آزمون PostgreSQL/مرورگر در انتظار است.

> **DISPUTE ADMIN FOLLOW-UP — 2026-10-21:** Read [operator admin checkpoint](docs/handoffs/2026-10-21-dispute-admin.md). Admin command form added; PostgreSQL/real-case acceptance pending. No real decision executed.

> **2026-10-21 ACTIONS / DISPUTE FOLLOW-UP:** Read [current follow-up](docs/handoffs/2026-10-21-actions-dispute-followup.md). Typed match actions and dispute entry implemented; real PostgreSQL/manual acceptance pending. Kavenegar/B99 unchanged.

> **2026-10-21 SOURCE RECONCILIATION:** Read [source checkpoint](docs/handoffs/2026-10-21-source-reconciliation.md). Uploaded Windows changes are preserved on `sync/local-qa-20261021`; draft review and runtime acceptance remain pending. Do not overwrite the original Windows tree.

# TURNOMENT — BACKEND PROJECT CONTINUITY CHECKPOINT

> **MANDATORY FIRST READ FOR EVERY CHAT / AGENT / SESSION**

## 0. B00 final-backend execution override — 2026-10-10

This section supersedes older “current truth / next phase” sequencing statements for the active final-backend execution wave.

- Tracking Issue: `#45`
- Backend B00 START_SHA: `46b3f47b38068675ed8a0941a871438e51abd6a2`
- B00 branch: `phase/b00-final-backend-execution-lock-20261010`
- Frozen final frontend contract SHA: `1668109bae5ec7abb5e022e5857ffa65cc131501`
- B00 merged execution baseline: `c3186ab98cf00e7d7575d301134f9cd29d1dd54f`
- B00 post-main gate `38066482086`: PASS on Python 3.12 / 3.14.
- Child Issues `#47-#56` and ten child branches are prepared.
- Execution mode: ten bounded backend workstreams + mother/integration acceptance.
- P00 and P01 remain preserved foundations.
- Financial execution is explicitly deferred: no payment gateway, wallet, ledger money movement, refund execution, prize payout, center settlement, betting/wagering or real payment URLs.
- Paid registration remains pending; end-to-end backend acceptance uses free tournaments.
- The authoritative execution plan is `docs/B00_FINAL_BACKEND_EXECUTION_LOCK.md`.
- Copy-ready worker prompts are `docs/B00_TEN_CHAT_PROMPTS.md`.

B00 is terminally locked as an execution plan; it is not a claim that runtime domains are implemented.

Last checkpoint update: `2026-09-12`

## 1. Continuation law

Every backend chat/agent MUST:
1. read this file and `PHASE_COMPLETION_PROTOCOL.md`;
2. verify exact current `main` before mutation;
3. read `docs/PHASE_REGISTRY.md` before starting/reordering a backend phase;
4. use a dedicated branch/Issue/PR;
5. never claim DONE from chat memory;
6. keep cross-repo frontend contracts explicit without pretending planned APIs are live;
7. preserve exact SHA/CI/PR/Issue evidence;
8. obey `docs/ENGINEERING_RULES.md`, including explicit public-endpoint permission/authentication policy under the authenticated global default;
9. keep docs-only alignment work out of Python/models/migrations/serializers/views/URLs/settings/dependencies/workflows/phase-registry;
10. keep runtime phase order authoritative even when frontend architecture is frozen first.

## 2. Current backend truth

Repository: `sajadkhavas/turnoment-backend`

Current live backend `main` / F23 documentation-alignment START_SHA:

`215fae68d8003b8df6c034b228d1121d96b0be18`

P00 and P01 remain terminally frozen.

Backend NEXT remains exactly:

`P02 — Games / Catalog Foundation`

The backend phase registry remains authoritative. Cross-repo documentation alignment MUST NOT reorder runtime work.

Current runtime truth remains exactly:

`FRONTEND MOCK / BACKEND PENDING`

## 3. Accepted documentation alignments

F19 Public Gaming Center Discovery is terminal: Issue #35 CLOSED / COMPLETED; PR #36 MERGED; backend main `b6421e1e76e846c89d799fe4860bc11c8242f2f8`; PR-context Backend Quality Gate `34641469931` and post-main `34641761119` PASS on Python 3.12 / 3.14.

F20 Public Gaming Center Detail is terminal: Issue #37 CLOSED / COMPLETED; PR #38 MERGED; backend main `e8e48061cba201b3a12ac534ef97f22565bea5a3`; PR-context gate `34653701760` and post-main `34653883656` PASS on Python 3.12 / 3.14.

F21 Public Player Ranking is terminal documentation alignment: Issue #39 CLOSED / COMPLETED; PR #40 MERGED; backend main `44f18e462f63c625bc02e07ef93c15f1c385dcd0`; PR-context Backend Quality Gate `34658090539` and post-main `34658179049` PASS on Python 3.12 / 3.14.

F22 Public Player Profile is terminal documentation alignment: Issue #41 CLOSED / COMPLETED; PR #42 MERGED; exact docs head `be805235925af8b70a6e8d183e5f8f363dd7c9cb`; backend merge/main `215fae68d8003b8df6c034b228d1121d96b0be18`; exact-head `34688994229`, PR-context `34689064802`, and post-main `34689119713` all PASS on Python 3.12 / 3.14.

None of these alignments added owning runtime-domain implementation or reordered backend phases.

## 4. Active cross-repo alignment — F23 Host Application

Frontend repository: `sajadkhavas/turnoment`.

Frontend route:

`/host`

Frontend F23 START_SHA:

`e1aa1667f3c70a9e00d9664b1e20d3019587cab0`

Frontend exact accepted source checkpoint used for this alignment:

`e70de8ee4acc20014da6a0d10a4343ea26f3e1de`

Frontend tracking Issue:

`sajadkhavas/turnoment#104`

Backend tracking Issue:

`#43`

Backend docs branch:

`phase/f23-host-application-contract-docs`

Contract source:

`docs/F23_HOST_APPLICATION_CONTRACT.md`

Status:

`IN PROGRESS — DOCUMENTATION ALIGNMENT ONLY`

Frontend-reserved target endpoint:

`POST /api/v1/host-applications/`

This alignment is documentation-only. Python, models, migrations, serializers, views, URLs, settings, dependencies, workflows and `docs/PHASE_REGISTRY.md` are forbidden from changing here.

## 5. F23 frontend contract checkpoint

The accepted F23 frontend source has exact-head evidence before backend documentation mutation:
- focused F23 run `34702167115` — PASS;
- focused artifact `10300084668` — digest `sha256:d1de24c54a127f66cc097d05e0ef17e9cc631ec61aa3e687421bc782bb8c87d3`;
- Full Frontend Quality Gate `34702167120` — PASS;
- Full browser-QA artifact `10300094875` — digest `sha256:363f125ae1c2e476383ad660ab7fca3ef3094f23a0a6916c55e1837eed02c649`.

Frontend request fields are `venueName`, `managerName`, `phone`, `city`, `area`, `stationCount`, `games`, and nullable `description`. Persian/Arabic digits and Iranian mobile input are normalized before the typed request boundary. Production has no fixture fallback.

Frontend success requires a runtime-validated v1 receipt containing `schemaVersion=1`, server-issued `applicationId`, `state=received`, and offset-aware `submittedAt`.

## 6. Public write authentication / CSRF boundary

Current backend global DRF defaults use `SessionAuthentication` and `IsAuthenticated`.

F23 is intentionally a public acquisition form. A future runtime implementation must explicitly declare both:
- `permission_classes = [AllowAny]`;
- an authentication policy that does not accidentally inherit session-authenticated CSRF behavior for this anonymous public create endpoint.

The accepted documentation target is a session-independent public submission endpoint, for example an empty per-view authentication class list together with explicit `AllowAny`. This keeps a logged-in browser from being treated differently from an anonymous browser solely because a session cookie is present.

This documentation decision does not implement the endpoint and does not weaken authentication defaults elsewhere.

## 7. F23 validation / abuse / privacy ownership

Future backend authority includes:
- request validation and normalization at the API boundary;
- authoritative application identity, receipt state and submission timestamp;
- persistence and duplicate/idempotency policy;
- rate-limit/abuse controls;
- access controls for stored application PII;
- retention/deletion policy when the owning runtime phase is implemented.

DRF throttling may be used as one policy layer, but must not be described as complete brute-force or denial-of-service protection.

No public list/detail/read endpoint is implied by F23. The public API only reserves creation of an application receipt.

Frontend validation remains defense in depth and must not replace backend validation.

## 8. Official DRF decisions reviewed for F23

Current official Django REST framework guidance reviewed before this documentation mutation:
- Permissions: https://www.django-rest-framework.org/api-guide/permissions/ — `AllowAny` explicitly communicates unrestricted public access; permissions are separate from authentication.
- Authentication: https://www.django-rest-framework.org/api-guide/authentication/ — authentication policy is independently configurable per view.
- Settings: https://www.django-rest-framework.org/api-guide/settings/ — authentication and permission defaults are separate API policies.
- AJAX / CSRF / CORS: https://www.django-rest-framework.org/topics/ajax-csrf-cors/ — JavaScript clients using session authentication must account for CSRF behavior.
- Serializers: https://www.django-rest-framework.org/api-guide/serializers/ — request deserialization/validation belongs at the serializer boundary.
- Throttling: https://www.django-rest-framework.org/api-guide/throttling/ — throttles control request rate/policy and are not a complete security or DoS defense.

Applied decision: the future F23 public create route must be explicit about both permission and authentication policy; server-side validation and abuse controls remain authoritative; no runtime code is authorized in this alignment.

## 9. F23 documentation-alignment acceptance chain

Required chain:
1. commit exactly `PROJECT_CONTINUITY.md` and `docs/F23_HOST_APPLICATION_CONTRACT.md` from backend START `215fae68d8003b8df6c034b228d1121d96b0be18`;
2. verify ahead 1 / behind 0 / exactly one commit / exactly two Markdown files;
3. require Backend Quality Gate PASS on Python 3.12 and 3.14;
4. open docs PR without auto-closing Issue #43;
5. require PR-context Backend Quality Gate PASS;
6. require mergeable=true, unresolved review threads=0 and exact pre-merge backend-main lock;
7. merge with expected-head lock;
8. require post-main Backend Quality Gate PASS;
9. reverify exact live backend main;
10. record terminal documentation-alignment evidence in Issue #43 and close completed;
11. keep Backend NEXT exactly `P02 — Games / Catalog Foundation`;
12. keep runtime truth `FRONTEND MOCK / BACKEND PENDING` until an owning runtime phase actually ships the endpoint.


## 2026-10-21 — Organizer finance and center panel
See `docs/handoffs/2026-10-21-organizer-finance.md` for the authorized 10% capacity-based organizer fee, private prize receipts, operator review, center UI, validation and remaining work. Online gateway and full tournament bracket progression are not complete. Apply source package and pass PostgreSQL/local browser acceptance before merging.


## 2026-10-21 — Resumed integration checkpoint
Current continuation: `docs/handoffs/2026-10-21-integration-runtime-followup.md` (Exact NEXT). Organizer finance/center UI, real elimination brackets/B08 results/podium, team commands and frontend check-in are implemented. 83 SQLite tests and frontend quality passed; PostgreSQL/Windows browser acceptance still pending. Use Turnoment-Organizer-Update safe installer and gated verification before reviewing merge. Earlier organizer-finance handoff is historical; this follow-up supersedes its remaining-bracket/team/check-in list. No server, seed, worker or GitHub publication occurred.


## 2026-10-24 — Moderated center and player photos
See [secure photo handoff](docs/handoffs/2026-10-24-moderated-photos.md). Exact NEXT: install source package, run Verify-Local.ps1 -ApplyQaMigrations, then verify owner / independent operator / normal player flows in browser. PostgreSQL and browser verification remain pending locally.


## 2026-10-25 — Admin operations and release readiness
See [current handoff and Exact NEXT](docs/handoffs/2026-10-25-release-readiness.md). Previous photo package: user confirmed 215 PostgreSQL tests and migration PASS. This batch: admin-only photo/finance UI, private hosting status, container-derived local launcher, delivery retry and worker failure handling. New Windows/PostgreSQL/browser acceptance remains pending. Open policy-dependent features are explicitly listed; do not equate test PASS with a final release.


## 2026-11-03 — Resume and launch audit
Current handoff: [resume launch audit](docs/handoffs/2026-11-03-resume-launch-audit.md). User previously confirmed full Windows Release Verify and visible public gallery. Cover image diagnosis remains open. Live GitHub PR126/83 are still drafts at older heads. No actual gateway or Kavenegar sender found in current source. This batch adds clearer upload purpose, read-only QA snapshot and correct disabled-sender readiness. Exact NEXT: inspect Windows snapshot, reconcile code, browser acceptance, then target-specific server preparation.


Latest production preparation (2026-11-04): docs/handoffs/2026-11-04-production-preparation.md
Historical preparation note superseded below: server purchased; Windows automated verification passed; browser/provider/HTTPS acceptance remains pending.


## 2026-11-04 — Latest user-confirmed checkpoint
Current handoff: [local acceptance checkpoint](docs/handoffs/2026-11-04-local-acceptance-checkpoint.md). Windows full verification PASSED after POSIX-only test fix. Cover pending request approved by user; public card now displays image. DB/Redis/migrations/HTTP checks passed; no current published season. Target: tournomatch.ir, 94.184.45.76, Ubuntu 24, root, 2GB RAM; CPU unverified. ParsPack assigned hill.parspack.net and plateau.parspack.net; DNS propagation unverified. No server deployment or new GitHub push/merge. Exact NEXT: new four-player future QA tournament, inspect fee/10% commission/prizes before publishing, then complete browser lifecycle. Preserve existing dispute and records.


## 2026-11-04 — Tournomatch brand and server transition
Latest: docs/handoffs/2026-11-04-tournomatch-brand.md. Public brand is تورنو مچ / Tournomatch; remove legacy retailer SEO and unused commerce assets. Existing emblem retained with new code-rendered wordmark. User requests moving to server after this branding patch; prior Windows full verification passed. No deployment yet. Exact NEXT: install branding patch, inspect target host read-only, then deploy the consolidated source; provider acceptance remains open.


## 2026-11-04 — Server prerequisites confirmed by user
Latest host evidence: docs/handoffs/2026-11-04-server-prerequisites.md. Ubuntu24.04.5, 2 cores, 1.9GiB RAM, 45GB free, 2GiB swap; Python3.12.3, PG16, Redis PONG and nginx -t passed. DB/cache bind loopback only. Kernel reboot pending; app/HTTPS not deployed. Exact NEXT: transfer verified complete source to private new staging, install Node24 from verified official archive, then provision app and build.
