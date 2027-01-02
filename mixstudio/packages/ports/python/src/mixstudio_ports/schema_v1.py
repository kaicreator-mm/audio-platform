"""GENERATED FILE - DO NOT EDIT.

Single-authority counterpart of packages/ports/src/index.ts.
Source: packages/ports/contract/schema-v1.definition.json
Definition SHA-256: e7266051697451ffd190a86ed3f46072950e40461f33ef55bf37c94de3af7d36
Generator: packages/ports/scripts/generate-contracts.mjs
"""
# ruff: noqa: E501
from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Any

SCHEMA_VERSION = "1"
CONTRACT_VERSION = "1"
AUTHORITY = "docs/implementation/mixstudio-r3/L3.md#2-工程契约-v1"
DEFINITION_SHA256 = "e7266051697451ffd190a86ed3f46072950e40461f33ef55bf37c94de3af7d36"
MAX_SAFE_INTEGER = 9007199254740991
MAX_DEPTH = 256
MAX_BYTES = 1000000
MAX_ABS_NUMBER = 9007199254740991
PATTERNS: dict[str, str] = {"id":"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$","sha256":"^[a-f0-9]{64}$","currency":"^[A-Z]{3}$","scope":"^(project|track|clip|task|resource|fact|export):[A-Za-z0-9][A-Za-z0-9._-]{0,127}$","seqDecimal":"^[1-9][0-9]*$"}
ENUMS: dict[str, list[Any]] = {"clipRole":["shot","overlay","audio"],"linkKind":["produces","uses","references","checks","places"],"taskEffect":["pure","local","provider","manual"],"projectMode":["audio-visual","audio"],"chatRole":["user","assistant"],"commandType":["EditClip","SetFact","Plan","RevisePlan","Confirm","Cancel","Retry","Accept","Reject","Undo","Redo","Export"],"errorCode":["BAD_REQUEST","DENIED","NOT_FOUND","IDEMPOTENCY_CONFLICT","STALE_REV","LOCKED","INVALID_SCHEMA","INVALID_PLAN","EVENT_CONTRACT_MISMATCH","UNKNOWN_CAPABILITY","PROVIDER_UNAVAILABLE"],"ipcOps":["CreateProject","GetProject","ImportMedia","GetMedia","SubmitCommand","StreamEvents","Chat"]}
ERRORS: dict[str, int] = {"BAD_REQUEST":400,"DENIED":403,"NOT_FOUND":404,"IDEMPOTENCY_CONFLICT":409,"STALE_REV":409,"LOCKED":409,"INVALID_SCHEMA":422,"INVALID_PLAN":422,"EVENT_CONTRACT_MISMATCH":422,"UNKNOWN_CAPABILITY":422,"PROVIDER_UNAVAILABLE":503}
ERROR_STATUS: dict[str, int] = ERRORS
COMMAND_TYPES: list[str] = ["EditClip","SetFact","Plan","RevisePlan","Confirm","Cancel","Retry","Accept","Reject","Undo","Redo","Export"]
COMMAND_EVENTS: dict[str, str] = {"EditClip":"ClipEdited","SetFact":"FactSet","Plan":"PlanProposed","RevisePlan":"PlanRevised","Confirm":"PlanConfirmed","Cancel":"PlanCancelled","Retry":"TaskRetried","Accept":"CandidateAccepted","Reject":"CandidateRejected","Undo":"UndoApplied","Redo":"RedoApplied","Export":"ExportRequested"}
IPC_OPS: list[str] = ["CreateProject","GetProject","ImportMedia","GetMedia","SubmitCommand","StreamEvents","Chat"]
PLAN_BOUND_COMMANDS: list[str] = ["RevisePlan","Confirm","Accept","Export"]
_CONTRACT_JSON = '''{"_derived":{"commandEvents":{"Accept":"CandidateAccepted","Cancel":"PlanCancelled","Confirm":"PlanConfirmed","EditClip":"ClipEdited","Export":"ExportRequested","Plan":"PlanProposed","Redo":"RedoApplied","Reject":"CandidateRejected","Retry":"TaskRetried","RevisePlan":"PlanRevised","SetFact":"FactSet","Undo":"UndoApplied"}},"authority":"docs/implementation/mixstudio-r3/L3.md#2-工程契约-v1","commands":{"Accept":{"event":"CandidateAccepted","payload":"AcceptPayload","requiredScopes":["project:{projectId}","task:{payload.taskId}"],"requiresPlanDigest":true},"Cancel":{"event":"PlanCancelled","payload":"CancelPayload","requiredScopes":["project:{projectId}","task:{payload.taskIds[*]}"],"requiresPlanDigest":false},"Confirm":{"event":"PlanConfirmed","payload":"ConfirmPayload","requiredScopes":["project:{projectId}"],"requiresPlanDigest":true},"EditClip":{"event":"ClipEdited","payload":"EditClipPayload","requiredScopes":["project:{projectId}","clip:{payload.clipId}"],"requiresPlanDigest":false},"Export":{"event":"ExportRequested","payload":"ExportPayload","requiredScopes":["project:{projectId}","export:{projectId}"],"requiresPlanDigest":true},"Plan":{"event":"PlanProposed","payload":"PlanPayload","requiredScopes":["project:{projectId}"],"requiresPlanDigest":false},"Redo":{"event":"RedoApplied","payload":"RedoPayload","requiredScopes":["project:{projectId}"],"requiresPlanDigest":false},"Reject":{"event":"CandidateRejected","payload":"RejectPayload","requiredScopes":["project:{projectId}","task:{payload.taskId}"],"requiresPlanDigest":false},"Retry":{"event":"TaskRetried","payload":"RetryPayload","requiredScopes":["project:{projectId}","task:{payload.taskId}"],"requiresPlanDigest":false},"RevisePlan":{"event":"PlanRevised","payload":"RevisePlanPayload","requiredScopes":["project:{projectId}"],"requiresPlanDigest":true},"SetFact":{"event":"FactSet","payload":"SetFactPayload","requiredScopes":["project:{projectId}","fact:{payload.field}"],"requiresPlanDigest":false},"Undo":{"event":"UndoApplied","payload":"UndoPayload","requiredScopes":["project:{projectId}"],"requiresPlanDigest":false}},"contractVersion":"1","enums":{"chatRole":["user","assistant"],"clipRole":["shot","overlay","audio"],"commandType":["EditClip","SetFact","Plan","RevisePlan","Confirm","Cancel","Retry","Accept","Reject","Undo","Redo","Export"],"errorCode":["BAD_REQUEST","DENIED","NOT_FOUND","IDEMPOTENCY_CONFLICT","STALE_REV","LOCKED","INVALID_SCHEMA","INVALID_PLAN","EVENT_CONTRACT_MISMATCH","UNKNOWN_CAPABILITY","PROVIDER_UNAVAILABLE"],"ipcOps":["CreateProject","GetProject","ImportMedia","GetMedia","SubmitCommand","StreamEvents","Chat"],"linkKind":["produces","uses","references","checks","places"],"projectMode":["audio-visual","audio"],"taskEffect":["pure","local","provider","manual"]},"errors":{"BAD_REQUEST":400,"DENIED":403,"EVENT_CONTRACT_MISMATCH":422,"IDEMPOTENCY_CONFLICT":409,"INVALID_PLAN":422,"INVALID_SCHEMA":422,"LOCKED":409,"NOT_FOUND":404,"PROVIDER_UNAVAILABLE":503,"STALE_REV":409,"UNKNOWN_CAPABILITY":422},"ipc":{"requests":{"Chat":{"fields":{"clientId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"conversationId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"text":{"kind":"string","nonEmpty":true}}},"CreateProject":{"checks":["create-project-spec-mode"],"fields":{"brief":{"kind":"string"},"mode":{"enumRef":"projectMode","kind":"string"},"name":{"kind":"string","nonEmpty":true},"sourceRefs":{"items":{"ref":"Ref"},"kind":"array","uniqueItems":true},"spec":{"ref":"ProjectSpec"}}},"GetMedia":{"fields":{"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"range":{"optional":true,"ref":"ByteRange"},"versionId":{"kind":"string","nonEmpty":true,"patternRef":"id"}}},"GetProject":{"fields":{"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"}}},"ImportMedia":{"fields":{"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"ticket":{"kind":"string","nonEmpty":true}}},"StreamEvents":{"fields":{"afterSeq":{"kind":"safeInt","min":0},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"}}},"SubmitCommand":{"checks":["submit-command-project"],"fields":{"command":{"ref":"Command"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"}}}},"results":{"Chat":"ChatResult","CreateProject":"CreateProjectResult","GetMedia":"GetMediaResult","GetProject":"GetProjectResult","ImportMedia":"ImportMediaResult","StreamEvents":"StreamEventsResult","SubmitCommand":"CommandResult"}},"limits":{"maxAbsNumber":9007199254740991,"maxBytes":1000000,"maxDepth":256},"maxSafeInteger":9007199254740991,"patterns":{"currency":"^[A-Z]{3}$","id":"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$","scope":"^(project|track|clip|task|resource|fact|export):[A-Za-z0-9][A-Za-z0-9._-]{0,127}$","seqDecimal":"^[1-9][0-9]*$","sha256":"^[a-f0-9]{64}$"},"schema":"mixstudio-r3/ports-contract-definition/v1","semantics":{"canonicalNumbers":"language-independent-decimal","chatRequiredScopes":["project:{projectId}"],"eventContractMismatchStatus":422,"jsonNumbers":"safe-integer-or-finite-decimal","planDigestOnAllCommands":"optional-sha256","planRequiringPlanDigest":["RevisePlan","Confirm","Accept","Export"],"rawJsonNumbers":"strict-decimal-token-kind","scopeKinds":["project","track","clip","task","resource","fact","export"],"spanIntervals":"[start,end)","timestampTicks":"safe-integer"},"types":{"AcceptPayload":{"fields":{"candidateId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"taskId":{"kind":"string","nonEmpty":true,"patternRef":"id"}},"kind":"object"},"AudioProjectSpec":{"fields":{"channels":{"enum":[1,2],"kind":"safeInt"},"durationTicks":{"kind":"safeInt","min":1},"mode":{"kind":"const","value":"audio"},"sampleRate":{"kind":"safeInt","min":1}},"kind":"object"},"AudioVisualProjectSpec":{"checks":["audio-visual-duration"],"fields":{"durationTicks":{"kind":"safeInt","min":1},"fps":{"ref":"Rational"},"height":{"kind":"safeInt","min":1},"mode":{"kind":"const","value":"audio-visual"},"sampleRate":{"kind":"safeInt","min":1},"width":{"kind":"safeInt","min":1}},"kind":"object"},"BooleanFactValue":{"fields":{"kind":{"kind":"const","value":"boolean"},"value":{"kind":"boolean"}},"kind":"object"},"ByteRange":{"checks":["span-order"],"fields":{"end":{"kind":"safeInt","min":0},"start":{"kind":"safeInt","min":0}},"kind":"object"},"CancelPayload":{"fields":{"taskIds":{"items":{"kind":"string","nonEmpty":true,"patternRef":"id"},"kind":"array","minItems":1,"uniqueItems":true}},"kind":"object"},"ChatMessage":{"fields":{"conversationId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"role":{"enumRef":"chatRole","kind":"string"},"text":{"kind":"string"}},"kind":"object"},"ChatResult":{"fields":{"messages":{"items":{"ref":"ChatMessage"},"kind":"array"},"proposals":{"items":{"ref":"Proposal"},"kind":"array"}},"kind":"object"},"Clip":{"fields":{"accepted":{"optional":true,"ref":"Ref"},"constraints":{"items":{"kind":"string","nonEmpty":true},"kind":"array","uniqueItems":true},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"intent":{"kind":"string"},"locked":{"kind":"boolean"},"references":{"items":{"ref":"Ref"},"kind":"array","uniqueItems":true},"role":{"enumRef":"clipRole","kind":"string"},"sourceIn":{"kind":"safeInt","min":0},"span":{"ref":"Span"},"trackId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"transforms":{"kind":"anyObject"}},"kind":"object"},"ClipPatch":{"checks":["patch-non-empty"],"fields":{"constraints":{"items":{"kind":"string","nonEmpty":true},"kind":"array","optional":true,"uniqueItems":true},"intent":{"kind":"string","optional":true},"locked":{"kind":"boolean","optional":true},"role":{"enumRef":"clipRole","kind":"string","optional":true},"sourceIn":{"kind":"safeInt","min":0,"optional":true},"span":{"optional":true,"ref":"Span"},"trackId":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"id"},"transforms":{"kind":"anyObject","optional":true}},"kind":"object"},"Command":{"discriminator":"type","kind":"union","variants":{"Accept":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"AcceptPayload"},"planDigest":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"Accept"}},"kind":"object"},"Cancel":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"CancelPayload"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"Cancel"}},"kind":"object"},"Confirm":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"ConfirmPayload"},"planDigest":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"Confirm"}},"kind":"object"},"EditClip":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"EditClipPayload"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"EditClip"}},"kind":"object"},"Export":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"ExportPayload"},"planDigest":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"Export"}},"kind":"object"},"Plan":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"PlanPayload"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"Plan"}},"kind":"object"},"Redo":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"RedoPayload"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"Redo"}},"kind":"object"},"Reject":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"RejectPayload"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"Reject"}},"kind":"object"},"Retry":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"RetryPayload"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"Retry"}},"kind":"object"},"RevisePlan":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"RevisePlanPayload"},"planDigest":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"RevisePlan"}},"kind":"object"},"SetFact":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"SetFactPayload"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"SetFact"}},"kind":"object"},"Undo":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"UndoPayload"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"Undo"}},"kind":"object"}}},"CommandContext":{"fields":{"authorizedScope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","uniqueItems":true},"currentPlanDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"currentRev":{"kind":"safeInt","min":0},"lockedScopes":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","optional":true,"uniqueItems":true},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"}},"kind":"object"},"CommandResult":{"fields":{"affected":{"items":{"kind":"string","nonEmpty":true,"patternRef":"id"},"kind":"array","uniqueItems":true},"conflicts":{"items":{"kind":"string","nonEmpty":true},"kind":"array","uniqueItems":true},"eventIds":{"items":{"kind":"string","nonEmpty":true,"patternRef":"id"},"kind":"array","minItems":1,"uniqueItems":true},"kept":{"items":{"kind":"string","nonEmpty":true,"patternRef":"id"},"kind":"array","uniqueItems":true},"rev":{"kind":"safeInt","min":0},"runIds":{"items":{"kind":"string","nonEmpty":true,"patternRef":"id"},"kind":"array","uniqueItems":true}},"kind":"object"},"ConfirmPayload":{"fields":{"planRev":{"kind":"safeInt","min":1}},"kind":"object"},"CreateProjectResult":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"rev":{"kind":"safeInt","min":0}},"kind":"object"},"EditClipPayload":{"fields":{"clipId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"patch":{"ref":"ClipPatch"}},"kind":"object"},"ExportPayload":{"discriminator":"format","kind":"union","variants":{"mp4":{"ref":"Mp4ExportSpec"},"wav":{"ref":"WavExportSpec"}}},"FactValue":{"discriminator":"kind","kind":"union","variants":{"boolean":{"ref":"BooleanFactValue"},"integer":{"ref":"IntegerFactValue"},"price":{"ref":"PriceFactValue"},"text":{"ref":"TextFactValue"}}},"GetMediaResult":{"fields":{"contentLength":{"kind":"safeInt","min":0},"contentType":{"kind":"string","nonEmpty":true},"range":{"optional":true,"ref":"ByteRange"}},"kind":"object"},"GetProjectResult":{"fields":{"project":{"ref":"ProjectProjection"}},"kind":"object"},"ImportMediaResult":{"fields":{"ref":{"ref":"Ref"}},"kind":"object"},"IntegerFactValue":{"fields":{"kind":{"kind":"const","value":"integer"},"value":{"kind":"safeInt"}},"kind":"object"},"IpcError":{"checks":["error-status"],"fields":{"code":{"enumRef":"errorCode","kind":"string","nonEmpty":true},"message":{"kind":"string","nonEmpty":true},"object":{"kind":"string","nonEmpty":true},"recovery":{"kind":"string","nonEmpty":true},"status":{"kind":"safeInt","max":599,"min":100}},"kind":"object"},"IpcFailureResponse":{"fields":{"error":{"ref":"IpcError"},"op":{"enumRef":"ipcOps","kind":"string","nonEmpty":true},"schemaVersion":{"kind":"const","value":"1"},"status":{"kind":"const","value":"error"}},"kind":"object"},"IpcRequest":{"discriminator":"op","kind":"union","variants":{"Chat":{"fields":{"clientId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"conversationId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"op":{"kind":"const","value":"Chat"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"text":{"kind":"string","nonEmpty":true}},"kind":"object"},"CreateProject":{"checks":["create-project-spec-mode"],"fields":{"brief":{"kind":"string"},"mode":{"enumRef":"projectMode","kind":"string"},"name":{"kind":"string","nonEmpty":true},"op":{"kind":"const","value":"CreateProject"},"schemaVersion":{"kind":"const","value":"1"},"sourceRefs":{"items":{"ref":"Ref"},"kind":"array","uniqueItems":true},"spec":{"ref":"ProjectSpec"}},"kind":"object"},"GetMedia":{"fields":{"op":{"kind":"const","value":"GetMedia"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"range":{"optional":true,"ref":"ByteRange"},"schemaVersion":{"kind":"const","value":"1"},"versionId":{"kind":"string","nonEmpty":true,"patternRef":"id"}},"kind":"object"},"GetProject":{"fields":{"op":{"kind":"const","value":"GetProject"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"}},"kind":"object"},"ImportMedia":{"fields":{"op":{"kind":"const","value":"ImportMedia"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"ticket":{"kind":"string","nonEmpty":true}},"kind":"object"},"StreamEvents":{"fields":{"afterSeq":{"kind":"safeInt","min":0},"op":{"kind":"const","value":"StreamEvents"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"}},"kind":"object"},"SubmitCommand":{"checks":["submit-command-project"],"fields":{"command":{"ref":"Command"},"op":{"kind":"const","value":"SubmitCommand"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"}},"kind":"object"}}},"IpcResponse":{"discriminator":"status","kind":"union","variants":{"error":{"ref":"IpcFailureResponse"},"ok":{"ref":"IpcSuccessResponse"}}},"IpcSuccessResponse":{"discriminator":"op","kind":"union","variants":{"Chat":{"fields":{"op":{"kind":"const","value":"Chat"},"result":{"ref":"ChatResult"},"schemaVersion":{"kind":"const","value":"1"},"status":{"kind":"const","value":"ok"}},"kind":"object"},"CreateProject":{"fields":{"op":{"kind":"const","value":"CreateProject"},"result":{"ref":"CreateProjectResult"},"schemaVersion":{"kind":"const","value":"1"},"status":{"kind":"const","value":"ok"}},"kind":"object"},"GetMedia":{"fields":{"op":{"kind":"const","value":"GetMedia"},"result":{"ref":"GetMediaResult"},"schemaVersion":{"kind":"const","value":"1"},"status":{"kind":"const","value":"ok"}},"kind":"object"},"GetProject":{"fields":{"op":{"kind":"const","value":"GetProject"},"result":{"ref":"GetProjectResult"},"schemaVersion":{"kind":"const","value":"1"},"status":{"kind":"const","value":"ok"}},"kind":"object"},"ImportMedia":{"fields":{"op":{"kind":"const","value":"ImportMedia"},"result":{"ref":"ImportMediaResult"},"schemaVersion":{"kind":"const","value":"1"},"status":{"kind":"const","value":"ok"}},"kind":"object"},"StreamEvents":{"fields":{"op":{"kind":"const","value":"StreamEvents"},"result":{"ref":"StreamEventsResult"},"schemaVersion":{"kind":"const","value":"1"},"status":{"kind":"const","value":"ok"}},"kind":"object"},"SubmitCommand":{"fields":{"op":{"kind":"const","value":"SubmitCommand"},"result":{"ref":"CommandResult"},"schemaVersion":{"kind":"const","value":"1"},"status":{"kind":"const","value":"ok"}},"kind":"object"}}},"Link":{"checks":["link-endpoints-differ"],"fields":{"field":{"kind":"string","nonEmpty":true,"optional":true},"from":{"kind":"string","nonEmpty":true,"patternRef":"id"},"hard":{"kind":"boolean"},"kind":{"enumRef":"linkKind","kind":"string"},"span":{"optional":true,"ref":"Span"},"to":{"kind":"string","nonEmpty":true,"patternRef":"id"}},"kind":"object"},"Mp4ExportSpec":{"fields":{"format":{"kind":"const","value":"mp4"},"fps":{"ref":"Rational"},"height":{"kind":"safeInt","min":1},"sampleRate":{"kind":"safeInt","min":1},"width":{"kind":"safeInt","min":1}},"kind":"object"},"Plan":{"checks":["plan-graph"],"fields":{"alternatives":{"items":{"kind":"string","nonEmpty":true},"kind":"array","uniqueItems":true},"assumptions":{"items":{"kind":"string","nonEmpty":true},"kind":"array","uniqueItems":true},"clips":{"items":{"ref":"Clip"},"kind":"array"},"links":{"items":{"ref":"Link"},"kind":"array"},"planRev":{"kind":"safeInt","min":1},"schemaVersion":{"kind":"const","value":"1"},"tasks":{"items":{"ref":"Task"},"kind":"array","minItems":1}},"kind":"object"},"PlanPayload":{"fields":{"plan":{"ref":"Plan"}},"kind":"object"},"PriceFactValue":{"fields":{"currency":{"kind":"string","nonEmpty":true,"patternRef":"currency"},"kind":{"kind":"const","value":"price"},"minorUnits":{"kind":"safeInt","min":0}},"kind":"object"},"ProjectEvent":{"discriminator":"type","kind":"union","variants":{"CandidateAccepted":{"fields":{"body":{"ref":"AcceptPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"CandidateAccepted"}},"kind":"object"},"CandidateRejected":{"fields":{"body":{"ref":"RejectPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"CandidateRejected"}},"kind":"object"},"ClipEdited":{"fields":{"body":{"ref":"EditClipPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"ClipEdited"}},"kind":"object"},"ExportRequested":{"fields":{"body":{"ref":"ExportPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"ExportRequested"}},"kind":"object"},"FactSet":{"fields":{"body":{"ref":"SetFactPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"FactSet"}},"kind":"object"},"PlanCancelled":{"fields":{"body":{"ref":"CancelPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"PlanCancelled"}},"kind":"object"},"PlanConfirmed":{"fields":{"body":{"ref":"ConfirmPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"PlanConfirmed"}},"kind":"object"},"PlanProposed":{"fields":{"body":{"ref":"PlanPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"PlanProposed"}},"kind":"object"},"PlanRevised":{"fields":{"body":{"ref":"RevisePlanPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"PlanRevised"}},"kind":"object"},"RedoApplied":{"fields":{"body":{"ref":"RedoPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"RedoApplied"}},"kind":"object"},"TaskRetried":{"fields":{"body":{"ref":"RetryPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"TaskRetried"}},"kind":"object"},"UndoApplied":{"fields":{"body":{"ref":"UndoPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"UndoApplied"}},"kind":"object"}}},"ProjectProjection":{"checks":["project-projection-mode"],"fields":{"brief":{"kind":"string"},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"mode":{"enumRef":"projectMode","kind":"string"},"name":{"kind":"string","nonEmpty":true},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"rev":{"kind":"safeInt","min":0},"sourceRefs":{"items":{"ref":"Ref"},"kind":"array","uniqueItems":true},"spec":{"ref":"ProjectSpec"}},"kind":"object"},"ProjectSpec":{"discriminator":"mode","kind":"union","variants":{"audio":{"ref":"AudioProjectSpec"},"audio-visual":{"ref":"AudioVisualProjectSpec"}}},"Proposal":{"discriminator":"type","kind":"union","variants":{"Accept":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"AcceptPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"Accept"}},"kind":"object"},"Cancel":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"CancelPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"Cancel"}},"kind":"object"},"Confirm":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"ConfirmPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"Confirm"}},"kind":"object"},"EditClip":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"EditClipPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"EditClip"}},"kind":"object"},"Export":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"ExportPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"Export"}},"kind":"object"},"Plan":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"PlanPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"Plan"}},"kind":"object"},"Redo":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"RedoPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"Redo"}},"kind":"object"},"Reject":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"RejectPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"Reject"}},"kind":"object"},"Retry":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"RetryPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"Retry"}},"kind":"object"},"RevisePlan":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"RevisePlanPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"RevisePlan"}},"kind":"object"},"SetFact":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"SetFactPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"SetFact"}},"kind":"object"},"Undo":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"UndoPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"Undo"}},"kind":"object"}}},"Rational":{"fields":{"denominator":{"kind":"safeInt","min":1},"numerator":{"kind":"safeInt","min":1}},"kind":"object"},"RedoPayload":{"fields":{"targetCommandId":{"kind":"string","nonEmpty":true,"patternRef":"id"}},"kind":"object"},"Ref":{"fields":{"digest":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"resourceId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"versionId":{"kind":"string","nonEmpty":true,"patternRef":"id"}},"kind":"object"},"RejectPayload":{"fields":{"candidateId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"reason":{"kind":"string","nonEmpty":true,"optional":true},"taskId":{"kind":"string","nonEmpty":true,"patternRef":"id"}},"kind":"object"},"RetryPayload":{"fields":{"attemptIntent":{"kind":"string","nonEmpty":true,"patternRef":"id"},"taskId":{"kind":"string","nonEmpty":true,"patternRef":"id"}},"kind":"object"},"RevisePlanPayload":{"fields":{"plan":{"ref":"Plan"},"reason":{"kind":"string","nonEmpty":true}},"kind":"object"},"ScopeContext":{"fields":{"authorizedScope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","uniqueItems":true},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"}},"kind":"object"},"SetFactPayload":{"fields":{"field":{"kind":"string","nonEmpty":true,"patternRef":"id"},"value":{"ref":"FactValue"}},"kind":"object"},"Span":{"checks":["span-order"],"fields":{"end":{"kind":"safeInt","min":0},"start":{"kind":"safeInt","min":0}},"kind":"object"},"SseFrame":{"checks":["sse-frame-id"],"fields":{"data":{"ref":"ProjectEvent"},"event":{"kind":"const","value":"project-event"},"id":{"kind":"string","nonEmpty":true,"patternRef":"seqDecimal"}},"kind":"object"},"StreamEventsResult":{"fields":{"frames":{"items":{"ref":"SseFrame"},"kind":"array"}},"kind":"object"},"Task":{"checks":["task-depends-on-self"],"fields":{"capabilityId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"checks":{"items":{"kind":"string","nonEmpty":true},"kind":"array","uniqueItems":true},"definitionId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"dependsOn":{"items":{"kind":"string","nonEmpty":true,"patternRef":"id"},"kind":"array","uniqueItems":true},"effect":{"enumRef":"taskEffect","kind":"string"},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputs":{"items":{"ref":"Ref"},"kind":"array","uniqueItems":true},"planRev":{"kind":"safeInt","min":0},"targets":{"items":{"kind":"string","nonEmpty":true,"patternRef":"id"},"kind":"array","uniqueItems":true},"version":{"kind":"string","nonEmpty":true}},"kind":"object"},"TextFactValue":{"fields":{"kind":{"kind":"const","value":"text"},"text":{"kind":"string"}},"kind":"object"},"UndoPayload":{"fields":{"targetCommandId":{"kind":"string","nonEmpty":true,"patternRef":"id"}},"kind":"object"},"WavExportSpec":{"fields":{"bitDepth":{"enum":[16,24,32],"kind":"safeInt"},"channels":{"enum":[1,2],"kind":"safeInt"},"format":{"kind":"const","value":"wav"},"sampleRate":{"kind":"safeInt","min":1}},"kind":"object"}}}'''
CONTRACT: dict[str, Any] = json.loads(_CONTRACT_JSON)

