"""
### Highly variable gene selection for scRNA-seq data.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

from stargazer.assets.scrna import AnnData
from stargazer.tasks.scrna.env import scrna_env
from stargazer.tasks.scrna.steps import store_step


@scrna_env.task
async def select_features(
    adata: AnnData,
    n_top_genes: int = 2000,
    batch_key: str = "",
) -> AnnData:
    """
    Select highly variable genes for dimensionality reduction.

    Annotates .var with highly_variable flags. Downstream tasks use only
    the highly variable subset.

    Args:
        adata: Normalized AnnData asset
        n_top_genes: Number of top highly variable genes to select
        batch_key: Column in .obs to use as batch (empty = no batch correction)

    Returns:
        AnnData asset with HVG annotations in .var

    Reference:
        https://scanpy.readthedocs.io/en/stable/api/generated/scanpy.pp.highly_variable_genes.html
    """
    import scanpy as sc

    ad = sc.read_h5ad(await adata.fetch())

    hvg_kwargs = {"n_top_genes": n_top_genes}
    if batch_key:
        hvg_kwargs["batch_key"] = batch_key
    sc.pp.highly_variable_genes(ad, **hvg_kwargs)

    return await store_step(ad, adata, suffix="features_selected", stage="featured")
