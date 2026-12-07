"""Coin mentions in a transcript (CoinGecko list): symbols, names, Polish spellings."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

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
