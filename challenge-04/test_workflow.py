import unittest
from unittest.mock import Mock

from workflow import INPUT, INTERVAL, READ_TELEMETRY, read_telemetry, reindeer_telemetry_monitor


class ReindeerMonitorTests(unittest.TestCase):
    def start_cycle(self, state):
        context = Mock()
        workflow = reindeer_telemetry_monitor(context, state)
        self.assertIs(next(workflow), context.call_activity.return_value)
        request = {"reindeer": state["reindeer"], "cycle": state["cycle"]}
        context.call_activity.assert_called_once_with(READ_TELEMETRY, input=request)
        return context, workflow, read_telemetry(None, request)

    def test_four_distinct_generations_carry_both_alerts(self):
        state = INPUT
        for cycle in (1, 2, 3):
            with self.subTest(cycle=cycle):
                self.assertEqual(state["cycle"], cycle)
                context, workflow, reading = self.start_cycle(state)
                self.assertIs(workflow.send(reading), context.create_timer.return_value)
                context.create_timer.assert_called_once_with(INTERVAL)
                context.continue_as_new.assert_not_called()
                with self.assertRaises(StopIteration):
                    workflow.send(None)
                context.continue_as_new.assert_called_once()
                state = context.continue_as_new.call_args.args[0]
                self.assertEqual(state["cycle"], cycle + 1)
                self.assertEqual(state["cycleBudget"], INPUT["cycleBudget"])

        context, workflow, reading = self.start_cycle(state)
        with self.assertRaises(StopIteration) as completed:
            workflow.send(reading)
        context.create_timer.assert_not_called()
        context.continue_as_new.assert_not_called()
        self.assertEqual(completed.exception.value, {
            "cyclesRun": 4,
            "alertCount": 2,
            "alerts": [
                {"cycle": 2, "metric": "heartRate", "value": 91},
                {"cycle": 3, "metric": "harnessTension", "value": 455},
            ],
            "status": "flight-ready",
        })
        self.assertEqual(INPUT["alerts"], [])

    def test_budget_exhaustion_preserves_an_alert_and_uses_no_timer(self):
        state = {**INPUT, "cycle": 2, "cycleBudget": 2}
        context, workflow, reading = self.start_cycle(state)
        with self.assertRaises(StopIteration) as completed:
            workflow.send(reading)
        self.assertEqual(completed.exception.value, {
            "cyclesRun": 2,
            "alertCount": 1,
            "alerts": [{"cycle": 2, "metric": "heartRate", "value": 91}],
            "status": "budget-exhausted",
        })
        context.create_timer.assert_not_called()
        context.continue_as_new.assert_not_called()

    def test_flight_readiness_wins_over_budget_and_thresholds_are_strict(self):
        state = {**INPUT, "cycle": 4, "cycleBudget": 4}
        context, workflow, reading = self.start_cycle(state)
        with self.assertRaises(StopIteration) as completed:
            workflow.send({**reading, "heartRate": 85, "harnessTension": 400})
        self.assertEqual(completed.exception.value["status"], "flight-ready")
        self.assertEqual(completed.exception.value["alertCount"], 0)
        context.create_timer.assert_not_called()
        context.continue_as_new.assert_not_called()


if __name__ == "__main__":
    unittest.main()
