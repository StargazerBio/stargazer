"""
### PCA, neighbor graph, and UMAP dimensionality reduction for scRNA-seq data.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

from stargazer.assets.scrna import AnnData
from stargazer.tasks.scrna.env import scrna_env
from stargazer.tasks.scrna.steps import store_step, use_all_cores


@scrna_env.task
async def reduce_dimensions(
    adata: AnnData,
    n_pcs: int = 50,
    n_neighbors: int = 15,
) -> AnnData:
    """
    Compute PCA, k-nearest neighbor graph, and UMAP embedding.

    Operates on the highly variable gene subset to reduce noise. Embeddings
    are stored in .obsm for downstream clustering and visualization.

    Args:
        adata: AnnData asset with HVG annotations in .var
        n_pcs: Number of principal components to compute
        n_neighbors: Number of neighbors for the kNN graph

    Returns:
        AnnData asset with PCA (.obsm["X_pca"]), neighbors, and UMAP (.obsm["X_umap"])

    Reference:
        https://scanpy.readthedocs.io/en/stable/api/generated/scanpy.pp.pca.html
    """
    import scanpy as sc

    use_all_cores()

    ad = sc.read_h5ad(await adata.fetch())

    sc.tl.pca(ad, n_comps=n_pcs)
    sc.pp.neighbors(ad, n_neighbors=n_neighbors, n_pcs=n_pcs)
    sc.tl.umap(ad)

    return await store_step(ad, adata, suffix="reduced", stage="reduced")