_PATTERN_CACHE: dict[str, re.Pattern[str]] = {}


def _err(code: str, path: str, detail: str) -> dict[str, Any]:
    return {"code": code, "path": path, "detail": detail}


def _is_plain_object(value: Any) -> bool:
    return isinstance(value, dict) and all(isinstance(key, str) for key in value)


def _has_own(mapping: dict[str, Any], key: str) -> bool:
    return key in mapping


def _utf8_byte_length(text: str) -> int:
    total = 0
    index = 0
    while index < len(text):
        code = ord(text[index])
        if code < 0x80:
            total += 1
        elif code < 0x800:
            total += 2
        elif 0xD800 <= code <= 0xDBFF:
            if index + 1 < len(text):
                nxt = ord(text[index + 1])
                if 0xDC00 <= nxt <= 0xDFFF:
                    total += 4
                    index += 1
                else:
                    total += 3
            else:
                total += 3
        elif 0xDC00 <= code <= 0xDFFF:
            total += 3
        elif code <= 0xFFFF:
            total += 3
        else:
            total += 4
        index += 1
    return total


def _quote_json_string(value: str) -> str:
    out = ['"']
    index = 0
    while index < len(value):
        code = ord(value[index])
        if code == 0x22:
            out.append('\\"')
        elif code == 0x5C:
            out.append("\\\\")
        elif code == 0x08:
            out.append("\\b")
        elif code == 0x0C:
            out.append("\\f")
        elif code == 0x0A:
            out.append("\\n")
        elif code == 0x0D:
            out.append("\\r")
        elif code == 0x09:
            out.append("\\t")
        elif code < 0x20:
            out.append(f"\\u{code:04x}")
        elif 0xD800 <= code <= 0xDBFF:
            if index + 1 < len(value):
                nxt = ord(value[index + 1])
                if 0xDC00 <= nxt <= 0xDFFF:
                    combined = 0x10000 + ((code - 0xD800) << 10) + (nxt - 0xDC00)
                    out.append(chr(combined))
                    index += 2
                    continue
            out.append(f"\\u{code:04x}")
        elif 0xDC00 <= code <= 0xDFFF:
            out.append(f"\\u{code:04x}")
        else:
            out.append(value[index])
        index += 1
    out.append('"')
    return "".join(out)


