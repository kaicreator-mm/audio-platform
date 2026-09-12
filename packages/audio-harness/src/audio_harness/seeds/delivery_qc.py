"""The ``audio.delivery-qc`` seed harness (P0-13).

Technical delivery quality control against a CONFIGURABLE delivery profile.
Like the P0-12 source-inspection seed it performs no DSP of its own -- every
rule reads measurement keys the v1.4 analysis surface already emits:

* ``measurements.true_peak_dbtp`` / ``measurements.loudness_lufs`` --
  ``audio_kernel`` ``LoudnessMeter`` (ITU-R BS.1770 true peak / integrated
  loudness);
* ``measurements.sample_rate_hz`` / ``measurements.channels`` /
  ``media.codec`` / ``media.metadata_status`` --
  ``burmese_music.application.library.probe_media`` (ffprobe observation);
* ``metadata.missing_required_fields`` -- application-computed from the
  SELECTED profile's required fields versus the observed asset metadata
  (pure helper :func:`missing_required_metadata` below).

Hard task boundary -- profile parameters never become global rule constants:

* The only numbers baked into rule conditions are profile-independent,
  published standard values: ``-70 LUFS`` (the BS.1770-5 absolute gating
  threshold) and ``0.0 dBTP`` (digital full scale, the overload reference of
  the BS.1770-5 true-peak measurement). Every delivery-target parameter
  (loudness window, peak ceiling, sample rates, codecs, channel layouts,
  required metadata fields) arrives as evaluation-context DATA under
  ``delivery_profile.*`` and is compared against, never encoded in, the rules.
* Delivery profiles are a seed-owned catalog (:data:`DELIVERY_PROFILES`) of
  technical parameter sets. ``r128-broadcast`` carries the published EBU
  R 128 v5.0 values (-23 LUFS +/- 0.5 LU, -1 dBTP); ``streaming-delivery``
  and ``archive-lossless`` carry ENGINEERING DEFAULTS with no standard behind
  them -- labelled as such and pending expert calibration. No single
  platform's acceptance number is generalized into a rule or into another
  profile.

Fail-closed profile semantics: a profile-parameterized rule is guarded by
``exists(delivery_profile.profile_id)``. When the application could NOT
resolve the operator's profile against the catalog (missing or unknown id) it
must NOT materialize a ``delivery_profile`` section at all, and every profile
rule then FAILs (false dominates ``all``): an unprofiled delivery is
rejected, never waved through and never silently skipped. Missing
MEASUREMENTS with a materialized profile stay explicit UNKNOWNs through
``MissingInputPolicy.UNKNOWN`` -- no FAIL alert without evidence, never a
PASS either. Profiles may decline a loudness window (e.g. archival
preservation): such a profile never normalizes, its loudness-target rule
passes on the declared non-applicability while the global silence gate still
binds.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from audio_harness import compiler as hcomp
from audio_harness.contracts import (
    DEFAULT_EXECUTION_MODE,
    Applicability,
    Authority,
    FormField,
    FormOption,
    FormSpec,
    FormWidget,
    HarnessAlias,
    HarnessPackage,
    HarnessPrimitive,
    HarnessSnapshot,
    HarnessVersion,
    LifecycleStatus,
    MissingInputPolicy,
    PrimitiveKind,
    RiskLevel,
    Rule,
    RuleSeverity,
    SourceKind,
    SourceRef,
)
from audio_harness.contracts.vocabularies import AliasKind, coerce_enum
from audio_harness.persistence.ports import HarnessRegistryUnitOfWork

__all__ = [
    "SEED_PACKAGE_ID",
    "SEED_VERSION",
    "SEED_CREATED_AT",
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

#: Seed identity.
SEED_PACKAGE_ID = "audio.delivery-qc"
SEED_VERSION = "1.0.0"

#: Deterministic authoring instant; also the default compile/register stamp.
#: Content hashes must never depend on wall-clock time.
SEED_CREATED_AT = "2026-09-12T09:00:00+00:00"

#: Default snapshot identity for one compilation of the seed.
DEFAULT_SNAPSHOT_ID = "snapshot.audio.delivery-qc-1.0.0"

#: The nine check rules, in canonical (sorted) order.
DELIVERY_QC_RULE_IDS: tuple[str, ...] = (
    "audio.delivery-qc.rule.loudness-silence-gate",
    "audio.delivery-qc.rule.metadata-probe-observed",
    "audio.delivery-qc.rule.profile-channel-layout",
    "audio.delivery-qc.rule.profile-codec-format",
    "audio.delivery-qc.rule.profile-loudness-target",
    "audio.delivery-qc.rule.profile-required-metadata",
    "audio.delivery-qc.rule.profile-sample-rate",
    "audio.delivery-qc.rule.profile-true-peak-ceiling",
    "audio.delivery-qc.rule.true-peak-digital-full-scale",
)

#: The six profile-parameterized rules (subset of DELIVERY_QC_RULE_IDS). They
#: read every threshold from the evaluation context's ``delivery_profile``
#: section; an unmaterialized profile fails them closed.
PROFILE_RULE_IDS: tuple[str, ...] = (
    "audio.delivery-qc.rule.profile-channel-layout",
    "audio.delivery-qc.rule.profile-codec-format",
    "audio.delivery-qc.rule.profile-loudness-target",
    "audio.delivery-qc.rule.profile-required-metadata",
    "audio.delivery-qc.rule.profile-sample-rate",
    "audio.delivery-qc.rule.profile-true-peak-ceiling",
)

#: Tool catalog the release validates against (P0-04 capability check).
DELIVERY_QC_TOOL_CATALOG: dict[str, tuple[str, ...]] = {
    "loudness_meter": ("loudness_meter", "true_peak_meter"),
    "media_probe": ("media_probe",),
}

_EBU_R128 = SourceRef("standard:ebu-r128-v5.0", SourceKind.STANDARD)
_BS1770 = SourceRef("standard:itu-r-bs1770-5", SourceKind.STANDARD)
_V14_QC_SURFACE = SourceRef("production:v1.4-qc-delivery-surface", SourceKind.PRODUCTION_EVIDENCE)
_V14_CANONICAL_TIMEBASE = SourceRef(
    "production:v1.4-canonical-timebase-48000hz", SourceKind.PRODUCTION_EVIDENCE
)
_STREAMING_TARGET = SourceRef(
    "production:engineering-default-streaming-target", SourceKind.PRODUCTION_EVIDENCE
)


# ----------------------------------------------------------------- profiles


@dataclass(frozen=True)
class DeliveryProfile:
    """One technical delivery target: pure DATA, never a rule constant.

    Every field is a parameter the application materializes into the
    evaluation context (``context_parameters``); rules compare measurements
    against these values and hold no numbers of their own beyond the two
    published, profile-independent constants. ``loudness_min_lufs`` /
    ``loudness_max_lufs`` may both be ``None``: such a profile declares no
    loudness window (preservation-style delivery) and its loudness-target
    check is data-declared non-applicable.
    """

    profile_id: str
    display_name: str
    description: str
    true_peak_ceiling_dbtp: float
    sample_rates_hz: tuple[int, ...]
    codecs: tuple[str, ...]
    channel_counts: tuple[int, ...]
    required_metadata_fields: tuple[str, ...]
    loudness_min_lufs: float | None
    loudness_max_lufs: float | None
    provenance_refs: tuple[SourceRef, ...]
    notes: str

    def __post_init__(self) -> None:
        if not isinstance(self.profile_id, str) or not self.profile_id:
            raise ValueError("profile_id must be a non-empty string")
        if not isinstance(self.display_name, str) or not self.display_name:
            raise ValueError("display_name must be a non-empty string")
        if not isinstance(self.notes, str) or not self.notes:
            raise ValueError("notes must be a non-empty string (provenance honesty)")
        for name, values in (
            ("sample_rates_hz", self.sample_rates_hz),
            ("codecs", self.codecs),
            ("channel_counts", self.channel_counts),
            ("required_metadata_fields", self.required_metadata_fields),
            ("provenance_refs", self.provenance_refs),
        ):
            if not isinstance(values, tuple) or not values:
                raise ValueError(f"profile {self.profile_id}: {name} must be a non-empty tuple")
        if not isinstance(self.true_peak_ceiling_dbtp, (int, float)) or isinstance(
            self.true_peak_ceiling_dbtp, bool
        ):
            raise ValueError("true_peak_ceiling_dbtp must be a number")
        if float(self.true_peak_ceiling_dbtp) > 0.0:
            # 0 dBTP is digital full scale; a ceiling above it is authoring
            # nonsense and is rejected here rather than inside every rule.
            raise ValueError(f"profile {self.profile_id}: true peak ceiling must be <= 0.0 dBTP")
        bounds = (self.loudness_min_lufs, self.loudness_max_lufs)
        if None in bounds and any(bound is not None for bound in bounds):
            raise ValueError(
                f"profile {self.profile_id}: loudness bounds must be both set or both None"
            )
        if self.loudness_min_lufs is not None and self.loudness_max_lufs is not None:
            if not (
                isinstance(self.loudness_min_lufs, (int, float))
                and isinstance(self.loudness_max_lufs, (int, float))
            ):
                raise ValueError("loudness bounds must be numbers")
            if float(self.loudness_min_lufs) > float(self.loudness_max_lufs):
                raise ValueError(
                    f"profile {self.profile_id}: loudness_min_lufs > loudness_max_lufs"
                )
        for ref in self.provenance_refs:
            if not isinstance(ref, SourceRef):
                raise ValueError("provenance_refs must contain SourceRef records")

    def context_parameters(self) -> dict[str, object]:
        """The ``delivery_profile`` context section this profile materializes.

        Loudness bounds are omitted entirely when the profile declares no
        window (the loudness-target rule treats their absence as declared
        non-applicability). ``required_metadata_fields`` deliberately does
        NOT travel here: it feeds ``metadata.missing_required_fields``
        through :func:`missing_required_metadata` instead.
        """
        section: dict[str, object] = {
            "profile_id": self.profile_id,
            "true_peak_ceiling_dbtp": self.true_peak_ceiling_dbtp,
            "sample_rates_hz": list(self.sample_rates_hz),
            "codecs": list(self.codecs),
            "channel_counts": list(self.channel_counts),
        }
        if self.loudness_min_lufs is not None and self.loudness_max_lufs is not None:
            section["loudness_min_lufs"] = self.loudness_min_lufs
            section["loudness_max_lufs"] = self.loudness_max_lufs
        return section


def _build_delivery_profiles() -> dict[str, DeliveryProfile]:
    """The seed profile catalog (deterministic, no I/O).

    Provenance honesty per profile: ``r128-broadcast`` carries the published
    EBU R 128 v5.0 loudness target and permitted maximum; the other two
    profiles are ENGINEERING DEFAULTS pending expert calibration, and their
    notes say so field by field.
    """
    profiles = (
        DeliveryProfile(
            profile_id="r128-broadcast",
            display_name="EBU R 128 broadcast delivery",
            description=(
                "Broadcast-style delivery under EBU R 128 v5.0: loudness "
                "-23 LUFS +/- 0.5 LU and a -1 dBTP permitted maximum true "
                "peak, both published standard values."
            ),
            true_peak_ceiling_dbtp=-1.0,
            sample_rates_hz=(48000,),
            codecs=("flac", "wav"),
            channel_counts=(1, 2),
            required_metadata_fields=("title", "version_id"),
            loudness_min_lufs=-23.5,
            loudness_max_lufs=-22.5,
            provenance_refs=(_EBU_R128, _BS1770),
            notes=(
                "PUBLISHED (EBU R 128 v5.0): -23 LUFS target, +/-0.5 LU "
                "tolerance, -1 dBTP maximum true peak (measured per "
                "ITU-R BS.1770-5). ENGINEERING DEFAULTS pending calibration "
                "(R 128 does not mandate them): 48 kHz only, lossless "
                "flac/wav, mono/stereo, required metadata title + version_id."
            ),
        ),
        DeliveryProfile(
            profile_id="streaming-delivery",
            display_name="Streaming delivery",
            description=(
                "Streaming-platform-style delivery target: loudness "
                "normalized around -14 LUFS with a wide +/-1.0 LU window."
            ),
            true_peak_ceiling_dbtp=-1.0,
            sample_rates_hz=(44100, 48000),
            codecs=("flac", "wav"),
            channel_counts=(1, 2),
            required_metadata_fields=("title",),
            loudness_min_lufs=-15.0,
            loudness_max_lufs=-13.0,
            provenance_refs=(_EBU_R128, _STREAMING_TARGET),
            notes=(
                "ENGINEERING DEFAULTS pending expert calibration, NOT any "
                "single platform's acceptance contract: the -14 LUFS-class "
                "target with a deliberately wide +/-1.0 LU window models "
                "common streaming normalization practice. The -1 dBTP "
                "ceiling reuses the EBU R 128 published permitted maximum. "
                "44.1/48 kHz, lossless flac/wav, mono/stereo and the title "
                "metadata requirement are platform conventions."
            ),
        ),
        DeliveryProfile(
            profile_id="archive-lossless",
            display_name="Lossless archive delivery",
            description=(
                "Preservation archive transfer: lossless, standardized "
                "rates, original loudness preserved (no normalization "
                "window)."
            ),
            true_peak_ceiling_dbtp=-1.0,
            sample_rates_hz=(44100, 48000, 96000),
            codecs=("flac", "wav"),
            channel_counts=(1, 2),
            required_metadata_fields=("title", "version_id"),
            loudness_min_lufs=None,
            loudness_max_lufs=None,
            provenance_refs=(_V14_QC_SURFACE, _V14_CANONICAL_TIMEBASE),
            notes=(
                "ENGINEERING DEFAULTS pending expert calibration. No "
                "loudness window by design: preservation transfers must not "
                "be loudness-normalized, so only the global BS.1770 silence "
                "gate binds loudness. The -1 dBTP ceiling reuses the EBU "
                "R 128 published permitted maximum as safety headroom. "
                "44.1/48/96 kHz covers original standardized rates plus the "
                "platform's canonical 48 kHz timeline."
            ),
        ),
    )
    catalog = {profile.profile_id: profile for profile in profiles}
    if len(catalog) != len(profiles):
        raise ValueError("duplicate delivery profile id in the seed catalog")
    return catalog


#: The delivery profile catalog. Profiles are data: adding one is a seed
#: content change (new snapshot content hash), never a rule change.
DELIVERY_PROFILES: dict[str, DeliveryProfile] = _build_delivery_profiles()

#: Canonical (sorted) catalog ids; the FormSpec's profile selector enum.
DELIVERY_PROFILE_IDS: tuple[str, ...] = tuple(sorted(DELIVERY_PROFILES))


def missing_required_metadata(
    profile: DeliveryProfile, observed_metadata: Mapping[str, object]
) -> list[str]:
    """Deterministically compute ``metadata.missing_required_fields``.

    Presence semantics only: a required field is missing when the observed
    metadata mapping does not carry the key at all (the rule checks the
    computed list, so the comparison stays inside the closed operator
    vocabulary -- the AST has no set arithmetic by design).
    """
    return sorted(
        {field for field in profile.required_metadata_fields if field not in observed_metadata}
    )


# ------------------------------------------------------------------- rules


def _rule(
    rule_id: str,
    name: str,
    condition: dict[str, object],
    *,
    severity: RuleSeverity,
    description: str,
) -> Rule:
    return Rule(
        rule_id=rule_id,
        name=name,
        condition=condition,
        missing_input_policy=MissingInputPolicy.UNKNOWN,
        severity=severity,
        created_at=SEED_CREATED_AT,
        description=description,
    )


def _with_profile(check: dict[str, object]) -> dict[str, object]:
    """Guard a check so it can only pass with a materialized delivery profile.

    ``exists`` is a pure presence probe, so a missing/unknown profile id (the
    application must not materialize a section for it) makes the ``all``
    FALSE: fail-closed FAIL, never a PASS and never a silent skip.
    """
    return {
        "all": [
            {"exists": [{"var": "delivery_profile.profile_id"}]},
            check,
        ]
    }


def _build_rules() -> tuple[Rule, ...]:
    """The nine deterministic check rules in canonical (sorted id) order.

    Global rules carry ONLY the two published, profile-independent constants
    (-70 LUFS BS.1770 absolute gate; 0.0 dBTP digital full scale). Profile
    rules read every parameter from ``delivery_profile.*`` context vars.
    Missing evidence propagates UNKNOWN (no FAIL alert, never a PASS).
    """
    rules = (
        _rule(
            "audio.delivery-qc.rule.loudness-silence-gate",
            "Loudness silence gate",
            {">=": [{"var": "measurements.loudness_lufs"}, -70.0]},
            severity=RuleSeverity.BLOCKING,
            description=(
                "Compliant iff measurements.loudness_lufs >= -70.0 LUFS, the "
                "absolute gating threshold of the ITU-R BS.1770-5 loudness "
                "measurement. A delivered programme below it contains no "
                "gateable audio and is silence by the metering standard's "
                "own definition; the check is profile-independent."
            ),
        ),
        _rule(
            "audio.delivery-qc.rule.metadata-probe-observed",
            "Metadata probe observed",
            {"==": [{"var": "media.metadata_status"}, "observed"]},
            severity=RuleSeverity.WARNING,
            description=(
                "Compliant iff media.metadata_status == 'observed', the "
                "v1.4 probe_media contract for a successful ffprobe "
                "observation. An 'unavailable' probe means every container "
                "fact (codec, rate, channels) is also missing and those "
                "checks stay UNKNOWN; this WARNING surfaces the probe "
                "failure itself."
            ),
        ),
        _rule(
            "audio.delivery-qc.rule.profile-channel-layout",
            "Delivery profile channel layout",
            _with_profile(
                {
                    "in": [
                        {"var": "measurements.channels"},
                        {"var": "delivery_profile.channel_counts"},
                    ]
                }
            ),
            severity=RuleSeverity.BLOCKING,
            description=(
                "Compliant iff measurements.channels is one of the selected "
                "delivery profile's channel_counts. The allowed layouts are "
                "profile DATA (engineering defaults pending calibration); "
                "no channel count is baked into this rule."
            ),
        ),
        _rule(
            "audio.delivery-qc.rule.profile-codec-format",
            "Delivery profile codec format",
            _with_profile(
                {
                    "in": [
                        {"var": "media.codec"},
                        {"var": "delivery_profile.codecs"},
                    ]
                }
            ),
            severity=RuleSeverity.BLOCKING,
            description=(
                "Compliant iff media.codec is one of the selected delivery "
                "profile's codecs. The codec allowlist is profile DATA; no "
                "codec is baked into this rule."
            ),
        ),
        _rule(
            "audio.delivery-qc.rule.profile-loudness-target",
            "Delivery profile loudness target",
            _with_profile(
                {
                    "any": [
                        # declared non-applicability: BOTH window bounds absent
                        {
                            "all": [
                                {
                                    "not": [
                                        {"exists": [{"var": "delivery_profile.loudness_min_lufs"}]}
                                    ]
                                },
                                {
                                    "not": [
                                        {"exists": [{"var": "delivery_profile.loudness_max_lufs"}]}
                                    ]
                                },
                            ]
                        },
                        # ... or BOTH present and the measurement inside
                        {
                            "all": [
                                {"exists": [{"var": "delivery_profile.loudness_min_lufs"}]},
                                {"exists": [{"var": "delivery_profile.loudness_max_lufs"}]},
                                {
                                    ">=": [
                                        {"var": "measurements.loudness_lufs"},
                                        {"var": "delivery_profile.loudness_min_lufs"},
                                    ]
                                },
                                {
                                    "<=": [
                                        {"var": "measurements.loudness_lufs"},
                                        {"var": "delivery_profile.loudness_max_lufs"},
                                    ]
                                },
                            ]
                        },
                    ]
                }
            ),
            severity=RuleSeverity.BLOCKING,
            description=(
                "Compliant iff measurements.loudness_lufs lies inside the "
                "selected profile's loudness window [loudness_min_lufs, "
                "loudness_max_lufs]. The window is profile DATA compared "
                "against, never a rule constant: r128-broadcast carries the "
                "published EBU R 128 values, streaming-delivery carries an "
                "engineering default pending calibration. A profile that "
                "declares no window (archive-lossless: preservation must "
                "not be normalized) makes this check data-declared "
                "non-applicable while the global silence gate still binds. "
                "A PARTIALLY materialized window (exactly one bound) fails "
                "closed: it is a context-construction bug, not a pass."
            ),
        ),
        _rule(
            "audio.delivery-qc.rule.profile-required-metadata",
            "Delivery profile required metadata",
            _with_profile(
                {"==": [{"var": "metadata.missing_required_fields"}, []]},
            ),
            severity=RuleSeverity.BLOCKING,
            description=(
                "Compliant iff metadata.missing_required_fields == [], i.e. "
                "every metadata field the selected profile requires is "
                "present on the delivered asset. The required-field list is "
                "profile DATA; the application computes the missing set "
                "(seed helper missing_required_metadata) because the closed "
                "operator vocabulary has no set arithmetic by design."
            ),
        ),
        _rule(
            "audio.delivery-qc.rule.profile-sample-rate",
            "Delivery profile sample rate",
            _with_profile(
                {
                    "in": [
                        {"var": "measurements.sample_rate_hz"},
                        {"var": "delivery_profile.sample_rates_hz"},
                    ]
                }
            ),
            severity=RuleSeverity.BLOCKING,
            description=(
                "Compliant iff measurements.sample_rate_hz is one of the "
                "selected delivery profile's sample_rates_hz. The rate list "
                "is profile DATA (engineering defaults pending calibration; "
                "the platform's canonical timeline is 48 kHz); no rate is "
                "baked into this rule."
            ),
        ),
        _rule(
            "audio.delivery-qc.rule.profile-true-peak-ceiling",
            "Delivery profile true peak ceiling",
            _with_profile(
                {
                    "<=": [
                        {"var": "measurements.true_peak_dbtp"},
                        {"var": "delivery_profile.true_peak_ceiling_dbtp"},
                    ]
                }
            ),
            severity=RuleSeverity.BLOCKING,
            description=(
                "Compliant iff measurements.true_peak_dbtp <= the selected "
                "profile's true_peak_ceiling_dbtp (BS.1770-5 true-peak "
                "level). The ceiling is profile DATA: -1 dBTP is the "
                "published EBU R 128 permitted maximum; every profile in "
                "the catalog currently adopts it, but the number is "
                "compared against, never baked in."
            ),
        ),
        _rule(
            "audio.delivery-qc.rule.true-peak-digital-full-scale",
            "True peak digital full scale",
            {"<=": [{"var": "measurements.true_peak_dbtp"}, 0.0]},
            severity=RuleSeverity.BLOCKING,
            description=(
                "Compliant iff measurements.true_peak_dbtp <= 0.0 dBTP. "
                "0 dBTP is digital full scale, the overload reference of "
                "the ITU-R BS.1770-5 true-peak measurement; a reading above "
                "it marks inter-sample overs regardless of any delivery "
                "profile. Profile-specific ceilings (e.g. -1 dBTP) are "
                "enforced by rule.profile-true-peak-ceiling, not here."
            ),
        ),
    )
    return tuple(sorted(rules, key=lambda r: r.rule_id))


# -------------------------------------------------------------- primitives


def _primitive(
    primitive_id: str,
    kind: PrimitiveKind,
    authority: Authority,
    risk: RiskLevel,
    *,
    name: str,
    goal: str,
    description: str = "",
    rule_ids: tuple[str, ...] = (),
    provenance_refs: tuple[SourceRef, ...] = (),
    applicability: Applicability | None = None,
) -> HarnessPrimitive:
    return HarnessPrimitive(
        primitive_id=primitive_id,
        kind=kind,
        name=name,
        authority=authority,
        risk_level=risk,
        status=LifecycleStatus.ACTIVE,
        goal=goal,
        created_at=SEED_CREATED_AT,
        updated_at=SEED_CREATED_AT,
        description=description,
        rule_ids=rule_ids,
        provenance_refs=provenance_refs,
        applicability=applicability,
    )


def _build_primitives() -> tuple[HarnessPrimitive, ...]:
    """The delivery-QC knowledge base.

    Only the two BS.1770 measurement-semantics facts are CONSTRAINT/HARD
    (published standard values). Everything profile-parameterized is a
    CONDITIONAL technique: executable logic whose numbers live in profile
    data (r128-broadcast's values are published; the others are engineering
    defaults pending calibration). Soft knowledge (checklist, failure mode,
    remediation) never binds rules.
    """
    applicability = Applicability(
        task_kinds=("delivery_qc",),
        asset_types=("audio",),
    )
    return (
        # -- executable checks: published, profile-independent --------------
        _primitive(
            "audio.delivery-qc.constraint.loudness-silence-gate",
            PrimitiveKind.CONSTRAINT,
            Authority.HARD,
            RiskLevel.HIGH,
            name="Loudness silence gate",
            goal="Reject delivered programmes below the BS.1770 absolute gate.",
            description=(
                "Hard, standard-published fact: the BS.1770-5 gating "
                "measurement excludes blocks below -70 LUFS; a delivered "
                "programme measuring below the absolute gate is silence by "
                "the standard's own definition. Profile-independent."
            ),
            rule_ids=("audio.delivery-qc.rule.loudness-silence-gate",),
            provenance_refs=(_BS1770,),
            applicability=Applicability(
                task_kinds=("delivery_qc",),
                asset_types=("audio",),
                required_capabilities=("loudness_meter",),
            ),
        ),
        _primitive(
            "audio.delivery-qc.constraint.digital-full-scale",
            PrimitiveKind.CONSTRAINT,
            Authority.HARD,
            RiskLevel.HIGH,
            name="Digital full scale true peak",
            goal="Reject delivered audio whose true peak exceeds digital full scale.",
            description=(
                "Hard, standard-published fact: 0 dBTP is digital full "
                "scale in the ITU-R BS.1770-5 true-peak measurement; a "
                "reading above it marks inter-sample overs for any delivery "
                "profile. Profile-specific headroom ceilings are separate, "
                "profile-data-driven techniques."
            ),
            rule_ids=("audio.delivery-qc.rule.true-peak-digital-full-scale",),
            provenance_refs=(_BS1770,),
            applicability=Applicability(
                task_kinds=("delivery_qc",),
                asset_types=("audio",),
                required_capabilities=("true_peak_meter",),
            ),
        ),
        # -- executable checks: profile-parameterized techniques ------------
        _primitive(
            "audio.delivery-qc.technique.profile-true-peak-ceiling",
            PrimitiveKind.TECHNIQUE,
            Authority.CONDITIONAL,
            RiskLevel.MEDIUM,
            name="Delivery profile true peak ceiling",
            goal="Enforce the true-peak ceiling of the declared delivery profile.",
            description=(
                "The rule compares measurements.true_peak_dbtp against the "
                "profile's ceiling from the evaluation context. CONDITIONAL "
                "because the number is profile DATA: -1 dBTP is published "
                "(EBU R 128) and every current profile adopts it, but the "
                "technique itself asserts no number."
            ),
            rule_ids=("audio.delivery-qc.rule.profile-true-peak-ceiling",),
            provenance_refs=(_EBU_R128, _BS1770, _V14_QC_SURFACE),
            applicability=Applicability(
                task_kinds=("delivery_qc",),
                asset_types=("audio",),
                required_capabilities=("true_peak_meter",),
            ),
        ),
        _primitive(
            "audio.delivery-qc.technique.profile-loudness-target",
            PrimitiveKind.TECHNIQUE,
            Authority.CONDITIONAL,
            RiskLevel.MEDIUM,
            name="Delivery profile loudness target",
            goal="Enforce the loudness window of the declared delivery profile.",
            description=(
                "The rule compares measurements.loudness_lufs against the "
                "profile's [min, max] window from the evaluation context. "
                "CONDITIONAL because the window is profile DATA: r128-"
                "broadcast carries the published -23 LUFS +/-0.5 LU; "
                "streaming-delivery carries an engineering default "
                "(-14-class, +/-1.0 LU) pending calibration; archive-lossless "
                "declares no window on purpose. No single platform's "
                "acceptance number is generalized."
            ),
            rule_ids=("audio.delivery-qc.rule.profile-loudness-target",),
            provenance_refs=(_EBU_R128, _BS1770, _STREAMING_TARGET),
            applicability=Applicability(
                task_kinds=("delivery_qc",),
                asset_types=("audio",),
                required_capabilities=("loudness_meter",),
            ),
        ),
        _primitive(
            "audio.delivery-qc.technique.profile-codec-format",
            PrimitiveKind.TECHNIQUE,
            Authority.CONDITIONAL,
            RiskLevel.MEDIUM,
            name="Delivery profile codec format",
            goal="Enforce the codec allowlist of the declared delivery profile.",
            description=(
                "ENGINEERING DEFAULT (no external standard mandates a "
                "delivery codec): the current profiles require lossless "
                "flac/wav to avoid generation loss in re-encoding; the "
                "allowlist lives entirely in profile data pending expert "
                "calibration."
            ),
            rule_ids=("audio.delivery-qc.rule.profile-codec-format",),
            provenance_refs=(_V14_QC_SURFACE,),
            applicability=Applicability(
                task_kinds=("delivery_qc",),
                asset_types=("audio",),
                required_capabilities=("media_probe",),
            ),
        ),
        _primitive(
            "audio.delivery-qc.technique.profile-channel-layout",
            PrimitiveKind.TECHNIQUE,
            Authority.CONDITIONAL,
            RiskLevel.MEDIUM,
            name="Delivery profile channel layout",
            goal="Enforce the channel layout of the declared delivery profile.",
            description=(
                "ENGINEERING DEFAULT: mono/stereo (channel counts 1-2) is "
                "the platform's current delivery surface; the allowed "
                "counts live entirely in profile data pending calibration "
                "(multichannel delivery would be a new profile, never a "
                "rule change)."
            ),
            rule_ids=("audio.delivery-qc.rule.profile-channel-layout",),
            provenance_refs=(_V14_QC_SURFACE,),
            applicability=Applicability(
                task_kinds=("delivery_qc",),
                asset_types=("audio",),
                required_capabilities=("media_probe",),
            ),
        ),
        _primitive(
            "audio.delivery-qc.technique.profile-sample-rate",
            PrimitiveKind.TECHNIQUE,
            Authority.CONDITIONAL,
            RiskLevel.MEDIUM,
            name="Delivery profile sample rate",
            goal="Enforce the sample-rate list of the declared delivery profile.",
            description=(
                "ENGINEERING DEFAULT: rates are profile data aligned with "
                "the platform's canonical 48 kHz timeline (broadcast 48 kHz "
                "only; streaming 44.1/48 kHz; archive adds 96 kHz "
                "preservation); no rate is baked into the rule."
            ),
            rule_ids=("audio.delivery-qc.rule.profile-sample-rate",),
            provenance_refs=(_V14_QC_SURFACE, _V14_CANONICAL_TIMEBASE),
            applicability=Applicability(
                task_kinds=("delivery_qc",),
                asset_types=("audio",),
                required_capabilities=("media_probe",),
            ),
        ),
        _primitive(
            "audio.delivery-qc.technique.profile-required-metadata",
            PrimitiveKind.TECHNIQUE,
            Authority.CONDITIONAL,
            RiskLevel.MEDIUM,
            name="Delivery profile required metadata",
            goal="Enforce the required-metadata list of the declared delivery profile.",
            description=(
                "ENGINEERING DEFAULT: required fields (title, version_id) "
                "mirror the metadata keys the v1.4 QC surfaces key "
                "deliveries by; the list lives entirely in profile data. "
                "The rule checks metadata.missing_required_fields == [] -- "
                "the application computes that list with the seed helper "
                "because the rule AST has no set arithmetic."
            ),
            rule_ids=("audio.delivery-qc.rule.profile-required-metadata",),
            provenance_refs=(_V14_QC_SURFACE,),
            applicability=Applicability(
                task_kinds=("delivery_qc",),
                asset_types=("audio",),
                required_capabilities=("media_probe",),
            ),
        ),
        _primitive(
            "audio.delivery-qc.technique.metadata-probe-status",
            PrimitiveKind.TECHNIQUE,
            Authority.CONDITIONAL,
            RiskLevel.LOW,
            name="Metadata probe status",
            goal="Surface a failed media probe instead of hiding it behind UNKNOWNs.",
            description=(
                "The v1.4 probe_media contract reports metadata_status "
                "'observed' or 'unavailable'. An unavailable probe leaves "
                "every container fact missing (those checks stay UNKNOWN); "
                "this WARNING-severity technique surfaces the probe failure "
                "itself so the operator sees WHY evidence is missing."
            ),
            rule_ids=("audio.delivery-qc.rule.metadata-probe-observed",),
            provenance_refs=(_V14_QC_SURFACE,),
            applicability=Applicability(
                task_kinds=("delivery_qc",),
                asset_types=("audio",),
                required_capabilities=("media_probe",),
            ),
        ),
        # -- procedural knowledge (no rules) --------------------------------
        _primitive(
            "audio.delivery-qc.workflow.certify-delivery",
            PrimitiveKind.WORKFLOW,
            Authority.PROCEDURAL,
            RiskLevel.MEDIUM,
            name="Certify delivery workflow",
            goal="Certify a delivered asset against its declared delivery profile.",
            description=(
                "1) probe container facts (probe_media: codec, sample rate, "
                "channels, metadata_status); 2) run BS.1770 measurement "
                "(true peak + integrated loudness); 3) resolve the "
                "operator's delivery profile against the catalog -- "
                "fail-closed, unknown/missing ids materialize NO profile "
                "section; 4) assemble the evaluation context (measurements "
                "+ media + metadata.missing_required_fields + "
                "delivery_profile); 5) evaluate the nine rules in canonical "
                "order; 6) apply the certify-delivery decision model. "
                "Mirrors the v1.4 analysis job flow without adding a "
                "second workflow engine."
            ),
            provenance_refs=(_V14_QC_SURFACE,),
            applicability=applicability,
        ),
        _primitive(
            "audio.delivery-qc.decision-model.certify-delivery",
            PrimitiveKind.DECISION_MODEL,
            Authority.PROCEDURAL,
            RiskLevel.MEDIUM,
            name="Certify delivery decision model",
            goal="Certify, reject or escalate a delivery deterministically from rule outcomes.",
            description=(
                "Decision table: every BLOCKING rule PASS and no UNKNOWN -> "
                "certify for the declared profile. Any BLOCKING rule FAIL -> "
                "reject citing the rule id and its trace (including the "
                "profile rules' fail-closed FAIL when no profile resolved). "
                "Any rule UNKNOWN (missing measurement) -> escalate for "
                "manual inspection or re-run; missing evidence never "
                "auto-certifies. WARNING rule FAIL alone -> certify with "
                "notes for the operator."
            ),
            applicability=applicability,
        ),
        _primitive(
            "audio.delivery-qc.validation.profile-resolution",
            PrimitiveKind.VALIDATION,
            Authority.PROCEDURAL,
            RiskLevel.MEDIUM,
            name="Profile resolution validation",
            goal="Fail closed when the declared delivery profile cannot be resolved.",
            description=(
                "Resolve delivery_profile_id (operator input) against the "
                "seed profile catalog BEFORE evaluation. Unknown or missing "
                "id -> do NOT materialize a delivery_profile section and do "
                "NOT guess a default profile: every profile rule then FAILs "
                "(fail-closed) and the delivery is rejected. Known id -> "
                "materialize the COMPLETE parameter set "
                "(profile.context_parameters()) and compute "
                "metadata.missing_required_fields via the seed helper over "
                "the observed metadata. A partially materialized profile is "
                "a context-construction bug that can never pass: a missing "
                "single parameter leaves its rule UNKNOWN (escalate), and a "
                "half-materialized loudness window fails closed outright."
            ),
            provenance_refs=(_V14_QC_SURFACE,),
            applicability=applicability,
        ),
        _primitive(
            "audio.delivery-qc.checklist.loudness-range-review",
            PrimitiveKind.CHECKLIST,
            Authority.PROCEDURAL,
            RiskLevel.LOW,
            name="Loudness range review checklist",
            goal="Review dynamic range on deliveries where it matters, by ear and meter.",
            description=(
                "Human/assisted steps: read measurements.loudness_range_lu "
                "(BS.1770 LRA, emitted by audio_kernel.LoudnessMeter), "
                "check over-compression by ear against the reference "
                "master, verify no gated-dropouts in quiet passages. NO "
                "automated rule: no published or calibrated LRA bound "
                "exists for these profiles, so this knowledge can never "
                "raise an alert until such a bound is calibrated into "
                "profile data."
            ),
            applicability=applicability,
        ),
        # -- soft knowledge (never rule-bearing) ----------------------------
        _primitive(
            "audio.delivery-qc.failure-mode.over-compressed-master",
            PrimitiveKind.FAILURE_MODE,
            Authority.DESCRIPTIVE,
            RiskLevel.MEDIUM,
            name="Over-compressed master failure mode",
            goal="Recognize a delivery that meets its loudness target only by destroying dynamics.",
            description=(
                "Symptoms: very low loudness_range_lu, fatiguing "
                "wall-of-sound, transient loss audible on percussion. "
                "Descriptive only: meeting a profile's loudness window by "
                "over-compression is a quality failure the current "
                "measurement surface cannot bound; no rule can express it "
                "without a calibrated LRA threshold."
            ),
            applicability=applicability,
        ),
        _primitive(
            "audio.delivery-qc.remediation.profile-mismatch",
            PrimitiveKind.REMEDIATION,
            Authority.SUGGESTION,
            RiskLevel.MEDIUM,
            name="Profile mismatch remediation",
            goal="Recover a delivery that violates its declared delivery profile.",
            description=(
                "Ordered suggestions: 1) re-master to the declared profile "
                "(loudness normalization and/or re-true-peak-limiting from "
                "the pre-master); 2) re-encode/re-wrap to the profile's "
                "codec/rate/channels from the lossless master; 3) complete "
                "the missing metadata fields; 4) if the deliverable is "
                "intentionally different, re-declare the correct profile "
                "and re-run -- never edit the profile numbers to fit the "
                "asset. Suggestion authority: never automatic."
            ),
            applicability=applicability,
        ),
    )


# ----------------------------------------------------------------- formspec


def _build_formspec() -> FormSpec:
    """Operator intake form: profile selection plus advisory context.

    The profile selector is the one required decision; its options are
    generated from the seed catalog so the form can never offer an
    unresolvable profile id. Advisory inputs never loosen the hard rules.
    """
    options = tuple(
        FormOption(
            profile.profile_id,
            profile.display_name,
            profile.notes,
        )
        for profile in (DELIVERY_PROFILES[pid] for pid in DELIVERY_PROFILE_IDS)
    )
    return FormSpec(
        formspec_id="audio.delivery-qc.form.certify-delivery",
        title="Delivery QC",
        description=(
            "Operator context for a delivery certification. The delivery "
            "profile is a required declaration; unknown or missing profiles "
            "fail closed, and advisory inputs never loosen the hard rules."
        ),
        fields=(
            FormField(
                field_id="delivery_profile_id",
                widget=FormWidget.SINGLE_SELECT,
                label="Delivery profile",
                value_schema={
                    "type": "string",
                    "enum": list(DELIVERY_PROFILE_IDS),
                    "description": (
                        "The technical delivery target this asset is certified against."
                    ),
                },
                options=options,
                presentation={"display_group": "delivery_target"},
                help_text=(
                    "Profile parameters (loudness window, peak ceiling, "
                    "rates, codecs, channels, required metadata) are "
                    "evaluated from the profile data; an unresolvable "
                    "profile rejects the delivery fail-closed."
                ),
            ),
            FormField(
                field_id="delivery_notes",
                widget=FormWidget.TEXT_SHORT,
                label="Delivery notes",
                value_schema={
                    "type": "string",
                    "minLength": 0,
                    "maxLength": 500,
                    "description": "Advisory free-text context for the operator.",
                },
                required=False,
                presentation={"display_group": "context"},
                help_text="Advisory only; notes never influence rule outcomes.",
            ),
            FormField(
                field_id="evidence_policy",
                widget=FormWidget.EXPLANATION,
                label="Evidence policy",
                value_schema={
                    "type": "string",
                    "const": "missing-measurements-stay-unknown",
                },
                required=False,
                presentation={"display_group": "policy"},
                help_text=(
                    "Checks never alert without evidence: a missing "
                    "measurement yields UNKNOWN, which escalates instead of "
                    "certifying or rejecting."
                ),
            ),
        ),
    )


# -------------------------------------------------------------- assembly


@dataclass(frozen=True)
class DeliveryQCSeed:
    """The assembled ``audio.delivery-qc`` authoring state.

    Holds only frozen contract records (plus the profile catalog as seed
    data); ``authoring()`` hands the corpus to the standard compiler and
    ``register`` flows go through the standard registry ports. There is no
    seed-specific execution path anywhere.
    """

    package: HarnessPackage
    version: HarnessVersion
    primitives: tuple[HarnessPrimitive, ...]
    rules: tuple[Rule, ...]
    formspec: FormSpec
    profiles: tuple[DeliveryProfile, ...]
    required_tools: tuple[str, ...] = ("loudness_meter", "media_probe")

    @property
    def version_id(self) -> str:
        return self.version.version_id

    def authoring(self) -> hcomp.PackageAuthoring:
        return hcomp.PackageAuthoring(
            package=self.package,
            version=self.version,
            primitives=self.primitives,
            rules=self.rules,
            required_tools=self.required_tools,
        )

    def rule_index(self) -> dict[str, Rule]:
        return {rule.rule_id: rule for rule in self.rules}


def build_delivery_qc_seed() -> DeliveryQCSeed:
    """Assemble the seed (pure function: deterministic, no I/O)."""
    primitives = _build_primitives()
    return DeliveryQCSeed(
        package=HarnessPackage(
            package_id=SEED_PACKAGE_ID,
            display_name="Delivery QC",
            description=(
                "Technical delivery quality-control harness: deterministic, "
                "replayable checks of format, channels, sample rate, true "
                "peak, loudness and metadata against a configurable "
                "delivery profile, over the platform's existing analysis "
                "measurements (BS.1770 loudness/true peak, media probe)."
            ),
            depends_on=(),
            created_at=SEED_CREATED_AT,
            updated_at=SEED_CREATED_AT,
        ),
        version=HarnessVersion(
            package_id=SEED_PACKAGE_ID,
            version=SEED_VERSION,
            status=LifecycleStatus.ACTIVE,
            execution_mode=DEFAULT_EXECUTION_MODE,
            risk_level=RiskLevel.MEDIUM,
            primitive_ids=tuple(sorted(p.primitive_id for p in primitives)),
            created_at=SEED_CREATED_AT,
            created_by="seed:audio-harness/p0-13",
        ),
        primitives=primitives,
        rules=_build_rules(),
        formspec=_build_formspec(),
        profiles=tuple(DELIVERY_PROFILES[pid] for pid in DELIVERY_PROFILE_IDS),
    )


def compile_delivery_qc_snapshot(
    seed: DeliveryQCSeed | None = None,
    *,
    snapshot_id: str = DEFAULT_SNAPSHOT_ID,
    compiled_at: str = SEED_CREATED_AT,
) -> HarnessSnapshot:
    """Compile the seed through the standard P0-04 compiler.

    Deterministic: identical seed content compiles to an identical snapshot
    content hash (``snapshot_id``/``compiled_at`` are registry identity).
    """
    the_seed = seed if seed is not None else build_delivery_qc_seed()
    return hcomp.compile_snapshot(
        {the_seed.package.package_id: the_seed.authoring()},
        the_seed.package.package_id,
        snapshot_id=snapshot_id,
        compiled_at=compiled_at,
        tool_catalog=DELIVERY_QC_TOOL_CATALOG,
    )


class _RegistryWithUnitOfWork(Protocol):
    """The only seam seeds need: any registry exposing the P0-03 UoW."""

    def unit_of_work(self) -> HarnessRegistryUnitOfWork: ...


def register_delivery_qc(
    registry: _RegistryWithUnitOfWork,
    *,
    alias: AliasKind | str = AliasKind.ACTIVE,
    snapshot_id: str = DEFAULT_SNAPSHOT_ID,
    compiled_at: str = SEED_CREATED_AT,
    registered_by: str = "seed:audio-harness/p0-13",
) -> HarnessSnapshot:
    """Compile and register the seed, then point ``alias`` at it (revision 1).

    One unit of work: package + version + verified snapshot + alias move
    commit atomically. The seed version ships ACTIVE because its authoring
    lifecycle (draft -> ... -> shadow) completed offline; the ACTIVE alias is
    therefore immediately resolvable into a :class:`HarnessPin` (P0-05).
    """
    the_seed = build_delivery_qc_seed()
    alias_kind = coerce_enum(AliasKind, alias, "alias kind")
    snapshot = compile_delivery_qc_snapshot(
        the_seed, snapshot_id=snapshot_id, compiled_at=compiled_at
    )
    with registry.unit_of_work() as uow:
        uow.packages.add(the_seed.package)
        uow.versions.add(the_seed.version)
        uow.snapshots.add(snapshot)
        uow.aliases.set(
            HarnessAlias(
                package_id=SEED_PACKAGE_ID,
                alias=alias_kind,
                version_id=the_seed.version_id,
                updated_at=compiled_at,
                updated_by=registered_by,
            ),
            expected_revision=0,
        )
        uow.commit()
    return snapshot
