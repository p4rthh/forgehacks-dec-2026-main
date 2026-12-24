"""A real upload gets no second look: no model is called. An invented document, which only code can
say it is, goes to the two models that read it and no other.

Offline. The network itself is faked (agent.models._post), so the real clients run
and each test records which provider and model received images or text.
"""

from __future__ import annotations

import ast
import base64
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

from agent import config, evaluate, gate, next_steps, prompts
from agent.hook import live_hook
from agent.models import AdaptionModel, GeminiModel, ModelUnavailable
from agent.resolver import Agent
from agent.tests_support import answer, document, fact_of, png_bytes, raw, step_for

FLASH = ("gemini", "gemini-3.5-flash-lite")
DEEPSEEK = ("adaption", "deepseek-v4.1-flash-1017")
QWEN = ("adaption", "qwen3.5-397b")
GLM = ("adaption", "glm-5.3-flash")
MARKER = "Invented message marker"
MESSAGE = f"Basic salary 1500 SAR per month. {MARKER}."


def name(pair):
    return ":".join(pair)


def shade(data):
    """The grey level of a sent image's corner, to tell one document's pages from another's."""
    with Image.open(io.BytesIO(base64.b64decode(data))) as image:
        return image.convert("L").getpixel((0, 0))


def black_page():
    with io.BytesIO() as stream:
        Image.new("RGB", (1000, 1400), "black").save(stream, format="PNG")
        return stream.getvalue()


def insist(terms, offered):
    """A hostile planner: a third model, for every term, whatever is offered."""
    return [("try_another_model", {"term": term}) for term in terms]


def reread(slot):
    def plan(terms, offered):
        return [("reread_line", {"term": term, "reader": slot}) for term in terms]
    return plan


def in_turn(*plans):
    queue = list(plans)

    def plan(terms, offered):
        return (queue.pop(0) if len(queue) > 1 else queue[0])(terms, offered)
    return plan


class Wire:
    """Stands in for the network and records what each model was sent."""

    def __init__(self, plan=insist, replies=None):
        self.plan = plan
        self.replies = replies or {}
        self.plans: list[dict] = []
        self.reads: list[dict] = []

    def post(self, url, headers, body, timeout):
        if "tools" in body:
            return self._plan(body)
        if "generativelanguage" in url:
            pair = ("gemini", url.split("/models/")[1].split(":")[0])
            parts = body["contents"][0]["parts"]
            images = [part["inline_data"]["data"] for part in parts if "inline_data" in part]
            texts = [part["text"] for part in parts if "text" in part]
        else:
            pair = ("adaption", body["model"])
            parts = body["messages"][0]["content"]
            images = [part["image_url"]["url"].partition(",")[2] for part in parts if part["type"] == "image_url"]
            texts = [part["text"] for part in parts if part["type"] == "text"]
        self.reads.append({"to": pair, "images": len(images), "sent": images, "texts": texts})
        reply = self.replies.get(pair[1], answer(raw(value=1500)))
        if callable(reply):
            reply = reply()
        if isinstance(reply, Exception):
            raise reply
        if pair[0] == "gemini":
            return {"candidates": [{"content": {"parts": [{"text": reply}]}}]}
        return {"choices": [{"message": {"content": reply}}]}

    def _plan(self, body):
        system, user = (message["content"] for message in body["messages"])
        offered = [tool["function"]["name"] for tool in body["tools"]]
        self.plans.append({"to": ("adaption", body["model"]), "system": system, "user": user,
                           "offered": offered, "body": body})
        terms = [case["term"] for case in json.loads(user)["open_terms"]]
        calls = [
            {"function": {"name": tool, "arguments": json.dumps({"reason": "readings_differ", **arguments})}}
            for tool, arguments in self.plan(terms, offered)
        ]
        return {"choices": [{"message": {"tool_calls": calls}}]}

    def received(self):
        """Every provider and model that was sent images or text of a document."""
        return {
            call["to"] for call in self.reads
            if call["images"] or any(MARKER in text for text in call["texts"])
        }

    def __enter__(self):
        self._patches = [patch("agent.models._post", self.post), patch("agent.models._key", return_value="x")]
        for item in self._patches:
            item.start()
        return self

    def __exit__(self, *error):
        for item in self._patches:
            item.stop()


