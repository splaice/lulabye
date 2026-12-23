"""Render CTC words without letting punctuation influence the lexical vote."""

import re

from voting import align, vote, words

WORD = re.compile(r"\d+%|[A-Za-z0-9]+(?:['’][a-zA-Z0-9]+)*")
MARK = re.compile(r"[,.!?]")
END = (".", "?", "!")


class Token:
    __slots__ = ("key", "mark", "text")

    def __init__(self, text, mark=""):
        self.text = text
        self.mark = mark
        self.key = words(text)[0]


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


def restore(fast, parakeet=None, medium=None, *, load_medium=None):
    a = tokens(fast)
    if parakeet is None:
        return a
    b = tokens(parakeet)
    primary = [t.key for t in a]
    other = [t.key for t in b]
    if primary == other:
        # No third vote can change the words. Keep both punctuation streams.
        keys = primary
        streams = (a, b, [None] * len(a))
    else:
        c = tokens(load_medium() if load_medium is not None else medium)
        keys = vote(primary, other, [t.key for t in c])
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


def choose_medium(fast, alt, packet):
    """Skip ELECTRA only when all possible choices give the same surface tokens."""
    from electra_runtime import parse_packet, select_chunks

    chunks = parse_packet(packet)
    count = 1
    for chunk in chunks:
        count *= len(chunk)
        if count > 32:
            return select_chunks(chunks)
    if count == 1:
        return " ".join(next(iter(chunk)) for chunk in chunks)

    # Bound the extra alignment work on long recordings and large candidate lists.
    longest = sum(max(len(t.split()) for t in chunk) for chunk in chunks)
    if max(longest, len(fast.split()), len(alt.split())) ** 2 * count > 12000:
        return select_chunks(chunks)
    from itertools import product

    first = None
    for parts in product(*chunks):
        candidate = " ".join(parts)
        surface = [(t.text, t.mark) for t in restore(fast, alt, candidate)]
        if first is None:
            first, result = surface, candidate
        elif surface != first:
            return select_chunks(chunks)
    return result


def question(sentence):
    sentence = re.sub(r"^(?:if|when|once) [^,]+, +", "", sentence, flags=re.IGNORECASE)
    prefix = re.sub(
        r"^(?:(?:hi|hello|hey|um|okay|ok|well|so|yes|no),? +)+", "", sentence.lower()
    )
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
            if (
                a
                and a < (100 if scale == 100 else 1000)
                and b is not None
                and b < scale
            ):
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


FILLERS = {"ah", "um", "uh", "uhm", "umm", "uhh"}
INTRO = {"hi", "hey", "hello", "okay", "ok", "well", "yes", "no", "so", "thanks"}
DAYS = {
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
    "today",
    "tomorrow",
    "yesterday",
}
COLORS = {
    "red",
    "blue",
    "green",
    "yellow",
    "black",
    "white",
    "purple",
    "orange",
    "pink",
    "gray",
    "grey",
    "brown",
}
REPAIRS = (
    ("no", "make", "that"),
    ("sorry", "make", "that"),
    ("make", "that"),
    ("i", "mean"),
    ("sorry",),
    ("scratch", "that"),
)


REPAIR_STARTS = {cue[0] for cue in REPAIRS}


def without_fillers(seq):
    out = []
    for i, t in enumerate(seq):
        before = out[-1] if out else None
        after = seq[i + 1] if i + 1 < len(seq) else None
        if (
            t.key not in FILLERS
            or (
                t.key == "ah"
                and not (
                    before
                    and after
                    and before.mark == ","
                    and t.mark == ","
                    and before.key
                    in {
                        "that",
                        "because",
                        "if",
                        "and",
                        "but",
                        "so",
                        "to",
                        "i",
                        "we",
                        "they",
                        "you",
                        "he",
                        "she",
                        "was",
                        "is",
                        "can",
                        "should",
                        "would",
                        "could",
                    }
                )
            )
            or t.text.isupper()
            or (
                before
                and before.key
                in {
                    "word",
                    "say",
                    "says",
                    "said",
                    "spell",
                    "spelled",
                    "type",
                    "write",
                    "an",
                    "the",
                    "called",
                    "quote",
                    "letter",
                    "sound",
                    "means",
                    "uh",
                }
            )
            or (
                after
                and after.key in {"huh", "oh", "uh", "means", "stands"}
                and t.key == "uh"
            )
            or (after and after.key in {"means", "stands"})
        ):
            # A pronoun restart separated by hesitation is usually a false start.
            if (
                before
                and i
                and seq[i - 1].key in FILLERS
                and before.mark not in END
                and before.key == t.key
                and t.key in {"i", "we", "you", "they", "he", "she"}
            ):
                out.pop()
            out.append(t)
            continue
        if before and before.mark not in END:
            if t.mark in END:
                out[-1] = Token(before.text, t.mark)
            elif (
                before.mark == ","
                and before.key not in INTRO
                and after
                and not question(" ".join(x.text for x in seq[i + 1 : i + 5]))
            ):
                out[-1] = Token(before.text)
    return out or seq


