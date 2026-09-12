from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from adapters.storage import BucketPolicy, FilesystemObjectStore

_SCRIPT = Path(__file__).parents[2] / "scripts" / "seaweedfs_capability_probe.py"
_SPEC = importlib.util.spec_from_file_location("seaweedfs_capability_probe", _SCRIPT)
assert _SPEC and _SPEC.loader
_MODULE = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MODULE
_SPEC.loader.exec_module(_MODULE)
CAPABILITIES = _MODULE.CAPABILITIES
run_probe = _MODULE.run_probe


def test_probe_keeps_all_capabilities_and_cleans_generated_prefix(tmp_path):
    store = FilesystemObjectStore(
        tmp_path / "objects",
        policies={
            "probe-bucket": BucketPolicy(
                "probe-bucket", versioned=False, ttl_seconds=None, audit_deletions=False
            )
        },
    )
    report = run_probe(
        store,
        bucket="probe-bucket",
        observed_by="test-operator",
        endpoint_url="http://seaweed.example.test/gateway",
        key_prefix="probe/test-run",
    )

    assert set(report["capabilities"]) == set(CAPABILITIES)
    assert report["capabilities"]["metadata"]["status"] == "passed"
    assert report["capabilities"]["copy"]["status"] == "passed"
    assert report["capabilities"]["range"]["status"] == "passed"
    assert report["capabilities"]["presign_get"]["status"] == "unknown"
    assert report["capabilities"]["presign_put"]["status"] == "unknown"
    assert report["capabilities"]["multipart"]["status"] == "passed"
    assert report["capabilities"]["multipart_abort"]["status"] == "passed"
    assert report["cleanup"]["status"] == "passed"
    assert report["cleanup"]["key_prefix"] == "probe/test-run"
    assert not [path for path in (tmp_path / "objects").rglob("*") if path.is_file()]


def test_probe_records_prerequisite_failure_without_claiming_capability(tmp_path):
    class BrokenStore:
        def put(self, *args, **kwargs):
            raise RuntimeError("connection refused")

        def exists(self, *args, **kwargs):
            return False

        def hard_delete(self, *args, **kwargs):
            raise AssertionError("cleanup must not delete an absent object")

    report = run_probe(
        BrokenStore(),  # type: ignore[arg-type]
        bucket="probe-bucket",
        observed_by="test-operator",
        endpoint_url="https://seaweed.example.test",
        key_prefix="probe/broken",
    )
    assert all(item["status"] == "unknown" for item in report["capabilities"].values())
    assert all(item["exit_code"] == 2 for item in report["capabilities"].values())
