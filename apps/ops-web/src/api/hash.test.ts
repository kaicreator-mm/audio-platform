import { describe, expect, it } from "vitest";
import { hashFile } from "./hash";

describe("hashFile", () => {
  it("computes SHA-256 incrementally and reports bytes read", async () => {
    const file = new File(["abc"], "sample.wav", { type: "audio/wav" });
    const progress: number[] = [];

    await expect(hashFile(file, (bytesRead) => progress.push(bytesRead))).resolves.toBe(
      "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    );
    expect(progress.at(-1)).toBe(3);
  });
});
