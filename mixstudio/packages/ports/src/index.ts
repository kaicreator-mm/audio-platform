/**
 * GENERATED FILE - DO NOT EDIT.
 * Source: packages/ports/contract/schema-v1.definition.json
 * Definition SHA-256: e7266051697451ffd190a86ed3f46072950e40461f33ef55bf37c94de3af7d36
 * Generator: packages/ports/scripts/generate-contracts.mjs
 * Regenerate: node packages/ports/scripts/generate-contracts.mjs
 */
import { createHash } from 'node:crypto'
export type JsonPrimitive = string | number | boolean | null
export type JsonValue = JsonPrimitive | JsonValue[] | { [key: string]: JsonValue }
export type JsonObject = { [key: string]: JsonValue }

export type ClipRole = "shot" | "overlay" | "audio"
export type LinkKind = "produces" | "uses" | "references" | "checks" | "places"
export type TaskEffect = "pure" | "local" | "provider" | "manual"
export type ProjectMode = "audio-visual" | "audio"
export type ChatRole = "user" | "assistant"
export type CommandType = "EditClip" | "SetFact" | "Plan" | "RevisePlan" | "Confirm" | "Cancel" | "Retry" | "Accept" | "Reject" | "Undo" | "Redo" | "Export"
export type ErrorCode = "BAD_REQUEST" | "DENIED" | "NOT_FOUND" | "IDEMPOTENCY_CONFLICT" | "STALE_REV" | "LOCKED" | "INVALID_SCHEMA" | "INVALID_PLAN" | "EVENT_CONTRACT_MISMATCH" | "UNKNOWN_CAPABILITY" | "PROVIDER_UNAVAILABLE"
export type IpcOps = "CreateProject" | "GetProject" | "ImportMedia" | "GetMedia" | "SubmitCommand" | "StreamEvents" | "Chat"

export interface VerdictError { code: string; path: string; detail: string }
export type Verdict = { ok: true } | { ok: false; errors: VerdictError[] }
export type ValueVerdict<T> = { ok: true; value: T } | { ok: false; errors: VerdictError[] }
export interface TimebaseInfo { timebase: number; ticksPerFrame: number }
export type IdempotencyDecision = { decision: 'NEW'; inputHash: string } | { decision: 'REPLAY'; inputHash: string } | { decision: 'CONFLICT'; code: 'IDEMPOTENCY_CONFLICT'; inputHash: string }

export type Span = { start: number; end: number }
export type ByteRange = { start: number; end: number }
export type Ref = { resourceId: string; versionId: string; digest: string }
export type Clip = { id: string; trackId: string; span: Span; sourceIn: number; role: ClipRole; intent: string; constraints: Array<string>; accepted?: Ref; references: Array<Ref>; transforms: JsonObject; locked: boolean }
export type Link = { from: string; to: string; kind: LinkKind; field?: string; span?: Span; hard: boolean }
export type Task = { id: string; definitionId: string; version: string; planRev: number; dependsOn: Array<string>; targets: Array<string>; capabilityId: string; inputs: Array<Ref>; checks: Array<string>; effect: TaskEffect }
export type Plan = { schemaVersion: "1"; planRev: number; tasks: Array<Task>; clips: Array<Clip>; links: Array<Link>; assumptions: Array<string>; alternatives: Array<string> }
export type Rational = { numerator: number; denominator: number }
export type AudioVisualProjectSpec = { mode: "audio-visual"; fps: Rational; sampleRate: number; durationTicks: number; width: number; height: number }
export type AudioProjectSpec = { mode: "audio"; sampleRate: number; durationTicks: number; channels: 1 | 2 }
export type ProjectSpec = AudioVisualProjectSpec | AudioProjectSpec
export type ClipPatch = { span?: Span; sourceIn?: number; trackId?: string; role?: ClipRole; intent?: string; constraints?: Array<string>; transforms?: JsonObject; locked?: boolean }
export type EditClipPayload = { clipId: string; patch: ClipPatch }
export type PriceFactValue = { kind: "price"; currency: string; minorUnits: number }
export type TextFactValue = { kind: "text"; text: string }
export type IntegerFactValue = { kind: "integer"; value: number }
export type BooleanFactValue = { kind: "boolean"; value: boolean }
export type FactValue = PriceFactValue | TextFactValue | IntegerFactValue | BooleanFactValue
export type SetFactPayload = { field: string; value: FactValue }
export type PlanPayload = { plan: Plan }
export type RevisePlanPayload = { plan: Plan; reason: string }
export type ConfirmPayload = { planRev: number }
export type CancelPayload = { taskIds: Array<string> }
export type RetryPayload = { taskId: string; attemptIntent: string }
export type AcceptPayload = { candidateId: string; taskId: string }
export type RejectPayload = { candidateId: string; taskId: string; reason?: string }
export type UndoPayload = { targetCommandId: string }
export type RedoPayload = { targetCommandId: string }
export type WavExportSpec = { format: "wav"; sampleRate: number; channels: 1 | 2; bitDepth: 16 | 24 | 32 }
export type Mp4ExportSpec = { format: "mp4"; width: number; height: number; fps: Rational; sampleRate: number }
export type ExportPayload = WavExportSpec | Mp4ExportSpec
export type CommandContext = { projectId: string; currentRev: number; authorizedScope: Array<string>; currentPlanDigest?: string; lockedScopes?: Array<string> }
export type ScopeContext = { projectId: string; authorizedScope: Array<string> }
export type ProjectProjection = { id: string; rev: number; name: string; mode: ProjectMode; spec: ProjectSpec; brief: string; sourceRefs: Array<Ref>; planDigest?: string }
export type CommandResult = { rev: number; eventIds: Array<string>; affected: Array<string>; kept: Array<string>; conflicts: Array<string>; runIds: Array<string> }
export type ChatMessage = { id: string; conversationId: string; role: ChatRole; text: string }
export type IpcError = { code: ErrorCode; status: number; message: string; object: string; recovery: string }
export type CreateProjectResult = { id: string; rev: number }
export type GetProjectResult = { project: ProjectProjection }
export type ImportMediaResult = { ref: Ref }
export type GetMediaResult = { contentType: string; contentLength: number; range?: ByteRange }
export type StreamEventsResult = { frames: Array<SseFrame> }
export type ChatResult = { messages: Array<ChatMessage>; proposals: Array<Proposal> }
export type SseFrame = { id: string; event: "project-event"; data: ProjectEvent }
export type Command = { id: string; projectId: string; expectedRev: number; type: "EditClip"; payload: EditClipPayload; scope: Array<string>; planDigest?: string } | { id: string; projectId: string; expectedRev: number; type: "SetFact"; payload: SetFactPayload; scope: Array<string>; planDigest?: string } | { id: string; projectId: string; expectedRev: number; type: "Plan"; payload: PlanPayload; scope: Array<string>; planDigest?: string } | { id: string; projectId: string; expectedRev: number; type: "RevisePlan"; payload: RevisePlanPayload; scope: Array<string>; planDigest: string } | { id: string; projectId: string; expectedRev: number; type: "Confirm"; payload: ConfirmPayload; scope: Array<string>; planDigest: string } | { id: string; projectId: string; expectedRev: number; type: "Cancel"; payload: CancelPayload; scope: Array<string>; planDigest?: string } | { id: string; projectId: string; expectedRev: number; type: "Retry"; payload: RetryPayload; scope: Array<string>; planDigest?: string } | { id: string; projectId: string; expectedRev: number; type: "Accept"; payload: AcceptPayload; scope: Array<string>; planDigest: string } | { id: string; projectId: string; expectedRev: number; type: "Reject"; payload: RejectPayload; scope: Array<string>; planDigest?: string } | { id: string; projectId: string; expectedRev: number; type: "Undo"; payload: UndoPayload; scope: Array<string>; planDigest?: string } | { id: string; projectId: string; expectedRev: number; type: "Redo"; payload: RedoPayload; scope: Array<string>; planDigest?: string } | { id: string; projectId: string; expectedRev: number; type: "Export"; payload: ExportPayload; scope: Array<string>; planDigest: string }
export type ProjectEvent = { schemaVersion: "1"; projectId: string; seq: number; commandId: string; type: "ClipEdited"; inputHash: string; planDigest?: string; body: EditClipPayload } | { schemaVersion: "1"; projectId: string; seq: number; commandId: string; type: "FactSet"; inputHash: string; planDigest?: string; body: SetFactPayload } | { schemaVersion: "1"; projectId: string; seq: number; commandId: string; type: "PlanProposed"; inputHash: string; planDigest?: string; body: PlanPayload } | { schemaVersion: "1"; projectId: string; seq: number; commandId: string; type: "PlanRevised"; inputHash: string; planDigest: string; body: RevisePlanPayload } | { schemaVersion: "1"; projectId: string; seq: number; commandId: string; type: "PlanConfirmed"; inputHash: string; planDigest: string; body: ConfirmPayload } | { schemaVersion: "1"; projectId: string; seq: number; commandId: string; type: "PlanCancelled"; inputHash: string; planDigest?: string; body: CancelPayload } | { schemaVersion: "1"; projectId: string; seq: number; commandId: string; type: "TaskRetried"; inputHash: string; planDigest?: string; body: RetryPayload } | { schemaVersion: "1"; projectId: string; seq: number; commandId: string; type: "CandidateAccepted"; inputHash: string; planDigest: string; body: AcceptPayload } | { schemaVersion: "1"; projectId: string; seq: number; commandId: string; type: "CandidateRejected"; inputHash: string; planDigest?: string; body: RejectPayload } | { schemaVersion: "1"; projectId: string; seq: number; commandId: string; type: "UndoApplied"; inputHash: string; planDigest?: string; body: UndoPayload } | { schemaVersion: "1"; projectId: string; seq: number; commandId: string; type: "RedoApplied"; inputHash: string; planDigest?: string; body: RedoPayload } | { schemaVersion: "1"; projectId: string; seq: number; commandId: string; type: "ExportRequested"; inputHash: string; planDigest: string; body: ExportPayload }
export type Proposal = { id: string; summary: string; type: "EditClip"; payload: EditClipPayload } | { id: string; summary: string; type: "SetFact"; payload: SetFactPayload } | { id: string; summary: string; type: "Plan"; payload: PlanPayload } | { id: string; summary: string; type: "RevisePlan"; payload: RevisePlanPayload } | { id: string; summary: string; type: "Confirm"; payload: ConfirmPayload } | { id: string; summary: string; type: "Cancel"; payload: CancelPayload } | { id: string; summary: string; type: "Retry"; payload: RetryPayload } | { id: string; summary: string; type: "Accept"; payload: AcceptPayload } | { id: string; summary: string; type: "Reject"; payload: RejectPayload } | { id: string; summary: string; type: "Undo"; payload: UndoPayload } | { id: string; summary: string; type: "Redo"; payload: RedoPayload } | { id: string; summary: string; type: "Export"; payload: ExportPayload }
export type IpcRequest = { schemaVersion: "1"; op: "CreateProject"; name: string; mode: ProjectMode; spec: ProjectSpec; brief: string; sourceRefs: Array<Ref> } | { schemaVersion: "1"; op: "GetProject"; projectId: string } | { schemaVersion: "1"; op: "ImportMedia"; projectId: string; ticket: string } | { schemaVersion: "1"; op: "GetMedia"; projectId: string; versionId: string; range?: ByteRange } | { schemaVersion: "1"; op: "SubmitCommand"; projectId: string; command: Command } | { schemaVersion: "1"; op: "StreamEvents"; projectId: string; afterSeq: number } | { schemaVersion: "1"; op: "Chat"; projectId: string; conversationId: string; scope: Array<string>; text: string; clientId: string }
export type IpcSuccessResponse = { schemaVersion: "1"; status: "ok"; op: "CreateProject"; result: CreateProjectResult } | { schemaVersion: "1"; status: "ok"; op: "GetProject"; result: GetProjectResult } | { schemaVersion: "1"; status: "ok"; op: "ImportMedia"; result: ImportMediaResult } | { schemaVersion: "1"; status: "ok"; op: "GetMedia"; result: GetMediaResult } | { schemaVersion: "1"; status: "ok"; op: "SubmitCommand"; result: CommandResult } | { schemaVersion: "1"; status: "ok"; op: "StreamEvents"; result: StreamEventsResult } | { schemaVersion: "1"; status: "ok"; op: "Chat"; result: ChatResult }
export type IpcFailureResponse = { schemaVersion: "1"; status: "error"; op: IpcOps; error: IpcError }
export type IpcResponse = IpcSuccessResponse | IpcFailureResponse

