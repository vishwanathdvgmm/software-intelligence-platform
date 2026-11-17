"""HTTP Fetcher for knowledge acquisition."""

import asyncio
import logging
from typing import Set

import httpx

from sip.core.errors import FetchError
from sip.core.protocols.ingestion import Fetcher, RawArtifact

logger = logging.getLogger(__name__)

class HttpArtifact(RawArtifact):
    def __init__(self, res: httpx.Response) -> None:
        self.url = str(res.url)
        self.content = res.content
        self.content_type = res.headers.get("Content-Type", "application/octet-stream")
        self.status_code = res.status_code

class HttpxFetcher(Fetcher):
    """Fetcher implementation using httpx for HTTP requests, with retries."""

    def __init__(
        self, 
        client: httpx.AsyncClient | None = None,
        max_retries: int = 3,
        timeout_seconds: float = 10.0,
        max_size_bytes: int = 10 * 1024 * 1024  # 10 MB limit
    ) -> None:
        self.max_retries = max_retries
        self.timeout_seconds = timeout_seconds
        self.max_size_bytes = max_size_bytes
        self.retryable_statuses: Set[int] = {408, 429, 500, 502, 503, 504}
        
        self._client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout_seconds),
            follow_redirects=True,
            headers={
                "User-Agent": "SIP-Ingestion/1.0",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
        )

    async def fetch(self, url: str) -> RawArtifact:
        """Fetch a single URL with retries and bounds."""
        attempt = 0
        backoff = 1.0

        while attempt <= self.max_retries:
            try:
                async with self._client.stream("GET", url) as response:
                    
                    if response.status_code in self.retryable_statuses:
                        if attempt < self.max_retries:
                            attempt += 1
                            logger.warning(f"Retryable status {response.status_code} for {url}. Retrying in {backoff}s...")
                            await asyncio.sleep(backoff)
                            backoff *= 2
                            continue
                        else:
                            raise FetchError(f"Max retries reached. Final status {response.status_code} for {url}")
                            
                    # Fail on other HTTP errors
                    response.raise_for_status()
                    
                    # Enforce size limits if provided by header
                    content_length = response.headers.get("Content-Length")
                    if content_length and int(content_length) > self.max_size_bytes:
                        raise FetchError(f"Resource at {url} exceeds max size {self.max_size_bytes} (Header: {content_length})")
                    
                    # Read content with hard limit
                    content = await response.aread()
                    if len(content) > self.max_size_bytes:
                        raise FetchError(f"Resource at {url} exceeds max size {self.max_size_bytes} (Actual bytes: {len(content)})")
                        
                    return HttpArtifact(response)

            except httpx.HTTPStatusError as e:
                # Non-retryable HTTP error
                raise FetchError(f"HTTP error {e.response.status_code} fetching {url}", cause=e)
            except httpx.RequestError as e:
                # Network or transport errors
                if attempt < self.max_retries:
                    attempt += 1
                    logger.warning(f"Transport error {e} for {url}. Retrying in {backoff}s...")
                    await asyncio.sleep(backoff)
                    backoff *= 2
                    continue
                raise FetchError(f"Transport error fetching {url} after {self.max_retries} retries", cause=e)

        raise FetchError(f"Failed to fetch {url} due to unknown reason")

    async def close(self) -> None:
        """Close the underlying client."""
        await self._client.aclose()
