"""tools/lcscan.py: every rule against a line that must set it off and
lines that must not."""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import lcread  # noqa: E402
import lcscan  # noqa: E402

SUITE = lcscan.load_suite()


def rules(script, defined=None):
    return sorted({f.rule for f in lcscan.scan_script(script, 'test', SUITE, defined)})


# rule -> scripts that must set it off (and nothing that refuses, unless
# the rule itself refuses)
HITS = {
    'process': ['put shell("ls") into x', 'open process "cmd" for read', 'launch "calc.exe"',
                'launch document "a.pdf"', 'kill process "x"', 'open elevated process "x"',
                'if x then put SHELL ( "dir" ) into y', 'read from process "x" until eof',
                'set the shellPath to "/bin/zsh"', 'do "get shell(x)"',
                # with nothing between two statements
                'put 1 into x launch "calc.exe"', 'put 1 into x kill process "x"', 'get 0xfflaunch document tFile',
                # the same by another name, or asked for in another way
                'get the shell of "ls"', 'set shellPath to "/bin/zsh"', 'kill "TERM" process 12',
                'open driver "COM1:" for read', 'read from driver "COM1:" until empty',
                'set the printCommand to "sh"', 'send "quit" to program "Finder"',
                'request "name" from program "Finder"', 'request "name" of application "Finder"',
                # script that stands in a string
                'debugDo "get shell(x)"', 'send script "launch tApp" to me', 'dispatch "launch tApp" to me',
                'put value("shell(x)") into y', 'put the value of "shell(x)" into y',
                'put merge("[[shell(x)]]") into y', 'put merge("<? get shell(x) ?>") into y'],
    'other-language': ['do tScript as "AppleScript"', 'do x as tLanguage', 'do "x" as "vbscript"',
                       'put 1 into x do x as "vbscript"', 'do ("a") as tLanguage'],
    'registry': ['get queryRegistry("HKEY_CURRENT_USER\\x")', 'get setRegistry(k, v)',
                 'get the queryRegistry of "HKEY_CURRENT_USER\\x"', 'get deleteRegistry(k)', 'get listRegistry(k)'],
    'externals': ['set the externals of this stack to "x.dll"', 'load extension from file tFile',
                  'load extension with data tData', 'set externalPackages of this stack to "x"',
                  'put 1 into x load extension from file tFile'],
    'remote-code': ['go stack url "http://example.org/a.livecode"', 'go url tAddress',
                    'do url "https://example.org/x.txt"', 'set the script of me to url tWhere',
                    'start using stack url "http://example.org/lib"',
                    'send "x" && url tU to me', 'open stack url "http://example.org/a.livecode"', 'open url tU',
                    'put 1 into x go url tU', 'put 1 into x set script of me to url tU', 'modeless stack url tU',
                    'palette url tU', 'library stack url tU', 'start library stack url tU', 'include url tU',
                    'require url tU', 'debugDo url tU', 'insert script of stack url tU into back'],
    'suite-not-on-web': ['enInitialize', 'get btAddMagnet(tSession, tLink)', 'oxSetSocksPort 9050'],
    'url': ['put url "https://example.org" into x', 'put url tAddress into x', 'post tData to url tU',
            'load url "http://example.org/a.png"', 'delete url "ftp://example.org/a"',
            'set the fileName of image 1 to "https://example.org/a.png"',
            'get url ("http://" & tHost)', 'get url format("http://%s", tHost)', 'get the urlStatus of tU'],
    'socket': ['open socket to "example.org:80"', 'accept connections on port 8080 with message "x"',
               'open secure socket to tHost', 'read from socket tSock until return',
               'write tData to socket tSock', 'get hostNameToAddress("example.org")',
               'close socket tSock', 'get the openSockets', 'put 1 into x open socket to tHost',
               'accept secure connections on port 443 with message "x"', 'open datagram socket to tHost',
               'accept datagram connections on port 1 with message "x"', 'get the hostNameToAddress of tHost',
               'get the hostAddress', 'get peerAddress(tSock)', 'get the dnsServers'],
    'launch-url': ['launch url "https://example.org"', 'revGoURL "https://example.org"',
                   'oxtGoURL "https://example.org"', 'put 1 into x launch url tU'],
    'net-library': ['libURLSetCustomHTTPHeaders tH', 'get tsNetGet(tUrl, tH, tR, tB, tC)',
                    'revMail "a@example.org"', 'oxtMail "a@example.org"', 'oxtXMLRPC_Execute x'],
    'net-setting': ['set the httpHeaders to tH', 'set the httpProxy to "p:80"', 'set httpHeaders to tH',
                    'set the sslCertificates to tFile'],
    'database': ['put revOpenDatabase("mysql", tHost, tDb, tUser, tPass) into c',
                 'put revOpenDatabase(tKind, tPath) into c',
                 'put oxtOpenDatabase("mysql", tHost, tDb, tUser, tPass) into c'],
    'suite-network': ['dcCreatePeer tConfig', 'nxrConnect tRelay'],
    'file': ['open file tPath for read', 'put url ("file:" & tPath) into x',
             'put x into url "binfile:out.bin"', 'delete file tPath', 'create folder tPath',
             'rename file a to b', 'get the files', 'get files(tFolder)', 'get the detailed files',
             'put specialFolderPath("documents") into x', 'set the defaultFolder to tPath',
             'save this stack', 'export snapshot from rect r to file tPath as PNG',
             'write x to file tPath', 'close file tPath', 'delete folder tPath',
             'create alias tA to file tF', 'get tempName()', 'get the folders',
             'put 1 into x delete file tPath', 'put 1 into x save this stack', 'clear file tPath', 'new folder tPath',
             'create directory tPath', 'delete directory tPath', 'open folder tPath', 'new alias tA to file tF',
             'get the directories', 'get the directory', 'set directory to tPath', 'set defaultFolder to tPath',
             'get the specialFolderPath of "home"', 'get url format("file:%s", tPath)', 'import paint from file tPath',
             'record sound file "x.aiff"', 'record file tPath', 'open printing to pdf "a.pdf"',
             'set the printerOutput to "file:/x"', 'get mciSendString("play x")', 'get getResource(a, b, c)'],
    'file-dialog': ['answer file "Choose a picture"', 'ask file "Save as"', 'answer folder "Where?"',
                    'answer files "Choose"', 'ask folder "Where?"', 'put 1 into x answer file "Which?"'],
    'file-library': ['revZipOpenArchive tPath, "read"', 'revCopyFile a, b',
                     'put revOpenDatabase("sqlite", tPath) into c', 'revDeleteFolder tPath',
                     'oxtZipOpenArchive tPath, "read"', 'oxtCopyFile a, b', 'oxtDeleteFolder tPath',
                     'put oxtOpenDatabase("sqlite", tPath) into c'],
    'javascript': ['do "alert(1)" as "JavaScript"', 'do tJs as "javascript"',
                   'do ("a(" & x & ")") as "JavaScript"', 'put 1 into x do tJs as "JavaScript"'],
    'do': ['do tScript', 'do "put" && x', 'do (the cScript of me)', 'debugDo tScript', 'put 1 into x do tScript',
           'do "x" in widget 1'],
    'send': ['send tMessage to me', 'dispatch tName to button 1', 'call tHandler of stack "x"',
             'dispatch function tName to me', 'send "mouse" & tWhich to me', 'send script tScript to me',
             'send script "put 1 into" && tName to me', 'put 1 into x send tMessage to me'],
    'value': ['put value(tExpression) into x', 'put merge(tTemplate) into x', 'put the value of tExpression into x',
              'get the merge of tTemplate', 'put value("x" & y) into z'],
    'set-script': ['set the script of button 1 to tScript', 'set script of me to tScript',
                   'put 1 into x set the script of me to tScript'],
    'stackfiles': ['set the stackFiles of this stack to tList', 'set stackFiles of this stack to tList'],
    'desktop-only': ['revBrowserOpen tWindow, tUrl', 'oxtBrowserOpen tWindow, tUrl'],
}

