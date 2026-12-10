"""Pinata calls the tier makes with the full key and the SDK doesn't: cleanup and signing."""

import time

import aiohttp

from stargazer.utils.pinata import NETWORK, PinataClient


async def delete(client: PinataClient, cid: str) -> None:
    """Delete the public file for `cid`, if there is one."""
    async with aiohttp.ClientSession() as session:
        files = await client._files(session, cid)
        if not files:
            return
        async with session.delete(
            f"{client.API_BASE}/files/{NETWORK}/{files[0]['id']}",
            headers=client._headers(),
        ) as response:
            response.raise_for_status()


async def sign_upload(
    client: PinataClient, filename: str, keyvalues: dict[str, str]
) -> str:
    """A signed URL that uploads one public file bound to `filename` and `keyvalues`.

    Signs the same request the publisher service does.
    """
    async with (
        aiohttp.ClientSession() as session,
        session.post(
            f"{client.UPLOAD_BASE}/files/sign",
            headers=client._headers(),
            json={
                "date": int(time.time()),
                "expires": 300,
                "filename": filename,
                "keyvalues": keyvalues,
                "network": NETWORK,
            },
        ) as response,
    ):
        response.raise_for_status()
        return (await response.json())["data"]
