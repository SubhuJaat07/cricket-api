"""Exercise the real route and error-handler bodies without network access."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest


SOURCE = Path(__file__).resolve().parents[1] / "index.py"


def load_functions(namespace):
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    chosen = []
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        if node.name in {"score", "live"}:
            node.decorator_list = []
            chosen.append(node)
        elif node.name == "invalid_route" and node.decorator_list:
            status = node.decorator_list[0].args[0].value
            node.name = f"handle_{status}"
            node.decorator_list = []
            chosen.append(node)
    mod = ast.fix_missing_locations(ast.Module(body=chosen, type_ignores=[]))
    exec(compile(mod, str(SOURCE), "exec"), namespace)


class RequestFailure(Exception):
    pass


class FakeRequests:
    RequestException = RequestFailure

    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if self.fail:
            raise RequestFailure("network unavailable")
        return SimpleNamespace(content=b"", raise_for_status=lambda: None)


class EmptySoup:
    def find(self, *args, **kwargs):
        return None

    def find_all(self, *args, **kwargs):
        return []


class ResilienceTests(unittest.TestCase):
    def setUp(self):
        self.requests = FakeRequests()
        self.ns = {
            "request": SimpleNamespace(args={"id": "123"}),
            "requests": self.requests,
            "headers": {},
            "jsonify": lambda value: value,
            "bs": lambda *_: EmptySoup(),
            "match_date_text": lambda _: "Match Stats will Update Soon",
        }
        load_functions(self.ns)

    def test_both_routes_require_an_id(self):
        self.ns["request"].args = {}
        for name in ("score", "live"):
            with self.subTest(route=name):
                self.assertEqual(self.ns[name]()[1], 400)
        self.assertEqual(self.requests.calls, [])

    def test_upstream_errors_return_502_with_a_timeout(self):
        self.requests.fail = True
        for name in ("score", "live"):
            with self.subTest(route=name):
                self.assertEqual(self.ns[name]()[1], 502)
                self.assertEqual(self.requests.calls[-1][1]["timeout"], (4, 10))

    def test_live_route_still_returns_a_score_response(self):
        result = self.ns["live"]()
        self.assertEqual(result["success"], "true")
        self.assertIn("livescore", result)

    def test_error_handlers_return_real_error_statuses(self):
        self.assertEqual(self.ns["handle_404"](None)[1], 404)
        self.assertEqual(self.ns["handle_500"](None)[1], 500)


if __name__ == "__main__":
    unittest.main()