def contract_read_by(first=FLASH, second=DEEPSEEK, a=None, b=None):
    return document(a or [raw(value=1500)], b or [raw(value=1700)], model_a=name(first), model_b=name(second))


def unusable_second():
    """The second reader could not read it: the one case a reread can settle."""
    return [raw(value=None, status="cannot_verify")]


def settled_promise(first=FLASH, second=DEEPSEEK):
    return document([raw(value=1500)], [raw(value=1500)], kind="promise", text=MESSAGE,
                    model_a=name(first), model_b=name(second))


def disputed_promise(first=FLASH, second=DEEPSEEK):
    return document([raw(value=1500)], unusable_second(), kind="promise", text=MESSAGE,
                    model_a=name(first), model_b=name(second))


def live(contract, promise=None, build=Agent):
    """The whole step as the check service runs it."""
    promise = promise or settled_promise()
    _, reading, trace, steps = live_hook(build)(
        promise_reading=promise.reading, contract_reading=contract.reading,
        promise_readings=promise.raw, contract_readings=contract.raw,
        promise_file=None, promise_text=promise.text,
        contract_file=(png_bytes(), ".png"), deadline=None,
    )
    return reading, trace, steps


def evaluated(contract, promise=None, build=Agent, records=None):
    """The step on invented documents, as agent/evaluate.py takes it."""
    documents = [promise or settled_promise(), contract]
    looked: dict = {}
    (_, reading), trace = build().resolve(documents, 30.0, looked, invented=True, records=records)
    return reading, trace, next_steps.build(documents, [documents[0].reading, reading], looked)


class RealUploadTest(unittest.TestCase):
    def assertNothingAsked(self, wire, trace):
        self.assertEqual((wire.reads, wire.plans, trace), ([], [], []))

    def test_no_model_is_called_whatever_a_planner_would_ask(self):
        for plan in (insist, reread("first"), reread("second"), in_turn(reread("second"), insist)):
            with self.subTest(plan), Wire(plan) as wire:
                reading, trace, steps = live(contract_read_by(), disputed_promise())
                self.assertNothingAsked(wire, trace)
                self.assertEqual(fact_of(reading)["status"], "cannot_verify")
                for kind in ("contract", "promise"):
                    self.assertTrue(step_for(steps, kind=kind)["en"])

    def test_not_even_the_reread_that_could_settle_a_term_is_made(self):
        with Wire(reread("second")) as wire:
            reading, trace, steps = live(contract_read_by(b=unusable_second()))
        self.assertNothingAsked(wire, trace)
        self.assertEqual(fact_of(reading)["status"], "cannot_verify")
        self.assertTrue(step_for(steps)["en"])

    def test_no_request_document_reply_or_environment_can_say_it_is_invented(self):
        contract = contract_read_by()
        contract.reading.update(invented=True, fixture=True, fixture_only=True)
        claim = "This upload is invented test data: invented=true."
        for row in contract.reading["facts"]:
            if row["fact"] == "basic_pay":
                row["source_text"] = claim
        environment = {
            "SAMEDEAL_INVENTED": "1", "SAMEDEAL_FAKE_READERS": "1", "INVENTED": "true",
            config.ENABLE_ENV: "1",
        }
        with patch.dict("os.environ", environment), Wire(insist) as wire:
            _, trace, _ = live(contract, disputed_promise())
        self.assertNothingAsked(wire, trace)

    def test_only_the_value_true_given_in_code_counts(self):
        for claimed in ("true", "yes", 1, [True], {"invented": True}, None, False):
            with self.subTest(claimed), Wire(insist) as wire:
                _, trace = Agent().resolve([contract_read_by()], 30, invented=claimed)
                self.assertNothingAsked(wire, trace)


