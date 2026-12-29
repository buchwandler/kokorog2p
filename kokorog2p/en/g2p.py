"""English G2P (Grapheme-to-Phoneme) converter."""

from collections.abc import Sequence

from lexphon import DataStore, ProviderError

from kokorog2p._optional import load_spacy_model
from kokorog2p.base import G2PBase
from kokorog2p.en.heteronyms import HeteronymDecision, resolve_english_heteronym
from kokorog2p.en.lexicon import Lexicon, LexiconResolution, TokenContext
from kokorog2p.en.normalizer import EnglishNormalizer
from kokorog2p.en.phoneme_codec import MISAKI_V1, ipa_to_kokoro
from kokorog2p.en.realization import finalize_english_phonemes, resolve_compound_stress
from kokorog2p.en.subtokens import EnglishSubtoken, split_english_lexical_token
from kokorog2p.lexicons.evidence import LexiconEvidence
from kokorog2p.lexicons.lexphon_backend import LexphonBackend, provider_metadata
from kokorog2p.lexicons.registry import FileLexiconSource
from kokorog2p.phonemes import from_espeak, from_goruut
from kokorog2p.pipeline.models import PhonemeSource, ProcessedText, ProcessingToken
from kokorog2p.pipeline.tokenizer import RegexTokenizer, SpacyTokenizer
from kokorog2p.spacy_models import resolve_spacy_model
from kokorog2p.token import GToken


