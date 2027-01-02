"""Planning consistency and falsifiable reference cases only. No dispatch."""

import hashlib
import json
import re
from graphlib import TopologicalSorter
from pathlib import Path

PLAN_DIR = Path(__file__).resolve().parent
PROTOTYPE_SHA256 = "5a1284f28fbd11f46948543759b75a04ce0eed34d0c53658561b8b120e281536"


def expected_task_row(task: dict) -> str:
    dependencies = " ".join(task["deps"]) or "无"
    return (
        f"|{task['id']} {task['title']}<br>{' '.join(task['requirements'])}"
        f"|{dependencies}|{task['output']}<br><code>{' '.join(task['write'])}</code>"
        f"|{task['accept']}|"
    )


def dirty(seed: str, edges: dict[str, list[str]]) -> set[str]:
    affected = {seed}
    for node in TopologicalSorter(edges).static_order():
        if affected.intersection(edges.get(node, [])):
            affected.add(node)
    return affected


def overlap(left: tuple[int, int], right: tuple[int, int]) -> bool:
    return max(left[0], right[0]) < min(left[1], right[1])


def accept(old: str, revision: int, base: int, locked: bool) -> str:
    return old if locked or revision != base else "new"


def main() -> None:
    tasks = json.loads((PLAN_DIR / "dag.json").read_text(encoding="utf-8"))
    ids = {task["id"] for task in tasks}
    assert len(ids) == len(tasks) == 19

    prd = (PLAN_DIR / "PRD-L1.md").read_text(encoding="utf-8")
    requirements = set(re.findall(r"\|(R\d\d)\|", prd))
    assert len(requirements) == 12
    assert requirements == {req for task in tasks for req in task["requirements"]}

    prototype_digest = hashlib.sha256((PLAN_DIR / "MixStudio-R2.html").read_bytes()).hexdigest()
    assert prototype_digest == PROTOTYPE_SHA256

    graph = {task["id"]: set(task["deps"]) for task in tasks}
    assert all(deps <= ids for deps in graph.values())
    assert sum(map(len, graph.values())) == 32
    ancestors = {}
    for task_id in TopologicalSorter(graph).static_order():
        ancestors[task_id] = graph[task_id].union(*(ancestors[parent] for parent in graph[task_id]))
    assert ancestors["V01"] == ids - {"V01"}

    task_document = (PLAN_DIR / "TASKS.md").read_text(encoding="utf-8")
    task_rows = {task["id"]: expected_task_row(task) for task in tasks}
    for task_id, row in task_rows.items():
        assert task_document.count(row) == 1, f"TASKS/DAG mismatch: {task_id}"

    for task in tasks:
        for other in tasks:
            if (
                task == other
                or other["id"] in ancestors[task["id"]]
                or task["id"] in ancestors[other["id"]]
            ):
                continue
            for left in task["write"]:
                for right in other["write"]:
                    assert not (left.startswith(right) or right.startswith(left)), (
                        f"independent write-set overlap: {task['id']} {other['id']} {left} {right}"
                    )

    edges = dict(
        tag=["price"],
        sub=["price"],
        voice=["price"],
        mix=["voice", "music", "rain"],
        video=["shot", "tag", "sub"],
        master=["mix", "video"],
        check=["master"],
    )
    assert dirty("price", edges) == set("price tag sub voice mix video master check".split())
    assert dirty("shot", edges) == set("shot video master check".split())
    assert [
        index
        for index in range(4)
        if overlap((index * 144000, (index + 1) * 144000), (288000, 432000))
    ] == [2]
    assert [
        accept("old", 2, revision, locked)
        for revision, locked in [(1, False), (2, True), (2, False)]
    ] == [
        "old",
        "old",
        "new",
    ]
    print(
        f"{len(requirements)} requirements {len(ids)} tasks "
        f"{sum(map(len, graph.values()))} edges; exact TASKS/DAG rows and reference cases OK"
    )


if __name__ == "__main__":
    main()