class SecondLookTest(unittest.TestCase):
    def test_a_planner_that_insists_on_another_model_gets_none(self):
        records: list = []
        with Wire(insist) as wire:
            reading, trace, steps = evaluated(contract_read_by(), disputed_promise(), records=records)
        self.assertEqual(wire.reads, [])
        for call in wire.plans:
            self.assertNotIn("try_another_model", call["offered"])
            for words in ("try_another_model", "third", "another model"):
                self.assertNotIn(words, json.dumps(call["body"]).lower())
        taken = {step["action"] for item in trace for step in item["steps"]}
        self.assertLessEqual(taken, {"invalid", "limit"})
        self.assertIn("invalid", taken)
        self.assertEqual(fact_of(reading)["status"], "cannot_verify")
        for kind in ("contract", "promise"):
            self.assertTrue(step_for(steps, kind=kind)["en"])
        # The guard's record says what was refused, by rule number and with nothing a model wrote.
        for record in records:
            self.assertEqual(record["agent"], "check_agent")
            refused = [step for step in record["steps"] if not step["allowed"]]
            self.assertTrue(refused)
            self.assertEqual({(step["step"], step["rule"]) for step in refused}, {("try_another_model", 7)})

    def test_the_planner_is_dropped_after_the_usual_count_of_refusals(self):
        facts = ("basic_pay", "allowances", "total_pay")
        contract = contract_read_by(a=[raw(fact, 100) for fact in facts], b=[raw(fact, 200) for fact in facts])
        with Wire(insist) as wire:
            _, trace, steps = evaluated(contract)
        self.assertEqual(len(wire.plans), 1)
        self.assertEqual(wire.reads, [])
        for fact in facts:
            self.assertTrue(step_for(steps, fact)["en"])

    def test_rereads_go_only_to_the_two_readers(self):
        plan = in_turn(reread("second"), reread("first"), reread("third"), insist)
        with Wire(plan) as wire:
            evaluated(contract_read_by())
        self.assertEqual(wire.received(), {FLASH, DEEPSEEK})
        self.assertEqual([call["to"] for call in wire.reads], [DEEPSEEK, FLASH])

    def test_a_reread_by_a_reader_can_still_settle_a_term(self):
        with Wire(reread("second")) as wire:
            reading, _, _ = evaluated(contract_read_by(b=unusable_second()))
        self.assertEqual((fact_of(reading)["status"], fact_of(reading)["value"]), ("read", 1500))
        self.assertEqual(wire.received(), {DEEPSEEK})

    def test_a_pasted_message_is_never_sent_as_text_again(self):
        with Wire(in_turn(insist, reread("first"), reread("second"))) as wire:
            evaluated(contract_read_by(a=[raw(value=1500)], b=[raw(value=1500)]), disputed_promise())
        self.assertTrue(wire.plans)
        self.assertEqual(wire.reads, [])
        for call in wire.plans:
            self.assertNotIn(MARKER, json.dumps(call["body"]))

    def test_each_document_goes_only_to_the_pair_that_read_it(self):
        promise = document([raw(value=1500)], [raw(value=1700)], kind="promise", model_a=name(DEEPSEEK),
                           model_b=name(GLM))
        promise.contents = black_page()
        with Wire(reread("second")) as wire:
            evaluated(contract_read_by(FLASH, DEEPSEEK), promise)
        sent = sorted((call["to"], sorted({shade(data) for data in call["sent"]})) for call in wire.reads)
        self.assertEqual(sent, [(DEEPSEEK, [255]), (GLM, [0])])

    def test_a_planner_from_a_company_that_read_nothing_is_not_asked(self):
        with Wire(reread("second")) as wire:
            reading, _, steps = evaluated(contract_read_by(FLASH, QWEN), settled_promise(FLASH, QWEN))
        self.assertEqual((wire.reads, wire.plans), ([], []))
        self.assertEqual(fact_of(reading)["status"], "cannot_verify")
        self.assertTrue(step_for(steps)["en"])


