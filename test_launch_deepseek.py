import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock
import deepseek_agent
import launch_deepseek
from deepseek_agent import TASKS

HERE = Path(__file__).resolve().parent


def make_root(temp):
    """A throwaway project root with synthetic plan data and copies of the bound source files."""
    root = Path(temp)
    for name in launch_deepseek.BOUND_FILES:
        shutil.copy(HERE / name, root / name)
    plan_dir = root / launch_deepseek.PLAN.parent
    plan_dir.mkdir(parents=True)
    plan = {'tasks': [{'instance_id': t, 'variant': 'v.json', 'variant_sha256': 'a' * 64,
                       'agent_input_file': t + '.json', 'agent_input_sha256': 'b' * 64} for t in TASKS]}
    (root / launch_deepseek.PLAN).write_text(json.dumps(plan))
    return root


class CampaignTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = make_root(self.temp.name)

    def test_hash_stable_independent_of_location_and_differs_from_openai_campaign(self):
        first = launch_deepseek.build_campaign(self.root)
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        self.assertEqual(first, launch_deepseek.build_campaign(make_root(other.name)))
        self.assertNotIn(self.temp.name, json.dumps(first[0]))

    def test_hash_changes_when_bound_source_or_plan_changes(self):
        _, before = launch_deepseek.build_campaign(self.root)
        path = self.root / 'deepseek_agent.py'
        path.write_text(path.read_text() + '\n# edit\n')
        _, after_source = launch_deepseek.build_campaign(self.root)
        self.assertNotEqual(before, after_source)
        plan = json.loads((self.root / launch_deepseek.PLAN).read_text())
        plan['tasks'][0]['agent_input_sha256'] = 'c' * 64
        (self.root / launch_deepseek.PLAN).write_text(json.dumps(plan))
        self.assertNotEqual(after_source, launch_deepseek.build_campaign(self.root)[1])

    def test_unauthorized_task_in_plan_rejected(self):
        plan = json.loads((self.root / launch_deepseek.PLAN).read_text())
        plan['tasks'][0]['instance_id'] = 'other__task-1'
        (self.root / launch_deepseek.PLAN).write_text(json.dumps(plan))
        with self.assertRaises(SystemExit): launch_deepseek.build_campaign(self.root)


class RunRefusalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = make_root(self.temp.name)
        self.out = Path(self.temp.name) / 'out'

    def run_cli(self, confirm):
        return launch_deepseek.main(['run', '--task', TASKS[0], '--confirm-campaign-sha256', confirm, '--output', str(self.out),
                                     '--attempt', '1'],
                                    self.root)

    def test_wrong_hash_refused(self):
        self.assertEqual(self.run_cli('0' * 64), 2)

    def test_refused_when_gate_disabled_and_nothing_is_created(self):
        _, digest = launch_deepseek.build_campaign(self.root)
        with mock.patch.object(deepseek_agent.DeepSeekTransport, 'LIVE_ENABLED', False):
            self.assertEqual(self.run_cli(digest), 3)
        self.assertFalse((self.root / launch_deepseek.LEDGER).exists())
        self.assertFalse(self.out.exists())

    def test_refused_without_a_key_and_nothing_is_created(self):
        _, digest = launch_deepseek.build_campaign(self.root)
        with mock.patch.object(deepseek_agent.DeepSeekTransport, 'LIVE_ENABLED', True), \
             mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(launch_deepseek.KEY_VARIABLE, None)
            self.assertEqual(self.run_cli(digest), 4)
        self.assertFalse((self.root / launch_deepseek.LEDGER).exists())
        self.assertFalse(self.out.exists())

    def test_wrong_hash_refused_even_with_a_key_present(self):
        with mock.patch.object(deepseek_agent.DeepSeekTransport, 'LIVE_ENABLED', True), \
             mock.patch.dict(os.environ, {launch_deepseek.KEY_VARIABLE: 'sk-not-real'}):
            self.assertEqual(self.run_cli('0' * 64), 2)
        self.assertFalse(self.out.exists())

    def test_show_prints_hash_caps_and_gate(self):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            self.assertEqual(launch_deepseek.main(['show'], self.root), 0)
        text = buffer.getvalue()
        self.assertIn(launch_deepseek.build_campaign(self.root)[1], text)
        self.assertIn('$8.00 total', text)
        self.assertIn(f'live calls enabled in code: {deepseek_agent.DeepSeekTransport.LIVE_ENABLED}', text)


if __name__ == '__main__':
    unittest.main()
