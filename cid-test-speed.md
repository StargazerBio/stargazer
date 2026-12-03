---
title: cid-test-speed
status: done
priority: low
created: 2026-11-01
pr: 193
---

`tests/utils/test_cid.py` spends about 2.4 s of the unit tier generating its 45 MB input. A faster generator changes the bytes, so the CIDs the test pins would have to be recomputed with kubo, the reference implementation they're checked against. Worth it only if the unit tier's time starts to matter. Raised in [[test-consolidation]].

## Implementation

PR: https://github.com/StargazerBio/stargazer/pull/193, commit `8c95029`.

The fixture uses `hashlib.shake_256(b"stargazer-cid-test").digest(ONE_PAST_A_NODE)` to generate all 45,613,057 bytes in one call. Both pinned CIDs were recomputed independently with Kubo 0.43.1. The input length, 175-leaf case and three-level tree case remain covered.

## Verification recipe

1. Run `pixi run pytest tests/utils/test_cid.py --durations=5 -q`.
2. Generate the fixture with the SHAKE-256 expression above and write it to a temporary `past_one_node.bin`.
3. In `ipfs/kubo:v0.43.1`, initialize a temporary repository with `ipfs init --profile=test`, then run `ipfs add -n -Q --cid-version=1 --raw-leaves --chunker=size-262144 --max-file-links=174 /fixtures/past_one_node.bin`; repeat with `--chunker=size-1024`. Mount the fixture directory read-only and run the container with `--network=none` and `--rm`.
4. Compare those results with the two literals in `tests/utils/test_cid.py`. Run `pixi run pre-commit run --all-files`.

## Verification evidence

- Measured pytest fixture setup: 0.63 seconds before, 0.08 seconds after (about 8× faster; approximately 0.55 seconds saved per unit run). The ticket's historical 2.4-second figure was not reproduced.
- Standalone generation, three runs: old 0.566–0.580 seconds; new 0.069–0.071 seconds.
- Kubo 0.43.1 returned `bafybeibtw2zqntgcysnd2xy2gcxwp6wcxsikihus6d5enowoy7bwkau3qm` at 262144-byte chunks and `bafybeihxbazkhrhhnn4fhgaaqr3avdxc4k7i7uvfxio4fbu224xwlb5fiy` at 1024-byte chunks. Reference input SHA-256: `8a24616a958e1ab926f582c6646da7ef1eac179e0fd2d28231deccc4efeb65ac`.
- Both updated CID assertions first failed against the old generator with the expected mismatch; all 13 CID tests then passed with the new generator.
- All pre-commit checks passed, including the complete unit tier, docs build, image-lock checks and lint. No production code changed and no remote services were used.

## Outcome

Shipped as StargazerBio/stargazer#193 (d761a1a2): the CID test fixture generates its 45,613,057 bytes in one SHAKE-256 call and the two pinned tree CIDs are recomputed.

Verified by running Kubo 0.43.1 independently, which produced both pinned CIDs. Both updated assertions failed against the old generator and all 13 CID tests pass with the new one. Fixture setup measured 0.63 s before and 0.08 s after, so the 2.4 s estimate in this ticket was not reproduced. The full pre-commit run passed.

Nothing is left.

Related: [[board]].
