"""``audio_harness.seeds`` -- curated first-party seed harnesses (P0-12+).

A seed is authored knowledge assembled with plain frozen contract records:
one :class:`~audio_harness.contracts.HarnessPackage`, its released
:class:`~audio_harness.contracts.HarnessVersion`, the primitives and typed
rules of one professional domain, and the operator-facing
:class:`~audio_harness.contracts.FormSpec`. Seeds are framework-neutral and
generic (never vertical-specific); they compile through the standard compiler
(P0-04) and register through the standard registry ports (P0-03) exactly like
any hand-authored package -- there is no seed-specific execution path.

Knowledge-provenance rule for every seed: a numeric threshold may only be a
HARD constraint when it is a published, verifiable value of a cited standard;
anything that is convention, taste or an internal engineering default is
downgraded to a suggestion-grade primitive (or a FormSpec preference) and
labelled as an engineering default in its description.
"""

from __future__ import annotations

from .delivery_qc import (
    DELIVERY_PROFILE_IDS,
    DELIVERY_PROFILES,
    DELIVERY_QC_RULE_IDS,
    DELIVERY_QC_TOOL_CATALOG,
    PROFILE_RULE_IDS,
    DeliveryProfile,
    DeliveryQCSeed,
    build_delivery_qc_seed,
    compile_delivery_qc_snapshot,
    missing_required_metadata,
    register_delivery_qc,
)
from .source_inspection import (
    SEED_PACKAGE_ID,
    SEED_VERSION,
    SOURCE_INSPECTION_TOOL_CATALOG,
    SourceInspectionSeed,
    build_source_inspection_seed,
    compile_source_inspection_snapshot,
    register_source_inspection,
)

__all__ = [
    "SEED_PACKAGE_ID",
    "SEED_VERSION",
    "SOURCE_INSPECTION_TOOL_CATALOG",
    "SourceInspectionSeed",
    "build_source_inspection_seed",
    "compile_source_inspection_snapshot",
    "register_source_inspection",
    "DELIVERY_PROFILE_IDS",
    "DELIVERY_PROFILES",
    "DELIVERY_QC_RULE_IDS",
    "DELIVERY_QC_TOOL_CATALOG",
    "PROFILE_RULE_IDS",
    "DeliveryProfile",
    "DeliveryQCSeed",
    "build_delivery_qc_seed",
    "compile_delivery_qc_snapshot",
    "missing_required_metadata",
    "register_delivery_qc",
]
