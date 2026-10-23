import unittest
from prepare_agent_pilot import agent_input

class AgentInputTests(unittest.TestCase):
    def test_evaluator_fields_are_not_exported(self):
        task = dict(instance_id='task', problem_statement='issue', interface='API',
                    patch='SECRET_SOLUTION', test_patch='SECRET_TEST',
                    FAIL_TO_PASS=['SECRET_ID'], PASS_TO_PASS=['SECRET_ID'],
                    meta={'reference': 'SECRET_METADATA'})
        payload = agent_input(task)
        self.assertEqual(set(payload), {'instance_id', 'problem_statement', 'interface', 'instructions'})
        self.assertNotIn('SECRET_', str(payload))
        self.assertEqual(payload['problem_statement'], 'issue')
        self.assertEqual(payload['interface'], 'API')

if __name__ == '__main__':
    unittest.main()
