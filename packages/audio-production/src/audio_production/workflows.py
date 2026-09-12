"""Professional workflow templates.

These templates are intentionally conservative: analysis/measurement steps can
run automatically, while transforms default to explicit human approval.  The
Domain Harness may refine thresholds and choices; it cannot bypass capability
registration or approval gates.
"""

from __future__ import annotations

from dataclasses import dataclass

from .contracts import ActionStep, AudioOperation, StepRisk


@dataclass(frozen=True, slots=True)
class WorkflowSpec:
    operation_kind: str
    display_name: str
    description: str
    capabilities: tuple[str, ...]
    validation_capabilities: tuple[str, ...]


WORKFLOWS: dict[str, WorkflowSpec] = {
    "source_inspection": WorkflowSpec(
        "source_inspection",
        "Source Inspection",
        "Probe source integrity, loudness and spectral characteristics before production work.",
        ("media.probe", "audio.loudness.ebur128", "audio.analysis.spectral"),
        ("media.probe", "audio.loudness.ebur128"),
    ),
    "delivery_qc": WorkflowSpec(
        "delivery_qc",
        "Delivery QC",
        "Validate technical delivery properties and loudness without changing the source.",
        ("media.probe", "audio.loudness.ebur128"),
        ("media.probe", "audio.loudness.ebur128"),
    ),
    "mix_diagnosis": WorkflowSpec(
        "mix_diagnosis",
        "Mix Diagnosis",
        "Measure loudness, spectrum and rhythm before recommending any processing.",
        ("audio.loudness.ebur128", "audio.analysis.spectral", "audio.analysis.rhythm"),
        ("audio.loudness.ebur128", "audio.analysis.spectral"),
    ),
    "mastering": WorkflowSpec(
        "mastering",
        "Mastering",
        "Analyze delivery constraints before any gain/EQ/compression/limiting decision.",
        ("media.probe", "audio.loudness.ebur128", "audio.analysis.spectral"),
        ("media.probe", "audio.loudness.ebur128"),
    ),
    "audio_repair": WorkflowSpec(
        "audio_repair",
        "Audio Repair",
        "Analyze source first; repair transforms require explicit approval and A/B validation.",
        ("media.probe", "audio.analysis.spectral"),
        ("audio.analysis.spectral", "audio.loudness.ebur128"),
    ),
    "vocal_processing": WorkflowSpec(
        "vocal_processing",
        "Vocal Processing",
        "Analyze level and spectral balance before proposing vocal processing.",
        ("audio.loudness.ebur128", "audio.analysis.spectral"),
        ("audio.loudness.ebur128", "audio.analysis.spectral"),
    ),
    "mixing": WorkflowSpec(
        "mixing",
        "Mixing",
        "Inspect mix balance/rhythm/loudness; processing remains typed and approval-gated.",
        ("audio.loudness.ebur128", "audio.analysis.spectral", "audio.analysis.rhythm"),
        ("audio.loudness.ebur128", "audio.analysis.spectral"),
    ),
}


def deterministic_steps(operation: AudioOperation) -> tuple[ActionStep, ...]:
    spec = WORKFLOWS.get(operation.operation_kind)
    if spec is None:
        raise KeyError(f"unknown professional workflow: {operation.operation_kind}")
    source = operation.input_artifacts[0]
    allowed = set(operation.requested_capabilities) if operation.requested_capabilities else None
    capabilities = [cap for cap in spec.capabilities if allowed is None or cap in allowed]
    return tuple(
        ActionStep(
            step_id=f"step-{index:02d}-{capability.replace('.', '-')}",
            capability_id=capability,
            source_artifact_id=source.artifact_id,
            parameters={},
            risk=StepRisk.LOW,
            requires_approval=False,
        )
        for index, capability in enumerate(capabilities, start=1)
    )


__all__ = ["WORKFLOWS", "WorkflowSpec", "deterministic_steps"]
