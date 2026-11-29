"""
Builds the blog index once at deploy time (called from the Dockerfile), so the server can load it in seconds
on every start-up instead of re-reading and re-embedding every post. Never fails the build: if the blog can't
be reached, the server simply builds the index itself after starting.
"""
import asyncio
import os
import sys

import httpx

from blog_index import BlogIndex


async def main():
    site = os.getenv("OWN_SITE", "vikashkumarroy.com").strip().lower()
    if not site:
        print("OWN_SITE empty; skipping blog index build")
        return
    idx = BlogIndex(site)
    async with httpx.AsyncClient() as client:
        await idx.refresh(client)
    if idx.ready:
        print(f"Saved blog index to {idx.save()}: {idx.status}")
    else:
        print(f"WARNING: blog index not built ({idx.status}); it will be built after start-up")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as e:  # never break the deploy
        print(f"WARNING: blog index build failed: {type(e).__name__}: {e}")
    sys.exit(0)
