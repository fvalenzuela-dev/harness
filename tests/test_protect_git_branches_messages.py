"""Tests for the language of the block messages of the S-04 hook (plan decision 13)."""

import re

import pytest

import protect_git_branches as hook

MESSAGE_SUFFIXES = ("_MESSAGE", "_GUIDANCE", "_ADVICE")
MIN_MESSAGE_CONSTANTS = 20
RULE_NAME = "S-04"
GUIDANCE_SUFFIXES = ("_GUIDANCE", "_ADVICE")
PLACEHOLDER_PATTERN = re.compile(r"\{[^}]*\}")
QUOTED_PATTERN = re.compile(r"'[^']*'")
OPTION_PATTERN = re.compile(r"--[A-Za-z-]+")
WORD_PATTERN = re.compile(r"[A-Za-z]+")
ENGLISH_WORDS = frozenset(
    {
        "the", "is", "are", "this", "that", "would", "could", "cannot", "not", "be",
        "allowed", "blocked", "branch", "branches", "with", "and", "or", "person",
        "from", "to", "by", "it", "can", "still", "call", "command", "folder",
        "work", "name", "make", "put", "write", "open", "text", "file", "line",
        "break", "missing", "has", "have", "your", "should", "try", "again", "into",
        "update", "updates", "every", "determined", "checked", "first", "switch",
    }
)


def message_constants():
    """Return ``(name, text)`` for every message constant of the hook module."""
    return [
        (name, getattr(hook, name))
        for name in sorted(dir(hook))
        if name.endswith(MESSAGE_SUFFIXES) and isinstance(getattr(hook, name), str)
    ]


def english_words_in(text):
    """Return the common English words left once commands and placeholders are removed."""
    prose = OPTION_PATTERN.sub(" ", QUOTED_PATTERN.sub(" ", PLACEHOLDER_PATTERN.sub(" ", text)))
    return sorted({word for word in WORD_PATTERN.findall(prose) if word.lower() in ENGLISH_WORDS})


def test_the_module_exposes_the_message_constants_the_test_walks():
    names = [name for name, _ in message_constants()]

    assert len(names) >= MIN_MESSAGE_CONSTANTS
    assert "PUSH_PROTECTED_MESSAGE" in names
    assert "UNRESOLVED_ADVICE" in names
    assert "POINTER_GUIDANCE" in names


@pytest.mark.parametrize("name,text", message_constants())
def test_message_constant_has_no_common_english_words(name, text):
    leftovers = english_words_in(text)

    assert leftovers == [], f"{name} still has English words: {leftovers}"


@pytest.mark.parametrize(
    "name,text",
    [(name, text) for name, text in message_constants() if not name.endswith(GUIDANCE_SUFFIXES)],
)
def test_block_message_names_the_rule(name, text):
    assert text.startswith(RULE_NAME + ":")


def test_the_english_detector_flags_an_english_sentence():
    leftovers = english_words_in("S-04: this push would update the protected branch '{branch}'.")

    assert "would" in leftovers
    assert "the" in leftovers


def test_the_english_detector_ignores_commands_and_placeholders():
    leftovers = english_words_in("S-04: la rama '{branch}' y 'git push --all' usan --body-file.")

    assert leftovers == []
