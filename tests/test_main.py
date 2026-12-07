# pass-audit - test suite
# Copyright (C) 2018-2022 Alexandre PUJOL <alexandre@pujol.io>.
#

import os
import shutil
import subprocess  # nosec
from unittest import mock

import requests
from pass_import.errors import PMError
from pass_import.managers.passwordstore import PasswordStore

import tests


class TestMain(tests.Test):
    """Test common pass-audit main."""

    @classmethod
    def setUpClass(cls):
        cls.prefix = tests.prefix
        cls.store = PasswordStore(tests.prefix)
        os.environ['PASSWORD_STORE_DIR'] = tests.prefix
        os.environ['_PASSWORD_STORE_EXTENSION'] = 'audit'  # nosec

    def test_main_help(self):
        """Testing: pass audit --help."""
        cmd = ['--help']
        print(self.store.prefix)
        self.main(cmd, 0)

    def test_main_version(self):
        """Testing: pass audit --version."""
        cmd = ['--version']
        self.main(cmd, 0)

    def test_main_not_an_option(self):
        """Testing: pass audit --not-an-option."""
        cmd = ['--not-an-option', '-q']
        self.main(cmd, 2)

    def test_main_store_do_not_exist(self):
        """Testing: store not initialized."""
        cmd = ['Password/', '-v']
        os.rename(os.path.join(self.store.prefix, '.gpg-id'),
                  os.path.join(self.store.prefix, 'backup.gpg-id'))
        self.main(cmd, 1, 'no password store to audit.')
        os.rename(os.path.join(self.store.prefix, 'backup.gpg-id'),
                  os.path.join(self.store.prefix, '.gpg-id'))

    def test_main_invalid_keys(self):
        """Testing: invalid user ID."""
        os.rename(os.path.join(self.store.prefix, '.gpg-id'),
                  os.path.join(self.store.prefix, 'backup.gpg-id'))
        self.gpgids = ['']
        self._init_pass()
        self.main(
            [''], 1,
            'invalid user ID, password access aborted.')

        os.rename(os.path.join(self.store.prefix, 'backup.gpg-id'),
                  os.path.join(self.store.prefix, '.gpg-id'))

    def test_main_not_inside_pass(self):
        """Testing: python3 -m audit."""
        os.environ.pop('_PASSWORD_STORE_EXTENSION')
        self.main([''], 1, 'not running inside password-store.')
        os.environ['_PASSWORD_STORE_EXTENSION'] = 'audit'  # nosec

    def test_main_not_a_file(self):
        """Testing: pass audit not_a_file."""
        cmd = ['not_a_file']
        self.main(cmd, 1, 'not_a_file is not in the password store.')

    @mock.patch('requests.Session.get', tests.mock_request)
    def test_main_passwords_notpwned(self):
        """Testing: pass audit Password/notpwned."""
        cmd = ['Password/notpwned']
        self.main(cmd)

    @mock.patch('requests.Session.get', tests.mock_request)
    def test_main_passwords_pwned(self):
        """Testing: pass audit Password/pwned."""
        cmd = ['Password/pwned']
        self.main(cmd)

    @mock.patch('requests.Session.get', tests.mock_request)
    def test_main_passwords_duplicate(self):
        """Testing: pass audit for duplicates."""
        shutil.copy(os.path.join(self.store.prefix, 'Password/good/1.gpg'),
                    os.path.join(self.store.prefix, 'Password/good/10.gpg'))
        cmd = ['Password/good']
        self.main(cmd)
        os.remove(os.path.join(self.store.prefix, 'Password/good/10.gpg'))

    @mock.patch('requests.Session.get', tests.mock_request)
    def test_main_passwords_good(self):
        """Testing: pass audit Password/good."""
        cmd = ['Password/good']
        self.main(cmd)

    @mock.patch('requests.Session.get', tests.mock_request)
    def test_main_passwords_all(self):
        """Testing: pass audit ."""
        cmd = ['']
        self.main(cmd)

    def test_main_install_extension(self):
        """Testing: python3 -m pass_audit --install-extension."""
        self._tmpdir()
        os.environ['PASSWORD_STORE_EXTENSIONS_DIR'] = self.prefix
        try:
            self.main(['--install-extension'], 0)
        finally:
            del os.environ['PASSWORD_STORE_EXTENSIONS_DIR']
        dest = os.path.join(self.prefix, 'audit.bash')
        self.assertTrue(os.access(dest, os.X_OK))

    def test_main_install_extension_signing(self):
        """Testing: --install-extension with a signing key."""
        self._tmpdir()
        env = {'PASSWORD_STORE_EXTENSIONS_DIR': self.prefix,
               'PASSWORD_STORE_SIGNING_KEY': self.gpgids[0]}
        with mock.patch.dict(os.environ, env), \
                tests.captured() as (out, _):
            self.main(['--install-extension'], 0)
        line = out.getvalue().strip().splitlines()[-1]
        cmd = line[line.index('gpg '):].split()
        dest = os.path.join(self.prefix, 'audit.bash')
        subprocess.run(cmd, check=True, capture_output=True)  # nosec
        subprocess.run(['gpg', '--verify', dest + '.sig', dest],  # nosec
                       check=True, capture_output=True)

    def test_main_store_error(self):
        """Testing: password store error."""
        with mock.patch('pass_audit.__main__.PasswordStore',
                        side_effect=PMError('store error')):
            self.main(['Password/'], 1, 'store error')

    @mock.patch('requests.Session.get', tests.mock_request)
    def test_main_password_too_long(self):
        """Testing: password too long for strength estimation."""
        self.store.insert({'path': 'Long/long', 'password': 'x' * 73})
        self.addCleanup(shutil.rmtree, os.path.join(self.prefix, 'Long'))
        with tests.captured() as (out, _):
            self.main(['Long/long'])
        self.assertIn('skipped: Long/long', out.getvalue())

    @mock.patch('requests.Session.get', tests.mock_request)
    def test_main_name(self):
        """Testing: pass audit -n 1."""
        with tests.captured() as (_, err):
            self.main(['Password/', '-n', '1'])
        self.assertIn('3 passwords tested', err.getvalue())

    @mock.patch('requests.Session.get', tests.mock_request)
    def test_main_passwords_symlink(self):
        """Testing: a symlinked entry is not a duplicate (#37)."""
        path = os.path.join(self.prefix, 'Password/good/10.gpg')
        os.symlink(os.path.join(self.prefix, 'Password/good/1.gpg'), path)
        self.addCleanup(os.remove, path)
        with tests.captured() as (out, _):
            self.main(['Password/good'])
        self.assertNotIn('Duplicated', out.getvalue())

    @mock.patch('requests.Session.get',
                side_effect=requests.ConnectionError('down'))
    def test_main_hibp_unreachable(self, _):
        """Testing: haveibeenpwned.com unreachable (#34)."""
        self.main(['Password/good'], 1, 'haveibeenpwned.com unreachable')
