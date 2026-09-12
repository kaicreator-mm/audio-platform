import process from "node:process";

const expected = { node: "24", pnpm: "11.10.0" };
const major = process.versions.node.split(".")[0];
if (major !== expected.node) {
  console.error(`Node 24 is required; observed ${process.versions.node}`);
  process.exit(1);
}
console.log(`ops-web toolchain ready: node ${process.versions.node}; pnpm ${expected.pnpm}`);
