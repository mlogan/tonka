"""Run with: python3 -m unittest discover tests"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

KANBAN_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "guest", "kanban")
PLUGIN_DIR = os.path.join(KANBAN_DIR, "plugin")
sys.dont_write_bytecode = True
sys.path.insert(0, KANBAN_DIR)

import kanban  # noqa: E402


def task(kind):
    return {"id": "t1", "type": kind, "status": "running", "description": "d"}


class AgentStateTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def fire(self, event, **hook_input):
        """Runs the plugin's hooks for an event the way Claude Code does."""
        with open(os.path.join(PLUGIN_DIR, "hooks", "hooks.json")) as f:
            groups = json.load(f)["hooks"][event]
        env = dict(os.environ, CLAUDE_PLUGIN_ROOT=PLUGIN_DIR, CLAUDE_PROJECT_DIR=self.dir)
        for group in groups:
            for hook in group["hooks"]:
                subprocess.run(["sh", "-c", hook["command"]], env=env, check=True, text=True,
                               input=json.dumps(dict(hook_input, hook_event_name=event)))

    def column_after_stop(self, status="working", **hook_input):
        self.fire("UserPromptSubmit")
        self.fire("Stop", **hook_input)
        card = kanban.Card("p")
        card.window = "@1"
        card.status = status
        card.agent_state = kanban.read_file(os.path.join(self.dir, kanban.STATE_FILE)).strip()
        return card.column()

    def column_for_transcript(self, **turn_end):
        path = os.path.join(self.dir, "t.jsonl")
        with open(path, "w") as f:
            f.write(json.dumps({"type": "assistant", "message": {"stop_reason": "end_turn", "content": []}}) + "\n")
            f.write(json.dumps(dict(turn_end, type="system", subtype="turn_duration")) + "\n")
        card = kanban.Card("p")
        card.external = True
        card.external_state = kanban.transcript_state(path)
        return card.column()

    def test_stop_with_running_agents_is_working(self):
        for kind in ("subagent", "workflow", "cloud session"):
            with self.subTest(kind):
                self.assertEqual(self.column_after_stop(background_tasks=[task("shell"), task(kind)]),
                                 kanban.WORKING)

    def test_stop_without_agents_needs_input(self):
        self.assertEqual(self.column_after_stop(background_tasks=[]), kanban.NEEDS_INPUT)
        self.assertEqual(self.column_after_stop(), kanban.NEEDS_INPUT)
        # A shell such as a dev server may never exit.
        self.assertEqual(self.column_after_stop(background_tasks=[task("shell")]), kanban.NEEDS_INPUT)

    def test_question_for_user_outranks_running_agents(self):
        self.assertEqual(self.column_after_stop(status="needs-input", background_tasks=[task("subagent")]),
                         kanban.NEEDS_INPUT)

    def test_transcript_with_pending_agents_is_working(self):
        self.assertEqual(self.column_for_transcript(pendingBackgroundAgentCount=1), kanban.WORKING)

    def test_transcript_without_pending_agents_needs_input(self):
        self.assertEqual(self.column_for_transcript(), kanban.NEEDS_INPUT)


if __name__ == "__main__":
    unittest.main()
