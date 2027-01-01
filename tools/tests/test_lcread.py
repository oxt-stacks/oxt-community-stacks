"""tools/lcread.py: what it makes of a script, and whether the engine
agrees. A line that the engine runs and the reader takes for a comment is
a line that nobody is told about.
"""
import os
import random
import re
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ask_engine  # noqa: E402
import fixtures  # noqa: E402
import lcread  # noqa: E402
import lcscan  # noqa: E402

NBSP, NOT, DIAERESIS = '\xa0', '\xac', '\xa8'


def body(*lines):
    return 'on zmain\n' + '\n'.join(lines) + '\nend zmain\n'


# Places where a line runs, though a careless reader takes it for a
# comment, for a part of a string or for the end of another statement.
# Each has one zmark 1 or zval(1) that the engine comes to. Most of these
# got past the checker until January 2027
WAYS = {
    'a plain line': body('zmark 1'),
    'in a condition': body('if true then zmark 1'),
    'behind a comment': body('/* a */ zmark 1'),
    'on the line below a backslash': body('get \\', '  zval(1)'),

    # ---- what the engine skips without looking for comments in it
    'below "try" and the start of a comment': body('try /*', 'zmark 1', 'end try'),
    'behind a semicolon in a comment behind "try"': body('try -- a; zmark 1', 'end try'),
    'below "repeat" and the start of a comment': body('repeat 1 times /*', 'zmark 1', 'end repeat'),
    'below "send script" and the start of a comment': body('send script "get 1" to me /*', 'zmark 1'),
    'below an unknown word and the start of a comment': 'word /*\n' + body('zmark 1'),
    'below an unknown word and a backslash': 'word \\\n' + body('zmark 1'),
    'below an unknown word and three quotes': 'word """\n' + body('zmark 1'),
    'behind a semicolon in a comment behind an unknown word': 'word -- a; ' + body('zmark 1'),
    'below the end of a handler and the start of a comment': 'on zother\nend zother /*\n' + body('zmark 1'),

    # ---- what is no comment, or a whole one
    'between two whole comments of three characters': body('/*/ zmark 1 /*/'),
    'behind "$#"': body('put $# into x', 'put $# is empty into x zmark 1'),

    # ---- blanks, and the signs that join lines
    'behind a no-break space': body('get' + NBSP + 'zval' + NBSP + '(1)'),
    'below the sign for "not"': body('get ' + NOT + ' a "b', '  zval(1)'),
    'below a diaeresis': body('get ' + DIAERESIS + ' a "b', '  zval(1)'),
    'below a backslash with a comment behind it': body('get \\ /* a', '  zval(1)'),

    # ---- with nothing between two statements
    'behind another statement': body('put 1 into x zmark 1'),
    'behind a number': body('get 0xffzmark 1'),
    'behind "else"': body('if false then', 'get 1', 'else zmark 1'),

    # ---- strings
    'behind a quote with a backslash in format': body('get format("a\\"", zval(1))'),
    'behind a quote with a backslash in matchText': body('get matchText("a\\"", zval(1))'),
    'behind a quote with a backslash in matchChunk': body('get matchChunk("a\\"", zval(1), x, y)'),
    'behind a quote with the sign for "not" in format': body('get format("a' + NOT + '"", zval(1))'),
    'behind a string over two lines in format': body('get format("a\\', '", zval(1))'),
    'behind a format in a format': body('get format("%s%s", format("a"), "b\\" & zval(1) & "c")'),
    'after a format that the engine gave up': body('try', 'beep format', 'catch e', 'end try',
                                                   'get "a\\"" & zval(1)'),
    'after a string that the engine gave up': body('try', 'group format', 'catch e', 'end try',
                                                   'send script "a\\', '/*', 'zmark 1'),
    'behind text of many lines': body('get """', ' " /* a', '""" & zval(1)'),
}


