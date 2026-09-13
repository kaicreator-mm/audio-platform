# v1.6 Local Validation — Evidence Index

Run id: `20260912-2340`. Evidence artifacts live under
`runtime/v1.6-local-evidence/20260912-2340/` which is **untracked** (the root
`runtime/` dir is forbidden for source packages per `docs/development/SOURCE-PACKAGE-POLICY.md`
and `scripts/source_package.py`). This tracked index records each artifact's
relative path, sha256 (generated with `sha256sum`) and verdict so integrity is
verifiable without tracking the files.

## LOCAL-00 — Workspace identity & baseline integrity (DONE / PASS)

| Artifact | sha256 |
| --- | --- |
| LOCAL-00.json | 38d1d1e78283f085d28c0630c14b9735b5254eeb274eb58f8fc9d8f0fcd3fc3a |
| LOCAL-00.log | a1f3554aa843ea9d78f24878ffca1dc3988f480deb5ed44527222fc6140d5a6c |
| LOCAL-00/evidence/baseline-manifest-verification.json | 101710da08611540231e4e48fb1e1a61676f093bfba6ea33ddb361bdc01aadad |
| LOCAL-00/evidence/environment.json | 8cf2876fe9ee1136dc47259ee44f1f24a736e410c2cb7c7d4f7c0f021ba38f39 |
| LOCAL-00/evidence/git-status.txt | cebe9784aeca641409476fe514200e8ae300fa41fb61be2afabdfced5446532e |

## LOCAL-01 — Locked dependencies + static verification (DONE / PASS)

Verdict history: first run BLOCKED (see LOCAL-01.json); unblocked by the fixes
recorded in LOCAL-01-FIX.json. Final: all 6 gates exit 0.

| Artifact | sha256 | Verdict |
| --- | --- | --- |
| LOCAL-01.json | c1197df459af4b081e8fb5f12f1ff9ff80ce0b98ff4d08f67648d0def366bbe8 | BLOCKED (first run, superseded) |
| LOCAL-01-FIX.json | 874d48bd2651dd5b060edfe9137a7f1e59bea1217b0013c8e713fe8558d7e7b5 | PASS (fix record, final) |
| LOCAL-01.log | 8657f3be323785ba80ef4ca4f1a2f0ae0325611c987947b86d07705c1ac3d1e5 | transcript (first run) |
| LOCAL-01/evidence/gate1-uv-sync.txt | 2721335aff24ef2904426474cd455ebf8ff51beeeb0deaa6615e3fcef663996a | PASS |
| LOCAL-01/evidence/gate2-uv-lock-check.txt | 3e284766afa294a35db390450ad934a8637b36a4d07cf9613d83346be8fc05ff | PASS |
| LOCAL-01/evidence/gate3-ruff-check.txt | 5937e1185080c8a144901068a637ee85d22c42fb29e03cbea0ece47d5e2ef323 | FAIL (first run) |
| LOCAL-01/evidence/gate3-ruff-statistics.txt | 756c5527e3500295e812d15cca76f39293f8cbd3ea5a72a30959565a172b1277 | first-run summary |
| LOCAL-01/evidence/gate4-ruff-format-check.txt | 08821023e1eaaecd0c6e57c04b08fd4afdb009e0a756c001eb3b0a97d7bda13d | FAIL (first run) |
| LOCAL-01/evidence/gate5-pyright.txt | 2138737572dd7b98cc6b73e7ce9d95cfee335376700336e73b5826299c7767d6 | FAIL (first run) |
| LOCAL-01/evidence/gate5-pyright-summary.txt | afe8db518e5cabe6f68d9516cb06203368463256675590b450bfd91a3b5c8954 | first-run summary |
| LOCAL-01/evidence/summarize_pyright.py | b77ebfc0bae32f2d7b696b0d90b6da2f0ea1ce7d94fc8fda2bcb53cdb542d026 | evidence helper |
| LOCAL-01/evidence/gate6-pytest.txt | 9aaf7238ac306231e19eda875b9930fd902d78d90113509d1f4014fc1e51dbc2 | FAIL (first run) |
| LOCAL-01/evidence/fix-uv-sync.txt | 6c1fc6155221d906f1fca791d042b75a18f616c07f87ad05ef7de6a058f699cf | PASS |
| LOCAL-01/evidence/fix-uv-lock-check.txt | b13ea451cb08c7e15c90c6b9b408a9f588be9f4996ad5027125b78887d4d783f | PASS |
| LOCAL-01/evidence/fix-ruff-check.txt | 198d0a0ac9f74f0f5ef4ab66f2273ddcf41dfa9c0b324a3ae20b5db52a2893cb | PASS |
| LOCAL-01/evidence/fix-ruff-format.txt | 211d85356692c47be82e8f67c3e357288d78c6aebe79d9c9c6dbba524b165ebb | PASS |
| LOCAL-01/evidence/fix-pyright.txt | 6cbe350c2c812ce09fcec9440a7bbc084d8de80237c6c67d9e5498087d0bf18a | PASS (0 errors) |
| LOCAL-01/evidence/fix-pytest.txt | 37e7e0b6f15400d50e5bad66566513fc67fb717428f5335e2f83bf54dc70d618 | PASS (968 passed / 0 failed) |

## LOCAL-02 — Frontend toolchain (DONE / PASS)

All 4 gates exit 0. Gate 2 first run failed 1/63 (HarnessWorkbench timing
flake under parallel load, toolchain-class, fixed via
`configure({ asyncUtilTimeout: 5000 })` in `apps/ops-web/src/test/setup.ts`);
`api:check` script was missing from `apps/ops-web/package.json` and was added
(`scripts/check-api-client.mjs`) — drift check passes byte-identical
(77 operations, 107 schemas). No backend/API-contract changes.

| Artifact | sha256 | Verdict |
| --- | --- | --- |
| LOCAL-02.json | e9e0c4d94026101f48e37db88d5a27daaf15cfd878ca5ff048178b5279cf2a7d | PASS |
| LOCAL-02.log | 8a79c3e3851c2816e6ad97826e8653ec84b33b0a8d96129a43f5731bc641282a | transcript |
| LOCAL-02/evidence/gate1-install.log | df78a9185d48a73e439ffe8d6adc56b56261c0b127dc8365c9b9cf4b7510c2c5 | PASS (146 packages) |
| LOCAL-02/evidence/gate2-test.log | 42bbc2f7f31546371083ef25171aa5a52fae47b2c87b69057df0ba3a2ee3eeb2 | FAIL first run (1 failed / 62 passed) |
| LOCAL-02/evidence/gate2-test-isolation.txt | 1ce6a47fc73f9288c1b99bfe345f9720c7a73d705dacc1a78963c9c147c2de48 | 10/10 pass (flake proof) |
| LOCAL-02/evidence/gate2-test-rerun.log | 7ca96022a6cd4436e63709cd5831f9cead1b297a254cb4692b81a91ecf8409b5 | PASS (63/63 after fix) |
| LOCAL-02/evidence/gate2-test-repeat.log | 97c6cc3fc0c687eae8b1837a8c22fa806aabf1d30a630bf5c3b8ea4816aee4fb | PASS (63/63 margin run) |
| LOCAL-02/evidence/gate3-build.log | 73d68c148ce6a4807dcd1452b0f68f71f49e191b36fa60dcb26ec307f69ade59 | PASS (34 assets, 722ms) |
| LOCAL-02/evidence/gate4-apicheck.log | c03b55489ef8d5026bf205af9a61e1651eb9f460bdf4a90a1f60001840e5a125 | PASS (no drift) |

## LOCAL-07 — Scientific audio provider clean-room (DONE / PASS with fail-open findings)

| Artifact | sha256 |
| --- | --- |
| LOCAL-07.json | c164cc59de897595f2f0349a30dd5e5ae87749b947c82ed6c3e9203520639eb6 |
| LOCAL-07.log | d9092c0df57c98b2b6a7d8cd73fcff68905effdab22079bf72f4bb6bdb7763d5 |
| LOCAL-07/append_run1.log | 9be38035b2f2e2912e99cc49ca5957279179a32cf99e6f7b58c4bf8a809856fb |
| LOCAL-07/append_run2.log | 48432043482b0ed3e67eb375e95fc9cab4aa140e2cfc66cb4dad0d5d6c3b5b33 |
| LOCAL-07/append_run3.log | c701c682d9e809b4b73b57d6284c8164397a80a1d60aecff3020b8e4cf4bf0a3 |
| LOCAL-07/run_final.log | 24379f49ba863ffc1da3c1803cc7baf7a0716f41daf884516adc26652f23f06e |
| LOCAL-07/run_local07.py | 9d541682167f0375ff0544a8f71b5a458fb10db778052eb20a9690e72eeebb4e |
| LOCAL-07/evidence/pip-freeze.txt | 1690b6b474d408b1882b34ea07608317f3cdf8ea65867c212e49a0180960aec6 |
| LOCAL-07/evidence/results.json | 04ffdf4d238b55ad8ee18557def9a979d6eb4fdb72d73ffd6cb88bd9b033199d |
| LOCAL-07/evidence/versions-licenses.json | 5f822a2145aa0e79a62b4267affe01981536de073b36d951d8da216913f7f85b |
| LOCAL-07/fixtures/dc_offset.wav | 04a2329ac9b6b4f0a5a6ef61250c289c27a6049324409c2e0132b96522d5293d |
| LOCAL-07/fixtures/garbage_not_audio.wav | b12e0dd633f08ced46d7c1ac3ff4dbe6b98998dfdaf35e3b46b03a4b5df564fa |
| LOCAL-07/fixtures/long.wav | 21f9b995322848c9009bef58e91f0981bc3594116a16b18000c3dc8130a13e34 |
| LOCAL-07/fixtures/mono.wav | 7394370395e2012f955f97adf7d867daf0bce63cb8c38686d5b267ce60d067a4 |
| LOCAL-07/fixtures/near_clipping.wav | 839980bdb0296adc36fd5823d4525a27b211dcb08dcc80a1cf3eba64933c0b89 |
| LOCAL-07/fixtures/noisy.wav | 0229600b77d52c55ccd63d5b906c754331ead3725cc3588ef0950295296b58e2 |
| LOCAL-07/fixtures/not_audio.txt | a266dbb52e232b8e7e84b2e64e927e9138c0bd1b236b2e9d4d7a399103425df6 |
| LOCAL-07/fixtures/short.wav | 9200d8d27a9df1cffcd261677f4608152acd7037a9e77c1e7212ef3e6a94b0e3 |
| LOCAL-07/fixtures/silence.wav | 3691bd0d86c03b35c661b2d07e0db88787b4a32c67949def36981fbbb14e205a |
| LOCAL-07/fixtures/stereo.wav | 870e9c92c960838f6d6d8a34c563ffd0da84c225973ca68c7745c3de260856b8 |
| LOCAL-07/fixtures/truncated.wav | 45960e85a73c3b1a4588cba20d33fd66d06c292ab539d3f9c23e1a4cfe1f08af |

