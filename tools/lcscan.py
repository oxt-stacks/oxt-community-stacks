#!/usr/bin/env python3
"""Reads xTalk script and says what it can reach.

This is the part of the scanner that looks at script text. It answers
with *findings*, each one a rule that matched a line of a script:

    Finding(rule, level, where, line, text)

`level` is what the rule means for a shared stack:

    "uses:internet"    the stack talks to other machines
    "uses:files"       it reads or writes files
    "uses:javascript"  it runs JavaScript in the page it plays in
    "refuse"           it cannot be shared (see RULES for each reason)
    "note"             something for the person who reviews it to look at

The "uses" levels become the badges on the stack's page. None of this is
proof of what a script will do: xTalk can build script at run time (do,
send, value), and a stack that wants to hide something can. That is why
shared stacks play inside a web browser, which is the wall that holds;
this file is for honest labels and for pointing a reviewer at the lines
worth reading. The "note" findings mark where the labels may be
incomplete.

Only the Python standard library is used.
"""
import collections
import json
import os
import re

import lcread

Finding = collections.namedtuple('Finding', 'rule level where line text')

# rule -> (level, what to tell people). The text is shown to authors and
# reviewers, so it is in plain words.
RULES = collections.OrderedDict([
    # ---- refused
    ('process', ('refuse', 'runs other programs on the computer (shell, open process, launch)')),
    ('other-language', ('refuse', 'runs AppleScript or another scripting language of the computer')),
    ('registry', ('refuse', 'reads or changes the Windows registry')),
    ('externals', ('refuse', 'loads native code (an external or an extension of its own)')),
    ('remote-code', ('refuse', 'opens a stack or runs script fetched from an address')),
    ('suite-not-on-web', ('refuse', 'uses an xTalk Suite library that is not part of the web engine')),
    # ---- badges
    ('url', ('uses:internet', 'gets or sends data at an address (url)')),
    ('socket', ('uses:internet', 'opens network connections')),
    ('launch-url', ('uses:internet', 'opens web pages (launch url)')),
    ('net-library', ('uses:internet', 'uses a networking library')),
    ('net-setting', ('uses:internet', 'changes how the engine reaches the network')),
    ('database', ('uses:internet', 'connects to a database, which may be on another machine')),
    ('suite-network', ('uses:internet', 'uses an xTalk Suite networking library')),
    ('file', ('uses:files', 'reads or writes files')),
    ('file-dialog', ('uses:files', 'asks you to choose a file or a folder')),
    ('file-library', ('uses:files', 'uses a library that reads or writes files')),
    ('javascript', ('uses:javascript', 'runs JavaScript in the page it plays in')),
    # ---- for the reviewer
    ('do', ('note', 'runs script that it builds while it runs (do)')),
    ('send', ('note', 'sends a message whose name it works out while it runs')),
    ('value', ('note', 'evaluates an expression it builds while it runs (value, merge)')),
    ('set-script', ('note', 'changes the script of an object while it runs')),
    ('stackfiles', ('note', 'changes where the engine looks for other stacks')),
    ('desktop-only', ('note', 'uses something that only exists on the desktop')),
])

# ---------------------------------------------------------------- statements

# (lcread.py: what the engine takes for a comment, a string, the end of a
# line, and so on)
Token, statements = lcread.Token, lcread.statements


def _split_clauses(tokens):
    """A statement's clauses: "if x then A else B" is three, and each can
    start a command."""
    clause = []
    for t in tokens:
        if t.kind == 'word' and t.text in ('then', 'else'):
            if clause:
                yield clause
            clause = []
        else:
            clause.append(t)
    if clause:
        yield clause


# The commands that the rules look at
_COMMANDS = frozenset('''
    open launch kill accept read write close delete clear create new rename answer ask save
    export import record load post do debugdo send call dispatch request set insert start library
    go modal modeless palette toplevel sheet drawer popup include require
'''.split())
# Words that cannot begin what a command is given: there is no command in
# "put launch into x", and there is one in "put 1 into x launch tApp"
_NO_VALUE = frozenset('''
    into after before to of in is isn and or with as by from for contains begins ends
    div mod wrap bitand bitor bitxor within among at than
'''.split())


class _Work:
    """How much more may be looked at before a script is given up. The
    words of one line are looked at again for each command in it, which
    is nothing for a line that somebody wrote, and has no end for one
    that is made to keep this check busy."""
    def __init__(self, left=5000000):
        self.left = left

    def take(self, count):
        self.left -= count
        if self.left < 0:
            raise lcread.Unreadable('the script has lines that take too long to read')


