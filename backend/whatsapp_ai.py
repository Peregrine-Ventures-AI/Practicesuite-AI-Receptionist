"""LLM helpers for the WhatsApp module (SIMULATED — no WhatsApp Business API).

- suggest_reply: drafts a staff reply grounded ONLY in the approved KB with the
  same guardrails as calls. Staff must review and press send.
- generate_inbound: writes a realistic simulated inbound client message.
"""
import os
import uuid

from emergentintegrations.llm.chat import LlmChat, UserMessage

from knowledge_retriever import KnowledgeRetriever
from llm_config import current_llm, default_llm


def _chat(system_message: str, llm: tuple = None) -> LlmChat:
    provider, model = llm or default_llm()
    return LlmChat(
        api_key=os.environ["EMERGENT_LLM_KEY"],
        session_id=f"wa-{uuid.uuid4()}",
        system_message=system_message,
    ).with_model(provider, model)


async def suggest_reply(db, practice_doc: dict, convo: dict, contact: dict = None) -> str:
    last_inbound = next((m for m in reversed(convo.get("messages") or [])
                         if m["direction"] == "inbound"), None)
    query = (last_inbound or {}).get("text") or "general enquiry"
    kb = await KnowledgeRetriever(db).retrieve(practice_doc["id"], query, top_k=3)
    kb_block = KnowledgeRetriever.build_prompt_block(kb)
    name = ((contact or {}).get("first_name") or "").strip()

    system = f"""You draft WhatsApp replies on behalf of the AI receptionist at {practice_doc.get('name', 'the practice')} (Australian accounting practice).
RULES (strict):
- 2-4 short sentences, warm and professional. Address the client{f" by first name ({name})" if name else ""} naturally.
- NEVER give personalised tax, financial or legal advice.
- State facts (prices, hours, processes) ONLY if they appear in the knowledge base below — quote them exactly.
- If the question is not covered by the knowledge base, do NOT guess: offer to have the right team member call them back.
- Return ONLY the message text. No quotes, no preamble.

{kb_block}"""
    history = "\n".join(f"{m['sender']}: {m['text']}" for m in (convo.get("messages") or [])[-8:])
    chat = _chat(system, llm=await current_llm(db, practice_doc["id"]))
    resp = await chat.send_message(UserMessage(
        text=f"Conversation so far:\n{history}\n\nDraft the next reply to the client."))
    return str(resp).strip().strip('"')


async def generate_inbound(topic: str, contact_name: str = None, llm: tuple = None) -> str:
    name = (contact_name or "").split()[0] if contact_name else ""
    try:
        chat = _chat("You write one realistic, casual WhatsApp message from a client to their "
                     "accounting firm. 1-2 short sentences. Return only the message text.", llm=llm)
        resp = await chat.send_message(UserMessage(
            text=f"The client{f' ({name})' if name else ''} messages the firm about: {topic}"))
        text = str(resp).strip().strip('"')
        if text:
            return text[:500]
    except Exception:  # noqa: BLE001 — simulation must not fail on LLM hiccups
        pass
    return (f"Hi, it's {name or 'me'} — quick question about {topic}. "
            f"Could someone get back to me when you have a sec? Thanks!")