class Reading(unittest.TestCase):
    """What the reader makes of a script, with no engine."""

    def read(self, script):
        """[[text, ...]] of the statements that the engine reads, and of
        those that it may read."""
        statements = lcread.read(script)
        return ([[t.text for t in s.tokens] for s in statements if s.sure],
                [[t.text for t in s.tokens] for s in statements if not s.sure])

    def sure(self, script):
        return self.read(script)[0]

    def test_words_numbers_strings_and_signs(self):
        self.assertEqual([(t.kind, t.text, t.raw) for t in lcread.read('PUT "A b" & 1.5,x into tY')[0].tokens],
                         [('word', 'put', 'PUT'), ('string', 'A b', '"A b"'), ('op', '&', '&'),
                          ('number', '1.5', '1.5'), ('op', ',', ','), ('word', 'x', 'x'), ('word', 'into', 'into'),
                          ('word', 'ty', 'tY')])

    def test_a_number_ends_where_its_digits_do(self):
        self.assertEqual(self.sure('get 0xffopen file x'), [['get', '0xff', 'open', 'file', 'x']])
        self.assertEqual(self.sure('get 1e5launch x'), [['get', '1e5', 'launch', 'x']])
        self.assertEqual(self.sure('get 1.5kill x'), [['get', '1.5', 'kill', 'x']])

    def test_comments(self):
        self.assertEqual(self.read('-- a\n# b\n// c\n/* d\ne */\nput 1'), ([['put', '1']], []))
        # /*/ is a comment that ends where it begins
        self.assertEqual(self.sure('/*/ put 1 /*/'), [['put', '1']])
        # comments do not nest
        self.assertEqual(self.sure('/* a /* b */ put 1'), [['put', '1']])
        # a comment that does not end goes on to the end
        self.assertEqual(self.sure('put 1\n/* a\nput 2'), [['put', '1']])

    def test_a_comment_over_lines_does_not_end_the_statement(self):
        sure, other = self.read('put 1 /* a\nb */ into x')
        self.assertEqual(sure, [['put', '1', 'into', 'x']])
        # (and where the engine skips the comment's start, line 2 is one)
        self.assertEqual(other, [['b', '*', '/', 'into', 'x']])

    def test_a_dollar_sign_makes_a_word_of_the_number_sign(self):
        self.assertEqual(self.sure('put $# into x\nput # into x'), [['put', '$#', 'into', 'x'], ['put']])

    def test_the_signs_that_compare(self):
        # (the last three are what the first three of a Mac's script are
        # elsewhere, when its stack was saved in the old file format)
        for sign in '\u2260\u2264\u2265\x0e\x10\x11':
            with self.subTest(sign=sign):
                self.assertEqual(self.sure('get 1%sshell(x)' % sign), [['get', '1', sign, 'shell', '(', 'x', ')']])
        # no other control character is the end of a word
        for c in '\x01\x08\x0b\x0c\x0f\x12\x1f\x7f\x85':
            with self.subTest(character=c):
                self.assertEqual(self.sure('get a%sb' % c), [['get', 'a%sb' % c]])

    def test_joined_lines(self):
        for sign in ('\\', NOT, DIAERESIS):
            with self.subTest(sign=sign):
                self.assertEqual(self.sure('put 1 %s what is here is not read "\n  into x' % sign),
                                 [['put', '1', 'into', 'x']])

    def test_a_semicolon_ends_a_statement_but_not_in_quotes(self):
        self.assertEqual(self.sure('put "a;b"; put 2'), [['put', 'a;b'], ['put', '2']])

    def test_strings(self):
        self.assertEqual(self.sure('put "a\\" & "b"'), [['put', 'a\\', '&', 'b']])
        self.assertEqual(self.sure('put "abc\nput 2'), [['put', 'abc'], ['put', '2']])
        # a backslash is the sign for what follows it in these only, and
        # only up to their last bracket, or the one of another of them
        for name in ('format', 'matchText', 'MATCHCHUNK', 'format '):
            with self.subTest(name=name):
                self.assertEqual(self.sure('get %s("a\\"b", x)' % name),
                                 [['get', name.strip().lower(), '(', 'a\\"b', ',', 'x', ')']])
        self.assertEqual(self.sure('get merge("a\\" & b)'), [['get', 'merge', '(', 'a\\', '&', 'b', ')']])
        self.assertEqual(self.sure('get format("a") & "b\\" & c')[0][-3:], ['b\\', '&', 'c'])
        self.assertEqual(self.sure('get format(format("a"), "b\\" & c)')[0][-4:], ['b\\', '&', 'c', ')'])
        self.assertEqual(self.sure('get format("a\\\nb", c)'), [['get', 'format', '(', 'a\\\nb', ',', 'c', ')']])

    def test_text_of_many_lines(self):
        self.assertEqual(self.sure('put """\n a "b"\n -- c\n""" into x'), [['put', ' a "b"\n -- c\n', 'into', 'x']])
        # three quotes that are not the last of their line are a string
        # with nothing in it, and the start of another one
        self.assertEqual(self.sure('put """a" into x'), [['put', '', 'a', 'into', 'x']])

    def test_lines_are_numbered_as_people_count_them(self):
        script = 'put 1\r\nput 2\rput \\\n 3\nget format("a\\\nb")\nput 4'
        self.assertEqual([(s.line, s.uncounted, s.recounted) for s in lcread.read(script) if s.sure],
                         [(1, 0, 0), (2, 0, 0), (3, 0, 1), (5, 0, 1), (7, 1, 1)])
        self.assertEqual(lcread.lines('a\r\nb\rc\nd'), ['a', 'b', 'c', 'd'])

    def test_what_begins_behind_a_word_is_read_in_two_ways(self):
        self.assertEqual(self.read('try /* a\nput 1 */'), ([['try']], [['put', '1', '*', '/']]))
        self.assertEqual(self.read('put 1 -- a; put 2'), ([['put', '1']], [['put', '2']]))
        self.assertEqual(self.read('-- a; put 2'), ([], []))
        self.assertIn(['put', '2'], self.read('word """\nput 2\n"""')[1])

    def test_heads(self):
        heads = [(s.line, [t.text for t in s.tokens], s.sure)
                 for s in lcread.heads('word \\\non foo a, b, c, d, e\nput 1')]
        self.assertIn((2, ['on', 'foo', 'a', ',', 'b', ','], False), heads)
        self.assertIn((3, ['put', '1'], True), heads)

    def test_it_ends(self):
        """A script that is made to keep the reader busy is given up, and
        every other one is read in no time."""
        for name, script, given_up in (
                ('joined lines with something behind them', 'a \\ ; b\n' * 20000, True),
                ('joined lines', 'a \\\n' * 60000, False),
                ('a long line of comments', 'a ' + '/**/' * 60000, False),
                ('a semicolon in each of them', 'a ' + '/* ; */' * 60000, False),
                ('comments in comments', '/* a ' * 60000, False),
                ('a word and a comment, again and again', 'a /* ' * 60000, False),
                ('comments with semicolons', 'a /* b; ' * 60000, False),
                ('quotes', '"' * 200001, False),
                ('quotes with backslashes', '"\\" ' * 50000, False),
                ('three quotes', 'a """\n' * 50000, False),
                ('brackets', 'format(' * 50000, False)):
            with self.subTest(name=name):
                began = time.time()
                if given_up:
                    self.assertRaises(lcread.Unreadable, lcread.read, script)
                else:
                    lcread.read(script)
                self.assertLess(time.time() - began, 20)

    def test_every_way_is_read(self):
        for name, script in WAYS.items():
            with self.subTest(way=name):
                self.assertEqual(ran_and_handlers(script)[0], {1})

    def test_the_rules_find_what_stands_there(self):
        for name, script in WAYS.items():
            for command in ('get shell("x")', 'launch document x'):
                changed = script.replace('zmark 1', command).replace('zval', 'shell')
                with self.subTest(way=name, command=command):
                    self.assertIn('process', {f.rule for f in lcscan.scan_script(changed)})