def _commands(tokens, work):
    """(command, what follows it in its clause, whether it is the first
    word there) for each word of a statement that can be a command. The
    engine takes two statements on one line with nothing between them, so
    a command can stand anywhere."""
    for clause in _split_clauses(tokens):
        for i, t in enumerate(clause):
            if t.kind != 'word' or (i and t.text not in _COMMANDS):
                continue
            work.take(len(clause) - i)
            rest = clause[i + 1:]
            if i and (not rest or (rest[0].text in _NO_VALUE if rest[0].kind == 'word'
                                   else rest[0].kind == 'op' and rest[0].text not in '([{')):
                continue
            yield t.text, rest, i == 0


# ---------------------------------------------------------------- handlers a script defines

_HANDLER_START = ('on', 'command', 'function', 'getprop', 'setprop', 'before', 'after')


def _handlers(script):
    """(kind, name, private, line, statement) for everything in a script
    that the engine may take for the first line of a handler."""
    for statement in lcread.heads(script):
        words = statement.tokens
        private = words[0].kind == 'word' and words[0].text == 'private'
        if private:
            words = words[1:]
        if len(words) >= 2 and words[0].kind == 'word' and words[0].text in _HANDLER_START \
                and words[1].kind == 'word':
            kind = 'command' if words[0].text == 'on' else words[0].text
            yield kind, words[1].raw, private, words[0].line, statement


def handlers(script):
    """[(kind, name, private, line)] for every handler a script defines,
    in the order they are written. kind is "command" (also for "on"),
    "function", "getprop", "setprop", "before" or "after"; name is as its
    author wrote it."""
    return [h[:4] for h in _handlers(script) if h[4].sure]


def defined_handlers(script):
    """The names of the handlers a script defines, lower-cased."""
    return {name.casefold() for _, name, _, _ in handlers(script)}


def compare_handlers(script, of_engine):
    """Looks in a script's text for the handlers that the engine finds in
    it, [(kind, name, private, line)], and gives two lists of them: those
    that a reader of the script sees, each with the line that it is on,
    and the others. Those are in what looks like a comment, a string or
    the end of another line (what lcread.py is not sure of), or nowhere
    that it knows of. Nobody who reads the script is told about them."""
    places = collections.defaultdict(list)
    for kind, name, private, line, statement in _handlers(script):
        places[kind, name.casefold(), private].append((line, statement))
    seen, unseen = [], []
    for kind, name, private, line in of_engine:
        # (the engine has the number of a line in 16 bits. Of two handlers
        # with one name it takes the first; where the number does not tell
        # them apart, it is said to be the one that a reader does not see)
        found = [(there, statement) for there, statement in places[kind, name.casefold(), private]
                 if (line - there + statement.uncounted) % 65536 <= statement.uncounted + statement.recounted]
        hidden = [there for there, statement in found if not statement.sure]
        if found and not hidden:
            seen.append((kind, name, private, found[0][0]))
        else:
            unseen.append((kind, name, private, min(hidden, key=lambda there: abs(there - line), default=line)))
    return sorted(seen, key=lambda h: h[3]), unseen


# The messages the engine itself sends. A library that handles one of
# these sits in the message path of every stack and sees that message
# from all of them, which is worth a reviewer's look.
ENGINE_MESSAGES = frozenset('''
    startup shutdown shutdownrequest openstack preopenstack closestack closestackrequest
    opencard preopencard closecard openbackground preopenbackground closebackground
    opencontrol preopencontrol closecontrol newstack newcard newbackground newbutton
    newfield newimage newgraphic newplayer newscrollbar newgroup newwidget newtool
    deletestack deletecard deletebackground deletebutton deletefield deleteimage
    deletegraphic deleteplayer deletescrollbar deletegroup deletewidget
    mouseup mousedown mousemove mouseenter mouseleave mousewithin mouserelease
    mousedoubleup mousedoubledown mousestilldown mousedownincontrol rawkeydown rawkeyup
    keydown keyup returnkey enterkey tabkey escapekey deletekey backspacekey
    arrowkey functionkey commandkeydown controlkeydown optionkeydown
    returninfield enterinfield openfield closefield exitfield textchanged
    selectionchanged focusin focusout idle resizestack movestack iconifystack
    uniconifystack resume suspend resumestack suspendstack savestackrequest
    menupick dragstart dragenter dragleave dragmove dragdrop dragend
    cutkey copykey pastekey undokey linkclicked nameChanged idchanged
    librarystack releasestack errordialog scriptparsingerror scriptexecutionerror
    appleevent socketerror socketclosed sockettimeout urlwakeup
    touchstart touchmove touchend touchrelease orientationchanged
    relaunch desktopchanged systemappearancechanged
'''.lower().split())


