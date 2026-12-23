"""Korean G2P (Grapheme-to-Phoneme) converter.

This module provides Korean text to phoneme conversion using MeCab for morphological
analysis and custom phonological rules based on Korean Standard Pronunciation.

Based on g2pK by kyubyong: https://github.com/kyubyong/g2pK

Copyright 2025 kokorog2p contributors
Licensed under the Apache License, Version 2.0
"""

import warnings
from collections.abc import Sequence
from typing import Literal

from lexphon import LexiconNotInstalledError

from kokorog2p.base import G2PBase
from kokorog2p.lexicons.evidence import LexiconEvidence
from kokorog2p.lexicons.lexphon_backend import LexphonBackend
from kokorog2p.token import GToken
from kokorog2p.tokenization import ensure_gtoken_positions

from .jamo_to_ipa import jamo_to_ipa
from .model_profile import KOKORO_V1_VOICE, encode_for_model


class KoreanG2P(G2PBase):
    """Korean G2P using MeCab and Korean phonological rules.

    This class applies MeCab POS tagging and intrinsic Korean phonological rules to
    prepared text. Semantic normalization is owned by the caller.


    Example:
        >>> g2p = KoreanG2P()
        >>> tokens = g2p("안녕하세요")
    """

    def __init__(
        self,
        language: str = "ko",
        use_espeak_fallback: bool = False,
        use_goruut_fallback: bool = False,
        use_spacy: bool = False,
        spacy_model: str = "ko_core_news_sm",
        use_dict: bool | None = None,
        use_mecab: bool | None = None,
        morphology: Literal["auto", "required", "off"] = "auto",
        morphology_backend: str = "auto",
        descriptive: bool = False,
        group_vowels: bool = False,
        to_syl: bool = False,
        output: Literal["model", "jamo", "ipa"] = "model",
        model_profile: str = "kokoro-1.0",
        voice: str = KOKORO_V1_VOICE,
        version: str = "1.0",
        lexicons: Sequence[str] | None = None,
        store: object | None = None,
        **kwargs,
    ) -> None:
        """Initialize the Korean G2P.

        Args:
            language: Language code (e.g., 'ko', 'ko-kr').
            use_espeak_fallback: Whether to use espeak for unknown words.
                Not typically used for Korean. Defaults to False.
            use_goruut_fallback: Whether to use goruut for unknown words.
                Not typically used for Korean. Defaults to False.
            use_spacy: Reserved for API consistency. Korean uses g2pK backend
                for tokenization and phonemization.
            spacy_model: Reserved for API consistency when use_spacy is enabled.
            use_dict: Deprecated compatibility flag. Use morphology="off" to disable
                POS analysis or morphology="auto" to allow an optional backend.
            use_mecab: Deprecated compatibility flag. True maps to required morphology;
                False maps to morphology off.
            group_vowels: If True, merge similar vowels (e.g., ㅐ->ㅔ).
                Defaults to False.
            to_syl: If True, compose jamo back to syllables.
                Defaults to False (returns decomposed jamo).
            **kwargs: Additional arguments.
        """
        if kwargs:
            names = ", ".join(sorted(kwargs))
            raise TypeError(f"Unsupported KoreanG2P options: {names}")
        if morphology not in ("auto", "required", "off"):
            raise ValueError("morphology must be 'auto', 'required', or 'off'")
        if morphology_backend not in ("auto", "python-mecab-ko", "mecab-ko"):
            raise ValueError(
                "morphology_backend must be 'auto', 'python-mecab-ko', or 'mecab-ko'"
            )
        if output not in ("model", "jamo", "ipa"):
            raise ValueError("output must be 'model', 'jamo', or 'ipa'")
        if model_profile != "kokoro-1.0":
            raise ValueError("Only the 'kokoro-1.0' Korean model profile is supported")
        if use_dict is not None:
            warnings.warn(
                "use_dict is deprecated; use the morphology option instead",
                DeprecationWarning,
                stacklevel=2,
            )
        if use_dict is False:
            morphology = "off"
        if use_mecab is not None:
            warnings.warn(
                "use_mecab is deprecated; use morphology='required' or 'off' instead",
                DeprecationWarning,
                stacklevel=2,
            )
            requested_morphology = "required" if use_mecab else "off"
            if morphology not in ("auto", requested_morphology):
                raise ValueError(
                    "use_mecab conflicts with the explicit morphology option"
                )
            morphology = requested_morphology

        self.morphology = morphology
        self.morphology_backend = morphology_backend
        self.descriptive = descriptive
        self.output = output
        self.model_profile = model_profile
        self.voice = voice
        super().__init__(
            language=language,
            use_espeak_fallback=use_espeak_fallback,
            use_goruut_fallback=use_goruut_fallback,
        )
        self.version = version
        self.use_spacy = use_spacy
        # Reserved for API consistency; Korean never loads spaCy, but retain
        # the configured model name for callers that inspect the option.
        self.spacy_model = spacy_model
        self.use_dict = morphology != "off" if use_dict is None else use_dict
        self.group_vowels = group_vowels
        self.to_syl = to_syl
        self._g2pk_instance = None

        self.lexicons = ("lexhint",) if lexicons is None else tuple(lexicons)
        self.store = store
        if self.lexicons:
            self._lexphon = LexphonBackend("ko-kr", self.lexicons, store=store)
        else:
            self._lexphon = None

    @property
    def g2pk(self):
        """Lazy initialization of g2pK backend."""
        if self._g2pk_instance is None:
            from .g2pk import G2p

            self._g2pk_instance = G2p(
                morphology=self.morphology, morphology_backend=self.morphology_backend
            )
        return self._g2pk_instance

    def _convert_output(self, hangul_phonemes: str) -> str:
        if self.output == "jamo":
            return hangul_phonemes
        ipa_phonemes = jamo_to_ipa(hangul_phonemes)
        if self.output == "ipa":
            return ipa_phonemes
        return encode_for_model(ipa_phonemes)

    def _lexhint_output(self, text: str) -> str | None:
        if self._lexphon is None or self.output == "jamo":
            return None
        try:
            token = self._lexphon.lookup(text)
        except LexiconNotInstalledError:
            return None
        if token is None or not token.known or token.pronunciation is None:
            return None
        try:
            if self.output == "ipa":
                return token.pronunciation
            return encode_for_model(token.pronunciation)
        except ValueError:
            return None

    def __call__(self, text: str) -> list[GToken]:
        """Convert Korean text to tokens with phonemes.

        Args:
            text: Input Korean text to convert.

        Returns:
            List of GToken objects with phonemes.
        """
        if not text or not text.strip():
            return []

        # Convert to phonemes using g2pK (returns Hangul in phonetic form)
        if not any(char.isspace() for char in text):
            lexhint = self._lexhint_output(text)
            if lexhint is not None:
                token = GToken(text=text, tag="KO", whitespace="", phonemes=lexhint)
                token.rating = "5"
                token.set("source", "lexicon")
                token.set("lexicon_id", "ko:lexhint")
                ensure_gtoken_positions([token], text)
                return [token]
        hangul_phonemes = self.g2pk(
            text,
            descriptive=self.descriptive,
            verbose=False,
            group_vowels=self.group_vowels,
            to_syl=self.to_syl,
            use_dict=self.use_dict,
        )

        # Convert jamo to IPA phonemes
        # Convert to the requested linguistic or model representation
        phonemes = self._convert_output(hangul_phonemes) if hangul_phonemes else None
        # Create a single token with the phoneme string
        token = GToken(
            text=text,
            tag="KO",
            whitespace="",
            phonemes=phonemes,
        )
        token.rating = "ko" if phonemes else None
        tokens = [token]
        ensure_gtoken_positions(tokens, text)
        return tokens

    def lexicon_evidence(
        self, word: str, tag: str | None = None
    ) -> LexiconEvidence | None:
        """Return selected Korean LexHint evidence independent of output mode."""
        del tag
        if self._lexphon is None or not word:
            return None
        return self._lexphon.lexicon_evidence(word)

    def lookup(self, word: str, tag: str | None = None) -> str | None:
        """Look up a Korean word and return its phonetic representation.

        Args:
            word: The word to look up.
            tag: Optional POS tag (not used in Korean G2P).

        Returns:
            Phoneme string or None if empty.
        """
        if not word or not word.strip():
            return None
        lexhint = self._lexhint_output(word)
        if lexhint is not None:
            return lexhint

        # Use g2pK to convert the word (returns Hangul in phonetic form)
        hangul_phonemes = self.g2pk(
            word,
            descriptive=self.descriptive,
            verbose=False,
            group_vowels=self.group_vowels,
            to_syl=self.to_syl,
            use_dict=self.use_dict,
        )

        # Convert to the requested linguistic or model representation
        phonemes = self._convert_output(hangul_phonemes) if hangul_phonemes else None

        return phonemes if phonemes else None

    def _phonemize_internal(self, text: str) -> tuple[str, list[GToken] | None]:
        """Internal phonemization logic.

        Args:
            text: Input text.

        Returns:
            Tuple of (phoneme_string, token_list).
        """
        # Convert to phonemes using g2pK (returns Hangul in phonetic form)
        hangul_phonemes = self.g2pk(
            text,
            descriptive=self.descriptive,
            verbose=False,
            group_vowels=self.group_vowels,
            to_syl=self.to_syl,
            use_dict=self.use_dict,
        )

        # Convert to the requested linguistic or model representation
        phonemes = self._convert_output(hangul_phonemes) if hangul_phonemes else ""

        # Create a token
        token = GToken(
            text=text,
            tag="KO",
            whitespace="",
            phonemes=phonemes if phonemes else None,
        )
        token.rating = "ko" if phonemes else None

        return phonemes, [token] if phonemes else None

    def close(self) -> None:
        if self._lexphon is not None:
            self._lexphon.close()
        if self._g2pk_instance is not None:
            close = getattr(self._g2pk_instance, "close", None)
            if close is not None:
                close()

    @property
    def capabilities(self) -> dict[str, bool]:
        """Return Korean options that affect pronunciation."""
        return {
            "morphology": self.morphology != "off",
            "descriptive": True,
            "spacy": False,
            "silver_lexicon": False,
            "espeak_fallback": False,
        }

    def get_target_model(self) -> str:
        """Get the target Kokoro model variant for this G2P instance.

        Returns:
            Model identifier: version string ("1.1" or "1.0").
        """
        return self.version
