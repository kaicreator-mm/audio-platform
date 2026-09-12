from __future__ import annotations

from datetime import date

import pytest
from burmese_music.domain import (
    PerformanceOrder,
    PerformanceSource,
    PerformerLicence,
    PerformerLicenceKind,
    RightsGrant,
    RightsKind,
    SegmentAssignment,
    dry_vocal_retention,
)
from burmese_music.qc import CHECKS, CheckResult, PrecheckReport, Requirement, required_capabilities
from media_core import SampleRange


def _span(a: float, b: float) -> SampleRange:
    return SampleRange.from_seconds(a, b)


def test_three_performer_licences_are_independent() -> None:
    perf = PerformerLicence(
        "l1", "p1", PerformerLicenceKind.PERFORMANCE, "album-1", date(2026, 1, 1)
    )
    assert perf.covers(PerformerLicenceKind.PERFORMANCE, date(2026, 6, 1), "album-1")
    assert not perf.covers(PerformerLicenceKind.DATASET, date(2026, 6, 1), "album-1")
    assert not perf.covers(PerformerLicenceKind.CLONE, date(2026, 6, 1), "album-1")
    assert not perf.covers(PerformerLicenceKind.PERFORMANCE, date(2026, 6, 1), "album-2")


def test_retention_follows_consent() -> None:
    perf = PerformerLicence("l1", "p1", PerformerLicenceKind.PERFORMANCE, "a", date(2026, 1, 1))
    ds = PerformerLicence("l2", "p1", PerformerLicenceKind.DATASET, "a", date(2026, 1, 1))
    assert dry_vocal_retention([perf]) == "production_only"
    assert dry_vocal_retention([perf, ds]) == "training_pool"
    assert dry_vocal_retention([]) == "quarantine"


def test_clone_licence_defaults_are_narrow() -> None:
    lic = PerformerLicence("l3", "p1", PerformerLicenceKind.CLONE, "a", date(2026, 1, 1))
    assert lic.revocable and lic.per_use_notification and lic.approval_of_output
    assert not lic.survives_relationship_end


def test_rights_grant_requires_explicit_acceptance() -> None:
    assert not RightsGrant("g1", RightsKind.MASTER, "version", "v1", "u1").is_effective


def test_clone_assignment_demands_a_licence_pointer() -> None:
    order = PerformanceOrder(
        "o1", "v1", assignments=[SegmentAssignment(_span(0, 4), PerformanceSource.CLONE, "backing")]
    )
    assert order.requires_clone_licence()
    assert order.clone_licence_id is None  # caught by the delivery pre-check


def test_synthetic_ratio_is_observable() -> None:
    order = PerformanceOrder(
        "o1",
        "v1",
        assignments=[
            SegmentAssignment(_span(0, 4), PerformanceSource.HUMAN, "lead"),
            SegmentAssignment(_span(4, 8), PerformanceSource.CLONE, "backing"),
            SegmentAssignment(_span(8, 12), PerformanceSource.CLONE, "backing"),
        ],
    )
    assert order.synthetic_ratio() == pytest.approx(2 / 3)


def test_delivery_precheck_report_lists_only_failed_checks() -> None:
    report = PrecheckReport(
        "v1",
        results=[
            CheckResult(CHECKS[0], passed=True),
            CheckResult(CHECKS[-1], passed=False, detail="licence missing", owner="rights"),
        ],
    )

    assert report.blocked
    assert report.blockers == [report.results[1]]
    assert report.summary() == "v1: BLOCKED (1)\n  - clone_licence_valid: licence missing [rights]"


def test_delivery_precheck_capabilities_are_derived_from_checks() -> None:
    assert required_capabilities() == {
        Requirement.MELODY_CORE,
        Requirement.TIMING_CORE,
        Requirement.VERSION_GRAPH,
        Requirement.ASSETS,
        Requirement.RIGHTS,
    }