def message_path_lines(script):
    """[(line, text)] of the statements that put a script where it gets
    the messages of every stack: "insert the script of ... into front"
    or "back", and "start using". Ordinary in a library, which is why
    only a library is asked."""
    found = []
    work = _Work()
    for line, tokens in statements(script):
        for cmd, rest, _ in _commands(tokens, work):
            first = rest[0].text if rest and rest[0].kind == 'word' else ''
            if (cmd == 'insert' and _has(rest, 'script') and _has(rest, 'front', 'back')) \
                    or (cmd == 'start' and first in ('using', 'library') and not _font(rest)) \
                    or (cmd == 'library' and first == 'stack'):
                found.append((line, ' '.join(t.raw for t in tokens)[:200]))
                break
    return found


def _font(tokens):
    """Whether what follows "start" is "using font file ...", which puts
    no script anywhere."""
    return len(tokens) > 1 and tokens[1].kind == 'word' and tokens[1].text == 'font'


# ---------------------------------------------------------------- the rules

_FILE_SCHEMES = ('file:', 'binfile:', 'resfile:')
_NET_SCHEMES = ('http:', 'https:', 'ftp:', 'ftps:', 'sftp:', 'ws:', 'wss:', 'mailto:', 'smtp:')

# functions, by name: name(...), and "the name of ..." for those with one
# parameter
_FUNCTIONS = {
    'shell': 'process',
    'queryregistry': 'registry', 'setregistry': 'registry', 'deleteregistry': 'registry',
    'listregistry': 'registry',
    'files': 'file', 'folders': 'file', 'directories': 'file',
    'specialfolderpath': 'file', 'tempname': 'file', 'mcisendstring': 'file',
    'copyresource': 'file', 'deleteresource': 'file', 'getresource': 'file', 'getresources': 'file',
    'setresource': 'file',
    'hostnametoaddress': 'socket', 'hostaddresstoname': 'socket', 'hostaddress': 'socket',
    'peeraddress': 'socket', 'dnsservers': 'socket', 'opensockets': 'socket',
    'urlstatus': 'url', 'cachedurls': 'url',
    'value': 'value', 'merge': 'value',
}
# functions with no parameter: "the <name>"
_THE = {
    'files': 'file', 'folders': 'file', 'directories': 'file', 'tempname': 'file',
    'opensockets': 'socket', 'dnsservers': 'socket', 'hostaddress': 'socket',
}
# properties, which need no "the"
_PROPERTIES = {
    'defaultfolder': 'file',
    'shellpath': 'process', 'shellcommand': 'process', 'hideconsolewindows': 'process',
    'httpproxy': 'net-setting', 'httpheaders': 'net-setting', 'sslcertificates': 'net-setting',
}
# what can stand between "the" and the name of a function or a property
_KINDS = ('the', 'detailed', 'long', 'short', 'abbreviated', 'abbrev', 'abbr', 'effective', 'internet',
          'english', 'system')
# "the value of scrollbar 1" asks for no expression's value
_OBJECTS = ('button', 'field', 'scrollbar', 'graphic', 'image', 'player', 'widget', 'group', 'card',
            'stack', 'control', 'me', 'btn', 'fld', 'sb')
# library handlers, by the start of their name
_LIBRARY_STARTS = (
    ('revzip', 'file-library'),
    ('revcopyfile', 'file-library'), ('revcopyfolder', 'file-library'),
    ('revdeletefolder', 'file-library'), ('revmovefolder', 'file-library'),
    ('revopendatabase', 'database'), ('revdb_connect', 'database'), ('revdatabase', 'database'),
    ('liburl', 'net-library'), ('tsnet', 'net-library'), ('revmail', 'net-library'),
    ('revgourl', 'launch-url'), ('revxmlrpc', 'net-library'),
    ('revbrowser', 'desktop-only'),
)
# (each rev... handler of the engine's libraries has a second name that
# begins with oxt...)
_PREFIXES = _LIBRARY_STARTS + tuple(('oxt' + start[3:], rule) for start, rule in _LIBRARY_STARTS
                                    if start.startswith('rev'))
