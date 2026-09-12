from __future__ import annotations

import pytest
from media_core import (
    CycleDetected,
    LineageGraph,
    OperationInput,
    TransformOperation,
)


def _mix(op_id: str, out: str, inputs: dict[str, str]) -> TransformOperation:
    return TransformOperation(
        id=op_id,
        type="music.transform.mix",
        inputs=tuple(OperationInput(v, r) for r, v in inputs.items()),
        output_version_id=out,
    )


def test_multi_parent_merge_is_expressible():
    """The case a single parent_version_id could never represent."""
    op = _mix(
        "op_mix_17",
        "v21",
        {
            "accompaniment": "v12",
            "lead_vocal": "v18",
            "backing_vocal": "v20",
        },
    )
    g = LineageGraph([op])
    assert set(g.parents("v21")) == {"v12", "v18", "v20"}
    assert g.roots() == {"v12", "v18", "v20"}


def test_ancestors_traverse_the_whole_dag():
    ops = [
        _mix("op1", "v3", {"a": "v1", "b": "v2"}),
        _mix("op2", "v5", {"a": "v3", "b": "v4"}),
    ]
    assert LineageGraph(ops).ancestors("v5") == {"v1", "v2", "v3", "v4"}


def test_branching_from_an_earlier_version():
    """User rejects v3 and branches again from v2 -- a tree of one parent each,
    but still a DAG."""
    ops = [
        _mix("op1", "v2", {"src": "v1"}),
        _mix("op2", "v3", {"src": "v2"}),
        _mix("op3", "v4", {"src": "v2"}),
    ]
    g = LineageGraph(ops)
    assert set(g.children("v2")) == {"v3", "v4"}


def test_a_version_cannot_have_two_producers():
    ops = [_mix("op1", "v9", {"a": "v1"}), _mix("op2", "v9", {"a": "v2"})]
    with pytest.raises(ValueError):
        LineageGraph(ops)


def test_cycles_are_rejected():
    ops = [_mix("op1", "v2", {"a": "v1"}), _mix("op2", "v1", {"a": "v2"})]
    with pytest.raises(CycleDetected):
        LineageGraph(ops)


def test_duplicate_input_roles_rejected():
    with pytest.raises(ValueError):
        TransformOperation(
            id="op",
            type="music.transform.mix",
            inputs=(OperationInput("v1", "lead"), OperationInput("v2", "lead")),
            output_version_id="v3",
        )


def test_single_output_invariant():
    """Three candidates from one provider request are three operations sharing
    one execution record -- never one operation with three outputs."""
    import dataclasses

    names = {f.name for f in dataclasses.fields(TransformOperation)}
    assert "output_version_id" in names
    assert "output_version_ids" not in names

    ops = [
        TransformOperation(
            id=f"op{i}",
            type="music.transform.generate",
            inputs=(),
            output_version_id=f"v{i}",
            execution_record_id="exec_shared",
        )
        for i in "abc"
    ]
    assert len({o.execution_record_id for o in ops}) == 1
    assert len({o.output_version_id for o in ops}) == 3
