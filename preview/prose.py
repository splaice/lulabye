"""Render CTC words without letting punctuation influence the lexical vote."""

import re
from dataclasses import dataclass

from voting import align, vote, words

WORD = re.compile(r"[A-Za-z0-9]+(?:['’][a-zA-Z0-9]+)*")
MARK = re.compile(r"[,.!?]")
END = (".", "?", "!")


@dataclass
class Token:
    text: str
    mark: str = ""

    @property
    def key(self):
        return words(self.text)[0]


def tokens(text):
    hits = list(WORD.finditer(text))
    result = []
    for i, hit in enumerate(hits):
        end = hits[i + 1].start() if i + 1 < len(hits) else len(text)
        marks = MARK.findall(text[hit.end() : end])
        result.append(Token(hit.group(), marks[-1] if marks else ""))
    return result


def project(keys, source):
    """Return a surface form and boundary for each voted word position."""
    slots = align(keys, [t.key for t in source])
    mapped = []
    cursor = 0
    for i, slot in enumerate(slots):
        if i % 2:
            mapped.append(source[cursor] if slot else None)
        cursor += len(slot)
    return mapped


def restore(fast, parakeet=None, medium=None):
    a = tokens(fast)
    if parakeet is None:
        return a
    b, c = tokens(parakeet), tokens(medium)
    keys = vote([t.key for t in c], [t.key for t in a], [t.key for t in b])
    streams = [project(keys, source) for source in (a, b, c)]
    out = []
    for key, group in zip(keys, zip(*streams, strict=True), strict=True):
        matched = [t for t in group if t and t.key == key]
        # Only copy spelling from a source that actually supplied this word.
        text = matched[0].text if matched else key
        fast_word, alt, _ = group
        mark = fast_word.mark if fast_word else ""
        if alt and alt.mark and (not mark or (mark == "," and alt.mark in END)):
            mark = alt.mark
        out.append(Token(text, mark))
    return out


def question(sentence):
    prefix = re.sub(r"^(?:hi|hello|hey|um|okay),? +", "", sentence.lower())
    prefix = " ".join(prefix.split()[:5])
    if re.match(r"^(?:what|where|when|who|how|why)[’']s\b", prefix):
        return True
    return re.match(
        r"^(?:(?:can|could|would|will|should|did|do|does|are|is|have|has|was|were) (?:i|we|you|he|she|they|it|there|this|that|the)|(?:who|what|where|when|why|how)(?: time| much| many| long)? (?:is|are|was|were|can|could|would|will|do|does|did|has|have|should))\b",
        prefix,
    )


