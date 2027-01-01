#!/usr/bin/env python3
"""Cuts xTalk script up into its statements, as OXT-Beyond's engine does.

tools/lcscan.py looks for what a script reaches in the statements that
come from here. A line that the engine runs and this file takes for a
comment is a line that nobody is told about, so two things matter:

1. Every character means what it means to the engine (OXTScriptPoint,
   engine/src/scriptpt.cpp and lextable.cpp there):

   - a no-break space is a space;
   - a line goes on with the next one after a backslash, and after the
     signs that HyperCard's and other old Mac scripts have for it (the
     "not" sign and the diaeresis). What follows the sign on its own line
     is not read at all;
   - /*/ is a whole comment;
   - $# is a word, and not the start of a comment;
   - a number ends where its digits do, and a word can follow it with no
     space between them (also after 0xff and 1e5);
   - three quotes at the end of a line begin text of many lines, and the
     next line that starts with three quotes ends it;
   - in the brackets of format, matchText and matchChunk a quote with a
     backslash before it does not end a string, and neither does the end
     of a line.

2. After some statements the engine skips what is left of the line: after
   "try", after the last line of a handler, after a line between two
   handlers that begins with a word it does not know, and after others.
   It goes to the next line, or to a semicolon that is not in quotes, and
   does not notice what begins on the way:

       try /* this is no comment to the engine
       beep   -- and it beeps

   Which statements these are can change with every engine. So where a
   comment, a joined line or text of many lines begins behind a word,
   both are read: what comes after it when the engine reads it as such,
   and what comes after it when the engine skips it. What only the second
   gives is marked (Statement.sure is False). A comment on a line of its
   own can be read in one way only.

   So can most strings. Where a backslash stands before a quote, both are
   read too: an engine that gave up reading a format(...), which it does
   after "beep" and others, goes on with what a backslash means there.

tools/tests/test_lcread.py asks the engine itself about all of this.

Only the Python standard library is used.
"""
import bisect
import collections
import re

Token = collections.namedtuple('Token', 'kind text raw line')   # kind: word, string, number, op
Statement = collections.namedtuple('Statement', 'line tokens sure starts uncounted recounted')

_BLANKS = re.compile('[ \t\xa0\x00]*')
_JOINS = '\\\xac\xa8'
# A word. Everything outside of ASCII is part of one but the no-break
# space, the two signs that join lines, and the three signs that compare
# (not equal, less or equal, greater or equal). So are the quote ', the
# back quote, @, ? and the control characters, but for three of them: in
# a stack saved in the file format of before LiveCode 7, those are the
# signs that compare to the engine on a Mac (the tables in mcstring.cpp).
_OTHERS = ('\x01-\x08\x0b\x0c\x0f\x12-\x1f\x7f-\x9f\xa1-\xa7\xa9-\xab\xad-\u225f\u2261-\u2263'
           '\u2266-\U0010ffff')
_WORD = re.compile("\\$#|[A-Za-z_$'`@?%s][A-Za-z0-9_.$'`@?%s]*" % (_OTHERS, _OTHERS))
_NUMBER = re.compile(r'[0-9.](?:[0-9.]|[eE][+-]?|[xXa-dfA-DF])*')
_STRING_STOPS = re.compile('["\n%s]' % re.escape(_JOINS))
# In the brackets of these, the signs that join lines say that the next
# character is part of the string
_ESCAPING = ('format', 'matchtext', 'matchchunk')
_TEXT_OPENS = re.compile('"""[ \t\xa0]*\n')
_TEXT_CLOSES = re.compile('^[ \t\xa0]*"""', re.M)


# How many tokens tell what a statement begins
HEAD = 6


class Unreadable(Exception):
    """The script is made so that it cannot be read in a sensible time."""


def lines(script):
    """The lines of a script, as the engine counts them."""
    return script.replace('\r\n', '\n').replace('\r', '\n').split('\n')


