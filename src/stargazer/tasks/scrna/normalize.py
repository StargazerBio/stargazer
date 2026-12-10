"""
### Normalization and log transformation for scRNA-seq data.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

from stargazer.assets.scrna import AnnData
from stargazer.tasks.scrna.env import scrna_env
from stargazer.tasks.scrna.steps import store_step


@scrna_env.task
async def normalize(adata: AnnData) -> AnnData:
    """
    Normalize counts and apply log1p transformation.

    Stores raw counts in .layers["counts"] before normalization so they
    are available for downstream differential expression analysis.

    Args:
        adata: QC-filtered AnnData asset

    Returns:
        Normalized and log-transformed AnnData asset

    Reference:
        https://scanpy.readthedocs.io/en/stable/api/generated/scanpy.pp.normalize_total.html
    """
    import scanpy as sc

    ad = sc.read_h5ad(await adata.fetch())

    ad.layers["counts"] = ad.X.copy()
    sc.pp.normalize_total(ad)
    sc.pp.log1p(ad)

    return await store_step(ad, adata, suffix="normalized", stage="normalized")
