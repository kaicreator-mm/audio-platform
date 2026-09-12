"""The only sanctioned way to use a synthetic voice.

Three separate defects converged here.

**A pass did not name the provider.** GateKey correctly carried provider, model,
checkpoint, mode and use case -- but the call site only looked up the key and
then invoked whatever provider object it was handed. Approval for provider A
could be used to run provider B.

**A pass could be fabricated.** `GatePass(intelligibility_score=4.9)` was
constructible by anyone; nothing tied it to a run that actually happened. The
"phase-0 gate" was a name in the code, not a gate.

**Policy lived in the adapter.** Eval gates, rights and use-case rules are this
vertical's product policy; putting them in `packages/adapters` made the platform
hold a domain decision.

So: policy here, contract there, and one entry point that cannot be routed
around.

    Evidence (from a real passed EvalRun)
        -> approval registered for an exact spec + binding + use case
        -> rights check
        -> provider identity check
        -> adapter call
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from adapters.tts.base import (
    SyntheticVoiceBinding,
    SyntheticVoiceProvider,
    SyntheticVoiceRequest,
    SyntheticVoiceResult,
    VoiceMode,
)
from media_core import (
    Evidence,
    EvidenceRequirement,
    MissingEvidence,
    content_hash,
    require_evidence,
)

from ..domain.rights import PerformerLicence, PerformerLicenceKind


class SyntheticVoiceRefused(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class UseKey:
    """Approval is granted for an exact combination, and does not transfer.

    A pass for generic TTS says nothing about cloning; a pass for a guide track
    says nothing about a released lead vocal.
    """

    language: str
    binding: SyntheticVoiceBinding
    use_case: str
    expected_eval_spec_hash: str

    @property
    def eval_candidate(self) -> str:
        """Canonical candidate identity used by the phase-0 voice benchmark."""
        b = self.binding
        return "synthetic-voice:" + content_hash(
            {
                "schema": "apx.synthetic-voice-candidate/v1",
                "language": self.language,
                "provider_id": b.provider_id,
                "model": b.model,
                "checkpoint": b.checkpoint,
                "mode": b.mode.value,
                "use_case": self.use_case,
            }
        )

    @property
    def expected_eval_spec_id(self) -> str:
        return f"synthetic-intelligibility-{self.language}-v1"

    @property
    def evidence_requirement(self) -> EvidenceRequirement:
        return EvidenceRequirement(
            spec_id=self.expected_eval_spec_id,
            spec_hash=self.expected_eval_spec_hash,
            candidate=self.eval_candidate,
        )

    def __str__(self) -> str:
        return (
            f"{self.language}+{self.eval_candidate}+{self.use_case}"
            f"+spec:{self.expected_eval_spec_hash}"
        )


@dataclass(frozen=True, slots=True)
class Approval:
    key: UseKey
    evidence: Evidence


class SyntheticVoicePolicy:
    def __init__(self) -> None:
        self._approvals: dict[UseKey, Approval] = {}

    def approve(self, key: UseKey, evidence: Evidence) -> Approval:
        """Register an approval backed by the *right* passed eval run.

        A genuine diagnosis-usability run is still not evidence that a TTS model
        speaks Burmese correctly. Likewise, a passing result for model A cannot
        approve model B merely because both come from the same provider.
        """
        ev = require_evidence(evidence, f"approving {key}")
        try:
            key.evidence_requirement.require(ev, f"approving {key}")
        except MissingEvidence as exc:
            raise SyntheticVoiceRefused(str(exc)) from exc
        approval = Approval(key=key, evidence=ev)
        self._approvals[key] = approval
        return approval

    def approval_for(self, key: UseKey) -> Approval:
        approval = self._approvals.get(key)
        if approval is None:
            raise SyntheticVoiceRefused(
                f"no phase-0 approval for {key}; an approval for another "
                f"provider, mode or use case does not transfer"
            )
        return approval

    def approved(self) -> list[str]:
        return sorted(str(key) for key in self._approvals)


policy = SyntheticVoicePolicy()


def synthesise(
    provider: SyntheticVoiceProvider,
    key: UseKey,
    request: SyntheticVoiceRequest,
    licences: list[PerformerLicence] | None = None,
    on: date | None = None,
) -> SyntheticVoiceResult:
    """Gate, then rights, then identity, then call. No other path exists."""
    policy.approval_for(key)

    if request.language != key.language:
        raise SyntheticVoiceRefused(
            f"approval is for language {key.language!r}, request asks for {request.language!r}"
        )

    if provider.binding != key.binding:
        raise SyntheticVoiceRefused(
            "provider binding differs from the approved binding before execution: "
            f"approved={key.binding!r}, supplied={provider.binding!r}"
        )

    if key.binding.mode is VoiceMode.CLONE:
        when = on or date.today()
        covered = any(
            lic.performer_id == request.voice_id
            and lic.covers(PerformerLicenceKind.CLONE, when, request.project_id)
            for lic in (licences or [])
        )
        if not covered:
            raise SyntheticVoiceRefused(
                "cloning requires a clone_license for this performer, project, and "
                "date; a performance or cross-project licence does not imply one"
            )

    result = provider.synthesise(request)
    if result.binding != key.binding:
        raise SyntheticVoiceRefused(
            "provider returned a different model/checkpoint/mode than the approved binding: "
            f"approved={key.binding!r}, returned={result.binding!r}"
        )
    return result
