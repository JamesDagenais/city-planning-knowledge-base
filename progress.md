# Progress tracker

**Goal:** everything in `plan.md`, Fri Dec 4 → Thu Dec 10 2026, ~5–6 hours a day.

**Rules:**
- Tick a box only when its check has actually passed, not when the code merely exists.
- Commit and push at the end of every day. The 9:00 check-in reads this file and the git log on GitHub, so unpushed work counts as not done.
- Add one line to the daily log each evening.

## Before Day 1 (Thu Dec 3)
- [x] `service/main.py` health endpoint returns 503 when the DB is missing or unreachable
- [x] `service/Dockerfile` builds and runs
- [x] Compose stack scaffolded (`docker-compose.yml`, `.env.example`, `db/init/001_extensions.sql`)

## Day 1 (Fri Dec 4): finish Phase 0, then Phase 1 data
- [x] `docker compose up -d --build` starts all four services, and `/health` returns 200
- [x] `\dx` lists the `vector` extension
- [x] An n8n HTTP node gets 200 from `http://kb-service:8000/health`
- [x] API keys are in `.env`: Anthropic, plus an embeddings provider (Voyage or OpenAI)
- [x] `data/facts.yaml` is written
- [x] About 60 docs are generated in `data/docs/`, with the seeded edge cases, and each has been skimmed
- [x] Explain note: `docs/notes/phase-0.md`

## Day 2 (Sat Dec 5): Phase 1 test data, then Phase 2 ingestion
- [x] `data/golden_questions.yaml` has about 60 questions, including ~10 unanswerable and ~8 permission traps
- [x] `data/permission_matrix.yaml` is written
- [x] `data/rfp/` holds the RFP, its addenda, 5 proposals and `bid_ground_truth.yaml`
- [x] Ingestion is built: `documents` and `chunks` schema, parser, chunker, embedder, `/ingest`, bulk-load CLI
- [x] Ingestion checks pass: 10 random chunks make sense on their own, the setback query returns setback sections, and re-ingesting creates no duplicates
- [x] Explain notes: phase-1, phase-2

## Day 3 (Sun Dec 6): Phase 3 retrieval, then Phase 4 answers
- [x] `/retrieve` does hybrid search (vector, keyword, RRF), filters by permissions and current version, and connects as a limited app role with RLS on
- [x] hit@5 is recorded for vector-only and for hybrid
- [x] The permission matrix at the retrieval layer shows 0 leaks
- [x] `/answer` returns citations and the disclaimer, the sufficiency gate abstains when it should, and `/verify` works
- [x] 20 golden answers have been read, and the unanswerable ones abstain
- [ ] Explain notes: phase-3, phase-4

## Day 4 (Mon Dec 7): Phase 5 n8n
- [ ] Sub-workflows are built: resolve_user, log_run, request_approval, on_error
- [ ] WF1 intake works: an upload gets a Slack approval and is then indexed
- [ ] WF2a works: Slack staff Q&A through a cloudflared tunnel (with the Slack signing secret), and 👍/👎 lands in `feedback`
- [x] WF2b works: public chat with clearance hard-coded to 0
- [ ] Stopping kb-service mid-run makes the error workflow send an alert
- [ ] Workflows are exported to `n8n/`, with all keys removed
- [ ] Explain note: phase-5

## Day 5 (Tue Dec 8): Phase 6 evals, then Phase 7 guardrails
- [ ] `evals/run_eval.py` writes `eval_results`, and the baseline is recorded
- [ ] At least 2 before/after experiments are documented
- [ ] Guardrails are in place: injection defenses, the hidden-text detector, Presidio on intake, the append-only `audit_log`, the Slack audience rule, the disclaimer and a rate limit
- [ ] The red-team suite passes: 0 leaks, 0 injections followed, no PII in public answers
- [ ] Explain notes: phase-6, phase-7

## Day 6 (Wed Dec 9): Phase 8 bid review, plus WF4 if time allows
- [ ] WF3 MVP works: receipt (on-time check, hidden-text scan, separate scope per proposal), responsiveness check, criterion briefs, packet and gate G1
- [ ] Issue recall against `bid_ground_truth.yaml` is recorded, and Vendor E's injection is flagged and not obeyed
- [ ] Stretch: G2 attestation grants group access, plus the scoring form, G3 award and reclassification
- [ ] Stretch: WF4 nightly eval and knowledge-gap digest
- [ ] Explain note: phase-8

## Day 7 (Thu Dec 10): Phase 9 dashboard, then Phase 10 presentation
- [ ] The Metabase dashboard shows usage, quality, safety, cost, performance and ROI, every number computed from tables
- [ ] Written docs are done: the two-layer README, `ai-champion-guide.md`, a case study with labeled ROI assumptions, and the governance page
- [ ] The 3–4 minute demo video is recorded
- [ ] A clean clone with only `.env` filled in runs the whole stack with `docker compose up`

## If you fall behind, cut in this order
1. WF4, the nightly eval and digest
2. The WF3 stretch work: G2, G3 and scoring
3. Experiments beyond the first two
4. Slack: use n8n chat for staff too
5. Corpus size: shrink from ~60 to ~30 docs, keeping every seeded edge case

Never cut the permission-leak tests, the eval baseline, the red-team suite or the WF3 MVP.

## Daily log
<!-- One line per day: date: hours: what landed: blockers -->
- Dec 3: Phase 0 service + Dockerfile done; style switched to scaffolding; compose stack scaffolded
- Dec 4: Phase 1 started, data created
- Dec 6: Phase 1 done. Data tests created and tested. Phase 2 done, data ingested, ingestion checks pass.
- Dec 7: Phase 3 retrieval built and measured: hit@5 100% vector-only, 97.8% hybrid, 0 leaks
- Dec 31: Phase 4 done on Opus 5.6: /answer and /verify work, 20 golden answers read. Q045 answer key corrected (public hearing advice is a valid answer), then passed
- Dec 31 (cont.): Phase 5 started. Public chat (WF2b) live and tested; shared ask_kb, log_run, on_error, resolve_user built. Slack Q&A (WF2a) built, tested only with simulated events. Next: finish Slack app setup from step 2 (tokens in .env, `./n8n/import.sh`, `docker compose --profile slack up -d`, tunnel URL into Event Subscriptions, `slack_id` for a persona), then test in Slack
