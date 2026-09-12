"""CLI -- the only entry point through phase 1.5."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import burmese_music  # noqa: F401 -- declares vocabulary
from burmese_music.profiles import unresolved_profiles
from burmese_music.qc import CHECKS, required_capabilities
from eval_harness import EvalDataError, load_manifest, load_run, specs
from media_core import CANONICAL_SAMPLE_RATE, registered, registered_roles


def cmd_status(_: argparse.Namespace) -> int:
    print(f"canonical sample rate : {CANONICAL_SAMPLE_RATE}")
    print(f"asset roles           : {len(registered_roles())}")
    print(f"declared vocabulary   : {len(registered())}")
    pending = unresolved_profiles()
    if pending:
        print("\nprofiles awaiting a benchmark (ADR-0006):")
        for kind, names in pending.items():
            print(f"  {kind:<10} {', '.join(names)}")
    print("\ndelivery pre-check depends on:")
    for r in sorted(c.value for c in required_capabilities()):
        print(f"  - {r}")
    return 0


def cmd_phase2_status(_: argparse.Namespace) -> int:
    """Report later-phase readiness without implying production availability."""
    print("phase 2/3 readiness")
    print("  persistence foundation : READY (Docker migration + append-only schema)")
    print("  object storage contract: READY (local lifecycle/audit reference)")
    print("  short-stage workflow    : READY (outbox + idempotency seam)")
    print("  managed service rollout : BLOCKED (hosting, backup and recovery objectives)")
    print(
        "  accounts/tenancy/quotas : READY locally; production BLOCKED "
        "(product semantics not approved)"
    )
    print("  MIR/model promotion     : BLOCKED (human-reviewed protocols and Evidence)")
    print("  melody/lyrics/tone      : BLOCKED (reviewed data and native-speaker eval)")
    return 0


def cmd_specs(_: argparse.Namespace) -> int:
    for s in specs.ALL:
        g = s.gate
        print(f"\n{s.id}")
        print(f"  spec hash : {s.spec_hash}")
        print(f"  manifest  : {s.dataset_manifest}")
        protocol_hash = s.protocol.protocol_hash or "PENDING HUMAN REVIEW"
        print(f"  protocol  : {s.protocol.ref} [{protocol_hash}]")
        print(f"  split     : {s.dataset_split}")
        print(f"  ranking   : {g.ranking_metric or '(none)'}")
        print(f"  gate      : >={g.minimum_total_items} items")
        for m in s.metrics:
            print(
                f"  metric    : {m.name} [{m.source.value}] "
                f"{m.direction.value} @ {m.pass_threshold}"
            )
            requirements = [f"coverage >={m.min_item_coverage:.0%}"]
            if m.min_unique_raters_per_item:
                requirements.append(f"raters/item >={m.min_unique_raters_per_item}")
            if m.max_disagreement is not None:
                requirements.append(f"disagreement <={m.max_disagreement:.2f}")
            lower = "-inf" if m.valid_min is None else str(m.valid_min)
            upper = "inf" if m.valid_max is None else str(m.valid_max)
            requirements.append(f"domain [{lower}, {upper}]")
            requirements.append("required" if m.required else "optional")
            print(f"    requires : {'; '.join(requirements)}")
    return 0


def cmd_eval_report(args: argparse.Namespace) -> int:
    spec = specs.for_id(args.spec)
    if spec is None:
        print(f"error: unknown eval spec {args.spec!r}", file=sys.stderr)
        return 2

    manifest_path = args.manifest or Path(spec.dataset_manifest)
    try:
        manifest = load_manifest(manifest_path)
        run = load_run(args.results, spec=spec, manifest=manifest)
    except EvalDataError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    coverage = run.coverage()
    result = run.evaluate()
    by_metric = {metric.metric: metric for metric in result.metric_results}

    print(f"eval     : {spec.id}")
    print(f"spec hash: {spec.spec_hash}")
    print(f"candidate: {run.candidate}")
    print(f"run      : {run.run_id}")
    print(f"dataset  : {run.manifest.dataset_hash}")
    for metric in coverage.metrics:
        evaluated = by_metric[metric.metric]
        status = "PASS" if evaluated.passed else "FAIL"
        print(
            f"metric   : {metric.metric} {status} value={evaluated.value} "
            f"observed={metric.observed_items}/{metric.total_items} "
            f"coverage={metric.qualified_items}/{metric.total_items} "
            f"min_observations={metric.minimum_observations}"
        )
        for pending in metric.pending_items:
            print(
                f"  pending: {metric.metric} item={pending.item_id} "
                f"observed={pending.observed} required={pending.required}"
            )

    if result.failures:
        print("failures:")
        for failure in result.failures:
            print(f"  - {failure}")
    print(f"gate     : {'PASS' if result.passed else 'FAIL'}")
    return 0 if result.passed else 1


def cmd_precheck(args: argparse.Namespace) -> int:
    print(f"delivery pre-check plan for {args.version_id} ({len(CHECKS)} checks)")
    for c in CHECKS:
        print(f"  [{c.requires.value:<14}] {c.key:<24} {c.description}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="apx", description="audio platform CLI")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    sub.add_parser(
        "phase2-status", help="later-phase foundation readiness and blockers"
    ).set_defaults(fn=cmd_phase2_status)
    sub.add_parser("specs", help="phase-0 eval specs and gates").set_defaults(fn=cmd_specs)
    er = sub.add_parser("eval-report", help="evaluate a raw phase-0 run")
    er.add_argument("--spec", required=True, help="checked-in EvalSpec id")
    er.add_argument("--results", type=Path, required=True, help="raw EvalRun JSONL")
    er.add_argument("--manifest", type=Path, help="manifest JSONL (defaults to the spec)")
    er.set_defaults(fn=cmd_eval_report)
    pc = sub.add_parser("precheck")
    pc.add_argument("version_id")
    pc.set_defaults(fn=cmd_precheck)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
