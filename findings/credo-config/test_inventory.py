import unittest
from inventory import parse
class InventoryTests(unittest.TestCase):
 def test_statuses_doctests_and_literal_carriage_return(self):
  text='A [test/a.exs]\n  * test cr\r name (0.1ms) [L#1]\n  * doctest A.f/0 (1) (0.1ms) [L#2]\n  * test hidden (excluded) [L#3]\n  * test later (skipped) [L#4]\n1 doctest, 3 tests, 0 failures, 1 excluded, 1 skipped\n'
  rows=parse(text)
  self.assertEqual(len(rows),4)
  self.assertTrue(any(x['test']=='cr\r name' for x in rows))
  self.assertEqual({x['status'] for x in rows},{'PASSED','EXCLUDED','SKIPPED'})
 def test_failure_and_duplicate_names_across_modules(self):
  text='A [test/a.exs]\n  * test same (1ms) [L#1]\n  1) test same (A)\nB [test/b.exs]\n  * test same (1ms) [L#1]\n2 tests, 1 failure\n'
  self.assertEqual([r['status'] for r in parse(text)],['FAILED','PASSED'])
 def test_missing_completion_rejected(self):
  with self.assertRaises(ValueError):parse('A [test/a.exs]\n  * test a (1ms) [L#1]\n2 tests, 0 failures\n')
 def test_duplicate_completion_rejected(self):
  with self.assertRaises(ValueError):parse('A [test/a.exs]\n  * test a (1ms) [L#1]\n  * test a (1ms) [L#1]\n2 tests, 0 failures\n')
if __name__=='__main__':unittest.main()
