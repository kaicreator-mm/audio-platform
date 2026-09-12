# ADR-0020: Synthetic voice is preflighted against full binding and project scope

Status: accepted
Extends ADR-0007 and ADR-0015

## Context

The synthetic-voice service checked only `provider_id` before invoking an
external provider. Model, checkpoint, and mode were checked only on the returned
result, after synthesis had already caused an external side effect. Clone
licences declared a project scope, but the request carried no project identity
and `covers()` ignored the scope. A licence for one project could therefore be
used on another.

Both failures concern actions that cannot reliably be undone: transmitting
content to a provider and synthesising a performer's identity.

## Decision

The adapter provider contract exposes its complete immutable
`SyntheticVoiceBinding`. The vertical service compares that binding to the
approved `UseKey` before calling the provider and retains the returned-binding
check as a postcondition. No provider call occurs after a preflight mismatch.

Every `SyntheticVoiceRequest` names a non-empty `project_id`. In Phase 0,
`PerformerLicence.scope` is one exact project identifier; `covers()` requires
and compares that project identifier in addition to licence kind and date.
Clone synthesis requires the requested voice, clone kind, active date, and
project scope all to match. No wildcard or implicit cross-project scope exists.

## Rejected alternatives

- **Trust the returned binding:** discovering a mismatch after the external
  call is too late.
- **Check provider plus model after the call:** checkpoint and mode are equally
  part of the approved capability.
- **Treat an omitted project as global:** broadens consent silently.
- **Interpret the scope string with wildcards:** scope grammar and performer
  consent semantics require human/legal design not present in Phase 0.
- **Assume a clone licence follows the performer:** consent remains per project,
  kind, and time window.

## Consequences

- Provider adapters and test doubles must declare their full binding before
  execution.
- All synthetic requests must carry project identity, including generic TTS,
  so the audit contract is uniform.
- A cross-project clone attempt fails before provider execution.
- This ADR does not decide whether a performer grants a licence; it only makes
  the recorded scope executable.