Note: `LOCAL-07/cleanenv/` is an isolated throwaway virtualenv (thousands of
third-party files) and is intentionally not itemized here; its identity is
captured by `LOCAL-07/evidence/pip-freeze.txt` above.

## LOCAL-08 — Pedalboard license decision (DONE / PASS — decision NOT_ADOPTED)

License verified from retrieved metadata: PyPI `pedalboard` 0.9.25 license field
carries the full GNU GPL v3 text + classifier `License :: OSI Approved :: GNU
General Public License v3 (GPLv3)`; upstream `spotify/Pedalboard` LICENSE is
GPL v3 (0.7.0/0.6.0 already carried the GPLv3 classifier). Gating verified
executable: default registry never registers PedalboardProvider; provider
defaults to LICENSE_GATED; `execute` without opt-in raises RuntimeError;
explicit `license_accepted=True` works only inside the evidence cleanenv.

| Artifact | sha256 | Verdict |
| --- | --- | --- |
| LOCAL-08.json | 269bd757cbd38254bdc15250d60bf3d2a876f2eeea14e7aefded08e49cf1fecf | PASS (NOT_ADOPTED) |
| LOCAL-08.log | 9824c9f95e96d0e304406452b09147eaea86b61bc9a8d4dbb05397d5f8d46a41 | transcript (ALL_CHECKS PASS, exit 0) |
| LOCAL-08/run_local08.py | 998820684553ab788abebc0e9a8a587fca6c5b07e5f19159deae958c9d637c1d | harness |
| LOCAL-08/evidence/results.json | f03805c7ea5e2a2bd1cafaa6f2660d3a41626f596013c39cc0bfe69167d0a8fb | 6/6 checks PASS |
| LOCAL-08/pypi-pedalboard.json | 17e18d7544614ab82ce54b556ed1ef5b425ba3b9a03e844d2495fc43f9fe8b25 | license source (PyPI) |
| LOCAL-08/upstream-Pedalboard-LICENSE.txt | 3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986 | license source (upstream) |
| LOCAL-08/pypi-pedalboard-0.7.0.json | e4fe7713b4d82eae438fc84f14174b5fbf696ae9fc479d095b704e5db3cc6b70 | heritage metadata check |
| LOCAL-08/tone_in.wav | aa95bc8ff57dbf5b951aa6e4d250bae7d9bba3bd9b0b07ac93441a84f591bf45 | opt-in render input |
| LOCAL-08/tone_gain_minus6.wav | 6bfb4490d9ae9c5bf2c62777ebfaa81c8d404545b431fbfb4f970ef0f9d20a97 | opt-in render output (isolated venv only) |

Note: `LOCAL-08/cleanenv/` (uv venv --python 3.14, pedalboard 0.9.25 + numpy
2.5.3 + soundfile 0.14.0) is an isolated throwaway virtualenv, not itemized
here. Repo `.venv` / `pyproject.toml` / `uv.lock` untouched; no product code
modified.

## LOCAL-12 — Essentia license decision (DONE / PASS — decision NOT_ADOPTED)

License verified from retrieved metadata: PyPI `essentia` 2.1b6.dev1438
`license_expression` = `AGPL-3.0-only`; upstream `MTG/essentia` COPYING.txt is
GNU AGPL v3; official docs state it "is also available under a proprietary
license upon request" (none in place). Installability evidence: 0 of 218 wheels
across all 23 PyPI releases are Windows wheels; `uv pip install essentia` fails
on Python 3.14.7 and on the 3.12.14 fallback (sdist waf build fails:
`ModuleNotFoundError: No module named 'imp'`). Gating verified executable:
`audio.analysis.essentia` is LICENSE_GATED in the default registry, registry
execute raises CapabilityUnavailable, and no opt-in execution path exists.

| Artifact | sha256 | Verdict |
| --- | --- | --- |
| LOCAL-12.json | 58c091d59b6894bdab7198493cc3612837ce146e4b05c3e980a9f08b57d97979 | PASS (NOT_ADOPTED) |
| LOCAL-12.log | a5fc273aa6a2b23e9fa23a3549db0e509b6b8a15c4f0a3e3fb285b2244c8b418 | transcript (ALL_CHECKS PASS, exit 0) |
| LOCAL-12/run_local12.py | 20efad39f95d8380240a6b1bc27b72cc1ee71abf21e0c4018fbaa5401706c993 | harness |
| LOCAL-12/evidence/results.json | 4cfd041eaca7292d90db11a65eaceb9623d9431eda50c32a71fbe7ce85359aae | 5/5 checks PASS |
| LOCAL-12/pypi-essentia.json | a365fa86ae54247419084eeceeb18fb2906aa6f506e0e07503449d8766eb8945 | license + wheel census (PyPI) |
| LOCAL-12/upstream-essentia-COPYING.txt | 857d4e8afe59718161905db0295c7e09d00674e0be844c2a0500465afbe06521 | license source (upstream AGPL v3) |
| LOCAL-12/upstream-essentia-README.md | 39f559194a4f6055a5daeb34699033216e86771ff55563b033953df932c9d420 | upstream license statement |
| LOCAL-12/essentia-upf-docs.html | f829f4c0731ef11b5141fd79a4af62c0c5a3658dad9fbb03fff6cef6b8023f13 | official dual-licensing statement |
| LOCAL-12/install-python314.log | 6e2e7821e4d45047101f18fe975ea1e363d4579a143bfbc05a372cc1fd61bbcf | install failure (verbatim, exit 1) |
| LOCAL-12/install-python312.log | 6f997a7ab58711d0d6abf9327bcb5883e524b8ac68703ff140376d0aa1ba6572 | install failure, py3.12 fallback (verbatim, exit 1) |

Note: `LOCAL-12/cleanenv/` and `LOCAL-12/cleanenv312/` are isolated throwaway
virtualenvs, not itemized here. Metadata discrepancy recorded in LOCAL-12.json:
`models.py` advertises "AGPL-3.0-or-later / commercial" while PyPI SPDX is
"AGPL-3.0-only"; product code left unmodified.

## LOCAL-09 — Demucs source-separation benchmark (DONE / PASS; capability stays REQUIRES_MODEL)

CPU-only cleanenv (py3.12.14, demucs==4.0.1, torch==2.4.1+cpu, OMP/torch threads=8).
Model pin: htdemucs bag, checkpoint `955717e8-8726e21a.th` sha256
`8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4` from
`https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/955717e8-8726e21a.th`
(demucs 4.0.1 pinned remote manifest). Code license MIT; no separately published
weights license (upstream archived 2025-01-01). 7/7 fixtures separated,
bit-deterministic x3, garbage input + unknown model sig fail closed.
Promotion NOT performed (synthetic fixtures, weights license unverified).

| Artifact | sha256 | Verdict |
| --- | --- | --- |
| LOCAL-09.json | 6a6cb2e50b90a45c479e5d7d8524225f727ab94c829db93faff2cec4ae057f82 | PASS |
| LOCAL-09.log | 8f0b80fc1c2de6b8581f4985347d0a5180b15f5c400390ecfe2d1fb0ef90b3b6 | PASS (exit 0) |
| LOCAL-09/run_local09.py | b80b0ece2532f7a9c697b2e6084c04f5d60d212a4d5d12303e79abf38c25e225 | PASS |
| LOCAL-09/evidence/results.json | 5abee43237ebad2ff489adf24c43d2a41011f0e4f9e1e78409ed68679f2881f6 | PASS |
| LOCAL-09/evidence/residual.json | af316cdcbfe6671af7a3b82fc883b7e47cecabaf75d0dcb2c5a00be6ed1a999c | PASS |
| LOCAL-09/evidence/adapter_probe.py | 0849c503b0ffcaee5ad8a6e86a7e2eb1ea071445cd91326bd4ba8abbcb5f1870 | PASS |
| LOCAL-09/evidence/adapter_probe.json | 29741c093c4b1daf3674c11397de7b53e58cc933098bc10848db0d665d580cb9 | PASS (fail_closed_check=true) |
| LOCAL-09/evidence/pip-freeze.txt | 591b621877fbada21ce23f26e586e53fb8ef3bf95e6a6667a6a57171d63f75be | env identity |
| LOCAL-09/fixtures/vocal_heavy.wav | f9ce10b40c210f8fe4ed8d2445cb1dd1bda05647553f7c3afca89f3e3bdd8295 | fixture |
| LOCAL-09/fixtures/overlap.wav | d285061e28a9c7403a4e4cc0b38e16bcd86690a9ef300171b7ff866c56da601b | fixture |
| LOCAL-09/fixtures/mono.wav | 610ed889ba0a182598fc10003a7221f9013c366342e7a310ad97a1361b91df8e | fixture |
| LOCAL-09/fixtures/stereo.wav | 8d2d559eeba8c3692572bb1c7ac8c00a95b2b592e92d09eca72f335d727cc971 | fixture |
| LOCAL-09/fixtures/noisy_live.wav | cd5902a6141231534e5d3785c8c13bb594699387bc51435ee26c7f515e56f6c9 | fixture |
| LOCAL-09/fixtures/burmese_standin.wav | b07d9f7f39422a61306750e8d1000f0b8ac212f23c0fc2641092ae587ae2506b | fixture (SYNTHETIC stand-in) |
| LOCAL-09/fixtures/noisy_local07.wav | 0229600b77d52c55ccd63d5b906c754331ead3725cc3588ef0950295296b58e2 | fixture (reused LOCAL-07, hash matches) |
| LOCAL-09/checkpoints/955717e8-8726e21a.th | 8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4 | uncommitted (80 MB) |
| LOCAL-09/out/ (9 runs x 4 stem WAVs) | per-file sha256 inside evidence/results.json | PASS |

