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

## History note

The audit-baseline history rebuild (see LOCAL-01-FIX.json) rewrote commit SHAs.
Old chain preserved on branch `pre-rebuild-backup` (old HEAD 8ad2cf2).
Baseline HEAD recorded for LOCAL-00 (`794b3c0...`) corresponds to `878eb068...`
in the rebuilt chain.
