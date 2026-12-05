import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

URL = "http://127.0.0.1:8000/api/agent/nearby-restaurants"

CASES = [
    (
        "Explicit walking limit",
        {"message": "Find restaurants within a ten-minute walk of Ohio Union."},
        (200, None, 10),
    ),
    (
        "Follow-up uses previous context",
        {"message": "Actually, make it five.", "previous_max_walk_minutes": 10},
        (200, 10, 5),
    ),
    (
        "Reservation is unavailable",
        {"message": "Can you book a table for two?"},
        (400, "Restaurant reservations are unavailable."),
    ),
    (
        "Ambiguous request asks a question",
        {"message": "Can you help?"},
        (422, "What walking limit should I use from Ohio Union?"),
    ),
]


def run_case(payload):
    request = Request(
        URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(request, timeout=40) as response:
            trace = json.load(response)["trace"]
            return (
                response.status,
                trace["previous_max_walk_minutes"],
                trace["arguments"]["max_walk_minutes"],
            )
    except HTTPError as error:
        with error:
            return error.code, json.load(error).get("detail")
    except URLError as error:
        return "connection error", str(error.reason)


passed = 0
for name, payload, expected in CASES:
    actual = run_case(payload)
    matches = actual == expected

    if expected[0] in (400, 422):
        matches = (
            actual[0] == expected[0]
            and isinstance(actual[1], str)
            and expected[1] in actual[1]
        )

    if matches:
        passed += 1
        print(f"PASS: {name}")
    else:
        print(f"FAIL: {name}\n  Expected: {expected}\n  Actual:   {actual}")

print(f"\n{passed}/{len(CASES)} live evals passed")
raise SystemExit(0 if passed == len(CASES) else 1)