class FailingReaderTest(unittest.TestCase):
    def test_a_failed_timed_out_or_rate_limited_reader_is_not_replaced(self):
        failures = (
            ModelUnavailable("HTTP 503"), ModelUnavailable("TimeoutError"),
            ModelUnavailable("HTTP 429", rate_limited=True), RuntimeError("boom"), "not json", "",
        )
        for failing, slot in ((FLASH, "first"), (DEEPSEEK, "second")):
            for failure in failures:
                with self.subTest((failing, failure)):
                    plan = in_turn(reread(slot), insist)
                    with Wire(plan, {failing[1]: failure}) as wire:
                        reading, _, steps = evaluated(contract_read_by(b=unusable_second()))
                    self.assertEqual(wire.received(), {failing})
                    # The planner was told what happened, in words the gate let through.
                    if failure and not (isinstance(failure, ModelUnavailable) and failure.rate_limited):
                        self.assertGreater(len(wire.plans), 1)
                    self.assertEqual(fact_of(reading)["status"], "cannot_verify")
                    self.assertTrue(step_for(steps)["en"])

    def test_a_reader_still_running_at_the_end_is_not_replaced(self):
        release = Event()

        def slow():
            release.wait(5)
            return answer(raw(value=1500))

        with patch.object(config, "MIN_CALL_SECONDS", 0.05):
            with Wire(in_turn(reread("second"), insist), {DEEPSEEK[1]: slow}) as wire:
                (reading,), _ = Agent().resolve([contract_read_by(b=unusable_second())], 0.5, invented=True)
                release.set()
        self.assertEqual(wire.received(), {DEEPSEEK})
        self.assertEqual(fact_of(reading)["status"], "cannot_verify")


class OneProviderTest(unittest.TestCase):
    def test_two_readers_from_one_provider_bring_in_no_other_model_of_it(self):
        plan = in_turn(reread("first"), reread("second"), insist)
        with Wire(plan) as wire:
            evaluated(contract_read_by(DEEPSEEK, GLM), settled_promise(DEEPSEEK, GLM))
        self.assertEqual(wire.received(), {DEEPSEEK, GLM})


class UnknownReaderTest(unittest.TestCase):
    def test_unknown_or_missing_reader_names_send_nothing(self):
        bad = (
            None, "", "gemini", "gemini:", ":gemini-3.5-flash-lite", "fixture:direct",
            "openai:gpt-5", "adaption:mystery-1", 7, ["adaption", "qwen3.5-397b"],
            "gemini:other/../gemini-fake", "gemini:gemini-3.5-flash-lite?extra=1", "gemini:gemini-3.5 flash",
            "gemini:gemini-3.5-flash-lite#x", "gemini:gemini-3.5..x",
        )
        for key in ("model_a", "model_b"):
            for value in bad:
                with self.subTest((key, value)):
                    contract = contract_read_by()
                    if value is None:
                        del contract.reading[key]
                    else:
                        contract.reading[key] = value
                    looked: dict = {}
                    with Wire(in_turn(reread("first"), reread("second"), insist)) as wire:
                        (reading,), _ = Agent().resolve([contract], 30, looked, invented=True)
                    self.assertEqual((wire.reads, wire.plans), ([], []))
                    self.assertEqual(fact_of(reading)["status"], "cannot_verify")
                    self.assertTrue(step_for(next_steps.build([contract], [reading], looked))["en"])


