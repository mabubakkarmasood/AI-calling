"""Parse and normalize emails from voice / spelled transcripts."""
import re
from typing import Iterable, List, Optional

_EMAIL_RE = re.compile(r"[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}", re.IGNORECASE)
def normalize_email_address(raw: str) -> str:
    """Turn spoken forms into a normal email string."""
    if not raw:
        return ""
    s = raw.strip().lower()
    s = re.sub(r"\s+at\s+", "@", s)
    s = re.sub(r"\s+dot\s+", ".", s)
    s = re.sub(r"\bunderscore\b", "_", s)
    s = re.sub(r"\bdash\b", "-", s)
    # Collapse spaces around @ and dots, then remove remaining spaces in local/domain parts.
    if "@" in s:
        local, domain = s.split("@", 1)
        dashed = _spelled_local_from_line(raw) or _spelled_local_from_line(local)
        if dashed:
            local = dashed
        else:
            local = re.sub(r"\s+", "", local)
        domain = re.sub(r"\s+", "", domain)
        s = f"{local}@{domain}"
    else:
        s = re.sub(r"\s+", "", s)
    return s


def _spelled_local_from_line(text: str) -> str:
    """Local part from dashed spelling only, e.g. 'S-A-M-I-U' in a longer sentence."""
    if not text:
        return ""
    m = re.search(
        r"\b((?:[a-z0-9]\s*-\s*)+[a-z0-9])\b",
        text,
        re.IGNORECASE,
    )
    if not m:
        return ""
    return re.sub(r"[^a-z0-9]", "", m.group(1).lower())


def _domain_from_line(text: str) -> str:
    """Domain from 'consultant dot com' or 'at foo dot bar'."""
    if not text:
        return ""
    t = text.lower().strip()
    t = re.sub(r"^.*?\bat\b", "", t).strip()
    t = re.sub(r"\s+dot\s+", ".", t)
    t = re.sub(r"\s+", "", t)
    if "." in t and "@" not in t and re.match(r"[a-z0-9.\-]+\.[a-z]{2,}$", t):
        return t
    return ""


def _emails_in_text(text: str) -> List[str]:
    if not text:
        return []
    normalized = normalize_email_address(text)
    found = [m.group().lower() for m in _EMAIL_RE.finditer(normalized)]
    if found:
        return found

    local = _spelled_local_from_line(text)
    domain = _domain_from_line(text)
    if local and domain:
        return [f"{local}@{domain}"]
    if local and "@" not in text:
        return []  # domain may arrive on the next utterance
    return []


def lead_lines_only(transcript: Iterable[str]) -> List[str]:
    out: List[str] = []
    for line in transcript or []:
        if not line:
            continue
        low = line.lower()
        if low.startswith("lead:"):
            out.append(line.split(":", 1)[-1].strip())
    return out


def transcript_mentions_spelling(transcript: Iterable[str]) -> bool:
    """True if the lead recently spelled something letter-by-letter."""
    for spoken in lead_lines_only(transcript)[-12:]:
        if _spelled_local_from_line(spoken):
            return True
        if re.search(r"\bspell", spoken, re.I):
            return True
        if re.search(r"\bdot\s+com\b|\bdot\s+co\b", spoken, re.I):
            return True
    return False


def best_email_from_lead_transcript(transcript: Iterable[str], max_lines: int = 20) -> Optional[str]:
    """
    Best-effort email from recent lead speech (spelled letters, 'at' / 'dot', etc.).
    """
    lines = lead_lines_only(transcript)[-max_lines:]
    if not lines:
        return None

    candidates: List[str] = []
    pending_local = ""

    for spoken in lines:
        for addr in _emails_in_text(spoken):
            candidates.append(addr)
        local = _spelled_local_from_line(spoken)
        domain = _domain_from_line(spoken)
        if local and domain:
            candidates.append(f"{local}@{domain}")
        elif local and "@" not in spoken.lower():
            pending_local = local
            continue
        if pending_local:
            domain_part = _domain_from_line(spoken) or normalize_email_address(spoken).lstrip("@")
            if domain_part and "." in domain_part and "@" not in domain_part:
                candidates.append(f"{pending_local}@{domain_part}")
                pending_local = ""
            elif "@" in normalize_email_address(spoken):
                pending_local = ""

    if pending_local:
        for spoken in lines[-4:]:
            domain_part = _domain_from_line(spoken)
            if domain_part:
                candidates.append(f"{pending_local}@{domain_part}")

    if not candidates:
        return None

    # Prefer longest valid address (usually most complete spelling).
    candidates = sorted(set(candidates), key=len, reverse=True)
    return candidates[0]


def reconcile_email_with_transcript(
    model_email: str,
    transcript: Iterable[str],
    *,
    prefer_transcript_when_spelled: bool = True,
) -> tuple[str, Optional[str]]:
    """
    Return (email_to_save, note_for_agent).
    note_for_agent is set when we override the model's guess.
    """
    normalized = normalize_email_address(model_email)
    if not prefer_transcript_when_spelled or not transcript_mentions_spelling(transcript):
        return normalized, None

    parsed = best_email_from_lead_transcript(transcript)
    if not parsed:
        return normalized, None
    if parsed.lower() == normalized.lower():
        return normalized, None

    # Override when transcript parsing disagrees — spelled speech is ground truth.
    return parsed, (
        f"Saved email as {parsed} (assembled from how the lead spelled it on the call). "
        "Read that exact address back once more before scheduling."
    )