# what "read from", "write to" and "close" name
_CHANNELS = {'file': 'file', 'process': 'process', 'driver': 'process', 'socket': 'socket'}
# the commands that open a stack or run script: with a url in the same
# statement they fetch code from an address
_RUNS = ('go', 'modal', 'modeless', 'palette', 'toplevel', 'sheet', 'drawer', 'popup',
         'do', 'debugdo', 'send', 'dispatch', 'call', 'insert', 'start', 'library', 'include', 'require')


def _strings(tokens):
    return [t.text for t in tokens if t.kind == 'string']


def _has(tokens, *names):
    return any(t.kind == 'word' and t.text in names for t in tokens)


def _index(tokens, name, start=0):
    for i in range(start, len(tokens)):
        if tokens[i].kind == 'word' and tokens[i].text == name:
            return i
    return -1


def _scheme(text):
    low = text.strip().lower()
    for s in _FILE_SCHEMES:
        if low.startswith(s):
            return 'file'
    for s in _NET_SCHEMES:
        if low.startswith(s):
            return 'url'
    return None


def _bracketed(tokens, start, work):
    """The tokens from the bracket at `start` to the one that closes it."""
    depth = 0
    for i in range(start, len(tokens)):
        work.take(1)
        if tokens[i].kind == 'op' and tokens[i].text == '(':
            depth += 1
        elif tokens[i].kind == 'op' and tokens[i].text == ')':
            depth -= 1
            if not depth:
                return tokens[start:i + 1]
    return tokens[start:]


def _url_rules(tokens, at, work):
    """What the "url" at `at` in a statement reaches: files when its
    address is one, as far as it can be read there, and the internet
    otherwise (also when the address is worked out at run time and
    cannot be read here)."""
    address = tokens[at + 1:at + 2]
    for start in (at + 1, at + 2):
        # url ("file:" & tName), url format("file:%s", tName)
        if start < len(tokens) and tokens[start].kind == 'op' and tokens[start].text == '(':
            address = _bracketed(tokens, start, work)
            break
        if tokens[start:start + 1] and tokens[start].kind != 'word':
            break
    found = {_scheme(s) for s in _strings(address)} - {None}
    if found == {'file'}:
        return ['file']
    if found == {'file', 'url'}:
        return ['file', 'url']
    return ['url']


