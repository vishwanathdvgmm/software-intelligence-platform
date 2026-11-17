"""URL frontier and deduplication management."""

import logging
from collections import deque
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)

@dataclass
class CrawlCandidate:
    """A URL discovered and queued for fetching."""
    url: str
    depth: int
    parent_url: Optional[str] = None

class CrawlFrontier:
    """Manages URLs to crawl, enforcing limits and deduplication."""

    def __init__(self, max_depth: int = 3, max_pages: int = 100) -> None:
        self.max_depth = max_depth
        self.max_pages = max_pages
        self.visited_urls: set[str] = set()
        self.pending: deque[CrawlCandidate] = deque()
        self.page_count: int = 0
        self.cancelled: bool = False
    
    def enqueue(self, candidate: CrawlCandidate) -> bool:
        """Enqueue a URL if it passes limits and deduplication.
        
        Returns:
            True if enqueued, False otherwise (e.g., if max depth exceeded or already visited).
        """
        if self.cancelled:
            return False

        # Normalize URL
        normalized_url = self._normalize(candidate.url)
        
        if normalized_url in self.visited_urls:
            return False
            
        if candidate.depth > self.max_depth:
            logger.debug(f"Skipping {normalized_url}, exceeds max depth {self.max_depth}")
            return False
            
        self.pending.append(CrawlCandidate(url=normalized_url, depth=candidate.depth, parent_url=candidate.parent_url))
        self.visited_urls.add(normalized_url)
        return True

    def pop(self) -> CrawlCandidate | None:
        """Get the next candidate. Returns None if empty, cancelled, or limit reached."""
        if self.cancelled:
            return None
            
        if self.page_count >= self.max_pages:
            logger.info(f"Crawl frontier reached max pages ({self.max_pages}).")
            self.pending.clear()
            return None
            
        if not self.pending:
            return None
            
        candidate = self.pending.popleft()
        self.page_count += 1
        return candidate
        
    def cancel(self) -> None:
        """Cancel the frontier."""
        self.cancelled = True
        self.pending.clear()
        
    def is_empty(self) -> bool:
        return len(self.pending) == 0

    def _normalize(self, url: str) -> str:
        """Basic canonicalization: strip fragment and trailing slashes."""
        url = url.split("#")[0]
        return url.rstrip("/")
