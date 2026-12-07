# pass-audit - test suite
# Copyright (C) 2018-2022 Alexandre PUJOL <alexandre@pujol.io>.
#

from unittest import mock

import pass_import.audit

import tests


class TestPassAudit(tests.Test):
    """Test the Audit class."""
    passwords_nb = 7

    @mock.patch('requests.Session.get', tests.mock_request)
    def test_password_notpwned(self):
        """Testing: pass audit for password not breached with K-anonymity."""
        data = tests.getdata('Password/notpwned')
        audit = pass_import.audit.Audit(data)
        audit.password()
        self.assertTrue(len(audit.breached) == 0)

    @mock.patch('requests.Session.get', tests.mock_request)
    def test_password_pwned(self):
        """Testing: pass audit for password breached with K-anonymity."""
        ref_counts = [52579, 3, 120, 1386, 3730471, 123422, 411]
        data = tests.getdata('Password/pwned')
        audit = pass_import.audit.Audit(data)
        audit.password()
        self.assertTrue(len(audit.breached) == self.passwords_nb)
        for entry, count in audit.breached:
            self.assertIn(entry, data)
            ref_index = int(entry['path'][-1:]) - 1
            self.assertTrue(ref_counts[ref_index] == count)

    @tests.skipIfNoModule('zxcvbn_rs_py')
    def test_zxcvbn_weak(self):
        """Testing: pass audit for weak password with zxcvbn."""
        data = tests.getdata('Password/pwned/1')
        audit = pass_import.audit.Audit(data)
        audit.zxcvbn()
        self.assertTrue(len(audit.weak) == 1)
        self.assertTrue(audit.weak[0][1]['score'] == 0)

    @tests.skipIfNoModule('zxcvbn_rs_py')
    def test_zxcvbn_strong(self):
        """Testing: pass audit for strong password with zxcvbn."""
        data = tests.getdata('Password/good')
        audit = pass_import.audit.Audit(data)
        audit.zxcvbn()
        self.assertTrue(len(audit.weak) == 0)

    def test_duplicates_yes(self):
        """Testing: pass audit for duplicated passwords."""
        data = tests.getdata('Password/notpwned/1')
        data.append(dict(data[0], path='Password/notpwned/copy'))
        audit = pass_import.audit.Audit(data)
        audit.duplicates()
        self.assertTrue(len(audit.duplicated) == 1)

    def test_duplicates_no(self):
        """Testing: pass audit for not duplicated passwords."""
        data = tests.getdata('Password/notpwned/')
        audit = pass_import.audit.Audit(data)
        audit.duplicates()
        self.assertTrue(len(audit.duplicated) == 0)

    @tests.skipIfNoModule('zxcvbn_rs_py')
    def test_empty(self):
        """Testing: pass audit for empty password."""
        data = [{'path': 'empty', 'password': ''}]
        audit = pass_import.audit.Audit(data)
        audit.zxcvbn()
        audit.password()
        audit.duplicates()
        self.assertTrue(len(audit.weak) == 0)
        self.assertTrue(len(audit.breached) == 0)
        self.assertTrue(len(audit.duplicated) == 0)
