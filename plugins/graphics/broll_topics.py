"""B-roll topics without AI (ADR 0007 §8): a spoken Polish word -> an English stock search phrase.

Stock libraries answer English phrases best. Politics, war and people's names are left out on
purpose: those clips need a careful human choice (licences forbid political endorsement, and
recognisable people need consent). Coins get their own badges, not b-roll.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from keywords import norm


@dataclass(frozen=True)
class Topic:
    id: str
    query: str
    prefixes: tuple[str, ...] = ()
    exact: tuple[str, ...] = ()

    def matches(self, w: str) -> bool:
        return w in self.exact or any(w.startswith(p) for p in self.prefixes)


# Order matters: the first topic that matches a word wins ("bankructwo" before "bank").
TOPICS: tuple[Topic, ...] = (
    Topic("bankruptcy", "closed shop bankruptcy", ("bankruc", "bankrut", "upadlosc")),
    Topic("stock_market", "stock market trading screen", ("gield", "gielda", "gieldy", "wallstreet", "nasdaq")),
    Topic("inflation", "supermarket prices inflation", ("inflacj", "drozyzn")),
    Topic("bank", "bank building", exact=("bank", "banki", "banku", "bankow", "bankach", "bankom", "bankami")),
    Topic("gold", "gold bars", exact=("zloto", "zlota", "zlocie", "zlotem")),
    Topic("oil", "oil refinery", ("naft",), ("ropa", "ropy", "ropie", "rope")),
    Topic("dollar", "dollar bills", ("dolar",)),
    Topic("zloty", "polish zloty banknotes", ("zlotowk", "zlotych")),
    Topic("fed", "federal reserve building", ("rezerwyfederaln",), ("fed", "fedu", "powell")),
    Topic("real_estate", "apartment buildings city", ("nieruchomosc", "mieszkan", "deweloper")),
    Topic("mortgage", "house keys mortgage", ("kredyt", "hipotek")),
    Topic("china", "shanghai city skyline", ("chin", "pekin", "szanghaj")),
    Topic("usa", "new york city skyline", ("ameryk", "nowyjork", "nowegojorku"), ("usa",)),
    Topic("mining", "crypto mining rigs", ("kopaln", "koparki", "koparek", "mining")),
    Topic("ai", "artificial intelligence technology", ("sztuczneji", "chatgpt"), ("ai",)),
    Topic("tax", "tax documents calculator", ("podatk", "podatek", "fiskus")),
    Topic("cash", "counting cash money", ("pieniadz", "gotowk")),
    Topic("energy", "power lines energy", ("energi", "elektrown")),
    Topic("savings", "piggy bank savings", ("oszczedz",)),
    Topic("pension", "retirement elderly couple", ("emerytur",)),
    Topic("blockchain", "blockchain network technology", ("blockchain", "blokchain")),
    Topic("hacker", "hacker computer code", ("haker", "hakerz", "scam", "oszust")),
    Topic("car", "electric car driving", ("samochod", "tesl")),
    Topic("unemployment", "job center office", ("bezroboc",)),
)


def broll_talks(words: list[dict[str, Any]]) -> list[tuple[int, Topic, str]]:
    """First mention of each topic: (time, topic, the word as said), in time order."""
    seen: set[str] = set()
    out = []
    for w in words:
        n = norm(w["text"])
        if len(n) < 2:
            continue
        for t in TOPICS:
            if t.id not in seen and t.matches(n):
                seen.add(t.id)
                out.append((int(w["start_ms"]), t, w["text"]))
                break
    return out
