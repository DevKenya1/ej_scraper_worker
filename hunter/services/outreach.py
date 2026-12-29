"""Drafts a short, honest pitch. Nothing here ever sends a message: you review and send it yourself."""
import logging
from urllib.parse import quote

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

HOOKS = {
    "restaurant": "customers search for a place to eat on their phones before they walk in",
    "cafe": "customers search for a place to eat on their phones before they walk in",
    "clinic": "patients look up clinics online and want hours, services and a way to book",
    "dentist": "patients look up clinics online and want hours, services and a way to book",
    "school": "parents compare schools online and want fees, admissions and photos in one place",
    "kindergarten": "parents compare schools online and want fees, admissions and photos in one place",
    "hotel": "guests compare places online and want to book direct instead of paying commission",
    "guest house": "guests compare places online and want to book direct instead of paying commission",
    "pharmacy": "people check who is open and what is in stock before they leave home",
}
DEFAULT_HOOK = "people search for businesses on their phones before they call or visit"

OFFERS = {
    "website": "a simple, fast website",
    "consulting": "a short no-obligation consulting session",
    "security": "a quick security check",
    "ai": "practical automation",
}

SYSTEM_PROMPT = """You write the FIRST WhatsApp message from a Nairobi-based freelance developer to a small business owner.
Rules:
- Sound like a real person texting, warm and respectful. Plain English, light Kenyan flavour is fine
  (one 'Habari' at most). No hype, no buzzwords.
- 60 to 90 words. At most one emoji, ideally none. No bullet points, no bold.
- Mention ONE specific thing from the business description so it clearly isn't a mass message.
- Say what you can do for them in one sentence (the 'offer'), and ask one easy question (a quick chat or a yes/no).
- Never invent facts, prices, results, clients or claims about their business beyond the description.
  Never promise outcomes.
- Include the sender's name and portfolio link once.
- End with a polite opt-out line, like: If you'd rather I didn't message again, just reply STOP.
Return ONLY the message text."""


PROPOSAL_PROMPT = """You write a short, genuine first reply from a remote full-stack developer in Nairobi to a company
that posted a contract or consulting role.
Rules:
- Sound like a thoughtful person, not a template. Confident, humble, no buzzwords.
- 90 to 130 words. No bullet points, no bold, no emojis.
- Reference ONE specific detail from the posting so it's clearly written for them.
- Say what I can contribute in one or two sentences, using only skills that appear in the sender profile
  (Django, React, Next.js, Python, Supabase, cybersecurity awareness, AI automation). Never invent clients,
  results, years of experience or rates.
- Mention that I work fully remotely from Kenya (EAT, UTC+3) and am flexible on overlap hours.
- Give the portfolio link once and end with one easy next step, like a short call.
Return ONLY the message text."""

SKILLS = "Django, React, Next.js, Python, Supabase, cybersecurity awareness, AI automation"


def _call_claude(system: str, user: str) -> str:
    payload = {
        "model": settings.ANTHROPIC_MODEL,
        "max_tokens": 400,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    if settings.ANTHROPIC_MODEL.startswith("claude-haiku"):
        payload["thinking"] = {"type": "disabled"}      # otherwise thinking uses up max_tokens
    r = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={"x-api-key": settings.ANTHROPIC_API_KEY, "anthropic-version": "2023-06-01"},
        json=payload,
        timeout=40,
    )
    r.raise_for_status()
    return "".join(b.get("text", "") for b in r.json()["content"] if b.get("type") == "text").strip()


def _template(name: str, category: str, offer: str) -> str:
    intro = f"Hello, I'm {settings.YOUR_NAME}, a developer in Nairobi. I came across {name}"
    if offer == "website" and category:     # scraped leads: we know no website is listed
        middle = (f" and noticed you don't seem to have a website yet. These days {HOOKS.get(category, DEFAULT_HOOK)}. "
                  "I build simple, fast sites for local businesses.")
    else:
        middle = f" and wanted to say hello. I can help with {OFFERS.get(offer, OFFERS['website'])}."
    return (
        f"{intro}{middle} "
        f"Here is my work: {settings.PORTFOLIO_URL}. "
        "Would a quick 10-minute chat this week be useful? "
        "If you'd rather I didn't message again, just reply STOP."
    )


def _ask_claude(name: str, category: str, description: str, offer: str) -> str:
    if not description and category:
        description = f"Business type: {category}. No website is listed for them."
    return _call_claude(SYSTEM_PROMPT, (
        f"Sender name: {settings.YOUR_NAME}\n"
        f"Portfolio URL: {settings.PORTFOLIO_URL}\n"
        f"Business name: {name}\n"
        f"Description: {description}\n"
        f"Offer: {OFFERS.get(offer, OFFERS['website'])}"
    ))


def draft_pitch(name: str, category: str = "", description: str = "", offer: str = "website") -> str:
    if settings.ANTHROPIC_API_KEY:
        try:
            text = _ask_claude(name, category, description, offer)
            if "STOP" in text:
                return text
            logger.warning("AI pitch had no opt-out line, using the template")
        except Exception as exc:
            logger.warning("AI pitch failed, using the template: %s", exc)
    return _template(name, category, offer)


def _proposal_template(title: str, company: str) -> str:
    greeting = f"Hello {company} team," if company else "Hello,"
    return (
        f"{greeting}\n\n"
        f"I saw your posting for {title} and would like to be considered. I'm {settings.YOUR_NAME}, "
        "a full-stack developer in Nairobi working with Django, React, Next.js and Python. "
        "I work fully remotely from Kenya (EAT, UTC+3) and I'm flexible on overlap hours.\n\n"
        f"You can see my work here: {settings.PORTFOLIO_URL}\n\n"
        "Would a short call be useful?"
    )


def draft_proposal(title: str, company: str = "", summary: str = "", tags: str = "") -> str:
    """A first reply to a contract posting. Only drafts text: nothing is sent or applied."""
    if settings.ANTHROPIC_API_KEY:
        try:
            text = _call_claude(PROPOSAL_PROMPT, (
                f"Sender name: {settings.YOUR_NAME}\n"
                f"Portfolio URL: {settings.PORTFOLIO_URL}\n"
                f"Sender profile skills: {SKILLS}\n"
                f"Job title: {title}\n"
                f"Company: {company}\n"
                f"Posting summary: {summary}\n"
                f"Tags: {tags}"
            ))
            if text:
                return text
            logger.warning("AI proposal was empty, using the template")
        except Exception as exc:
            logger.warning("AI proposal failed, using the template: %s", exc)
    return _proposal_template(title, company)


def whatsapp_link(phone: str, text: str) -> str:
    return f"https://wa.me/{phone}?text={quote(text)}" if phone else ""