class ParsedJsonFloat(float):
    def __new__(cls, value: float, lexeme: str) -> ParsedJsonFloat:
        instance = float.__new__(cls, value)
        instance.lexeme = lexeme
        return instance


def _child_path(path: str, key: str) -> str:
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
        return f"{path}.{key}"
    return f"{path}[{_quote_json_string(key)}]"


def _pattern_for(pattern: str) -> re.Pattern[str]:
    compiled = _PATTERN_CACHE.get(pattern)
    if compiled is None:
        compiled = re.compile(pattern)
        _PATTERN_CACHE[pattern] = compiled
    return compiled


def _timebase_math(
    numerator: int, denominator: int, sample_rate: int
) -> tuple[bool, dict[str, int] | None, str | None]:
    divisor = math.gcd(numerator, sample_rate)
    reduced = numerator // divisor
    if reduced > MAX_SAFE_INTEGER // sample_rate:
        return False, None, "timebase-overflow"
    timebase = reduced * sample_rate
    if timebase > MAX_SAFE_INTEGER:
        return False, None, "timebase-overflow"
    if denominator > MAX_SAFE_INTEGER // timebase:
        return False, None, "timebase-overflow"
    product = timebase * denominator
    if product % numerator != 0:
        return False, None, "tpf-not-integer"
    ticks_per_frame = product // numerator
    if ticks_per_frame < 1 or ticks_per_frame > MAX_SAFE_INTEGER:
        return False, None, "timebase-overflow"
    return True, {"timebase": timebase, "ticksPerFrame": ticks_per_frame}, None


