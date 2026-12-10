"""
### Order-invariant capped sampling.

`capped_sample()` picks at most `cap` of a list of names by ranking each name's
seeded SHA-256, so the same set of names selects the same members whatever
order they arrive in. It uses the standard library only.

spec: [docs/architecture/types.md](../architecture/types.md)
"""

import hashlib
from collections.abc import Sequence


def capped_sample(names: Sequence[str], cap: int, seed: int) -> list[int]:
    """Indices of at most `cap` names, chosen by seeded hash rank.

    Names rank by the SHA-256 of `"{seed}:{name}"`, ties by name, so the
    chosen names depend only on the set of names and the seed. Returns every
    index when `len(names) <= cap`. Indices come back ascending by position.

    Raises:
        ValueError: `cap` is below 1, or `names` holds a duplicate.
    """
    if cap < 1:
        raise ValueError(f"cap must be at least 1, got {cap}")
    if len(set(names)) != len(names):
        raise ValueError(
            "names contain duplicates, so the sample would depend on order"
        )
    if len(names) <= cap:
        return list(range(len(names)))

    def rank(i: int) -> tuple[str, str]:
        """Sort key of the name at index `i`."""
        return hashlib.sha256(f"{seed}:{names[i]}".encode()).hexdigest(), names[i]

    return sorted(sorted(range(len(names)), key=rank)[:cap])