export const SCHEMA_VERSION = '1' as const
export const CONTRACT_VERSION = "1" as const
export const AUTHORITY = "docs/implementation/mixstudio-r3/L3.md#2-工程契约-v1" as const
export const DEFINITION_SHA256 = "e7266051697451ffd190a86ed3f46072950e40461f33ef55bf37c94de3af7d36" as const
const CONTRACT: any = {"_derived":{"commandEvents":{"Accept":"CandidateAccepted","Cancel":"PlanCancelled","Confirm":"PlanConfirmed","EditClip":"ClipEdited","Export":"ExportRequested","Plan":"PlanProposed","Redo":"RedoApplied","Reject":"CandidateRejected","Retry":"TaskRetried","RevisePlan":"PlanRevised","SetFact":"FactSet","Undo":"UndoApplied"}},"authority":"docs/implementation/mixstudio-r3/L3.md#2-工程契约-v1","commands":{"Accept":{"event":"CandidateAccepted","payload":"AcceptPayload","requiredScopes":["project:{projectId}","task:{payload.taskId}"],"requiresPlanDigest":true},"Cancel":{"event":"PlanCancelled","payload":"CancelPayload","requiredScopes":["project:{projectId}","task:{payload.taskIds[*]}"],"requiresPlanDigest":false},"Confirm":{"event":"PlanConfirmed","payload":"ConfirmPayload","requiredScopes":["project:{projectId}"],"requiresPlanDigest":true},"EditClip":{"event":"ClipEdited","payload":"EditClipPayload","requiredScopes":["project:{projectId}","clip:{payload.clipId}"],"requiresPlanDigest":false},"Export":{"event":"ExportRequested","payload":"ExportPayload","requiredScopes":["project:{projectId}","export:{projectId}"],"requiresPlanDigest":true},"Plan":{"event":"PlanProposed","payload":"PlanPayload","requiredScopes":["project:{projectId}"],"requiresPlanDigest":false},"Redo":{"event":"RedoApplied","payload":"RedoPayload","requiredScopes":["project:{projectId}"],"requiresPlanDigest":false},"Reject":{"event":"CandidateRejected","payload":"RejectPayload","requiredScopes":["project:{projectId}","task:{payload.taskId}"],"requiresPlanDigest":false},"Retry":{"event":"TaskRetried","payload":"RetryPayload","requiredScopes":["project:{projectId}","task:{payload.taskId}"],"requiresPlanDigest":false},"RevisePlan":{"event":"PlanRevised","payload":"RevisePlanPayload","requiredScopes":["project:{projectId}"],"requiresPlanDigest":true},"SetFact":{"event":"FactSet","payload":"SetFactPayload","requiredScopes":["project:{projectId}","fact:{payload.field}"],"requiresPlanDigest":false},"Undo":{"event":"UndoApplied","payload":"UndoPayload","requiredScopes":["project:{projectId}"],"requiresPlanDigest":false}},"contractVersion":"1","enums":{"chatRole":["user","assistant"],"clipRole":["shot","overlay","audio"],"commandType":["EditClip","SetFact","Plan","RevisePlan","Confirm","Cancel","Retry","Accept","Reject","Undo","Redo","Export"],"errorCode":["BAD_REQUEST","DENIED","NOT_FOUND","IDEMPOTENCY_CONFLICT","STALE_REV","LOCKED","INVALID_SCHEMA","INVALID_PLAN","EVENT_CONTRACT_MISMATCH","UNKNOWN_CAPABILITY","PROVIDER_UNAVAILABLE"],"ipcOps":["CreateProject","GetProject","ImportMedia","GetMedia","SubmitCommand","StreamEvents","Chat"],"linkKind":["produces","uses","references","checks","places"],"projectMode":["audio-visual","audio"],"taskEffect":["pure","local","provider","manual"]},"errors":{"BAD_REQUEST":400,"DENIED":403,"EVENT_CONTRACT_MISMATCH":422,"IDEMPOTENCY_CONFLICT":409,"INVALID_PLAN":422,"INVALID_SCHEMA":422,"LOCKED":409,"NOT_FOUND":404,"PROVIDER_UNAVAILABLE":503,"STALE_REV":409,"UNKNOWN_CAPABILITY":422},"ipc":{"requests":{"Chat":{"fields":{"clientId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"conversationId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"text":{"kind":"string","nonEmpty":true}}},"CreateProject":{"checks":["create-project-spec-mode"],"fields":{"brief":{"kind":"string"},"mode":{"enumRef":"projectMode","kind":"string"},"name":{"kind":"string","nonEmpty":true},"sourceRefs":{"items":{"ref":"Ref"},"kind":"array","uniqueItems":true},"spec":{"ref":"ProjectSpec"}}},"GetMedia":{"fields":{"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"range":{"optional":true,"ref":"ByteRange"},"versionId":{"kind":"string","nonEmpty":true,"patternRef":"id"}}},"GetProject":{"fields":{"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"}}},"ImportMedia":{"fields":{"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"ticket":{"kind":"string","nonEmpty":true}}},"StreamEvents":{"fields":{"afterSeq":{"kind":"safeInt","min":0},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"}}},"SubmitCommand":{"checks":["submit-command-project"],"fields":{"command":{"ref":"Command"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"}}}},"results":{"Chat":"ChatResult","CreateProject":"CreateProjectResult","GetMedia":"GetMediaResult","GetProject":"GetProjectResult","ImportMedia":"ImportMediaResult","StreamEvents":"StreamEventsResult","SubmitCommand":"CommandResult"}},"limits":{"maxAbsNumber":9007199254740991,"maxBytes":1000000,"maxDepth":256},"maxSafeInteger":9007199254740991,"patterns":{"currency":"^[A-Z]{3}$","id":"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$","scope":"^(project|track|clip|task|resource|fact|export):[A-Za-z0-9][A-Za-z0-9._-]{0,127}$","seqDecimal":"^[1-9][0-9]*$","sha256":"^[a-f0-9]{64}$"},"schema":"mixstudio-r3/ports-contract-definition/v1","semantics":{"canonicalNumbers":"language-independent-decimal","chatRequiredScopes":["project:{projectId}"],"eventContractMismatchStatus":422,"jsonNumbers":"safe-integer-or-finite-decimal","planDigestOnAllCommands":"optional-sha256","planRequiringPlanDigest":["RevisePlan","Confirm","Accept","Export"],"rawJsonNumbers":"strict-decimal-token-kind","scopeKinds":["project","track","clip","task","resource","fact","export"],"spanIntervals":"[start,end)","timestampTicks":"safe-integer"},"types":{"AcceptPayload":{"fields":{"candidateId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"taskId":{"kind":"string","nonEmpty":true,"patternRef":"id"}},"kind":"object"},"AudioProjectSpec":{"fields":{"channels":{"enum":[1,2],"kind":"safeInt"},"durationTicks":{"kind":"safeInt","min":1},"mode":{"kind":"const","value":"audio"},"sampleRate":{"kind":"safeInt","min":1}},"kind":"object"},"AudioVisualProjectSpec":{"checks":["audio-visual-duration"],"fields":{"durationTicks":{"kind":"safeInt","min":1},"fps":{"ref":"Rational"},"height":{"kind":"safeInt","min":1},"mode":{"kind":"const","value":"audio-visual"},"sampleRate":{"kind":"safeInt","min":1},"width":{"kind":"safeInt","min":1}},"kind":"object"},"BooleanFactValue":{"fields":{"kind":{"kind":"const","value":"boolean"},"value":{"kind":"boolean"}},"kind":"object"},"ByteRange":{"checks":["span-order"],"fields":{"end":{"kind":"safeInt","min":0},"start":{"kind":"safeInt","min":0}},"kind":"object"},"CancelPayload":{"fields":{"taskIds":{"items":{"kind":"string","nonEmpty":true,"patternRef":"id"},"kind":"array","minItems":1,"uniqueItems":true}},"kind":"object"},"ChatMessage":{"fields":{"conversationId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"role":{"enumRef":"chatRole","kind":"string"},"text":{"kind":"string"}},"kind":"object"},"ChatResult":{"fields":{"messages":{"items":{"ref":"ChatMessage"},"kind":"array"},"proposals":{"items":{"ref":"Proposal"},"kind":"array"}},"kind":"object"},"Clip":{"fields":{"accepted":{"optional":true,"ref":"Ref"},"constraints":{"items":{"kind":"string","nonEmpty":true},"kind":"array","uniqueItems":true},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"intent":{"kind":"string"},"locked":{"kind":"boolean"},"references":{"items":{"ref":"Ref"},"kind":"array","uniqueItems":true},"role":{"enumRef":"clipRole","kind":"string"},"sourceIn":{"kind":"safeInt","min":0},"span":{"ref":"Span"},"trackId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"transforms":{"kind":"anyObject"}},"kind":"object"},"ClipPatch":{"checks":["patch-non-empty"],"fields":{"constraints":{"items":{"kind":"string","nonEmpty":true},"kind":"array","optional":true,"uniqueItems":true},"intent":{"kind":"string","optional":true},"locked":{"kind":"boolean","optional":true},"role":{"enumRef":"clipRole","kind":"string","optional":true},"sourceIn":{"kind":"safeInt","min":0,"optional":true},"span":{"optional":true,"ref":"Span"},"trackId":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"id"},"transforms":{"kind":"anyObject","optional":true}},"kind":"object"},"Command":{"discriminator":"type","kind":"union","variants":{"Accept":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"AcceptPayload"},"planDigest":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"Accept"}},"kind":"object"},"Cancel":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"CancelPayload"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"Cancel"}},"kind":"object"},"Confirm":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"ConfirmPayload"},"planDigest":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"Confirm"}},"kind":"object"},"EditClip":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"EditClipPayload"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"EditClip"}},"kind":"object"},"Export":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"ExportPayload"},"planDigest":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"Export"}},"kind":"object"},"Plan":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"PlanPayload"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"Plan"}},"kind":"object"},"Redo":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"RedoPayload"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"Redo"}},"kind":"object"},"Reject":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"RejectPayload"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"Reject"}},"kind":"object"},"Retry":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"RetryPayload"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"Retry"}},"kind":"object"},"RevisePlan":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"RevisePlanPayload"},"planDigest":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"RevisePlan"}},"kind":"object"},"SetFact":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"SetFactPayload"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"SetFact"}},"kind":"object"},"Undo":{"fields":{"expectedRev":{"kind":"safeInt","min":0},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"UndoPayload"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"type":{"kind":"const","value":"Undo"}},"kind":"object"}}},"CommandContext":{"fields":{"authorizedScope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","uniqueItems":true},"currentPlanDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"currentRev":{"kind":"safeInt","min":0},"lockedScopes":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","optional":true,"uniqueItems":true},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"}},"kind":"object"},"CommandResult":{"fields":{"affected":{"items":{"kind":"string","nonEmpty":true,"patternRef":"id"},"kind":"array","uniqueItems":true},"conflicts":{"items":{"kind":"string","nonEmpty":true},"kind":"array","uniqueItems":true},"eventIds":{"items":{"kind":"string","nonEmpty":true,"patternRef":"id"},"kind":"array","minItems":1,"uniqueItems":true},"kept":{"items":{"kind":"string","nonEmpty":true,"patternRef":"id"},"kind":"array","uniqueItems":true},"rev":{"kind":"safeInt","min":0},"runIds":{"items":{"kind":"string","nonEmpty":true,"patternRef":"id"},"kind":"array","uniqueItems":true}},"kind":"object"},"ConfirmPayload":{"fields":{"planRev":{"kind":"safeInt","min":1}},"kind":"object"},"CreateProjectResult":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"rev":{"kind":"safeInt","min":0}},"kind":"object"},"EditClipPayload":{"fields":{"clipId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"patch":{"ref":"ClipPatch"}},"kind":"object"},"ExportPayload":{"discriminator":"format","kind":"union","variants":{"mp4":{"ref":"Mp4ExportSpec"},"wav":{"ref":"WavExportSpec"}}},"FactValue":{"discriminator":"kind","kind":"union","variants":{"boolean":{"ref":"BooleanFactValue"},"integer":{"ref":"IntegerFactValue"},"price":{"ref":"PriceFactValue"},"text":{"ref":"TextFactValue"}}},"GetMediaResult":{"fields":{"contentLength":{"kind":"safeInt","min":0},"contentType":{"kind":"string","nonEmpty":true},"range":{"optional":true,"ref":"ByteRange"}},"kind":"object"},"GetProjectResult":{"fields":{"project":{"ref":"ProjectProjection"}},"kind":"object"},"ImportMediaResult":{"fields":{"ref":{"ref":"Ref"}},"kind":"object"},"IntegerFactValue":{"fields":{"kind":{"kind":"const","value":"integer"},"value":{"kind":"safeInt"}},"kind":"object"},"IpcError":{"checks":["error-status"],"fields":{"code":{"enumRef":"errorCode","kind":"string","nonEmpty":true},"message":{"kind":"string","nonEmpty":true},"object":{"kind":"string","nonEmpty":true},"recovery":{"kind":"string","nonEmpty":true},"status":{"kind":"safeInt","max":599,"min":100}},"kind":"object"},"IpcFailureResponse":{"fields":{"error":{"ref":"IpcError"},"op":{"enumRef":"ipcOps","kind":"string","nonEmpty":true},"schemaVersion":{"kind":"const","value":"1"},"status":{"kind":"const","value":"error"}},"kind":"object"},"IpcRequest":{"discriminator":"op","kind":"union","variants":{"Chat":{"fields":{"clientId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"conversationId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"op":{"kind":"const","value":"Chat"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"scope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","minItems":1,"uniqueItems":true},"text":{"kind":"string","nonEmpty":true}},"kind":"object"},"CreateProject":{"checks":["create-project-spec-mode"],"fields":{"brief":{"kind":"string"},"mode":{"enumRef":"projectMode","kind":"string"},"name":{"kind":"string","nonEmpty":true},"op":{"kind":"const","value":"CreateProject"},"schemaVersion":{"kind":"const","value":"1"},"sourceRefs":{"items":{"ref":"Ref"},"kind":"array","uniqueItems":true},"spec":{"ref":"ProjectSpec"}},"kind":"object"},"GetMedia":{"fields":{"op":{"kind":"const","value":"GetMedia"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"range":{"optional":true,"ref":"ByteRange"},"schemaVersion":{"kind":"const","value":"1"},"versionId":{"kind":"string","nonEmpty":true,"patternRef":"id"}},"kind":"object"},"GetProject":{"fields":{"op":{"kind":"const","value":"GetProject"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"}},"kind":"object"},"ImportMedia":{"fields":{"op":{"kind":"const","value":"ImportMedia"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"ticket":{"kind":"string","nonEmpty":true}},"kind":"object"},"StreamEvents":{"fields":{"afterSeq":{"kind":"safeInt","min":0},"op":{"kind":"const","value":"StreamEvents"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"}},"kind":"object"},"SubmitCommand":{"checks":["submit-command-project"],"fields":{"command":{"ref":"Command"},"op":{"kind":"const","value":"SubmitCommand"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"}},"kind":"object"}}},"IpcResponse":{"discriminator":"status","kind":"union","variants":{"error":{"ref":"IpcFailureResponse"},"ok":{"ref":"IpcSuccessResponse"}}},"IpcSuccessResponse":{"discriminator":"op","kind":"union","variants":{"Chat":{"fields":{"op":{"kind":"const","value":"Chat"},"result":{"ref":"ChatResult"},"schemaVersion":{"kind":"const","value":"1"},"status":{"kind":"const","value":"ok"}},"kind":"object"},"CreateProject":{"fields":{"op":{"kind":"const","value":"CreateProject"},"result":{"ref":"CreateProjectResult"},"schemaVersion":{"kind":"const","value":"1"},"status":{"kind":"const","value":"ok"}},"kind":"object"},"GetMedia":{"fields":{"op":{"kind":"const","value":"GetMedia"},"result":{"ref":"GetMediaResult"},"schemaVersion":{"kind":"const","value":"1"},"status":{"kind":"const","value":"ok"}},"kind":"object"},"GetProject":{"fields":{"op":{"kind":"const","value":"GetProject"},"result":{"ref":"GetProjectResult"},"schemaVersion":{"kind":"const","value":"1"},"status":{"kind":"const","value":"ok"}},"kind":"object"},"ImportMedia":{"fields":{"op":{"kind":"const","value":"ImportMedia"},"result":{"ref":"ImportMediaResult"},"schemaVersion":{"kind":"const","value":"1"},"status":{"kind":"const","value":"ok"}},"kind":"object"},"StreamEvents":{"fields":{"op":{"kind":"const","value":"StreamEvents"},"result":{"ref":"StreamEventsResult"},"schemaVersion":{"kind":"const","value":"1"},"status":{"kind":"const","value":"ok"}},"kind":"object"},"SubmitCommand":{"fields":{"op":{"kind":"const","value":"SubmitCommand"},"result":{"ref":"CommandResult"},"schemaVersion":{"kind":"const","value":"1"},"status":{"kind":"const","value":"ok"}},"kind":"object"}}},"Link":{"checks":["link-endpoints-differ"],"fields":{"field":{"kind":"string","nonEmpty":true,"optional":true},"\u0066rom":{"kind":"string","nonEmpty":true,"patternRef":"id"},"hard":{"kind":"boolean"},"kind":{"enumRef":"linkKind","kind":"string"},"span":{"optional":true,"ref":"Span"},"to":{"kind":"string","nonEmpty":true,"patternRef":"id"}},"kind":"object"},"Mp4ExportSpec":{"fields":{"format":{"kind":"const","value":"mp4"},"fps":{"ref":"Rational"},"height":{"kind":"safeInt","min":1},"sampleRate":{"kind":"safeInt","min":1},"width":{"kind":"safeInt","min":1}},"kind":"object"},"Plan":{"checks":["plan-graph"],"fields":{"alternatives":{"items":{"kind":"string","nonEmpty":true},"kind":"array","uniqueItems":true},"assumptions":{"items":{"kind":"string","nonEmpty":true},"kind":"array","uniqueItems":true},"clips":{"items":{"ref":"Clip"},"kind":"array"},"links":{"items":{"ref":"Link"},"kind":"array"},"planRev":{"kind":"safeInt","min":1},"schemaVersion":{"kind":"const","value":"1"},"tasks":{"items":{"ref":"Task"},"kind":"array","minItems":1}},"kind":"object"},"PlanPayload":{"fields":{"plan":{"ref":"Plan"}},"kind":"object"},"PriceFactValue":{"fields":{"currency":{"kind":"string","nonEmpty":true,"patternRef":"currency"},"kind":{"kind":"const","value":"price"},"minorUnits":{"kind":"safeInt","min":0}},"kind":"object"},"ProjectEvent":{"discriminator":"type","kind":"union","variants":{"CandidateAccepted":{"fields":{"body":{"ref":"AcceptPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"CandidateAccepted"}},"kind":"object"},"CandidateRejected":{"fields":{"body":{"ref":"RejectPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"CandidateRejected"}},"kind":"object"},"ClipEdited":{"fields":{"body":{"ref":"EditClipPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"ClipEdited"}},"kind":"object"},"ExportRequested":{"fields":{"body":{"ref":"ExportPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"ExportRequested"}},"kind":"object"},"FactSet":{"fields":{"body":{"ref":"SetFactPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"FactSet"}},"kind":"object"},"PlanCancelled":{"fields":{"body":{"ref":"CancelPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"PlanCancelled"}},"kind":"object"},"PlanConfirmed":{"fields":{"body":{"ref":"ConfirmPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"PlanConfirmed"}},"kind":"object"},"PlanProposed":{"fields":{"body":{"ref":"PlanPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"PlanProposed"}},"kind":"object"},"PlanRevised":{"fields":{"body":{"ref":"RevisePlanPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"PlanRevised"}},"kind":"object"},"RedoApplied":{"fields":{"body":{"ref":"RedoPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"RedoApplied"}},"kind":"object"},"TaskRetried":{"fields":{"body":{"ref":"RetryPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"TaskRetried"}},"kind":"object"},"UndoApplied":{"fields":{"body":{"ref":"UndoPayload"},"commandId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputHash":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"schemaVersion":{"kind":"const","value":"1"},"seq":{"kind":"safeInt","min":1},"type":{"kind":"const","value":"UndoApplied"}},"kind":"object"}}},"ProjectProjection":{"checks":["project-projection-mode"],"fields":{"brief":{"kind":"string"},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"mode":{"enumRef":"projectMode","kind":"string"},"name":{"kind":"string","nonEmpty":true},"planDigest":{"kind":"string","nonEmpty":true,"optional":true,"patternRef":"sha256"},"rev":{"kind":"safeInt","min":0},"sourceRefs":{"items":{"ref":"Ref"},"kind":"array","uniqueItems":true},"spec":{"ref":"ProjectSpec"}},"kind":"object"},"ProjectSpec":{"discriminator":"mode","kind":"union","variants":{"audio":{"ref":"AudioProjectSpec"},"audio-visual":{"ref":"AudioVisualProjectSpec"}}},"Proposal":{"discriminator":"type","kind":"union","variants":{"Accept":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"AcceptPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"Accept"}},"kind":"object"},"Cancel":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"CancelPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"Cancel"}},"kind":"object"},"Confirm":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"ConfirmPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"Confirm"}},"kind":"object"},"EditClip":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"EditClipPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"EditClip"}},"kind":"object"},"Export":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"ExportPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"Export"}},"kind":"object"},"Plan":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"PlanPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"Plan"}},"kind":"object"},"Redo":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"RedoPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"Redo"}},"kind":"object"},"Reject":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"RejectPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"Reject"}},"kind":"object"},"Retry":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"RetryPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"Retry"}},"kind":"object"},"RevisePlan":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"RevisePlanPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"RevisePlan"}},"kind":"object"},"SetFact":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"SetFactPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"SetFact"}},"kind":"object"},"Undo":{"fields":{"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"payload":{"ref":"UndoPayload"},"summary":{"kind":"string","nonEmpty":true},"type":{"kind":"const","value":"Undo"}},"kind":"object"}}},"Rational":{"fields":{"denominator":{"kind":"safeInt","min":1},"numerator":{"kind":"safeInt","min":1}},"kind":"object"},"RedoPayload":{"fields":{"targetCommandId":{"kind":"string","nonEmpty":true,"patternRef":"id"}},"kind":"object"},"Ref":{"fields":{"digest":{"kind":"string","nonEmpty":true,"patternRef":"sha256"},"resourceId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"versionId":{"kind":"string","nonEmpty":true,"patternRef":"id"}},"kind":"object"},"RejectPayload":{"fields":{"candidateId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"reason":{"kind":"string","nonEmpty":true,"optional":true},"taskId":{"kind":"string","nonEmpty":true,"patternRef":"id"}},"kind":"object"},"RetryPayload":{"fields":{"attemptIntent":{"kind":"string","nonEmpty":true,"patternRef":"id"},"taskId":{"kind":"string","nonEmpty":true,"patternRef":"id"}},"kind":"object"},"RevisePlanPayload":{"fields":{"plan":{"ref":"Plan"},"reason":{"kind":"string","nonEmpty":true}},"kind":"object"},"ScopeContext":{"fields":{"authorizedScope":{"items":{"kind":"string","nonEmpty":true,"patternRef":"scope"},"kind":"array","uniqueItems":true},"projectId":{"kind":"string","nonEmpty":true,"patternRef":"id"}},"kind":"object"},"SetFactPayload":{"fields":{"field":{"kind":"string","nonEmpty":true,"patternRef":"id"},"value":{"ref":"FactValue"}},"kind":"object"},"Span":{"checks":["span-order"],"fields":{"end":{"kind":"safeInt","min":0},"start":{"kind":"safeInt","min":0}},"kind":"object"},"SseFrame":{"checks":["sse-frame-id"],"fields":{"data":{"ref":"ProjectEvent"},"event":{"kind":"const","value":"project-event"},"id":{"kind":"string","nonEmpty":true,"patternRef":"seqDecimal"}},"kind":"object"},"StreamEventsResult":{"fields":{"frames":{"items":{"ref":"SseFrame"},"kind":"array"}},"kind":"object"},"Task":{"checks":["task-depends-on-self"],"fields":{"capabilityId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"checks":{"items":{"kind":"string","nonEmpty":true},"kind":"array","uniqueItems":true},"definitionId":{"kind":"string","nonEmpty":true,"patternRef":"id"},"dependsOn":{"items":{"kind":"string","nonEmpty":true,"patternRef":"id"},"kind":"array","uniqueItems":true},"effect":{"enumRef":"taskEffect","kind":"string"},"id":{"kind":"string","nonEmpty":true,"patternRef":"id"},"inputs":{"items":{"ref":"Ref"},"kind":"array","uniqueItems":true},"planRev":{"kind":"safeInt","min":0},"targets":{"items":{"kind":"string","nonEmpty":true,"patternRef":"id"},"kind":"array","uniqueItems":true},"version":{"kind":"string","nonEmpty":true}},"kind":"object"},"TextFactValue":{"fields":{"kind":{"kind":"const","value":"text"},"text":{"kind":"string"}},"kind":"object"},"UndoPayload":{"fields":{"targetCommandId":{"kind":"string","nonEmpty":true,"patternRef":"id"}},"kind":"object"},"WavExportSpec":{"fields":{"bitDepth":{"enum":[16,24,32],"kind":"safeInt"},"channels":{"enum":[1,2],"kind":"safeInt"},"format":{"kind":"const","value":"wav"},"sampleRate":{"kind":"safeInt","min":1}},"kind":"object"}}}
const PATTERNS: Record<string, string> = CONTRACT.patterns
const ENUMS: Record<string, unknown[]> = CONTRACT.enums
const ERRORS: Record<string, number> = CONTRACT.errors
export const MAX_SAFE_INTEGER = 9007199254740991 as const
export const MAX_DEPTH = 256 as const
export const MAX_BYTES = 1000000 as const
export const MAX_ABS_NUMBER = 9007199254740991 as const
const COMMANDS: Record<string, any> = CONTRACT.commands
const COMMAND_TYPES: string[] = ["EditClip","SetFact","Plan","RevisePlan","Confirm","Cancel","Retry","Accept","Reject","Undo","Redo","Export"]
export const COMMAND_EVENTS: Record<string, string> = {"EditClip":"ClipEdited","SetFact":"FactSet","Plan":"PlanProposed","RevisePlan":"PlanRevised","Confirm":"PlanConfirmed","Cancel":"PlanCancelled","Retry":"TaskRetried","Accept":"CandidateAccepted","Reject":"CandidateRejected","Undo":"UndoApplied","Redo":"RedoApplied","Export":"ExportRequested"}
const IPC_OPS: string[] = ["CreateProject","GetProject","ImportMedia","GetMedia","SubmitCommand","StreamEvents","Chat"]
const PLAN_BOUND_COMMANDS: string[] = ["RevisePlan","Confirm","Accept","Export"]