def ran_and_handlers(script):
    """({number: for each zmark and zval that is read}, {(kind, name,
    private, line): for each handler, with every line that the engine may
    count it at})."""
    marks, handlers = set(), set()
    for statement in lcread.read(script):
        t = statement.tokens
        for i, token in enumerate(t):
            if token.text in ('zmark', 'zval'):
                behind = next((b for b in t[i + 1:] if b.text != '('), token)
                marks.add(number(behind.text))
    for kind, name, private, line, statement in lcscan._handlers(script):
        for there in range(line - statement.uncounted, line + statement.recounted + 1):
            handlers.add((kind, name.casefold(), private, there))
    return marks - {None}, handlers


def number(text):
    """The number that a mark's text begins with (1e5 or 0xff may stand
    right behind it: then the engine takes it for a part of it)."""
    found = re.match('[0-9]{1,3}', text)
    return int(found.group(0)) if found else None


class Odd:
    """Scripts of odd pieces, the same for the same seed."""
    SIGNS = ('/*', '*/', '/*/', ';', '"', '--', '#', '//', '\\', NOT, DIAERESIS, '"""', NBSP, '$#', 'word', '0xf',
             '1e5', "'", '(', ')', ',', '&')
    INSIDE = ('a', ' ', '%s', '\\"', '\\"', '\\\\', '\\', ';', '/*', '*/', '--', '\\\n', NOT + '"', '(', ')', ',', '#')
    PUT_IN = SIGNS + ('\n', '\\\n', '"""\n', '\n"""\n', '\r', '\t', '\x0b', '\x0c', '\x85', '\u2028', '\u2029',
                      '\u2260', '\u212a', '\xe9', '{', '[', '<', '?', '.', ' try ', ' end ', ' if ', ' then ',
                      ' else ', ' beep format ', ' format(', '\\"')

    def __init__(self, seed):
        self.r = random.Random(seed)
        self.number = 99        # (every mark has three digits)

    def mark(self, form='zmark %d'):
        self.number += 1
        return form % self.number

    def junk(self):
        pieces = [self.mark() if self.r.random() < .2 else self.r.choice(self.SIGNS)
                  for _ in range(self.r.choice((0, 0, 1, 1, 2, 3, 4)))]
        return self.r.choice((' ', ' ', '')).join(pieces)

    def text(self, depth=2):
        k = self.r.randrange(9) if depth else self.r.randrange(5)
        if k < 4:
            return '"%s"' % ''.join(self.r.choice(self.INSIDE) for _ in range(self.r.choice((0, 1, 2, 3, 5))))
        if k == 4:
            return self.mark('zval(%d)')
        form = ('format(%s, %s)', '(%s & %s)', '%s, %s', '%s & %s')[k - 5]
        return form % (self.text(depth - 1), self.text(depth - 1))

    def line(self, depth=0):
        r, k = self.r, self.r.randrange(20)
        sign, comment = r.choice(('\\', NOT, DIAERESIS)), r.choice(('-- ', '# ', '// ', '--', '/*'))
        plain = (
            lambda: self.mark(), lambda: self.mark() + '; ' + self.mark(), lambda: 'put 1 into x ' + self.mark(),
            lambda: self.mark() + ' ' + comment + self.junk(), lambda: comment + self.junk(),
            lambda: '/*' + self.junk() + '\n' + self.mark() + '\n*/' + self.mark(),
            lambda: 'put 1 + %s %s\n 2 into x' % (sign, self.junk()),
            lambda: 'get the number of lines of the %s\n keys of x %s' % (sign, self.mark()),
            lambda: 'put """\n%s\n""" into x %s' % (self.junk(), self.mark()),
            lambda: 'send script "get 1" to me ' + self.junk(),
            lambda: 'if true then %s else %s' % (self.mark(), self.mark()),
            lambda: 'put %s into x %s' % (r.choice(('$#', '0xff', '1e5', '"a"', '5 /* c */ ')), self.mark()),
            lambda: 'get %s(%s) %s' % (r.choice(('format', 'format', 'matchText', 'merge')), self.text(), self.junk()),
            lambda: 'get %s %s' % (self.text(), self.mark()),
            lambda: 'try\n%s %s\ncatch e\nend try' % (r.choice(('group', 'ungroup', 'copy', 'send script')),
                                                      r.choice(('format', 'matchText', 'format ' + self.text()))),
        )
        if k < len(plain) or depth > 2:
            return plain[k % len(plain)]()
        form = ('try %s\n%s\nend try', 'repeat 1 times %s\n%s\nend repeat', 'if true then %s\n%s\nend if',
                'switch 1\ncase 1 %s\n%s\nend switch')[k % 4]
        return form % (self.junk(), self.lines(depth + 1))

    def lines(self, depth=0):
        return '\n'.join(self.line(depth) for _ in range(self.r.choice((1, 2, 3, 4))))

    def script(self):
        r = self.r
        parts = ['on zmain\n%s\nend zmain %s' % (self.lines(), self.junk())]
        for i in range(r.choice((1, 2, 3))):
            parts.append(r.choice((
                lambda: 'word ' + self.junk(), self.junk, lambda: '-- ' + self.junk(),
                lambda: 'local sVar%d -- %s' % (i, self.junk()), lambda: 'constant kText%d = "a;b"' % i,
                lambda: '%s zother%d -- a\n%s\nend zother%d %s' % (
                    r.choice(('on', 'command', 'function', 'private command')), i, self.lines(1), i, self.junk()),
            ))())
        r.shuffle(parts)
        return '\n'.join(parts) + '\n'

    def spoilt(self):
        """One with something put in or taken out at random places."""
        script = self.script()
        for _ in range(self.r.choice((1, 1, 2, 3))):
            at = self.r.randrange(len(script) + 1)
            script = script[:at] + (self.r.choice(self.PUT_IN) + script[at:] if self.r.random() < .8
                                    else script[at + self.r.choice((1, 1, 2, 5)):])
        return script