class _Script:
    def __init__(self, script):
        self.text = '\n'.join(lines(script)) + '\n'
        self.lines = [0] + [m.end() for m in re.finditer('\n', self.text)]
        self.comment_ends = [m.start() for m in re.finditer(r'\*/', self.text)]
        self.text_ends = [(m.start(), m.end()) for m in _TEXT_CLOSES.finditer(self.text)]
        # The quotes, and the semicolons: first those with an even number
        # of quotes before them in the script, then the others
        self.quotes, self.semicolons = [], ([], [])
        for m in re.finditer('[";]', self.text):
            if m.group(0) == '"':
                self.quotes.append(m.start())
            else:
                self.semicolons[len(self.quotes) % 2].append(m.start())
        # What was read before: a place can be read more than once
        self.words, self.strings = {}, {}
        # The line ends that may be part of a string, and those that a
        # sign for a joined line stands before
        self.in_strings, self.joins = set(), set()
        # How much is read before the script is given up. (The scripts of
        # people take less than a quarter of it)
        self.left = 8 * len(self.text) + 1000000
        self._from = self._to = self._line = 0

    def line(self, at):
        """The number of the line that `at` is on."""
        if not self._from <= at < self._to:
            self._line = bisect.bisect_right(self.lines, at)
            self._from = self.lines[self._line - 1]
            self._to = self.lines[self._line] if self._line < len(self.lines) else len(self.text) + 1
        return self._line

    def line_end(self, at):
        """Where the line that `at` is on ends."""
        self.line(at)
        return self._to - 1

    def skipped(self, at):
        """Where the engine goes on when it skips the rest of the line
        from `at` on: behind a semicolon that is not in quotes, or on the
        next line."""
        end = self.line_end(at)
        unquoted = self.semicolons[bisect.bisect_left(self.quotes, at) % 2]
        i = bisect.bisect_left(unquoted, at)
        return unquoted[i] + 1 if i < len(unquoted) and unquoted[i] < end else end + 1

    def statement(self, at):
        """The statement that begins at `at`: (its tokens, the numbers of
        those that a joined line begins with, where the next statement
        begins, where the engine may go on instead)."""
        text, tokens, others, starts = self.text, [], [], []
        joined = escapes = False
        brackets = []           # for each open one: whether it began the escapes
        while True:
            start = at
            at = _BLANKS.match(text, at).end()
            self.left -= 1 + at - start
            if self.left < 0:
                raise Unreadable('the script is made so that it takes too long to read')
            if at >= len(text):
                break
            c = text[at]
            pair = text[at:at + 2]
            if c == '\n' or c == ';':
                at += 1
                break
            if c == '#' or pair == '--' or pair == '//':
                end = self.line_end(at)
                if tokens:
                    self._other(others, at, end)
                at = end + 1
                break
            if pair == '/*':
                i = bisect.bisect_left(self.comment_ends, at + 1)
                end = self.comment_ends[i] + 2 if i < len(self.comment_ends) else len(text)
                if tokens:
                    self._other(others, at, end)
                at = end
                continue
            if c in _JOINS:
                end = self.line_end(at)
                self.joins.add(end)
                if tokens:
                    self._other(others, at, end)
                    joined = True
                at = end + 1
                continue
            if joined:
                starts.append(len(tokens))
                joined = False
            if c == '"':
                token, at, other = self._string(at, escapes)
                if other is not None:
                    others.append(other)
            else:
                token, at = self._word(at)
                if c == '(':
                    brackets.append(bool(tokens) and tokens[-1].kind == 'word' and tokens[-1].text in _ESCAPING)
                    escapes = escapes or brackets[-1]
                elif c == ')' and brackets and brackets.pop():
                    # (also for a format(...) inside another one)
                    escapes = False
            tokens.append(token)
        return tokens, starts, at, others

    def _other(self, others, at, end):
        """Notes where the engine goes on if it skips what begins at `at`
        and would end at `end`. (A place that is read anyway, because the
        line ends there, need not be noted.)"""
        place = self.skipped(at)
        if place < end or self.text[place - 1] == ';':
            others.append(place)

    def _word(self, at):
        """(token, where it ends) for the word, the number or the sign at
        `at`."""
        if at not in self.words:
            m, kind = _WORD.match(self.text, at), 'word'
            if not m:
                m, kind = _NUMBER.match(self.text, at), 'number'
            raw = m.group(0) if m else self.text[at]
            # (casefold: the Kelvin sign is the letter k to the engine, and
            # the long s is an s in a name)
            self.words[at] = Token(kind if m else 'op', raw.casefold(), raw, self.line(at)), at + len(raw)
            self.left -= len(raw)
        return self.words[at]

    def _string(self, at, escapes):
        """(token, where it ends, where the engine may go on instead or
        None) for the string at `at`."""
        if (at, escapes) not in self.strings:
            self.strings[at, escapes] = self._read_string(at, escapes)
            self.left -= len(self.strings[at, escapes][0].text)
        return self.strings[at, escapes]

    def _read_string(self, at, escapes):
        text = self.text
        opens = _TEXT_OPENS.match(text, at)
        if opens:
            i = bisect.bisect_left(self.text_ends, (opens.end(), 0))
            if i < len(self.text_ends):
                start, end = self.text_ends[i]
                # (the content is read as script too: this may be skipped)
                return Token('string', text[opens.end():start], '"""', self.line(at)), end, opens.end()
        plain, escaped, over = self._ends(at)
        (end, closed), (other, _) = (escaped, plain) if escapes else (plain, escaped)
        if other != end:
            # (also where the line ends inside the string: that is a
            # mistake, but not every one keeps the script from compiling)
            self.in_strings.update(over)
        token = Token('string', text[at + 1:end - 1 if closed else end], text[at:end], self.line(at))
        return token, end, other if other != end else None

    def _ends(self, at):
        """Where the string that opens at `at` ends: when a backslash is
        a backslash, and when it is the sign that the next character is
        part of the string, each as (place, whether a quote is what ends
        it); and the line ends that are in the string then."""
        text, plain, over = self.text, None, []
        start = at
        while True:
            at = _STRING_STOPS.search(text, at + 1).start()
            if text[at] not in _JOINS:
                break
            # the sign, and what it stands before
            at += 1
            if text[at] == '"':
                plain = plain or (at + 1, True)
            elif text[at] == '\n':
                plain = plain or (at, False)
                over.append(at)
            if at + 1 == len(text):
                break
        escaped = (at + 1, True) if text[at] == '"' else (at, False)
        self.left -= at - start
        return plain or escaped, escaped, over


