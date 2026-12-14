import json
from datetime import timedelta
from pathlib import Path
import unittest

from dapr.ext.workflow import RetryPolicy, TaskFailedError
from dapr.ext.workflow._durabletask.internal.orchestration_pb2 import TaskFailureDetails

from workflow import ACTIVITIES, sleigh_bay_rollback


BOOKING = json.loads(Path(__file__).with_name("booking.json").read_text(encoding="utf-8"))
RESERVATIONS = ("reserve-stock", "reserve-wrapping-line", "reserve-sleigh-bay", "assign-pilot")
RELEASES = ("release-stock", "release-wrapping-line", "release-sleigh-bay")


class RecordingContext:
    def __init__(self):
        self.calls = []

    def call_activity(self, name, **options):
        self.calls.append((name, options))
        return len(self.calls)


def activity_failure(name):
    return TaskFailedError(f"{name} failed", TaskFailureDetails(
        errorType="ValueError", errorMessage=f"{name} failed",
    ))


class WorkflowTests(unittest.TestCase):
    def assert_reservation(self, context, pending, name, booking):
        self.assertEqual(pending, len(context.calls))
        scheduled, options = context.calls[-1]
        self.assertEqual(scheduled, name)
        self.assertEqual(options["input"], booking)
        policy = options["retry_policy"]
        self.assertIsInstance(policy, RetryPolicy)
        self.assertEqual(policy.max_number_of_attempts, 3)
        self.assertEqual(policy.first_retry_interval, timedelta(seconds=1))
        self.assertEqual(policy.backoff_coefficient, 2)

    def release_result(self, context, pending, name, receipt):
        self.assertEqual(pending, len(context.calls))
        self.assertEqual(context.calls[-1], (name, {"input": receipt}))
        return ACTIVITIES[name](None, receipt)

    def test_available_pilot_finishes_all_reservations_without_releasing(self):
        booking = {**BOOKING, "pilotAvailable": True}
        context = RecordingContext()
        work = sleigh_bay_rollback(context, booking)
        pending = next(work)
        for name in RESERVATIONS[:-1]:
            self.assert_reservation(context, pending, name, booking)
            pending = work.send(ACTIVITIES[name](None, booking))

        self.assert_reservation(context, pending, "assign-pilot", booking)
        with self.assertRaises(StopIteration) as done:
            work.send(ACTIVITIES["assign-pilot"](None, booking))

        self.assertEqual([name for name, _options in context.calls], list(RESERVATIONS))
        self.assertEqual(done.exception.value, {
            "bookingId": "BK-12",
            "status": "booked",
            "failedStep": None,
            "completedSteps": list(RESERVATIONS),
            "compensations": [],
            "compensationsRun": 0,
        })

    def test_each_exhausted_reservation_releases_only_successful_steps_in_reverse(self):
        for failed_at, failed_name in enumerate(RESERVATIONS):
            with self.subTest(failed_step=failed_name):
                context = RecordingContext()
                work = sleigh_bay_rollback(context, BOOKING)
                pending = next(work)
                receipts = []
                for name in RESERVATIONS[:failed_at]:
                    self.assert_reservation(context, pending, name, BOOKING)
                    receipt = ACTIVITIES[name](None, BOOKING)
                    receipts.append(receipt)
                    pending = work.send(receipt)

                self.assert_reservation(context, pending, failed_name, BOOKING)
                reversed_releases = list(reversed(RELEASES[:failed_at]))
                if reversed_releases:
                    pending = work.throw(activity_failure(failed_name))
                    release_steps = list(zip(reversed_releases, reversed(receipts)))
                    for name, receipt in release_steps[:-1]:
                        pending = work.send(self.release_result(context, pending, name, receipt))
                    name, receipt = release_steps[-1]
                    result = self.release_result(context, pending, name, receipt)
                    with self.assertRaises(StopIteration) as done:
                        work.send(result)
                else:
                    with self.assertRaises(StopIteration) as done:
                        work.throw(activity_failure(failed_name))

                self.assertEqual([name for name, _options in context.calls],
                                 [*RESERVATIONS[:failed_at + 1], *reversed_releases])
                self.assertEqual(done.exception.value, {
                    "bookingId": "BK-12",
                    "status": "compensated",
                    "failedStep": failed_name,
                    "completedSteps": list(RESERVATIONS[:failed_at]),
                    "compensations": reversed_releases,
                    "compensationsRun": failed_at,
                })

    def test_a_failed_release_propagates_without_reporting_compensation(self):
        context = RecordingContext()
        work = sleigh_bay_rollback(context, BOOKING)
        next(work)
        for name in RESERVATIONS[:-1]:
            work.send(ACTIVITIES[name](None, BOOKING))

        work.throw(activity_failure("assign-pilot"))
        self.assertEqual(context.calls[-1][0], "release-sleigh-bay")
        release_failure = activity_failure("release-sleigh-bay")
        with self.assertRaises(TaskFailedError) as raised:
            work.throw(release_failure)

        self.assertIs(raised.exception, release_failure)
        self.assertEqual([name for name, _options in context.calls],
                         [*RESERVATIONS, "release-sleigh-bay"])

    def test_activities_return_and_release_the_expected_resources(self):
        expected = (
            ("reserve-stock", "release-stock", {"toy": "TRAIN", "quantity": 40},
             {"toy": "TRAIN", "returned": 40}),
            ("reserve-wrapping-line", "release-wrapping-line", {"wrappingLine": "WL-2"},
             {"releasedLine": "WL-2"}),
            ("reserve-sleigh-bay", "release-sleigh-bay", {"sleighBay": "BAY-4"},
             {"releasedBay": "BAY-4"}),
        )
        for reserve, release, reservation, released in expected:
            with self.subTest(reserve=reserve):
                receipt = ACTIVITIES[reserve](None, BOOKING)
                self.assertEqual(receipt, {"bookingId": "BK-12", **reservation})
                self.assertEqual(ACTIVITIES[release](None, receipt), {"bookingId": "BK-12", **released})

        with self.assertRaisesRegex(ValueError, BOOKING["pilot"]):
            ACTIVITIES["assign-pilot"](None, BOOKING)
        self.assertEqual(ACTIVITIES["assign-pilot"](None, {**BOOKING, "pilotAvailable": True}),
                         {"bookingId": "BK-12", "pilot": "Rudolph"})


if __name__ == "__main__":
    unittest.main()