type Shape = Record<string, any>
type ErrorList = VerdictError[]

export const ERROR_STATUS: Record<string, number> = ERRORS

export function isCommandType(value: string): boolean {
  return COMMAND_TYPES.includes(value)
}

export function isIpcOperation(value: string): boolean {
  return IPC_OPS.includes(value)
}

function err(code: string, path: string, detail: string): VerdictError {
  return { code, path, detail }
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) return false
  const proto = Object.getPrototypeOf(value)
  return proto === Object.prototype || proto === null
}

function hasOwn(value: Record<string, unknown>, key: string): boolean {
  return Object.prototype.hasOwnProperty.call(value, key)
}

function compareUtf16(left: string, right: string): number {
  return left < right ? -1 : left > right ? 1 : 0
}

const patternCache = new Map<string, RegExp>()

function patternFor(pattern: string): RegExp {
  let compiled = patternCache.get(pattern)
  if (!compiled) {
    compiled = new RegExp(pattern, 'u')
    patternCache.set(pattern, compiled)
  }
  return compiled
}

function childPath(path: string, key: string): string {
  return /^[A-Za-z_][A-Za-z0-9_]*$/u.test(key) ? `${path}.${key}` : `${path}[${quoteJsonString(key)}]`
}

export class ParsedJsonFloat {
  readonly value: number
  readonly lexeme: string