# lines that look like the above to a careless reader, and set nothing off
QUIET = [
    'put "shell(x)" into tText',
    '-- put shell("ls") into x',
    '# open process "x"',
    '// launch "calc"',
    '/* put shell("x")\n   open socket to "a" */ put 1 into x',
    'put 1 into x -- then delete file tPath',
    'put "open file" into field 1',
    'put the short name of me into x',
    'send "mouseUp" to button 1',
    'send "update" && tRow to me in 500 milliseconds',
    'dispatch "refresh" to card 1 with tA, tB',
    'dispatch command "refresh" to me',
    'call "setup" of stack "Lib"',
    'do "put 1 into x"',
    'put urlEncode(tText) into x',
    'put the number of lines of tFiles into x',
    'answer "Delete the file?" with "No" or "Yes"',
    'ask "What is your name?"',
    'put shellfish into x',
    'put tOpen into x',
    'delete line 1 of tList',
    'create button "New"',
    'open printing',
    'close printing',
    'go card 2',
    'go stack "Help"',
    'start using stack "Lib"',
    'insert the script of button "Lib" into back',
    'launchRocket',
    'put myShell(3) into x',
    'set the fileName of image 1 to "picture.png"',
    'put "http://example.org" into field "Link"',
    'if the platform is "HTML5" then put 1 into x else put 2 into x',
    'import snapshot from rect the rect of me',
    'read from stdin until eof',
    'write x to stdout',
    'put the value of scrollbar 1 into x',
    'get sxRandomBytes(32)',
    'b2kStep',
    # words that are commands elsewhere
    'put launch into x',
    'put save, load into x',
    'put x & post & y into z',
    'get open & close',
    'put tSet[save] into x',
    'put not open into x',
    'repeat for each item post in tList',
    'put the number of chars of load into x',
    'return save',
    'accept the offer',
    'do not hold it',
    # what is asked for, and not changed or opened
    'put the printerOutput into x',
    'put the printCommand into x',
    'put the script of me into x',
    'start using font file "x.ttf"',
    'set the fileName of player 1 to "sounds/a.mp3"',
    'request appleEvent data',
    # the message is named, and only what it is given is worked out
    'send ("showRow" && tRow) to me',
    'send "showRow" && tRow & comma & tColumn to me',
    'send "showRow" & space & tRow to me',
]