class TheEngine(unittest.TestCase):
    """The same script, asked of the engine."""

    def setUp(self):
        fixtures.need_engine(self)

    def compare(self, scripts):
        """How many of the scripts compile, and how many lines of them
        ran. Fails for one of which the reader missed something."""
        compiled = ran = 0
        for script, answer in zip(scripts, ask_engine.ask(scripts)):
            if answer.handlers:
                compiled += 1
                ran += len(answer.ran)
                marks, handlers = ran_and_handlers(script)
                found = {(kind, name.casefold(), private, line) for kind, name, private, line in answer.handlers}
                ran_here = {number(text) for text in answer.ran} - {None}
                self.assertEqual((ran_here - marks, found - handlers), (set(), set()),
                                 'the engine has more of this script than the reader:\n' + script)
        return compiled, ran

    def test_every_way_runs(self):
        for name, answer in zip(WAYS, ask_engine.ask(list(WAYS.values()))):
            with self.subTest(way=name):
                self.assertEqual(answer.ran, ['1'])

    def test_a_handler_has_no_name_but_its_own(self):
        """A later OXT-Beyond may let a line give a handler another name.
        The checker does not know that line: the name would be in no list,
        and nobody would be told that a library takes it. What to do when
        this fails is in docs/MAINTAINING.md, "Moving to a newer
        OXT-Beyond"."""
        script = '%son zother\nzmark 1\nend zother\n' + body('zalias')
        plain, given = ask_engine.ask([script.replace('zalias', 'zother') % '',
                                       script % 'alias "zalias" for "zother"\n'])
        self.assertEqual(plain.ran, ['1'])
        self.assertEqual(sorted(name for _, name, _, _ in given.handlers), ['zmain', 'zother'])
        self.assertEqual(given.ran, [], 'this engine gives a handler another name, which the checker does not know')

    def test_odd_scripts(self):
        compiled, ran = self.compare([Odd('odd %d' % i).script() for i in range(6000)])
        self.assertGreater(compiled, 2000)
        self.assertGreater(ran, 4000)

    def test_spoilt_scripts(self):
        compiled, ran = self.compare([Odd('spoilt %d' % i).spoilt() for i in range(6000)])
        self.assertGreater(compiled, 600)
        self.assertGreater(ran, 1000)


if __name__ == '__main__':
    unittest.main()