def same_kind(old, new):
    for group in (DAYS, COLORS):
        if old in group and new in group:
            return True
    return (old in DIGITS or old.isdecimal()) and (new in DIGITS or new.isdecimal())


def correct(seq):
    # Replace one value only. Never infer how much of a preceding clause to erase.
    out = []
    keys = [t.key for t in seq]
    i = 0
    while i < len(seq):
        if keys[i] not in REPAIR_STARTS:
            out.append(seq[i])
            i += 1
            continue
        for cue in REPAIRS:
            j = i + len(cue)
            if not out or j >= len(seq) or tuple(keys[i:j]) != cue:
                continue
            if out[-1].mark in END or any(t.mark in END for t in seq[i:j]):
                continue
            old, new = out[-1].key, keys[j]
            if not same_kind(old, new):
                continue
            if old in DIGITS or old.isdecimal():
                left = out[-2].key if len(out) > 1 else ""
                right = keys[j + 1] if j + 1 < len(seq) else ""
                if any(
                    x in DIGITS
                    or x.isdecimal()
                    or x in {"hundred", "thousand", "million", "point"}
                    for x in (left, right)
                ):
                    continue
            out[-1] = seq[j]
            i = j + 1
            break
        else:
            out.append(seq[i])
            i += 1
    return out


HOURS = set(ONES[1:13]) | {str(i) for i in range(1, 13)}
MODALS = {"should", "could", "would", "might", "must", "will"}
TECH = {
    "cpu",
    "gpu",
    "npu",
    "processor",
    "inference",
    "openai",
    "github",
    "intel",
    "accelerator",
    "driver",
    "linux",
}


def appointment_hour(sentence):
    """Return the index of the only unambiguous hour in the previous sentence."""
    keys = [t.key for t in sentence]
    values = [i for i, k in enumerate(keys) if k in DIGITS or k.isdecimal()]
    if len(values) != 1:
        return None
    i = values[0]
    if not i or keys[i - 1] != "at" or keys[i] not in HOURS:
        return None
    tail = " ".join(keys[i + 1 :])
    if tail in {
        "in the morning",
        "in the afternoon",
        "in the evening",
        "at night",
        "oclock",
        "am",
        "pm",
    }:
        return i
    appointments = {
        "meet",
        "meeting",
        "call",
        "start",
        "starts",
        "arrive",
        "leave",
        "dinner",
        "lunch",
        "appointment",
    }
    if not tail and appointments.intersection(keys[:i]):
        return i
    return None


def revise_time(seq):
    """Apply only a standalone 'make that four' after a complete statement."""
    out = []
    start = 0
    i = 0
    while i < len(seq):
        if out and out[-1].mark == "." and seq[i].key in {"actually", "make"}:
            cue = i + int(seq[i].key == "actually" and seq[i].mark in ("", ",", "."))
            repair = seq[cue : cue + 3]
            if (
                len(repair) == 3
                and [t.key for t in repair[:2]] == ["make", "that"]
                and not any(t.mark for t in repair[:2])
                and repair[2].key in HOURS
                and (
                    repair[2].mark == "."
                    or (not repair[2].mark and cue + 3 == len(seq))
                )
            ):
                hour = appointment_hour(out[start:])
                if hour is not None:
                    out[start + hour] = Token(
                        repair[2].text.lower(), out[start + hour].mark
                    )
                    i = cue + 3
                    continue
        if out and out[-1].mark in END:
            start = len(out)
        out.append(seq[i])
        i += 1
    return out


