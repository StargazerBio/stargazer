"""Tests for `germline_short_variant_discovery`'s fan-out under a run's action cap."""

import asyncio
import importlib

import pytest

from stargazer.assets import Alignment, Reference, Variants

# The package exports the workflow under its module's name, which hides the
# module from a plain import.
wf = importlib.import_module("stargazer.workflows.germline_short_variant_discovery")


@pytest.fixture
def capped_run(monkeypatch):
    """Stand-in tasks that each hold one of a run's 10 action slots until they return.

    A parent keeps its slot while it waits for its child, as on the cluster.
    """
    slots = asyncio.Semaphore(10)

    async def prepare_reference(build):
        """Return a reference without building anything."""
        return Reference(build=build)

    async def preprocess_sample(build, sample_id):
        """Hold a slot while waiting for a child's."""
        async with slots:
            await asyncio.sleep(0)
            async with slots:
                await asyncio.sleep(0)
            return Alignment(sample_id=sample_id)

    async def haplotype_caller(alignment, ref):
        """Hold a slot, with no child."""
        async with slots:
            return Variants(sample_id=alignment.sample_id)

    async def joint_call_gvcfs(gvcfs, ref, cohort_id):
        """Record which samples reached joint calling."""
        async with slots:
            return Variants(
                sample_id=cohort_id, source_samples=[g.sample_id for g in gvcfs]
            )

    for task in (
        prepare_reference,
        preprocess_sample,
        haplotype_caller,
        joint_call_gvcfs,
    ):
        monkeypatch.setattr(wf, task.__name__, task)
    return slots


async def test_more_samples_than_slots_reach_joint_calling(capped_run):
    """Waiting parents leave slots for their children, so a big cohort finishes."""
    samples = [f"s{i:02d}" for i in range(25)]

    # The workflow's own slot, and one for a workflow that calls it.
    async with capped_run, capped_run:
        cohort = await asyncio.wait_for(
            wf.germline_short_variant_discovery(
                build="GRCh38", sample_ids=samples, cohort_id="cohort"
            ),
            timeout=5,
        )

    assert cohort.source_samples == samples
