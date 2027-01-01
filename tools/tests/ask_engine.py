"""Asks OXT-Beyond's engine what it makes of a script: which handlers it
finds there, and what of it runs.

The scripts are made by the tests. They say what runs with two handlers
of their own: "zmark 1" writes the 1 down, and so does zval(1), which is
a function. Nobody's stack is ever run like this (CLAUDE.md,
rule 2), and the engine has given up every permission before it starts.
"""
import base64
import collections
import os
import subprocess
import tempfile

import fixtures

# handlers: [(kind, name, private, first line)], empty when the script
# does not compile; ran: [what each mark was given], in the order of their
# running
Answer = collections.namedtuple('Answer', 'handlers ran')

_KINDS = {'M': 'command', 'F': 'function', 'G': 'getprop', 'S': 'setprop', 'B': 'before', 'A': 'after'}

_ASK = r'''script "askengine"
global gRan

on startup
   local tScripts, tHandlers, tError
   repeat with tNumber = 1 to $ASK_COUNT
      put textDecode(url ("binfile:" & $ASK_FOLDER & "/" & tNumber), "UTF-8") into tScripts[tNumber]
   end repeat
   set the securityPermissions to empty
   create stack "askedscript"
   insert the script of stack "askengine" into back
   repeat with tNumber = 1 to $ASK_COUNT
      put empty into gRan
      set the script of stack "askedscript" to empty
      set the script of stack "askedscript" to tScripts[tNumber]
      put the revAvailableHandlers of stack "askedscript" into tHandlers
      if tHandlers is not empty then
         try
            dispatch "zmain" to stack "askedscript"
         catch tError
         end try
      end if
      -- (a script may write there too: "put 1" does)
      write return & "ANSWER" && tNumber && ask64(tHandlers) && ask64(gRan) & return to stdout
   end repeat
   quit 0
end startup

private function ask64 pText
   put base64Encode(textEncode(pText, "UTF-8")) into pText
   replace return with empty in pText
   return "=" & pText
end ask64

on zmark pNumber
   put pNumber & space after gRan
   if length(gRan) > 20000 then
      throw "a script that does not end"
   end if
end zmark

function zval pNumber
   zmark pNumber
   return pNumber
end zval
'''


def ask(scripts, timeout=120):
    """[Answer] for each of the scripts, in their order."""
    with tempfile.TemporaryDirectory() as folder:
        for number, script in enumerate(scripts, 1):
            with open(os.path.join(folder, str(number)), 'w', encoding='utf-8', newline='') as f:
                f.write(script)
        main = os.path.join(folder, 'ask.livecodescript')
        with open(main, 'w', encoding='ascii') as f:
            f.write(_ASK)
        env = {'HOME': folder, 'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8', 'ASK_FOLDER': folder,
               'ASK_COUNT': str(len(scripts))}
        done = subprocess.run([os.path.abspath(fixtures.ENGINE), '-ui', main], env=env, capture_output=True,
                              timeout=timeout)
    answers = []
    for line in done.stdout.decode('utf-8', 'replace').split('\n'):
        if not line.startswith('ANSWER '):
            continue
        _, number, handlers, ran = line.split(' ')
        if int(number) != len(answers) + 1:
            raise RuntimeError('the engine\'s answer is not one: %r' % line[:200])
        found = []
        for h in base64.b64decode(handlers[1:]).decode('utf-8').split('\n'):
            f = h.split(' ')
            if h:
                found.append((_KINDS[f[0][-1]], f[1], f[0][0] == 'P', int(f[2])))
        answers.append(Answer(found, base64.b64decode(ran[1:]).decode('utf-8').split(' ')[:-1]))
    if len(answers) != len(scripts):
        raise RuntimeError('the engine stopped at script %d of %d: %s' % (len(answers) + 1, len(scripts),
                                                                          done.stderr[-400:]))
    return answers