Note: `LOCAL-09/cleanenv/` is an isolated throwaway virtualenv, intentionally not
itemized; identity captured by `pip-freeze.txt` above.

## LOCAL-03 — SQLite release profile (DONE / PASS)

Fresh isolated SQLite DB migrated `alembic upgrade head` to
`0021_standalone_job_runtime` (28 tables; broker-era job columns absent).
Live scenario script: 14/14 steps PASS — local-files import -> canonicalize
job lifecycle (48 kHz content-addressed output, hash-verified local object);
subprocess hard-kill crash (exit 1, row left running) recovered by
`reconcile_jobs` requeue (`worker_lost`) then retry succeeded (attempt 2/2);
retry-budget exhaustion fails closed; fresh-container restart recovered 1
committed row; 8-thread claim race yields exactly 1 winner; transition CAS
1 committed / 1 `state_conflict`; overlapping dispatch executes once
(attempt_count 1). Pytest SQLite job/recovery/concurrency suites: 51 passed.
Real uvicorn release-profile startup with no PostgreSQL/Redis/S3:
`/api/status`, `/api/system/live`, `/api/system/ready` all HTTP 200
(`database ready`, `object_storage ready`, `worker ready`);
`import redis` = ModuleNotFoundError, 0 redis/rq references in pyproject.toml.
No PostgreSQL/Redis/S3/SeaweedFS started. Finding recorded (no product change):
a distinct duplicate canonicalization job over an already-canonicalized input
fails `handler_failed/content_conflict` (one-producer-per-output-version
invariant in `create_operation`); same-job retries are idempotent.

| Artifact | sha256 | Verdict |
| --- | --- | --- |
| LOCAL-03.json | 87c496993f30f06b4159fdefd3b2a0ee663f81f8ede2f10219627ead6b5f06ed | PASS |
| LOCAL-03.log | 48c0bceef4af2665060d8f8246956b2cdd58c430ae9ffc386fe31a9cd8126985 | transcript (all gates) |
| LOCAL-03/run_local03.py | a222165a3809c66cb606dee591fd55b1f08e32c2df0569145bbe7eaad6df90f1 | live scenario harness |
| LOCAL-03/crash_child.py | 2d423269ffce5d4297b8466186ea3b3cde6326b07a39b9268fbb26f46815842a | crash simulator (os._exit(1) after claim) |
| LOCAL-03/run_local03.out.txt | f55f5d0c24ba3f159e45952569e27a6e8132c62ff7cb64ef6e357253c94a1285 | PASS (14/14 steps, exit 0) |
| LOCAL-03/local03.sqlite3 | 9510ff9a2f3eb5ce04e49311e747994b25ea53ceb3671c56b6076bbe5360bf8c | final durable state (6 succeeded / 2 expected failed, 9 attempts) |
| LOCAL-03/evidence/gate1-alembic.txt | d7a4ecec8cbc33eceeeafe31b93b088cfbd17c0ea087770049fdf14c59ccccdf | PASS (upgrade/current/heads exit 0, head 0021) |
| LOCAL-03/evidence/gate1-schema-inspect.txt | 6d70b7061307dd9f0cc82cd37a4dc1c99a2d051df663d39d9c67f8bb2136d810 | PASS (28 tables, alembic_version 0021) |
| LOCAL-03/evidence/gate2-pytest-sqlite.txt | ad103fd08bc4e419cb07fcd3b14804f5b6c86881943a6fe7f6b3a7b85d38411e | PASS (51 passed in 20.78s) |
| LOCAL-03/evidence/gate4-server-startup.txt | 8b67ff42390d057f92b55ce487fb563b7193e6b51a4c6a761d283a0f51e6a3ec | PASS (200s + no-redis check) |
| LOCAL-03/evidence/gate4-uvicorn.log | 7f20039ff4733b3916b820bd7d50c75d45b91f5f54517dfe466a69108f3ed82d | uvicorn transcript |
| LOCAL-03/evidence/results.json | 09adddd50295234d991f722130751d89bafabb1cd4781c3b43adc9dae72b73e7 | PASS (machine-readable, per-step) |

## LOCAL-06 — Playwright optional browser smoke (DONE / PASS)

