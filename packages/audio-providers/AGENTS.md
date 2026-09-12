# audio-providers scope

Third-party audio libraries/tools live behind `audio-kernel` capability contracts.

Rules:
- lazy import optional libraries;
- expose availability, provider version and license metadata;
- fail closed on missing dependencies/models/licenses;
- do not download model weights implicitly;
- no business/vertical policy here;
- add real audio regression tests for every executable provider path.
