# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit tests for the i18n registry and the shipped locale tables."""
from __future__ import annotations

import os
import re
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from isosketch_3d.i18n import TRANSLATIONS

_PLACEHOLDER_RE = re.compile(r"\{([a-z_][a-z0-9_]*)\}")


class TestLocaleRegistry(unittest.TestCase):
    def test_known_locales_are_discovered(self) -> None:
        self.assertIn("pt_BR", TRANSLATIONS)
        self.assertIn("zh_HANS", TRANSLATIONS)

    def test_every_locale_table_is_non_empty(self) -> None:
        for locale, table in TRANSLATIONS.items():
            self.assertTrue(table, f"Locale table for {locale} is empty")

    def test_entries_use_expected_shape(self) -> None:
        for locale, table in TRANSLATIONS.items():
            for key, msgstr in table.items():
                self.assertIsInstance(key, tuple, f"Bad key in {locale}: {key!r}")
                self.assertEqual(len(key), 2, f"Bad key arity in {locale}: {key!r}")
                context, msgid = key
                self.assertIsInstance(context, str, f"Bad context in {locale}: {key!r}")
                self.assertIsInstance(msgid, str, f"Bad msgid in {locale}: {key!r}")
                self.assertTrue(msgid.strip(), f"Empty msgid in {locale}")
                self.assertIsInstance(msgstr, str, f"Bad msgstr in {locale}: {msgstr!r}")
                self.assertTrue(msgstr.strip(), f"Empty translation for {msgid!r} in {locale}")

    def test_simplified_chinese_covers_every_source_string(self) -> None:
        pt_br = TRANSLATIONS["pt_BR"]
        zh_hans = TRANSLATIONS["zh_HANS"]
        missing = sorted(key for key in pt_br if key not in zh_hans)
        self.assertEqual(
            missing,
            [],
            f"zh_HANS is missing {len(missing)} msgid(s), e.g. {missing[:5]}",
        )

    def test_placeholders_are_preserved(self) -> None:
        for locale, table in TRANSLATIONS.items():
            for (_context, msgid), msgstr in table.items():
                if not _PLACEHOLDER_RE.search(msgid):
                    continue
                self.assertEqual(
                    set(_PLACEHOLDER_RE.findall(msgid)),
                    set(_PLACEHOLDER_RE.findall(msgstr)),
                    f"Placeholder mismatch for {msgid!r} in {locale}: {msgstr!r}",
                )

    def test_locale_identifiers_follow_blender_codes(self) -> None:
        for locale in TRANSLATIONS:
            self.assertRegex(locale, r"^[a-z]{2}_[A-Za-z0-9]+$", f"Unexpected locale id: {locale}")


if __name__ == "__main__":
    unittest.main()
