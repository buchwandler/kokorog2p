"""Lexicon-based G2P lookup for English.

Based on misaki by hexgrad, adapted for kokorog2p.
"""

import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final

from lexphon import DataStore

from kokorog2p.en.phoneme_codec import DecodedPronunciation, decode_hit
from kokorog2p.lexicons.registry import FileLexiconSource, NamedLexiconSource
from kokorog2p.lexicons.runtime import (
    LexiconHit,
    open_selected,
    open_sources,
)

# =============================================================================
# Constants
# =============================================================================

# Valid character ordinals for lexicon lookup
LEXICON_ORDS: Final[list[int]] = [39, 45, *range(65, 91), *range(97, 123)]

# Consonants
CONSONANTS: Final[frozenset[str]] = frozenset("bdfhjklmnpstTvwzðŋɡɹɾʃʒʤʧθ")

# Vowels
VOWELS: Final[frozenset[str]] = frozenset("AIOQWYaiuæɑɒɔəɛɜɪʊʌᵻ")
DIPHTHONGS: Final[frozenset[str]] = frozenset("AIOQWYʤʧ")

# US taus - vowels that can trigger flapping
US_TAUS: Final[frozenset[str]] = frozenset("AIOWYiuæɑəɛɪɹʊʌ")

# Stress markers
PRIMARY_STRESS: Final[str] = "ˈ"
SECONDARY_STRESS: Final[str] = "ˌ"
STRESSES: Final[str] = SECONDARY_STRESS + PRIMARY_STRESS

# Symbol mappings
ADD_SYMBOLS: Final[dict[str, str]] = {".": "dot", "/": "slash"}
SYMBOLS: Final[dict[str, str]] = {"%": "percent", "&": "and", "+": "plus", "@": "at"}

# Currency symbols
CURRENCIES: Final[dict[str, tuple[str, str]]] = {
    "$": ("dollar", "cent"),
    "£": ("pound", "pence"),
    "€": ("euro", "cent"),
}

# Ordinal suffixes
ORDINALS: Final[frozenset[str]] = frozenset(["st", "nd", "rd", "th"])

# Greek letter mappings (uppercase and lowercase)
GREEK_LETTERS: Final[dict[str, str]] = {
    "Α": "alpha",
    "α": "alpha",
    "Β": "beta",
    "β": "beta",
    "Γ": "gamma",
    "γ": "gamma",
    "Δ": "delta",
    "δ": "delta",
    "Ε": "epsilon",
    "ε": "epsilon",
    "Ζ": "zeta",
    "ζ": "zeta",
    "Η": "eta",
    "η": "eta",
    "Θ": "theta",
    "θ": "theta",
    "Ι": "iota",
    "ι": "iota",
    "Κ": "kappa",
    "κ": "kappa",
    "Λ": "lambda",
    "λ": "lambda",
    "Μ": "mu",
    "μ": "mu",
    "Ν": "nu",
    "ν": "nu",
    "Ξ": "xi",
    "ξ": "xi",
    "Ο": "omicron",
    "ο": "omicron",
    "Π": "pi",
    "π": "pi",
    "Ρ": "rho",
    "ρ": "rho",
    "Σ": "sigma",
    "σ": "sigma",
    "ς": "sigma",
    "Τ": "tau",
    "τ": "tau",
    "Υ": "upsilon",
    "υ": "upsilon",
    "Φ": "phi",
    "φ": "phi",
    "Χ": "chi",
    "χ": "chi",
    "Ψ": "psi",
    "ψ": "psi",
    "Ω": "omega",
    "ω": "omega",
}


# =============================================================================
# Helper Classes
# =============================================================================


@dataclass
class TokenContext:
    """Context information for token processing."""

    future_vowel: bool | None = None
    future_to: bool = False


LexiconValue = str | Mapping[str, str | None] | tuple[str, ...]


