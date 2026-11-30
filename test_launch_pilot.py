import json
from pathlib import Path
import shutil
import tempfile
import unittest
import launch_pilot
from openai_agent import TASKS

HERE = Path(__file__).resolve().parent


def make_root(temp):
    """A throwaway project root with synthetic plan data and copies of the bound source files."""
    root = Path(temp)
    for name in launch_pilot.BOUND_FILES:
        shutil.copy(HERE / name, root / name)
    plan_dir = root / launch_pilot.PLAN.parent
    plan_dir.mkdir(parents=True)
    plan = {'tasks': [{'instance_id': t, 'variant': 'v.json', 'variant_sha256': 'a' * 64,
                       'agent_input_file': t + '.json', 'agent_input_sha256': 'b' * 64} for t in TASKS]}
    (root / launch_pilot.PLAN).write_text(json.dumps(plan))
    return root


class CampaignTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = make_root(self.temp.name)

    def test_hash_is_stable_and_independent_of_checkout_location(self):
        first = launch_pilot.build_campaign(self.root)
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        self.assertEqual(first, launch_pilot.build_campaign(make_root(other.name)))
        self.assertNotIn(self.temp.name, json.dumps(first[0]))

    def test_hash_changes_when_bound_source_or_plan_changes(self):
        _, before = launch_pilot.build_campaign(self.root)
        (self.root / 'openai_agent.py').write_text((self.root / 'openai_agent.py').read_text() + '\n# edit\n')
        _, after_source = launch_pilot.build_campaign(self.root)
        self.assertNotEqual(before, after_source)
        plan = json.loads((self.root / launch_pilot.PLAN).read_text())
        plan['tasks'][0]['agent_input_sha256'] = 'c' * 64
        (self.root / launch_pilot.PLAN).write_text(json.dumps(plan))
        self.assertNotEqual(after_source, launch_pilot.build_campaign(self.root)[1])

    def test_unauthorized_task_in_plan_rejected(self):
        plan = json.loads((self.root / launch_pilot.PLAN).read_text())
        plan['tasks'][0]['instance_id'] = 'other__task-1'
        (self.root / launch_pilot.PLAN).write_text(json.dumps(plan))
        with self.assertRaises(SystemExit): launch_pilot.build_campaign(self.root)


class RunRefusalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = make_root(self.temp.name)
        self.out = Path(self.temp.name) / 'out'

    def run_cli(self, confirm):
        return launch_pilot.main(['run', '--task', TASKS[0], '--confirm-campaign-sha256', confirm, '--output', str(self.out),
                                     '--attempt', '1'],
                                 self.root)

    def test_wrong_hash_refused(self):
        self.assertEqual(self.run_cli('0' * 64), 2)

    def test_correct_hash_still_refused_while_live_calls_disabled_and_nothing_is_created(self):
        _, digest = launch_pilot.build_campaign(self.root)
        self.assertEqual(self.run_cli(digest), 3)
        self.assertFalse((self.root / launch_pilot.LEDGER).exists())
        self.assertFalse(self.out.exists())

    def test_show_prints_hash_and_caps(self):
        import contextlib, io
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            self.assertEqual(launch_pilot.main(['show'], self.root), 0)
        text = buffer.getvalue()
        self.assertIn(launch_pilot.build_campaign(self.root)[1], text)
        self.assertIn('$10.00 total', text)
        self.assertIn('live calls enabled in code: False', text)


if __name__ == '__main__':
    unittest.main()
