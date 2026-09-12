"""The ``audio.source-inspection`` seed harness (P0-12).

The first replayable professional harness: deterministic checks over the
recording source of an operation. It performs NO DSP of its own -- every rule
reads measurement keys that the v1.4 analysis surface already emits, so
"Harness re-uses existing analyzer" holds by construction:

* ``measurements.true_peak_dbtp``  -- ``audio_kernel`` ``LoudnessMeter.true_peak_dbtp``
  (ITU-R BS.1770 true-peak level, dBTP);
* ``measurements.loudness_lufs``   -- ``LoudnessMeter.integrated_lufs``
  (ITU-R BS.1770 integrated loudness, LUFS);
* ``measurements.sample_rate_hz`` / ``measurements.channels`` /
  ``measurements.duration_seconds`` / ``media.codec`` --
  ``burmese_music.application.library.probe_media`` (ffprobe observation).

Knowledge provenance is explicit and auditable (task boundary: no invented
artistic thresholds, no fabricated sources):

* HARD constraints cite published standard values only:
  ``-1 dBTP`` permitted maximum true peak (EBU R 128 v5.0) and the ``-70 LUFS``
  absolute gating threshold of the BS.1770 loudness measurement
  (ITU-R BS.1770-5). Both standards are pinned in the repository's L3
  reference catalog (``07_L3_REFERENCE_CATALOG.md``).
* The sample-rate floor (44100 Hz) and the lossless codec preference
  (``flac``/``wav``) are ENGINEERING DEFAULTS with no external standard behind
  them; they are therefore downgraded to CONDITIONAL techniques with WARNING
  severity and production-evidence provenance, and are flagged for expert
  calibration.
* Noise-floor and phase-correlation knowledge is descriptive/procedural only:
  the v1.4 analysis surface emits no such measurement, so that knowledge can
  never bind a rule and never raises an alert.

False-positive guard: every check rule is written in COMPLIANCE polarity
(PASS = compliant, FAIL = violation detected) with
``MissingInputPolicy.UNKNOWN``. Missing evidence therefore never produces a
FAIL alert -- the outcome stays an explicit UNKNOWN that the decision model
escalates, and never a PASS either (the policy vocabulary cannot yield PASS).

Replay alignment (read-only): rule ids, evaluation context shape and outcomes
follow the committed P0-14 replay assets
``eval/harness/cases/audio-source-inspection-seed.json`` and
``eval/harness/baselines/audio-source-inspection-seed.replay.json``:
``rule.true-peak-ceiling`` FAILs at 0.0 dBTP and PASSes at -1.5 dBTP,
``rule.sample-rate-floor`` PASSes at 44100/48000 Hz, and
``rule.codec-allowlist`` PASSes ``wav`` and FAILs ``mp3``.
"""

from __future__ import annotations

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
    "SOURCE_INSPECTION_RULE_IDS",
    "SOURCE_INSPECTION_TOOL_CATALOG",
    "SourceInspectionSeed",
    "build_source_inspection_seed",
    "compile_source_inspection_snapshot",
    "register_source_inspection",
]

#: Seed identity (aligned with the committed replay assets).
SEED_PACKAGE_ID = "audio.source-inspection"
SEED_VERSION = "1.0.0"

#: Deterministic authoring instant; also the default compile/register stamp.
#: Content hashes must never depend on wall-clock time, so the whole seed
#: carries one frozen timestamp.
SEED_CREATED_AT = "2026-09-12T08:00:00+00:00"

#: Default snapshot identity for one compilation of the seed.
DEFAULT_SNAPSHOT_ID = "snapshot.audio.source-inspection-1.0.0"

#: The four check rules, in canonical (sorted) order.
SOURCE_INSPECTION_RULE_IDS: tuple[str, ...] = (
    "audio.source-inspection.rule.codec-allowlist",
    "audio.source-inspection.rule.loudness-silence-gate",
    "audio.source-inspection.rule.sample-rate-floor",
    "audio.source-inspection.rule.true-peak-ceiling",
)

#: Tool catalog the release validates against (P0-04 capability check). The
#: loudness meter provides BS.1770 loudness AND true peak; the media probe is
#: the ffprobe observation surface (``probe_media``).
SOURCE_INSPECTION_TOOL_CATALOG: dict[str, tuple[str, ...]] = {
    "loudness_meter": ("loudness_meter", "true_peak_meter"),
    "media_probe": ("media_probe",),
}