  constructor(value: number, lexeme: string) {
    this.value = value
    this.lexeme = lexeme
  }

  valueOf(): number {
    return this.value
  }

  toJSON(): number {
    return this.value
  }
}

function utf8ByteLength(text: string): number {
  return new TextEncoder().encode(text).length
}

function quoteJsonString(value: string): string {
  let out = '"'
  for (let index = 0; index < value.length; index += 1) {
    const code = value.charCodeAt(index)
    if (code === 0x22) out += '\\"'
    else if (code === 0x5c) out += '\\\\'
    else if (code === 0x08) out += '\\b'
    else if (code === 0x0c) out += '\\f'
    else if (code === 0x0a) out += '\\n'
    else if (code === 0x0d) out += '\\r'
    else if (code === 0x09) out += '\\t'
    else if (code < 0x20) out += `\\u${code.toString(16).padStart(4, '0')}`
    else if (code >= 0xd800 && code <= 0xdbff) {
      const next = index + 1 < value.length ? value.charCodeAt(index + 1) : -1
      if (next >= 0xdc00 && next <= 0xdfff) {
        out += value.charAt(index) + value.charAt(index + 1)
        index += 1
      } else {
        out += `\\u${code.toString(16).padStart(4, '0')}`
      }
    } else if (code >= 0xdc00 && code <= 0xdfff) {
      out += `\\u${code.toString(16).padStart(4, '0')}`
    } else {
      out += value.charAt(index)
    }
  }
  return `${out}"`
}

function canonicalNumber(value: unknown): string | null {
  const numeric = value instanceof ParsedJsonFloat ? value.value : value
  if (typeof numeric !== 'number' || !Number.isFinite(numeric) || Math.abs(numeric) > MAX_ABS_NUMBER) {
    return null
  }
  return JSON.stringify(numeric) as string
}

function canonicalNumberOrThrow(value: unknown): string {
  const token = canonicalNumber(value)
  if (token === null) throw new Error('CANONICAL_NON_SAFE_NUMBER')
  return token
}

