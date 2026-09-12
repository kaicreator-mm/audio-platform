# Operations API instructions

Scope: `apps/ops-api/**`.

This is the main intranet FastAPI composition root.

Routes own HTTP/auth/error/idempotency concerns only. Domain Harness and AudioOperation decisions belong in
framework-neutral application/packages. Routes must not import ORM models or implement Rule evaluation.

v1.5 may expose Harness/Form/AudioOperation/Review endpoints only after their contracts are frozen.
Cairn/dx/AI Runtime remain behind application Ports.