class Tokens(unittest.TestCase):
    def lines(self, script):
        return [(n, [t.text for t in tokens]) for n, tokens in lcscan.statements(script)]

    def test_comments_and_strings(self):
        self.assertEqual(self.lines('put "a -- b" into x -- c\n# d\nput 1 // e'),
                         [(1, ['put', 'a -- b', 'into', 'x']), (3, ['put', '1'])])

    def test_block_comment_over_lines(self):
        # (the second is what the engine reads where it skips the line on
        # which the comment begins: test_lcread.py)
        self.assertEqual(self.lines('put 1 /* a\nb */ into x'),
                         [(1, ['put', '1', 'into', 'x']), (2, ['b', '*', '/', 'into', 'x'])])

    def test_continuation_joins_lines(self):
        self.assertEqual(self.lines('put shell \\\n  ("x") into y'),
                         [(1, ['put', 'shell', '(', 'x', ')', 'into', 'y'])])
        self.assertEqual(self.lines('put 1 \\ -- why\n into x'), [(1, ['put', '1', 'into', 'x'])])

    def test_semicolon_separates(self):
        self.assertEqual(self.lines('put 1 into x; put 2 into y'),
                         [(1, ['put', '1', 'into', 'x']), (1, ['put', '2', 'into', 'y'])])

    def test_case_is_folded_but_strings_are_kept(self):
        self.assertEqual(self.lines('PUT Shell("LS")'), [(1, ['put', 'shell', '(', 'LS', ')'])])

    def test_unclosed_string_ends_with_its_line(self):
        self.assertEqual(self.lines('put "abc\nput shell(x)')[1], (2, ['put', 'shell', '(', 'x', ')']))

    def test_handlers_are_looked_for_in_the_text(self):
        script = 'on mouseUp\nend mouseUp\n/* on hid\nend hid */\nprivate function Foo\nend Foo'
        there = [('command', 'mouseUp', False, 1), ('function', 'Foo', True, 5)]
        self.assertEqual(lcscan.compare_handlers(script, there), (there, []))
        # (the engine gives the functions first)
        self.assertEqual(lcscan.compare_handlers(script, there[::-1]), (there, []))
        # not there, in a comment, of another kind, not private, on another line
        for handler in (('command', 'other', False, 1), ('command', 'hid', False, 3), ('command', 'Foo', True, 5),
                        ('function', 'Foo', False, 5), ('function', 'Foo', True, 6)):
            with self.subTest(handler=handler):
                self.assertEqual(lcscan.compare_handlers(script, [handler]), ([], [handler]))

    def test_a_handler_in_what_looks_like_something_else(self):
        for script, line in (('word /*\non hid\nend hid\n-- */', 2), ('word \\\non hid\nend hid', 2),
                             ('-- a\nword -- b; on hid\nend hid', 2)):
            with self.subTest(script=script):
                hid = [('command', 'hid', False, line)]
                self.assertEqual(lcscan.compare_handlers(script, hid), ([], hid))
        # one that is there as well is told apart by its line
        script = 'word /*\non twice\nend twice\n-- */\non twice\nend twice'
        self.assertEqual(lcscan.compare_handlers(script, [('command', 'twice', False, 2)])[1],
                         [('command', 'twice', False, 2)])
        self.assertEqual(lcscan.compare_handlers(script, [('command', 'twice', False, 5)])[1], [])
        # and is no way out where the engine may have counted lines twice
        script = 'get 1 \\\n + 2 \\\n + 3 \\\n + 4\nword /*\non twice\nend twice\n*/\non twice\nend twice'
        self.assertEqual(lcscan.compare_handlers(script, [('command', 'twice', False, 9)]),
                         ([], [('command', 'twice', False, 6)]))

    def test_the_engine_has_other_numbers_for_some_lines(self):
        # it does not count one that ends in a string, and this joined one
        # it counts twice
        for line, number in (('get format("x\\\ny")', 4), ('get the number of lines of the \\\n keys of x', 6)):
            script = 'on a\n%s\nend a\non b\nend b' % line
            with self.subTest(line=line):
                self.assertEqual(
                    lcscan.compare_handlers(script, [('command', 'a', False, 1), ('command', 'b', False, number)]),
                    ([('command', 'a', False, 1), ('command', 'b', False, 5)], []))
                # (and no other number will do)
                self.assertEqual(lcscan.compare_handlers(script, [('command', 'b', False, 10 - number)])[0], [])
        # after 65535 it begins again
        self.assertEqual(lcscan.compare_handlers('\n' * 65537 + 'on b\nend b', [('command', 'b', False, 2)]),
                         ([('command', 'b', False, 65538)], []))

    def test_defined_handlers(self):
        script = 'on mouseUp\nend mouseUp\nprivate command enConnect pX\nend enConnect\nfunction Foo\nend Foo'
        self.assertEqual(lcscan.defined_handlers(script), {'mouseup', 'enconnect', 'foo'})


