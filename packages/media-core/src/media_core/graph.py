"""Lineage graph.

The DAG is not a field on the version -- it emerges from
Version -> Operation -> Version. There is deliberately no parent_version_id:
a mix has several parents (accompaniment, lead vocal, backing vocal) and a
single-parent field cannot express that.
"""

from __future__ import annotations

from collections import defaultdict

from .operations import TransformOperation


class CycleDetected(ValueError):
    pass


class LineageGraph:
    def __init__(self, operations: list[TransformOperation]) -> None:
        self._by_output: dict[str, TransformOperation] = {}
        for op in operations:
            if op.output_version_id in self._by_output:
                raise ValueError(
                    f"version {op.output_version_id} produced by two operations; "
                    "versions are immutable and single-sourced"
                )
            self._by_output[op.output_version_id] = op
        self._children: dict[str, list[str]] = defaultdict(list)
        for op in operations:
            for vid in op.input_version_ids:
                self._children[vid].append(op.output_version_id)
        self._assert_acyclic()

    def parents(self, version_id: str) -> tuple[str, ...]:
        op = self._by_output.get(version_id)
        return op.input_version_ids if op else ()

    def children(self, version_id: str) -> tuple[str, ...]:
        return tuple(self._children.get(version_id, ()))

    def ancestors(self, version_id: str) -> set[str]:
        out: set[str] = set()
        stack = list(self.parents(version_id))
        while stack:
            v = stack.pop()
            if v in out:
                continue
            out.add(v)
            stack.extend(self.parents(v))
        return out

    def roots(self) -> set[str]:
        """Every known version with no parents.

        Includes the output of a zero-input operation (a generation, say): it is
        produced, but nothing precedes it, so by the DAG definition it is a root.
        The previous `consumed - produced` missed exactly that case."""
        produced = set(self._by_output)
        consumed = {v for op in self._by_output.values() for v in op.input_version_ids}
        imported = consumed - produced
        generated = {v for v in produced if not self.parents(v)}
        return imported | generated

    def _assert_acyclic(self) -> None:
        GREY, BLACK = 1, 2  # unvisited is the defaultdict's 0
        colour: dict[str, int] = defaultdict(int)

        def visit(v: str) -> None:
            if colour[v] == GREY:
                raise CycleDetected(f"cycle through version {v}")
            if colour[v] == BLACK:
                return
            colour[v] = GREY
            for p in self.parents(v):
                visit(p)
            colour[v] = BLACK

        for v in list(self._by_output):
            visit(v)
