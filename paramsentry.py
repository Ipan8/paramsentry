#!/usr/bin/env python3
"""ParamSentry — a governance-change sentinel for Bittensor subnet operators.

Subnet owners can change a subnet's hyperparameters at any time: turn
commit-reveal off, shrink the immunity period, change the tempo, close
registration, move emission splits. Miners and validators usually find out
after the fact, when their scores, deregistration risk, or weight-setting
cadence have already changed.

ParamSentry snapshots the hyperparameters of the subnets you operate on
(live, from the free Taoswap API — no key, no account), diffs snapshots,
classifies every change by operator impact, and audits cross-field
invariants that no single field shows on its own (for example: immunity
period vs. the commit-reveal reveal lag, the exact misconfiguration the
official Bittensor docs warn about).

Zero dependencies. Python 3.10+. Read-only: it never signs, never touches
a wallet, never needs TAO.

Usage:
    python3 paramsentry.py snapshot --netuids 1,8,64 --out snap.json
    python3 paramsentry.py audit snap.json
    python3 paramsentry.py diff old.json new.json          # exit 0/1/2 for CI/cron
    python3 paramsentry.py diff old.json new.json --md     # markdown alert report
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

API_BASE = "https://api.taoswap.org"
OMIT = "neurons,conviction,identity,sparkline_7d,sparkline_7d_foreign"

SEVERITY_ORDER = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}

# Per-field change classification: (severity_when_changed, operator impact).
# Direction-aware rules live in classify_change() below.
FIELD_IMPACT = {
    "commit_reveal_weights_enabled": (
        "critical",
        "Commit-reveal toggled. Off = validator weights are public immediately "
        "and can be copied; on = plain set_weights is rejected, validators must "
        "commit timelock-encrypted weights.",
    ),
    "commit_reveal_period": (
        "high",
        "Reveal lag changed (in tempos). Longer = staler weights in consensus; "
        "check immunity_period still exceeds period x tempo.",
    ),
    "immunity_period": (
        "high",
        "New-neuron deregistration shield changed (blocks). Shorter = new miners "
        "can be deregistered before their first scores land.",
    ),
    "tempo": (
        "high",
        "Epoch length changed (blocks). Weight-setting cadence, reveal timing "
        "and emission timing all move with it.",
    ),
    "registration_allowed": (
        "high",
        "Registration opened/closed. Closed = no new UIDs can join the subnet.",
    ),
    "max_n": (
        "high",
        "UID cap changed. Shrinking forces deregistration pressure on the "
        "lowest-ranked neurons.",
    ),
    "max_validators": (
        "medium",
        "Validator permit cap changed; affects who can hold a permit and set weights.",
    ),
    "weights_rate_limit": (
        "medium",
        "Minimum blocks between weight updates changed; validators may need to "
        "retune their set-weights loop.",
    ),
    "min_allowed_weights": (
        "medium",
        "Minimum non-zero weights per validator changed; sparse weight vectors "
        "may start being rejected.",
    ),
    "kappa": ("medium", "Consensus sharpness (kappa) changed; incentive distribution steepens/flattens."),
    "alpha_low": ("medium", "Liquid-alpha lower bound changed; bond/dividend behaviour shifts."),
    "alpha_high": ("medium", "Liquid-alpha upper bound changed; bond/dividend behaviour shifts."),
    "liquid_alpha_enabled": ("medium", "Liquid alpha toggled; validator bond dynamics change."),
    "owner_emission": ("high", "Owner emission share changed; miner/validator split moves."),
    "miner_emission": ("high", "Miner emission share changed."),
    "validator_emission": ("high", "Validator emission share changed."),
    "owner_cut_enabled": ("medium", "Owner cut toggled."),
    "min_burn": ("low", "Minimum registration burn changed."),
    "max_burn": ("low", "Maximum registration burn changed."),
    "target_regs_per_interval": ("low", "Target registrations per interval changed; burn price dynamics shift."),
    "max_regs_per_block": ("low", "Max registrations per block changed."),
    "serving_rate_limit": ("low", "Axon serving rate limit changed."),
    "activity_cutoff": ("medium", "Activity cutoff changed; inactive neurons deregister sooner/later."),
    "bonds_moving_avg": ("low", "Bond moving-average changed."),
    "subnet_is_active": ("critical", "Subnet active flag toggled."),
    "transfers_enabled": ("medium", "Alpha transfers toggled."),
    "yuma_version": ("high", "Yuma consensus version changed."),
}


def _opener() -> urllib.request.OpenerDirector:
    # urllib does not read HTTPS_PROXY by itself; honour it explicitly so the
    # tool works behind corporate/VM egress proxies too.
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    if proxy:
        return urllib.request.build_opener(
            urllib.request.ProxyHandler({"https": proxy, "http": proxy})
        )
    return urllib.request.build_opener()


def fetch_subnet(netuid: int, timeout: int = 30) -> dict:
    """Fetch one subnet's live hyperparameters from the free Taoswap API."""
    url = f"{API_BASE}/v2/subnets/{netuid}/?omit={OMIT}"
    req = urllib.request.Request(
        url, headers={"User-Agent": "paramsentry/0.1", "Accept-Encoding": "gzip"}
    )
    with _opener().open(req, timeout=timeout) as resp:
        raw = resp.read()
        if resp.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
    data = json.loads(raw)
    hp = data.get("hyperparameters")
    if not isinstance(hp, dict) or not hp:
        raise ValueError(f"SN{netuid}: response has no hyperparameters object")
    return {
        "netuid": netuid,
        "name": data.get("name"),
        "registration_cost": data.get("registration_cost"),
        "hyperparameters": hp,
    }


