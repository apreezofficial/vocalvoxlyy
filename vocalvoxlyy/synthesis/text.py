"""English text normalization and long-text chunking.

Speech models read digits and symbols unreliably, so numbers, dates, times,
currencies and percentages are spelled out first. Tags such as ``[laugh]`` are
passed through untouched.
"""

import re
import unicodedata

from num2words import num2words

_CURRENCIES = {
    "$": ("dollar", "dollars", "cent", "cents"),
    "£": ("pound", "pounds", "penny", "pence"),
    "€": ("euro", "euros", "cent", "cents"),
    "₦": ("naira", "naira", "kobo", "kobo"),
    "₵": ("cedi", "cedis", "pesewa", "pesewas"),
    "₹": ("rupee", "rupees", "paisa", "paise"),
}
_CODES = {"USD": "$", "GBP": "£", "EUR": "€", "NGN": "₦", "GHS": "₵", "INR": "₹"}
_MAGNITUDES = {"k": "thousand", "m": "million", "bn": "billion", "b": "billion",
               "thousand": "thousand", "million": "million", "billion": "billion", "trillion": "trillion"}
_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December")
_ABBREVIATIONS = {"Dr.": "Doctor", "Mr.": "Mister", "Mrs.": "Missus", "Prof.": "Professor",
                  "e.g.": "for example", "i.e.": "that is", "etc.": "et cetera", "vs.": "versus"}
_NUMBER = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
# A dot followed by one of these is very unlikely to end a sentence.
_NO_BREAK = ("Dr.", "Mr.", "Mrs.", "Ms.", "Prof.", "St.", "e.g.", "i.e.", "vs.")


def _words(value: str) -> str:
    value = value.replace(",", "")
    if len(value) > 15:  # long identifiers are read digit by digit
        return " ".join(num2words(int(c)) for c in value if c.isdigit())
    if "." in value:
        whole, fraction = value.split(".", 1)
        return f"{_words(whole)} point {' '.join(num2words(int(c)) for c in fraction)}"
    if len(value) > 1 and value.startswith("0"):
        return " ".join(num2words(int(c)) for c in value)
    return num2words(int(value)).replace(",", "")


def _money(symbol: str, amount: str, magnitude: str = None) -> str:
    one, many, sub_one, sub_many = _CURRENCIES[symbol]
    amount = amount.replace(",", "")
    if magnitude:
        return f"{_words(amount)} {_MAGNITUDES[magnitude.lower()]} {many}"
    whole, _, fraction = amount.partition(".")
    if len(fraction) > 2:
        return f"{_words(amount)} {many}"
    cents = int(fraction.ljust(2, "0")) if fraction else 0
    main = f"{_words(whole)} {one if int(whole) == 1 else many}"
    if not cents:
        return main
    sub = f"{num2words(cents)} {sub_one if cents == 1 else sub_many}"
    return sub if int(whole) == 0 else f"{main} and {sub}"


def _year(value: int) -> str:
    return num2words(value, to="year").replace(",", "")


def _date(year: int, month: int, day: int) -> str:
    return f"{_MONTHS[month - 1]} {num2words(day, to='ordinal')}, {_year(year)}"


def _iso_date(match):
    year, month, day = (int(g) for g in match.groups())
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return match.group(0)
    return _date(year, month, day)


def _time(match):
    hour, minute, suffix = int(match.group(1)), int(match.group(2)), match.group(3)
    if hour > 23 or minute > 59:
        return match.group(0)
    if minute == 0:
        spoken = num2words(hour) + ("" if suffix or hour > 12 else " o'clock")
    elif minute < 10:
        spoken = f"{num2words(hour)} oh {num2words(minute)}"
    else:
        spoken = f"{num2words(hour)} {num2words(minute)}"
    if suffix:
        spoken += " " + ("A M" if suffix.lower().startswith("a") else "P M")
    return spoken


