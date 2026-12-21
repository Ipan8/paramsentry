# ParamSentry — Checkpoint #2 Working Prototype (paste-ready for HackQuest)

## Project name
ParamSentry

## Track
Track 2 — Developer Tools & Infrastructure ($3,000 pool)

## One-line description
A governance-change sentinel for Bittensor subnet operators: snapshot subnet
hyperparameters live, diff them, and get severity-classified alerts with
plain-English operator impact before a rule change hurts your miner/validator.

## Repository
https://github.com/Ipan8/paramsentry
(MIT, zero dependencies, Python 3.10+)

## Demo
Run `./demo.sh` in the repo (2-minute tour: live snapshot → audit → diff → tests).
Demo video: [paste video link here if the form requires one]

---

## 1. Overview

Subnet owners can change a subnet's hyperparameters at any time — turn
commit-reveal off, shrink the immunity period, change the tempo, close
registration, move emission splits. Miners and validators usually find out
after the fact, when their scores, deregistration risk, or weight-setting
cadence have already changed. Dashboards show current values; nobody tells an
operator **what changed, how bad it is, and what to do about it**.

ParamSentry is a read-only sentinel for the subnets you actually operate on:

1. **Snapshot** — fetch live hyperparameters (45 fields/subnet) from the free
   Taoswap API (no key, no account), content-hashed with sha256.
2. **Diff** — compare two snapshots; every change is classified
   critical/high/medium/low with a plain-English operator-impact explanation.
   Exit codes (0 clean / 1 changes / 2 high+) make it a cron/CI gate.
3. **Audit** — cross-field invariants no single field shows: immunity period
   vs. commit-reveal reveal lag (the misconfiguration the official Bittensor
   docs warn about), weights rate limit vs. tempo, inverted alpha bounds,
   emission splits that don't sum to 1, commit-reveal off, closed registration.

It never signs, never touches a wallet, never needs TAO.

**Why this is different:** monitoring dashboards show state, weight pre-flight
tools validate one validator's vector, static audits grade a subnet at one
block. ParamSentry reports *governance change over time* for your watchlist,
with severity and impact, designed to run unattended on cron/CI.

## 2. Working prototype evidence (21 Dec 2026)

Live run against `api.taoswap.org/v2/subnets/{netuid}/` (free, no API key):

- Snapshotted 5 subnets live — SN1 Apex, SN8 Vanta, SN9 iota, SN19
  blockmachine, SN64 Chutes — 45 hyperparameters each, sha256 content hashes
  (`evidence/live-snapshot-20261221.json` in repo).
- Live audit findings (`evidence/live-audit-20261221.md`): commit-reveal OFF
  on SN9, SN19 and SN64 (validator weights public and copyable);
  SN1 `weights_rate_limit=100 > tempo=99`; SN19 tempo 7200 blocks (~24h/epoch).
- Diff engine demonstrated on a clearly-labelled **synthetic** mutation of
  that live snapshot (`evidence/synthetic-diff-demo.md`): commit-reveal
  turned off → CRITICAL, tempo change → HIGH, immunity shortened → HIGH,
  exit code 2.
- 12 offline unit tests pass (`python3 -m unittest discover -s tests -v`):
  audit invariants, diff classification, severity ordering, hash stability.

## 3. How to run

```bash
git clone https://github.com/Ipan8/paramsentry && cd paramsentry
python3 paramsentry.py snapshot --netuids 1,8,9,19,64 --out snap.json
python3 paramsentry.py audit snap.json --md
python3 paramsentry.py diff examples/live-snapshot.json examples/synthetic-mutated-snapshot.json --md
python3 -m unittest discover -s tests -v
```

## 4. Disclosure

Fresh codebase built during the hackathon window (started 21 Dec 2026, late
entry — Checkpoint #1 proposal was missed; this is the Checkpoint #2 working
prototype). No pre-existing code, nothing reused from other projects. The
synthetic diff example is labelled synthetic in-repo; all audit findings above
are from live API data.

## 5. Known limits (plainly)

- Data source is the Taoswap indexer API, not direct chain reads yet. Final
  phase adds a Subtensor RPC cross-check at a pinned block so alerts don't
  depend on one API.
- Severity classification is opinionated and documented in code
  (`FIELD_IMPACT`); per-field overrides are roadmap work.
- CLI only at checkpoint: no hosted UI or webhook/Telegram alert delivery yet.

## 6. Roadmap to final (19 Jan 2027)

- Direct Subtensor RPC verification path (`SubnetInfoRuntimeApi`, pinned block).
- Watch daemon + webhook/Telegram alerts, per-field severity overrides.
- Historical hyperparameter-change backfill + public change feed.
- Demo video and hosted read-only report page.

## 7. Checkpoint #2 deliverables map

1. Project overview & track: Section 1, Track 2.
2. GitHub repository & working prototype: https://github.com/Ipan8/paramsentry
   (live snapshot/audit evidence + 12 passing tests in repo).
3. Demo: `./demo.sh` 2-minute tour; video link above if required.
4. Testnet NetUID: not applicable (Track 2, no subnet deployment).
5. Short pitch: miners/validators are blindsided by subnet rule changes;
   ParamSentry is the alert layer for subnet governance — free, read-only,
   zero-dependency, cron/CI-native. Target users: subnet miners, validators,
   and owners who want their operators warned before a change bites.
