# audio-production scope

Product-level audio execution contracts live here.

Rules:
- `AudioOperation` carries product semantics; jobs remain execution mechanics;
- plans reference only registered capability IDs;
- never import concrete third-party DSP/ML libraries directly;
- AI Runtime selects structured actions only; provider/model routing remains outside this package;
- high-risk/destructive actions require explicit approval semantics;
- DecisionPacket is a structured professional summary, never model chain-of-thought.
