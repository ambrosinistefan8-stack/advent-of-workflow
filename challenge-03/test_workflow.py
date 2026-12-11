import unittest
from unittest.mock import Mock

from dapr.ext.workflow._durabletask.task import CompletableTask

from workflow import INPUT, SCORE_CONDUCT, VERDICT_EVENT, VERDICT_TIMEOUT, nice_list_terminal, score_conduct


class NiceListTests(unittest.TestCase):
    def test_score_comes_from_the_deed_points(self):
        self.assertEqual(score_conduct(None, INPUT), 50)
        self.assertEqual(score_conduct(None, {"deeds": [{"points": -4}, {"points": 10}]}), 6)

    def start_grey(self, score):
        event = CompletableTask()
        timer = CompletableTask()
        context = Mock()
        context.wait_for_external_event.return_value = event
        context.create_timer.return_value = timer
        workflow = nice_list_terminal(context, INPUT)
        self.assertIs(next(workflow), context.call_activity.return_value)
        context.call_activity.assert_called_once_with(SCORE_CONDUCT, input=INPUT)
        race = workflow.send(score)
        context.wait_for_external_event.assert_called_once_with(VERDICT_EVENT)
        context.create_timer.assert_called_once_with(VERDICT_TIMEOUT)
        return workflow, race, event, timer

    def test_external_verdict_wins_and_timeout_is_ignored(self):
        workflow, race, event, timer = self.start_grey(50)
        event.complete({"verdict": "naughty"})
        timer.complete(None)
        self.assertIs(race.get_result(), event)
        with self.assertRaises(StopIteration) as completed:
            workflow.send(race.get_result())
        self.assertEqual(completed.exception.value, {
            "score": 50, "band": "grey", "verdict": "naughty", "decidedBy": "operator", "giftBudget": 0,
        })

    def test_durable_timer_wins_and_late_verdict_is_ignored(self):
        workflow, race, event, timer = self.start_grey(50)
        timer.complete(None)
        event.complete({"verdict": "naughty"})
        self.assertIs(race.get_result(), timer)
        with self.assertRaises(StopIteration) as completed:
            workflow.send(race.get_result())
        self.assertEqual(completed.exception.value, {
            "score": 50, "band": "grey", "verdict": "nice", "decidedBy": "timeout", "giftBudget": 100,
        })

    def test_grey_boundaries_are_inclusive(self):
        for score in (40, 60):
            with self.subTest(score=score):
                workflow, race, event, _timer = self.start_grey(score)
                event.complete({"verdict": "nice"})
                with self.assertRaises(StopIteration) as completed:
                    workflow.send(race.get_result())
                self.assertEqual(completed.exception.value["band"], "grey")

    def test_clear_scores_do_not_schedule_waits(self):
        for score, verdict, budget in ((39, "naughty", 0), (61, "nice", 100)):
            with self.subTest(score=score):
                context = Mock()
                workflow = nice_list_terminal(context, INPUT)
                next(workflow)
                with self.assertRaises(StopIteration) as completed:
                    workflow.send(score)
                self.assertEqual(completed.exception.value, {
                    "score": score, "band": verdict, "verdict": verdict, "decidedBy": "score", "giftBudget": budget,
                })
                context.wait_for_external_event.assert_not_called()
                context.create_timer.assert_not_called()


if __name__ == "__main__":
    unittest.main()
