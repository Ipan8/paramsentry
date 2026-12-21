# ParamSentry — governance-change sentinel for Bittensor subnet operators

> Track 2 (Developer Tools & Infrastructure), 2026 Bittensor Global Hackathon (HackQuest).
> Checkpoint #2 working prototype, 21 Dec 2026. Fresh codebase built during the
> hackathon window; no pre-existing code. MIT license.

Subnet owners can change a subnet's hyperparameters at any time — turn
commit-reveal off, shrink the immunity period, change the tempo, close
registration, move emission splits. Miners and validators usually find out
after the fact, when their scores, deregistration risk, or weight-setting
cadence have already changed. Dashboards show the *current* values; nobody
tells an operator **what changed, how bad it is, and what to do about it**.

ParamSentry does exactly that:

1. **Snapshot** the live hyperparameters (45 fields per subnet) of the subnets
   you operate on, from the free Taoswap API — no key, no account.
2. **Diff** two snapshots and classify every change by operator impact
   (critical / high / medium / low), with a plain-English explanation.
   Exit codes (`0` clean, `1` changes, `2` high+) make it a cron/CI gate.
3. **Audit** cross-field invariants no single field shows: immunity period vs.
   commit-reveal reveal lag (the misconfiguration the official Bittensor docs
   warn about), weights rate limit vs. tempo, inverted alpha bounds, emission
   splits that don't sum to 1, commit-reveal off, closed registration.

Zero dependencies, Python 3.10+, read-only by design: it never signs, never
touches a wallet, never needs TAO.

## Quickstart (2 minutes)

```bash
git clone https://github.com/Ipan8/paramsentry && cd paramsentry

# 1. Live snapshot of a watchlist (free API, no key)
python3 paramsentry.py snapshot --netuids 1,8,9,19,64 --out snap.json

# 2. Audit the current configuration
python3 paramsentry.py audit snap.json --md

# 3. Diff two snapshots (here: live vs. a clearly-labelled synthetic mutation)
python3 paramsentry.py diff examples/live-snapshot.json examples/synthetic-mutated-snapshot.json --md
echo "exit=$?"   # 2 = high/critical governance change

# Tests (12, offline)
python3 -m unittest discover -s tests -v
```

Or run `./demo.sh` for the whole tour.

## Live evidence (21 Dec 2026)

Real output from `evidence/live-snapshot-20261221.json` +
`evidence/live-audit-20261221.md`, fetched live from
`api.taoswap.org/v2/subnets/{netuid}/`:

- 5 subnets snapshotted (SN1 Apex, SN8 Vanta, SN9 iota, SN19 blockmachine,
  SN64 Chutes), 45 hyperparameters each, content-hashed (sha256).
- Audit findings on live data: commit-reveal **off** on SN9, SN19 and SN64
  (weights public and copyable); SN1 `weights_rate_limit=100 > tempo=99`;
  SN19 tempo 7200 blocks (~24h/epoch).
- The diff demo (`evidence/synthetic-diff-demo.md`) uses a **synthetic**
  mutation of that live snapshot, labelled as such in the file: commit-reveal
  turned off → CRITICAL, tempo change → HIGH, immunity shortened → HIGH,
  exit code 2.

## How it differs from neighbouring Track 2 tools

- Monitoring dashboards (health scores, emissions, prices) show *state*;
  ParamSentry reports *governance change over time* with severity and impact.
- Weight-vector pre-flight checks validate one validator's vector before
  `set_weights`; ParamSentry watches the *rules of the subnet itself*.
- Static config audits grade a subnet at one block; ParamSentry is a
  *sentinel*: snapshot → diff → alert, designed to run on cron/CI for the
  subnets you actually operate on.

## Roadmap to final submission (19 Jan 2027)

- Direct Subtensor RPC verification path (cross-check indexer data against
  `SubnetInfoRuntimeApi` at a pinned block) so alerts don't depend on one API.
- Watch daemon mode with webhook/Telegram alert delivery and per-field
  severity overrides.
- Historical backfill: replay hyperparameter-change history per subnet and
  publish a public change feed.
- Demo video + hosted read-only report page.

## Known limits (stated plainly)

- Data comes from the Taoswap indexer API, not direct chain reads (yet — see
  roadmap). A stale or wrong indexer value would produce a false alert; the
  content hash in each snapshot makes that auditable after the fact.
- Severity classification is opinionated and documented in
  `paramsentry.py:FIELD_IMPACT`; subnet owners may reasonably disagree on
  individual calls. Overrides are roadmap work.
- Checkpoint prototype: CLI only, no hosted UI or alert delivery yet.

## License

MIT.