def read(script):
    """[Statement] for every statement of a script, in the order of their
    places in it: the number of its line, its tokens, whether the engine
    is sure to read it (if the script compiles at all), and which tokens a
    joined line begins with.

    The engine may have another number for the line: it does not count a
    line that ends inside a string, and some of the joined lines it counts
    twice (one behind "the number of lines of the", for example). How many
    lines there are, up to this one, that it may not have counted, and how
    many that it may have counted twice, are the last two.

    Comments are left out, and a semicolon starts another statement on
    the same line. Words are lower-cased (xTalk does not tell case
    apart); strings keep their text, without the quotes."""
    it = _Script(script)
    found = {}
    todo = [0]
    sure = True
    while todo:
        at = todo.pop()
        while at < len(it.text) and at not in found:
            tokens, starts, end, others = it.statement(at)
            found[at] = tokens, sure, starts, end
            todo += others
            at = end
        # (the first time round is the script as it is written)
        sure = False
    in_strings, joins = sorted(it.in_strings), sorted(it.joins)
    return [Statement(tokens[0].line, tokens, sure, starts,
                      bisect.bisect_left(in_strings, at), bisect.bisect_left(joins, end))
            for at, (tokens, sure, starts, end) in sorted(found.items()) if tokens]


def statements(script):
    """Yields (line number, [Token, ...]) for every statement that read()
    gives."""
    for statement in read(script):
        yield statement.line, statement.tokens


def heads(script):
    """Yields a Statement with no more than its first tokens for
    everything that the engine may take for one: for every statement, and
    for every line that is joined to the one before it, in case the
    engine skips the sign that joins them."""
    for statement in read(script):
        yield statement._replace(tokens=statement.tokens[:HEAD])
        for i in statement.starts:
            yield statement._replace(line=statement.tokens[i].line, tokens=statement.tokens[i:i + HEAD], sure=False)
