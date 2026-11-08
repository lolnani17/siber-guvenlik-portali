"""Turn a written tutor answer into text a voice can read naturally."""

import re

_CITATION = re.compile(r"\s*\[\d{1,2}(?:\s*,\s*\d{1,2})*\]")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s*(.+?)\s*#*\s*$", re.MULTILINE)
_BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+", re.MULTILINE)
_EMPHASIS = re.compile(r"(\*\*|__|\*|_|`)")
_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+(?=[A-ZÇĞİÖŞÜ0-9\"'(])")
# English course terms, respelled so a Turkish voice approximates them ("Phishing" otherwise comes
# out letter by letter in Turkish). Longest first, so "SQL injection" wins over "injection".
_RESPELLINGS = {
    "social engineering": "sosyıl encinîring",
    "risk management": "risk menecment",
    "sql injection": "es kü el incekşın",
    "access control": "ekses kontrol",
    "authentication": "otentikeyşın",
    "encryption": "enkripşın",
    "ransomware": "ransımver",
    "injection": "incekşın",
    "phishing": "fişing",
    "firewall": "fayırvol",
    "password": "pasvörd",
    "spyware": "spayver",
    "malware": "malver",
    "backup": "bekap",
    "server": "sörvır",
    "token": "tokın",
    "hash": "heş",
    "sql": "es kü el",
    "vpn": "vi pi en",
    "dns": "di en es",
}
# Only a left boundary, so Turkish suffixes stay attached: "firewallu" -> "fayırvolu".
_RESPELLABLE = re.compile(
    r"(?<!\w)(" + "|".join(sorted(map(re.escape, _RESPELLINGS), key=len, reverse=True)) + ")",
    re.IGNORECASE,
)


def speakable(answer: str) -> str:
    """Drop [n] citation marks and markdown; headings and list items become sentences."""
    text = _CITATION.sub("", answer)
    text = _LINK.sub(r"\1", text)
    text = _HEADING.sub(lambda m: m.group(1).rstrip(":"), text)  # end punctuation below
    text = _BULLET.sub("", text)
    text = _EMPHASIS.sub("", text)
    lines = []
    for line in (part.strip() for part in text.splitlines()):
        if not line:
            continue
        # A list item or heading without final punctuation would run into the next one.
        lines.append(line if line[-1] in ".!?…:;" else line + ".")
    return re.sub(r"\s+", " ", " ".join(lines)).strip()


def respell_for_turkish_voice(sentence: str) -> str:
    """For one already split sentence: respelling lowers capitals the splitter relies on."""
    return _RESPELLABLE.sub(lambda m: _RESPELLINGS[m.group(1).lower()], sentence)


def sentences(text: str, max_chars: int = 400) -> list[str]:
    """Split for sentence-by-sentence synthesis; overlong sentences are cut at commas."""
    result: list[str] = []
    for sentence in _SENTENCE_END.split(text):
        sentence = sentence.strip()
        while len(sentence) > max_chars:
            cut = sentence.rfind(", ", 0, max_chars)
            cut = cut + 1 if cut > 0 else max_chars
            result.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        if sentence:
            result.append(sentence)
    return result
