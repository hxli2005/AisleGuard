from unittest import TestCase
from tests.test_adapters import PROMPT
from aisle.external_agent import DivaCLI, FaradayCLI
from aisle.tools import check_shape
from aisle.runner import Stop


class Script:
    def __init__(self, replies):
        self.replies = iter(replies)

    def ask(self, prompt, spec, meta):
        if "score_hidden" in prompt:
            raise ValueError("leak")
        r = next(self.replies)
        if isinstance(r, Exception):
            raise r
        check_shape(r, spec)
        return r


class Contracts(TestCase):
    def test_diva_estimates(self):
        a = dict(
            prior_bp=5000,
            checks=[
                dict(label="A", positive_given_adverse_bp=9000, positive_otherwise_bp=1000),
                dict(label="B", positive_given_adverse_bp=5000, positive_otherwise_bp=5000),
            ],
        )
        p = DivaCLI(Script([a, a, a | {"prior_bp": 12500}]), "DIVA-DP")
        self.assertEqual(p(PROMPT, []), "A")
        self.assertEqual(p(PROMPT, [("A", "found")]), "HOLD")
        with self.assertRaises(ValueError):
            p(PROMPT, [])
        for m in ("B1", "E"):
            with self.assertRaises(ValueError):
                DivaCLI(Script([dict(choice="Z")]), m)(PROMPT, [])

    def test_industry_contract(self):
        t = dict(
            max_tool_calls=2,
            tools=[
                dict(
                    name="finish",
                    input_schema={"required": ["summary"], "properties": {"summary": {}}},
                )
            ],
        )
        client = FaradayCLI(
            Script(
                [
                    dict(tool="finish", arguments_json='{"summary":"hold"}'),
                    dict(tool="finish", arguments_json='{"extra":1}'),
                    Stop("quota_exhausted"),
                ]
            ),
            "E",
        )

        def send(name, **args):
            return args

        self.assertEqual(client(t, send), dict(summary="hold"))
        with self.assertRaises(ValueError):
            client(t, send)
        with self.assertRaises(Stop):
            client(t, send)
        self.assertEqual(str(client.halted), "quota_exhausted")
