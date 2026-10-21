import unittest
from grade_patch import assess


class GradingTests(unittest.TestCase):
    def test_only_exact_nonexecuted_status_is_allowed(self):
        expected = {'REQUIRED_PASS': [{'module': 'A', 'test': 'run'}]}
        nonexecuted = [{'module': 'A', 'test': 'omit', 'status': 'EXCLUDED'}]
        rows = [{'module': 'A', 'test': 'run', 'status': 'PASSED'},
                {'module': 'A', 'test': 'omit', 'status': 'EXCLUDED'}]
        self.assertTrue(assess(rows, expected, 0, nonexecuted)['resolved'])
        for status in ['SKIPPED', 'PASSED', 'FAILED']:
            rows[1]['status'] = status
            self.assertFalse(assess(rows, expected, 0, nonexecuted)['resolved'])
        rows[1]['status'] = 'EXCLUDED'
        rows[0]['status'] = 'SKIPPED'
        self.assertFalse(assess(rows, expected, 0, nonexecuted)['resolved'])
        self.assertFalse(assess(rows[:1], expected, 0, nonexecuted)['resolved'])

    def test_nonexecuted_cannot_override_required_pass(self):
        expected = {'REQUIRED_PASS': [{'module': 'A', 'test': 'run'}]}
        with self.assertRaises(ValueError):
            assess([], expected, 0, [{'module': 'A', 'test': 'run', 'status': 'SKIPPED'}])

    def test_kind_distinguishes_test_and_doctest(self):
        expected = {'REQUIRED_PASS': [
            {'module': 'A', 'kind': kind, 'test': 'same'} for kind in ['test', 'doctest']]}
        rows = [{**r, 'status': 'PASSED'} for r in expected['REQUIRED_PASS']]
        self.assertTrue(assess(rows, expected, 0, identity_fields=['module', 'kind', 'test'])['resolved'])

    expected = {'FAIL_TO_PASS': [{'module': 'A', 'test': 'same'}],
                'PASS_TO_PASS': [{'module': 'B', 'test': 'same'}]}

    def test_required_inventory_does_not_accept_compile_failure(self):
        expected = {'REQUIRED_PASS': [{'module': 'A', 'test': 'new API'}]}
        self.assertFalse(assess([], expected, 1)['resolved'])
        self.assertFalse(assess([], expected, 0)['resolved'])
        rows = [{'module': 'A', 'test': 'new API', 'status': 'PASSED'}]
        self.assertTrue(assess(rows, expected, 0)['resolved'])
        self.assertFalse(assess(rows, expected, 1)['resolved'])

    def test_both_qualified_tests_required(self):
        rows = [{'module': 'A', 'test': 'same', 'status': 'PASSED'},
                {'module': 'B', 'test': 'same', 'status': 'PASSED'}]
        self.assertTrue(assess(rows, self.expected, 0)['resolved'])
        self.assertFalse(assess(rows[:1], self.expected, 0)['resolved'])
        self.assertFalse(assess(rows, self.expected, 1)['resolved'])
        rows[1]['status'] = 'FAILED'
        self.assertFalse(assess(rows, self.expected, 0)['resolved'])

    def test_duplicate_identity_rejected(self):
        row = {'module': 'A', 'test': 'same', 'status': 'PASSED'}
        with self.assertRaises(ValueError):
            assess([row, row], self.expected, 0)

    def test_unexpected_test_is_not_silently_accepted(self):
        rows = [{'module': r['module'], 'test': r['test'], 'status': 'PASSED'}
                for group in self.expected.values() for r in group]
        rows.append({'module': 'C', 'test': 'extra', 'status': 'PASSED'})
        self.assertFalse(assess(rows, self.expected, 0)['resolved'])


if __name__ == '__main__':
    unittest.main()
