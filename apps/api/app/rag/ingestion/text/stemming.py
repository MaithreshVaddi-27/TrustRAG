"""Thread-local Porter stemmer (Martin Porter, 1980)."""

from __future__ import annotations

import threading
from typing import cast

# ─── Porter Stemmer Implementation ────────────────────────────────────────────


class PorterStemmer:
    """
    Canonical rule-based Porter Stemmer for English (Martin Porter, 1980).

    Reduces inflected and derived words to their base morphological stem.
    Guarantees consistent, stateless stemming for both index and query representations.
    """

    def __init__(self) -> None:
        self.b = ""
        self.k = 0
        self.k0 = 0
        self.j = 0

    def _cons(self, i: int) -> bool:
        if self.b[i] in "aeiou":
            return False
        if self.b[i] == "y":
            if i == self.k0:
                return True
            return not self._cons(i - 1)
        return True

    def _m(self) -> int:
        n = 0
        i = self.k0
        while True:
            if i > self.j:
                return n
            if not self._cons(i):
                break
            i += 1
        i += 1
        while True:
            while True:
                if i > self.j:
                    return n
                if self._cons(i):
                    break
                i += 1
            i += 1
            n += 1
            while True:
                if i > self.j:
                    return n
                if not self._cons(i):
                    break
                i += 1
            i += 1

    def _vowelinstem(self) -> bool:
        return any(not self._cons(i) for i in range(self.k0, self.j + 1))

    def _doublec(self, i: int) -> bool:
        if i < self.k0 + 1:
            return False
        if self.b[i] != self.b[i - 1]:
            return False
        return self._cons(i)

    def _cvc(self, i: int) -> bool:
        if i < self.k0 + 2 or not self._cons(i) or self._cons(i - 1) or not self._cons(i - 2):
            return False
        ch = self.b[i]
        return ch not in "wxy"

    def _ends(self, s: str) -> bool:
        length = len(s)
        o = self.k - length + 1
        if o < self.k0:
            return False
        if self.b[o : self.k + 1] != s:
            return False
        self.j = self.k - length
        return True

    def _setto(self, s: str) -> None:
        length = len(s)
        o = self.j + 1
        self.b = self.b[:o] + s + self.b[o + length :]
        self.k = self.j + length

    def _r(self, s: str) -> None:
        if self._m() > 0:
            self._setto(s)

    def _step1ab(self) -> None:
        if self.b[self.k] == "s":
            if self._ends("sses"):
                self.k -= 2
            elif self._ends("ies"):
                self._setto("i")
            elif self.b[self.k - 1] != "s":
                self.k -= 1
        if self._ends("eed"):
            if self._m() > 0:
                self.k -= 1
        elif (self._ends("ed") or self._ends("ing")) and self._vowelinstem():
            self.k = self.j
            if self._ends("at"):
                self._setto("ate")
            elif self._ends("bl"):
                self._setto("ble")
            elif self._ends("iz"):
                self._setto("ize")
            elif self._doublec(self.k):
                self.k -= 1
                ch = self.b[self.k]
                if ch in "lsz":
                    self.k += 1
            elif self._m() == 1 and self._cvc(self.k):
                self._setto("e")

    def _step1c(self) -> None:
        if self._ends("y") and self._vowelinstem():
            self.b = self.b[: self.k] + "i" + self.b[self.k + 1 :]

    def _step2(self) -> None:
        if self.k <= self.k0:
            return
        c = self.b[self.k - 1]
        if c == "a":
            if self._ends("ational"):
                self._r("ate")
            elif self._ends("tional"):
                self._r("tion")
        elif c == "c":
            if self._ends("enci"):
                self._r("ence")
            elif self._ends("anci"):
                self._r("ance")
        elif c == "e":
            if self._ends("izer"):
                self._r("ize")
        elif c == "l":
            if self._ends("bli"):
                self._r("ble")
            elif self._ends("alli"):
                self._r("al")
            elif self._ends("entli"):
                self._r("ent")
            elif self._ends("eli"):
                self._r("e")
            elif self._ends("ousli"):
                self._r("ous")
        elif c == "o":
            if self._ends("ization"):
                self._r("ize")
            elif self._ends("ation") or self._ends("ator"):
                self._r("ate")
        elif c == "s":
            if self._ends("alism"):
                self._r("al")
            elif self._ends("iveness"):
                self._r("ive")
            elif self._ends("fulness"):
                self._r("ful")
            elif self._ends("ousness"):
                self._r("ous")
        elif c == "t":
            if self._ends("aliti"):
                self._r("al")
            elif self._ends("iviti"):
                self._r("ive")
            elif self._ends("biliti"):
                self._r("ble")
        elif c == "g" and self._ends("logi"):
            self._r("log")

    def _step3(self) -> None:
        if self.k <= self.k0:
            return
        c = self.b[self.k]
        if c == "e":
            if self._ends("icate"):
                self._r("ic")
            elif self._ends("ative"):
                self._r("")
            elif self._ends("alize"):
                self._r("al")
        elif c == "i":
            if self._ends("iciti"):
                self._r("ic")
        elif c == "l":
            if self._ends("ical"):
                self._r("ic")
            elif self._ends("ful"):
                self._r("")
        elif c == "s" and self._ends("ness"):
            self._r("")

    def _step4(self) -> None:
        if self.k <= self.k0:
            return
        c = self.b[self.k - 1]
        if c == "a":
            if not self._ends("al"):
                return
        elif c == "c":
            if not (self._ends("ance") or self._ends("ence")):
                return
        elif c == "e":
            if not self._ends("er"):
                return
        elif c == "i":
            if not self._ends("ic"):
                return
        elif c == "l":
            if not (self._ends("able") or self._ends("ible")):
                return
        elif c == "n":
            n_suffixes = ("ant", "ement", "ment", "ent")
            if not any(self._ends(s) for s in n_suffixes):
                return
        elif c == "o":
            if (self._ends("ion") and self.j >= self.k0 and self.b[self.j] in "st") or self._ends(
                "ou"
            ):
                pass
            else:
                return
        elif c == "s":
            if not self._ends("ism"):
                return
        elif c == "t":
            if not (self._ends("ate") or self._ends("iti")):
                return
        elif c == "u":
            if not self._ends("ous"):
                return
        elif c == "v":
            if not self._ends("ive"):
                return
        elif c == "z":
            if not self._ends("ize"):
                return
        else:
            return
        if self._m() > 1:
            self.k = self.j

    def _step5(self) -> None:
        self.j = self.k
        if self.b[self.k] == "e":
            a = self._m()
            if a > 1 or (a == 1 and not self._cvc(self.k - 1)):
                self.k -= 1
        if self.b[self.k] == "l" and self._doublec(self.k) and self._m() > 1:
            self.k -= 1

    def stem(self, word: str) -> str:
        """Stem a single word token."""
        word_clean = word.strip().lower()
        if len(word_clean) <= 2:
            return word_clean
        self.b = word_clean
        self.k = len(word_clean) - 1
        self.k0 = 0
        self._step1ab()
        self._step1c()
        self._step2()
        self._step3()
        self._step4()
        self._step5()
        return self.b[self.k0 : self.k + 1]


# Use threading.local() so each thread has its own PorterStemmer instance.
# The stemmer has mutable instance state (self.b, self.k, etc.) that is not
# safe to share across threads — concurrent calls corrupt stemmer output.
_local = threading.local()


def _get_stemmer() -> PorterStemmer:
    """Return the current thread's PorterStemmer, creating it on first use."""
    if not hasattr(_local, "stemmer"):
        _local.stemmer = PorterStemmer()
    return cast(PorterStemmer, _local.stemmer)


def stem_word(word: str) -> str:
    """Convenience helper to stem a single word using the thread-local PorterStemmer."""
    return _get_stemmer().stem(word)
