# Burmese-music application instructions

Scope: this directory.

Keep use cases transport/storage/provider neutral.
New v1.5 code must prefer explicit Port/UoW/scoped repository paths and must not expand
`LibraryService.repository` compatibility access.

Long work uses IDs/immutable refs. Production writes commit durable PostgreSQL truth before short-lived queue state.
External Cairn/dx/AI Runtime calls use explicit Ports and failure semantics.