def scan_script(script, where='', suite=None, defined=None, _depth=0, _work=None, _commands_too=True):
    """The findings of one script. `suite` is load_suite()'s index of the
    xTalk Suite's handlers; `defined` the handler names the whole upload defines (a
    stack that carries its own copy of a pure-script library is calling
    its own handlers). Raises lcread.Unreadable for a script that is made
    so that this would take too long."""
    out = []
    suite_names = suite or {}
    defined = defined or set()
    work = _work or _Work()

    def add(rule, line, tokens):
        text = ' '.join(t.raw for t in tokens)
        if len(text) > 200:
            text = text[:197] + '...'
        out.append(Finding(rule, RULES[rule][0], where, line, text))

    for line, tokens in statements(script):
        seen = set()
        sqlite = None

        def hit(rule, line=line, tokens=tokens):
            if rule and rule not in seen:
                seen.add(rule)
                add(rule, line, tokens)

        def read(text, line=line, commands=True):
            # script that stands in a string, where it can be read; or an
            # expression, in which there are no commands
            if _depth < 3:
                out.extend(f._replace(line=line) for f in
                           scan_script(text, where, suite, defined, _depth + 1, work, commands))

        # ---- anywhere in the statement
        for i, t in enumerate(tokens):
            if t.kind != 'word':
                continue
            nxt = tokens[i + 1] if i + 1 < len(tokens) else None
            prev = tokens[i - 1] if i else None
            asked = prev is not None and prev.kind == 'word' and prev.text in _KINDS
            if t.text in _FUNCTIONS and nxt is not None:
                if (nxt.kind == 'op' and nxt.text == '(') or (
                        asked and nxt.kind == 'word' and nxt.text == 'of'
                        and not (t.text == 'value' and i + 2 < len(tokens) and tokens[i + 2].text in _OBJECTS)):
                    hit(_FUNCTIONS[t.text])
                    for text in _evaluated(tokens, i):
                        read(text, commands=False)
            if asked and t.text in _THE:
                hit(_THE[t.text])
            if t.text in _PROPERTIES:
                hit(_PROPERTIES[t.text])
            if t.text == 'directory' and (asked or (prev is not None and prev.text == 'set')):
                hit('file')
            if t.text == 'url':
                for rule in _url_rules(tokens, i, work):
                    hit(rule)
            for prefix, rule in _PREFIXES:
                if t.text.startswith(prefix):
                    if rule == 'database':
                        # (SQLite's database is a file)
                        if sqlite is None:
                            sqlite = any('sqlite' in s.lower() for s in _strings(tokens))
                        if sqlite:
                            rule = 'file-library'
                    hit(rule)
                    break
            member = suite_names.get(t.text)
            if member and t.text not in defined:
                hit('suite-not-on-web' if member[1] == 'blocked' else 'suite-network')

        # ---- commands
        for cmd, rest, begins in _commands(tokens, work) if _commands_too else ():
            first = rest[0].text if rest and rest[0].kind == 'word' else ''
            if cmd == 'open':
                if first in ('file', 'folder', 'directory'):
                    hit('file')
                elif first in ('process', 'elevated', 'driver'):
                    hit('process')
                elif first in ('socket', 'secure', 'datagram'):
                    hit('socket')
                elif first == 'printing':
                    if _has(rest, 'pdf', 'file'):
                        hit('file')
                elif _has(rest, 'url'):
                    # (any other "open" is a "go")
                    hit('remote-code')
            elif cmd == 'launch':
                if first == 'url':
                    hit('launch-url')
                else:
                    hit('process')
            elif cmd == 'kill':
                if begins or _has(rest, 'process'):
                    hit('process')
            elif cmd == 'accept':
                if first in ('connections', 'secure', 'datagram', 'datagrams'):
                    hit('socket')
            elif cmd in ('read', 'write'):
                for i, t in enumerate(rest[:-1]):
                    if t.kind == 'word' and t.text in ('from', 'to') and rest[i + 1].kind == 'word':
                        hit(_CHANNELS.get(rest[i + 1].text))
            elif cmd == 'close':
                hit(_CHANNELS.get(first))
            elif cmd in ('delete', 'clear'):
                if first in ('file', 'folder', 'directory'):
                    hit('file')
            elif cmd in ('create', 'new'):
                if first in ('folder', 'directory', 'alias'):
                    hit('file')
            elif cmd == 'rename':
                if begins or _has(rest, 'to'):
                    hit('file')
            elif cmd in ('answer', 'ask'):
                if first in ('file', 'files', 'folder', 'directory'):
                    hit('file-dialog')
            elif cmd == 'save':
                hit('file')
            elif cmd in ('export', 'import', 'record'):
                if _has(rest, 'file'):
                    hit('file')
            elif cmd == 'load':
                if first == 'extension':
                    hit('externals')
            elif cmd == 'post':
                hit('url')
            elif cmd in ('do', 'debugdo'):
                languages = _languages(rest)
                for language in languages:
                    hit('javascript' if language == 'javascript' else 'other-language')
                if not languages:
                    # (one string and nothing added to it is script that
                    # can be read here, and is: do "delete file x")
                    written = _string_first(rest)
                    if written is not None:
                        read(written)
                    if not (len(rest) == 1 and written is not None) and not _only_true_or_false(rest):
                        hit('do')
            elif cmd in ('send', 'call', 'dispatch'):
                args = rest
                if (cmd == 'dispatch' and first in ('command', 'function')) or first == 'script':
                    args = rest[1:]
                # send "showRow" && tRow to me: the message is named in
                # the script, whatever is added to it; read the string as
                # the statement it is
                written = _string_first(args)
                if written is not None:
                    read(written)
                # (but "send script" runs all of it, as "do" does)
                if written is None or not _named(args) or (first == 'script' and _added(args)):
                    hit('send')
                if cmd == 'send' and _program_after(rest, 'to'):
                    hit('process')
            elif cmd == 'request':
                # request ... from program ...
                if (begins and first != 'appleevent') or _program_after(rest, 'from', 'of'):
                    hit('process')
            elif cmd == 'set':
                # set [the] [effective] <property> of ...
                at = 0
                while at < len(rest) and rest[at].kind == 'word' and rest[at].text in _KINDS:
                    at += 1
                prop = rest[at].text if at < len(rest) and rest[at].kind == 'word' else ''
                if prop == 'script':
                    hit('set-script')
                    if _has(rest, 'url'):
                        hit('remote-code')
                elif prop in ('externals', 'externalpackages'):
                    hit('externals')
                elif prop == 'stackfiles':
                    hit('stackfiles')
                elif prop == 'printcommand':
                    # (the program that prints, on Linux: whatever the
                    # script says it is)
                    hit('process')
                elif prop == 'printeroutput':
                    hit('file')
                elif prop == 'filename' and 'url' in {_scheme(x) for x in _strings(rest)}:
                    hit('url')
            if cmd in _RUNS and _has(rest, 'url'):
                # (go url, do url, set the script to url ...; "start
                # using" and "insert" only with a url in them)
                hit('remote-code')
    return out


