"""
Simple API key protection for the /trips endpoint.

IMPORTANT DISTINCTION: this is NOT user authentication. There are no
accounts, no login, no per-user identity, no JWTs. It's a single shared
secret that only your deployed frontend knows -- its entire purpose is
to stop random internet traffic from hitting a publicly deployed backend
and burning real, limited Gemini/Google Places quota. Full user
authentication was never part of this project's 12-module design and
would be a separate, larger feature to add later if actually needed
(e.g. per-user trip history). This solves the more urgent, narrower
problem: "don't let strangers drain my API quota once this is public."
"""

import os

from fastapi import Header, HTTPException


async def verify_api_key(x_api_key: str = Header(default="")) -> None:
    """
    FastAPI dependency -- add `Depends(verify_api_key)` to any route that
    should require the shared key. Raises before the route body ever
    runs if the key is missing or wrong.
    """
    expected_key = os.environ.get("BACKEND_API_KEY")

    if not expected_key:
        # Fail SAFE, not fail open: if the server itself was deployed
        # without BACKEND_API_KEY configured, refuse every request
        # rather than silently letting everyone in. A misconfigured
        # server should be loudly broken, not silently insecure.
        raise HTTPException(
            status_code=500,
            detail="Server is not configured with an API key.",
        )

    if x_api_key != expected_key:
        raise HTTPException(status_code=401, detail="Invalid or missing API key.")