def _validate_json_value(value: Any, path: str, errors: list[dict[str, str]], stack: set[int]) -> None:
    if value is None or isinstance(value, (bool, str)):
        return
    if isinstance(value, int):
        if abs(value) > MAX_ABS_NUMBER:
            errors.append(_err("INVALID_SCHEMA", path, "not-safe-integer"))
        return
    if isinstance(value, float):
        if not math.isfinite(value) or abs(value) > MAX_ABS_NUMBER:
            errors.append(_err("INVALID_SCHEMA", path, "not-safe-integer"))
        return
    if isinstance(value, list):
        marker = id(value)
        if marker in stack:
            errors.append(_err("INVALID_SCHEMA", path, "invalid-json-value"))
            return
        stack.add(marker)
        for index, item in enumerate(value):
            _validate_json_value(item, f"{path}[{index}]", errors, stack)
        stack.remove(marker)
        return
    if isinstance(value, dict):
        if not all(isinstance(key, str) for key in value):
            errors.append(_err("INVALID_SCHEMA", path, "invalid-json-value"))
            return
        marker = id(value)
        if marker in stack:
            errors.append(_err("INVALID_SCHEMA", path, "invalid-json-value"))
            return
        stack.add(marker)
        for key in sorted(
            value.keys(), key=lambda item: item.encode("utf-16-be", errors="surrogatepass")
        ):
            _validate_json_value(value[key], _child_path(path, key), errors, stack)
        stack.remove(marker)
        return
    errors.append(_err("INVALID_SCHEMA", path, "invalid-json-value"))


def _validate_string_shape(
    shape: dict[str, Any], value: Any, path: str, errors: list[dict[str, str]]
) -> None:
    if not isinstance(value, str):
        errors.append(_err("INVALID_SCHEMA", path, "expected-string"))
        return
    if shape.get("nonEmpty") is True and value == "":
        errors.append(_err("INVALID_SCHEMA", path, "empty-string"))
        return
    if isinstance(shape.get("enum"), list) and value not in shape["enum"]:
        errors.append(_err("INVALID_SCHEMA", path, "not-enum"))
        return
    enum_ref = shape.get("enumRef")
    if isinstance(enum_ref, str):
        values = ENUMS.get(enum_ref)
        if not isinstance(values, list) or value not in values:
            errors.append(_err("INVALID_SCHEMA", path, "not-enum"))
            return
    pattern: Any = shape.get("pattern")
    pattern_ref = shape.get("patternRef")
    if not isinstance(pattern, str) and isinstance(pattern_ref, str):
        pattern = PATTERNS.get(pattern_ref)
    if isinstance(pattern, str) and _pattern_for(pattern).fullmatch(value) is None:
        errors.append(_err("INVALID_SCHEMA", path, "pattern-mismatch"))


def _validate_safe_int_shape(
    shape: dict[str, Any], value: Any, path: str, errors: list[dict[str, str]]
) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or abs(value) > MAX_SAFE_INTEGER:
        errors.append(_err("INVALID_SCHEMA", path, "not-safe-integer"))
        return
    minimum = shape.get("min")
    if isinstance(minimum, int) and not isinstance(minimum, bool) and value < minimum:
        errors.append(_err("INVALID_SCHEMA", path, "below-min"))
        return
    maximum = shape.get("max")
    if isinstance(maximum, int) and not isinstance(maximum, bool) and value > maximum:
        errors.append(_err("INVALID_SCHEMA", path, "above-max"))
        return
    if isinstance(shape.get("enum"), list) and value not in shape["enum"]:
        errors.append(_err("INVALID_SCHEMA", path, "not-enum"))


def _const_matches(expected: Any, actual: Any) -> bool:
    if isinstance(expected, bool):
        return isinstance(actual, bool) and actual == expected
    if isinstance(expected, int):
        return isinstance(actual, int) and not isinstance(actual, bool) and actual == expected
    if isinstance(expected, str):
        return isinstance(actual, str) and actual == expected
    return type(actual) is type(expected) and actual == expected