ONES = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
]
TENS = ["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
ORD = [
    "first",
    "second",
    "third",
    "fourth",
    "fifth",
    "sixth",
    "seventh",
    "eighth",
    "ninth",
    "tenth",
    "eleventh",
    "twelfth",
    "thirteenth",
    "fourteenth",
    "fifteenth",
    "sixteenth",
    "seventeenth",
    "eighteenth",
    "nineteenth",
    "twentieth",
]
MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
DIGITS = {w: i for i, w in enumerate(ONES)}
DIGITS.update({w: i * 10 for i, w in enumerate(TENS, 2)})
NUMBER = "(?:" + "|".join(DIGITS) + r"|hundred|thousand|\d+)"
NUM = rf"{NUMBER}(?: (?:and )?{NUMBER}){{0,6}}"
DAY = (
    "(?:"
    + "|".join(["twenty " + w for w in ORD[:9]] + ["thirty first", "thirtieth"] + ORD)
    + r"|\d{1,2}(?:st|nd|rd|th)?)"
)


def integer(phrase):
    parts = phrase.lower().split()
    if not parts:
        return None
    for unit, scale in (("thousand", 1000), ("hundred", 100)):
        if unit in parts:
            i = parts.index(unit)
            a = integer(" ".join(parts[:i]))
            tail = parts[i + 1 :]
            if tail[:1] == ["and"]:
                tail = tail[1:]
            b = integer(" ".join(tail)) if tail else 0
            if a and a < (10 if scale == 100 else 1000) and b is not None and b < scale:
                return a * scale + b
            return None
    if len(parts) == 1:
        return (
            int(parts[0])
            if parts[0].isdigit() and len(parts[0]) < 10
            else DIGITS.get(parts[0])
        )
    if len(parts) == 2 and parts[0] in TENS and parts[1] in ONES[1:10]:
        return DIGITS[parts[0]] + DIGITS[parts[1]]
    return None


def quantities(text):
    def amount(m):
        n = integer(m[1])
        cents = integer(m[3]) if m[3] else 0
        if n is None or cents is None or cents > 99:
            return m[0]
        symbol = {"dollar": "$", "euro": "€"}[m[2].lower().rstrip("s")]
        return f"{symbol}{n:,}" + (f".{cents:02}" if m[3] else "")

    def date(m):
        month = m[1].title()
        d = m[2].lower()
        if d in ORD:
            day = ORD.index(d) + 1
        elif d.startswith("twenty "):
            day = 21 + ORD.index(d.split()[1])
        elif d.startswith("thirt"):
            day = 31 if d.endswith("first") else 30
        else:
            day = int(re.match(r"\d+", d)[0])
        year = None
        if m[3]:
            tail = m[3].lower()
            if tail.startswith(("twenty ", "nineteen ")):
                end = integer(tail.split(" ", 1)[1])
                if end is not None and 10 <= end < 100:
                    year = (2000 if tail.startswith("twenty ") else 1900) + end
            else:
                year = integer(tail)
            if year is None or not 1000 <= year <= 2999:
                return m[0]
        import calendar

        if (
            day < 1
            or day > calendar.monthrange(year or 2000, MONTHS.index(month) + 1)[1]
        ):
            return m[0]
        return f"{month} {day}" + (f", {year}" if year else "")

    text = re.sub(
        rf"\b({NUM}) (dollars?|euros?)(?: (?:and )?({NUM}) cents?)?\b",
        amount,
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        rf"\b({'|'.join(MONTHS)}) (?:the )?({DAY})(?:,? (\d{{4}}|(?:nineteen|twenty|two thousand) (?:and )?{NUM}))?\b",
        date,
        text,
        flags=re.IGNORECASE,
    )

    def unit(m):
        n = integer(m[1])
        if n is None:
            return m[0]
        suffix = m[2].lower()
        return f"{n:,}" + ("%" if suffix == "percent" else " " + suffix)

    text = re.sub(
        rf"\b({NUM}) (percent|minutes?|hours?|seconds?|days?|bytes?|gigabytes?|megabytes?|kilometers?)\b",
        unit,
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"\bversion ((?:\w+ point ){1,3}\w+)\b",
        lambda m: (
            m[0].split()[0]
            + " "
            + ".".join(str(integer(p)) for p in m[1].lower().split(" point "))
            if all(integer(p) is not None for p in m[1].lower().split(" point "))
            else m[0]
        ),
        text,
        flags=re.IGNORECASE,
    )
    return text


def replacements(text, config):
    mapping = config.get("replacements", {})
    if not mapping:
        return text
    if not isinstance(mapping, dict) or any(
        not k
        or not isinstance(v, str)
        or not v
        or any(not x.isprintable() for x in k + v)
        for k, v in mapping.items()
    ):
        raise ValueError("Invalid vocabulary")
    lut = {k.lower(): v for k, v in mapping.items()}
    pattern = (
        r"(?<![\w'])("
        + "|".join(map(re.escape, sorted(lut, key=len, reverse=True)))
        + r")(?![\w'])"
    )
    return re.sub(pattern, lambda m: lut[m[0].lower()], text, flags=re.IGNORECASE)


def render(seq, config=None, raw=False):
    if raw:
        return " ".join(t.text + t.mark for t in seq)
    config = config or {}
    cap = config.get("capitalize", True)
    punct = config.get("punctuate", True)
    if type(cap) != bool or type(punct) != bool:
        raise ValueError("Invalid formatting settings")
    paragraphs = []
    sentences = []
    current = []

    def finish(mark):
        if not current:
            return
        phrase = " ".join(current).rstrip(",")
        if cap:
            phrase = phrase[0].upper() + phrase[1:]
        phrase = replacements(quantities(phrase), config)
        if punct:
            phrase = re.sub(
                r"\b(?:Doctor|Mister|Professor) (?=[A-Z][a-z]+\b)",
                lambda m: {
                    "Doctor ": "Dr. ",
                    "Mister ": "Mr. ",
                    "Professor ": "Prof. ",
                }[m[0]],
                phrase,
            )
        if (
            punct
            and mark in ("", ".")
            and question(phrase)
            and "," not in " ".join(phrase.split()[1:3])
        ):
            mark = "?"
        sentences.append(phrase + ((mark or ".") if punct else ""))
        current.clear()

    def paragraph():
        if sentences:
            paragraphs.append(" ".join(sentences))
            sentences.clear()

    i = 0
    while i < len(seq):
        token = seq[i]
        key = token.key
        if (
            key == "new"
            and (
                not current
                or seq[i - 1].key
                not in ("a", "the", "this", "each", "another", "my", "your")
            )
            and i + 1 < len(seq)
            and seq[i + 1].key == "paragraph"
            and (current or sentences)
        ):
            finish("")
            paragraph()
            i += 2
            continue
        if (
            punct
            and len(current) >= 4
            and i + 1 < len(seq)
            and token.text
            in (
                "Who",
                "What",
                "How",
                "When",
                "Where",
                "Why",
                "Can",
                "Could",
                "Would",
                "Do",
                "Does",
                "Are",
                "Is",
                "Thank",
            )
            and (
                question(token.text + " " + seq[i + 1].text)
                or (key == "thank" and seq[i + 1].key == "you")
            )
        ):
            finish("")
        if punct and len(current) >= 4 and token.text in ("However", "Then"):
            finish("")
        if punct and len(current) >= 4 and token.text in ("But", "And", "So"):
            if not current[-1].endswith(","):
                current[-1] += ","
            token = Token(key, token.mark)
        text = token.text
        if cap and (key == "i" or text.lower().startswith(("i'", "i’"))):
            text = "I" + text[1:]
        if (
            punct
            and not current
            and key in ("however", "therefore", "meanwhile", "finally", "yes", "no")
            and i + 1 < len(seq)
            and not token.mark
        ) and (
            key not in ("yes", "no")
            or seq[i + 1].key
            in (
                "i",
                "we",
                "you",
                "it",
                "that",
                "they",
            )
        ):
            text += ","
        current.append(text + ("," if punct and token.mark == "," else ""))
        if token.mark in END:
            finish(token.mark)
            if len(sentences) >= 4 and sum(len(s.split()) for s in sentences) >= 75:
                paragraph()
        i += 1
    finish("")
    paragraph()
    return "\n\n".join(paragraphs)
