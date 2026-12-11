"""Process one letter through three sequential Dapr activities."""

NAME = "letter-pipeline"
EXTRACT_WISHES = "extract-wishes"
CHECK_NICE_LIST = "check-nice-list"
ASSIGN_GIFT = "assign-gift"

INPUT = {
    "letterId": "L-0042",
    "child": "Ada",
    "text": "Dear Santa, I would like a Bicycle, a Chemistry Set and a puppy. Love, Ada",
}

CATALOGUE = (
    ("bicycle", "BIK"),
    ("chemistry set", "CHM"),
    ("kite", "KIT"),
    ("puppy", "PUP"),
)
NICE_LIST = {"Ada": 92, "Bo": 50, "Cy": 31}


def extract_wishes(_context, letter):
    text = letter["text"].casefold()
    return {
        "letterId": letter["letterId"],
        "child": letter["child"],
        "wishCodes": [code for keyword, code in CATALOGUE if keyword in text],
    }


def check_nice_list(_context, wishes):
    return {**wishes, "niceScore": NICE_LIST[wishes["child"]]}


def assign_gift(_context, scored_letter):
    digits = "".join(character for character in scored_letter["letterId"] if character.isdigit())
    if scored_letter["niceScore"] < 70:
        gift_code = f"COAL-{digits}"
    else:
        wishes = scored_letter["wishCodes"]
        if not wishes:
            raise ValueError("A gift assignment requires a catalogue wish")
        gift_code = f"GIFT-{wishes[0]}-{digits}"
    return {**scored_letter, "giftCode": gift_code}


def letter_pipeline(context, letter):
    wishes = yield context.call_activity(EXTRACT_WISHES, input=letter)
    scored_letter = yield context.call_activity(CHECK_NICE_LIST, input=wishes)
    assignment = yield context.call_activity(ASSIGN_GIFT, input=scored_letter)
    return assignment


def register(runtime):
    runtime.register_workflow(letter_pipeline, name=NAME)
    runtime.register_activity(extract_wishes, name=EXTRACT_WISHES)
    runtime.register_activity(check_nice_list, name=CHECK_NICE_LIST)
    runtime.register_activity(assign_gift, name=ASSIGN_GIFT)
