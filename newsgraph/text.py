"""Sentences and name matching."""
from __future__ import annotations

import re
import unicodedata

SPLIT = re.compile(
    r"\n+|(?<!\bMr\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bMrs\.)(?<!\bInc\.)(?<!\bCo\.)(?<!\bCorp\.)"
    r"(?<!\bLtd\.)(?<!\bvs\.)(?<!\bNo\.)(?<!\bJan\.)(?<!\bFeb\.)(?<!\bAug\.)(?<!\bSept\.)(?<!\bOct\.)(?<!\bNov\.)"
    r"(?<!\bDec\.)(?<!\b[A-Z]\.)(?<=[.!?])[\"”]?\s+(?=[A-Z“\"])"
)
SUFFIX = re.compile(r"(?:\s+(?:inc|incorporated|corp|corporation|company|co|plc|ltd|limited|llc|ab|ag|nv|sa|se|gmbh|holdings?|group))+$")
PRODUCT_SUFFIX = re.compile(r"(?:\s+(?:gpus?|cpus?|tpus?|npus?|chips?|processors?|accelerators?|models?|series|platforms?|family|architecture|app|chatbot))+$")
HONORIFIC = re.compile(r"^(?:mr|ms|mrs|dr|sir|ceo|president|senator|judge)\.?\s+", re.I)


def sentences(text: str, title: str = "", max_words: int = 900) -> dict[str, str]:
    """Number the sentences. H is the headline. Long articles are cut after `max_words`."""
    out, words = ({"H": title} if title else {}), 0
    for part in SPLIT.split(text):
        part = " ".join((part or "").split())
        if len(part) < 3:
            continue
        words += len(part.split())
        if words > max_words and len(out) > 1:
            break
        out[f"S{len(out) if title else len(out) + 1}"] = part
    return out


def plain(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace("’", "'").replace("‘", "'")
    text = re.sub(r"[\u2010-\u2015\u2212]", "-", text)
    text = "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))
    return " ".join(text.casefold().split())


def mentioned(name: str, text: str) -> bool:
    name, text = plain(name), plain(text)
    return bool(name) and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text) is not None


def key(name: str, group: str) -> str:
    """Normal form used to decide that two spellings are one entity."""
    k = plain(HONORIFIC.sub("", name.strip()) if group == "person" else name)
    k = re.sub(r"\([^)]*\)", " ", k)
    k = re.sub(r"'s\b", "", k)
    k = " ".join(re.sub(r"[^\w&+.\- ]+", " ", k).replace(". ", " ").split()).strip(".- ")
    k = re.sub(r"^the ", "", k)
    if group == "org":
        k = SUFFIX.sub("", k) or k
    elif group == "thing":
        k = PRODUCT_SUFFIX.sub("", k.replace("-", " ")) or k
    elif group == "person":
        words = k.split()
        k = " ".join(w for i, w in enumerate(words) if i in (0, len(words) - 1) or len(w.strip(".")) > 1)
    return k
