"""Proposals of graphics from the transcript: coin mentions -> coin logo, topic words -> emoji icon.

Deterministic and free (no LLM). Proposals are shown as unapproved (AI colour) in the editor.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

# Symbols that are also common words (EN/PL): matched only by full coin name, never by symbol.
STOP_SYMBOLS = {
    "the", "for", "one", "link", "near", "ton", "dot", "flow", "rose", "core", "gas", "bone", "sun", "ray",
    "beam", "cake", "gala", "ace", "not", "sand", "mask", "ftt", "pol", "ape", "max", "key", "big", "eur",
    "usd", "pln", "all", "any", "new", "win", "fun", "pro", "top", "act", "hot", "joe", "ark", "ont", "pyth",
    "ena", "sei", "render", "story", "jup", "wif", "mew", "ondo", "aave", "tao", "kas", "om", "op", "ar",
    "s", "pi",
    "nie", "tak", "jak", "dla", "pod", "nad", "bez", "czy", "ile", "raz", "rok", "dni", "tam", "tez",
}  # fmt: skip

# Coin names that are ordinary words: never matched by name.
COMMON_NAMES = {
    "story", "render", "optimism", "immutable", "stellar", "quant", "flare", "sonic", "maker", "usual",
    "movement", "gate", "mantle", "stacks", "jupiter", "polygon", "official", "world", "internet", "bridged",
    "wrapped", "staked", "status", "origin", "harmony", "kinetic", "pundi", "celo", "theta", "dash", "zcash",
}  # fmt: skip

# Extra spellings (diacritics removed, lower case).
ALIASES = {
    "bitcoin": ("bitkoin", "bitek", "btc", "bitcoin"),
    "ethereum": ("eth", "eter", "etherium", "ether", "ethereum"),
    "ripple": ("xrp", "ripple"),
    "solana": ("sol", "solana"),
    "dogecoin": ("doge", "dogecoin", "dogekoin"),
    "binancecoin": ("bnb",),
    "cardano": ("ada", "cardano"),
    "tether": ("usdt", "tether"),
}

# Topic stems (diacritics removed) -> Iconify icon (Noto emoji, Apache-2.0).
TOPICS: list[tuple[tuple[str, ...], str, str]] = [
    (("rakiet", "rocket", "moon", "ksiezyc"), "noto:rocket", "Rakieta"),
    (("wzrost", "wzrosl", "rosnie", "rosna", "pompa", "pompuj", "pump", "bull", "hossa", "ath"),
     "noto:chart-increasing", "Wzrost"),
    (("spad", "dump", "bear", "bessa", "krach", "crash", "tanie"), "noto:chart-decreasing", "Spadek"),
    (("uwag", "ostrzez", "warning", "ryzyk", "risk", "niebezpiecz", "scam"), "noto:warning", "Uwaga"),
    (("pieniad", "kasa", "kase", "money", "zysk", "profit", "zarobi", "dolar", "dollar"),
     "noto:money-bag", "Pieniądze"),
    (("ogien", "fire", "goraco", "hot"), "noto:fire", "Ogień"),
    (("pomysl", "idea", "strategi"), "noto:light-bulb", "Pomysł"),
    (("cel", "target", "take profit"), "noto:direct-hit", "Cel"),
    (("gield", "exchange", "platform"), "noto:bank", "Giełda"),
    (("telefon", "phone", "aplikac", "app"), "noto:mobile-phone", "Telefon"),
]  # fmt: skip

ICON_URL = "https://api.iconify.design/{prefix}/{name}.svg"
MIN_GAP_MS = 3500
MAX_PROPOSALS = 8


def norm(word: str) -> str:
    w = unicodedata.normalize("NFKD", word.lower().replace("ł", "l"))
    w = "".join(c for c in w if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "", w)


@dataclass
class Coin:
    id: str
    symbol: str
    name: str
    image: str


def coin_matcher(coins: list[Coin]):  # -> Callable[[str], Coin | None]
    exact: dict[str, Coin] = {}
    stems: list[tuple[str, Coin]] = []
    for c in coins:  # ordered by market cap: the first wins on collisions
        sym = norm(c.symbol)
        if len(sym) >= 3 and sym not in STOP_SYMBOLS:
            exact.setdefault(sym, c)
        for alias in ALIASES.get(c.id, ()):
            exact.setdefault(alias, c)
        name = norm(c.name)
        if " " in c.name.strip() or len(name) < 4 or name in COMMON_NAMES:
            continue
        exact.setdefault(name, c)
        stem = name.rstrip("aeiouy") if len(name) > 5 else name
        stems.append((stem, c))

    def match(word: str) -> Coin | None:
        w = norm(word)
        if not w:
            return None
        if w in exact:
            return exact[w]
        for stem, c in stems:
            if w.startswith(stem) and len(w) - len(stem) <= 3:
                return c
        return None

    return match


def topic_for(word: str) -> tuple[str, str] | None:
    w = norm(word)
    if len(w) < 3:
        return None
    for stems, icon, label in TOPICS:
        if any(w.startswith(s) for s in stems if " " not in s):
            return icon, label
    return None


def propose(words: list[dict[str, Any]], coins: list[Coin], *, with_topics: bool = True) -> list[dict[str, Any]]:
    """Return proposals ``{key, kind, label, url, at_ms, word}`` ordered by time."""
    match = coin_matcher(coins)
    used: set[str] = set()
    out: list[dict[str, Any]] = []
    last_at = -MIN_GAP_MS
    for w in words:
        at = int(w["start_ms"])
        if at - last_at < MIN_GAP_MS:
            continue
        coin = match(w["text"])
        if coin and f"coin:{coin.id}" not in used:
            key = f"coin:{coin.id}"
            out.append({"key": key, "kind": "coin", "label": coin.name, "url": coin.image, "at_ms": at,
                        "word": w["text"], "coin_id": coin.id, "symbol": coin.symbol})  # fmt: skip
        elif with_topics and (t := topic_for(w["text"])) and f"icon:{t[0]}" not in used:
            key = f"icon:{t[0]}"
            prefix, name = t[0].split(":", 1)
            out.append({"key": key, "kind": "icon", "label": t[1], "url": ICON_URL.format(prefix=prefix, name=name),
                        "at_ms": at, "word": w["text"]})  # fmt: skip
        else:
            continue
        used.add(out[-1]["key"])
        last_at = at
        if len(out) >= MAX_PROPOSALS:
            break
    return out
