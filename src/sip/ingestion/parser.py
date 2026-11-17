"""HTML and Markdown Parser for knowledge acquisition."""

from bs4 import BeautifulSoup

from sip.core.errors import ParseError
from sip.core.protocols.ingestion import Parser, RawArtifact

class HtmlParser(Parser):
    """Parses HTML into normalized text, preserving some structure."""

    async def parse(self, artifact: RawArtifact) -> str:
        """Parse raw HTML content into plain text/Markdown-like structure."""
        if not artifact.content_type.startswith("text/html"):
            try:
                return artifact.content.decode("utf-8", errors="replace")
            except Exception as e:
                raise ParseError(f"Failed to decode text: {e}") from e

        try:
            soup = BeautifulSoup(artifact.content, "html.parser")

            # Remove noise
            for element in soup(["script", "style", "nav", "footer", "header", "aside"]):
                element.decompose()

            # Preserve headings with markdown-like prefixes
            for h in soup.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6']):
                level = int(h.name[1])
                h.insert_before(f"\n\n{'#' * level} ")
                h.insert_after("\n\n")

            for p in soup.find_all('p'):
                p.insert_before("\n\n")
                p.insert_after("\n\n")

            # Extract text
            text = soup.get_text(separator=" ", strip=True)
            
            # Normalize whitespace
            import re
            text = re.sub(r' +', ' ', text)
            text = re.sub(r'\n\s*\n', '\n\n', text)
            return text.strip()
        except Exception as e:
            raise ParseError(f"Failed to parse HTML: {e}") from e