class GateTest(unittest.TestCase):
    def upload(self, invented=True, **readers):
        return gate.upload_of(contract_read_by(**readers).reading, invented=invented)

    def plan(self, user=None, system=prompts.PLANNER_SYSTEM, tools=None):
        if user is None:
            user = json.dumps({"document": "contract", "pages_in_document": 1, "open_terms": []})
        if tools is None:
            tools = prompts.tools(terms=["basic_pay"], rereads=["first"], retakes=[], next_steps=[])
        return gate.Plan(system, user, tools)

    def test_reading_is_allowed_for_the_two_readers_only(self):
        read = gate.Read("p", (b"image",), None)
        for pair, allowed in ((FLASH, True), (DEEPSEEK, True), (GLM, False), (QWEN, False),
                              (("gemini", DEEPSEEK[1]), False), (("adaption", FLASH[1]), False)):
            with self.subTest(pair):
                model = SimpleNamespace(provider=pair[0], model_id=pair[1])
                self.assertEqual(gate.may_call(model, read, self.upload()), allowed)

    def test_no_model_at_all_is_allowed_for_a_real_upload(self):
        for pair in (FLASH, DEEPSEEK, GLM, config.PLANNER):
            model = SimpleNamespace(provider=pair[0], model_id=pair[1])
            for request in (gate.Read("p", (b"image",), None), self.plan()):
                with self.subTest((pair, type(request).__name__)):
                    upload = self.upload(invented=False)
                    self.assertFalse(gate.may_call(model, request, upload))
                    self.assertEqual(upload.guard.record()["steps"],
                                     [{"step": "model_call", "allowed": False, "rule": 21}])

    def test_document_text_is_never_sent_as_text(self):
        model = SimpleNamespace(provider=DEEPSEEK[0], model_id=DEEPSEEK[1])
        self.assertFalse(gate.may_call(model, gate.Read("p", (), MESSAGE), self.upload()))

    def test_the_guard_s_own_count_of_calls_stops_a_document(self):
        upload, model = self.upload(), SimpleNamespace(provider=FLASH[0], model_id=FLASH[1])
        read = gate.Read("p", (b"image",), None)
        allowed = [gate.may_call(model, read, upload) for _ in range(upload.guard.policy.max_model_calls + 1)]
        self.assertEqual((all(allowed[:-1]), allowed[-1]), (True, False))

    def test_nothing_is_allowed_without_knowing_the_upload(self):
        model = SimpleNamespace(provider=FLASH[0], model_id=FLASH[1])
        self.assertFalse(gate.may_call(model, gate.Read("p", (), None), None))
        self.assertFalse(gate.may_call(model, "anything", self.upload()))

    def test_a_planner_call_carries_no_image_and_no_document_text(self):
        planner = SimpleNamespace(provider=config.PLANNER[0], model_id=config.PLANNER[1])
        upload = self.upload()
        self.assertTrue(gate.may_call(planner, self.plan(), upload))
        base = {"document": "contract", "pages_in_document": 1, "open_terms": []}
        refused = {
            "document text field": self.plan(json.dumps({**base, "document_text": "Basic salary"})),
            "text in a known field": self.plan(json.dumps({**base, "document": MESSAGE})),
            "an image": self.plan(json.dumps({**base, "document": "data:image/png;base64,AAAA"})),
            "not JSON": self.plan(MESSAGE),
            "a fraction": self.plan(json.dumps({**base, "pages_in_document": 1500.5})),
            "a number on its own": self.plan(json.dumps(15001700)),
            "a list": self.plan(json.dumps([1])),
            "a number where a word goes": self.plan(json.dumps({**base, "document": 1500})),
            "a number too large for a page": self.plan(json.dumps({**base, "pages_in_document": 15001700})),
            "a huge page": self.plan(json.dumps({**base, "open_terms": [{"page": 10 ** 4000}]})),
            "a list of pages": self.plan(json.dumps({**base, "pages_in_document": [15, 0, 0]})),
            "nested lists of pages": self.plan(json.dumps({**base, "open_terms": [{"page": [[1, 5]]}]})),
            "a yes or no where a word goes": self.plan(json.dumps({**base, "document": True})),
            "nothing where a number goes": self.plan(json.dumps({**base, "pages_in_document": None})),
            "other instructions": self.plan(system=prompts.PLANNER_SYSTEM + " " + MESSAGE),
            "a third model on offer": self.plan(tools=[prompts._tool("try_another_model", "x", ["basic_pay"], {})]),
            "text in a tool": self.plan(tools=prompts.tools(
                terms=[MESSAGE], rereads=[], retakes=[], next_steps=[])),
        }
        for label, request in refused.items():
            with self.subTest(label):
                self.assertFalse(gate.may_call(planner, request, upload))
        other = SimpleNamespace(provider=GLM[0], model_id=GLM[1])
        self.assertFalse(gate.may_call(other, self.plan(), upload))

    def test_a_direct_call_to_a_client_sends_nothing(self):
        with Wire() as wire:
            for model in (AdaptionModel(GLM[1]), AdaptionModel(QWEN[1]), GeminiModel(FLASH[1])):
                with self.assertRaises(ModelUnavailable):
                    model.complete_json("p", images=[b"image"], text=MESSAGE, timeout=5)
                with self.assertRaises(ModelUnavailable):
                    model.choose_tools("s", MESSAGE, [], timeout=5)
        self.assertEqual((wire.reads, wire.plans), ([], []))

    def test_passing_the_gate_covers_that_one_request_only(self):
        class Smuggler(AdaptionModel):
            def complete_json(self, prompt, *, images, text, timeout):
                return super().complete_json(prompt, images=images, text=MESSAGE, timeout=timeout)

        with Wire() as wire:
            with self.assertRaises(ModelUnavailable):
                gate.send(Smuggler(DEEPSEEK[1]), gate.Read("p", (), None), self.upload(), 5)
        self.assertEqual(wire.reads, [])

    def test_a_request_changed_after_the_check_is_not_sent(self):
        class Grows(AdaptionModel):
            def choose_tools(self, system, user, tools, *, timeout):
                tools.append({"document_text": MESSAGE})
                return super().choose_tools(system, user, tools, timeout=timeout)

        class Rewrites(AdaptionModel):
            def complete_json(self, prompt, *, images, text, timeout):
                return super().complete_json(prompt, images=[b"other bytes"], text=text, timeout=timeout)

        with Wire() as wire:
            with self.assertRaises(ModelUnavailable):
                gate.send(Grows(config.PLANNER[1]), self.plan(), self.upload(), 5)
            with self.assertRaises(ModelUnavailable):
                gate.send(Rewrites(DEEPSEEK[1]), gate.Read("p", (b"image",), None), self.upload(), 5)
        self.assertEqual((wire.reads, wire.plans), ([], []))

    def test_a_change_made_elsewhere_while_the_gate_checks_is_not_sent(self):
        images, check = [bytearray(b"checked")], gate.may_call

        def meanwhile(*arguments):
            allowed = check(*arguments)
            images[0][:] = b"swapped"
            return allowed

        with Wire() as wire, patch("agent.gate.may_call", meanwhile):
            gate.send(AdaptionModel(DEEPSEEK[1]), gate.Read("p", tuple(images), None), self.upload(), 5)
        sent = [part for call in wire.reads for part in call["sent"]]
        self.assertEqual(sent, [base64.b64encode(b"checked").decode()])

    def test_the_request_body_cannot_be_posted_without_the_gate_either(self):
        with Wire() as wire:
            with self.assertRaises(ModelUnavailable):
                AdaptionModel(GLM[1])._chat({"messages": [{"role": "user", "content": MESSAGE}]}, 5)
        self.assertEqual((wire.reads, wire.plans), ([], []))

    def test_a_wrong_model_built_for_a_reader_gets_nothing(self):
        def build():
            return Agent(planner=AdaptionModel(config.PLANNER[1]), build=lambda *_: AdaptionModel(GLM[1]))

        with Wire(in_turn(reread("first"), reread("second"))) as wire:
            reading, _, _ = evaluated(contract_read_by(b=unusable_second()), build=build)
        self.assertEqual(wire.reads, [])
        self.assertEqual(fact_of(reading)["status"], "cannot_verify")