@dataclass(frozen=True, slots=True)
class LexiconResolution:
    phonemes: str | None
    rating: int | None
    source: str | None = None
    hit: LexiconHit | None = None
    details: Mapping[str, object] | None = None
    blocked: bool = False


def clear_lexicon_cache() -> None:
    """Compatibility wrapper for the shared G2Lex resource cache."""
    from kokorog2p.lexicons.runtime import clear_resource_cache

    clear_resource_cache()


def lexicon_cache_info():
    """Return diagnostics for the shared resource-backed lexicon cache."""
    from kokorog2p.lexicons.runtime import resource_cache_info

    return resource_cache_info()


# =============================================================================
# Stress Functions
# =============================================================================


def apply_stress(ps: str | None, stress: float | None) -> str | None:
    """Apply English stress modification using the shared state machine."""
    from kokorog2p.stress import apply_stress as _apply_stress

    return _apply_stress(ps, stress, vowels=VOWELS)


def stress_weight(ps: str | None) -> int:
    """Calculate the "weight" of a phoneme string for stress assignment."""
    if not ps:
        return 0
    return sum(2 if c in DIPHTHONGS else 1 for c in ps)


def is_digit(text: str) -> bool:
    """Check if text consists only of digits."""
    return bool(re.match(r"^[0-9]+$", text))


# =============================================================================
# Lexicon Class
# =============================================================================


