"""
EDITH - Web Search & Research Module
Uses DuckDuckGo (free, no API key needed)
"""
import asyncio
from typing import Optional
from rich import print as rprint


class ResearchEngine:
    def __init__(self):
        rprint("[bold blue]🔍 Research Engine initialized[/bold blue]")

    async def search(self, query: str, max_results: int = 5) -> list[dict]:
        """Search the web using DuckDuckGo"""
        try:
            from duckduckgo_search import DDGS
            loop = asyncio.get_event_loop()

            def _search():
                with DDGS() as ddgs:
                    results = list(ddgs.text(query, max_results=max_results))
                return results

            results = await loop.run_in_executor(None, _search)
            return results
        except Exception as e:
            rprint(f"[red]Search error: {e}[/red]")
            return []

    async def search_news(self, query: str, max_results: int = 5) -> list[dict]:
        """Search for latest news"""
        try:
            from duckduckgo_search import DDGS
            loop = asyncio.get_event_loop()

            def _search():
                with DDGS() as ddgs:
                    results = list(ddgs.news(query, max_results=max_results))
                return results

            results = await loop.run_in_executor(None, _search)
            return results
        except Exception as e:
            rprint(f"[red]News search error: {e}[/red]")
            return []

    async def summarize_search(self, query: str) -> str:
        """Search and return a summarized result"""
        results = await self.search(query, max_results=3)
        if not results:
            return f"No results found for: {query}"

        summary = f"Search results for '{query}':\n\n"
        for i, result in enumerate(results, 1):
            summary += f"{i}. **{result.get('title', 'No title')}**\n"
            summary += f"   {result.get('body', 'No description')}\n"
            summary += f"   🔗 {result.get('href', '')}\n\n"

        return summary

    async def fetch_page(self, url: str) -> str:
        """Fetch and extract text from a webpage"""
        try:
            import httpx
            from bs4 import BeautifulSoup

            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(url, follow_redirects=True)
                soup = BeautifulSoup(response.text, 'html.parser')

                # Remove script and style elements
                for script in soup(["script", "style"]):
                    script.decompose()

                text = soup.get_text(separator='\n', strip=True)
                # Limit to first 3000 chars
                return text[:3000]
        except Exception as e:
            return f"Could not fetch page: {e}"
