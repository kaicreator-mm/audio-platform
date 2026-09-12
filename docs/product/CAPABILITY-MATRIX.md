# Capability Matrix — v1.6

| Capability | Status | Notes |
|---|---|---|
| SQLite primary runtime | Implemented | standard profile |
| DB-backed durable jobs | Implemented | local executor + optional DB worker |
| PostgreSQL backend | Optional | local integration evidence required |
| Local filesystem storage | Implemented | default |
| S3-compatible storage | Optional | adapter only |
| Redis/RQ | Removed from current runtime | historical docs/evidence may still mention it |
| Harness Registry/Compiler/Resolver | Implemented | v1.5 P0 foundation |
| Audio Capability Registry | Implemented | v1.6 |
| FFmpeg provider | Implemented | probe/loudness/transform/effects |
| Scientific audio providers | Implemented/optional | runtime discovered |
| ML audio providers | Compatibility/foundation | benchmark/model evidence required |
| AudioOperation / ActionPlan / DecisionPacket | Implemented | v1.6 P1 foundation |
| Benchmark/evolution contracts | Implemented | v1.6 P2 foundation |
| Creative contracts | Implemented | v1.6 P3 foundation |
| Goal-first production UI | Partial | backend/contracts ahead of product UI |