class Lexicon:
    """Dictionary-based G2P lookup using one selected external lexicon."""

    def __init__(
        self,
        british: bool = False,
        skip_is_known: bool = False,
        store: DataStore | None = None,
        lexicons: Sequence[str] | None = None,
        g2lex_files: Sequence[FileLexiconSource] | None = None,
        _enable_layered_expansion: bool = True,
    ) -> None:
        """Initialize the lexicon."""
        self.british = british
        self.skip_is_known = skip_is_known
        self.cap_stresses = (0.5, 2)
        language = "en-gb" if british else "en-us"
        names = (
            ("gold" if british else "gold-expanded",)
            if lexicons is None
            else tuple(lexicons)
        )
        files = tuple(g2lex_files or ())
        self.lexicons = names
        self.g2lex_files = files
        self._selected = None
        self._early_lexicon: Lexicon | None = None
        self._baseline_lexicon: Lexicon | None = None
        self._generated_lexicon: Lexicon | None = None
        self._layered_expansion = (
            _enable_layered_expansion and not british and "gold-expanded" in names
        )
        self._layer_contract: Mapping[str, object] | None = None
        self._reviewed_exception_payload: Mapping[str, object] | None = None
        self._reviewed_exceptions: dict[str, Mapping[str, object]] = {}
        if not self._layered_expansion:
            if files:
                sources = (*files, *(NamedLexiconSource(name) for name in names))
                self._selected = open_sources(language, sources, store=store)
            else:
                self._selected = open_selected(language, names, store=store)
            return

        early_names = tuple(
            name for name in names if name not in ("gold", "gold-expanded")
        )
        try:
            self._generated_lexicon = Lexicon(
                british=british,
                skip_is_known=skip_is_known,
                store=store,
                lexicons=("gold-expanded",),
                _enable_layered_expansion=False,
            )
            generated_metadata = self._generated_lexicon._selected.metadata(
                "gold-expanded"
            )
            asset_metadata = (
                generated_metadata.get("asset_metadata")
                if isinstance(generated_metadata, Mapping)
                else None
            )
            transform_metadata = (
                asset_metadata.get("transform")
                if isinstance(asset_metadata, Mapping)
                else None
            )
            layer_contract = (
                transform_metadata.get("layer_contract")
                if isinstance(transform_metadata, Mapping)
                else None
            )
            if not isinstance(layer_contract, Mapping):
                raise TypeError("gold-expanded layer contract is missing")
            self._layer_contract = layer_contract
            exception_payload = layer_contract.get("reviewed_exception_payload")
            if not isinstance(exception_payload, Mapping):
                raise TypeError("gold-expanded reviewed exception payload is missing")
            self._reviewed_exception_payload = exception_payload
            records = exception_payload.get("records")
            if not isinstance(records, list):
                raise TypeError("gold-expanded reviewed exception records are invalid")
            self._reviewed_exceptions = {
                str(record["normalized_key"]): MappingProxyType(dict(record))
                for record in records
                if (
                    isinstance(record, Mapping)
                    and isinstance(record.get("normalized_key"), str)
                )
            }
            self._baseline_lexicon = Lexicon(
                british=british,
                skip_is_known=skip_is_known,
                store=store,
                lexicons=("gold",),
                _enable_layered_expansion=False,
            )
            if files or early_names:
                self._early_lexicon = Lexicon(
                    british=british,
                    skip_is_known=skip_is_known,
                    store=store,
                    lexicons=early_names,
                    g2lex_files=files,
                    _enable_layered_expansion=False,
                )
            sources = (
                *files,
                *(NamedLexiconSource(name) for name in early_names),
                NamedLexiconSource("gold"),
                NamedLexiconSource("gold-expanded"),
            )
            self._selected = open_sources(language, sources, store=store)
        except Exception:
            self.close()
            raise

    def _selected_hit(self, word: str) -> LexiconHit | None:
        return self._selected.get_hit(word)

    def _contains_selected(self, word: str) -> bool:
        """Check membership without assuming tier names."""
        return self._selected_hit(word) is not None

    def _get_hit(self, word: str) -> LexiconHit | None:
        return self.lookup_hit(word)

    def _reviewed_exception_hit(
        self, word: str, *, standalone: bool = True
    ) -> LexiconHit | None:
        if not getattr(self, "_layered_expansion", False):
            return None
        key = unicodedata.normalize("NFKC", word).casefold()
        record = self._reviewed_exceptions.get(key)
        if record is None:
            return None
        scope = record.get("scope")
        if scope == "standalone" and not standalone:
            return None
        if scope not in {"standalone", "lexical_token"}:
            return None
        if self._early_lexicon is not None and any(
            self._early_lexicon.lookup_hit(candidate) is not None
            for candidate in (word, key)
        ):
            return None
        if (
            self._baseline_lexicon is not None
            and any(
                self._baseline_lexicon.lookup_hit(candidate) is not None
                for candidate in (word, key)
            )
            and record.get("overrides_exact_baseline") is not True
        ):
            return None
        payload = self._reviewed_exception_payload or {}
        return LexiconHit(
            value=str(record["kokoro_v1"]),
            name="reviewed-exception",
            rating=4,
            kind="pronunciation",
            phoneme_encoding="kokoro-v1",
            lexicon_id="en-us:gold-expanded:reviewed-exceptions",
            metadata=MappingProxyType(
                {
                    "source_kind": "reviewed-exception",
                    "asset_id": "en-us:gold-expanded",
                    "exception": record,
                    "exception_payload_sha256": payload.get("sha256"),
                }
            ),
            source_kind="reviewed-exception",
        )

    def lookup_hit(self, word: str, *, standalone: bool = True) -> LexiconHit | None:
        """Return a reviewed exception or the first selected exact lexical hit."""
        exception = self._reviewed_exception_hit(word, standalone=standalone)
        return exception if exception is not None else self._selected_hit(word)

    def _decoded_hit(
        self, hit: LexiconHit, tag: str | None = None
    ) -> DecodedPronunciation | None:
        return decode_hit(hit, tag, british=self.british)

    def pronunciation_from_hit(
        self, hit: LexiconHit, tag: str | None = None
    ) -> str | None:
        """Decode a selected hit without invoking fallback or spelling rules."""
        decoded = self._decoded_hit(hit, tag)
        return None if decoded is None else decoded.pronunciation

    @staticmethod
    def _grow_dictionary(d: dict[str, Any]) -> dict[str, Any]:
        """Expand dictionary with capitalization variants.

        Args:
            d: Original dictionary.

        Returns:
            Expanded dictionary with capitalized variants.
        """
        e: dict[str, Any] = {}
        for k, v in d.items():
            if len(k) < 2:
                continue
            if k == k.lower():
                cap = k.capitalize()
                if k != cap:
                    e[cap] = v
            elif k == k.lower().capitalize():
                e[k.lower()] = v
        return {**e, **d}

    @staticmethod
    def get_parent_tag(tag: str | None) -> str | None:
        """Get parent POS tag category."""
        if tag is None:
            return tag
        elif tag.startswith("VB"):
            return "VERB"
        elif tag.startswith("NN"):
            return "NOUN"
        elif tag.startswith(("ADV", "RB")):
            return "ADV"
        elif tag.startswith(("ADJ", "JJ")):
            return "ADJ"
        return tag

    def is_known(self, word: str, tag: str | None = None) -> bool:
        """Check if a word is in the lexicon."""
        if self._get_hit(word) is not None or word in SYMBOLS:
            return True
        elif not word.isalpha() or not all(ord(c) in LEXICON_ORDS for c in word):
            return False
        elif len(word) == 1 or (
            word == word.upper() and self._contains_selected(word.lower())
        ):
            return True
        return word[1:] == word[1:].upper()

    def get_NNP(self, word: str) -> tuple[str | None, int | None]:
        """Get phonemes for a proper noun by spelling."""
        ps: list[str | None] = []
        for char in word:
            if not char.isalpha():
                continue
            hit = self._get_hit(char.upper())
            decoded = (
                None
                if hit is None
                else self._decoded_hit(hit, "CHARACTER") or self._decoded_hit(hit)
            )
            ps.append(None if decoded is None else decoded.pronunciation)
        if None in ps:
            return None, None
        ps_str = apply_stress("".join(str(p) for p in ps), 0)
        if ps_str is None:
            return None, None
        parts = ps_str.rsplit(SECONDARY_STRESS, 1)
        return PRIMARY_STRESS.join(parts), 3

    def lookup(
        self,
        word: str,
        tag: str | None = None,
        stress: float | None = None,
        ctx: TokenContext | None = None,
    ) -> tuple[str | None, int | None]:
        """Look up a word in the lexicon.

        Args:
            word: Word to look up.
            tag: POS tag.
            stress: Stress level.
            ctx: Token context.

        Returns:
            Tuple of (phonemes, rating) or (None, None) if not found.
        """
        is_NNP = None
        if word == word.upper() and word not in self._selected:
            word = word.lower()
            is_NNP = tag == "NNP"

        hit = self._get_hit(word)
        if (
            hit is not None
            and ctx
            and ctx.future_vowel is None
            and isinstance(hit.value, Mapping)
            and "None" in hit.value
        ):
            tag = "None"
        decoded = None if hit is None else self._decoded_hit(hit, tag)
        ps = None if decoded is None else decoded.pronunciation
        rating = hit.rating if hit is not None and hit.rating is not None else 4

        if ps is None or (is_NNP and PRIMARY_STRESS not in ps):
            ps, rating = self.get_NNP(word)
            if ps is not None:
                return ps, rating

        return apply_stress(ps, stress), rating

    def close(self) -> None:
        for resource in (
            self._selected,
            self._early_lexicon,
            self._baseline_lexicon,
            self._generated_lexicon,
        ):
            if resource is not None:
                resource.close()

    def get_special_case(
        self,
        word: str,
        tag: str | None,
        stress: float | None,
        ctx: TokenContext | None,
    ) -> tuple[str | None, int | None]:
        """Handle special case words with context-dependent pronunciations."""
        if tag == "ADD" and word in ADD_SYMBOLS:
            return self.lookup(ADD_SYMBOLS[word], None, -0.5, ctx)
        elif word in SYMBOLS:
            return self.lookup(SYMBOLS[word], None, None, ctx)
        elif (
            "." in word.strip(".")
            and word.replace(".", "").isalpha()
            and len(max(word.split("."), key=len)) < 3
        ):
            return self.get_NNP(word)
        elif word in ("a", "A"):
            return ("ɐ" if tag == "DT" else "ˈA", 4)
        elif word in ("am", "Am", "AM"):
            if tag is not None and tag.startswith("NN"):
                return self.get_NNP(word)
            elif (
                ctx is None
                or ctx.future_vowel is None
                or word != "am"
                or (stress and stress > 0)
            ):
                hit = self._get_hit("am")
                decoded = None if hit is None else self._decoded_hit(hit)
                return (
                    None if decoded is None else decoded.pronunciation,
                    hit.rating if hit is not None else 4,
                )
            return ("ɐm", 4)
        elif word in ("an", "An", "AN"):
            if word == "AN" and tag is not None and tag.startswith("NN"):
                return self.get_NNP(word)
            return ("ɐn", 4)
        elif word == "I" and tag == "PRP":
            return (f"{SECONDARY_STRESS}I", 4)
        elif word in ("by", "By", "BY") and self.get_parent_tag(tag) == "ADV":
            return ("bˈI", 4)
        elif word in ("to", "To") or (word == "TO" and tag in ("TO", "IN")):
            if ctx is None or ctx.future_vowel is None:
                hit = self._get_hit("to")
                decoded = None if hit is None else self._decoded_hit(hit)
                return (
                    None if decoded is None else decoded.pronunciation,
                    hit.rating if hit is not None else 4,
                )
            return ("tʊ" if ctx.future_vowel else "tə", 4)
        elif word in ("in", "In") or (word == "IN" and tag != "NNP"):
            stress_mark = (
                PRIMARY_STRESS
                if (ctx is None or ctx.future_vowel is None or tag != "IN")
                else ""
            )
            return (stress_mark + "ɪn", 4)
        elif word in ("the", "The") or (word == "THE" and tag == "DT"):
            return ("ði" if (ctx and ctx.future_vowel) else "ðə", 4)
        elif tag == "IN" and re.match(r"(?i)vs\.?$", word):
            return self.lookup("versus", None, None, ctx)
        elif word in ("used", "Used", "USED"):
            hit = self._get_hit("used")
            if hit is not None:
                selected_tag = (
                    "VBD" if tag in ("VBD", "JJ") and ctx and ctx.future_to else None
                )
                decoded = self._decoded_hit(hit, selected_tag)
                if decoded is not None:
                    rating = hit.rating if hit.rating is not None else 4
                    return decoded.pronunciation, rating

        return (None, None)

    # ==========================================================================
    # Suffix handling
    # ==========================================================================

    def _s(self, stem: str | None) -> str | None:
        """Add -s suffix phonemes."""
        if not stem:
            return None
        elif stem[-1] in "ptkfθ":
            return stem + "s"
        elif stem[-1] in "szʃʒʧʤ":
            return stem + ("ɪ" if self.british else "ᵻ") + "z"
        return stem + "z"

    def add_s_suffix(self, stem: str | None) -> str | None:
        """Apply the English -s allomorph to an already resolved pronunciation."""
        return self._s(stem)

    def stem_s(
        self,
        word: str,
        tag: str | None,
        stress: float | None,
        ctx: TokenContext | None,
    ) -> tuple[str | None, int | None]:
        """Handle -s suffix."""
        # Avoid false-positive stemming on proper nouns like "Los"/"Angeles".
        # Allow possessive "'s" even on proper nouns.
        is_possessive = word.endswith("'s")

        # If we have POS info, skip stemming for proper nouns (except possessive).
        if tag in {"NNP", "PROPN"} and not is_possessive:
            return (None, None)

        # If POS is unknown, be conservative: don't stem capitalized tokens
        # (except possessive "'s").
        if tag is None and not word.islower() and not is_possessive:
            return (None, None)

        if len(word) < 3 or not word.endswith("s"):
            return (None, None)

        # Prefer specific suffixes first to reduce accidental matches.
        if (
            len(word) > 4
            and word.endswith("ies")
            and self.is_known(word[:-3] + "y", tag)
        ):
            stem = word[:-3] + "y"
        elif (
            is_possessive
            or (len(word) > 4 and word.endswith("es") and not word.endswith("ies"))
        ) and self.is_known(word[:-2], tag):
            stem = word[:-2]
        elif not word.endswith("ss") and self.is_known(word[:-1], tag):
            stem = word[:-1]
        else:
            return (None, None)

        stem_ps, rating = self.lookup(stem, tag, stress, ctx)
        return (self._s(stem_ps), rating)

    def _ed(self, stem: str | None) -> str | None:
        """Add -ed suffix phonemes."""
        if not stem:
            return None
        elif stem[-1] in "pkfθʃsʧ":
            return stem + "t"
        elif stem[-1] == "d":
            return stem + ("ɪ" if self.british else "ᵻ") + "d"
        elif stem[-1] != "t":
            return stem + "d"
        elif self.british or len(stem) < 2:
            return stem + "ɪd"
        elif stem[-2] in US_TAUS:
            return stem[:-1] + "ɾᵻd"
        return stem + "ᵻd"

    def stem_ed(
        self,
        word: str,
        tag: str | None,
        stress: float | None,
        ctx: TokenContext | None,
    ) -> tuple[str | None, int | None]:
        """Handle -ed suffix."""
        if len(word) < 4 or not word.endswith("d"):
            return (None, None)
        if not word.endswith("dd") and self.is_known(word[:-1], tag):
            stem = word[:-1]
        elif (
            len(word) > 4
            and word.endswith("ed")
            and not word.endswith("eed")
            and self.is_known(word[:-2], tag)
        ):
            stem = word[:-2]
        else:
            return (None, None)
        stem_ps, rating = self.lookup(stem, tag, stress, ctx)
        return (self._ed(stem_ps), rating)

    def _ing(self, stem: str | None) -> str | None:
        """Add -ing suffix phonemes."""
        if not stem:
            return None
        elif self.british:
            if stem[-1] in "əː":
                return None
        elif len(stem) > 1 and stem[-1] == "t" and stem[-2] in US_TAUS:
            return stem[:-1] + "ɾɪŋ"
        return stem + "ɪŋ"

    def stem_ing(
        self,
        word: str,
        tag: str | None,
        stress: float | None,
        ctx: TokenContext | None,
    ) -> tuple[str | None, int | None]:
        """Handle -ing suffix."""
        if len(word) < 5 or not word.endswith("ing"):
            return (None, None)
        if len(word) > 5 and self.is_known(word[:-3], tag):
            stem = word[:-3]
        elif self.is_known(word[:-3] + "e", tag):
            stem = word[:-3] + "e"
        elif (
            len(word) > 5
            and re.search(r"([bcdgklmnprstvxz])\1ing$|cking$", word)
            and self.is_known(word[:-4], tag)
        ):
            stem = word[:-4]
        else:
            return (None, None)
        stem_ps, rating = self.lookup(stem, tag, 0.5 if stress is None else stress, ctx)
        return (self._ing(stem_ps), rating)

    def get_word(
        self,
        word: str,
        tag: str | None,
        stress: float | None,
        ctx: TokenContext | None,
    ) -> tuple[str | None, int | None]:
        """Get phonemes for a word, trying various strategies."""
        # Check special cases first
        ps, rating = self.get_special_case(word, tag, stress, ctx)
        if ps is not None:
            return (ps, rating)

        wl = word.lower()
        # Check if we should lowercase
        if (
            len(word) > 1
            and word.replace("'", "").isalpha()
            and word != word.lower()
            and (tag != "NNP" or len(word) > 7)
            and not self._contains_selected(word)
            and (word == word.upper() or word[1:] == word[1:].lower())
            and (
                self._contains_selected(wl)
                or any(
                    fn(wl, tag, stress, ctx)[0]
                    for fn in (self.stem_s, self.stem_ed, self.stem_ing)
                )
            )
        ):
            word = wl

        if self.is_known(word, tag):
            return self.lookup(word, tag, stress, ctx)
        elif word.endswith("s'") and self.is_known(word[:-2] + "'s", tag):
            return self.lookup(word[:-2] + "'s", tag, stress, ctx)
        elif word.endswith("'") and self.is_known(word[:-1], tag):
            return self.lookup(word[:-1], tag, stress, ctx)

        # Try suffixes
        _s, rating = self.stem_s(word, tag, stress, ctx)
        if _s is not None:
            return (_s, rating)
        _ed, rating = self.stem_ed(word, tag, stress, ctx)
        if _ed is not None:
            return (_ed, rating)
        _ing, rating = self.stem_ing(word, tag, 0.5 if stress is None else stress, ctx)
        if _ing is not None:
            return (_ing, rating)

        return (None, None)

    @staticmethod
    def numeric_if_needed(c: str) -> str:
        """Convert unicode digit to ASCII if needed."""
        if not c.isdigit():
            return c
        n = unicodedata.numeric(c)
        return str(int(n)) if n == int(n) else c

    @staticmethod
    def normalize_greek(word: str) -> str:
        """Convert Greek letters to their English names.

        Args:
            word: Word possibly containing Greek letters.

        Returns:
            Word with Greek letters replaced by their English names.
        """
        # Single Greek letter becomes the letter name
        if word in GREEK_LETTERS:
            return GREEK_LETTERS[word]

        # For words containing Greek letters, replace each occurrence
        result = word
        for greek, english in GREEK_LETTERS.items():
            if greek in result:
                result = result.replace(greek, english)
        return result

    def _baseline_source_details(self) -> Mapping[str, object]:
        if self._baseline_lexicon is None:
            return MappingProxyType({"asset_id": "en-us:gold"})
        source = self._baseline_lexicon._selected.metadata("gold")
        asset_metadata = (
            source.get("asset_metadata") if isinstance(source, Mapping) else None
        )
        asset_metadata = asset_metadata if isinstance(asset_metadata, Mapping) else {}
        return MappingProxyType(
            {
                "asset_id": "en-us:gold",
                "data_version": asset_metadata.get("data_version"),
                "logical_sha256": asset_metadata.get("logical_sha256"),
            }
        )

    def _resolve_layered(
        self,
        word: str,
        tag: str | None,
        stress: float | None,
        ctx: TokenContext | None,
        *,
        standalone: bool,
    ) -> LexiconResolution:
        if self._early_lexicon is not None:
            early_hit = self._early_lexicon.lookup_hit(word)
            if early_hit is not None:
                decoded = self._early_lexicon._decoded_hit(early_hit, tag)
                if decoded is not None:
                    source = (
                        "local-g2lex"
                        if early_hit.source_kind == "file"
                        else "named-lexicon"
                    )
                    return LexiconResolution(
                        apply_stress(decoded.pronunciation, stress),
                        early_hit.rating,
                        source,
                        early_hit,
                    )
                return LexiconResolution(
                    None,
                    None,
                    "selected-source-block",
                    early_hit,
                    blocked=True,
                )
            early_special, early_special_rating = self._early_lexicon.get_special_case(
                word, tag, stress, ctx
            )
            if early_special is not None:
                return LexiconResolution(
                    apply_stress(early_special, stress),
                    early_special_rating,
                    "runtime-special-case",
                )
            early_ps, early_rating = self._early_lexicon.get_word(
                word, tag, stress, ctx
            )
            if early_ps is not None:
                return LexiconResolution(
                    early_ps,
                    early_rating,
                    "selected-source-derivation",
                )

        exception_hit = self._reviewed_exception_hit(word, standalone=standalone)
        if exception_hit is not None:
            decoded = self._decoded_hit(exception_hit, tag)
            if decoded is None:
                raise ValueError("reviewed exception pronunciation is invalid")
            return LexiconResolution(
                apply_stress(decoded.pronunciation, stress),
                exception_hit.rating,
                "reviewed-exception",
                exception_hit,
                exception_hit.metadata,
            )

        special_ps, special_rating = self.get_special_case(word, tag, stress, ctx)
        if special_ps is not None:
            return LexiconResolution(
                apply_stress(special_ps, stress),
                special_rating,
                source="runtime-special-case",
                hit=self._selected_hit(word),
            )

        if self._baseline_lexicon is not None:
            baseline_hit = self._baseline_lexicon.lookup_hit(word)
            baseline_ps, baseline_rating = self._baseline_lexicon.get_word(
                word, tag, stress, ctx
            )
            if baseline_ps is not None:
                return LexiconResolution(
                    baseline_ps,
                    baseline_rating,
                    (
                        "baseline-exact"
                        if baseline_hit is not None
                        else "baseline-derivation"
                    ),
                    baseline_hit,
                    self._baseline_source_details(),
                )

        if self._generated_lexicon is not None:
            generated_word = word.lower()
            generated_hit = self._generated_lexicon.lookup_hit(generated_word)
            generated_ps, generated_rating = self._generated_lexicon.lookup(
                generated_word, tag, stress, ctx
            )
            if generated_ps is not None:
                return LexiconResolution(
                    generated_ps,
                    generated_rating,
                    "generated-entry",
                    generated_hit,
                )
            if generated_hit is not None:
                return LexiconResolution(
                    None,
                    None,
                    "generated-entry",
                    generated_hit,
                    blocked=True,
                )

        return LexiconResolution(None, None)

    def resolve(
        self,
        word: str,
        tag: str | None = None,
        stress: float | None = None,
        ctx: TokenContext | None = None,
        *,
        standalone: bool = True,
    ) -> LexiconResolution:
        """Resolve a word and retain the layer that supplied its pronunciation."""
        word = word.replace(chr(8216), "'").replace(chr(8217), "'")
        word = unicodedata.normalize("NFKC", word)
        word = "".join(self.numeric_if_needed(c) for c in word)
        word = self.normalize_greek(word)
        if stress is None and word != word.lower():
            stress = self.cap_stresses[int(word == word.upper())]

        if self._layered_expansion:
            result = self._resolve_layered(
                word, tag, stress, ctx, standalone=standalone
            )
        else:
            special_ps, special_rating = self.get_special_case(word, tag, stress, ctx)
            if special_ps is not None:
                ps = apply_stress(special_ps, stress)
                rating = special_rating
            else:
                ps, rating = self.get_word(word, tag, stress, ctx)
            hit = self._selected_hit(word)
            source = None
            if hit is not None:
                source = "local-g2lex" if hit.source_kind == "file" else "named-lexicon"
            result = LexiconResolution(
                ps, rating, source, hit, blocked=ps is None and hit is not None
            )

        if result.phonemes is None or not all(
            ord(char) in LEXICON_ORDS for char in word
        ):
            return LexiconResolution(
                None,
                result.rating,
                result.source,
                result.hit,
                result.details,
                result.blocked,
            )
        return result

    def __call__(
        self,
        word: str,
        tag: str | None = None,
        stress: float | None = None,
        ctx: TokenContext | None = None,
        *,
        standalone: bool = True,
    ) -> tuple[str | None, int | None]:
        """Look up phonemes for a word using the configured source precedence."""
        resolution = self.resolve(word, tag, stress, ctx, standalone=standalone)
        return resolution.phonemes, resolution.rating