def repair_boundaries(seq):
    """Keep a relative clause attached to a question, and separate a new statement."""
    out = []
    start = 0
    for i, t in enumerate(seq):
        if (
            out
            and out[-1].mark == "?"
            and out[-1].key in {"else", "anything", "something", "anyone"}
            and t.key in {"i", "you", "we", "they"}
            and i + 1 < len(seq)
            and seq[i + 1].key in MODALS
        ):
            end = next((u.mark for u in seq[i + 1 : i + 15] if u.mark in END), None)
            if end == "?":
                out[-1] = Token(out[-1].text)
                if t.key != "i":
                    t = Token(t.text.lower(), t.mark)
        if out and out[-1].mark in END:
            start = i
        if (
            i - start >= 3
            and t.key in {"thats", "its", "heres"}
            and t.text[0].isupper()
            and out[-1].key in {"dollar", "dollars", "euro", "euros", "percent"}
            and not out[-1].mark
        ):
            out[-1] = Token(out[-1].text, ".")
            start = i
        out.append(t)
    return out


def repair_words(text):
    # Keep genuine initials, names and code intact outside narrow contexts.
    text = re.sub(
        r"\bshoud\b(?= (?:we|I|you|they|he|she|it)\b)",
        lambda m: "Should" if m[0][0].isupper() else "should",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"\b(should|could|would|might|must|will) e (?=[a-z]+ing\b)",
        r"\1 be ",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\bcorrecty\b", "correctly", text, flags=re.IGNORECASE)
    text = re.sub(
        r"\b((?:push|pushed|pushing|commit|upload|publish) (?:[\w']+ ){0,5}to )geub\b",
        r"\1GitHub",
        text,
        flags=re.IGNORECASE,
    )
    return text


def starts_turn(current, seq, i):
    if not current or i + 1 >= len(seq):
        return False
    token = seq[i]
    comma = current[-1].endswith(",")
    if not comma and not token.text[0].isupper():
        return False
    if len(current) < 2 or (len(current) < 4 and not comma):
        return False
    if all(w.rstrip(",").lower() in INTRO for w in current):
        return False
    prefix = " ".join(t.text for t in seq[i : i + 5])
    if token.key == "thank" and seq[i + 1].key == "you":
        return bool(question(" ".join(current))) or token.text == "Thank"
    if not question(prefix) or token.key in INTRO:
        return False
    # A lowercase auxiliary after a comma may still belong to the subject
    # ("That, after all, is the point"). Require a direct conversational cue.
    if not token.text[0].isupper() and not (
        token.key in {"how", "hows", "what", "whats", "where", "wheres", "why", "when"}
        or (
            token.key
            in {"can", "could", "would", "will", "do", "did", "are", "have", "should"}
            and seq[i + 1].key in {"you", "i", "we"}
        )
    ):
        return False
    if current[-1].rstrip(",").lower() in {
        "and",
        "or",
        "but",
        "because",
        "if",
        "that",
        "whether",
        "wonder",
        "know",
        "ask",
        "asked",
        "say",
        "says",
        "said",
        "like",
        "about",
    }:
        return False
    return current[0].lower().rstrip(",") not in {
        "if",
        "when",
        "while",
        "unless",
        "before",
        "after",
        "since",
        "although",
        "once",
        "until",
        "given",
        "assuming",
    }


def code_text(seq, config):
    # Only named symbols change. Do not invent capitalization, punctuation,
    # numbers, paragraphs or speech repairs in an identifier or code snippet.
    text = " ".join(t.text for t in seq)
    symbols = {
        "underscore": "_",
        "dot": ".",
        "slash": "/",
        "dash": "-",
        "open paren": "(",
        "close paren": ")",
    }
    text = re.sub(
        r"\b(?:underscore|dot|slash|dash|open paren|close paren)\b",
        lambda m: symbols[m[0].lower()],
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r" *([_./-]) *", r"\1", text)
    text = re.sub(r" *\( *", "(", text)
    text = re.sub(r" *\)", ")", text)
    return replacements(text, config)


def email_text(text):
    # Only split an explicit greeting and a short named sign-off.
    text = re.sub(
        r"^(Hi|Hello|Dear) ([A-Z][a-z]+)[,.] +([a-zA-Z])",
        lambda m: f"{m[1]} {m[2]},\n\n{m[3].upper()}",
        text,
    )
    return re.sub(
        r"(?<=[.?!]) +((?:Thanks|Regards|Best),? [A-Z][a-z]+)\.$", r"\n\n\1", text
    )


def faithful(text):
    """Allow sentence punctuation and case only. Fall back on any lexical change."""
    result = render(tokens(text), punctuation_only=True)

    def wording(s):
        return [w.rstrip(".,!?").casefold() for w in s.split()]

    return result if result and wording(result) == wording(text) else text


def render(seq, config=None, raw=False, *, punctuation_only=False):
    if raw:
        return " ".join(t.text + t.mark for t in seq)
    config = config or {}
    style = config.get("style", "prose")
    if style == "code":
        return code_text(seq, config)
    if style not in ("prose", "chat", "email"):
        raise ValueError("Unknown dictation style")
    cap = config.get("capitalize", True)
    punct = config.get("punctuate", True)
    fillers = config.get("remove_fillers", True)
    repairs = config.get("self_correct", True)
    if not all(type(v) is bool for v in (cap, punct, fillers, repairs)):
        raise ValueError("Invalid formatting settings")
    spelling = config.get("repair_spelling", True)
    if type(spelling) is not bool:
        raise ValueError("Invalid spelling setting")
    if punctuation_only:
        fillers = repairs = spelling = False
    if punct:
        seq = repair_boundaries(seq)
    if fillers and any(t.key in FILLERS for t in seq):
        seq = without_fillers(seq)
    if repairs and any(t.key in REPAIR_STARTS for t in seq):
        seq = correct(seq)
        if any(t.key == "make" for t in seq):
            seq = revise_time(seq)
    paragraphs = []
    sentences = []
    current = []

    def finish(mark):
        if not current:
            return
        phrase = " ".join(current).rstrip(",")
        if cap:
            phrase = phrase[0].upper() + phrase[1:]
        if spelling:
            phrase = repair_words(phrase)
        if punct:
            phrase = re.sub(
                r"(?<!,) (or (?:should|could|would|will) (?:we|you|they|I)\b)",
                r", \1",
                phrase,
            )
            phrase = re.sub(
                r"(?<!,) and (I (?:wanted|thought|decided|needed)\b)",
                r", and \1",
                phrase,
            )
            phrase = re.sub(
                r"(?i)\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday), at ",
                r"\1 at ",
                phrase,
            )
            phrase = re.sub(
                r"\b(correctly|working|ready|okay) right$", r"\1, right", phrase
            )
        if not punctuation_only:
            phrase = replacements(quantities(phrase), config)
        if punct and not punctuation_only:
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
            and (
                question(phrase)
                or re.search(
                    r", (?:right|isn't it|don't you|aren't you|won't you|can we|shall we)$",
                    phrase,
                    re.IGNORECASE,
                )
            )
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
            spelling
            and token.text == "MP"
            and i
            and seq[i - 1].key in {"the", "our", "my"}
            and any(x.key in TECH for x in seq[max(0, i - 15) : i + 8])
            and re.match(
                r"(?:(?:is|was) )?(?:working|running|enabled|available|detected|driver|inference)\b",
                " ".join(x.key for x in seq[i + 1 : i + 3]),
            )
        ):
            token = Token("NPU", token.mark)
        if (
            not punctuation_only
            and key == "new"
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
        if punct and starts_turn(current, seq, i):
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
            and key
            in (
                "however",
                "therefore",
                "meanwhile",
                "finally",
                "yes",
                "no",
                "okay",
                "ok",
            )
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
            if (
                not punctuation_only
                and len(sentences) >= 4
                and sum(len(s.split()) for s in sentences) >= 75
            ):
                paragraph()
        i += 1
    finish("")
    paragraph()
    text = "\n\n".join(paragraphs)
    if style == "email" and punct:
        return email_text(text)
    if style == "chat" and len(seq) <= 8 and not any(t.mark in END for t in seq[:-1]):
        return text.removesuffix(".")
    return text


def typing_text(text, settings):
    """Represent paragraph boundaries without typing a Return key."""
    mode = settings.get("paragraph_separator", "unicode")
    if (
        mode not in ("unicode", "space")
        or not text
        or not text.replace("\n\n", " ").isprintable()
    ):
        raise ValueError("Invalid typed text or paragraph setting")
    return text.replace("\n\n", "\u2029" if mode == "unicode" else " ")
