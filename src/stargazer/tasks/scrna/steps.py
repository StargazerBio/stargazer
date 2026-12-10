"""
### Shared steps for the scRNA tasks.

What every scRNA task ends with, and the scanpy setting two of them share.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

from stargazer.assets.scrna import AnnData
from stargazer.utils import temp_dir


def use_all_cores() -> None:
    """Let scanpy use every core of the pod."""
    import scanpy as sc

    # scanpy defaults to 4 threads, but numba's pool is the pod's CPU count
    # and pynndescent raises when asked for more; -1 means all of them.
    sc.settings.n_jobs = -1


async def store_step(ad, source: AnnData, *, suffix: str, stage: str) -> AnnData:
    """Write an AnnData object to .h5ad and store it as the next step's asset.

    Args:
        ad: The in-memory AnnData result of the task
        source: The AnnData asset the task read; its sample, organism and CID
            carry into the stored asset's provenance
        suffix: File name suffix, giving `{sample_id}_{suffix}.h5ad`
        stage: Pipeline stage recorded on the stored asset

    Returns:
        The stored AnnData asset
    """
    out_path = temp_dir() / f"{source.sample_id}_{suffix}.h5ad"
    ad.write_h5ad(out_path)

    return await AnnData.store(
        out_path,
        sample_id=source.sample_id,
        organism=source.organism,
        source_cid=source.cid,
        n_obs=ad.n_obs,
        n_vars=ad.n_vars,
        stage=stage,
    )
