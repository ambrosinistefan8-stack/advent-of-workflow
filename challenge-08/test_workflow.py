"""Small deterministic tests alongside the local OSS execution log."""

from datetime import timedelta
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock

from dapr.ext.workflow import WorkflowStatus

from server import Problem, handle, validate
from workflow import CHILD, EVENT, launch, stage

MISSION = json.loads(Path(__file__).with_name("mission.json").read_text())


class Sequence(TestCase):
    def drive(self, decision):
        ctx = Mock()
        ctx.call_child_workflow.side_effect = lambda name, input: (name, input)
        ctx.create_timer.side_effect = lambda duration: ("timer", duration)
        ctx.wait_for_external_event.side_effect = lambda event: ("event", event)
        sequence = launch(ctx, MISSION)
        operation = next(sequence)
        for index, name in enumerate(MISSION["stages"]):
            if index:
                self.assertEqual(operation, ("timer", timedelta(seconds=30)))
                operation = sequence.send(None)
            self.assertEqual(operation, (CHILD, name))
            operation = sequence.send(stage(None, name))
        self.assertEqual(operation, ("event", EVENT))
        reply = {"decision": decision}
        if decision == "go":
            self.assertEqual(sequence.send(reply), (CHILD, "ignite"))
            reply = stage(None, "ignite")
        with self.assertRaises(StopIteration) as end:
            sequence.send(reply)
        return end.exception.value

    def test_go(self):
        result = self.drive("go")
        self.assertEqual(result["status"], "launched")
        self.assertEqual(result["stagesCompleted"], 4)
        self.assertEqual(result["stages"][-1], {"stage": "ignite", "status": "complete"})

    def test_no_go(self):
        result = self.drive("no-go")
        self.assertEqual(result["status"], "scrubbed")
        self.assertEqual(result["stagesCompleted"], 3)


class Endpoints(TestCase):
    def test_immediate_acceptance(self):
        client = Mock()
        client.schedule_new_workflow.return_value = "flight-0123456789ab"
        code, reply = handle(client, "POST", "/launches", MISSION)
        self.assertEqual(code, 202)
        self.assertEqual(reply["statusUrl"], "/launches/" + reply["instanceId"])
        self.assertEqual(len(client.method_calls), 1)
        client.schedule_new_workflow.assert_called_once()

    def test_bad_inputs(self):
        for item in ({"stages": []}, {"stages": ["ignite"]}, {"holdSeconds": False},
                     {"holdSeconds": 0}, {"missionId": "../wrong"}):
            with self.subTest(item=item), self.assertRaises(Problem):
                validate({**MISSION, **item})

    def test_bad_rerun_point(self):
        client = Mock()
        state = client.get_workflow_state.return_value
        state.name = "launch-sequence"
        state.runtime_status = WorkflowStatus.COMPLETED
        state.serialized_custom_status = None
        client.rerun_points.return_value = [{"eventId": 1, "kind": "childWorkflowInstanceCreated"}]
        with self.assertRaises(Problem) as err:
            handle(client, "POST", "/launches/flight-0123456789ab/rerun", {"eventId": 8})
        self.assertEqual(err.exception.code, 404)
        client.rerun.assert_not_called()