def _plan_graph_error(value: dict[str, Any], path: str) -> dict[str, str] | None:
    tasks = value["tasks"]
    clips = value["clips"]
    links = value["links"]
    task_ids: set[str] = set()
    for index, task in enumerate(tasks):
        task_id = str(task["id"])
        if task_id in task_ids:
            return _err("INVALID_PLAN", f"{path}.tasks[{index}].id", "duplicate-id")
        task_ids.add(task_id)
    clip_ids: set[str] = set()
    for index, clip in enumerate(clips):
        clip_id = str(clip["id"])
        if clip_id in clip_ids:
            return _err("INVALID_PLAN", f"{path}.clips[{index}].id", "duplicate-id")
        clip_ids.add(clip_id)
    for index, clip in enumerate(clips):
        if str(clip["id"]) in task_ids:
            return _err("INVALID_PLAN", f"{path}.clips[{index}].id", "duplicate-id")
    for index, task in enumerate(tasks):
        for dep_index, dependency in enumerate(task["dependsOn"]):
            if dependency not in task_ids:
                return _err(
                    "INVALID_PLAN",
                    f"{path}.tasks[{index}].dependsOn[{dep_index}]",
                    "dangling-reference",
                )
    for index, task in enumerate(tasks):
        for target_index, target in enumerate(task["targets"]):
            if target not in clip_ids:
                return _err(
                    "INVALID_PLAN",
                    f"{path}.tasks[{index}].targets[{target_index}]",
                    "dangling-reference",
                )
    indegree: dict[str, int] = {}
    outgoing: dict[str, list[str]] = {}
    for task in tasks:
        task_id = str(task["id"])
        indegree[task_id] = 0
        outgoing[task_id] = []
    for task in tasks:
        task_id = str(task["id"])
        for dependency in task["dependsOn"]:
            indegree[task_id] = indegree.get(task_id, 0) + 1
            outgoing.setdefault(dependency, []).append(task_id)
    queue: list[str] = [str(task["id"]) for task in tasks if indegree.get(str(task["id"]), 0) == 0]
    visited = 0
    while queue:
        current = queue.pop(0)
        visited += 1
        for next_id in outgoing.get(current, []):
            count = indegree.get(next_id, 0) - 1
            indegree[next_id] = count
            if count == 0:
                queue.append(next_id)
    if visited != len(tasks):
        return _err("INVALID_PLAN", f"{path}.tasks", "dependency-cycle")
    nodes: set[str] = set()
    for task in tasks:
        nodes.add(str(task["id"]))
    for clip in clips:
        nodes.add(str(clip["id"]))
        nodes.add(str(clip["trackId"]))
        accepted = clip.get("accepted")
        if isinstance(accepted, dict) and isinstance(accepted.get("resourceId"), str):
            nodes.add(accepted["resourceId"])
        for reference in clip["references"]:
            nodes.add(str(reference["resourceId"]))
    for index, link in enumerate(links):
        if str(link["from"]) not in nodes:
            return _err("INVALID_PLAN", f"{path}.links[{index}].from", "dangling-reference")
        if str(link["to"]) not in nodes:
            return _err("INVALID_PLAN", f"{path}.links[{index}].to", "dangling-reference")
    seen_links: set[str] = set()
    for index, link in enumerate(links):
        key = f"{link['from']}\x00{link['to']}\x00{link['kind']}"
        if key in seen_links:
            return _err("INVALID_PLAN", f"{path}.links[{index}]", "duplicate-link")
        seen_links.add(key)
    return None


def _run_check(check: str, value: dict[str, Any], path: str) -> dict[str, str] | None:
    if check == "span-order":
        if value["end"] <= value["start"]:
            return _err("INVALID_SCHEMA", f"{path}.end", "span-order")
        return None
    if check == "link-endpoints-differ":
        if value["from"] == value["to"]:
            return _err("INVALID_SCHEMA", f"{path}.to", "self-link")
        return None
    if check == "task-depends-on-self":
        depends_on = value.get("dependsOn")
        if isinstance(depends_on, list) and value["id"] in depends_on:
            return _err(
                "INVALID_SCHEMA",
                f"{path}.dependsOn[{depends_on.index(value['id'])}]",
                "self-dependency",
            )
        return None
    if check == "patch-non-empty":
        if len(value) == 0:
            return _err("INVALID_SCHEMA", path, "empty-patch")
        return None
    if check == "audio-visual-duration":
        fps = value["fps"]
        ok, math_result, detail = _timebase_math(
            fps["numerator"], fps["denominator"], value["sampleRate"]
        )
        if not ok or math_result is None:
            return _err("INVALID_SCHEMA", f"{path}.durationTicks", detail or "timebase-overflow")
        if value["durationTicks"] % math_result["ticksPerFrame"] != 0:
            return _err("INVALID_SCHEMA", f"{path}.durationTicks", "frame-alignment")
        return None
    if check == "plan-graph":
        return _plan_graph_error(value, path)
    if check == "project-projection-mode":
        spec = value.get("spec")
        if not isinstance(spec, dict) or spec.get("mode") != value["mode"]:
            return _err("INVALID_SCHEMA", f"{path}.spec.mode", "mode-mismatch")
        return None
    if check == "error-status":
        if ERRORS.get(value["code"]) != value["status"]:
            return _err("INVALID_SCHEMA", f"{path}.status", "status-mismatch")
        return None
    if check == "sse-frame-id":
        data = value.get("data")
        if not isinstance(data, dict) or str(data.get("seq")) != value["id"]:
            return _err("INVALID_SCHEMA", f"{path}.id", "seq-mismatch")
        return None
    if check == "create-project-spec-mode":
        spec = value.get("spec")
        if not isinstance(spec, dict) or spec.get("mode") != value["mode"]:
            return _err("INVALID_SCHEMA", f"{path}.spec.mode", "mode-mismatch")
        return None
    if check == "submit-command-project":
        command = value.get("command")
        if not isinstance(command, dict) or command.get("projectId") != value["projectId"]:
            return _err("INVALID_SCHEMA", f"{path}.command.projectId", "project-mismatch")
        return None
    return _err("INVALID_SCHEMA", path, f"unknown-check:{check}")


def _run_checks(checks: Any, value: Any, path: str, errors: list[dict[str, str]]) -> None:
    if not isinstance(checks, list) or not isinstance(value, dict):
        return
    for check in checks:
        if not isinstance(check, str):
            continue
        problem = _run_check(check, value, path)
        if problem is not None:
            errors.append(problem)
            return


def _validate_shape(shape: dict[str, Any], value: Any, path: str, errors: list[dict[str, str]]) -> None:
    ref = shape.get("ref")
    if isinstance(ref, str):
        target = CONTRACT["types"].get(ref)
        if target is None:
            errors.append(_err("INVALID_SCHEMA", path, "unknown-type"))
            return
        _validate_shape(target, value, path, errors)
        return
    kind = shape.get("kind")
    if kind == "string":
        _validate_string_shape(shape, value, path, errors)
        return
    if kind == "safeInt":
        _validate_safe_int_shape(shape, value, path, errors)
        return
    if kind == "boolean":
        if not isinstance(value, bool):
            errors.append(_err("INVALID_SCHEMA", path, "expected-boolean"))
        return
    if kind == "const":
        if not _const_matches(shape.get("value"), value):
            errors.append(_err("INVALID_SCHEMA", path, "const-mismatch"))
        return
    if kind == "anyObject":
        if not _is_plain_object(value):
            errors.append(_err("INVALID_SCHEMA", path, "expected-object"))
            return
        _validate_json_value(value, path, errors, set())
        return
    if kind == "array":
        if not isinstance(value, list):
            errors.append(_err("INVALID_SCHEMA", path, "expected-array"))
            return
        minimum = shape.get("minItems")
        if isinstance(minimum, int) and len(value) < minimum:
            errors.append(_err("INVALID_SCHEMA", path, "too-few-items"))
        seen: set[str] = set()
        for index, item in enumerate(value):
            before = len(errors)
            _validate_shape(shape["items"], item, f"{path}[{index}]", errors)
            if shape.get("uniqueItems") is True and len(errors) == before:
                key = canonical_json(item)
                if key in seen:
                    errors.append(_err("INVALID_SCHEMA", f"{path}[{index}]", "duplicate-item"))
                else:
                    seen.add(key)
        return
    if kind == "object":
        if not _is_plain_object(value):
            errors.append(_err("INVALID_SCHEMA", path, "expected-object"))
            return
        before = len(errors)
        fields = shape.get("fields", {})
        for field, field_shape in fields.items():
            if field not in value:
                if field_shape.get("optional") is not True:
                    errors.append(_err("INVALID_SCHEMA", _child_path(path, field), "missing-field"))
            else:
                _validate_shape(field_shape, value[field], _child_path(path, field), errors)
        for key in sorted(
            value.keys(), key=lambda item: item.encode("utf-16-be", errors="surrogatepass")
        ):
            if key not in fields:
                errors.append(_err("INVALID_SCHEMA", _child_path(path, key), "unknown-field"))
        if len(errors) == before:
            _run_checks(shape.get("checks"), value, path, errors)
        return
    if kind == "union":
        if not _is_plain_object(value):
            errors.append(_err("INVALID_SCHEMA", path, "expected-object"))
            return
        discriminator = str(shape["discriminator"])
        disc_path = _child_path(path, discriminator)
        if discriminator not in value:
            errors.append(_err("INVALID_SCHEMA", disc_path, "missing-field"))
            return
        disc_value = value[discriminator]
        if not isinstance(disc_value, str):
            errors.append(_err("INVALID_SCHEMA", disc_path, "expected-string"))
            return
        variants = shape.get("variants", {})
        if disc_value not in variants:
            errors.append(_err("INVALID_SCHEMA", disc_path, "unknown-variant"))
            return
        _validate_shape(variants[disc_value], value, path, errors)
        return
    errors.append(_err("INVALID_SCHEMA", path, "unknown-shape"))


class _StrictJsonFault(Exception):
    def __init__(self, failure: dict[str, str]) -> None:
        super().__init__(failure["detail"])
        self.failure = failure


