"""Knowledge retrieval layer for the AI call pipeline.

Keyword/tag relevance scoring over APPROVED + ai_readable + effective articles.
Structured as a service class so an embeddings-based retriever can replace it
later without touching the call pipeline.
"""
import re
from datetime import datetime, timezone

STOPWORDS = {
    "the", "and", "for", "with", "about", "caller", "asks", "asking", "wants",
    "needs", "their", "they", "them", "this", "that", "from", "have", "has",
    "what", "when", "where", "who", "why", "does", "can", "will", "you",
    "your", "our", "are", "was", "all", "any", "but", "not", "into", "out",
    "his", "her", "its", "one", "two", "get", "got", "done", "just", "like",
    "also", "been", "being", "some", "than", "then", "there", "here", "very",
}

MAX_ARTICLE_CHARS = 1400
MAX_ATTACH_CHARS = 800


def tokens(text: str) -> set:
    return set(re.findall(r"[a-z]{3,}", (text or "").lower())) - STOPWORDS


class KnowledgeRetriever:
    """Retrieves the most relevant approved KB articles for a call scenario."""

    def __init__(self, db):
        self.db = db

    async def retrieve(self, practice_id: str, query_text: str, top_k: int = 5) -> list:
        today = datetime.now(timezone.utc).date().isoformat()
        query = {
            "practice_id": practice_id,
            "status": "approved",
            "ai_readable": True,
            "$or": [{"effective_date": None}, {"effective_date": {"$lte": today}}],
        }
        articles = await self.db.kb_articles.find(query, {"_id": 0}).to_list(300)
        q = tokens(query_text)
        scored = []
        for a in articles:
            attach_text = " ".join(
                att.get("extracted_text") or "" for att in a.get("attachments") or [])
            score = (
                4 * len(q & tokens(" ".join(a.get("tags") or [])))
                + 3 * len(q & tokens(a["title"]))
                + 1 * len(q & tokens((a.get("body") or "") + " " + attach_text))
            )
            if score > 0:
                scored.append((score, a))
        scored.sort(key=lambda x: (-x[0], x[1]["title"]))
        return [a for _, a in scored[:top_k]]

    @staticmethod
    def build_prompt_block(articles: list) -> str:
        """Prompt block instructing the LLM to ground answers ONLY in these articles."""
        if not articles:
            return ("APPROVED KNOWLEDGE BASE: No relevant approved articles were found for this call. "
                    "The AI must NOT state any specific prices, policies or process details — if asked, "
                    "it says it will check with the team, takes a detailed message and promises a callback. "
                    "Set \"kb_sources_used\" to [].")
        parts = []
        for i, a in enumerate(articles, 1):
            content = (a.get("body") or "").strip()[:MAX_ARTICLE_CHARS]
            extras = "\n".join(
                f"(from attachment {att['filename']}): {att['extracted_text'][:MAX_ATTACH_CHARS]}"
                for att in a.get("attachments") or [] if att.get("extracted_text"))
            parts.append(f"[KB{i}] {a['title']}\n{content}" + (f"\n{extras}" if extras else ""))
        joined = "\n\n".join(parts)
        return f"""APPROVED KNOWLEDGE BASE — the ONLY permitted source of factual practice information (prices, policies, processes, hours):
{joined}

KNOWLEDGE RULES (strict):
- The AI may only state facts found in the articles above, quoting prices and details exactly as written.
- If the caller asks anything NOT covered by these articles, the AI must NOT guess or fabricate — it politely says it will check with the team, takes a detailed message, and promises a callback.
- In the JSON output, set "kb_sources_used" to the list of [KBn] ids the AI actually used to answer (e.g. ["KB1","KB3"]). If none were used, set it to []."""