type LimitFrame =
  | { kind: 'array'; value: unknown[]; index: number; depth: number }
  | { kind: 'object'; value: Record<string, unknown>; keys: string[]; index: number; depth: number }

function checkValueLimits(value: unknown): VerdictError | null {
  let bytes = 0
  let failed: VerdictError | null = null
  const add = (text: string): boolean => {
    bytes += utf8ByteLength(text)
    if (bytes > MAX_BYTES) {
      failed = err('INVALID_SCHEMA', '$', 'max-bytes-exceeded')
      return false
    }
    return true
  }
  const ancestors = new Set<object>()
  const stack: LimitFrame[] = []
  const enter = (current: unknown, depth: number): LimitFrame | null => {
    if (current === null) {
      add('null')
      return null
    }
    if (current instanceof ParsedJsonFloat) {
      const token = canonicalNumber(current)
      if (token !== null) add(token)
      return null
    }
    const kind = typeof current
    if (kind === 'boolean') {
      add(current ? 'true' : 'false')
      return null
    }
    if (kind === 'number') {
      const token = canonicalNumber(current)
      if (token !== null) add(token)
      return null
    }
    if (kind === 'string') {
      add(quoteJsonString(current as string))
      return null
    }
    if (Array.isArray(current)) {
      const nextDepth = depth + 1
      if (nextDepth > MAX_DEPTH) {
        failed = err('INVALID_SCHEMA', '$', 'max-depth-exceeded')
        return null
      }
      if (ancestors.has(current)) {
        failed = err('INVALID_SCHEMA', '$', 'cyclic-value')
        return null
      }
      if (!add('[')) return null
      if (current.length === 0) {
        add(']')
        return null
      }
      ancestors.add(current)
      return { kind: 'array', value: current, index: 0, depth: nextDepth }
    }
    if (isPlainObject(current)) {
      const nextDepth = depth + 1
      if (nextDepth > MAX_DEPTH) {
        failed = err('INVALID_SCHEMA', '$', 'max-depth-exceeded')
        return null
      }
      if (ancestors.has(current)) {
        failed = err('INVALID_SCHEMA', '$', 'cyclic-value')
        return null
      }
      const keys = Object.keys(current).sort(compareUtf16)
      if (!add('{')) return null
      if (keys.length === 0) {
        add('}')
        return null
      }
      ancestors.add(current)
      return { kind: 'object', value: current, keys, index: 0, depth: nextDepth }
    }
    return null
  }
  let pending: unknown = value
  let pendingDepth = 0
  let hasPending = true
  while (hasPending || stack.length > 0) {
    if (failed) return failed
    if (hasPending) {
      hasPending = false
      const frame = enter(pending, pendingDepth)
      if (failed) return failed
      if (frame) stack.push(frame)
      continue
    }
    const frame = stack[stack.length - 1] as LimitFrame
    if (frame.kind === 'array') {
      if (frame.index >= frame.value.length) {
        stack.pop()
        ancestors.delete(frame.value)
        if (!add(']')) return failed
        continue
      }
      if (frame.index > 0 && !add(',')) return failed
      const child = frame.value[frame.index]
      frame.index += 1
      pending = child
      pendingDepth = frame.depth
      hasPending = true
      continue
    }
    if (frame.index >= frame.keys.length) {
      stack.pop()
      ancestors.delete(frame.value)
      if (!add('}')) return failed
      continue
    }
    if (frame.index > 0 && !add(',')) return failed
    const key = frame.keys[frame.index] as string
    frame.index += 1
    if (!add(quoteJsonString(key)) || !add(':')) return failed
    pending = frame.value[key]
    pendingDepth = frame.depth
    hasPending = true
  }
  return failed
}

function serializeCanonical(value: unknown): string {
  if (value === null) return 'null'
  if (value instanceof ParsedJsonFloat) return canonicalNumberOrThrow(value)
  if (typeof value === 'boolean') return value ? 'true' : 'false'
  if (typeof value === 'number') return canonicalNumberOrThrow(value)
  if (typeof value === 'string') return quoteJsonString(value)
  if (Array.isArray(value)) {
    return `[${value.map((item) => serializeCanonical(item)).join(',')}]`
  }
  if (isPlainObject(value)) {
    const keys = Object.keys(value).sort(compareUtf16)
    return `{${keys.map((key) => `${quoteJsonString(key)}:${serializeCanonical(value[key])}`).join(',')}}`
  }
  throw new Error('CANONICAL_UNSUPPORTED_VALUE')
}

function canonicalLimitMessage(detail: string): string {
  if (detail === 'max-depth-exceeded') return 'MAX_DEPTH_EXCEEDED'
  if (detail === 'max-bytes-exceeded') return 'MAX_BYTES_EXCEEDED'
  if (detail === 'cyclic-value') return 'CYCLIC_VALUE'
  return 'CANONICAL_LIMIT_EXCEEDED'
}

function gcd(left: number, right: number): number {
  let a = left
  let b = right
  while (b !== 0) {
    const next = a % b
    a = b
    b = next
  }
  return a
}

function timebaseMath(
  numerator: number,
  denominator: number,
  sampleRate: number,
): { ok: true; timebase: number; ticksPerFrame: number } | { ok: false; detail: string } {
  const divisor = gcd(numerator, sampleRate)
  const reduced = numerator / divisor
  if (reduced > Math.floor(MAX_SAFE_INTEGER / sampleRate)) {
    return { ok: false, detail: 'timebase-overflow' }
  }
  const timebase = reduced * sampleRate
  if (!Number.isSafeInteger(timebase)) return { ok: false, detail: 'timebase-overflow' }
  if (denominator > Math.floor(MAX_SAFE_INTEGER / timebase)) {
    return { ok: false, detail: 'timebase-overflow' }
  }
  const product = timebase * denominator
  if (product % numerator !== 0) return { ok: false, detail: 'tpf-not-integer' }
  const ticksPerFrame = product / numerator
  if (!Number.isSafeInteger(ticksPerFrame) || ticksPerFrame < 1) {
    return { ok: false, detail: 'timebase-overflow' }
  }
  return { ok: true, timebase, ticksPerFrame }
}

function validateJsonValue(value: unknown, path: string, errors: ErrorList, stack: unknown[]): void {
  if (value === null) return
  if (value instanceof ParsedJsonFloat) {
    const numeric = value.value
    if (!Number.isFinite(numeric) || Math.abs(numeric) > MAX_ABS_NUMBER) {
      errors.push(err('INVALID_SCHEMA', path, 'not-safe-integer'))
    }
    return
  }
  if (typeof value === 'number') {
    if (!Number.isFinite(value) || Math.abs(value) > MAX_ABS_NUMBER) {
      errors.push(err('INVALID_SCHEMA', path, 'not-safe-integer'))
    }
    return
  }
  const kind = typeof value
  if (kind === 'boolean' || kind === 'string') return
  if (kind !== 'object') {
    errors.push(err('INVALID_SCHEMA', path, 'invalid-json-value'))
    return
  }
  if (stack.includes(value)) {
    errors.push(err('INVALID_SCHEMA', path, 'invalid-json-value'))
    return
  }
  stack.push(value)
  if (Array.isArray(value)) {
    for (let index = 0; index < value.length; index += 1) {
      validateJsonValue(value[index], `${path}[${index}]`, errors, stack)
    }
  } else if (isPlainObject(value)) {
    for (const key of Object.keys(value).sort(compareUtf16)) {
      validateJsonValue(value[key], childPath(path, key), errors, stack)
    }
  } else {
    errors.push(err('INVALID_SCHEMA', path, 'invalid-json-value'))
  }
  stack.pop()
}

function validateStringShape(shape: Shape, value: unknown, path: string, errors: ErrorList): void {
  if (typeof value !== 'string') {
    errors.push(err('INVALID_SCHEMA', path, 'expected-string'))
    return
  }
  if (shape.nonEmpty === true && value.length === 0) {
    errors.push(err('INVALID_SCHEMA', path, 'empty-string'))
    return
  }
  if (Array.isArray(shape.enum) && !shape.enum.includes(value)) {
    errors.push(err('INVALID_SCHEMA', path, 'not-enum'))
    return
  }
  if (typeof shape.enumRef === 'string') {
    const values = ENUMS[shape.enumRef]
    if (!Array.isArray(values) || !values.includes(value)) {
      errors.push(err('INVALID_SCHEMA', path, 'not-enum'))
      return
    }
  }
  let pattern: unknown = shape.pattern
  if (typeof pattern !== 'string' && typeof shape.patternRef === 'string') {
    pattern = PATTERNS[shape.patternRef]
  }
  if (typeof pattern === 'string' && !patternFor(pattern).test(value)) {
    errors.push(err('INVALID_SCHEMA', path, 'pattern-mismatch'))
  }
}

function validateSafeIntShape(shape: Shape, value: unknown, path: string, errors: ErrorList): void {
  if (typeof value !== 'number' || !Number.isInteger(value) || !Number.isSafeInteger(value)) {
    errors.push(err('INVALID_SCHEMA', path, 'not-safe-integer'))
    return
  }
  if (typeof shape.min === 'number' && value < shape.min) {
    errors.push(err('INVALID_SCHEMA', path, 'below-min'))
    return
  }
  if (typeof shape.max === 'number' && value > shape.max) {
    errors.push(err('INVALID_SCHEMA', path, 'above-max'))
    return
  }
  if (Array.isArray(shape.enum) && !shape.enum.includes(value)) {
    errors.push(err('INVALID_SCHEMA', path, 'not-enum'))
  }
}

function constMatches(expected: unknown, actual: unknown): boolean {
  if (typeof expected === 'number') return typeof actual === 'number' && actual === expected
  if (typeof expected === 'boolean') return typeof actual === 'boolean' && actual === expected
  return typeof actual === typeof expected && actual === expected
}