def _string_first(tokens):
    """The text of the string that an expression begins with, also in
    brackets, or None."""
    for t in tokens:
        if t.kind == 'string':
            return t.text
        if t.kind != 'op' or t.text != '(':
            return None
    return None


def _added(tokens):
    """The first two tokens of what is added to the string that an
    expression begins with, or nothing."""
    for i, t in enumerate(tokens):
        if t.kind == 'string':
            added = tokens[i + 1:i + 3]
            return added if added and added[0].kind == 'op' and added[0].text not in '()' else []
    return []


def _named(tokens):
    """Whether the message of a "send" whose text begins with a string is
    named in that string: nothing is added to it, or not to its first
    word."""
    written, added = _string_first(tokens), _added(tokens)
    if not added:
        return True
    return bool(written.strip()) and (len(written.split(None, 1)) > 1 or written[-1].isspace()
                                      or added[-1].text in ('&', 'space'))


_MERGED = re.compile(r'\[\[(.*?)\]\]|<\?(.*?)\?>', re.S)


def _evaluated(tokens, at):
    """The expressions that stand in the string given to the "value" or
    the "merge" at `at`, where it is one that can be read."""
    if tokens[at].text not in ('value', 'merge'):
        return []
    at += 1
    written = _string_first(tokens[at + (tokens[at].text == 'of'):at + 20])
    if written is None:
        return []
    if tokens[at - 1].text == 'value':
        return [written]
    return [a or b for a, b in _MERGED.findall(written)]


def _languages(tokens):
    """The languages that "do <script> as <language>" names, in lower
    case: what follows each "as" that is not inside brackets, or "?" for
    one that is worked out while the script runs."""
    depth, found = 0, []
    for i, t in enumerate(tokens):
        if t.kind == 'op' and t.text == '(':
            depth += 1
        elif t.kind == 'op' and t.text == ')':
            depth -= 1
        elif depth == 0 and t.kind == 'word' and t.text == 'as':
            language = tokens[i + 1] if i + 1 < len(tokens) else None
            added = i + 2 < len(tokens) and tokens[i + 2].kind == 'op'
            found.append(language.text.strip().lower()
                         if language is not None and language.kind == 'string' and not added else '?')
    return found


def _only_true_or_false(tokens):
    """Whether what "do" is given is "not" something, with nothing added
    to it. (So are many comments: "...; do not do this".)"""
    return bool(tokens) and tokens[0].kind == 'word' and tokens[0].text == 'not' \
        and not any(t.kind == 'op' and t.text not in '()' for t in tokens)


def _program_after(tokens, *names):
    """Whether "program" follows one of these words, as in "send
    <message> to program <name>": an Apple event, for another program."""
    return any(t.kind == 'word' and t.text in names and i + 1 < len(tokens) and tokens[i + 1].kind == 'word'
               and tokens[i + 1].text in ('program', 'application', 'process')
               for i, t in enumerate(tokens))


def load_suite(path=None):
    """suite-handlers.json as handler name (lower case) -> (member,
    "blocked" | "internet")"""
    if path is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'suite-handlers.json')
    with open(path, encoding='utf-8') as f:
        members = json.load(f)['members']
    index = {}
    for member, entry in members.items():
        for name in entry['handlers']:
            index[name.lower()] = (member, entry['does'])
    return index


def summarize(findings):
    """(uses, refused, notes): the badges, sorted; the rules that refuse
    the stack; the reviewer's rules. Each as a sorted list of names."""
    uses, refused, notes = set(), set(), set()
    for f in findings:
        if f.level.startswith('uses:'):
            uses.add(f.level[5:])
        elif f.level == 'refuse':
            refused.add(f.rule)
        else:
            notes.add(f.rule)
    return sorted(uses), sorted(refused), sorted(notes)
