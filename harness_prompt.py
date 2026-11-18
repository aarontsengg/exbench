"""Wording shared by every provider adapter, so each model sees the same task framing.

The budget note exists because an agent that is not told its limits cannot prioritise. It is
deliberately provider-neutral and carries no hint about the task itself. Change it only for all
adapters at once: it is part of what a score means, and the campaign hash covers this file.
"""
BUDGET_NOTE = ('You have {max_turns} shell calls for this task and {command_seconds} seconds per call. '
               'One shell call costs one turn. Grading runs on the repository as it stands when you stop '
               'or when the turns run out, so make your edits before then: a run that only reads files '
               'scores nothing. Every command result reports how many turns remain.')


def with_budget(prompt, max_turns, command_seconds):
    """Return a copy of the task prompt with the shared budget note added."""
    if 'budget' in prompt:
        raise ValueError('prompt already carries a budget note')
    return {**prompt, 'budget': BUDGET_NOTE.format(max_turns=max_turns, command_seconds=command_seconds)}


def with_turns_remaining(observation, turns_remaining):
    """Return a copy of a tool observation carrying the turns the agent has left."""
    return {**observation, 'turns_remaining': turns_remaining}