function runCheck(check: string, value: Record<string, any>, path: string): VerdictError | null {
  switch (check) {
    case 'span-order':
      if (value.end <= value.start) return err('INVALID_SCHEMA', `${path}.end`, 'span-order')
      return null
    case 'link-endpoints-differ':
      if (value.from === value.to) return err('INVALID_SCHEMA', `${path}.to`, 'self-link')
      return null
    case 'task-depends-on-self': {
      if (!Array.isArray(value.dependsOn)) return null
      const index = value.dependsOn.indexOf(value.id)
      return index >= 0 ? err('INVALID_SCHEMA', `${path}.dependsOn[${index}]`, 'self-dependency') : null
    }
    case 'patch-non-empty':
      return isPlainObject(value) && Object.keys(value).length === 0
        ? err('INVALID_SCHEMA', path, 'empty-patch')
        : null
    case 'audio-visual-duration': {
      const math = timebaseMath(value.fps.numerator, value.fps.denominator, value.sampleRate)
      if (!math.ok) return err('INVALID_SCHEMA', `${path}.durationTicks`, math.detail)
      if (value.durationTicks % math.ticksPerFrame !== 0) {
        return err('INVALID_SCHEMA', `${path}.durationTicks`, 'frame-alignment')
      }
      return null
    }
    case 'plan-graph':
      return planGraphError(value, path)
    case 'project-projection-mode':
      if (value.spec?.mode !== value.mode) return err('INVALID_SCHEMA', `${path}.spec.mode`, 'mode-mismatch')
      return null
    case 'error-status': {
      const expected = ERRORS[value.code]
      if (expected !== value.status) return err('INVALID_SCHEMA', `${path}.status`, 'status-mismatch')
      return null
    }
    case 'sse-frame-id':
      if (String(value.data?.seq) !== value.id) return err('INVALID_SCHEMA', `${path}.id`, 'seq-mismatch')
      return null
    case 'create-project-spec-mode':
      if (value.spec?.mode !== value.mode) return err('INVALID_SCHEMA', `${path}.spec.mode`, 'mode-mismatch')
      return null
    case 'submit-command-project':
      if (value.command?.projectId !== value.projectId) {
        return err('INVALID_SCHEMA', `${path}.command.projectId`, 'project-mismatch')
      }
      return null
    default:
      return err('INVALID_SCHEMA', path, `unknown-check:${check}`)
  }
}

function planGraphError(value: Record<string, any>, path: string): VerdictError | null {
  const tasks = value.tasks as Array<Record<string, any>>
  const clips = value.clips as Array<Record<string, any>>
  const links = value.links as Array<Record<string, any>>
  const taskIds = new Set<string>()
  for (let index = 0; index < tasks.length; index += 1) {
    const id = String(tasks[index]?.id)
    if (taskIds.has(id)) return err('INVALID_PLAN', `${path}.tasks[${index}].id`, 'duplicate-id')
    taskIds.add(id)
  }
  const clipIds = new Set<string>()
  for (let index = 0; index < clips.length; index += 1) {
    const id = String(clips[index]?.id)
    if (clipIds.has(id)) return err('INVALID_PLAN', `${path}.clips[${index}].id`, 'duplicate-id')
    clipIds.add(id)
  }
  for (let index = 0; index < clips.length; index += 1) {
    if (taskIds.has(String(clips[index]?.id))) {
      return err('INVALID_PLAN', `${path}.clips[${index}].id`, 'duplicate-id')
    }
  }
  for (let index = 0; index < tasks.length; index += 1) {
    const dependencies = tasks[index]?.dependsOn as string[]
    for (let depIndex = 0; depIndex < dependencies.length; depIndex += 1) {
      if (!taskIds.has(dependencies[depIndex] ?? '')) {
        return err('INVALID_PLAN', `${path}.tasks[${index}].dependsOn[${depIndex}]`, 'dangling-reference')
      }
    }
  }
  for (let index = 0; index < tasks.length; index += 1) {
    const targets = tasks[index]?.targets as string[]
    for (let targetIndex = 0; targetIndex < targets.length; targetIndex += 1) {
      if (!clipIds.has(targets[targetIndex] ?? '')) {
        return err('INVALID_PLAN', `${path}.tasks[${index}].targets[${targetIndex}]`, 'dangling-reference')
      }
    }
  }
  const indegree = new Map<string, number>()
  const outgoing = new Map<string, string[]>()
  for (const task of tasks) {
    indegree.set(String(task.id), 0)
    outgoing.set(String(task.id), [])
  }
  for (const task of tasks) {
    const id = String(task.id)
    for (const dependency of task.dependsOn as string[]) {
      indegree.set(id, (indegree.get(id) ?? 0) + 1)
      const list = outgoing.get(dependency)
      if (list) list.push(id)
    }
  }
  const queue: string[] = []
  for (const task of tasks) {
    const id = String(task.id)
    if ((indegree.get(id) ?? 0) === 0) queue.push(id)
  }
  let visited = 0
  while (queue.length > 0) {
    const id = queue.shift() as string
    visited += 1
    for (const next of outgoing.get(id) ?? []) {
      const count = (indegree.get(next) ?? 0) - 1
      indegree.set(next, count)
      if (count === 0) queue.push(next)
    }
  }
  if (visited !== tasks.length) return err('INVALID_PLAN', `${path}.tasks`, 'dependency-cycle')

  const nodes = new Set<string>()
  for (const task of tasks) nodes.add(String(task.id))
  for (const clip of clips) {
    nodes.add(String(clip.id))
    nodes.add(String(clip.trackId))
    if (clip.accepted && typeof clip.accepted.resourceId === 'string') nodes.add(clip.accepted.resourceId)
    for (const reference of clip.references as Array<Record<string, any>>) {
      nodes.add(String(reference.resourceId))
    }
  }
  for (let index = 0; index < links.length; index += 1) {
    const link = links[index]
    if (!nodes.has(String(link?.from))) {
      return err('INVALID_PLAN', `${path}.links[${index}].from`, 'dangling-reference')
    }
    if (!nodes.has(String(link?.to))) {
      return err('INVALID_PLAN', `${path}.links[${index}].to`, 'dangling-reference')
    }
  }
  const seenLinks = new Set<string>()
  for (let index = 0; index < links.length; index += 1) {
    const link = links[index]
    const key = `${String(link?.from)}\u0000${String(link?.to)}\u0000${String(link?.kind)}`
    if (seenLinks.has(key)) return err('INVALID_PLAN', `${path}.links[${index}]`, 'duplicate-link')
    seenLinks.add(key)
  }
  return null
}

function runChecks(checks: unknown, value: unknown, path: string, errors: ErrorList): void {
  if (!Array.isArray(checks) || !isPlainObject(value)) return
  for (const check of checks) {
    if (typeof check !== 'string') continue
    const problem = runCheck(check, value, path)
    if (problem) {
      errors.push(problem)
      return
    }
  }
}

function validateShape(shape: Shape, value: unknown, path: string, errors: ErrorList): void {
  if (typeof shape.ref === 'string') {
    const target = CONTRACT.types[shape.ref]
    if (!target) {
      errors.push(err('INVALID_SCHEMA', path, 'unknown-type'))
      return
    }
    validateShape(target, value, path, errors)
    return
  }
  switch (shape.kind) {
    case 'string':
      validateStringShape(shape, value, path, errors)
      return
    case 'safeInt':
      validateSafeIntShape(shape, value, path, errors)
      return
    case 'boolean':
      if (typeof value !== 'boolean') errors.push(err('INVALID_SCHEMA', path, 'expected-boolean'))
      return
    case 'const':
      if (!constMatches(shape.value, value)) {
        errors.push(err('INVALID_SCHEMA', path, 'const-mismatch'))
      }
      return
    case 'anyObject':
      if (!isPlainObject(value)) {
        errors.push(err('INVALID_SCHEMA', path, 'expected-object'))
        return
      }
      validateJsonValue(value, path, errors, [])
      return
    case 'array': {
      if (!Array.isArray(value)) {
        errors.push(err('INVALID_SCHEMA', path, 'expected-array'))
        return
      }
      if (typeof shape.minItems === 'number' && value.length < shape.minItems) {
        errors.push(err('INVALID_SCHEMA', path, 'too-few-items'))
      }
      const seen = new Set<string>()
      for (let index = 0; index < value.length; index += 1) {
        const before = errors.length
        validateShape(shape.items, value[index], `${path}[${index}]`, errors)
        if (shape.uniqueItems === true && errors.length === before) {
          const key = canonicalJson(value[index])
          if (seen.has(key)) errors.push(err('INVALID_SCHEMA', `${path}[${index}]`, 'duplicate-item'))
          else seen.add(key)
        }
      }
      return
    }
    case 'object': {
      if (!isPlainObject(value)) {
        errors.push(err('INVALID_SCHEMA', path, 'expected-object'))
        return
      }
      const before = errors.length
      const fields = (shape.fields ?? {}) as Record<string, Shape>
      for (const [field, fieldShape] of Object.entries(fields)) {
        if (!hasOwn(value, field)) {
          if (fieldShape.optional !== true) {
            errors.push(err('INVALID_SCHEMA', childPath(path, field), 'missing-field'))
          }
        } else {
          validateShape(fieldShape, value[field], childPath(path, field), errors)
        }
      }
      for (const key of Object.keys(value).sort(compareUtf16)) {
        if (!hasOwn(fields, key)) {
          errors.push(err('INVALID_SCHEMA', childPath(path, key), 'unknown-field'))
        }
      }
      if (errors.length === before) runChecks(shape.checks, value, path, errors)
      return
    }
    case 'union': {
      if (!isPlainObject(value)) {
        errors.push(err('INVALID_SCHEMA', path, 'expected-object'))
        return
      }
      const discriminator = String(shape.discriminator)
      const discPath = childPath(path, discriminator)
      if (!hasOwn(value, discriminator)) {
        errors.push(err('INVALID_SCHEMA', discPath, 'missing-field'))
        return
      }
      const discValue = value[discriminator]
      if (typeof discValue !== 'string') {
        errors.push(err('INVALID_SCHEMA', discPath, 'expected-string'))
        return
      }
      const variants = (shape.variants ?? {}) as Record<string, Shape>
      if (!hasOwn(variants, discValue)) {
        errors.push(err('INVALID_SCHEMA', discPath, 'unknown-variant'))
        return
      }
      validateShape(variants[discValue] as Shape, value, path, errors)
      return
    }
    default:
      errors.push(err('INVALID_SCHEMA', path, 'unknown-shape'))
  }
}

class StrictJsonFault extends Error {
  readonly failure: VerdictError

  constructor(failure: VerdictError) {
    super(failure.detail)
    this.failure = failure
  }
}

class StrictJsonReader {
  private index = 0
  private readonly text: string

  constructor(text: string) {
    this.text = text
  }

  parse(): unknown {
    this.skipWhitespace()
    const value = this.readValue('$', 0)
    this.skipWhitespace()
    if (this.index !== this.text.length) throw new Error('STRICT_JSON_SYNTAX')
    return value
  }

  private peek(): string {
    return this.text.charAt(this.index)
  }

  private skipWhitespace(): void {
    while (this.index < this.text.length) {
      const ch = this.peek()
      if (ch === ' ' || ch === '\t' || ch === '\n' || ch === '\r') this.index += 1
      else break
    }
  }

  private enterContainer(depth: number): void {
    if (depth + 1 > MAX_DEPTH) {
      throw new StrictJsonFault(err('INVALID_SCHEMA', '$', 'max-depth-exceeded'))
    }
  }

