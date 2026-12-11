"""Manufacture a crate by fanning out one Dapr activity per toy."""

from dapr.ext.workflow import when_all

NAME = "crate-manufacturing"
MANUFACTURE = "manufacture"

INPUT = {
    "crateId": "CR-7",
    "toys": ["TRAIN", "DOLL", "KITE", "ROBOT", "YOYO", "DRUM"],
}

CATALOGUE = {
    "TRAIN": (1200, False),
    "DOLL": (450, False),
    "KITE": (300, False),
    "ROBOT": (2100, False),
    "DRUM": (950, False),
    "BLOCKS": (600, False),
    "PUZZLE": (350, False),
    "YOYO": (80, True),
}


def manufacture(_context, toy_code):
    weight_grams, defective = CATALOGUE.get(toy_code, (0, True))
    return {"toy": toy_code, "weightGrams": weight_grams, "defective": defective}


def crate_manufacturing(context, crate):
    pending = [context.call_activity(MANUFACTURE, input=toy_code) for toy_code in crate["toys"]]
    results = yield when_all(pending)
    # The SDK returns results in task order, even if completion order differs.
    defective_toys = [result["toy"] for result in results if result["defective"]]
    return {
        "crateId": crate["crateId"],
        "toyCount": len(results),
        "builtCount": len(results) - len(defective_toys),
        "defectiveToys": defective_toys,
        "totalWeightGrams": sum(result["weightGrams"] for result in results if not result["defective"]),
    }


def register(runtime):
    runtime.register_workflow(crate_manufacturing, name=NAME)
    runtime.register_activity(manufacture, name=MANUFACTURE)
