"""Reads license text and decides whether it is CC0, or else a license that asks only for credit. Anything unclear or mixed is refused."""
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


# Licenses that ask only for a credit line, with the page a credit links to. Share-alike, non-commercial and no-derivatives versions are refused.
CREDIT = {f"CC-BY-{v}": f"https://creativecommons.org/licenses/by/{v}/" for v in ("2.0", "2.5", "3.0", "4.0")} | {"OGA-BY-3.0": "https://static.opengameart.org/OGA-BY-3.0.txt"}
_BY = [("CC-BY-", re.compile(r"creativecommons\.org/licenses/by/(\d\.\d)|\bcc[ -]by[ -]?(\d\.\d)\b|creative commons attribution (\d\.\d)|creative commons (\d\.\d) by\b", re.I)),
       ("OGA-BY-", re.compile(r"\boga[ -]by[ -]?(\d\.\d)\b", re.I))]
_STRINGS = re.compile(r"\b(?:cc|oga)[ -]by[ -](?:sa|nc|nd)\b|\bby[ -](?:sa|nc|nd)\b|creativecommons\.org/licenses/by-|share[ -]?alike|non[ -]?commercial|no[ -]?deriv", re.I)
_SAME = ("CC-BY family", "OGA-BY", "credit required")
_BY_NAME = r"(?:\b(?:cc|oga)[ -]by\b|creative commons attribution|creative commons \d\.\d by\b)"
_NOT_BY = re.compile(rf"\b(?:not|isn't|never|no longer)\s+(?:\w+\s+){{0,3}}{_BY_NAME}"
                     rf"|{_BY_NAME}(?:[^.]|\.\d){{0,40}}\b(?:except|excluding|(?:does not|doesn't|do not|don't|is not|isn't|no longer|never|cannot|can't)"
                     r"\s+(?:\w+\s+){0,2}(?:apply|applies|applied|cover|covers|granted|available|valid|used))\b", re.I)
_BY_BARE = re.compile(r"(?:cc|oga)[ -]by|creative commons attribution", re.I)  # the same license named again without its version
# Every Creative Commons or OGA license named anywhere in the text, so a second one beside the credit license is seen.
_ANY_CC = re.compile(r"creativecommons\.org/(?:licenses|publicdomain)/[^\s\"'<>()\[\]]+|\b(?:cc|oga)[ -][a-z+]+(?:[ -][a-z+]+)*(?:[ -]?\d\.\d)?|creative commons(?: [a-z+]+){1,3}(?: \d\.\d)?", re.I)

NOTHING = "no license found"


def plain(text):
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text)
    links = " ".join(re.findall(r'href="(https?://creativecommons\.org/[^"]+)"', text))
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text)) + " " + links).strip()


def _credit(text, others):
    """The one credit-only license the text names, or None: none, two, a version without a link, or anything else beside it."""
    named = {prefix + next(g for g in m.groups() if g) for prefix, rx in _BY for m in rx.finditer(text)}
    if len(named) != 1 or _STRINGS.search(text) or _NOT_BY.search(text) or set(others) - set(_SAME):
        return None
    if any(not (_BY_BARE.fullmatch(m.group(0)) or any((by := rx.match(m.group(0))) and re.fullmatch(r"(?:/[\w.-]*)*", m.group(0)[by.end():])
                                                        for _, rx in _BY)) for m in _ANY_CC.finditer(text)):
        return None  # another license is named beside it
    return next(iter(named)) if next(iter(named)) in CREDIT else None


def credit_line(title, author, page, license):
    return f'"{title}" by {author} ({page}), {license.replace("-", " ", 1).replace("-", " ")}: {CREDIT[license]}'


def classify(text):
    """-> {"license": "CC0-1.0" or None, "credit": a CREDIT license or None, "reason": str, "quote": str}
    license is set only for CC0. credit is set instead when the text names one license that asks only for credit."""
    text = plain(text or "")
    found = _CC0.search(text)
    others = [name for name, rx in _OTHER if rx.search(text)]
    quote = text[max(0, found.start() - 60):found.end() + 60].strip() if found else text[:120]
    if found and _NOT_CC0.search(text):
        return {"license": None, "credit": None, "reason": "the text says it is not CC0", "quote": quote}
    if found and others:
        return {"license": None, "credit": None, "reason": f"mixed licenses: CC0 and {', '.join('Creative Commons with conditions' if name == 'CC-BY family' else name for name in others)}", "quote": quote}
    if found:
        return {"license": "CC0-1.0", "credit": None, "reason": "CC0", "quote": quote}
    if credit := _credit(text, others):
        return {"license": None, "credit": credit, "reason": f"not CC0, {credit} asks for credit", "quote": quote}
    if others and _STRINGS.search(text) and set(others) <= {*_SAME, "non-commercial"}:
        return {"license": None, "credit": None, "reason": "it asks for more than credit: share-alike, non-commercial or no changes", "quote": quote}
    others = ["Creative Commons" if name == "CC-BY family" else name for name in others]
    if others and set(others) <= {"Creative Commons", *_SAME}:  # like "CC-BY" without its version, or two versions: a credit line has to name one
        return {"license": None, "credit": None, "reason": f"it asks for credit ({', '.join(others)}), but doesn't name one license with its version that asks for nothing else", "quote": quote}
    return {"license": None, "credit": None, "reason": f"not CC0 ({', '.join(others)})" if others else NOTHING, "quote": quote}


def classify_file(name, text):
    """A license file in words this doesn't know is a refusal; a readme that says nothing is not."""
    got = classify(text)
    if got["reason"] == NOTHING and re.search(r"licen[cs]e|copying", name, re.I) and text.strip():
        got["reason"] = "its license file is not CC0"
    return got
