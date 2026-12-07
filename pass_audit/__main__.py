# pass audit - Password Store Extension (https://www.passwordstore.org/)
# Copyright (C) 2018-2022 Alexandre PUJOL <alexandre@pujol.io>.
# SPDX-License-Identifier: GPL-3.0-or-later

import os
import sys
from argparse import ArgumentParser, RawDescriptionHelpFormatter
from fnmatch import fnmatch
from importlib.resources import files
from pathlib import Path

import pass_import.audit
from pass_import.__main__ import zxcvbn_parse
from pass_import.audit import Audit
from pass_import.errors import PMError
from pass_import.managers.passwordstore import PasswordStore
from pass_import.tools import Config
from requests import RequestException

from pass_audit import __version__


class ArgParser(ArgumentParser):
    """Manages argument parsing and adds some defaults."""

    def __init__(self):
        description = """
 A pass extension for auditing your password repository. It supports safe
 breached password detection from haveibeenpwned.com using K-anonymity method,
 duplicated passwords, and password strength estimation using zxcvbn."""
        epilog = "More information may be found in the pass-audit(1) man page."

        super().__init__(prog='pass audit',
                         description=description,
                         formatter_class=RawDescriptionHelpFormatter,
                         epilog=epilog)
        self.add_arguments()
        self.passwordstore = bool(
            os.environ.get('_PASSWORD_STORE_EXTENSION', '') == 'audit')

    def add_arguments(self):
        """Set arguments."""
        self.add_argument('paths', type=str, nargs='?', metavar='pass-names',
                          default='', help="""Path(s) to audit in the password
                          store, If empty audit the full store.""")

        self.add_argument('-V', '--version', action='version',
                          version='%(prog)s ' + __version__,
                          help='Show the program version and exit.')
        self.add_argument('-n', '--name', type=str, default="*",
                          help="""Check only passwords with this filename""")
        self.add_argument('--install-extension', action='store_true',
                          help="Install the 'pass audit' extension for the "
                               "current user and exit.")
        group = self.add_mutually_exclusive_group()
        group.add_argument('-v', '--verbose', action='count', default=0,
                           help='Set verbosity level, '
                                'can be used more than once.')
        group.add_argument('-q', '--quiet', action='store_true',
                           help='Be quiet.')


def install_extension(msg):
    """Install the pass extension script in the user extension directory."""
    store = os.environ.get('PASSWORD_STORE_DIR',
                           os.path.expanduser('~/.password-store'))
    extdir = Path(os.environ.get('PASSWORD_STORE_EXTENSIONS_DIR',
                                 os.path.join(store, '.extensions')))
    dest = extdir / 'audit.bash'
    extdir.mkdir(parents=True, exist_ok=True)
    dest.write_text(files('pass_audit').joinpath('audit.bash').read_text())
    dest.chmod(0o700)
    msg.success(f"Extension installed in {dest}")
    if os.environ.get('PASSWORD_STORE_ENABLE_EXTENSIONS') != 'true':
        msg.warning("pass only loads user extensions when enabled, add to "
                    "your shell profile:")
        msg.message("export PASSWORD_STORE_ENABLE_EXTENSIONS=true")
    keys = os.environ.get('PASSWORD_STORE_SIGNING_KEY', '').split()
    if keys:
        cmd = ' '.join(f'--default-key {key}' for key in keys)
        msg.warning("PASSWORD_STORE_SIGNING_KEY is set, pass will refuse to "
                    "run the extension until it is signed. Run:")
        msg.message(f"gpg {cmd} --yes --detach-sign {dest}")


def setup():
    """Read program arguments & sanity checks."""
    parser = ArgParser()
    arg = parser.parse_args(sys.argv)
    msg = Config()
    msg.verbosity(arg.verbose, arg.quiet)
    if arg.install_extension:
        install_extension(msg)
        sys.exit(0)

    if not parser.passwordstore:
        msg.die("not running inside password-store.")

    if arg.paths == '':
        msg.message("Auditing whole store - this may take some time")

    try:
        store = PasswordStore()
    except PMError as error:
        msg.die(error)
    if not store.exist():
        msg.die("no password store to audit.")
    if not store.isvalid():
        msg.die('invalid user ID, password access aborted.')

    paths = store.list(arg.paths)
    if paths != [arg.paths]:  # An exact entry ignores --name
        paths = [path for path in paths
                 if fnmatch(os.path.basename(path), arg.name)]
    if not paths:
        msg.die(f"{arg.paths} is not in the password store.")

    return msg, store, paths


def pass_read(msg, store, paths):
    """Read data from the password store."""
    msg.verbose("Reading the password store")
    data = []
    seen = set()
    for path in paths:
        real = os.path.realpath(os.path.join(store.prefix, f"{path}.gpg"))
        if real in seen:  # Symlinked entry (#37)
            continue
        seen.add(real)
        try:
            msg.verbose(f"Reading {path}")
            entry = store.show(path)
        except PMError as error:
            msg.warning(
                f"Impossible to read {path} from the password store: {error}")
            continue
        entry['path'] = path
        data.append(entry)
    return data


def main():
    """pass-audit main function."""
    msg, store, paths = setup()

    data = pass_read(msg, store, paths)
    audit = Audit(data)

    msg.verbose("Checking for breached passwords")
    try:
        audit.password()
    except RequestException as error:
        msg.die(f"haveibeenpwned.com unreachable: {error}")
    breached = audit.breached
    for entry, count in breached:
        msg.warning(f"Password breached: {entry['password']} from "
                    f"{entry['path']} has been breached {count} time(s).")

    msg.verbose("Checking for weak passwords")
    if not pass_import.audit.ZXCVBN:
        msg.warning("python3-zxcvbn-rs-py not present, skipping check")
    audit.zxcvbn()
    weak = audit.weak
    for entry, details in weak:
        msg.warning(f"Weak password detected: {entry['password']} from "
                    f"{entry['path']} might be weak. {zxcvbn_parse(details)}")
    for entry in audit.skipped:
        msg.warning("Password too long for strength estimation (>72 chars),"
                    f" skipped: {entry['path']}")

    msg.verbose("Checking for duplicated passwords")
    audit.duplicates()
    duplicated = audit.duplicated
    for entries in duplicated:
        paths = ', '.join(entry['path'] for entry in entries)
        msg.warning(f"Duplicated passwords detected in {paths}")

    if not breached and not weak and not duplicated:
        msg.success(f"None of the {len(data)} passwords tested are "
                    "breached, duplicated or weak.")
    else:
        msg.error(f"{len(data)} passwords tested and {len(breached)} breached,"
                  f" {len(weak)} weak passwords found,"
                  f" {len(duplicated)} duplicated passwords found.")
        msg.message("You should update them with 'pass update'.")


if __name__ == "__main__":
    sys.argv.pop(0)
    main()