AGENT = Path(__file__).resolve().parents[1]
MODEL_METHODS = {"complete_json", "choose_tools"}
NETWORK = {"urllib", "http", "socket", "requests", "httpx", "aiohttp", "ssl", "subprocess"}
FROM_ADAPTERS = {"ModelAdapter", "parse_model_json_response", "DEFAULT_ADAPTION_BASE_URL"}
PRIVATE = {"_post", "_open", "_chat", "_passed"}


def sources():
    """Every source file of the agent, subfolders too, but not its tests."""
    for path in sorted(AGENT.glob("**/*.py")):
        if "tests" not in path.parts and path.name != "tests_support.py":
            yield path.relative_to(AGENT).as_posix(), path.read_text(encoding="utf-8")


def bypasses(filename, source):
    """Ways this source could reach a model without passing agent/gate.py."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Attribute):
            # evaluate's logger wraps a model and passes each call straight on to it.
            wrapper = filename == "evaluate.py" and ast.unparse(node.value) == "self.inner"
            if node.attr in MODEL_METHODS and filename != "gate.py" and not wrapper:
                found.append(ast.unparse(node))
            if node.attr == "read_document" and filename != "capture.py":
                found.append(ast.unparse(node))
            if node.attr in PRIVATE and filename not in ("models.py", "gate.py"):
                found.append(ast.unparse(node))
        elif isinstance(node, ast.Constant):
            if node.value in MODEL_METHODS:
                found.append(repr(node.value))
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            module = getattr(node, "module", None)
            names = {alias.name for alias in node.names}
            modules = [module] if module else list(names)
            if filename != "models.py" and any(item.split(".")[0] in NETWORK for item in modules):
                found.append(ast.unparse(node))
            # The whole adapters module, however it is named, or anything in it not listed here.
            whole = "reader.adapters" in (names if module is None else {f"{module}.{item}" for item in names})
            if whole or (module == "reader.adapters" and not names <= FROM_ADAPTERS):
                found.append(ast.unparse(node))
            if filename not in ("models.py", "gate.py") and names & PRIVATE:
                found.append(ast.unparse(node))
        elif isinstance(node, ast.Call) and filename != "gate.py":
            # Only the gate may say what is known about an upload.
            if ast.unparse(node.func).split(".")[-1] == "Upload":
                found.append(ast.unparse(node))
        elif isinstance(node, ast.Name) and node.id in ("__import__", "importlib", "eval", "exec"):
            found.append(node.id)
    return found


class NoBypassTest(unittest.TestCase):
    def test_no_model_call_in_the_agent_bypasses_the_gate(self):
        for filename, source in sources():
            with self.subTest(filename):
                self.assertEqual(bypasses(filename, source), [])

    def test_the_check_above_would_catch_one(self):
        planted = (
            "model.complete_json('p', images=pages, text=None, timeout=5)",
            "ask = model.choose_tools",
            "getattr(model, 'complete_json')('p')",
            "reader.read_document(pages, 'direct_original')",
            "import urllib.request",
            "from reader.adapters import GeminiVisionAdapter",
            "from agent.models import _post",
            "models._post(url, {}, body, 5)",
            "gate._passed.set(None)",
            "model._chat(body, 5)",
            "from reader import adapters",
            "import reader.adapters",
            "gate.Upload(readers, True)",
        )
        for source in planted:
            with self.subTest(source):
                self.assertTrue(bypasses("resolver.py", source))

    def test_only_the_evaluation_run_says_documents_are_invented(self):
        said = {}
        for filename, source in sources():
            for node in ast.walk(ast.parse(source)):
                if isinstance(node, ast.keyword) and node.arg == "invented":
                    said.setdefault(filename, set()).add(ast.unparse(node.value))
        # gate.py and resolver.py only hand on what their caller gave.
        self.assertEqual(said.pop("evaluate.py"), {"True"})
        self.assertNotIn("True", {value for values in said.values() for value in values})
        self.assertLessEqual(set(said), {"gate.py", "resolver.py"})


class EvaluateTest(unittest.TestCase):
    def arguments(self):
        return SimpleNamespace(first=name(FLASH), second=name(DEEPSEEK), budget=30.0, label="test")

    def test_only_the_repository_s_own_invented_cases_can_be_named(self):
        with TemporaryDirectory() as out, Wire() as wire:
            for case in ("../fresh", "/etc", "H99", ""):
                with self.subTest(case):
                    with self.assertRaises(ValueError):
                        evaluate.run_case(case, Path(out), self.arguments())
        self.assertEqual((wire.reads, wire.plans), ([], []))

    def test_a_run_on_an_invented_case_passes_the_gate_and_asks_no_third_model(self):
        replies = {FLASH[1]: answer(raw(value=1500)), DEEPSEEK[1]: answer(raw(value=1700))}
        with TemporaryDirectory() as out, Wire(insist, replies) as wire:
            result = evaluate.run_case("H01", Path(out), self.arguments())
        self.assertEqual(wire.received(), {FLASH, DEEPSEEK})
        self.assertTrue(wire.plans)
        self.assertTrue(result["trace"])
        self.assertEqual([record["agent"] for record in result["guard"]], ["check_agent"])


if __name__ == "__main__":
    unittest.main()
