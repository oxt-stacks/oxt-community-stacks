"""tools/licences.py: the licence that goes into every download, and its
text on the site."""
import hashlib
import os
import re
import sys
import unittest

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)

import licences  # noqa: E402
import listing  # noqa: E402
import scan  # noqa: E402

# The licences' own files, as their makers publish them:
# https://www.gnu.org/licenses/gpl-3.0.txt, lgpl-3.0.txt and
# https://www.apache.org/licenses/LICENSE-2.0.txt
AS_PUBLISHED = {
    'GPL-3.0.txt': '3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986',
    'LGPL-3.0.txt': 'e3a994d82e644b03a792a930f574002658412f62407f5fee083f2555c5f23118',
    'Apache-2.0.txt': 'cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30',
}
# The words of the short ones, whatever the line ends are, compared with
# those of the SPDX license list (github.com/spdx/license-list-data)
WORDS = {
    'MIT.txt': 'c963879647034d6c5d7027d8e2b024213589b749d11ba7320032802307bced9c',
    'BSD-2-Clause.txt': 'f521a0b31ca78b7155f74bf1fb5f93e5d7ef4d8e806006a9f7d06c6013d2d47a',
    'BSD-3-Clause.txt': '9eed1fdb8be305760a5b5466eec9f0b03be5861f2a0237c7179385e5afa393d7',
}

# What the IDE's gallery takes of a download, in every OXT-Beyond that has
# one (kMaxFiles and kMaxDownloadBytes in its revCommunityStacks): a stack
# with more is not in its list at all
IDE_FILES = 200
IDE_BYTES = 52428800


def words(text):
    return ' '.join(text.split())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def text_of(name):
    with open(os.path.join(licences.FOLDER, name), encoding='utf-8') as f:
        return f.read()


def a_listing(licence, title='Tom & "Jerry"', author="O'Neil & Co"):
    return {'title': title, 'author': author, 'licence': licence}


class Texts(unittest.TestCase):
    def test_every_licence_a_listing_may_name_has_its_text(self):
        self.assertEqual(sorted(licences.TEXTS), sorted(listing.LIBRARY_LICENCES))
        for names in licences.TEXTS.values():
            for name in names:
                self.assertTrue(os.path.isfile(os.path.join(licences.FOLDER, name)), name)

    def test_they_are_the_licences_own_words(self):
        for name, expected in AS_PUBLISHED.items():
            with open(os.path.join(licences.FOLDER, name), 'rb') as f:
                self.assertEqual(digest(f.read()), expected, name)
        for name, expected in WORDS.items():
            self.assertEqual(digest(words(text_of(name)).encode('utf-8')), expected, name)

    def test_nothing_else_is_in_the_folder(self):
        # (the site serves all of it)
        self.assertEqual(sorted(os.listdir(licences.FOLDER)), sorted(set(AS_PUBLISHED) | set(WORDS)))

    def test_the_short_ones_have_a_place_for_the_name(self):
        for name in WORDS:
            self.assertEqual(text_of(name).count(licences.HOLDERS), 1, name)
        for name in AS_PUBLISHED:
            self.assertEqual(text_of(name).count(licences.HOLDERS), 0, name)


