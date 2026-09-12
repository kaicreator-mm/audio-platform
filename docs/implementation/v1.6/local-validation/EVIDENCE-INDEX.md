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

## History note

The audit-baseline history rebuild (see LOCAL-01-FIX.json) rewrote commit SHAs.
Old chain preserved on branch `pre-rebuild-backup` (old HEAD 8ad2cf2).
Baseline HEAD recorded for LOCAL-00 (`794b3c0...`) corresponds to `878eb068...`
in the rebuilt chain.