class EnglishG2P(G2PBase):
    """English G2P converter using dictionary lookup with fallback options.

    This class provides grapheme-to-phoneme conversion for English text,
    using an externally provisioned lexicon with espeak-ng or goruut as fallback
    for out-of-vocabulary words.

    Example:
        >>> g2p = EnglishG2P(language="en-us")
        >>> tokens = g2p("Hello world!")
        >>> for token in tokens:
        ...     print(f"{token.text} -> {token.phonemes}")
    """

    def __init__(
        self,
        language: str = "en-us",
        use_espeak_fallback: bool = True,
        use_goruut_fallback: bool = False,
        use_cli: bool = False,
        use_spacy: bool = True,
        spacy_model: str | None = None,
        phoneme_quotes: str = "curly",
        unk: str = "❓",
        lexicons: tuple[str, ...] | None = None,
        g2lex_files: tuple[FileLexiconSource, ...] | None = None,
        store: DataStore | None = None,
        strict: bool = True,
        version: str = "1.0",
        resolve_heteronyms: bool = True,
    ) -> None:
        """Initialize the English G2P converter.

        Args:
            language: Language code ('en-us' or 'en-gb').
            use_espeak_fallback: Whether to use espeak for OOV words.
            use_goruut_fallback: Whether to use goruut for OOV words.
            use_cli: Retained for direct backend compatibility. It does not select
                the Lexphon-owned native fallback provider.
            lexicons: Ordered registered named lexicons.
            g2lex_files: Ordered local G2Lex references, taking precedence over named
                lexicons.
            use_spacy: Whether to use spaCy for tokenization and POS tagging.
            spacy_model: spaCy English model package to load when use_spacy=True
                (e.g., "en_core_web_sm", "en_core_web_md", "en_core_web_lg").
            phoneme_quotes: Quote style in phoneme output:
                - "curly": Use directional quotes " and " (default)
                - "ascii": Use ASCII double quote "
                - "none": Strip quotes from phoneme output
            unk: Character to use for unknown words when fallback is disabled.
            strict: If True (default), raise exceptions when backend initialization
                or phonemization fails. If False, log errors and return empty results.
                Note: This only affects fallback backends (espeak/goruut), not
                the primary dictionary lookups.
            version: Model version ("1.0" for multilingual model, "1.1" for
            Chinese model).
                Defaults to "1.0".
            resolve_heteronyms: Enable deterministic contextual readings for selected
                English heteronyms. Explicit local G2Lex entries retain priority.
        Raises:
            ValueError: If both use_espeak_fallback and use_goruut_fallback are True.
        """
        # Validate phoneme_quotes parameter
        if phoneme_quotes not in ("curly", "ascii", "none"):
            raise ValueError(
                f"phoneme_quotes must be 'curly', 'ascii',"
                f" or 'none', got {phoneme_quotes!r}"
            )

        super().__init__(
            language=language,
            use_espeak_fallback=use_espeak_fallback,
            use_goruut_fallback=use_goruut_fallback,
            use_cli=use_cli,
            strict=strict,
        )

        self.version = version
        self.frontend_profile = MISAKI_V1
        self.resolve_heteronyms = resolve_heteronyms
        self.unk = unk
        if use_spacy and (spacy_model is None or spacy_model.lower() == "auto"):
            spacy_model = resolve_spacy_model(
                language,
                spacy_model=spacy_model,
            ).package
        self.use_spacy = use_spacy
        self.spacy_model = spacy_model
        self.phoneme_quotes = phoneme_quotes

        # Initialize lexicon
        self.lexicon = Lexicon(
            british=self.is_british,
            store=store,
            lexicons=lexicons,
            g2lex_files=g2lex_files,
        )

        # Initialize fallback (lazy)
        # Initialize the Lexphon provider adapter lazily
        self._fallback: LexphonBackend | None = None

        # Initialize spaCy (lazy)
        self._nlp: object | None = None

        # Initialize pipeline components (lazy)
        self._normalizer: EnglishNormalizer | None = None
        self._regex_tokenizer: RegexTokenizer | None = None
        self._spacy_tokenizer: SpacyTokenizer | None = None

    @property
    def fallback(self) -> LexphonBackend | None:
        """Lazily initialize the Lexphon provider adapter."""
        if self._fallback is None and self.fallback_provider is not None:
            self._fallback = LexphonBackend(
                self.language, fallback_provider=self.fallback_provider
            )
        return self._fallback

    def _fallback_result(
        self, word: str
    ) -> tuple[str | None, int, dict[str, object] | None]:
        backend = self.fallback
        if backend is None:
            return None, 0, None
        try:
            token = backend.lookup_token(word)
        except ProviderError:
            if self.strict:
                raise
            return None, 0, None
        if token is None or not token.known or token.pronunciation is None:
            return None, 0, None
        metadata = provider_metadata(token)
        if token.provider == "espeak":
            pronunciation = from_espeak(token.pronunciation, british=self.is_british)
            if (
                not self.is_british
                and word.casefold() == "we're"
                and pronunciation == "wɪɹ"
            ):
                pronunciation = "wˈɪɹ"
            return pronunciation, 3, metadata
        if token.provider == "goruut":
            return (
                from_goruut(token.pronunciation, british=self.is_british),
                3,
                metadata,
            )
        return None, 0, None

    @property
    def nlp(self) -> object:
        """Lazily initialize spaCy with custom tokenizer rules for contractions."""
        if self._nlp is None:
            self._nlp = load_spacy_model(self.spacy_model, enable=["tok2vec", "tagger"])

            # Add tokenizer exceptions for contractions in our lexicon
            # This prevents spaCy from splitting contractions
            # like "don't" -> "do" + "n't"
            self._add_contraction_exceptions()

        return self._nlp

    @property
    def normalizer(self) -> EnglishNormalizer:
        """Lazily initialize the English text normalizer."""
        if self._normalizer is None:
            self._normalizer = EnglishNormalizer(
                track_changes=False,
            )
        return self._normalizer

    @property
    def regex_tokenizer(self) -> RegexTokenizer:
        """Lazily initialize the regex tokenizer."""
        if self._regex_tokenizer is None:
            self._regex_tokenizer = RegexTokenizer(
                track_positions=True,
                use_bracket_matching=True,
                phoneme_quotes=self.phoneme_quotes,
                lang=self.language,
            )
        return self._regex_tokenizer

    @property
    def spacy_tokenizer(self) -> SpacyTokenizer:
        """Lazily initialize the spaCy tokenizer."""
        if self._spacy_tokenizer is None:
            self._spacy_tokenizer = SpacyTokenizer(
                nlp=self.nlp,
                track_positions=True,
                use_bracket_matching=True,
                phoneme_quotes=self.phoneme_quotes,
                lang=self.language,
            )
        return self._spacy_tokenizer

    def _add_contraction_exceptions(self) -> None:
        """Add tokenizer exceptions for known English contractions.

        Contractions are selected from a finite frontend grammar list rather than
        iterating over the external lexicon's storage.
        """
        contractions = set()
        formal_contractions = [
            "ain't",
            "aren't",
            "can't",
            "couldn't",
            "didn't",
            "doesn't",
            "don't",
            "hadn't",
            "hasn't",
            "haven't",
            "he'd",
            "he'll",
            "he's",
            "I'd",
            "I'll",
            "I'm",
            "I've",
            "isn't",
            "it'd",
            "it'll",
            "it's",
            "let's",
            "mightn't",
            "mustn't",
            "shan't",
            "she'd",
            "she'll",
            "she's",
            "shouldn't",
            "that'd",
            "that'll",
            "that's",
            "there'd",
            "there'll",
            "there's",
            "they'd",
            "they'll",
            "they're",
            "they've",
            "wasn't",
            "we'd",
            "we'll",
            "we're",
            "we've",
            "weren't",
            "what'd",
            "what's",
            "when's",
            "where's",
            "who'd",
            "who's",
            "why's",
            "won't",
            "wouldn't",
            "you'd",
            "you'll",
            "you're",
            "you've",
        ]
        for word in formal_contractions:
            contractions.update((word, word.capitalize(), word.upper()))

        # Common informal contractions that spaCy tends to split.
        informal_contractions = [
            "gonna",
            "wanna",
            "gotta",
            "kinda",
            "sorta",
            "outta",
            "lemme",
            "gimme",
            "dunno",
            "hafta",
            "woulda",
            "coulda",
            "shoulda",
            "musta",
            "oughta",
            "lotsa",
            "whaddya",
            "whatcha",
            "betcha",
            "gotcha",
            "wontcha",
            "dontcha",
            "didntcha",
        ]
        for word in informal_contractions:
            phoneme = self.lexicon.lookup(word)
            if phoneme:
                contractions.add(word)
                contractions.add(word.capitalize())
                contractions.add(word.upper())

        # Strategy 3: Add common contraction patterns (for cases with poor
        # lexicon entries)
        # This catches cases like "should've", "would've" that may have
        # poor lexicon entries
        bases = ["should", "would", "could", "might", "must", "ought"]
        for base in bases:
            for suffix in ["'ve", "'d", "'ll", "n't"]:
                contractions.add(base + suffix)
                contractions.add(base.capitalize() + suffix)

        # Add special cases
        contractions.update(["y'all", "Y'all", "ain't", "Ain't"])

        # Add all identified words as spaCy tokenizer exceptions
        for contraction in contractions:
            # Normalize apostrophes before adding exception
            normalized = contraction.replace("\u2019", "'")
            normalized = normalized.replace("\u2018", "'")
            normalized = normalized.replace("`", "'")
            normalized = normalized.replace("\u00b4", "'")

            # Add as a special case (single token)
            self._nlp.tokenizer.add_special_case(normalized, [{"ORTH": normalized}])  # type: ignore

    def _resolve_lexicon(
        self,
        word: str,
        tag: str | None,
        stress: float | None,
        ctx: TokenContext | None,
        *,
        standalone: bool,
    ) -> LexiconResolution:
        if isinstance(self.lexicon, Lexicon):
            return self.lexicon.resolve(
                word, tag, stress, ctx, standalone=standalone
            )
        phonemes, rating = self.lexicon(word, tag, stress, ctx)
        return LexiconResolution(phonemes, rating)

    @staticmethod
    def _standalone_token_count(
        tokens: Sequence[GToken | ProcessingToken],
    ) -> int:
        return sum(
            1
            for token in tokens
            if any(character.isalnum() for character in token.text)
        )

    def _lookup_subtokens(
        self,
        text: str,
        tag: str | None,
        ctx: TokenContext | None,
    ) -> tuple[str | None, int | None, tuple[EnglishSubtoken, ...]]:
        """Resolve lexical pieces before falling back for the source token."""
        suffix_start = len(text) - 2 if text.endswith(("'s", "’s")) else None
        stem_text = text[:suffix_start] if suffix_start is not None else text
        subtokens = split_english_lexical_token(stem_text)
        if not subtokens:
            return None, None, ()
        if suffix_start is None and len(subtokens) < 2:
            return None, None, ()

        def resolve(
            start: int, end: int
        ) -> tuple[list[EnglishSubtoken], list[int]] | None:
            word = "".join(item.text for item in subtokens[start:end])
            resolution = self._resolve_lexicon(
                word, tag, None, ctx, standalone=False
            )
            phonemes, rating = resolution.phonemes, resolution.rating
            if phonemes is not None:
                first = subtokens[start]
                last = subtokens[end - 1]
                return [
                    EnglishSubtoken(
                        word,
                        first.start,
                        last.end,
                        phonemes,
                        "lexicon",
                    )
                ], [rating if rating is not None else 4]
            if end - start == 1:
                return None
            for split in range(end - 1, start, -1):
                left = resolve(start, split)
                right = resolve(split, end)
                if left is not None and right is not None:
                    return left[0] + right[0], left[1] + right[1]
            return None

        resolved = resolve(0, len(subtokens))
        if resolved is None:
            return None, None, ()
        children, ratings = resolved
        resolve_compound_stress(children, british=self.is_british)
        phonemes = "".join(item.phonemes or "" for item in children)
        if suffix_start is not None:
            inflected = self.lexicon.add_s_suffix(phonemes)
            if inflected is None:
                return None, None, ()
            suffix_phonemes = inflected[len(phonemes) :]
            children.append(
                EnglishSubtoken(
                    text[suffix_start:],
                    suffix_start,
                    len(text),
                    suffix_phonemes,
                    "suffix",
                )
            )
            phonemes = inflected
        return phonemes, min(ratings), tuple(children)

    @staticmethod
    def _record_subtokens(
        token: GToken, subtokens: tuple[EnglishSubtoken, ...]
    ) -> None:
        if subtokens:
            token.set(
                "subtokens",
                [
                    {
                        "text": item.text,
                        "start": item.start,
                        "end": item.end,
                        "phonemes": item.phonemes,
                        "source": item.source,
                    }
                    for item in subtokens
                ],
            )

    def _record_lexicon_provenance(
        self,
        token: GToken,
        phonemes: str,
        resolution: LexiconResolution | None = None,
    ) -> None:
        if resolution is not None and resolution.source is not None:
            if (
                resolution.source == "runtime-special-case"
                or resolution.phonemes is None
            ):
                return
            hit = resolution.hit
            details = dict(resolution.details or {})
            if hit is not None:
                details.update(
                    {
                        "source_kind": hit.source_kind,
                        "selector": hit.name,
                        "lexicon_id": hit.lexicon_id,
                        "source_path": hit.source_path,
                        "sha256": hit.sha256,
                        "logical_sha256": hit.logical_sha256,
                        "phoneme_encoding": hit.phoneme_encoding,
                    }
                )
            token.set("pronunciation_source", resolution.source)
            token.set(
                "pronunciation_provider",
                hit.source_kind if hit is not None else "layered-asset",
            )
            lexicon_id = hit.lexicon_id if hit is not None else details.get("asset_id")
            if lexicon_id is not None:
                token.set("pronunciation_lexicon_id", lexicon_id)
            token.set("pronunciation_source_details", details)
            return

        hit = self.lexicon.lookup_hit(token.text)
        if hit is None:
            return
        selected = self.lexicon.pronunciation_from_hit(hit, token.tag or None)
        if selected is None:
            return
        selected = finalize_english_phonemes(selected, profile=self.frontend_profile)
        if selected != phonemes:
            return
        token.set(
            "pronunciation_source",
            "local-g2lex" if hit.source_kind == "file" else "named-lexicon",
        )
        token.set("pronunciation_provider", hit.source_kind)
        token.set("pronunciation_lexicon_id", hit.lexicon_id)
        token.set(
            "pronunciation_source_details",
            {
                "source_kind": hit.source_kind,
                "selector": hit.name,
                "lexicon_id": hit.lexicon_id,
                "source_path": hit.source_path,
                "sha256": hit.sha256,
                "logical_sha256": hit.logical_sha256,
                "phoneme_encoding": hit.phoneme_encoding,
            },
        )
    def _record_processing_lexicon_provenance(
        self,
        token: ProcessingToken,
        resolution: LexiconResolution | None,
    ) -> None:
        if resolution is None or resolution.source is None:
            return
        if resolution.source == "runtime-special-case" or resolution.phonemes is None:
            return
        details = dict(resolution.details or {})
        hit = resolution.hit
        if hit is not None:
            details.update(
                {
                    "source_kind": hit.source_kind,
                    "selector": hit.name,
                    "lexicon_id": hit.lexicon_id,
                    "source_path": hit.source_path,
                    "sha256": hit.sha256,
                    "logical_sha256": hit.logical_sha256,
                    "phoneme_encoding": hit.phoneme_encoding,
                }
            )
        token.language_metadata["pronunciation_source"] = resolution.source
        token.language_metadata["pronunciation_provider"] = (
            hit.source_kind if hit is not None else "layered-asset"
        )
        lexicon_id = hit.lexicon_id if hit is not None else details.get("asset_id")
        if lexicon_id is not None:
            token.language_metadata["pronunciation_lexicon_id"] = lexicon_id
        token.language_metadata["pronunciation_source_details"] = details

    def __call__(self, text: str) -> list[GToken]:
        """Convert text to a list of tokens with phonemes.

        Args:
            text: Input text to convert.

        Returns:
            List of GToken objects with phonemes assigned.
        """
        if not text.strip():
            return []

        # Tokenize
        if self.use_spacy:
            tokens = self._tokenize_spacy(text)
        else:
            tokens = self._tokenize_simple(text)

        # Process tokens in reverse order for context
        ctx = TokenContext()
        standalone = self._standalone_token_count(tokens) == 1
        for i in range(len(tokens) - 1, -1, -1):
            token = tokens[i]

            # Skip tokens that already have phonemes (punctuation)
            if token.phonemes is not None:
                ctx = self._update_context(ctx, token.phonemes, token)
                continue

            # Try lexicon lookup
            contextual = self.lookup_contextual(
                token.text,
                token.tag or None,
                lemma=token.get("lemma"),
                pos=token.get("pos"),
                morph=token.get("morph"),
                left_context=[item.text for item in tokens[max(0, i - 6) : i]],
                right_context=[item.text for item in tokens[i + 1 : i + 7]],
                sentence_context=text,
            )
            context_decision: HeteronymDecision | None = None
            lexicon_resolution: LexiconResolution | None = None
            if contextual is None:
                lexicon_resolution = self._resolve_lexicon(
                    token.text, token.tag, None, ctx, standalone=standalone
                )
                ps, rating = lexicon_resolution.phonemes, lexicon_resolution.rating
            else:
                ps, context_decision = contextual
                rating = 4
            subtokens: tuple[EnglishSubtoken, ...] = ()
            if ps is None and not (
                lexicon_resolution is not None and lexicon_resolution.blocked
            ):
                ps, rating, subtokens = self._lookup_subtokens(
                    token.text, token.tag, ctx
                )

            if ps is not None:
                token.phonemes = finalize_english_phonemes(
                    ps, profile=self.frontend_profile
                )
                token.set("rating", rating)
                token.set("frontend_profile", self.frontend_profile.id)
                if context_decision is None:
                    self._record_lexicon_provenance(
                        token, token.phonemes, lexicon_resolution
                    )
                if context_decision is not None:
                    token.set("pronunciation_source", "contextual-heteronym")
                    token.set("heteronym_resolution", context_decision.as_dict())
                self._record_subtokens(token, subtokens)
            elif self.fallback is not None:
                # Try espeak fallback
                ps, rating, metadata = self._fallback_result(token.text)
                if ps is not None:
                    token.phonemes = finalize_english_phonemes(
                        ps, profile=self.frontend_profile
                    )
                    token.set("rating", rating)
                    token.set("frontend_profile", self.frontend_profile.id)
                    if metadata is not None:
                        for key, value in metadata.items():
                            token.set(key, value)
            # Update context
            ctx = self._update_context(ctx, token.phonemes, token)

        # Handle remaining unknown words
        for token in tokens:
            if token.phonemes is None:
                token.phonemes = self.unk

        # Strip whitespace around punctuation for phoneme output
        self._strip_punctuation(tokens)

        return tokens

    def process_with_debug(self, text: str) -> ProcessedText:
        """Process text with full debugging information.

        This method provides detailed provenance tracking showing:
        - All normalization steps applied
        - Token positions in original text
        - Phoneme source (lexicon/provider/etc.) for each token
        - Quote nesting depths

        Args:
            text: Input text to process

        Returns:
            ProcessedText object with full debugging information

        Example:
            >>> g2p = EnglishG2P()
            >>> result = g2p.process_with_debug("I'm here")
            >>> print(result.render_debug())
        """
        if not text.strip():
            return ProcessedText(
                original=text,
                normalized=text,
                tokens=[],
                normalization_log=[],
            )

        # Create normalizer with tracking enabled
        normalizer = EnglishNormalizer(track_changes=True)
        normalized_text, norm_steps = normalizer.normalize(text)

        # Tokenize
        if self.use_spacy:
            processing_tokens = self._merge_spacy_possessive_tokens(
                self.spacy_tokenizer.tokenize(normalized_text)
            )
        else:
            processing_tokens = self.regex_tokenizer.tokenize(normalized_text)

        # Process tokens for phonemization (reuse existing logic)
        ctx = TokenContext()
        standalone = self._standalone_token_count(processing_tokens) == 1
        for i in range(len(processing_tokens) - 1, -1, -1):
            token = processing_tokens[i]

            # Skip if already has phoneme (punctuation)
            if token.phoneme is not None:
                ctx = self._update_context(ctx, token.phoneme, None)
                continue

            # Check if this is punctuation by content
            is_punct = (
                token.text
                and not any(c.isalnum() for c in token.text)
                and "'" not in token.text
            )

            if is_punct:
                token.phoneme = (
                    token.text if token.text in '.,;:!?-—…"\u201c\u201d' else ""
                )
                token.phoneme_source = PhonemeSource.PUNCTUATION
                token.phoneme_rating = 4
                ctx = self._update_context(ctx, token.phoneme, None)
                continue

            contextual = self.lookup_contextual(
                token.text,
                token.pos_tag or None,
                lemma=token.language_metadata.get("lemma"),
                pos=token.language_metadata.get("pos"),
                morph=token.language_metadata.get("morph"),
                left_context=[
                    item.text for item in processing_tokens[max(0, i - 6) : i]
                ],
                right_context=[item.text for item in processing_tokens[i + 1 : i + 7]],
                sentence_context=normalized_text,
            )
            context_decision: HeteronymDecision | None = None
            lexicon_resolution: LexiconResolution | None = None
            if contextual is None:
                lexicon_resolution = self._resolve_lexicon(
                    token.text, token.pos_tag, None, ctx, standalone=standalone
                )
                ps, rating = lexicon_resolution.phonemes, lexicon_resolution.rating
            else:
                ps, context_decision = contextual
                rating = 4
            subtokens: tuple[EnglishSubtoken, ...] = ()
            if ps is None and not (
                lexicon_resolution is not None and lexicon_resolution.blocked
            ):
                ps, rating, subtokens = self._lookup_subtokens(
                    token.text, token.pos_tag, ctx
                )

            if ps is not None:
                token.phoneme = finalize_english_phonemes(
                    ps, profile=self.frontend_profile
                )
                token.phoneme_source = PhonemeSource.from_rating(rating)
                token.phoneme_rating = rating
                token.language_metadata["frontend_profile"] = self.frontend_profile.id
                if context_decision is not None:
                    token.phoneme_source = PhonemeSource.RULE_BASED
                    token.language_metadata["pronunciation_source"] = (
                        "contextual-heteronym"
                    )
                    token.language_metadata["heteronym_resolution"] = (
                        context_decision.as_dict()
                    )
                elif lexicon_resolution is not None:
                    self._record_processing_lexicon_provenance(
                        token, lexicon_resolution
                    )
                if subtokens:
                    token.language_metadata["subtokens"] = [
                        {
                            "text": item.text,
                            "start": item.start,
                            "end": item.end,
                            "phonemes": item.phonemes,
                            "source": item.source,
                        }
                        for item in subtokens
                    ]
            elif self.fallback is not None:
                # Try fallback
                ps, rating, metadata = self._fallback_result(token.text)
                if ps is not None:
                    token.phoneme = finalize_english_phonemes(
                        ps, profile=self.frontend_profile
                    )
                    if self.use_goruut_fallback:
                        token.phoneme_source = PhonemeSource.GORUUT
                    else:
                        token.phoneme_source = PhonemeSource.ESPEAK
                    token.phoneme_rating = rating
                    token.language_metadata["frontend_profile"] = (
                        self.frontend_profile.id
                    )
                    if metadata is not None:
                        token.language_metadata.update(metadata)
            # Update context
            ctx = self._update_context(ctx, token.phoneme, None)

        # Handle remaining unknown words
        for token in processing_tokens:
            if token.phoneme is None:
                token.phoneme = self.unk
                token.phoneme_source = PhonemeSource.UNKNOWN

        return ProcessedText(
            original=text,
            normalized=normalized_text,
            tokens=processing_tokens,
            normalization_log=norm_steps,
        )

    def _normalize_input(self, text: str) -> str:
        """Normalize text according to whether semantics are already prepared."""
        if getattr(self, "_kokorog2p_prepared_input", False):
            return self.normalizer.normalize_for_g2p(text)
        return self.normalizer(text)

    @staticmethod
    def _merge_spacy_possessive_tokens(
        tokens: list[ProcessingToken],
    ) -> list[ProcessingToken]:
        """Keep a possessive suffix with its stem after spaCy tokenization."""
        merged: list[ProcessingToken] = []
        for token in tokens:
            if (
                token.text == "'s"
                and merged
                and merged[-1].text[-1:].isalnum()
                and merged[-1].char_end == token.char_start
            ):
                stem = merged[-1]
                stem.text += token.text
                stem.char_end = token.char_end
                stem.whitespace = token.whitespace
                continue
            merged.append(token)
        return merged

    def _tokenize_spacy(self, text: str) -> list[GToken]:
        """Tokenize text using spaCy with custom contraction handling.

        Now uses the pipeline normalizer and tokenizer for consistency.

        Args:
            text: Input text.

        Returns:
            List of GToken objects.
        """
        # Normalize text
        normalized_text = self._normalize_input(text)

        # Tokenize using spaCy tokenizer
        processing_tokens = self._merge_spacy_possessive_tokens(
            self.spacy_tokenizer.tokenize(normalized_text)
        )

        # Convert ProcessingToken to GToken and handle punctuation
        tokens: list[GToken] = []
        for ptoken in processing_tokens:
            gtoken = ptoken.to_gtoken()

            # Handle punctuation
            has_alnum = any(c.isalnum() for c in ptoken.text)
            is_punct_tag = ptoken.pos_tag in (
                ".",
                ",",
                "-LRB-",
                "-RRB-",
                "``",
                '""',
                "''",
                ":",
                "$",
                "#",
                "NFP",
            )
            is_punct_text = ptoken.text and not has_alnum

            if is_punct_text or (is_punct_tag and not has_alnum):
                gtoken.phonemes = self._get_punct_phonemes(ptoken.text, ptoken.pos_tag)
                gtoken.set("rating", 4)

            tokens.append(gtoken)

        return tokens

    def _tokenize_simple(self, text: str) -> list[GToken]:
        """Simple tokenization without spaCy.

        Now uses the pipeline normalizer and regex tokenizer for consistency.

        Args:
            text: Input text.

        Returns:
            List of GToken objects.
        """
        # Normalize text
        normalized_text = self._normalize_input(text)

        # Tokenize using regex tokenizer
        processing_tokens = self.regex_tokenizer.tokenize(normalized_text)

        # Convert ProcessingToken to GToken and handle punctuation
        tokens: list[GToken] = []
        for ptoken in processing_tokens:
            gtoken = ptoken.to_gtoken()
            gtoken.tag = ""  # No POS tags in simple tokenizer

            # Handle punctuation (but not contractions or numeric tokens that
            # contain punctuation, such as ``.02`` or ``3.14``).
            has_alnum = any(c.isalnum() for c in ptoken.text)
            if not has_alnum and "'" not in ptoken.text:
                # Assign phoneme for known punctuation using the same method
                # as the spacy tokenizer for consistency.
                gtoken.phonemes = self._get_punct_phonemes(ptoken.text, "")
                gtoken.set("rating", 4)

            tokens.append(gtoken)

        return tokens

    def _get_punct_phonemes(self, text: str, tag: str) -> str:
        """Get phonemes for punctuation tokens.

        For quotes, we use the text itself (which has been converted to curly
        quotes by the tokenizer) rather than relying on spaCy tags which can
        be unreliable for simple alternating quotes.

        The quote characters in the output can be controlled via the
        phoneme_quotes parameter.
        """
        # For non-quote punctuation tags, use the tag mapping
        punct_map = {
            "-LRB-": "(",
            "-RRB-": ")",
        }
        if tag in punct_map:
            return punct_map[tag]

        # Apply quote normalization based on phoneme_quotes setting
        if self.phoneme_quotes == "ascii":
            # Convert curly quotes to ASCII double quotes
            text = text.replace("\u201c", '"').replace("\u201d", '"')
        elif self.phoneme_quotes == "none":
            # Remove all quote characters
            text = text.replace("\u201c", "").replace("\u201d", "").replace('"', "")
        # else: "curly" - keep as-is (default, backward compatible)

        # For all other punctuation (including quotes), use the text itself
        # The tokenizer has already converted quotes to curly quotes with
        # correct directionality (unless phoneme_quotes changes them above)
        puncts = frozenset(';:,.!?—…"""`\u201c\u201d')
        return "".join(c for c in text if c in puncts)

    @staticmethod
    def _strip_punctuation(tokens: list[GToken]) -> None:
        """Remove whitespace around punctuation tokens in phoneme output.

        This removes spaces around punctuation like commas and periods
        in phoneme output.

        Args:
            tokens: List of GToken objects to modify in-place
        """
        for i, token in enumerate(tokens):
            if token.text in [
                ",",
                "—",
                "…",
            ]:
                # Remove trailing whitespace from previous token
                if i > 0:
                    tokens[i - 1].whitespace = ""
                # Remove trailing whitespace from em dash itself
                token.whitespace = ""

    def _update_context(
        self, ctx: TokenContext, phonemes: str | None, token: GToken | None
    ) -> TokenContext:
        """Update context based on processed token."""
        from kokorog2p.en.lexicon import CONSONANTS, VOWELS

        non_quote_puncts = frozenset(";:,.!?—…")

        future_vowel = ctx.future_vowel
        if phonemes:
            for c in phonemes:
                if c in VOWELS:
                    future_vowel = True
                    break
                elif c in CONSONANTS:
                    future_vowel = False
                    break
                elif c in non_quote_puncts:
                    future_vowel = None
                    break

        future_to = (
            token.text.lower() in ("to",) and token.tag in ("TO", "IN", "")
            if token is not None
            else False
        )

        return TokenContext(future_vowel=future_vowel, future_to=future_to)

    def close(self) -> None:
        self.lexicon.close()
        if self._fallback is not None:
            self._fallback.close()
        super().close()

    def lookup(self, word: str, tag: str | None = None) -> str | None:
        """Look up a word in the dictionary.

        Args:
            word: The word to look up.
            tag: Optional POS tag for disambiguation.

        Returns:
            Phoneme string or None if not found.
        """
        ps, _ = self.lexicon(word, tag, None, None)
        if ps is None:
            ps, _, _ = self._lookup_subtokens(word, tag, None)
        return (
            None
            if ps is None
            else finalize_english_phonemes(ps, profile=self.frontend_profile)
        )

    def lookup_contextual(
        self,
        word: str,
        tag: str | None = None,
        *,
        lemma: str | None = None,
        pos: str | None = None,
        morph: str | None = None,
        left_context: str | Sequence[str] | None = None,
        right_context: str | Sequence[str] | None = None,
        sentence_context: str | None = None,
    ) -> tuple[str, HeteronymDecision] | None:
        """Return a contextual heteronym reading when a narrow rule applies.

        Explicit local-file entries are intentional user overrides and therefore
        remain ahead of automatic context inference.
        """
        if not self.resolve_heteronyms:
            return None
        decision = resolve_english_heteronym(
            word,
            lemma=lemma,
            pos=pos,
            tag=tag,
            morph=morph,
            left_context=left_context,
            right_context=right_context,
            sentence_context=sentence_context,
        )
        if decision is None:
            return None
        hit = self.lexicon.lookup_hit(word)
        if hit is not None and hit.source_kind == "file":
            return None
        if hit is not None:
            from dataclasses import replace

            decision = replace(decision, lexicon_id=hit.lexicon_id)
        return ipa_to_kokoro(decision.ipa, british=self.is_british), decision

    def lexicon_evidence(
        self, word: str, tag: str | None = None
    ) -> LexiconEvidence | None:
        """Return evidence from the exact configured English lexicon stack."""
        hit = self.lexicon.lookup_hit(word)
        if hit is None:
            return None
        kind = hit.kind if hit.kind in {"pronunciation", "membership"} else "membership"
        return LexiconEvidence(
            language=self.language,
            lexicon_id=hit.lexicon_id,
            pronunciation=self.lexicon.pronunciation_from_hit(hit, tag),
            kind=kind,
            lexicon_name=hit.name,
            rating=hit.rating,
            phoneme_encoding=hit.phoneme_encoding,
            metadata=hit.metadata,
        )

    def __repr__(self) -> str:
        return f"EnglishG2P(language={self.language!r}, version={self.version!r})"

    def get_target_model(self) -> str:
        """Get the target Kokoro model variant for this G2P instance.

        Returns:
            Model identifier: version string ("1.1" or "1.0").
        """
        return self.version
