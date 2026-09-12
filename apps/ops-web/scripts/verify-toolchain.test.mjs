import test from "node:test";
import assert from "node:assert/strict";

test("toolchain verifier runs on the accepted Node major", async () => {
  assert.equal(process.versions.node.split(".")[0], "24");
});