class _StrictJsonReader:
    def __init__(self, text: str) -> None:
        self.text = text
        self.index = 0

    def _peek(self) -> str:
        if self.index >= len(self.text):
            return ""
        return self.text[self.index]

    def parse(self) -> Any:
        self._skip_whitespace()
        value = self._read_value("$", 0)
        self._skip_whitespace()
        if self.index != len(self.text):
            raise ValueError("STRICT_JSON_SYNTAX")
        return value

    def _skip_whitespace(self) -> None:
        while self.index < len(self.text):
            ch = self._peek()
            if ch in (" ", "\t", "\n", "\r"):
                self.index += 1
            else:
                break

    def _enter_container(self, depth: int) -> None:
        if depth + 1 > MAX_DEPTH:
            raise _StrictJsonFault(_err("INVALID_SCHEMA", "$", "max-depth-exceeded"))

    def _read_value(self, path: str, depth: int) -> Any:
        self._skip_whitespace()
        ch = self._peek()
        if ch == "{":
            self._enter_container(depth)
            return self._read_object(path, depth + 1)
        if ch == "[":
            self._enter_container(depth)
            return self._read_array(path, depth + 1)
        if ch == '"':
            return self._read_string()
        if ch == "t":
            return self._read_literal("true", True)
        if ch == "f":
            return self._read_literal("false", False)
        if ch == "n":
            return self._read_literal("null", None)
        if ch == "-" or ("0" <= ch <= "9"):
            return self._read_number(path)
        raise ValueError("STRICT_JSON_SYNTAX")

    def _read_literal(self, token: str, value: Any) -> Any:
        if not self.text.startswith(token, self.index):
            raise ValueError("STRICT_JSON_SYNTAX")
        self.index += len(token)
        return value

    def _read_string(self) -> str:
        start = self.index
        self.index += 1
        closed = False
        while self.index < len(self.text):
            ch = self._peek()
            if ch == '"':
                self.index += 1
                closed = True
                break
            if ch == "\\":
                self.index += 2
                continue
            self.index += 1
        if not closed:
            raise ValueError("STRICT_JSON_SYNTAX")
        raw = self.text[start : self.index]
        decoded = json.loads(raw)
        if not isinstance(decoded, str):
            raise ValueError("STRICT_JSON_SYNTAX")
        return decoded

    def _read_digits(self) -> None:
        while self.index < len(self.text):
            ch = self._peek()
            if "0" <= ch <= "9":
                self.index += 1
            else:
                break

    def _read_number(self, path: str) -> int | ParsedJsonFloat:
        start = self.index
        if self._peek() == "-":
            self.index += 1
        first_digit = self._peek()
        if first_digit == "" or first_digit < "0" or first_digit > "9":
            raise ValueError("STRICT_JSON_SYNTAX")
        if first_digit == "0":
            self.index += 1
            next_digit = self._peek()
            if "0" <= next_digit <= "9":
                raise ValueError("STRICT_JSON_SYNTAX")
        else:
            self._read_digits()
        fractional = False
        if self._peek() == ".":
            fractional = True
            self.index += 1
            digit = self._peek()
            if digit == "" or digit < "0" or digit > "9":
                raise ValueError("STRICT_JSON_SYNTAX")
            self._read_digits()
        exponent_char = self._peek()
        if exponent_char in ("e", "E"):
            fractional = True
            self.index += 1
            sign = self._peek()
            if sign in ("+", "-"):
                self.index += 1
            digit = self._peek()
            if digit == "" or digit < "0" or digit > "9":
                raise ValueError("STRICT_JSON_SYNTAX")
            self._read_digits()
        token = self.text[start : self.index]
        if fractional:
            numeric = float(token)
            mantissa = re.split("[eE]", token)[0]
            significant = any("1" <= ch <= "9" for ch in mantissa)
            if (
                not math.isfinite(numeric)
                or abs(numeric) > MAX_ABS_NUMBER
                or (numeric == 0 and significant)
            ):
                raise _StrictJsonFault(_err("INVALID_SCHEMA", path, "not-safe-integer"))
            return ParsedJsonFloat(0.0 if numeric == 0 else numeric, token)
        digits = token[1:] if token.startswith("-") else token
        if len(digits) > 16:
            raise _StrictJsonFault(_err("INVALID_SCHEMA", path, "not-safe-integer"))
        numeric = int(token)
        if abs(numeric) > MAX_ABS_NUMBER:
            raise _StrictJsonFault(_err("INVALID_SCHEMA", path, "not-safe-integer"))
        return numeric

    def _read_array(self, path: str, depth: int) -> list[Any]:
        self.index += 1
        result: list[Any] = []
        self._skip_whitespace()
        if self._peek() == "]":
            self.index += 1
            return result
        while True:
            result.append(self._read_value(f"{path}[{len(result)}]", depth))
            self._skip_whitespace()
            ch = self._peek()
            if ch == ",":
                self.index += 1
                continue
            if ch == "]":
                self.index += 1
                return result
            raise ValueError("STRICT_JSON_SYNTAX")

    def _read_object(self, path: str, depth: int) -> dict[str, Any]:
        self.index += 1
        result: dict[str, Any] = {}
        self._skip_whitespace()
        if self._peek() == "}":
            self.index += 1
            return result
        while True:
            self._skip_whitespace()
            if self._peek() != '"':
                raise ValueError("STRICT_JSON_SYNTAX")
            key = self._read_string()
            self._skip_whitespace()
            if self._peek() != ":":
                raise ValueError("STRICT_JSON_SYNTAX")
            self.index += 1
            result[key] = self._read_value(_child_path(path, key), depth)
            self._skip_whitespace()
            ch = self._peek()
            if ch == ",":
                self.index += 1
                continue
            if ch == "}":
                self.index += 1
                return result
            raise ValueError("STRICT_JSON_SYNTAX")


def parse_contract_json(text: Any) -> dict[str, Any]:
    if not isinstance(text, str):
        return {"ok": False, "errors": [_err("INVALID_SCHEMA", "$", "expected-string")]}
    if _utf8_byte_length(text) > MAX_BYTES:
        return {"ok": False, "errors": [_err("INVALID_SCHEMA", "$", "max-bytes-exceeded")]}
    try:
        value = _StrictJsonReader(text).parse()
        return {"ok": True, "value": value}
    except _StrictJsonFault as exc:
        return {"ok": False, "errors": [exc.failure]}
    except Exception:
        return {"ok": False, "errors": [_err("INVALID_SCHEMA", "$", "invalid-json")]}


def _format_shortest_decimal(value: float) -> str:
    text = repr(float(value))
    sign = ""
    if text.startswith("-"):
        sign = "-"
        text = text[1:]
    if "e" in text or "E" in text:
        mantissa, exponent_text = re.split("[eE]", text)
        exponent = int(exponent_text)
    else:
        mantissa = text
        exponent = 0
    if "." in mantissa:
        int_part, frac_part = mantissa.split(".")
    else:
        int_part, frac_part = mantissa, ""
    raw = int_part + frac_part
    point_position = len(int_part)
    leading = len(raw) - len(raw.lstrip("0"))
    digits = raw.lstrip("0")
    if digits == "":
        return "0"
    n = point_position - leading + exponent
    k = len(digits)
    if k <= n <= 21:
        return sign + digits + "0" * (n - k)
    if 0 < n <= 21:
        return sign + digits[:n] + "." + digits[n:]
    if -6 < n <= 0:
        return sign + "0." + "0" * (-n) + digits
    exponent_out = n - 1
    mantissa_out = digits if k == 1 else digits[0] + "." + digits[1:]
    return sign + mantissa_out + "e" + ("+" if exponent_out >= 0 else "-") + str(abs(exponent_out))


def _canonical_number(value: Any) -> str:
    if isinstance(value, ParsedJsonFloat):
        numeric: int | float = float(value)
    elif isinstance(value, bool):
        raise ValueError("CANONICAL_UNSUPPORTED_VALUE")
    elif isinstance(value, (int, float)):
        numeric = value
    else:
        raise ValueError("CANONICAL_UNSUPPORTED_VALUE")
    if isinstance(numeric, int):
        if abs(numeric) > MAX_ABS_NUMBER:
            raise ValueError("CANONICAL_NON_SAFE_NUMBER")
        return str(numeric)
    if not math.isfinite(numeric) or abs(numeric) > MAX_ABS_NUMBER:
        raise ValueError("CANONICAL_NON_SAFE_NUMBER")
    if numeric == 0:
        return "0"
    if numeric.is_integer():
        return str(int(numeric))
    return _format_shortest_decimal(numeric)


def _try_canonical_number(value: Any) -> str | None:
    try:
        return _canonical_number(value)
    except (TypeError, ValueError):
        return None