class Rules(unittest.TestCase):
    def test_every_rule_has_a_line_that_sets_it_off(self):
        self.assertEqual(sorted(HITS), sorted(lcscan.RULES),
                         'a rule without a test would pass whatever it did')

    def test_hits(self):
        for rule, scripts in HITS.items():
            for script in scripts:
                with self.subTest(rule=rule, script=script):
                    found = rules(script)
                    self.assertIn(rule, found)
                    if lcscan.RULES[rule][0] != 'refuse':
                        self.assertEqual([r for r in found if lcscan.RULES[r][0] == 'refuse'], [])

    def test_hits_inside_a_handler_and_a_condition(self):
        for rule, scripts in HITS.items():
            script = scripts[0]
            wrapped = 'on mouseUp\n   if tReady then %s\nend mouseUp' % script
            with self.subTest(rule=rule):
                self.assertIn(rule, rules(wrapped))

    def test_quiet_lines_set_nothing_off(self):
        for script in QUIET:
            with self.subTest(script=script):
                self.assertEqual(rules(script), [])

    def test_a_refusing_rule_does_not_hide_behind_else(self):
        self.assertIn('process', rules('if x then put 1 into y else open process "sh"'))

    def test_file_and_internet_urls_are_told_apart(self):
        self.assertEqual(rules('put url ("file:" & p) into x'), ['file'])
        self.assertEqual(rules('put url "https://example.org" into x'), ['url'])
        self.assertEqual(rules('put url tUnknown into x'), ['url'])
        self.assertEqual(rules('put url "file:a.txt" into url "https://example.org/up"'), ['file', 'url'])

    def test_javascript_is_only_the_literal_language(self):
        self.assertEqual(rules('do x as "JavaScript"'), ['javascript'])
        self.assertEqual(rules('do x as ("Java" & "Script")'), ['other-language'])

    def test_literal_script_is_read(self):
        self.assertEqual(rules('do "delete file tPath"'), ['file'])
        self.assertEqual(rules('send "launch tApp" to me'), ['process'])
        self.assertEqual(rules('dispatch "open process x" to me'), ['process'])

    def test_a_stack_may_define_a_name_the_suite_also_has(self):
        self.assertEqual(rules('enInitialize'), ['suite-not-on-web'])
        self.assertEqual(rules('enInitialize', defined={'eninitialize'}), [])

    def test_script_in_a_string_is_read_only_where_it_is_run(self):
        # the value of a string is an expression, and so is what stands
        # between the brackets of a merge: there are no commands in them
        self.assertEqual(rules('get value("open file x")'), ['value'])
        self.assertEqual(rules('get merge("shell(x) is not in brackets")'), ['value'])
        self.assertEqual(rules('get merge("[[shell(x)]] and [[the files]]")'), ['file', 'process', 'value'])
        # a string that is not the whole of it is read all the same
        self.assertEqual(rules('do "delete file" && tPath'), ['do', 'file'])
        # (also a string in the script of a string)
        self.assertEqual(rules('do "do tWhat"'), ['do'])

    def test_a_line_that_keeps_the_check_busy_is_given_up(self):
        for name, script in (('commands', 'open x ' * 20000), ('addresses', 'get ' + 'url (' * 20000),
                             ('strings', 'do ' + '"open x" & do ' * 20000)):
            with self.subTest(name=name):
                began = time.time()
                self.assertRaises(lcread.Unreadable, rules, script)
                self.assertLess(time.time() - began, 20)
        # (and long lines that somebody wrote are not)
        self.assertEqual(rules('put ' + ', '.join('"%d"' % i for i in range(5000)) + ' into x'), [])
        self.assertEqual(rules('\n'.join('put 1 into x%d' % i for i in range(20000))), [])

    def test_line_numbers(self):
        found = lcscan.scan_script('on mouseUp\n   put 1 into x\n   put shell("x") \\\n     into y\nend mouseUp',
                                   'here', SUITE)
        self.assertEqual([(f.rule, f.line, f.where) for f in found], [('process', 3, 'here')])

    def test_summarize(self):
        found = lcscan.scan_script('put url tU into x\ndo tS\nput shell(x)\nsave this stack', '', SUITE)
        self.assertEqual(lcscan.summarize(found), (['files', 'internet'], ['process'], ['do']))

    def test_suite_table_has_every_member(self):
        members = {m for m, _ in SUITE.values()}
        self.assertEqual(members, {'enetxt', 'torrentxt', 'onionxt', 'datachannelxt', 'nostrxt-relay'})
        self.assertEqual({d for _, d in SUITE.values()}, {'blocked', 'internet'})


if __name__ == '__main__':
    unittest.main()
