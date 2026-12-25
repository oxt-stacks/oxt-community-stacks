#!/usr/bin/env python3
"""The licence file that goes with every download.

A stack and a library are shared under the licence in their listing.json,
and each licence a listing may name asks the same of whoever passes the
work on: that the author's copyright line and the licence's text go with
every copy. So each download the gallery makes holds one file more than
the author sent, LICENSE.txt: whose the work is, what the licence allows,
and the whole text of it.

The texts are in site/licences/, one copy of each. The site serves them
(a stack's page links the one it has) and the downloads are made with
them. They are the licences' own words and are never changed; the short
ones have "<year> <copyright holders>" where the author's name goes.
"""
import os
import textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.join(os.path.dirname(HERE), 'site', 'licences')

# The files of site/licences/ with the text of each licence that a listing
# may name (tools/listing.py). The LGPL adds permissions to the GPL and
# asks that both texts go with a copy.
TEXTS = {
    'GPL-3.0-only': ('GPL-3.0.txt',),
    'GPL-3.0-or-later': ('GPL-3.0.txt',),
    'LGPL-3.0-only': ('LGPL-3.0.txt', 'GPL-3.0.txt'),
    'LGPL-3.0-or-later': ('LGPL-3.0.txt', 'GPL-3.0.txt'),
    'Apache-2.0': ('Apache-2.0.txt',),
    'MIT': ('MIT.txt',),
    'BSD-2-Clause': ('BSD-2-Clause.txt',),
    'BSD-3-Clause': ('BSD-3-Clause.txt',),
}
HOLDERS = '<year> <copyright holders>'

NAME = 'LICENSE.txt'
# More than any licence file needs. The scanner keeps this much of a
# stack's room free (tools/scan.py), so that a stack at the limit still
# has a download the IDE's gallery takes.
MOST_BYTES = 64 * 1024

RULE = '-' * 72


def _wrap(text):
    return '\n'.join(textwrap.wrap(text, 76))


def _read(name):
    with open(os.path.join(FOLDER, name), encoding='utf-8') as f:
        return f.read()


def link(licence):
    """Where the site has the licence's text, from the top of the site."""
    return 'licences/' + TEXTS[licence][0]


def _notice(licence, author, kind):
    """The copyright line and what the licence says must stand beside it,
    for a licence whose text has no place for the author's name."""
    if licence == 'Apache-2.0':
        return '\n\n'.join([
            'Copyright %s' % author,
            _wrap('Licensed under the Apache License, Version 2.0 (the "License"); you may not use this '
                  '%s except in compliance with the License. The License is below.' % kind),
            _wrap('Unless required by applicable law or agreed to in writing, software distributed under '
                  'the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF '
                  'ANY KIND, either express or implied. See the License for the specific language '
                  'governing permissions and limitations under the License.')])
    name = 'GNU Lesser General Public License' if licence.startswith('LGPL') else 'GNU General Public License'
    version = ('either version 3 of the License, or (at your option) any later version'
               if licence.endswith('-or-later') else 'version 3')
    source = {'stack': 'The scripts of the stack are its source code, and they are in it: open it in '
                       'OXT-Beyond to read and change them.',
              'library': 'The script of the library is its source code, and it is the file beside this '
                         'one.'}[kind]
    return '\n\n'.join([
        'Copyright (C) %s' % author,
        _wrap('This %s is free software: you can redistribute it and/or modify it under the terms of the '
              '%s as published by the Free Software Foundation, %s.' % (kind, name, version)),
        _wrap('It is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without '
              'even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the '
              '%s, below, for more details.' % name),
        _wrap(source)])


def text_for(listing, version, kind='stack'):
    """The words of the licence file of one version of a stack or a
    library. `listing` is its listing as tools/listing.py passed it."""
    licence, author = listing['licence'], listing['author']
    texts = [_read(name) for name in TEXTS[licence]]
    head = '%s %s' % (listing['title'], version)
    if HOLDERS in texts[0]:
        # (a short licence: its own copyright line takes the name)
        return head + '\n\n' + texts[0].replace(HOLDERS, author)
    parts = [head + '\n' + _notice(licence, author, kind) + '\n'] + texts
    return ('\n' + RULE + '\n\n').join(parts)


def licence_file(listing, version, kind, paths):
    """(name, bytes) of that file for a download that holds `paths`. A
    file of the author's is never covered up: beside one that is called
    LICENSE.txt already, this one gets a number. (Names that differ only
    by case are one file on most disks.)"""
    taken = {path.lower() for path in paths}
    name, number = NAME, 1
    while name.lower() in taken:
        number += 1
        name = '%s-%d%s' % (os.path.splitext(NAME)[0], number, os.path.splitext(NAME)[1])
    return name, text_for(listing, version, kind).encode('utf-8')
