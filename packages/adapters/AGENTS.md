# Adapters instructions

Scope: `packages/adapters/**`.

Adapters own technical provider/storage/queue seams, not music policy.

For v1.5:
- generic LLM orchestration belongs to AI Runtime;
- do not add new weak/strong routing, critic, judge or fallback policy here;
- audio tools/providers expose capabilities and provenance;
- no provider capability/cost claim without evidence;
- legacy Temporal bridge must not be expanded for v1.5.
