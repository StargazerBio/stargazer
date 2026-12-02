"""Concurrent reruns of a sample have separate working files."""

import asyncio

from stargazer.tasks.scrna.normalize import normalize


async def test_parallel_runs_of_the_same_sample_keep_separate_outputs(scrna_input):
    import numpy as np
    import scanpy as sc

    inputs = [
        scrna_input(name, "same_sample")
        for name in ("qc_filtered.h5ad", "synthetic_200x500.h5ad")
    ]
    a, b = await asyncio.gather(*(normalize(adata=ad) for ad in inputs))
    assert a.cid != b.cid
    for source, result in zip(inputs, (a, b), strict=True):
        original = sc.read_h5ad(await source.fetch())
        stored = sc.read_h5ad(await result.fetch())
        expected = (
            original.X.toarray() if hasattr(original.X, "toarray") else original.X
        )
        got = stored.layers["counts"]
        got = got.toarray() if hasattr(got, "toarray") else got
        np.testing.assert_array_equal(got, expected)