Browser group installed exactly per task pack (`uv sync --locked --group browser`:
playwright 1.62.0 + pyee 13.0.1; `playwright install chromium` exit 0 — Chrome for
Testing 151.0.7922.34 / playwright build v1234 already cached in
`%LOCALAPPDATA%\ms-playwright` from earlier machine use, 0 bytes downloaded this
task, provenance recorded). Production frontend rebuilt (tsc clean, vite 376 ms).
Real release smoke (`scripts/internal_app_release_gate.py --web-dist-dir
apps/ops-web/dist`): uvicorn + fresh SQLite + dist served, headless Chromium —
`browser_authentication` (token -> "Enter studio" -> "Studio pulse"),
`browser_browse_views` (Library/Jobs/Operators to networkidle),
`browser_session_reset` (intercepted 401 on `/api/songs*` -> client resets to
"listen closer" landing): 12 passed / 1 not_configured (schema_signature,
PostgreSQL-only by design) / 0 failed, exit 0. Evidence capture over the same
minimal flow: 6/6 steps, 0 console errors/warnings, 0 page errors, 0
requestfailed, 0 unexpected HTTP >= 400; screenshots 01 and 06 byte-identical
(independent corroboration of reset-to-landing). Optionality proven both ways:
default env (no browser group, `import playwright` ModuleNotFoundError) still
runs the gate 9 passed / 0 failed / exit 0 with browser_* not_configured, and
the default vitest suite passes 63/63 (jsdom, no browser). Finding recorded
(DOCS/TOOLCHAIN, no product impact): LOCAL_TASK_PACK's literal command passes
`--browser`, which the gate parser does not define (exit 2, "unrecognized
arguments"); browser scenarios run by default — flag-free equivalent used.

| Artifact | sha256 | Verdict |
| --- | --- | --- |
| LOCAL-06.json | 71fc1bc404269c350975dcbe8b481236732b53ab9b9a4c5809a8192616c35bab | PASS |
| LOCAL-06.log | 039a96bc1c0cbc9ae9061facadeb6bdc1e667936bd27a833c31b32f3c57e4c50 | transcript (env identity + all gates) |
| LOCAL-06/evidence/env-identity.txt | e1811c669abca5175de7d446d653e87788208694b731de6edcaa04e5e8e28a40 | env identity (playwright-absent probe, pre-existing cache listing) |
| LOCAL-06/evidence/gate0-optional-default-env.log | d4ee67371fd8e8f5e5565780b6730c65b2a3c0ffb98b77bd7c185f6afb7153e7 | PASS (optionality A: not_configured, exit 0) |
| LOCAL-06/evidence/gate1-frontend-build.log | b92605b74923286de88c020bff60ad55a331c1dc856655edf26d9b03d0f70414 | PASS (exit 0, 376ms) |
| LOCAL-06/evidence/gate2-browser-install.log | 9301a8e91e10ba08184cb4c8a98bfc19dc4c22597186744e16297f30729cad34 | PASS (playwright 1.62.0, install exit 0) |
| LOCAL-06/evidence/gate2b-chromium-dryrun.log | 462492562d51cd17a604add0141d939142a67ac0f93a2cba4b74bb0e5085a653 | build/version/location proof (151.0.7922.34, v1234) |
| LOCAL-06/evidence/gate3-browser-smoke.log | 8696c61bcb0d6208c25a72f582f069eb7d89e5accdd3fd539059a01a3d148837 | PASS (12/1/0, exit 0) + literal --browser exit 2 (doc drift) |
| LOCAL-06/evidence/gate3-gate-summary.json | d3a9f98ad96ebaf80ddb48c8b3903bf599a080cf933967d4d39363b17715a979 | PASS (13 scenarios, machine-readable) |
| LOCAL-06/evidence/gate4-evidence-capture.log | 80274f58ac42b684bb14162d753568c1ab31eb1e4b7ceb8933c414dc3321d2f2 | PASS (6/6 steps, console/network clean) |
| LOCAL-06/evidence/gate5-vitest-no-browser.log | 1fcab231ec904659465572091c85cbf428be359aa1f49d14a1fb0dc2072f020c | PASS (optionality B: 63/63, no browser) |
| LOCAL-06/browser-evidence.json | a8550059cabafea603995171fd9e8a76f947d336213359809ffc3c3bc6226962 | PASS (steps/timings/observations, Chromium 151.0.7922.34) |
| LOCAL-06/capture_smoke_evidence.py | 080c4dbf9ff9bd8a292b506dfec48a664015354fb74e4df06a342687a0ab81f4 | throwaway capture harness (untracked) |
| LOCAL-06/screenshots/01-landing-login.png | cc66b461136e8539a02e163944c9bcd824bdfd53fc0c82dab40071b9db8fba99 | uncommitted screenshot |
| LOCAL-06/screenshots/02-studio-pulse.png | f708d66e18f257d4fa8c9d31a5fe7cf8be4eb70da278f468dcb0a422f3a7561a | uncommitted screenshot |
| LOCAL-06/screenshots/03-library.png | 5cb55bca9679d248277c485730f5289548f5310d53f2f8d35f20ee1514da0768 | uncommitted screenshot |
| LOCAL-06/screenshots/04-jobs.png | fdb6aea8e4781fa37b29b31d5a921e24df4f26a8034c2af00b33d856f852695a | uncommitted screenshot |
| LOCAL-06/screenshots/05-operators.png | 2236c5b2e961048c6c83a7483bf64ee529feffed1840000687bd794e23b810e1 | uncommitted screenshot |
| LOCAL-06/screenshots/06-session-reset.png | cc66b461136e8539a02e163944c9bcd824bdfd53fc0c82dab40071b9db8fba99 | uncommitted (byte-identical to 01 = reset-to-landing proof) |

## LOCAL-05 — S3-compatible optional backend (DONE / PASS)

Shared SeaweedFS instance at `http://localhost:8333` was found **not running**
at task start (`docker ps`: only postgres-18; no seaweedfs container in
`docker ps -a`); it was restored with the exact documented command from
`C:\Dev\Docker\seaweedfs\run.txt` reusing the existing volume `seaweedfs_data`
(same shared instance, not a new/per-app one; `MaxVolumeId` confirms persisted
state). Driver: boto3 is deliberately not in the locked dev group (pyproject
comment), so validation used an isolated cleanenv venv
(`LOCAL-05/cleanenv`, `uv venv --python 3.12` + `boto3==1.43.81` pinned to the
uv.lock version; repo `.venv`/`pyproject.toml`/`uv.lock` untouched — `import
boto3` in the repo venv still ModuleNotFoundError, `git status` on
pyproject.toml/uv.lock clean). Validation drove the repo storage port
(`adapters.storage.build_object_store` -> `BucketMappedObjectStore` ->
`S3ObjectStore`, boto3 s3v4 path-style). Gates: connectivity+auth (health=ready,
backend=s3-compatible, fingerprint `s3:d82f68b9bae972f3`); wrong secret fails
closed (`SignatureDoesNotMatch`); put/get/head/exists/list round-trip on all 4
logical buckets hash-verified (payload 132168 B, sha256
`006e64c379b9f97c8f932101424c70ba1362fe6126ff940b2f5b97ee665d56c2`; port-level
sha256 == raw provider sha256), put_file round-trip same hash, idempotent
re-put, different bytes on versioned bucket -> `ObjectConflict` (fail closed),
presign_get capability, hard_delete x4 with 4 deletion-audit records and
`ObjectNotFound` on read-back/missing probes; default backend independence
(no endpoint -> `backend=filesystem`, `filesystem://primary/...` URI, bytes on
local disk hash-verified, S3 asset-bucket object count unchanged before/after);
fail-closed: endpoint without credentials -> `ValueError` from factory;
unreachable endpoint (`http://127.0.0.1:59999`) -> `EndpointConnectionError`
with **zero** files written to the local data dir (no silent local fallback).
Harness exit 0, 14/14 checks PASS. Cleanup: every object under the `local05/`
prefix deleted (0 remaining in all buckets); buckets retained empty. Buckets:
`audio-platform-local05-{ingestion,assets,artifacts,training}`. No product
source changed.

| Artifact | sha256 | Verdict |
| --- | --- | --- |
| LOCAL-05.json | 9354d245858d85416bc3e63e96e27fce1a4be52ce18bdd88ff434f7c8777bbae | PASS (14/14 checks) |
| LOCAL-05.log | 236d9925eb41b3aa4d5bbf358764f65e4ca542937a2a43e96c4c70a8156f59c8 | transcript (harness + infra identity, exit 0) |
| LOCAL-05/run_local05.py | c0dd6af78994d11353eaec3ded65e6e99d7d9d89150d22218d996d82c19d617b | validation harness (untracked) |
| LOCAL-05/cleanenv/ | — | isolated driver venv (boto3 1.43.81 / botocore 1.43.93, py 3.12.14; not listed per-file) |

## History note

The audit-baseline history rebuild (see LOCAL-01-FIX.json) rewrote commit SHAs.
Old chain preserved on branch `pre-rebuild-backup` (old HEAD 8ad2cf2).
Baseline HEAD recorded for LOCAL-00 (`794b3c0...`) corresponds to `878eb068...`
in the rebuilt chain.

## LOCAL-10 — Singing F0 benchmark (DONE / PASS; torchcrepe/basic-pitch capabilities stay REQUIRES_MODEL)

CPU-only cleanenv (py3.11.16 — basic-pitch 0.4.0 needs tensorflow 2.15.0, no cp312
wheels; librosa==0.11.0, torchcrepe==0.0.24 with weights bundled inside the MIT
wheel, basic-pitch==0.4.0 with icassp_2022 SavedModel bundled; OMP/MKL/torch/TF
threads=8). 5 synthetic fixtures with analytic GT F0: vibrato, breathy,
polyphonic bleed, octave trap, Burmese tonal stand-in. pYIN: median cents
2.5-6.0 / octave-err 0 / RPA >=99.9 / RTF 1.5-2.0. TorchCREPE full: median cents
10.6-36.0 / RPA 62.7-99.1 / RTF ~3.1 (tiny ~15x faster, similar accuracy);
NOT bit-deterministic on CPU (max ~7.3 Hz, matches adapter deterministic=false).
Basic Pitch: note-level only (all GT notes matched, over-segments, systematic
2400-cent octave error on the weakened-fundamental trap), RTF 0.06-0.09,
deterministic x3; pYIN deterministic x3. Unknown capability -> KeyError;
blocked deps -> missing_dependency (no auto-promotion).

| Artifact | sha256 | Verdict |
| --- | --- | --- |
| LOCAL-10.json | 7f391c8ea3a002177fbfc75759a0f725a8bb95792d50d1d0d35780e2eeb308c4 | PASS |
| LOCAL-10.log | d0cd4afa92d51d7d8eb932695003f18fbde3564e5fd495266117711d8949b970 | PASS (exit 0) |
| LOCAL-10/run_local10.py | 4477ff46264fe239f1999030a4638644519307b3946bda968ccb2400743058dc | PASS |
| LOCAL-10/evidence/results.json | 7905af0ab2366bb28434f9e0376b8a90856d7d579b82e35e82e2cbb962061417 | PASS |
| LOCAL-10/evidence/adapter_probe.py | fd557b7597d226157c357604db541f82cc9e8c70f4ac259d9075171e30d063e7 | PASS |
| LOCAL-10/evidence/adapter_probe.json | cb9442edfa2618403ae3403ed8c9d12813c356e52c5924a73fa7283edfc93e22 | PASS (fail_closed_check=true) |
| LOCAL-10/evidence/fixtures.json | 45b82188cb431d466d0097a7d5a747203e500862b72463e347c13f9c5c8ce08e | PASS |
| LOCAL-10/evidence/pip-freeze.txt | b0f21d2c05080ad2ec286fde7baa3b2fa8c0dd8f2064d858eca48af7754ef885 | env identity |
| LOCAL-10/fixtures/vibrato.wav | 3891b08a6814709ac795d28a62f24ab09eb5c2ebae798408f7f694d55af83fdb | fixture |
| LOCAL-10/fixtures/breathy.wav | 152952679905460ed96e3e71342459a7a672b6e927da8a19bf4f7d14672e28ff | fixture |
| LOCAL-10/fixtures/polyphonic_bleed.wav | 6fd77944e88aafc0159f14c9dc8202cb7c1da1f6265388cb0d4a8b384e6b50bd | fixture |
| LOCAL-10/fixtures/octave_trap.wav | 896334e0cd8800c8f5d1dce80e81bd3619da275bab4b697c43cc8167236671b6 | fixture |
| LOCAL-10/fixtures/burmese_standin.wav | 702b52471494a02cddf29e7414e1c32c46a1198548508ba43d2458d7533d26bb | fixture (SYNTHETIC stand-in) |
| LOCAL-10/checkpoints/full.pth | 133225604dedd2e4005f8bbd1bd0a2ec073ba8b7a6cd31ff6d5edbbfa3539986 | uncommitted (torchcrepe full, 89 MB) |
| LOCAL-10/checkpoints/tiny.pth | d4993eea36ed1a0ad9ac549c740dae5265b049ce72004f00c2f59e01c0be8432 | uncommitted (torchcrepe tiny) |
| LOCAL-10/checkpoints/basic_pitch_nmp/saved_model.pb | eaa25c91c431c91100c416a2c018663f4c635f28fa19529c4ff5e14c18aa29c9 | uncommitted (basic-pitch nmp) |

Note: `LOCAL-10/cleanenv/` is an isolated throwaway virtualenv, intentionally not
itemized; identity captured by `pip-freeze.txt` above.

## LOCAL-14 — AI Runtime live integration smoke (PASS)

Live backend: DeepSeek Anthropic-compatible endpoint
(`https://api.deepseek.com/anthropic/v1/messages`), auth via `DEEPSEEK_API_KEY`
from the environment (value never written to any artifact; transcripts store
`x-api-key: ***REDACTED***`; byte-scan of all LOCAL-14 files found no key).
Wiring: an evidence-local stdlib-urllib adapter (no provider SDK, no
routing/fallback/critic/judge/consensus) implements
`audio_harness.ai_runtime.AIExecutionPort` and is injected into
`audio_production.AIRuntimePlanner`. Zero product code / dependency changes
(`git diff HEAD -- pyproject.toml uv.lock packages apps` empty).

Checklist (all PASS): (1) `audio.production.plan` issued as a structured
`HarnessOperationRequest` through the port; (2) no model name in the port
request (model requested runtime-side as `deepseek-chat`; the server itself
resolved and served `deepseek-v4-flash`, proving model choice stays on the
runtime side); (3) `ai_runtime_operation_id` `86027fd9-0b27-4900-8c6e-64e7f2ec7328`
echoed from the live response id; (4) all returned steps are registry-validated
ids (`audio.effect.highpass/gain/compressor.ffmpeg`); (5) invented
`audio.quantum.hologram` -> `CapabilityNotRegistered`; (6) disallowed
(registered-but-not-requested) `audio.analysis.essentia` -> ValueError
"AI Runtime selected disallowed capability"; (7) operation -> runtime op id ->
steps trace recorded in `live-summary.json`; (8) no AI-provider SDK added.
Live timings: valid 1282.6 ms (299/121 tokens), invented 1228.1 ms (300/90),
disallowed 1076.1 ms (299/59); zero 5xx retries. Offline: port + production
contract suites 57 passed, exit 0.

| Artifact | sha256 | Verdict |
| --- | --- | --- |
| LOCAL-14.json | 46ba073c6c99accf317c8c81e6f71d47fec28e7e63dbd38be3ba46ff8da9f44e | PASS |
| LOCAL-14.log | 0c87979cccccf1aeb0d4a0fe6cf4ba7f00f4ccb546ae9f8401974322fd7fa9dc | PASS (exit 0) |
| LOCAL-14/live_smoke.py | 12f0e036607732f4937d85fcabcf5fc1346e44fc8f744642496b3e64c2738818 | PASS |
| LOCAL-14/live-summary.json | 99e3e7db56c0a78ba1d0add44b9ea34c3380474b0ed4487c0dbc7888326f0d4f | PASS |
| LOCAL-14/transcripts/valid-attempt1.json | 50ed48b2fc4cd7db11122dda446505aa181260bea7d1f9e8e171c0fbac189d23 | PASS (HTTP 200, redacted) |
| LOCAL-14/transcripts/invented-attempt1.json | 93e7e762091feaf84874e3c77a2ce2770e09a8595db451e5a8308af70e17eb5c | PASS (HTTP 200, redacted) |
| LOCAL-14/transcripts/disallowed-attempt1.json | 1eba61e9211310e10fcc7875254d44f837908c22d0382d34974fabb9b4dcd24b | PASS (HTTP 200, redacted) |

## LOCAL-13 — GPU/Torch matrix (DONE / PASS with recorded hardware gap)

CPU axis measured in an isolated cleanenv (py3.12.14, torch 2.4.1+cpu wheel
sha256 3a570e5c...19e97, torchaudio 2.4.1+cpu 0aacd20a...6896, 8 threads):
`audio.resample.torchaudio` executes on declared CPU device — RTF 0.001-0.004
(5s mono 0.020s, 60s mono 0.040-0.057s), peak_wset ~196 MB, bit-deterministic
x3 for all 6 scenario/rate combinations; seeded torch.Generator reproducible.
CUDA / ROCm / MPS axes honestly BLOCKED-absent-hardware (torch.cuda false,
nvidia-smi & rocm-smi absent from PATH, mps false on Windows). Gate "GPU
absence never causes silent algorithm substitution" PASS: blocked torch ->
missing_dependency + ImportError with zero output written; unknown id ->
KeyError; and in a real torch-free venv (cleanenv-notorch) the default catalog
boots (25 rows, torch never enters sys.modules) with all torch rows
missing_dependency — torch is not a default startup prerequisite.

| Artifact | sha256 | Verdict |
| --- | --- | --- |
| LOCAL-13.json | 8c093cb51f1a2617b779292727ce85938fdfc685708989c57239f74a74df766b | PASS |
| LOCAL-13.log | 8da65d700541a7eec3ec1a94b152ec59af225fac0613c4debb780f88edefe871 | transcript (exit 0 both commands) |
| LOCAL-13/run_local13.py | 0dcb98d1dd2538bec13171fd84a261ebe6c4973c1708ba4d7be40c97322f631c | validation harness |
| LOCAL-13/evidence/results.json | 4a2786bf919fdc0ecf0dcd499ece11203fc729171fc27e41c4c4771ade60b6a1 | PASS (gate_pass=true) |
| LOCAL-13/evidence/boot_notorch.py | 7d80367b2c2b8e5dcdedd826117f967665b8300f30ba9fd47bca6464ffd0b853 | PASS |
| LOCAL-13/evidence/boot_notorch.json | 72bfc87999287a81241b9e65498abd26ef04a5db76ba6223d1d8115d461846f5 | PASS (non_default_startup_proof=true) |
| LOCAL-13/evidence/wheel-hashes.txt | 4133393992d0adecbe0907f2a84101e5c0411b2b5009901dacdfd5ff0bdb5ef2 | env identity |
| LOCAL-13/evidence/pip-freeze-torch.txt | 16b938884e28383aa4d8dbbd851674334fa5c170392de67fd9c659593ef14870 | env identity |
| LOCAL-13/evidence/pip-freeze-notorch.txt | d9f927c8819c9790aed3b896a7b7d66f6b25b38a9fd48de4e92542ac54432872 | env identity |
| LOCAL-13/fixtures/mono5.wav | eec7077e09a0014deb83ae1506880322fd3f66915bd62ed918122964032f13d0 | synthetic fixture |
| LOCAL-13/fixtures/stereo5.wav | 8ecb79e8dc299009a881f1110dfe151976cb10d96cad98e2ee8007888944f59c | synthetic fixture |
| LOCAL-13/fixtures/mono60.wav | 482601cc487133deae0330c1af398be67658e2ea488bdfb840cd67881fd36371 | synthetic fixture |

Note: `LOCAL-13/cleanenv/` and `LOCAL-13/cleanenv-notorch/` are isolated
throwaway virtualenvs, intentionally not itemized; identity captured by the
freeze files and wheel hashes above. `LOCAL-13/out/` holds run outputs
(redundant with recorded sha256 values; uncommitted).

## LOCAL-11 — Music structure provider benchmark (DONE / PASS_WITH_BLOCKED_PROVIDER; music.structure.allin1 stays MISSING_DEPENDENCY)

Named provider all-in-one (allin1==1.1.0, MIT code, checkpoints never downloaded
so no model hashes exist) is BLOCKED on Windows with the verbatim failure chain
in LOCAL-11/logs/: madmom 0.16.1 is an undeclared dep (no Windows wheel; sdist
needs undeclared Cython; runtime needs py<=3.9 + numpy<1.24; models are CC
BY-NC-SA), and natten has no working Windows build (0.21.7 compiles under MSVC
but removed the natten2dqkrpb API allin1 imports; 0.14.6 with the old API fails
to compile under MSVC — gcc-only '-O3' passed to cl.exe, exit 2; upstream
metadata declares natten only for platform_system == 'Darwin').  No silent
substitution by a different neural model.  Task-file-allowed maintained
alternative validated instead: librosa==0.11.0 (ISC) model-free reference
segmentation (MFCC+chroma cosine-distance novelty + rule peak-picking) on 4
synthetic fixtures with known GT boundaries (seed 20260913): blocks_chords
HitRate@0.5s 1.0 MAD 0.05 s; subtle_timbre 1.0 / 0.08 s; repeating_abac 0.4@0.5s
but recall 1.0@3s (extra in-A boundary); gradual_drift (intentionally diffuse
3 s crossfades) 0.0@0.5s, recall 1.0@3s.  RTF ~0.01, bit-deterministic x3
(boundaries + novelty arrays).  Unknown structure capability -> KeyError; blocked
allin1 -> missing_dependency; models.execute -> RuntimeError; no auto-promotion,
no production binding.  Env: cleanenv39 py3.9.25 (madmom legacy requirement),
numpy 1.23.5, OMP/MKL threads=8, CPU-only; adapter probe ran on cleanenv
py3.11.16 (repo packages need dataclass slots, py>=3.10).

| Artifact | sha256 | Verdict |
| --- | --- | --- |
| LOCAL-11.json | afb6f8b6862a316daa512b8d9b12a1b6bcb80c90aa1a685a867f15831d20066c | PASS_WITH_BLOCKED_PROVIDER |
| LOCAL-11.log | 5468c82e7c965b0daa1a341cea022af092a3909d22487c88fc948c9676b2fc0a | PASS (run exit 0; verbatim blocked-provider chain) |
| LOCAL-11/run_local11.py | ad33fba22b13e867c3febaf6564b07e0e2eebc11b6d29a0d24fa5a47d209f720 | PASS |
| LOCAL-11/evidence/results.json | 9c209ee1c1d743509cb29b78188a917a302b627693f3b4754b14469eb5a3aa69 | PASS |
| LOCAL-11/evidence/adapter_probe.py | d07a9894784525f92dba5f71052edac54292fd7071a8650bf58f26b998400b79 | PASS |
| LOCAL-11/evidence/adapter_probe.json | 4a6540430344b94457434e9c61b389c6ce66704f5f66f69a9fa1fdeee10a6bda | PASS (fail_closed_check=true) |
| LOCAL-11/evidence/fixtures.json | b5fad6284ac2169a8aa2f3894f4ddc932265efa2f1569f5f010c6de3d9148b61 | PASS |
| LOCAL-11/evidence/pip-freeze.txt | 51134f968f3463029e1863504fcb472ac5574a0de6d75da8b4b04bbbfbb19387 | env identity (cleanenv39) |
| LOCAL-11/evidence/pip-freeze-cleanenv311.txt | cfd1a36a7eda7b5163f09b57a6af3e19f66185bb968869d52406a9f43024a8b3 | env identity (probe env) |
| LOCAL-11/fixtures/blocks_chords.wav | e5d4be2c3c09411c0a012f318aa7b6a25d59ea1d49dddc6a7557a288a5dc0690 | fixture |
| LOCAL-11/fixtures/repeating_abac.wav | ee1df00863bade01ea608437263cf43e61b2ca8cd06060c6fb450bf7f932b836 | fixture |
| LOCAL-11/fixtures/subtle_timbre.wav | 6d4ccce7eb5c799b962282fad360f848673b1ddfa844264b5228de5eb388c821 | fixture |
| LOCAL-11/fixtures/gradual_drift.wav | 6bc5780076c90388cd4f462fa1acd0ea2d195d5aa069dfd645afde9a136985dd | fixture (intentionally diffuse boundaries) |
| LOCAL-11/logs/allin1_install.txt | 69bdadaafa05b8fa7665d784dc66f4f654c9d942ad91759cf9b1bcfc1e00a26b | allin1 blocked-provider evidence |
| LOCAL-11/logs/madmom_install.txt | ecc92203e44e7cfd6b85586668af40ca6a585019b0004dbd5058bd9d9f88b7db | allin1 blocked-provider evidence |
| LOCAL-11/logs/natten014.txt | 9d214daf082df8c09f6b441aa3c45d82a5b3455342148384c6f19083b5e31278 | allin1 blocked-provider evidence (MSVC exit 2) |
| LOCAL-11/logs/natten_import.txt | 5d353f8c1d0e20db49745cbfac0faed5cd271cc17576a59ffff47624de466199 | allin1 blocked-provider evidence (API mismatch) |

Note: `LOCAL-11/cleanenv/` and `LOCAL-11/cleanenv39/` are isolated throwaway
virtualenvs, intentionally not itemized; identity captured by the freeze files
above.  Remaining logs/*.txt hashes listed in LOCAL-11.json artifacts.

## LOCAL-04 — PostgreSQL optional backend (DONE / PASS)

Recovery run (prior agent timed out mid-step3; prior steps 0-2b reused after
re-verification). Shared instance reused: container `postgres-18`
(`postgres:18`, PostgreSQL 18.6, `localhost:15432`), disposable database
`audio_platform_local04`, alembic head `0021_standalone_job_runtime`; no new
container started. Driver: psycopg 3.3.4 installed into the repo .venv for the
PG gates only, `AUDIO_PLATFORM_TEST_DATABASE_URL` /
`AUDIO_PLATFORM_P003_TEST_DATABASE_URL` set only for those runs. Gates:
integration module 10/10 (migrations to head, canonical schema no-drift, FK +
CHECK enforcement, UoW concurrent rollback isolation, upload CAS, claim race
exactly-one-winner, stale-running reconciliation, durable pending job,
no-Redis contract); 27-item parity run (integration + `test_postgres_constraints`
+ `test_postgres_indexes` + `test_harness_persistence_postgres`) 27/27 in
494.26s — Harness persistence proven at the database level (identity-column
immutability trigger 0019, write-once snapshots, append-only alias audit log
0020, composite FK blocking cross-package aliases, alias CAS across two real
connections, content-hash uniqueness); scenario harness `run_local04.py`
10/10 (same-semantics flows cross-checked against a scratch SQLite DB,
Harness eval/performer/order persistence, 4-thread concurrent claim, worker
reconciliation, teardown zero rows). SQLite-default independence: with no env
vars both PG modules skip (16 skipped) and `load_settings().database_url` is
`sqlite:///./runtime/internal-app.sqlite3` (`s3_endpoint_url=None`). Venv
restored afterwards: `uv sync --locked --group dev` removed psycopg/
psycopg-binary/tzdata (`import psycopg` -> ModuleNotFoundError),
pyproject.toml/uv.lock clean; sanity `rtk uv run pytest -q` = 969 passed /
27 skipped / 0 failed in 84.67s (969 vs the 968 remembered from LOCAL-01:
LOCAL-02 commit b172532 touched tests/ before this recovery; this task changed
no source or test files); `uv run ruff check .` clean.

Recovery root cause: shared container restart — clean stop 18:12:35Z, start
18:12:48Z, ready 18:14:39Z after ~104s startup fsync; the dead port-forward
window produced `psycopg.errors.ConnectionTimeout` (both ::1 and 127.0.0.1)
in the module-fixture alembic subprocess (faulthandler traceback,
step3c) and explains the prior run's truncated `....F.` and the first
recovery attempt's timeout-kill. Classified environment, not product: the
previously-failing `test_uow_concurrent_rollback_does_not_bleed_across_postgresql`
passed in both recovery runs. Findings recorded (no product source changed):
F-LOCAL-04-1 (medium, product-divergence): `create_performer_task` /
`create_performance_order` idempotent re-create raises
`InternalError(InFailedSqlTransaction)` on PostgreSQL — the failed-INSERT
fallback re-SELECTs on the same aborted transaction; idempotent on SQLite
(both sides verified). DB end state: `audio_platform_local04` retained at
0021 head, zero validation rows remaining (append-only `track_versions`
cleanup via `session_replication_role=replica` in the disposable DB only),
5 `harness_packages` `pg.*` rows retained by design; container healthy, left
running.

| Artifact | sha256 | Verdict |
| --- | --- | --- |
| LOCAL-04.json | 95f4bb676eba78ce3f4ac86b50a7a3b34bbb46d32f940086ebd22b805266f061 | PASS (recovered; findings recorded) |
| LOCAL-04.log | 7007bfe0a38d4a61244c2869d043502895f964bcb7b4cec09ecf77560428a1e6 | transcript (all gates + infra incident, exit codes) |
| LOCAL-04/run_local04.py | 2a85e5bddb25d2daeedfa06cb993ebd39a98024c033ade2e3a0ae0dafedd76b2 | scenario harness (10/10 PASS, exit 0) |
| LOCAL-04/evidence/step0-psycopg-install.txt | cc86be6eff58731925237ef8350a6d4ae38b811cc3736cd30583e9a24219644d | prior agent env identity (psycopg 3.3.4) |
| LOCAL-04/evidence/step1-connectivity-create-db.txt | 257585ca61c5331568956aff88c81dcd381d8a6cc33086242854afd5dd3c5104 | prior agent connectivity + server identity |
| LOCAL-04/evidence/step1b-create-db.txt | 489586e669352aa864db1f335d83ed65602f8a3b5bf50fa228258f1fe03dda49 | database audio_platform_local04 created |
| LOCAL-04/evidence/step2-alembic-upgrade-head.txt | c738edc57f230be3f0979d8566e8c1412cbfde437af4b063bb056cc7b2289ae5 | PASS (0021 head, 131.55s) |
| LOCAL-04/evidence/step2b-alembic-current.txt | 1f8645b10d2b0e9b996f08a506e7830012e0e94580af687e6f0ba02a5ea2048d | PASS (current = 0021 head) |
| LOCAL-04/evidence/step3-pytest-pg.txt | 3e71c6eca0d6e11874e4dc5241d227ae39bafd7ad284047301ba8da0d90bdc4d | prior agent truncated output (....F., killed) |
| LOCAL-04/evidence/step3b-pytest-pg-recovery.txt | 207f575e7285182d017d886fcde20b4680af2d7fc4c597d5badd29efbda7ca01 | first recovery attempt (exit 124 during infra outage) |
| LOCAL-04/evidence/step3c-single-test3.txt | 44e73a05d373e1a36a157fb7e2f981dfb9d82d37b103c8e46a3a9e8084ef07e7 | faulthandler probe: ConnectionTimeout root cause |
| LOCAL-04/evidence/step3d-pytest-pg-full.txt | 0d6683781f2409fcb9ee17ea9a6bbdd5f4b65357d051221e01beefc473be6751 | PASS (integration 10/10) |
| LOCAL-04/evidence/step4-pg-all-modules.txt | 5bb55c27b43a8819ad339b4dc5182ea2781b509a6f3f35127d1d6a7ec34e6cc2 | PASS (27/27 in 494.26s, exit 0) |
| LOCAL-04/evidence/step5-scenario-harness.txt | b487025c5d42120cac5d21d1a9335c9896af42daffb649b66f0119599d951d20 | PASS (10/10 steps, exit 0) |
| LOCAL-04/evidence/step6-sqlite-default-independence.txt | 56b38faa50f151fcd00ca91ea4e0c767895acb0ef0d2c693ce2822dbf4aef2f2 | PASS (16 skipped; default sqlite) |
| LOCAL-04/evidence/step7-uv-sync-restore.txt | 153d20bf6a288e0888dde6d80f64cef5f1eca434a9cd2c4efbadf3cec910b228 | locked venv restored (psycopg removed) |
| LOCAL-04/evidence/step8-full-suite-sanity.txt | a6b180e8eefeb7bd009366ea189fa0cec1f427a30680f2e723223d63016d881b | PASS (969 passed / 0 failed, 84.67s) |
| LOCAL-04/evidence/step8b-ruff.txt | 82b3e6a6c090a57601d22943bd23fca9218d1031dbe5a7b754092f9a156b4f18 | PASS (ruff check clean) |

## LOCAL-15 — Professional audio calibration & expert evidence (DONE automated phase / BLOCKED_ON_HUMAN_EVAL)

Held-out REAL corpus of 11 license-verified archive.org recordings (6 LibriVox
speech PD-mark, 2 music CC-BY-4.0, 3 CC-BY-SA-3.0; licenseurl quoted verbatim per
item in corpus/corpus.json, sha256 per file) plus 5 CLEARLY LABELLED derived
items (documented ffmpeg defect injections: hard-clip, DC-offset, white-noise
mix, corrupt truncation; and one loudnorm-derived already-compliant no-op
probe). Wikimedia upload endpoints were unreachable from this network
(verified timeouts); archive.org metadata licensing was used instead. Corpus
audio files are intentionally uncommitted; hashes recorded.

Production stack driven end-to-end (LOCAL-07 cleanenv interpreter +
repo package src): canonicalisation via `audio.transform.ffmpeg`
(48 kHz/pcm_s24le), typed planning via `audio_production.DeterministicPlanner`
/ `AIRuntimePlanner`, capability registry via `audio_providers.default_registry`
(17 available / 25 registered), execution via `CapabilityExecutor`.

Results across 13 workflow runs covering all 5 workflows: 0 invalid actions,
0 unnecessary actions, 8 correct NO_ACTION decisions (incl. MS-03
already-compliant mastering no-op and AR-01 real-archive noise assessed as
not warranting repair), 12/13 evidence-complete DecisionPackets (AR-03
correctly blocked on corrupt input), 4 A/B render pairs with real measurement
deltas (mastering to -14.0 LUFS / TP -1.2 dBTP; DC 0.12 -> 1.5e-5 via 10 Hz
highpass; spectral-gate noise reduction), 0 human interventions during the
run. Fail-closed probes all REJECTED as designed: essentia license_gated,
demucs/torchcrepe/allin1 missing_dependency/requires_model, unknown id
CapabilityNotRegistered; AI-port contract rejected an uppercase operation_id
on first attempt. Live DeepSeek planning (evidence-local curl adapter over
AIExecutionPort, key redacted): 2 successful plans, ~1.1-1.2 s, 205+~300/102+~90
tokens.

Verdict BLOCKED_ON_HUMAN_EVAL: the task gate requires an engineer/musician
scorecard and states automated tests do not replace listening evaluation; no
human listener was available in this autonomous session, so all human columns
(A/B preference, listening notes, engineer sign-off) in SCORECARD.md remain
PENDING. Nothing above claims a listening judgment.

| artifact | sha256 | note |
|---|---|---|
| LOCAL-15/LOCAL-15.json | e30bc48f1e1baf3800505024d7d687c0edc5fa18f904412cd62c0780dc10b4a2 | evidence record (BLOCKED_ON_HUMAN_EVAL) |
| LOCAL-15/LOCAL-15.log | 40b7a5302f282eff96a6d7f15490c8821340415728b50607516f1876a6ce0491 | run log (exit 0) |
| LOCAL-15/SCORECARD.md | 0813a20492b1e326b6d9cb237411ef7e400857724fce10c96ddbd9aaab8f8478 | human scorecard (human cols PENDING) |
| LOCAL-15/local15-summary.json | 00237118fc285abd508f1e3296f5774f2f600e16e4d0d3ba7d4921aaf0ced9bb | full measured metrics |
| LOCAL-15/corpus/corpus.json | fa6a7d5adf6d108a5202122526bc314f8541d0298754db3b5dd9ec5a69a233b7 | corpus provenance/licenses/hashes |

## LOCAL-16 — Final local closeout (DONE / PASS)

All 11 closeout gates exit 0 (run 20260912-2340, base HEAD 3526fe1):
`uv lock --check`; `uv sync --locked --group dev`; `ruff check .`; `ruff format --check .`
(650 files); `pyright packages verticals tools apps` (0 errors); full pytest
**969 passed / 0 failed / 27 skipped** (84.97s; 27 vs LOCAL-01's 28 skips — one
conditionally-skipped test varies with optional browser-group env, consistent with
LOCAL-04's 969/27/0 sanity run); `pnpm install --frozen-lockfile`; vitest 8 files /
63 tests passed; `pnpm build`; `api:check` (client in sync); fresh-SQLite
`alembic upgrade head` to `0021_standalone_job_runtime`. Optional PG/S3 re-verify
not mandated by tasks/LOCAL-16.md — LOCAL-04/05 evidence stands.

**Evidence archive** (frozen before Hidden Validation):
`runtime/v1.6-local-evidence/audio-platform-v1.6.0-local-evidence-20260912-2340.tar.xz`
sha256 `e9bc0a15beb233a25cc81d233ff541932c6ee27162c57a573e13338cd8cfc6f3`
(1.1 MB; exclusions listed in the ARCHIVE-MANIFEST.txt inside the archive:
cleanenv venvs, model checkpoints, fixture/corpus/rendered audio — all hash-recorded
in this index).

| Artifact | sha256 | Verdict |
| --- | --- | --- |
| LOCAL-16.json | 1349adc5b34c7f410cff83d3c230eb6eca63e1dcfa34c755c6ee3cf5ca59aabd | PASS |
| LOCAL-16.log | 93d7914aff9dd15f4e35578b409cc21203d75da4119e64e668a2d9e016861576 | transcript |
| LOCAL-16/evidence/gate01-uv-lock-check.txt | b2b2738cc66da219fedbc622b3d307e27e6e7df22daf0146262fb76ad6a50d22 | PASS |
| LOCAL-16/evidence/gate02-uv-sync.txt | 5e3381b793a5b6478a2790cacbcee9beb8d6edcd101ff57976f07f9f91364067 | PASS |
| LOCAL-16/evidence/gate03-ruff-check.txt | 82b3e6a6c090a57601d22943bd23fca9218d1031dbe5a7b754092f9a156b4f18 | PASS |
| LOCAL-16/evidence/gate04-ruff-format-check.txt | 927ca86a3e01ce167dbc0e69796d40b2b12263e3ab1587c6d79a1123cb34d892 | PASS |
| LOCAL-16/evidence/gate05-pyright.txt | 409bc8d9797bc7e7def87688b2db69573b00762f489cbd34c52af51c1a293815 | PASS (0 errors) |
| LOCAL-16/evidence/gate06-pytest.txt | 2a73a372f081ac39de933cbf1322a055d51b5fa8eb15619e5983487c8b73a74e | PASS (969/0/27) |
| LOCAL-16/evidence/gate07-pnpm-install.txt | f014fc337876f983a9cecd7fd76bb70c34f385d79a38097d213840ea894a371c | PASS |
| LOCAL-16/evidence/gate08-vitest.txt | 9cb478b797b474f7a60ce5e7f010def6581817d823787e17bf53e1512f23a140 | PASS (63/63) |
| LOCAL-16/evidence/gate09-build.txt | b492f9f7753e40d108ab578dfbe0a392a5a7b2dad26f2bded60a17e542ff5053 | PASS |
| LOCAL-16/evidence/gate10-api-check.txt | 10a211c32fb40b032004e3ae89852e784ed128c0378ca41034c62d4e314245b2 | PASS |
| LOCAL-16/evidence/gate11-alembic-fresh-sqlite.txt | d36dacf5d24a2d720761280990795ca62b4f8dfe77ef907264a912015bb95177 | PASS (0021 head) |
| ARCHIVE-MANIFEST.txt | f57efd3fb99dca398ac932f8451f187c02caa93268bdf9f6fd0cc70ba4bd5882 | archive exclusion list |

## Hidden Validation (Phase 3, run 20260912-2340)

Pack `audio-platform-v1.6.0-hidden-validation-pack.tar.xz` — manifest sha256
`948e86e42c1416c9b87888e8638c7b306f86e283dff3b37c42ad815fae0fdde0`; all fixture hashes
verified against the archive manifest before running; pack executed unmodified via its own
runner against frozen HEAD `776e689372c88ec4ff6251893c74a0d9f354c3cf`. Final verdict
(verbatim from the pack's `summary.json`): `"pytest_exit": 0, "migration_exit": 0,
"result": "PASS"` — `22 passed in 3.70s` (0 skipped), `HV-MIG-001 PASS`. No production code
changes were needed; the single intermediate FAIL was environment-only (system Python
resolved instead of the project venv; msys `/c`/`/tmp` path forms not openable by native
Windows Python).

| Artifact | sha256 | Verdict |
| --- | --- | --- |
| HIDDEN-VALIDATION/HIDDEN-VALIDATION.md | (this summary) | PASS |
| HIDDEN-VALIDATION/summary.json | 9f5fbd4b041c25d61e6d91c0a2c46ba8e7656952196b2c9c53c22d03a7ad0d55 | result: PASS |
| HIDDEN-VALIDATION/pytest.log | 9543e52499ce179bb656ff060ce7d739f48be833ff67323a017b0be4f7a9f806 | 22 passed, 0 skipped |
| HIDDEN-VALIDATION/migration.log | 37ef513fd2bc52d816219161eabdf063a14249e16aaf77948e42b6d71fa2b15b | HV-MIG-001 PASS |
| HIDDEN-VALIDATION/environment.txt | 3c8a5afbfbfaf747ce2346d0a112e3d837cd188a25ac3d95535d45fd24909eea | runner environment record |
| HIDDEN-VALIDATION/audio-platform-v1.6-hidden-validation-20260913-052704.tar.gz | 174a1ea8884d9742e985c8b141da7cd8408c48eb29caf00db261c82ae4cb47ff | pack's own result report |

## FINAL-REGRESSION — post-hidden final regression touch-up (DONE / PASS)

Frontend quartet re-run at pre-closeout HEAD `a303048` (it had not been re-executed since
LOCAL-16); supplementary ruff pair + full pytest re-run archived to pin the post-hidden numbers.
All gates exit 0; the single first-run pytest failure
(`test_harness_alias_pinning.py::test_concurrent_moves_have_exactly_one_winner`) is a
toolchain/timing flake — passed isolated in 0.11 s, full-suite re-run green
973 passed / 0 failed / 23 skipped (matches the post-hidden re-verification exactly). No
product change made or needed. Summary: `FINAL-REGRESSION.json` (`"result": "PASS"`).

| Artifact | sha256 | Verdict |
| --- | --- | --- |
| FINAL-REGRESSION.json | 378bd16ca5cee448cec58a71a17c90e10406a7682bbe0dc47f2dae255dc4128d | PASS |
| FINAL-REGRESSION/evidence/gate1-install.log | c56080fe9771aeff4267dbaea53bd81801a3bfd84918627b847f82e139c4b798 | PASS |
| FINAL-REGRESSION/evidence/gate2-test.log | d84bf6b7416baa845ac6e6cd8c1c204571f3e4b7d2ac5c25da2d31c3e8e13427 | PASS (63/63) |
| FINAL-REGRESSION/evidence/gate3-build.log | 6dc3612c9641a6a0367d8dc8d3bb9f4107c95d114914417057756f16f5785d04 | PASS |
| FINAL-REGRESSION/evidence/gate4-apicheck.log | e469a1f1ecb5b47fafc8e54cdfe8b1d5775d8d3e9467cb4a655ec81391f157b7 | PASS (no drift) |
| FINAL-REGRESSION/evidence/gate5-ruff.txt | 84191c67dae6119fe66131812ffb106f8553ce11d38421ae4458b3f4f6717643 | PASS (check + format clean) |
| FINAL-REGRESSION/evidence/gate6-pytest.txt | 5c3145256eaedb0eb2d10ee907913ed9a9c1983f668b4ea168fb962269809dcc | 972/1/23 — flake-classified |
| FINAL-REGRESSION/evidence/gate6b-pytest-isolated-rerun.txt | 32c96487ddb738e4e188072975f99f9a81ce36c5902059704cd2e86061b12f7f | PASS (flake proof, 0.11 s) |
| FINAL-REGRESSION/evidence/gate6c-pytest-rerun.txt | 0b4768a284c9e11597aa2640dd5f0ae223bfc072cd707489eaf903a8e2e548b6 | PASS (973/0/23) |

## POSTFREEZE-TRUNCATION — LOCAL-07 fail-open closure (post-freeze change, base HEAD `008fde3`)

Content commit: `40730c7` — Hidden Validation run 3 (recorded below) executed at exactly this
committed state. The final branch HEAD is the immediate docs-only follow-up commit recording this
line (self-reference prevents embedding its own SHA); verify with `git log -2 --oneline`.

Provider read paths fail closed on truncated audio (`AudioTruncationError`); valid
WAV/FLAC/MP3/OGG loading preserved. Design + gate numbers: "Post-freeze change — truncation
fail-closed (LOCAL-07 finding)" in `VALIDATION_REPORT-20260912-2340.md`. Gates: ruff clean,
pyright 0 errors, pytest 991 passed / 0 failed / 29 skipped (dev venv carries the optional
numpy/scipy/soundfile/soxr extra stack, not in uv.lock — recorded via pip-freeze-after.txt).
Hidden Validation run 3 at the post-freeze source state: `{"pytest_exit":0,"migration_exit":0,"result":"PASS"}`.

Base path: `runtime/v1.6-local-evidence/20260912-2340/POSTFREEZE-TRUNCATION/evidence/`

| Artifact | sha256 | Verdict |
| --- | --- | --- |
| behavior-matrix.json | 82d524157083bce0423ff17baa2d557d082e6db44a7ed7f0de6145a61f05a5d4 | pre-fix fail-open measurements (WAV/AIFF clamped counts, MP3 mismatch, ffmpeg exit 0) |
| behavior-matrix-extended.json | 13bdcfec76cbed46b90f11ac85fbb6c1f60a9c36896765e9a3c71f834c9f3964 | tolerance design measurements (valid no-Xing MP3 +0.49% vs truncated −5.5%) |
| postfreeze-matrix.json | b9ef33cc58cf324e865de32469e3a58ec219d21936dd1d3b30e93ecdc3e45680 | full-stack provider-layer closure matrix — verdict CLOSED |
| postfreeze-matrix-run.log | dc8e1069a142537a839cccf9bcf823fe9b77d618de633b58b3eba68cde1b8dfe | cleanenv run transcript (9 capabilities x truncated/valid WAV/FLAC/MP3/OGG) |
| gate-ruff.txt | 8600656eab2f584aef8128d6a4ecc79de91eaa7cc226597de39e103badb1f926 | PASS (check + format clean) |
| gate-pyright.txt | 409bc8d9797bc7e7def87688b2db69573b00762f489cbd34c52af51c1a293815 | PASS (0 errors) |
| gate-pytest.txt | 0b799d2b34aa6bafb8bb276b4d94736859c5cc061d4464f9e925a30cc9b26ce6 | PASS (991/0/29) |
| pip-freeze-after.txt | 979148dae27c4d482de3e68ccd534d3918780ef25a6feb720269fc197c8cfa8f | no dependency drift (uv.lock untouched) |
| measure_behavior.py | 93b6bfcefbd0b9104b81d43b470a47a8f6c7961757e4f2192538c0e70bfcad32 | harness (deterministic fixtures) |
| measure_extended.py | 7167185cc493232f5c1108ec0748af2a1de8028fae71c1b1d1574e796e6f1ac5 | harness (near-end/estimator/AIFF/ffprobe) |
| run_postfreeze_matrix.py | afe7093d5dc744ed92892edd9514c28794c082c4c91e8c2c7d244a9275d90dbd | harness (LOCAL-07 cleanenv, provider layer) |
| hidden-run3/summary.json | 9f5fbd4b041c25d61e6d91c0a2c46ba8e7656952196b2c9c53c22d03a7ad0d55 | result: PASS |
| hidden-run3/pytest.log | f37625bd53e90389ac9b5439574bc9918f46cf1e08a68935e0af3a2cfbeb7548 | 22 passed, 0 skipped |
| hidden-run3/migration.log | 37ef513fd2bc52d816219161eabdf063a14249e16aaf77948e42b6d71fa2b15b | HV-MIG-001 PASS |
| hidden-run3/environment.txt | 83fff3dab65e821db3af54dbac1a29c24bda6d15d675a19da28beec9d2b2f013 | runner environment record (HEAD 40730c7) |
| hidden-run3/run3-postfreeze.log | 04fd371f15ac0c1fa4b0f34abbc1132f5c412a8e0310c53c03f7ec99d2b1d342 | full runner transcript (copy; original at C:\Dev\vCode\hidden_validation\audio-platform\v1.6.0\runs\run3-postfreeze.log) |

## POSTFREEZE-NOISEREDUCE — LOCAL-07 noisereduce findings closure (post-freeze change, fix commit `79d29da`)

Capability `audio.repair.spectral_gate`: finite-validation before any artifact write (typed
`AudioNonFiniteError`; silence no longer produces a full-scale NaN-derived PCM file) and
per-channel 1D dispatch for multichannel input (bit-identical to 1D path; 5 s stereo
98.6 GiB MemoryError → 0.39 s / 68.6 MiB, 60 s 1.16 TiB → 4.84 s / 201.9 MiB). Tests:
`tests/test_noisereduce_failclosed.py` (6; real-stack 6/6, skip-cleanly without noisereduce).

| Artifact (under `runtime/v1.6-local-evidence/20260912-2340/`) | sha256 |
| --- | --- |
| `POSTFREEZE-NOISEREDUCE/summary.json` | `efc9a896b2964a51546c1a05c377df120b5addec6d84adc4ee2282602362a314` |
| `POSTFREEZE-NOISEREDUCE/probe_before.py` | `c503dd8bac8aca76541431036cd204c6ddc16f722846bb23de3e99895ed1fbb3` |
| `POSTFREEZE-NOISEREDUCE/probe_before.log` | `504a0f94ea76b4d19dd4b47fbd17804a99672e1e820b87e5f2707cecc2c9b335` |
| `POSTFREEZE-NOISEREDUCE/probe_before2.py` | `08200f53d67fa2c04ad36995b2ec7a16cbcc6e3be39c9b9d66af0364231d67d8` |
| `POSTFREEZE-NOISEREDUCE/probe_before2.log` | `cf0605f42e747330f38dab8afda2a1f6e6eb994f27d16cc15f9e23f9c2084be4` |
| `POSTFREEZE-NOISEREDUCE/measure_after.py` | `62416f539bf6a43220f5f897b29205b05f89a0429143a50a39448343c3732ac9` |
| `POSTFREEZE-NOISEREDUCE/measure_after.json` | `dff0cc346e5b066f17b40cd1078fa7a5afe192da621122079224b0c8f74c9e6e` |
| `POSTFREEZE-NOISEREDUCE/measure_after.log` | `853174d4f38318dbc5b26d21ac370c06ef5d0e250c8d59760dc4146975205fcc` |
| `POSTFREEZE-NOISEREDUCE/after-tests-nr-stack.log` | `632885095faaaab5b5c468d3cbd17170c194180282526fec95087066c1f76c5a` |
| `POSTFREEZE-NOISEREDUCE/repo-ruff.log` | `e3754dc94efefa158b491ba8dc973819e77f036317a20fafd22d5b190d2f0bdc` |
| `POSTFREEZE-NOISEREDUCE/repo-pyright.log` | `409bc8d9797bc7e7def87688b2db69573b00762f489cbd34c52af51c1a293815` |
| `POSTFREEZE-NOISEREDUCE/repo-venv-tests.log` | `daca2c3516d5dd62dbb002b0d4fdc1ec019016a69621fcb90c142278b4d558b1` |
| `POSTFREEZE-NOISEREDUCE/pip-freeze-validation-env.txt` | `a544ca3ab2fb5c16fc57a3979bd5e80cd5c75f88a775a8609c0c56e781c4125a` |
| `POSTFREEZE-NOISEREDUCE/pip-freeze-repo-venv.txt` | `a067998065c8199b49a0a0401ca1bb8a29d6a89cb4a55d40629766ae16b604bd` |
| `POSTFREEZE-NOISEREDUCE/stereo.wav` | `bbe19175c3a9b05c604d99eb022b5e5bba69ce99f0e732197679b25fb8ecb620` |
| `POSTFREEZE-NOISEREDUCE/silence.wav` | `c9ba84de508345da22614a75547389b7f441555724581ca67a99d368c124e6a5` |
| `POSTFREEZE-NOISEREDUCE/old-provider-silence-out.wav` | `b22d946f18e494468967b704425d160a0d160592cbb1a438812f87291e1b5d9f` |
| `POSTFREEZE-NOISEREDUCE/out_1xN.npy` | `1e2ff5f55f81d61c88a42f8989ddbd20bea07d21e784cf13fcdf11f0e4fd4626` |
| `POSTFREEZE-NOISEREDUCE/out_silence_1d.npy` | `bcb4cdbcc4fa43f94ec61edbb234d8688adc88394a586a26e6aad803b3bac385` |

## F-LOCAL-04-1 — PostgreSQL idempotency divergence fix (post-freeze change, fix commit `c1945d7`)

Fresh-connection idempotent re-create fallback in `create_qc_result` / `create_performer_task` /
`create_performance_order` (protected facade surface unchanged; architecture audit PASS).
PG DB used: `audio_platform_fix04` on the shared container (127.0.0.1 binding).

| Artifact (under `runtime/v1.6-local-evidence/20260912-2340/`) | sha256 |
| --- | --- |
| `F-LOCAL-04-1/summary.json` | `b72af797e21e1f218c4768b955b51dfc80cb69d1bcebe2e80a0a463fc163cc99` |
| `F-LOCAL-04-1/evidence/pg-red-before-fix.log` | `5f01dd11c3b0ba06cfa99de4c231c2e5faffd65f0f30b43c4acfde8d090d64e6` |
| `F-LOCAL-04-1/evidence/pg-green-after-fix-new-tests.log` | `039eed189ab1cf060194b4d2e2f03cb6202cf56f02df56fe07f3c37e5257eba2` |
| `F-LOCAL-04-1/evidence/pg-green-full-suite.log` | `10dc80ac0ac0b569aafd47ab634ed84d6331b302157958ba9941a209b93ce7c4` |
| `F-LOCAL-04-1/evidence/pg-green-constraints-indexes-harness.log` | `a63464af1e7533c97936540a66a2184f0b658a0dd04a5b6aa8bc3a5edc3013b4` |
| `F-LOCAL-04-1/evidence/harness-rerun-after-fix.log` | `d87c1c1bee021f0b15c4e833ca1c25f3894bab9344ba15d5ce3e4cdcf70f8b1a` |
| `F-LOCAL-04-1/evidence/harness-rerun-after-fix-2.log` | `b6439eeeef531a59a9a504d4d234abc9d1abc11b0aea5ec237318a4b85fd5f21` |
| `F-LOCAL-04-1/evidence/harness-rerun-after-fix-ipv4.log` | `d835ce9fd57a586ecb704198ae52d97368fbdcb45533086a00b2e981566aca38` |
| `F-LOCAL-04-1/evidence/s5_minrepro.py` | `fe38c3586a085a759332b4fc0a336030a5e6b852780be39c0d75dff9efe282ce` |

## hidden-run4 — Hidden Validation run 4 (post-fix HEAD `c1945d7`)

Runner summary verbatim: `"pytest_exit": 0, "migration_exit": 0, "result": "PASS"` — pytest
`22 passed in 3.61s` (0 skipped), `HV-MIG-001 PASS`, manifest sha256 unchanged
(`948e86e4…fdde0`). Original transcript:
`C:\Dev\vCode\hidden_validation\audio-platform\v1.6.0\runs\run4-postfreeze2.log`.

| Artifact (under `runtime/v1.6-local-evidence/20260912-2340/`) | sha256 | Note |
| --- | --- | --- |
| `HIDDEN-VALIDATION/run4-summary.json` | `9f5fbd4b041c25d61e6d91c0a2c46ba8e7656952196b2c9c53c22d03a7ad0d55` | result PASS |
| `HIDDEN-VALIDATION/run4-pytest.log` | `5a979ba2009d57e488dfe24fa6dbbef2d73ac3f6a965a4a5e6de391482a6db89` | 22 passed, 0 skipped |
| `HIDDEN-VALIDATION/run4-migration.log` | `37ef513fd2bc52d816219161eabdf063a14249e16aaf77948e42b6d71fa2b15b` | HV-MIG-001 PASS |
| `HIDDEN-VALIDATION/run4-environment.txt` | `67bbc2c652f800fd5a31f61172d68dd858380ccc2675d831215970c29aba0861` | runner environment record (HEAD c1945d7) |
| `HIDDEN-VALIDATION/run4-report-20260913-093347.tar.gz` | `0feb81dcf3308335d7f01308b1163e37dbbd3d9458c0af60ad68b8fdea900817` | pack's own result archive |