def _measure_limits(value: Any) -> dict[str, str] | None:
    total = 0
    failed: dict[str, str] | None = None

    def add(text: str) -> bool:
        nonlocal total, failed
        total += _utf8_byte_length(text)
        if total > MAX_BYTES:
            failed = _err("INVALID_SCHEMA", "$", "max-bytes-exceeded")
            return False
        return True

    ancestors: set[int] = set()
    stack: list[dict[str, Any]] = []

    def enter(current: Any, depth: int) -> dict[str, Any] | None:
        nonlocal failed
        if current is None:
            add("null")
            return None
        if isinstance(current, ParsedJsonFloat):
            token = _try_canonical_number(current)
            if token is not None:
                add(token)
            return None
        if isinstance(current, bool):
            add("true" if current else "false")
            return None
        if isinstance(current, (int, float)):
            token = _try_canonical_number(current)
            if token is not None:
                add(token)
            return None
        if isinstance(current, str):
            add(_quote_json_string(current))
            return None
        if isinstance(current, list):
            next_depth = depth + 1
            if next_depth > MAX_DEPTH:
                failed = _err("INVALID_SCHEMA", "$", "max-depth-exceeded")
                return None
            marker = id(current)
            if marker in ancestors:
                failed = _err("INVALID_SCHEMA", "$", "cyclic-value")
                return None
            if not add("["):
                return None
            if len(current) == 0:
                add("]")
                return None
            ancestors.add(marker)
            return {"kind": "array", "value": current, "index": 0, "depth": next_depth}
        if _is_plain_object(current):
            next_depth = depth + 1
            if next_depth > MAX_DEPTH:
                failed = _err("INVALID_SCHEMA", "$", "max-depth-exceeded")
                return None
            marker = id(current)
            if marker in ancestors:
                failed = _err("INVALID_SCHEMA", "$", "cyclic-value")
                return None
            keys = sorted(
                current.keys(), key=lambda item: item.encode("utf-16-be", errors="surrogatepass")
            )
            if not add("{"):
                return None
            if len(keys) == 0:
                add("}")
                return None
            ancestors.add(marker)
            return {"kind": "object", "value": current, "keys": keys, "index": 0, "depth": next_depth}
        return None

    pending: Any = value
    pending_depth = 0
    has_pending = True
    while has_pending or stack:
        if failed is not None:
            return failed
        if has_pending:
            has_pending = False
            frame = enter(pending, pending_depth)
            if failed is not None:
                return failed
            if frame is not None:
                stack.append(frame)
            continue
        frame = stack[-1]
        if frame["kind"] == "array":
            items = frame["value"]
            if frame["index"] >= len(items):
                stack.pop()
                ancestors.discard(id(items))
                if not add("]"):
                    return failed
                continue
            if frame["index"] > 0 and not add(","):
                return failed
            pending = items[frame["index"]]
            frame["index"] += 1
            pending_depth = frame["depth"]
            has_pending = True
            continue
        keys = frame["keys"]
        source = frame["value"]
        if frame["index"] >= len(keys):
            stack.pop()
            ancestors.discard(id(source))
            if not add("}"):
                return failed
            continue
        if frame["index"] > 0 and not add(","):
            return failed
        key = keys[frame["index"]]
        frame["index"] += 1
        if not add(_quote_json_string(key)) or not add(":"):
            return failed
        pending = source[key]
        pending_depth = frame["depth"]
        has_pending = True
    return failed


def _serialize_canonical(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, ParsedJsonFloat):
        return _canonical_number(value)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return _canonical_number(value)
    if isinstance(value, str):
        return _quote_json_string(value)
    if isinstance(value, list):
        return "[" + ",".join(_serialize_canonical(item) for item in value) + "]"
    if isinstance(value, dict):
        if not all(isinstance(key, str) for key in value):
            raise ValueError("CANONICAL_UNSUPPORTED_VALUE")
        keys = sorted(
            value.keys(), key=lambda item: item.encode("utf-16-be", errors="surrogatepass")
        )
        parts = [
            _quote_json_string(key) + ":" + _serialize_canonical(value[key]) for key in keys
        ]
        return "{" + ",".join(parts) + "}"
    raise ValueError("CANONICAL_UNSUPPORTED_VALUE")


def _canonical_limit_message(detail: str) -> str:
    if detail == "max-depth-exceeded":
        return "MAX_DEPTH_EXCEEDED"
    if detail == "max-bytes-exceeded":
        return "MAX_BYTES_EXCEEDED"
    if detail == "cyclic-value":
        return "CYCLIC_VALUE"
    return "CANONICAL_LIMIT_EXCEEDED"


def _run_root_value(type_name: str, value: Any) -> dict[str, Any]:
    limit_error = _measure_limits(value)
    if limit_error is not None:
        return {"ok": False, "errors": [limit_error]}
    errors: list[dict[str, str]] = []
    _validate_shape({"ref": type_name}, value, "$", errors)
    if not errors:
        return {"ok": True}
    return {"ok": False, "errors": errors}