  private readValue(path: string, depth: number): unknown {
    this.skipWhitespace()
    const ch = this.peek()
    if (ch === '{') {
      this.enterContainer(depth)
      return this.readObject(path, depth + 1)
    }
    if (ch === '[') {
      this.enterContainer(depth)
      return this.readArray(path, depth + 1)
    }
    if (ch === '"') return this.readString()
    if (ch === 't') return this.readLiteral('true', true)
    if (ch === 'f') return this.readLiteral('false', false)
    if (ch === 'n') return this.readLiteral('null', null)
    if (ch === '-' || (ch >= '0' && ch <= '9')) return this.readNumber(path)
    throw new Error('STRICT_JSON_SYNTAX')
  }

  private readLiteral(token: string, value: unknown): unknown {
    if (!this.text.startsWith(token, this.index)) throw new Error('STRICT_JSON_SYNTAX')
    this.index += token.length
    return value
  }

  private readString(): string {
    const start = this.index
    this.index += 1
    let closed = false
    while (this.index < this.text.length) {
      const ch = this.peek()
      if (ch === '"') {
        this.index += 1
        closed = true
        break
      }
      if (ch === '\\') {
        this.index += 2
        continue
      }
      this.index += 1
    }
    if (!closed) throw new Error('STRICT_JSON_SYNTAX')
    try {
      const decoded = JSON.parse(this.text.slice(start, this.index)) as unknown
      if (typeof decoded !== 'string') throw new Error('STRICT_JSON_SYNTAX')
      return decoded
    } catch {
      throw new Error('STRICT_JSON_SYNTAX')
    }
  }

  private readDigits(): void {
    while (this.index < this.text.length) {
      const ch = this.peek()
      if (ch >= '0' && ch <= '9') this.index += 1
      else break
    }
  }

  private readNumber(path: string): number | ParsedJsonFloat {
    const start = this.index
    if (this.peek() === '-') this.index += 1
    const firstDigit = this.peek()
    if (firstDigit < '0' || firstDigit > '9') throw new Error('STRICT_JSON_SYNTAX')
    if (firstDigit === '0') {
      this.index += 1
      const next = this.peek()
      if (next >= '0' && next <= '9') throw new Error('STRICT_JSON_SYNTAX')
    } else {
      this.readDigits()
    }
    let fractional = false
    if (this.peek() === '.') {
      fractional = true
      this.index += 1
      const digit = this.peek()
      if (digit < '0' || digit > '9') throw new Error('STRICT_JSON_SYNTAX')
      this.readDigits()
    }
    const exponentChar = this.peek()
    if (exponentChar === 'e' || exponentChar === 'E') {
      fractional = true
      this.index += 1
      const sign = this.peek()
      if (sign === '+' || sign === '-') this.index += 1
      const digit = this.peek()
      if (digit < '0' || digit > '9') throw new Error('STRICT_JSON_SYNTAX')
      this.readDigits()
    }
    const token = this.text.slice(start, this.index)
    if (fractional) {
      const numeric = Number(token)
      const mantissa = token.split(/[eE]/u)[0] ?? ''
      const significant = /[1-9]/u.test(mantissa)
      if (
        !Number.isFinite(numeric) ||
        Math.abs(numeric) > MAX_ABS_NUMBER ||
        (numeric === 0 && significant)
      ) {
        throw new StrictJsonFault(err('INVALID_SCHEMA', path, 'not-safe-integer'))
      }
      return new ParsedJsonFloat(numeric === 0 ? 0 : numeric, token)
    }
    const digits = token.startsWith('-') ? token.slice(1) : token
    if (digits.length > 16) {
      throw new StrictJsonFault(err('INVALID_SCHEMA', path, 'not-safe-integer'))
    }
    const numeric = Number(token)
    if (
      !Number.isInteger(numeric) ||
      !Number.isSafeInteger(numeric) ||
      Math.abs(numeric) > MAX_ABS_NUMBER
    ) {
      throw new StrictJsonFault(err('INVALID_SCHEMA', path, 'not-safe-integer'))
    }
    return numeric === 0 ? 0 : numeric
  }

  private readArray(path: string, depth: number): unknown[] {
    this.index += 1
    const result: unknown[] = []
    this.skipWhitespace()
    if (this.peek() === ']') {
      this.index += 1
      return result
    }
    for (;;) {
      result.push(this.readValue(`${path}[${result.length}]`, depth))
      this.skipWhitespace()
      const ch = this.peek()
      if (ch === ',') {
        this.index += 1
        continue
      }
      if (ch === ']') {
        this.index += 1
        return result
      }
      throw new Error('STRICT_JSON_SYNTAX')
    }
  }

  private readObject(path: string, depth: number): Record<string, unknown> {
    this.index += 1
    const result: Record<string, unknown> = {}
    this.skipWhitespace()
    if (this.peek() === '}') {
      this.index += 1
      return result
    }
    for (;;) {
      this.skipWhitespace()
      if (this.peek() !== '"') throw new Error('STRICT_JSON_SYNTAX')
      const key = this.readString()
      this.skipWhitespace()
      if (this.peek() !== ':') throw new Error('STRICT_JSON_SYNTAX')
      this.index += 1
      const value = this.readValue(childPath(path, key), depth)
      Object.defineProperty(result, key, {
        value,
        enumerable: true,
        writable: true,
        configurable: true,
      })
      this.skipWhitespace()
      const ch = this.peek()
      if (ch === ',') {
        this.index += 1
        continue
      }
      if (ch === '}') {
        this.index += 1
        return result
      }
      throw new Error('STRICT_JSON_SYNTAX')
    }
  }
}

export function parseContractJson(text: unknown): ValueVerdict<unknown> {
  if (typeof text !== 'string') {
    return { ok: false, errors: [err('INVALID_SCHEMA', '$', 'expected-string')] }
  }
  if (utf8ByteLength(text) > MAX_BYTES) {
    return { ok: false, errors: [err('INVALID_SCHEMA', '$', 'max-bytes-exceeded')] }
  }
  try {
    const value = new StrictJsonReader(text).parse()
    return { ok: true, value }
  } catch (error) {
    if (error instanceof StrictJsonFault) {
      return { ok: false, errors: [error.failure] }
    }
    return { ok: false, errors: [err('INVALID_SCHEMA', '$', 'invalid-json')] }
  }
}

function runRootValue(typeName: string, value: unknown): Verdict {
  const limitError = checkValueLimits(value)
  if (limitError) return { ok: false, errors: [limitError] }
  const errors: ErrorList = []
  validateShape({ ref: typeName }, value, '$', errors)
  return errors.length === 0 ? { ok: true } : { ok: false, errors }
}

function runRoot(typeName: string, value: unknown): Verdict {
  if (typeof value !== 'string') return runRootValue(typeName, value)
  const parsed = parseContractJson(value)
  if (!parsed.ok) return { ok: false, errors: parsed.errors }
  return runRootValue(typeName, parsed.value)
}

export function validateRawJson(typeName: unknown, text: unknown): Verdict {
  if (typeof typeName !== 'string' || !hasOwn(CONTRACT.types as Record<string, unknown>, typeName)) {
    return { ok: false, errors: [err('INVALID_SCHEMA', '$', 'unknown-type')] }
  }
  const parsed = parseContractJson(text)
  if (!parsed.ok) return { ok: false, errors: parsed.errors }
  return runRootValue(typeName, parsed.value)
}

export function validateSpan(value: unknown): Verdict {
  return runRoot('Span', value)
}

export function validateRef(value: unknown): Verdict {
  return runRoot('Ref', value)
}

export function validateClip(value: unknown): Verdict {
  return runRoot('Clip', value)
}

export function validateLink(value: unknown): Verdict {
  return runRoot('Link', value)
}

export function validateTask(value: unknown): Verdict {
  return runRoot('Task', value)
}

export function validatePlan(value: unknown): Verdict {
  return runRoot('Plan', value)
}

export function validateProjectSpec(value: unknown): Verdict {
  return runRoot('ProjectSpec', value)
}

export function validateProjectProjection(value: unknown): Verdict {
  return runRoot('ProjectProjection', value)
}

export function validateCommandResult(value: unknown): Verdict {
  return runRoot('CommandResult', value)
}

export function validateCommand(value: unknown): Verdict {
  return runRoot('Command', value)
}

export function validateEvent(value: unknown): Verdict {
  return runRoot('ProjectEvent', value)
}

export function validateProposal(value: unknown): Verdict {
  return runRoot('Proposal', value)
}

export function validateIpcRequest(value: unknown): Verdict {
  return runRoot('IpcRequest', value)
}

export function validateIpcResponse(value: unknown): Verdict {
  return runRoot('IpcResponse', value)
}

export function validateSseFrame(value: unknown): Verdict {
  return runRoot('SseFrame', value)
}

function scopeArray(ctx: Record<string, any>): string[] {
  return (ctx.authorizedScope as string[]) ?? []
}

function requiredScopesFor(command: Record<string, any>): string[] {
  const info = COMMANDS[command.type]
  const templates = (info.requiredScopes as string[]) ?? []
  const tokens: string[] = []
  for (const template of templates) {
    if (template.includes('[*]}')) {
      const start = template.indexOf('{payload.') + '{payload.'.length
      const end = template.indexOf('[*]}')
      const field = template.slice(start, end)
      const prefix = template.slice(0, template.indexOf('{'))
      const ids = (command.payload?.[field] as unknown[]) ?? []
      for (const id of ids) tokens.push(`${prefix}${String(id)}`)
    } else {
      let token = template.replace('{projectId}', String(command.projectId))
      const match = /\{payload\.([A-Za-z0-9_]+)\}/u.exec(token)
      if (match && match[1]) token = token.replace(match[0], String(command.payload?.[match[1]]))
      tokens.push(token)
    }
  }
  return tokens
}

