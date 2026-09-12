"""The Harness Compiler: authoring state -> immutable snapshot (P0-04).

Consumes frozen contract records (``audio_harness.contracts``) for one root
package version and emits a ``HarnessSnapshot`` through the frozen codec.
Pipeline order mirrors L2 section 11:

1. schema validate -- every input must already be a valid contract record;
   the compiler re-checks record types and version/package pinning;
2. resolve dependencies -- the transitive ``depends_on`` closure of the root
   package must be present in the authoring corpus;
3. reject cycles -- cross-package dependency cycles are refused with the
   offending path; diamond dependencies are fine;
4. resolve references -- every released primitive id and every rule id bound
   by a compiled primitive must exist in the root package's authoring state;
   rules are package-scoped (they never cross package boundaries);
5. validate rules -- ``Rule`` records self-validate their typed AST at the
   contract boundary; the compiler enforces REACHABILITY (only rules bound by
   a released primitive travel in the snapshot) and the runtime executability
   invariant (HARD/CONDITIONAL authority must bind at least one rule);
6. validate tool capability -- required tools must exist in the injected
   catalog and every capability required by a compiled primitive's
   applicability must be provided by the release's required tools;
7. validate provenance -- executable primitives (hard/conditional) must carry
   at least one ``SourceRef``: authoritative facts never bypass provenance;
8. canonical serialize -- the snapshot payload is produced by the frozen
   ``to_payload`` codec, sorted structures only;
9. content hash -- computed by ``HarnessSnapshot`` itself over the canonical
   payload; ``verify_integrity`` detects any later mutation;
10. immutable snapshot -- returned to the caller; persistence is a registry
    concern (P0-03), not the compiler's.

Determinism contract: the same authoring CONTENT always compiles to a
byte-identical snapshot payload and content hash. Authoring-only state
(``notes`` / ``review`` / ``confidence``), authoring list order, unreleased
primitives, unreferenced rules and registry mapping order never influence the
result. ``snapshot_id``, ``compiled_at`` and ``compiler_version`` are explicit
inputs (the registry owns identity); the compiler derives nothing from wall
clock time.
"""

from __future__ import annotations

import heapq
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field

from .contracts.common import IDENTIFIER_RE
from .contracts.errors import ContractValidationError
from .contracts.records import (
    HarnessPackage,
    HarnessPrimitive,
    HarnessSnapshot,
    HarnessVersion,
    ResolvedPrimitive,
    SourceRef,
)
from .contracts.rules_ast import Rule
from .contracts.vocabularies import EXECUTABLE_AUTHORITIES

#: Default ``compiler_version`` stamped into compiled snapshots.
COMPILER_VERSION = "audio-harness/0.1.0"


class CompilerError(ContractValidationError):
    """Base class for compilation failures (also a contract violation)."""


class UnknownPackage(CompilerError):
    """A package needed for compilation is absent from the authoring corpus."""


class DependencyCycle(CompilerError):
    """The cross-package dependency graph contains a cycle."""


class UnknownReference(CompilerError):
    """A released primitive references an id that does not resolve."""


class InvalidCompilation(CompilerError):
    """The authoring state violates a compilability policy."""


class CapabilityViolation(CompilerError):
    """Required tools/capabilities are unknown or unsatisfiable."""


