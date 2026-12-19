"""Reads license text and decides whether it is CC0. Anything unclear or mixed is refused."""
import html
import re

_CC0 = re.compile(r"creativecommons\.org/publicdomain/zero/1\.0|\bcc[ -]?0\b|creative commons zero", re.I)
_NOT_CC0 = re.compile(r"\b(?:not|isn't|never)\s+(?:\w+\s+){0,3}(?:cc[ -]?0\b|creative commons zero)"
                      r"|(?:\bcc[ -]?0\b|creative commons zero)[^.]{0,40}\b(?:except|excluding|(?:does not|doesn't|do not|don't|is not|isn't|no longer|never|cannot|can't)"
                      r"\s+(?:\w+\s+){0,2}(?:apply|applies|applied|cover|covers|granted|available|valid|used))\b", re.I)
_OTHER = [
    ("CC-BY family", re.compile(r"creativecommons\.org/licenses/|\bcc[ -]by\b|creative commons attribution|attribution[- ](?:sharealike|noncommercial|noderiv)", re.I)),
    ("OGA-BY", re.compile(r"\boga[ -]by\b", re.I)),
    ("non-commercial", re.compile(r"\bnon[- ]?commercial (?:use|purposes?) only|\bno commercial use|\bpersonal use only", re.I)),
    ("GPL", re.compile(r"\bl?gpl\b|gnu (?:lesser )?general public", re.I)),
    ("MIT", re.compile(r"\bmit license\b|permission is hereby granted, free of charge", re.I)),
    ("QAL", re.compile(r"\bqal\b|quaternius asset license", re.I)),
    ("SIL OFL", re.compile(r"\bofl\b|sil open font license", re.I)),
    ("Apache", re.compile(r"\bapache license\b|\bapache[- ]2\.0\b", re.I)),
    ("BSD", re.compile(r"\bbsd[- ](?:license|[23])|\b[23]-clause\b|redistributions? (?:of|in) source", re.I)),
    ("credit required", re.compile(r"(?<!no )(?<!not )\b(?:attribution|credit)(?: is)? (?:required|mandatory)|\bmust (?:give |include |provide )?(?:credit|attribut)", re.I)),
    ("all rights reserved", re.compile(r"all rights reserved", re.I)),
]


NOTHING = "no license found"


def plain(text):
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text)
    links = " ".join(re.findall(r'href="(https?://creativecommons\.org/[^"]+)"', text))
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text)) + " " + links).strip()


def classify(text):
    """-> {"license": "CC0-1.0" or None, "reason": str, "quote": str}"""
    text = plain(text or "")
    found = _CC0.search(text)
    others = [name for name, rx in _OTHER if rx.search(text)]
    quote = text[max(0, found.start() - 60):found.end() + 60].strip() if found else text[:120]
    if found and _NOT_CC0.search(text):
        return {"license": None, "reason": "the text says it is not CC0", "quote": quote}
    if found and others:
        return {"license": None, "reason": f"mixed licenses: CC0 and {', '.join(others)}", "quote": quote}
    if found:
        return {"license": "CC0-1.0", "reason": "CC0", "quote": quote}
    return {"license": None, "reason": f"not CC0 ({', '.join(others)})" if others else NOTHING, "quote": quote}


def classify_file(name, text):
    """A license file in words this doesn't know is a refusal; a readme that says nothing is not."""
    got = classify(text)
    if got["reason"] == NOTHING and re.search(r"licen[cs]e|copying", name, re.I) and text.strip():
        got["reason"] = "its license file is not CC0"
    return got