export function validateCommandSubmission(command: unknown, context: unknown): Verdict {
  const errors: ErrorList = []
  if (typeof context === 'string') {
    const parsed = parseContractJson(context)
    if (!parsed.ok) return { ok: false, errors: parsed.errors }
    context = parsed.value
  }
  const contextLimit = checkValueLimits(context)
  if (contextLimit) return { ok: false, errors: [contextLimit] }
  validateShape({ ref: 'CommandContext' }, context, '$.context', errors)
  if (errors.length > 0) return { ok: false, errors }
  if (typeof command === 'string') {
    const parsed = parseContractJson(command)
    if (!parsed.ok) return { ok: false, errors: parsed.errors }
    command = parsed.value
  }
  const commandLimit = checkValueLimits(command)
  if (commandLimit) return { ok: false, errors: [commandLimit] }
  validateShape({ ref: 'Command' }, command, '$', errors)
  if (errors.length > 0) return { ok: false, errors }
  const cmd = command as Record<string, any>
  const ctx = context as Record<string, any>
  if (cmd.projectId !== ctx.projectId) {
    return { ok: false, errors: [err('DENIED', '$.projectId', 'project-mismatch')] }
  }
  const scope = cmd.scope as string[]
  const required = requiredScopesFor(cmd)
  for (let index = 0; index < scope.length; index += 1) {
    const token = scope[index] ?? ''
    if (token.startsWith('project:') && token !== `project:${String(cmd.projectId)}`) {
      return { ok: false, errors: [err('DENIED', `$.scope[${index}]`, 'project-scope-mismatch')] }
    }
  }
  for (const token of required) {
    if (!scope.includes(token)) {
      return { ok: false, errors: [err('DENIED', '$.scope', 'missing-required-scope')] }
    }
  }
  const authorized = scopeArray(ctx)
  for (let index = 0; index < scope.length; index += 1) {
    if (!authorized.includes(scope[index] ?? '')) {
      return { ok: false, errors: [err('DENIED', `$.scope[${index}]`, 'scope-not-granted')] }
    }
  }
  if (cmd.expectedRev !== ctx.currentRev) {
    return { ok: false, errors: [err('STALE_REV', '$.expectedRev', 'stale-rev')] }
  }
  const locked = (ctx.lockedScopes as string[] | undefined) ?? []
  for (let index = 0; index < scope.length; index += 1) {
    if (locked.includes(scope[index] ?? '')) {
      return { ok: false, errors: [err('LOCKED', `$.scope[${index}]`, 'locked-scope')] }
    }
  }
  const requiresDigest =
    PLAN_BOUND_COMMANDS.includes(String(cmd.type)) || COMMANDS[cmd.type]?.requiresPlanDigest === true
  const hasDigest = hasOwn(cmd, 'planDigest')
  if (hasDigest) {
    const current = typeof ctx.currentPlanDigest === 'string' ? ctx.currentPlanDigest : null
    if (current === null || current !== cmd.planDigest) {
      return { ok: false, errors: [err('INVALID_PLAN', '$.planDigest', 'plan-digest-mismatch')] }
    }
  } else if (requiresDigest) {
    return { ok: false, errors: [err('INVALID_SCHEMA', '$.planDigest', 'missing-field')] }
  }
  return { ok: true }
}

export function validateChatRequest(request: unknown, context: unknown): Verdict {
  const errors: ErrorList = []
  if (typeof request === 'string') {
    const parsed = parseContractJson(request)
    if (!parsed.ok) return { ok: false, errors: parsed.errors }
    request = parsed.value
  }
  const requestLimit = checkValueLimits(request)
  if (requestLimit) return { ok: false, errors: [requestLimit] }
  validateShape({ ref: 'IpcRequest' }, request, '$', errors)
  if (errors.length > 0) return { ok: false, errors }
  const req = request as Record<string, any>
  if (req.op !== 'Chat') {
    return { ok: false, errors: [err('INVALID_SCHEMA', '$.op', 'expected-chat-op')] }
  }
  if (typeof context === 'string') {
    const parsed = parseContractJson(context)
    if (!parsed.ok) return { ok: false, errors: parsed.errors }
    context = parsed.value
  }
  const contextLimit = checkValueLimits(context)
  if (contextLimit) return { ok: false, errors: [contextLimit] }
  validateShape({ ref: 'ScopeContext' }, context, '$.context', errors)
  if (errors.length > 0) return { ok: false, errors }
  const ctx = context as Record<string, any>
  if (req.projectId !== ctx.projectId) {
    return { ok: false, errors: [err('DENIED', '$.projectId', 'project-mismatch')] }
  }
  const scope = req.scope as string[]
  const required = [`project:${String(req.projectId)}`]
  for (let index = 0; index < scope.length; index += 1) {
    const token = scope[index] ?? ''
    if (token.startsWith('project:') && token !== `project:${String(req.projectId)}`) {
      return { ok: false, errors: [err('DENIED', `$.scope[${index}]`, 'project-scope-mismatch')] }
    }
  }
  for (const token of required) {
    if (!scope.includes(token)) {
      return { ok: false, errors: [err('DENIED', '$.scope', 'missing-required-scope')] }
    }
  }
  const authorized = scopeArray(ctx)
  for (let index = 0; index < scope.length; index += 1) {
    if (!authorized.includes(scope[index] ?? '')) {
      return { ok: false, errors: [err('DENIED', `$.scope[${index}]`, 'scope-not-granted')] }
    }
  }
  return { ok: true }
}

export function validateEventForCommand(command: unknown, event: unknown): Verdict {
  const errors: ErrorList = []
  if (typeof command === 'string') {
    const parsed = parseContractJson(command)
    if (!parsed.ok) return { ok: false, errors: parsed.errors }
    command = parsed.value
  }
  const commandLimit = checkValueLimits(command)
  if (commandLimit) return { ok: false, errors: [commandLimit] }
  validateShape({ ref: 'Command' }, command, '$', errors)
  if (errors.length > 0) return { ok: false, errors }
  if (typeof event === 'string') {
    const parsed = parseContractJson(event)
    if (!parsed.ok) return { ok: false, errors: parsed.errors }
    event = parsed.value
  }
  const eventLimit = checkValueLimits(event)
  if (eventLimit) return { ok: false, errors: [eventLimit] }
  if (!isPlainObject(event)) {
    validateShape({ ref: 'ProjectEvent' }, event, '$', errors)
    return errors.length === 0 ? { ok: true } : { ok: false, errors }
  }
  const cmd = command as Record<string, any>
  const ev = event as Record<string, any>
  const expectedType = COMMAND_EVENTS[String(cmd.type)] ?? ''
  if (ev.projectId !== cmd.projectId) {
    return { ok: false, errors: [err('EVENT_CONTRACT_MISMATCH', '$.projectId', 'project-id-mismatch')] }
  }
  if (ev.commandId !== cmd.id) {
    return { ok: false, errors: [err('EVENT_CONTRACT_MISMATCH', '$.commandId', 'command-id-mismatch')] }
  }
  if (ev.type !== expectedType) {
    return { ok: false, errors: [err('EVENT_CONTRACT_MISMATCH', '$.type', 'event-type-mismatch')] }
  }
  const expectedHash = computeInputHash(cmd)
  if (ev.inputHash !== expectedHash) {
    return { ok: false, errors: [err('EVENT_CONTRACT_MISMATCH', '$.inputHash', 'input-hash-mismatch')] }
  }
  const commandHasDigest = hasOwn(cmd, 'planDigest')
  const eventHasDigest = hasOwn(ev, 'planDigest')
  if (commandHasDigest) {
    if (!eventHasDigest || ev.planDigest !== cmd.planDigest) {
      return { ok: false, errors: [err('EVENT_CONTRACT_MISMATCH', '$.planDigest', 'plan-digest-mismatch')] }
    }
  } else if (eventHasDigest) {
    return { ok: false, errors: [err('EVENT_CONTRACT_MISMATCH', '$.planDigest', 'plan-digest-mismatch')] }
  }
  let bodiesMatch = false
  try {
    bodiesMatch = canonicalJson(ev.body) === canonicalJson(cmd.payload)
  } catch {
    bodiesMatch = false
  }
  if (!bodiesMatch) {
    return { ok: false, errors: [err('EVENT_CONTRACT_MISMATCH', '$.body', 'body-mismatch')] }
  }
  validateShape({ ref: 'ProjectEvent' }, event, '$', errors)
  return errors.length === 0 ? { ok: true } : { ok: false, errors }
}

export function canonicalJson(value: unknown): string {
  const limitError = checkValueLimits(value)
  if (limitError) throw new Error(canonicalLimitMessage(limitError.detail))
  return serializeCanonical(value)
}

function sha256Hex(text: string): string {
  return createHash('sha256').update(text, 'utf8').digest('hex')
}

export function computeInputHash(command: unknown): string {
  if (!isPlainObject(command)) throw new Error('INPUT_HASH_REQUIRES_OBJECT')
  const input: Record<string, unknown> = {}
  for (const [key, value] of Object.entries(command)) {
    if (key !== 'id') input[key] = value
  }
  return sha256Hex(canonicalJson(input))
}

export function computePlanDigest(plan: unknown): string {
  return sha256Hex(canonicalJson(plan))
}

export function decideIdempotency(
  existingInputHash: string | null,
  command: unknown,
): IdempotencyDecision {
  const inputHash = computeInputHash(command)
  if (existingInputHash === null) return { decision: 'NEW', inputHash }
  if (existingInputHash === inputHash) return { decision: 'REPLAY', inputHash }
  return { decision: 'CONFLICT', code: 'IDEMPOTENCY_CONFLICT', inputHash }
}

export function computeTimebase(fps: unknown, sampleRate: unknown): ValueVerdict<TimebaseInfo> {
  const errors: ErrorList = []
  validateShape({ ref: 'Rational' }, fps, '$.fps', errors)
  validateShape({ kind: 'safeInt', min: 1 }, sampleRate, '$.sampleRate', errors)
  if (errors.length > 0) return { ok: false, errors }
  const rational = fps as { numerator: number; denominator: number }
  const math = timebaseMath(rational.numerator, rational.denominator, sampleRate as number)
  if (!math.ok) return { ok: false, errors: [err('INVALID_SCHEMA', '$', math.detail)] }
  return { ok: true, value: { timebase: math.timebase, ticksPerFrame: math.ticksPerFrame } }
}

export function frameRangeToSpan(
  startFrame: unknown,
  endFrame: unknown,
  fps: unknown,
  sampleRate: unknown,
): ValueVerdict<Span> {
  const errors: ErrorList = []
  validateShape({ kind: 'safeInt', min: 0 }, startFrame, '$.startFrame', errors)
  validateShape({ kind: 'safeInt', min: 0 }, endFrame, '$.endFrame', errors)
  validateShape({ ref: 'Rational' }, fps, '$.fps', errors)
  validateShape({ kind: 'safeInt', min: 1 }, sampleRate, '$.sampleRate', errors)
  if (errors.length > 0) return { ok: false, errors }
  const start = startFrame as number
  const end = endFrame as number
  if (end <= start) return { ok: false, errors: [err('INVALID_SCHEMA', '$.endFrame', 'span-order')] }
  const rational = fps as { numerator: number; denominator: number }
  const math = timebaseMath(rational.numerator, rational.denominator, sampleRate as number)
  if (!math.ok) return { ok: false, errors: [err('INVALID_SCHEMA', '$', math.detail)] }
  if (start > Math.floor(MAX_SAFE_INTEGER / math.ticksPerFrame)) {
    return { ok: false, errors: [err('INVALID_SCHEMA', '$.startFrame', 'tick-overflow')] }
  }
  if (end > Math.floor(MAX_SAFE_INTEGER / math.ticksPerFrame)) {
    return { ok: false, errors: [err('INVALID_SCHEMA', '$.endFrame', 'tick-overflow')] }
  }
  return {
    ok: true,
    value: { start: start * math.ticksPerFrame, end: end * math.ticksPerFrame },
  }
}