@dataclass(frozen=True)
class PackageAuthoring:
    """Authoring state of ONE package: identity, the released version, the
    primitives and rules authored under it, and the tools the release needs.

    ``primitives`` / ``rules`` may contain more entries than the version
    releases; the compiler compiles exactly ``version.primitive_ids`` and the
    rules those primitives reference. This record is registry-side input and
    is never serialized into a contract payload.
    """

    package: HarnessPackage
    version: HarnessVersion
    primitives: tuple[HarnessPrimitive, ...] = ()
    rules: tuple[Rule, ...] = ()
    required_tools: tuple[str, ...] = ()
    _primitive_index: dict[str, HarnessPrimitive] = field(
        default_factory=dict, repr=False, compare=False
    )
    _rule_index: dict[str, Rule] = field(default_factory=dict, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not isinstance(self.package, HarnessPackage) or not isinstance(
            self.version, HarnessVersion
        ):
            raise CompilerError("package and version must be frozen contract records")
        if self.version.package_id != self.package.package_id:
            raise CompilerError(
                f"version {self.version.version_id} does not belong to package "
                f"{self.package.package_id}"
            )
        primitive_index: dict[str, HarnessPrimitive] = {}
        for primitive in self.primitives:
            if not isinstance(primitive, HarnessPrimitive):
                raise CompilerError("primitives must be HarnessPrimitive records")
            if primitive.primitive_id in primitive_index:
                raise CompilerError(f"duplicate authoring primitive {primitive.primitive_id}")
            primitive_index[primitive.primitive_id] = primitive
        rule_index: dict[str, Rule] = {}
        for rule in self.rules:
            if not isinstance(rule, Rule):
                raise CompilerError("rules must be Rule records")
            if rule.rule_id in rule_index:
                raise CompilerError(f"duplicate authoring rule {rule.rule_id}")
            rule_index[rule.rule_id] = rule
        for tool in self.required_tools:
            if not isinstance(tool, str) or not IDENTIFIER_RE.match(tool):
                raise CompilerError(f"required_tools must be lowercase identifiers, got {tool!r}")
        object.__setattr__(self, "_primitive_index", primitive_index)
        object.__setattr__(self, "_rule_index", rule_index)


def dependency_closure(
    corpus: Mapping[str, PackageAuthoring], root_package_id: str
) -> tuple[str, ...]:
    """Deterministic topological order (Kahn, lexicographic tie-break) of the
    transitive dependency closure of ``root_package_id``.

    Raises :class:`UnknownPackage` for a missing root or dependency and
    :class:`DependencyCycle` with the offending path when the graph is cyclic.
    Dependency VERSION selection/alias pinning is a registry concern (P0-05);
    this only validates package-level availability.
    """
    _validate_corpus(corpus)
    if root_package_id not in corpus:
        raise UnknownPackage(
            f"root package {root_package_id!r} is not present in the authoring corpus"
        )
    closure: set[str] = set()
    pending = [root_package_id]
    while pending:
        package_id = pending.pop()
        if package_id in closure:
            continue
        entry = corpus.get(package_id)
        if entry is None:
            dependent = _one_dependent(corpus, closure, package_id)
            raise UnknownPackage(
                f"package {dependent!r} depends on {package_id!r}, which is not "
                "present in the authoring corpus"
            )
        closure.add(package_id)
        pending.extend(sorted(entry.package.depends_on, reverse=True))

    indegree = {package_id: 0 for package_id in closure}
    dependents: dict[str, list[str]] = {package_id: [] for package_id in closure}
    for package_id in closure:
        for dep in corpus[package_id].package.depends_on:
            indegree[package_id] += 1
            dependents[dep].append(package_id)
    ready = [package_id for package_id in closure if indegree[package_id] == 0]
    heapq.heapify(ready)
    ordered: list[str] = []
    while ready:
        package_id = heapq.heappop(ready)
        ordered.append(package_id)
        for dependent in dependents[package_id]:
            indegree[dependent] -= 1
            if indegree[dependent] == 0:
                heapq.heappush(ready, dependent)
    if len(ordered) != len(closure):
        cycle = _find_cycle(corpus, closure - set(ordered))
        raise DependencyCycle("dependency cycle detected: " + " -> ".join(cycle))
    return tuple(ordered)


def _validate_corpus(corpus: Mapping[str, PackageAuthoring]) -> None:
    for key, entry in corpus.items():
        if not isinstance(entry, PackageAuthoring):
            raise CompilerError(f"corpus entry {key!r} is not a PackageAuthoring record")
        if entry.package.package_id != key:
            raise UnknownPackage(
                f"corpus key {key!r} does not match its package id {entry.package.package_id!r}"
            )


def _one_dependent(corpus: Mapping[str, PackageAuthoring], closure: set[str], missing: str) -> str:
    """Best-effort name of a package that depends on ``missing`` (for errors)."""
    for package_id in sorted(closure):
        if missing in corpus[package_id].package.depends_on:
            return package_id
    return missing


def _find_cycle(corpus: Mapping[str, PackageAuthoring], remaining: set[str]) -> tuple[str, ...]:
    """Walk ``depends_on`` edges inside the unresolved remainder until a node
    repeats; every remaining node has at least one unresolved dependency."""
    start = min(remaining)
    path = [start]
    seen = {start}
    current = start
    while True:
        nxt = min(d for d in corpus[current].package.depends_on if d in remaining)
        if nxt in seen:
            return tuple(path[path.index(nxt) :] + [nxt])
        seen.add(nxt)
        path.append(nxt)
        current = nxt


def compile_snapshot(
    corpus: Mapping[str, PackageAuthoring],
    root_package_id: str,
    *,
    snapshot_id: str,
    compiled_at: str,
    compiler_version: str = COMPILER_VERSION,
    tool_catalog: Mapping[str, Collection[str]] | None = None,
) -> HarnessSnapshot:
    """Compile the root package version into an immutable ``HarnessSnapshot``.

    ``snapshot_id`` / ``compiled_at`` / ``compiler_version`` are registry
    inputs and become part of the snapshot identity. ``tool_catalog`` maps a
    tool id to the capability tokens it provides; it is required as soon as
    the release declares required tools or capability requirements.
    """
    # 1. schema validation: inputs are contract records (PackageAuthoring
    #    post-init), corpus keys match package ids.
    _validate_corpus(corpus)
    # 2./3. dependency resolution and cycle rejection across packages.
    dependency_closure(corpus, root_package_id)
    root = corpus[root_package_id]

    # 4. reference resolution: exactly the released primitives.
    for primitive_id in root.version.primitive_ids:
        if primitive_id not in root._primitive_index:
            raise UnknownReference(
                f"version {root.version.version_id} releases unknown primitive {primitive_id!r}"
            )
    released = [root._primitive_index[pid] for pid in root.version.primitive_ids]

    referenced_rules: set[str] = set()
    for primitive in released:
        # 5. rule validation: reachability + runtime executability invariant.
        for rule_id in primitive.rule_ids:
            if rule_id not in root._rule_index:
                raise UnknownReference(
                    f"primitive {primitive.primitive_id} references unknown rule "
                    f"{rule_id!r} (rules are package-scoped)"
                )
            referenced_rules.add(rule_id)
        if primitive.authority in EXECUTABLE_AUTHORITIES and not primitive.rule_ids:
            raise InvalidCompilation(
                f"primitive {primitive.primitive_id}: {primitive.authority.value} "
                "authority must bind at least one rule to be compilable into a "
                "runtime snapshot"
            )
        # 7. provenance validation: authoritative facts never bypass provenance.
        if primitive.authority in EXECUTABLE_AUTHORITIES and not primitive.provenance_refs:
            raise InvalidCompilation(
                f"primitive {primitive.primitive_id}: executable authority requires "
                "at least one provenance SourceRef"
            )

    # 6. tool capability validation.
    required_tools = tuple(sorted(set(root.required_tools)))
    used_capabilities = {
        capability
        for primitive in released
        if primitive.applicability is not None
        for capability in primitive.applicability.required_capabilities
    }
    _validate_capabilities(required_tools, used_capabilities, tool_catalog)

    resolved = tuple(sorted((_to_resolved(p) for p in released), key=lambda p: p.primitive_id))
    rules = tuple(
        sorted(
            (root._rule_index[rule_id] for rule_id in referenced_rules),
            key=lambda r: r.rule_id,
        )
    )
    refs: set[SourceRef] = set()
    for primitive in released:
        refs.update(primitive.provenance_refs)
    provenance_refs = tuple(sorted(refs, key=lambda r: (r.ref, r.kind.value)))

    # 8.-10. canonical serialization + content hash + immutable snapshot are
    # delegated to the frozen codec and record: to_payload is deterministic,
    # HarnessSnapshot computes the hash over its own canonical payload.
    return HarnessSnapshot(
        snapshot_id=snapshot_id,
        package_id=root.package.package_id,
        version_id=root.version.version_id,
        compiler_version=compiler_version,
        compiled_at=compiled_at,
        primitives=resolved,
        rules=rules,
        required_tools=required_tools,
        provenance_refs=provenance_refs,
    )


def _to_resolved(primitive: HarnessPrimitive) -> ResolvedPrimitive:
    """Project an authoring primitive onto its runtime record: authoring-only
    state (``notes`` / ``review`` / ``confidence``) and lifecycle ``status``
    are resolved away and never travel in the snapshot."""
    return ResolvedPrimitive(
        primitive_id=primitive.primitive_id,
        kind=primitive.kind,
        name=primitive.name,
        authority=primitive.authority,
        risk_level=primitive.risk_level,
        goal=primitive.goal,
        description=primitive.description,
        applicability=primitive.applicability,
        provenance_refs=primitive.provenance_refs,
        rule_ids=primitive.rule_ids,
    )


def _validate_capabilities(
    required_tools: tuple[str, ...],
    used_capabilities: set[str],
    tool_catalog: Mapping[str, Collection[str]] | None,
) -> None:
    if tool_catalog is None:
        if required_tools or used_capabilities:
            raise CapabilityViolation(
                "the release declares required tools or capability requirements; "
                "pass a tool catalog (tool id -> provided capabilities) to validate them"
            )
        return
    for tool in required_tools:
        if tool not in tool_catalog:
            raise CapabilityViolation(f"required tool {tool!r} is not declared in the tool catalog")
    provided: set[str] = set()
    for tool in required_tools:
        provided.update(tool_catalog[tool])
    missing = used_capabilities - provided
    if missing:
        raise CapabilityViolation(
            f"capabilities {sorted(missing)} are required by compiled primitives but "
            f"are not provided by the required tools {list(required_tools)}"
        )