class TheFile(unittest.TestCase):
    def test_it_has_the_name_the_terms_and_the_whole_text(self):
        for licence, names in licences.TEXTS.items():
            for kind in ('stack', 'library'):
                if licence not in listing.licences(kind):
                    continue
                with self.subTest(licence=licence, kind=kind):
                    # (assertTrue: a failure need not print the whole GPL)
                    text = licences.text_for(a_listing(licence), '1.10', kind)
                    self.assertTrue(text.startswith('Tom & "Jerry" 1.10\n'))
                    self.assertEqual(len(re.findall(r"(?m)^Copyright (?:\(C\) |\(c\) )?O'Neil & Co$", text)), 1)
                    self.assertFalse(licences.HOLDERS in text)
                    for name in names:
                        self.assertTrue(text_of(name).replace(licences.HOLDERS, "O'Neil & Co") in text, name)

    def test_only_or_later_is_what_the_author_chose(self):
        for family in ('GPL-3.0', 'LGPL-3.0'):
            only = words(licences.text_for(a_listing(family + '-only'), '1', 'library').split(licences.RULE)[0])
            later = words(licences.text_for(a_listing(family + '-or-later'), '1', 'library').split(licences.RULE)[0])
            self.assertNotIn('later version', only)
            self.assertIn('Free Software Foundation, version 3.', only)
            self.assertIn('either version 3 of the License, or (at your option) any later version.', later)
            for text in (only, later):
                self.assertEqual('GNU Lesser General Public License' in text, family == 'LGPL-3.0')

    def test_it_says_where_the_source_code_is(self):
        def head(kind):
            return words(licences.text_for(a_listing('GPL-3.0-only'), '1', kind).split(licences.RULE)[0])
        self.assertIn('The scripts of the stack are its source code, and they are in it', head('stack'))
        self.assertIn('The script of the library is its source code', head('library'))

    def test_its_lines_are_short_enough_to_read(self):
        for licence in licences.TEXTS:
            text = licences.text_for(a_listing(licence, 'W' * 60, 'W' * 40), '1.2.3.4', 'library')
            for line in text.split('\n'):
                self.assertLessEqual(len(line), 80, line)

    def test_a_file_of_the_authors_is_never_covered_up(self):
        def name(*paths):
            return licences.licence_file(a_listing('GPL-3.0-only'), '1', 'stack', paths)[0]
        self.assertEqual(name(), 'LICENSE.txt')
        self.assertEqual(name('A.oxtstack', 'docs/LICENSE.txt'), 'LICENSE.txt')
        # (two names that differ only by case are one file on most disks)
        self.assertEqual(name('A.oxtstack', 'license.TXT'), 'LICENSE-2.txt')
        self.assertEqual(name('License.txt', 'LICENSE-2.txt'), 'LICENSE-3.txt')

    def test_the_same_bytes_every_time(self):
        one = licences.licence_file(a_listing('LGPL-3.0-or-later'), '1', 'library', [])
        self.assertEqual(one, licences.licence_file(a_listing('LGPL-3.0-or-later'), '1', 'library', []))
        self.assertEqual(one[1].decode('utf-8'), licences.text_for(a_listing('LGPL-3.0-or-later'), '1', 'library'))


class TheIDEStillTakesIt(unittest.TestCase):
    """The licence is one file more in each download. The IDEs that are
    out there leave a stack out of their list when its download has too
    many files or is too big, so the most the scanner passes has to leave
    room for it."""

    def test_room_for_the_file(self):
        most = 0
        for licence in licences.TEXTS:
            # (the longest title and name there can be, in letters of four bytes)
            made = licences.licence_file(a_listing(licence, '\U0001F600' * 60, '\U0001F600' * 40), '1.2.3.4',
                                         'library', [])
            most = max(most, len(made[1]))
        self.assertLess(most, licences.MOST_BYTES)
        self.assertLessEqual(scan.MAX_TOTAL_BYTES + licences.MOST_BYTES, IDE_BYTES)

    def test_a_stack_and_a_library_of_as_many_files_as_there_may_be(self):
        # the listing stays behind and the licence comes in; a library's
        # package has manifest.xml as well
        self.assertLessEqual(scan.MAX_FILES - 1 + 1, IDE_FILES)
        with open(os.path.join(TOOLS, 'scan.py'), encoding='utf-8') as f:
            text = f.read()
        self.assertIn("check_files(folder, MAX_FILES - 1 if kind == 'library' else MAX_FILES)", text)
        self.assertLessEqual(scan.MAX_FILES - 1 - 1 + 1 + 1, IDE_FILES)

    def test_its_name_is_one_the_ide_takes(self):
        for name in ('LICENSE.txt', 'LICENSE-2.txt'):
            self.assertTrue(re.match(r"\A[A-Za-z0-9][A-Za-z0-9 ._()'&,+!-]*\Z", name))


if __name__ == '__main__':
    unittest.main()