def content_hash(subnet: dict) -> str:
    canonical = json.dumps(subnet["hyperparameters"], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def make_snapshot(netuids: list[int]) -> dict:
    subnets = []
    for nid in netuids:
        s = fetch_subnet(nid)
        s["hyperparams_sha256"] = content_hash(s)
        subnets.append(s)
    return {
        "tool": "paramsentry",
        "version": "0.1.0",
        "source": f"{API_BASE}/v2/subnets/{{netuid}}/ (free, no API key)",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "subnets": subnets,
    }


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def audit_subnet(subnet: dict) -> list[dict]:
    """Cross-field invariant audit of one subnet's current configuration."""
    hp = subnet["hyperparameters"]
    findings = []

    def add(sev, code, msg):
        findings.append({"netuid": subnet["netuid"], "name": subnet.get("name"),
                         "severity": sev, "code": code, "message": msg})

    cr_on = bool(hp.get("commit_reveal_weights_enabled"))
    period = _num(hp.get("commit_reveal_period")) or 0
    tempo = _num(hp.get("tempo")) or 0
    immunity = _num(hp.get("immunity_period"))

    if not cr_on:
        add("medium", "CR_OFF",
            "Commit-reveal is OFF: validator weights are public as soon as they "
            "are set, so weight-copying is possible on this subnet.")
    elif immunity is not None and tempo and immunity <= period * tempo:
        # Official docs: immunity must exceed commit_reveal_period x tempo,
        # otherwise a new miner can be deregistered before its scores reveal.
        add("high", "IMMUNITY_LT_REVEAL_LAG",
            f"immunity_period={int(immunity)} blocks <= reveal lag "
            f"({int(period)} tempos x {int(tempo)} blocks = {int(period*tempo)}): "
            "new miners can be deregistered before their first scores are revealed.")

    if hp.get("registration_allowed") is False:
        add("medium", "REGISTRATION_CLOSED", "Registration is closed: no new UIDs can join.")

    wrl = _num(hp.get("weights_rate_limit"))
    if wrl is not None and tempo and wrl > tempo:
        add("medium", "WEIGHTS_RATE_LIMIT_GT_TEMPO",
            f"weights_rate_limit={int(wrl)} > tempo={int(tempo)}: validators cannot "
            "update weights every epoch.")

    lo, hi = _num(hp.get("alpha_low")), _num(hp.get("alpha_high"))
    if lo is not None and hi is not None and lo >= hi:
        add("high", "ALPHA_BOUNDS_INVERTED", f"alpha_low={lo} >= alpha_high={hi}.")

    shares = [_num(hp.get(k)) for k in ("owner_emission", "miner_emission", "validator_emission")]
    if all(s is not None for s in shares) and abs(sum(shares) - 1.0) > 0.02:
        add("medium", "EMISSION_SPLIT_SUM",
            f"Emission shares sum to {sum(shares):.4f}, not ~1.0.")

    mv = _num(hp.get("max_validators"))
    if mv is not None and mv < 16:
        add("medium", "FEW_VALIDATOR_PERMITS",
            f"max_validators={int(mv)}: very few validator permits, consensus is concentrated.")

    if tempo and tempo >= 3600:
        add("low", "VERY_LONG_TEMPO",
            f"tempo={int(tempo)} blocks (~{tempo*12/3600:.1f}h/epoch at 12s blocks): "
            "scores and emissions update rarely; new miners wait long for feedback.")
    return findings


def classify_change(field: str, old, new) -> tuple[str, str]:
    sev, impact = FIELD_IMPACT.get(field, ("low", "Hyperparameter changed."))
    # Direction-aware escalation: turning commit-reveal OFF is the dangerous way.
    if field == "commit_reveal_weights_enabled" and old and not new:
        impact = ("Commit-reveal turned OFF: validator weights become public "
                  "immediately and copyable. This is the single most "
                  "operator-relevant governance change a subnet can make.")
    if field == "immunity_period":
        o, n = _num(old), _num(new)
        if o is not None and n is not None and n < o:
            sev = "high"
            impact = (f"Immunity period shortened {int(o)} -> {int(n)} blocks: new "
                      "miners lose deregistration protection sooner.")
    return sev, impact


def diff_snapshots(old: dict, new: dict) -> list[dict]:
    old_by = {s["netuid"]: s for s in old["subnets"]}
    changes = []
    for s in new["subnets"]:
        nid = s["netuid"]
        prev = old_by.get(nid)
        if prev is None:
            changes.append({"netuid": nid, "name": s.get("name"), "field": "(subnet)",
                            "old": None, "new": "added to watchlist",
                            "severity": "info", "impact": "New subnet in watchlist."})
            continue
        ohp, nhp = prev["hyperparameters"], s["hyperparameters"]
        for field in sorted(set(ohp) | set(nhp)):
            if ohp.get(field) != nhp.get(field):
                sev, impact = classify_change(field, ohp.get(field), nhp.get(field))
                changes.append({"netuid": nid, "name": s.get("name"), "field": field,
                                "old": ohp.get(field), "new": nhp.get(field),
                                "severity": sev, "impact": impact})
    changes.sort(key=lambda c: -SEVERITY_ORDER[c["severity"]])
    return changes


def render_markdown(title: str, rows: list[dict], kind: str) -> str:
    lines = [f"# {title}", ""]
    if not rows:
        lines.append("No changes / no findings. ✅" if kind == "diff" else "No findings. ✅")
        return "\n".join(lines) + "\n"
    for r in rows:
        head = f"SN{r['netuid']} {r.get('name') or ''}".strip()
        if kind == "diff":
            lines.append(f"- **[{r['severity'].upper()}] {head} — `{r['field']}`: "
                          f"`{r['old']}` → `{r['new']}`**")
            lines.append(f"  {r['impact']}")
        else:
            lines.append(f"- **[{r['severity'].upper()}] {head} — {r['code']}**")
            lines.append(f"  {r['message']}")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="paramsentry", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("snapshot", help="fetch live hyperparameters for a watchlist")
    p.add_argument("--netuids", default="1,8,9,19,64", help="comma-separated netuids")
    p.add_argument("--out", default="snapshot.json")

    p = sub.add_parser("audit", help="cross-field invariant audit of a snapshot")
    p.add_argument("snapshot")
    p.add_argument("--md", action="store_true")

    p = sub.add_parser("diff", help="diff two snapshots; exit 2=high+, 1=any change, 0=clean")
    p.add_argument("old"); p.add_argument("new")
    p.add_argument("--md", action="store_true")

    args = ap.parse_args(argv)

    if args.cmd == "snapshot":
        netuids = [int(x) for x in args.netuids.split(",") if x.strip()]
        snap = make_snapshot(netuids)
        with open(args.out, "w") as f:
            json.dump(snap, f, indent=1)
        for s in snap["subnets"]:
            print(f"SN{s['netuid']} {s['name']}: {len(s['hyperparameters'])} hyperparameters, "
                  f"sha256 {s['hyperparams_sha256'][:12]}…")
        print(f"wrote {args.out} at {snap['fetched_at']}")
        return 0

    if args.cmd == "audit":
        snap = json.load(open(args.snapshot))
        findings = [f for s in snap["subnets"] for f in audit_subnet(s)]
        findings.sort(key=lambda f: -SEVERITY_ORDER[f["severity"]])
        if args.md:
            print(render_markdown("ParamSentry audit", findings, "audit"), end="")
        else:
            for f in findings:
                print(f"[{f['severity'].upper()}] SN{f['netuid']} {f['name']} {f['code']}: {f['message']}")
            print(f"{len(findings)} finding(s) across {len(snap['subnets'])} subnet(s)")
        return 2 if any(SEVERITY_ORDER[f["severity"]] >= 3 for f in findings) else 0

    if args.cmd == "diff":
        old, new = json.load(open(args.old)), json.load(open(args.new))
        changes = diff_snapshots(old, new)
        if args.md:
            print(render_markdown("ParamSentry governance-change alert", changes, "diff"), end="")
        else:
            for c in changes:
                print(f"[{c['severity'].upper()}] SN{c['netuid']} {c['name']} {c['field']}: "
                      f"{c['old']} -> {c['new']}")
                print(f"    {c['impact']}")
            print(f"{len(changes)} change(s)")
        if any(SEVERITY_ORDER[c["severity"]] >= 3 for c in changes):
            return 2
        return 1 if changes else 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
