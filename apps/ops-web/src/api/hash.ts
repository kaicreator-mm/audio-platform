const ROUND_CONSTANTS = new Uint32Array([
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1,
  0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
  0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786,
  0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147,
  0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
  0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b,
  0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a,
  0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
  0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
]);

const ROTATE = (value: number, bits: number) => (value >>> bits) | (value << (32 - bits));
const word = (buffer: Uint8Array, offset: number) =>
  ((buffer[offset] << 24) | (buffer[offset + 1] << 16) | (buffer[offset + 2] << 8) | buffer[offset + 3]) >>> 0;

/** Incremental SHA-256 so large browser uploads never require arrayBuffer(). */
export class Sha256 {
  private readonly state = new Uint32Array([
    0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
    0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
  ]);
  private readonly block = new Uint8Array(64);
  private blockLength = 0;
  private bytesHashed = 0;
  private finalized = false;

  update(input: Uint8Array): this {
    if (this.finalized) throw new Error("SHA-256 digest is already finalized");
    let offset = 0;
    this.bytesHashed += input.byteLength;
    if (this.blockLength) {
      const copied = Math.min(64 - this.blockLength, input.byteLength);
      this.block.set(input.subarray(0, copied), this.blockLength);
      this.blockLength += copied;
      offset += copied;
      if (this.blockLength === 64) {
        this.transform(this.block);
        this.blockLength = 0;
      }
    }
    while (offset + 64 <= input.byteLength) {
      this.transform(input.subarray(offset, offset + 64));
      offset += 64;
    }
    if (offset < input.byteLength) {
      this.block.set(input.subarray(offset), 0);
      this.blockLength = input.byteLength - offset;
    }
    return this;
  }

  digest(): Uint8Array {
    if (!this.finalized) {
      this.finalized = true;
      const bitLength = this.bytesHashed * 8;
      this.block[this.blockLength++] = 0x80;
      if (this.blockLength > 56) {
        this.block.fill(0, this.blockLength);
        this.transform(this.block);
        this.blockLength = 0;
      }
      this.block.fill(0, this.blockLength, 56);
      const high = Math.floor(bitLength / 0x100000000);
      const low = bitLength >>> 0;
      this.block[56] = (high >>> 24) & 0xff;
      this.block[57] = (high >>> 16) & 0xff;
      this.block[58] = (high >>> 8) & 0xff;
      this.block[59] = high & 0xff;
      this.block[60] = (low >>> 24) & 0xff;
      this.block[61] = (low >>> 16) & 0xff;
      this.block[62] = (low >>> 8) & 0xff;
      this.block[63] = low & 0xff;
      this.transform(this.block);
    }
    const output = new Uint8Array(32);
    this.state.forEach((value, index) => {
      output[index * 4] = value >>> 24;
      output[index * 4 + 1] = value >>> 16;
      output[index * 4 + 2] = value >>> 8;
      output[index * 4 + 3] = value;
    });
    return output;
  }

  private transform(block: Uint8Array) {
    const schedule = new Uint32Array(64);
    for (let index = 0; index < 16; index += 1) schedule[index] = word(block, index * 4);
    for (let index = 16; index < 64; index += 1) {
      const value = schedule[index - 15];
      const sigma0 = ROTATE(value, 7) ^ ROTATE(value, 18) ^ (value >>> 3);
      const previous = schedule[index - 2];
      const sigma1 = ROTATE(previous, 17) ^ ROTATE(previous, 19) ^ (previous >>> 10);
      schedule[index] = (schedule[index - 16] + sigma0 + schedule[index - 7] + sigma1) >>> 0;
    }
    let [a, b, c, d, e, f, g, h] = this.state;
    for (let index = 0; index < 64; index += 1) {
      const sigma1 = ROTATE(e, 6) ^ ROTATE(e, 11) ^ ROTATE(e, 25);
      const choice = (e & f) ^ (~e & g);
      const temporary1 = (h + sigma1 + choice + ROUND_CONSTANTS[index] + schedule[index]) >>> 0;
      const sigma0 = ROTATE(a, 2) ^ ROTATE(a, 13) ^ ROTATE(a, 22);
      const majority = (a & b) ^ (a & c) ^ (b & c);
      const temporary2 = (sigma0 + majority) >>> 0;
      h = g; g = f; f = e; e = (d + temporary1) >>> 0;
      d = c; c = b; b = a; a = (temporary1 + temporary2) >>> 0;
    }
    this.state[0] = (this.state[0] + a) >>> 0;
    this.state[1] = (this.state[1] + b) >>> 0;
    this.state[2] = (this.state[2] + c) >>> 0;
    this.state[3] = (this.state[3] + d) >>> 0;
    this.state[4] = (this.state[4] + e) >>> 0;
    this.state[5] = (this.state[5] + f) >>> 0;
    this.state[6] = (this.state[6] + g) >>> 0;
    this.state[7] = (this.state[7] + h) >>> 0;
  }
}

export const hex = (bytes: Uint8Array) => Array.from(bytes, (value) => value.toString(16).padStart(2, "0")).join("");

export async function hashFile(file: File, onProgress?: (bytesRead: number) => void): Promise<string> {
  const hasher = new Sha256();
  let bytesRead = 0;
  if (typeof file.stream === "function") {
    const reader = file.stream().getReader();
    try {
      while (true) {
        const result = await reader.read();
        if (result.done) break;
        hasher.update(result.value);
        bytesRead += result.value.byteLength;
        onProgress?.(bytesRead);
      }
    } finally {
      reader.releaseLock();
    }
  } else {
    const data = new Uint8Array(await file.arrayBuffer());
    hasher.update(data);
    onProgress?.(data.byteLength);
  }
  return hex(hasher.digest());
}