def normalize_text(text: str) -> str:
    """Rewrite ``text`` the way it should be read aloud. Paragraph breaks are kept."""
    text = unicodedata.normalize("NFC", text)
    text = "".join(c for c in text if c in "\n\t" or unicodedata.category(c)[0] != "C")
    for short, long in _ABBREVIATIONS.items():
        text = re.sub(rf"(?<!\w){re.escape(short)}", long, text)

    symbols = re.escape("".join(_CURRENCIES))
    codes = "|".join(_CODES)
    text = re.sub(rf"\b({codes})\s?(?=\d)", lambda m: _CODES[m.group(1)], text)
    text = re.sub(rf"([{symbols}])\s?({_NUMBER})(?:\s?(thousand|million|billion|trillion|bn|[kKmMbB])\b)?",
                  lambda m: _money(m.group(1), m.group(2), m.group(3)), text)
    text = re.sub(r"\b(\d{4})-(\d{2})-(\d{2})\b", _iso_date, text)
    text = re.sub(r"\b(\d{1,2}):(\d{2})(?:\s?([AaPp])\.?[Mm]\b\.?)?",
                  lambda m: _time(m), text)
    text = re.sub(rf"({_NUMBER})\s?%", lambda m: f"{_words(m.group(1))} percent", text)
    text = re.sub(r"\b(\d+)(st|nd|rd|th)\b", lambda m: num2words(int(m.group(1)), to="ordinal"), text)
    text = re.sub(r"\b(1[89]\d\d|20\d\d)s\b", lambda m: re.sub(r"y$", "ie", _year(int(m.group(1)))) + "s", text)
    # Bare four-digit 1900-2099 is most often a year.
    text = re.sub(r"(?<![\d.,])(19\d\d|20\d\d)(?![\d]|[.,]\d)", lambda m: _year(int(m.group(1))), text)
    text = re.sub(r"(?<![\w.])-(?=\d)", "minus ", text)
    text = re.sub(rf"(?:{_NUMBER})", lambda m: f" {_words(m.group(0))} ", text)
    text = text.replace("&", " and ")

    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" ([.,;:!?)\]])", r"\1", text)
    text = re.sub(r"([(\[]) ", r"\1", text)
    text = re.sub(r" ?\n ?", "\n", text)
    text = re.sub(r"\n{2,}", "\n\n", text)
    return text.strip()


def _split_long(sentence: str, limit: int) -> list:
    """Split an over-long sentence at clause marks, then spaces."""
    parts = []
    while len(sentence) > limit:
        window = sentence[: limit + 1]
        cut = max(window.rfind(mark) + 1 for mark in (", ", "; ", ": ", " - ", "— "))
        if cut <= limit // 3:
            cut = window.rfind(" ")
        if cut <= 0:
            cut = limit
        parts.append(sentence[:cut].strip())
        sentence = sentence[cut:].strip()
    if sentence:
        parts.append(sentence)
    return parts


def chunk_text(text: str, limit: int = 250) -> list:
    """Split into ``(chunk, ends_paragraph)`` pairs no longer than ``limit``."""
    chunks = []
    for paragraph in re.split(r"\n\s*\n", text):
        paragraph = " ".join(paragraph.split())
        if not paragraph:
            continue
        sentences = []
        for piece in re.split(r"(?<=[.!?])\s+|(?<=[.!?][\"'])\s+", paragraph):
            if sentences and sentences[-1].endswith(_NO_BREAK):
                sentences[-1] += " " + piece
            else:
                sentences.append(piece)
        current = ""
        grouped = []
        for sentence in sentences:
            for part in _split_long(sentence, limit):
                if current and len(current) + 1 + len(part) > limit:
                    grouped.append(current)
                    current = part
                else:
                    current = f"{current} {part}".strip()
        if current:
            grouped.append(current)
        chunks += [(c, i == len(grouped) - 1) for i, c in enumerate(grouped)]
    return chunks