_EBU_R128 = SourceRef("standard:ebu-r128-v5.0", SourceKind.STANDARD)
_BS1770 = SourceRef("standard:itu-r-bs1770-5", SourceKind.STANDARD)
_CANONICAL_TIMEBASE = SourceRef(
    "production:v1.4-canonical-timebase-48000hz", SourceKind.PRODUCTION_EVIDENCE
)
_INGEST_CODEC_SURFACE = SourceRef(
    "production:v1.4-ingest-codec-surface", SourceKind.PRODUCTION_EVIDENCE
)
_V14_ANALYSIS_FLOW = SourceRef("production:v1.4-analysis-job-flow", SourceKind.PRODUCTION_EVIDENCE)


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


def _build_rules() -> tuple[Rule, ...]:
    """The four deterministic check rules in canonical (sorted id) order.

    Every rule is data over the closed operator vocabulary; missing evidence
    propagates UNKNOWN (no FAIL alert without evidence, never a PASS).
    """
    rules = (
        _rule(
            "audio.source-inspection.rule.true-peak-ceiling",
            "True peak ceiling",
            {"<=": [{"var": "measurements.true_peak_dbtp"}, -1.0]},
            severity=RuleSeverity.BLOCKING,
            description=(
                "Compliant iff measurements.true_peak_dbtp <= -1.0 dBTP. "
                "-1 dBTP is the permitted maximum true peak level published in "
                "EBU R 128 v5.0; the true-peak level itself is measured per "
                "ITU-R BS.1770-5. A source at or above 0 dBTP has reached "
                "digital full scale (clipping); the ceiling keeps at least "
                "1 dB of inter-sample headroom."
            ),
        ),
        _rule(
            "audio.source-inspection.rule.loudness-silence-gate",
            "Loudness silence gate",
            {">=": [{"var": "measurements.loudness_lufs"}, -70.0]},
            severity=RuleSeverity.BLOCKING,
            description=(
                "Compliant iff measurements.loudness_lufs >= -70.0 LUFS. "
                "-70 LUFS is the absolute gating threshold of the ITU-R "
                "BS.1770-5 loudness measurement: a programme whose integrated "
                "loudness lies below it contains no gateable programme audio "
                "and is treated as silence by the metering standard itself."
            ),
        ),
        _rule(
            "audio.source-inspection.rule.sample-rate-floor",
            "Sample rate floor",
            {">=": [{"var": "measurements.sample_rate_hz"}, 44100]},
            severity=RuleSeverity.WARNING,
            description=(
                "Compliant iff measurements.sample_rate_hz >= 44100. "
                "ENGINEERING DEFAULT: 44100 Hz is the lowest standardized "
                "audio rate (it still carries the full audible band) and the "
                "platform's canonical processing timeline is 48 kHz; lower "
                "rates must be upsampled with band loss. No external standard "
                "mandates an upload minimum, hence WARNING severity."
            ),
        ),
        _rule(
            "audio.source-inspection.rule.codec-allowlist",
            "Lossless codec allowlist",
            {"in": [{"var": "media.codec"}, ["flac", "wav"]]},
            severity=RuleSeverity.WARNING,
            description=(
                "Compliant iff media.codec is flac or wav (the lossless "
                "codecs the platform's ingest surface observes). ENGINEERING "
                "DEFAULT: processing and re-encoding a lossy source (mp3 and "
                "relatives) compounds generation loss; no standard forbids "
                "lossy sources, hence WARNING severity."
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
    """The source-inspection knowledge base.

    Kinds are the real contract vocabulary and every kind/authority pair sits
    inside ``KIND_ALLOWED_AUTHORITIES``; only CONSTRAINT/STANDARD/TECHNIQUE
    primitives bind rules, and the two hard constraints cite their standards.
    """
    applicability = Applicability(
        task_kinds=("source_inspection",),
        asset_types=("audio",),
    )
    return (
        # -- executable checks (rule-bearing) ------------------------------
        _primitive(
            "audio.source-inspection.constraint.true-peak-ceiling",
            PrimitiveKind.CONSTRAINT,
            Authority.HARD,
            RiskLevel.HIGH,
            name="True peak ceiling",
            goal=(
                "Reject sources whose true peak exceeds the EBU R 128 permitted maximum of -1 dBTP."
            ),
            description=(
                "Hard, standard-published fact: the permitted maximum true "
                "peak level for an audio programme is -1 dBTP (EBU R 128 "
                "v5.0), measured as the BS.1770-5 true-peak level. Covers "
                "both the clipping check (0 dBTP is digital full scale) and "
                "the minimum defensible headroom."
            ),
            rule_ids=("audio.source-inspection.rule.true-peak-ceiling",),
            provenance_refs=(_EBU_R128, _BS1770),
            applicability=Applicability(
                task_kinds=("source_inspection",),
                asset_types=("audio",),
                required_capabilities=("true_peak_meter",),
            ),
        ),
        _primitive(
            "audio.source-inspection.constraint.loudness-silence-gate",
            PrimitiveKind.CONSTRAINT,
            Authority.HARD,
            RiskLevel.HIGH,
            name="Loudness silence gate",
            goal="Reject sources whose integrated loudness falls below the BS.1770 absolute gate.",
            description=(
                "Hard, standard-published fact: the BS.1770-5 gating "
                "measurement excludes blocks below -70 LUFS; a programme "
                "measuring below that absolute gate is silence by the "
                "standard's own definition and carries no usable audio."
            ),
            rule_ids=("audio.source-inspection.rule.loudness-silence-gate",),
            provenance_refs=(_BS1770,),
            applicability=Applicability(
                task_kinds=("source_inspection",),
                asset_types=("audio",),
                required_capabilities=("loudness_meter",),
            ),
        ),
        _primitive(
            "audio.source-inspection.technique.sample-rate-floor",
            PrimitiveKind.TECHNIQUE,
            Authority.CONDITIONAL,
            RiskLevel.MEDIUM,
            name="Sample rate floor",
            goal=(
                "Flag sources below the base standardized sample rate before "
                "canonical 48 kHz processing."
            ),
            description=(
                "ENGINEERING DEFAULT (no external standard): accept 44100 Hz "
                "and above; below that, resampling into the canonical 48 kHz "
                "timeline cannot recover the lost band. Suggestion-grade "
                "technique pending expert calibration."
            ),
            rule_ids=("audio.source-inspection.rule.sample-rate-floor",),
            provenance_refs=(_CANONICAL_TIMEBASE,),
            applicability=Applicability(
                task_kinds=("source_inspection",),
                asset_types=("audio",),
                required_capabilities=("media_probe",),
            ),
        ),
        _primitive(
            "audio.source-inspection.technique.codec-allowlist",
            PrimitiveKind.TECHNIQUE,
            Authority.CONDITIONAL,
            RiskLevel.MEDIUM,
            name="Lossless codec allowlist",
            goal="Prefer lossless source codecs whenever downstream processing will re-encode.",
            description=(
                "ENGINEERING DEFAULT (no external standard): lossy sources "
                "compound generation loss through the processing chain. "
                "Suggestion-grade technique pending expert calibration."
            ),
            rule_ids=("audio.source-inspection.rule.codec-allowlist",),
            provenance_refs=(_INGEST_CODEC_SURFACE,),
            applicability=Applicability(
                task_kinds=("source_inspection",),
                asset_types=("audio",),
                required_capabilities=("media_probe",),
            ),
        ),
        # -- procedural knowledge (no rules) --------------------------------
        _primitive(
            "audio.source-inspection.workflow.inspect-source",
            PrimitiveKind.WORKFLOW,
            Authority.PROCEDURAL,
            RiskLevel.MEDIUM,
            name="Inspect source workflow",
            goal="Inspect a recording source in a deterministic order before any processing.",
            description=(
                "1) probe container facts (probe_media: codec, sample rate, "
                "channels, duration); 2) run BS.1770 loudness measurement "
                "(true peak + integrated loudness); 3) evaluate the four "
                "check rules fail-closed; 4) apply the accept-source decision "
                "model. Mirrors the v1.4 analysis job flow without adding a "
                "second workflow engine."
            ),
            provenance_refs=(_V14_ANALYSIS_FLOW,),
            applicability=applicability,
        ),
        _primitive(
            "audio.source-inspection.decision-model.accept-source",
            PrimitiveKind.DECISION_MODEL,
            Authority.PROCEDURAL,
            RiskLevel.MEDIUM,
            name="Accept source decision model",
            goal="Accept, reject or escalate a source deterministically from rule outcomes.",
            description=(
                "Decision table: every BLOCKING rule PASS and no UNKNOWN -> "
                "accept. Any BLOCKING rule FAIL -> reject citing the rule id "
                "and its trace. Any rule UNKNOWN (missing measurement) -> "
                "escalate for manual inspection or re-run the analysis; "
                "missing evidence never auto-accepts (fail-closed). WARNING "
                "rule FAILs alone -> accept with notes for the operator."
            ),
            applicability=applicability,
        ),
        _primitive(
            "audio.source-inspection.validation.measurement-completeness",
            PrimitiveKind.VALIDATION,
            Authority.PROCEDURAL,
            RiskLevel.LOW,
            name="Measurement completeness validation",
            goal="Verify every measurement the rules reference exists before evaluation.",
            description=(
                "Required keys: measurements.true_peak_dbtp, "
                "measurements.loudness_lufs, measurements.sample_rate_hz, "
                "media.codec. A missing key maps to an explicit UNKNOWN "
                "outcome through the rule's missing-input policy (never "
                "PASS); probe_media reports metadata_status 'unavailable' "
                "when the probe itself could not observe the file."
            ),
            applicability=applicability,
        ),
        _primitive(
            "audio.source-inspection.checklist.phase-inspection",
            PrimitiveKind.CHECKLIST,
            Authority.PROCEDURAL,
            RiskLevel.LOW,
            name="Phase inspection checklist",
            goal=(
                "Catch mono-incompatibility and phase cancellation before "
                "accepting a stereo source."
            ),
            description=(
                "Human/assisted steps for sources with channels >= 2: check "
                "mono-compatibility by summation, listen for frequency "
                "hollowing typical of phase cancellation, verify channel "
                "wiring. NO automated rule: the v1.4 analysis surface emits "
                "no phase-correlation measurement, so this knowledge can "
                "never raise an alert until such a measurement exists."
            ),
            applicability=applicability,
        ),
        # -- soft knowledge (never rule-bearing) ----------------------------
        _primitive(
            "audio.source-inspection.failure-mode.high-noise-floor",
            PrimitiveKind.FAILURE_MODE,
            Authority.DESCRIPTIVE,
            RiskLevel.MEDIUM,
            name="High noise floor failure mode",
            goal="Recognize an elevated noise floor in a recording source.",
            description=(
                "Symptoms: hiss or hum audible under programme audio, "
                "noise-dominated silent passages, sources recorded far below "
                "optimal gain. Descriptive only: the v1.4 analysis surface "
                "emits no noise-floor measurement, so this failure mode is "
                "documented knowledge and cannot raise an alert."
            ),
            applicability=applicability,
        ),
        _primitive(
            "audio.source-inspection.preference.post-gain-headroom",
            PrimitiveKind.PREFERENCE,
            Authority.PREFERENCE,
            RiskLevel.LOW,
            name="Post-gain headroom preference",
            goal="Keep extra true-peak headroom on sources that will be further processed.",
            description=(
                "ENGINEERING DEFAULT / PREFERENCE (not a rule): when further "
                "gain or processing follows, engineers commonly keep "
                "additional peak headroom (e.g. a -3 dBTP working ceiling). "
                "Operators declare their intended ceiling on the intake form "
                "(intended_true_peak_ceiling_dbtp); the only hard ceiling "
                "remains EBU R 128's -1 dBTP."
            ),
            applicability=applicability,
        ),
        _primitive(
            "audio.source-inspection.remediation.clipped-source",
            PrimitiveKind.REMEDIATION,
            Authority.SUGGESTION,
            RiskLevel.MEDIUM,
            name="Clipped source remediation",
            goal="Recover a source that violates the true peak ceiling.",
            description=(
                "Ordered suggestions: 1) re-record or re-export the source "
                "without normalization/limiting; 2) re-gain the original "
                "capture if the pre-gain signal is intact; 3) as a last "
                "resort, digital declipping -- lossy reconstruction, "
                "documented as such. Suggestion authority: never automatic."
            ),
            applicability=applicability,
        ),
    )


# ----------------------------------------------------------------- formspec


def _build_formspec() -> FormSpec:
    """Operator intake form: allowlisted widgets, server-authoritative schema."""
    return FormSpec(
        formspec_id="audio.source-inspection.form.inspect-source",
        title="Source inspection",
        description=(
            "Operator context for a source inspection. Advisory inputs never "
            "loosen the hard rules; evidence gaps stay UNKNOWN."
        ),
        fields=(
            FormField(
                field_id="source_role",
                widget=FormWidget.SINGLE_SELECT,
                label="Role of this source",
                value_schema={
                    "type": "string",
                    "enum": ["field-recording", "master", "reference", "stem"],
                    "description": "How the source will be used downstream.",
                },
                options=(
                    FormOption("field-recording", "Field recording", "Location capture."),
                    FormOption("master", "Master", "Final mix bus output."),
                    FormOption("reference", "Reference", "Comparison material."),
                    FormOption("stem", "Stem", "Single instrument or group stem."),
                ),
                presentation={"display_group": "source_context"},
            ),
            FormField(
                field_id="intended_true_peak_ceiling_dbtp",
                widget=FormWidget.NUMBER,
                label="Intended true peak ceiling (dBTP)",
                value_schema={
                    "type": "number",
                    "minimum": -12.0,
                    "maximum": 0.0,
                    "description": (
                        "Advisory working ceiling; the hard maximum stays at -1 dBTP (EBU R 128)."
                    ),
                },
                required=False,
                presentation={"unit": "dbtp", "display_group": "headroom"},
                help_text=(
                    "Preference only (e.g. -3 for post-gain headroom); it "
                    "never relaxes the hard EBU R 128 ceiling."
                ),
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
                    "accepting or rejecting."
                ),
            ),
        ),
    )


# -------------------------------------------------------------- assembly


@dataclass(frozen=True)
class SourceInspectionSeed:
    """The assembled ``audio.source-inspection`` authoring state.

    Holds only frozen contract records; ``authoring()`` hands the corpus to
    the standard compiler and ``register`` flows go through the standard
    registry ports. There is no seed-specific execution path anywhere.
    """

    package: HarnessPackage
    version: HarnessVersion
    primitives: tuple[HarnessPrimitive, ...]
    rules: tuple[Rule, ...]
    formspec: FormSpec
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


def build_source_inspection_seed() -> SourceInspectionSeed:
    """Assemble the seed (pure function: deterministic, no I/O)."""
    primitives = _build_primitives()
    return SourceInspectionSeed(
        package=HarnessPackage(
            package_id=SEED_PACKAGE_ID,
            display_name="Source Inspection",
            description=(
                "Recording-source inspection harness: deterministic, "
                "replayable checks over the platform's existing analysis "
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
            created_by="seed:audio-harness/p0-12",
        ),
        primitives=primitives,
        rules=_build_rules(),
        formspec=_build_formspec(),
    )


def compile_source_inspection_snapshot(
    seed: SourceInspectionSeed | None = None,
    *,
    snapshot_id: str = DEFAULT_SNAPSHOT_ID,
    compiled_at: str = SEED_CREATED_AT,
) -> HarnessSnapshot:
    """Compile the seed through the standard P0-04 compiler.

    Deterministic: identical seed content compiles to an identical snapshot
    content hash (``snapshot_id``/``compiled_at`` are registry identity).
    """
    the_seed = seed if seed is not None else build_source_inspection_seed()
    return hcomp.compile_snapshot(
        {the_seed.package.package_id: the_seed.authoring()},
        the_seed.package.package_id,
        snapshot_id=snapshot_id,
        compiled_at=compiled_at,
        tool_catalog=SOURCE_INSPECTION_TOOL_CATALOG,
    )


class _RegistryWithUnitOfWork(Protocol):
    """The only seam seeds need: any registry exposing the P0-03 UoW."""

    def unit_of_work(self) -> HarnessRegistryUnitOfWork: ...


def register_source_inspection(
    registry: _RegistryWithUnitOfWork,
    *,
    alias: AliasKind | str = AliasKind.ACTIVE,
    snapshot_id: str = DEFAULT_SNAPSHOT_ID,
    compiled_at: str = SEED_CREATED_AT,
    registered_by: str = "seed:audio-harness/p0-12",
) -> HarnessSnapshot:
    """Compile and register the seed, then point ``alias`` at it (revision 1).

    One unit of work: package + version + verified snapshot + alias move
    commit atomically. The seed version ships ACTIVE because its authoring
    lifecycle (draft -> ... -> shadow) completed offline; the ACTIVE alias is
    therefore immediately resolvable into a :class:`HarnessPin` (P0-05).
    """
    the_seed = build_source_inspection_seed()
    alias_kind = coerce_enum(AliasKind, alias, "alias kind")
    snapshot = compile_source_inspection_snapshot(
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