def _run_root(type_name: str, value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        parsed = parse_contract_json(value)
        if not parsed["ok"]:
            return parsed
        value = parsed["value"]
    return _run_root_value(type_name, value)


def validate_raw_json(type_name: Any, text: Any) -> dict[str, Any]:
    if not isinstance(type_name, str) or not _has_own(CONTRACT["types"], type_name):
        return {"ok": False, "errors": [_err("INVALID_SCHEMA", "$", "unknown-type")]}
    parsed = parse_contract_json(text)
    if not parsed["ok"]:
        return parsed
    return _run_root_value(type_name, parsed["value"])


def validate_span(value: Any) -> dict[str, Any]:
    return _run_root("Span", value)


def validate_byte_range(value: Any) -> dict[str, Any]:
    return _run_root("ByteRange", value)


def validate_ref(value: Any) -> dict[str, Any]:
    return _run_root("Ref", value)


def validate_clip(value: Any) -> dict[str, Any]:
    return _run_root("Clip", value)


def validate_link(value: Any) -> dict[str, Any]:
    return _run_root("Link", value)


def validate_task(value: Any) -> dict[str, Any]:
    return _run_root("Task", value)


def validate_plan(value: Any) -> dict[str, Any]:
    return _run_root("Plan", value)


def validate_rational(value: Any) -> dict[str, Any]:
    return _run_root("Rational", value)


def validate_project_spec(value: Any) -> dict[str, Any]:
    return _run_root("ProjectSpec", value)


def validate_project_projection(value: Any) -> dict[str, Any]:
    return _run_root("ProjectProjection", value)


def validate_clip_patch(value: Any) -> dict[str, Any]:
    return _run_root("ClipPatch", value)


def validate_fact_value(value: Any) -> dict[str, Any]:
    return _run_root("FactValue", value)


def validate_export_payload(value: Any) -> dict[str, Any]:
    return _run_root("ExportPayload", value)


def validate_command(value: Any) -> dict[str, Any]:
    return _run_root("Command", value)


def validate_command_result(value: Any) -> dict[str, Any]:
    return _run_root("CommandResult", value)


def validate_event(value: Any) -> dict[str, Any]:
    return _run_root("ProjectEvent", value)


def validate_proposal(value: Any) -> dict[str, Any]:
    return _run_root("Proposal", value)


def validate_ipc_request(value: Any) -> dict[str, Any]:
    return _run_root("IpcRequest", value)


def validate_ipc_response(value: Any) -> dict[str, Any]:
    return _run_root("IpcResponse", value)


def validate_sse_frame(value: Any) -> dict[str, Any]:
    return _run_root("SseFrame", value)


def _required_scopes_for(command: dict[str, Any]) -> list[str]:
    info = CONTRACT["commands"][command["type"]]
    templates = info.get("requiredScopes", [])
    tokens: list[str] = []
    for template in templates:
        if "[*]}" in template:
            start = template.index("{payload.") + len("{payload.")
            end = template.index("[*]}")
            field = template[start:end]
            prefix = template[: template.index("{")]
            payload = command.get("payload")
            ids = payload.get(field, []) if isinstance(payload, dict) else []
            for item in ids:
                tokens.append(f"{prefix}{item}")
        else:
            token = template.replace("{projectId}", str(command["projectId"]))
            match = re.search(r"\{payload\.([A-Za-z0-9_]+)\}", token)
            if match:
                payload = command.get("payload")
                value = payload.get(match.group(1)) if isinstance(payload, dict) else None
                token = token.replace(match.group(0), str(value))
            tokens.append(token)
    return tokens


def validate_command_submission(command: Any, context: Any) -> dict[str, Any]:
    errors: list[dict[str, str]] = []
    if isinstance(context, str):
        parsed = parse_contract_json(context)
        if not parsed["ok"]:
            return parsed
        context = parsed["value"]
    context_limit = _measure_limits(context)
    if context_limit is not None:
        return {"ok": False, "errors": [context_limit]}
    _validate_shape({"ref": "CommandContext"}, context, "$.context", errors)
    if errors:
        return {"ok": False, "errors": errors}
    if isinstance(command, str):
        parsed = parse_contract_json(command)
        if not parsed["ok"]:
            return parsed
        command = parsed["value"]
    command_limit = _measure_limits(command)
    if command_limit is not None:
        return {"ok": False, "errors": [command_limit]}
    _validate_shape({"ref": "Command"}, command, "$", errors)
    if errors:
        return {"ok": False, "errors": errors}
    cmd: dict[str, Any] = command
    ctx: dict[str, Any] = context
    if cmd["projectId"] != ctx["projectId"]:
        return {"ok": False, "errors": [_err("DENIED", "$.projectId", "project-mismatch")]}
    scope: list[str] = cmd["scope"]
    required = _required_scopes_for(cmd)
    for index, token in enumerate(scope):
        if token.startswith("project:") and token != f"project:{cmd['projectId']}":
            return {
                "ok": False,
                "errors": [_err("DENIED", f"$.scope[{index}]", "project-scope-mismatch")],
            }
    for token in required:
        if token not in scope:
            return {"ok": False, "errors": [_err("DENIED", "$.scope", "missing-required-scope")]}
    authorized: list[str] = ctx.get("authorizedScope", [])
    for index, token in enumerate(scope):
        if token not in authorized:
            return {
                "ok": False,
                "errors": [_err("DENIED", f"$.scope[{index}]", "scope-not-granted")],
            }
    if cmd["expectedRev"] != ctx["currentRev"]:
        return {"ok": False, "errors": [_err("STALE_REV", "$.expectedRev", "stale-rev")]}
    locked: list[str] = ctx.get("lockedScopes", [])
    for index, token in enumerate(scope):
        if token in locked:
            return {"ok": False, "errors": [_err("LOCKED", f"$.scope[{index}]", "locked-scope")]}
    requires_digest = (
        cmd["type"] in PLAN_BOUND_COMMANDS
        or CONTRACT["commands"][cmd["type"]].get("requiresPlanDigest") is True
    )
    has_digest = _has_own(cmd, "planDigest")
    if has_digest:
        current = ctx.get("currentPlanDigest")
        if not isinstance(current, str) or current != cmd["planDigest"]:
            return {
                "ok": False,
                "errors": [_err("INVALID_PLAN", "$.planDigest", "plan-digest-mismatch")],
            }
    elif requires_digest:
        return {"ok": False, "errors": [_err("INVALID_SCHEMA", "$.planDigest", "missing-field")]}
    return {"ok": True}


def validate_chat_request(request: Any, context: Any) -> dict[str, Any]:
    errors: list[dict[str, str]] = []
    if isinstance(request, str):
        parsed = parse_contract_json(request)
        if not parsed["ok"]:
            return parsed
        request = parsed["value"]
    request_limit = _measure_limits(request)
    if request_limit is not None:
        return {"ok": False, "errors": [request_limit]}
    _validate_shape({"ref": "IpcRequest"}, request, "$", errors)
    if errors:
        return {"ok": False, "errors": errors}
    req: dict[str, Any] = request
    if req.get("op") != "Chat":
        return {"ok": False, "errors": [_err("INVALID_SCHEMA", "$.op", "expected-chat-op")]}
    if isinstance(context, str):
        parsed = parse_contract_json(context)
        if not parsed["ok"]:
            return parsed
        context = parsed["value"]
    context_limit = _measure_limits(context)
    if context_limit is not None:
        return {"ok": False, "errors": [context_limit]}
    _validate_shape({"ref": "ScopeContext"}, context, "$.context", errors)
    if errors:
        return {"ok": False, "errors": errors}
    ctx: dict[str, Any] = context
    if req["projectId"] != ctx["projectId"]:
        return {"ok": False, "errors": [_err("DENIED", "$.projectId", "project-mismatch")]}
    scope: list[str] = req["scope"]
    required = [f"project:{req['projectId']}"]
    for index, token in enumerate(scope):
        if token.startswith("project:") and token != f"project:{req['projectId']}":
            return {
                "ok": False,
                "errors": [_err("DENIED", f"$.scope[{index}]", "project-scope-mismatch")],
            }
    for token in required:
        if token not in scope:
            return {"ok": False, "errors": [_err("DENIED", "$.scope", "missing-required-scope")]}
    authorized: list[str] = ctx.get("authorizedScope", [])
    for index, token in enumerate(scope):
        if token not in authorized:
            return {
                "ok": False,
                "errors": [_err("DENIED", f"$.scope[{index}]", "scope-not-granted")],
            }
    return {"ok": True}


def validate_event_for_command(command: Any, event: Any) -> dict[str, Any]:
    errors: list[dict[str, str]] = []
    if isinstance(command, str):
        parsed = parse_contract_json(command)
        if not parsed["ok"]:
            return parsed
        command = parsed["value"]
    command_limit = _measure_limits(command)
    if command_limit is not None:
        return {"ok": False, "errors": [command_limit]}
    _validate_shape({"ref": "Command"}, command, "$", errors)
    if errors:
        return {"ok": False, "errors": errors}
    if isinstance(event, str):
        parsed = parse_contract_json(event)
        if not parsed["ok"]:
            return parsed
        event = parsed["value"]
    event_limit = _measure_limits(event)
    if event_limit is not None:
        return {"ok": False, "errors": [event_limit]}
    if not _is_plain_object(event):
        _validate_shape({"ref": "ProjectEvent"}, event, "$", errors)
        return {"ok": True} if not errors else {"ok": False, "errors": errors}
    cmd: dict[str, Any] = command
    ev: dict[str, Any] = event
    expected_type = COMMAND_EVENTS.get(str(cmd["type"]), "")
    if ev.get("projectId") != cmd["projectId"]:
        return {
            "ok": False,
            "errors": [_err("EVENT_CONTRACT_MISMATCH", "$.projectId", "project-id-mismatch")],
        }
    if ev.get("commandId") != cmd["id"]:
        return {
            "ok": False,
            "errors": [_err("EVENT_CONTRACT_MISMATCH", "$.commandId", "command-id-mismatch")],
        }
    if ev.get("type") != expected_type:
        return {
            "ok": False,
            "errors": [_err("EVENT_CONTRACT_MISMATCH", "$.type", "event-type-mismatch")],
        }
    expected_hash = compute_input_hash(cmd)
    if ev.get("inputHash") != expected_hash:
        return {
            "ok": False,
            "errors": [_err("EVENT_CONTRACT_MISMATCH", "$.inputHash", "input-hash-mismatch")],
        }
    command_has_digest = _has_own(cmd, "planDigest")
    event_has_digest = _has_own(ev, "planDigest")
    if command_has_digest:
        if not event_has_digest or ev.get("planDigest") != cmd.get("planDigest"):
            return {
                "ok": False,
                "errors": [_err("EVENT_CONTRACT_MISMATCH", "$.planDigest", "plan-digest-mismatch")],
            }
    elif event_has_digest:
        return {
            "ok": False,
            "errors": [_err("EVENT_CONTRACT_MISMATCH", "$.planDigest", "plan-digest-mismatch")],
        }
    try:
        bodies_match = canonical_json(ev.get("body")) == canonical_json(cmd["payload"])
    except (TypeError, ValueError):
        bodies_match = False
    if not bodies_match:
        return {
            "ok": False,
            "errors": [_err("EVENT_CONTRACT_MISMATCH", "$.body", "body-mismatch")],
        }
    _validate_shape({"ref": "ProjectEvent"}, event, "$", errors)
    return {"ok": True} if not errors else {"ok": False, "errors": errors}


def canonical_json(value: Any) -> str:
    limit_error = _measure_limits(value)
    if limit_error is not None:
        raise ValueError(_canonical_limit_message(limit_error["detail"]))
    return _serialize_canonical(value)


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def compute_input_hash(command: Any) -> str:
    if not isinstance(command, dict):
        raise ValueError("INPUT_HASH_REQUIRES_OBJECT")
    payload = {key: value for key, value in command.items() if key != "id"}
    return _sha256_hex(canonical_json(payload))


def compute_plan_digest(plan: Any) -> str:
    return _sha256_hex(canonical_json(plan))


def decide_idempotency(existing_input_hash: str | None, command: Any) -> dict[str, Any]:
    input_hash = compute_input_hash(command)
    if existing_input_hash is None:
        return {"decision": "NEW", "inputHash": input_hash}
    if existing_input_hash == input_hash:
        return {"decision": "REPLAY", "inputHash": input_hash}
    return {"decision": "CONFLICT", "code": "IDEMPOTENCY_CONFLICT", "inputHash": input_hash}


def compute_timebase(fps: Any, sample_rate: Any) -> dict[str, Any]:
    errors: list[dict[str, str]] = []
    _validate_shape({"ref": "Rational"}, fps, "$.fps", errors)
    _validate_shape({"kind": "safeInt", "min": 1}, sample_rate, "$.sampleRate", errors)
    if errors:
        return {"ok": False, "errors": errors}
    rational: dict[str, Any] = fps
    ok, math_result, detail = _timebase_math(
        rational["numerator"], rational["denominator"], sample_rate
    )
    if not ok or math_result is None:
        return {"ok": False, "errors": [_err("INVALID_SCHEMA", "$", detail or "timebase-overflow")]}
    return {"ok": True, "value": math_result}


def frame_range_to_span(start_frame: Any, end_frame: Any, fps: Any, sample_rate: Any) -> dict[str, Any]:
    errors: list[dict[str, str]] = []
    _validate_shape({"kind": "safeInt", "min": 0}, start_frame, "$.startFrame", errors)
    _validate_shape({"kind": "safeInt", "min": 0}, end_frame, "$.endFrame", errors)
    _validate_shape({"ref": "Rational"}, fps, "$.fps", errors)
    _validate_shape({"kind": "safeInt", "min": 1}, sample_rate, "$.sampleRate", errors)
    if errors:
        return {"ok": False, "errors": errors}
    if end_frame <= start_frame:
        return {"ok": False, "errors": [_err("INVALID_SCHEMA", "$.endFrame", "span-order")]}
    rational: dict[str, Any] = fps
    ok, math_result, detail = _timebase_math(
        rational["numerator"], rational["denominator"], sample_rate
    )
    if not ok or math_result is None:
        return {"ok": False, "errors": [_err("INVALID_SCHEMA", "$", detail or "timebase-overflow")]}
    ticks_per_frame = math_result["ticksPerFrame"]
    if start_frame > MAX_SAFE_INTEGER // ticks_per_frame:
        return {"ok": False, "errors": [_err("INVALID_SCHEMA", "$.startFrame", "tick-overflow")]}
    if end_frame > MAX_SAFE_INTEGER // ticks_per_frame:
        return {"ok": False, "errors": [_err("INVALID_SCHEMA", "$.endFrame", "tick-overflow")]}
    return {
        "ok": True,
        "value": {"start": start_frame * ticks_per_frame, "end": end_frame * ticks_per_frame},
    }
