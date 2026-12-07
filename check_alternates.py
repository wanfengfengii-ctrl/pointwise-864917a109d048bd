import sys
import unittest
from http.client import RemoteDisconnected

from output.service import DropReply
from radio_contract import RadioError
from tests.support import RadioCase, contribution


PROGRAM = "paired"


class Fixture(RadioCase):
    def open_program(self, *, paired=True, tail=False):
        bed = [5, 5, 6] if tail else [5, 5]
        body = {"program_id": PROGRAM, "sources": [
            {"source_id": "D", "kind": "bed", "start": 1, "end": 1 + len(bed), "samples": bed},
            {"source_id": "A", "kind": "spoken", "start": 1, "end": 3, "samples": [2, 3]},
            {"source_id": "B", "kind": "spoken", "start": 1, "end": 3, "samples": [2, 4]},
        ]}
        if paired:
            body["alternates"] = {"source_ids": ["A", "B"], "common_id": "C"}
        self.post("release", **body)
        self.load_pair(PROGRAM)
        return body

    def preview(self, beat):
        return self.post("preview", program_id=PROGRAM, beat=beat)

    def select(self, source_id, request_id="edit"):
        return self.post("select", program_id=PROGRAM, source_id=source_id, request_id=request_id)

    def entry(self, output, beat, *, http=200):
        return self.post("playback", http=http, output=output, program_id=PROGRAM, beat=beat)

    def cut(self, request_id):
        return self.post("issue", program_id=PROGRAM, request_id=request_id)

    def check_audio(self, result, mix, spoken):
        self.assertEqual(result["mix"], mix)
        self.assertCountEqual(result["contributions"], [
            contribution("D", "bed", 5), contribution(spoken, "spoken", mix - 5),
        ])


class Baseline(Fixture):
    def test_ordinary_two_speakers_remain_additive(self):
        self.open_program(paired=False)
        first = self.move("main", 1, PROGRAM)
        self.assert_mix(first, 9, [contribution("D", "bed", 5), contribution("A", "spoken", 2),
                                   contribution("B", "spoken", 2)])
        self.assertEqual(self.withdraw("A", "old", PROGRAM)["status"], "rejected")
        self.assertEqual(self.move("hall", 1, PROGRAM)["mix"], 9)
        self.assertEqual(self.move("hall", 2, PROGRAM)["mix"], 12)
        signed = self.cut("ordinary")
        self.assertEqual(signed["outputs"][0]["entries"][0], self.entry("main", 1))
        self.assertEqual(self.post("read", handover_id=signed["handover_id"]), signed)


class Feature(Fixture):
    def test_common_record_and_withdrawal_win_before_first_special_play(self):
        body = self.open_program()
        self.post("release", **body)
        self.post("release", http=409, **{**body, "alternates": {**body["alternates"], "source_ids": ["B", "A"]}})
        before = self.preview(2)
        self.assertIsNone(before["selection"])
        self.assertEqual([(item["source_id"], item["mix"]) for item in before["candidates"]], [("A", 8), ("B", 9)])
        self.check_audio(self.move("main", 1, PROGRAM), 7, "C")
        early = self.cut("early")
        self.assertIsNone(early["selection"])
        self.check_audio(early["outputs"][0]["entries"][0], 7, "C")
        self.assertEqual(early["outputs"][1]["entries"], [])

        with self.stops.at("advance_ready", output="main", beat=2) as stop:
            future = self.async_call("advance", output="main", program_id=PROGRAM, beat=2)
            stop.wait()
            withdrawal = self.withdraw("A", "R", PROGRAM)
            self.assertEqual(withdrawal["status"], "success")
            stop.release()
            status, result = future.result(timeout=10)
        self.assertEqual(status, 200)
        self.check_audio(result, 9, "B")
        self.post("withdraw", http=409, program_id=PROGRAM, target="B", request_id="other")
        self.check_audio(self.move("hall", 1, PROGRAM), 7, "B")
        self.check_audio(self.move("hall", 2, PROGRAM), 9, "B")
        after = self.preview(2)
        selection = {"source_id": "B", "basis": {"type": "withdrawal", "request_id": "R"}}
        self.assertEqual(after["selection"], selection)
        self.assertEqual([item["source_id"] for item in after["candidates"]], ["B"])
        self.check_audio(after["candidates"][0], 9, "B")
        late = self.cut("late")
        self.assertEqual(late["selection"], selection)
        self.check_audio(late["outputs"][0]["entries"][0], 7, "C")
        self.check_audio(late["outputs"][1]["entries"][0], 7, "B")
        self.reopen()
        self.assertEqual(self.lookup("R", PROGRAM), withdrawal)
        self.assertEqual(self.withdraw("A", "R", PROGRAM), withdrawal)
        self.assertEqual(self.post("read", handover_id=early["handover_id"]), early)
        self.assertEqual(self.cut("late"), late)

    def test_first_difference_honors_policy_and_survives_lost_reply(self):
        self.open_program(tail=True)
        self.check_audio(self.move("main", 1, PROGRAM), 7, "C")
        policy = self.preview(2)["policy"]
        self.assertIn(policy, ("editor", "on_air"))
        before = self.record("main", PROGRAM)
        request = {"output": "main", "program_id": PROGRAM, "beat": 2}
        if policy == "editor":
            pending = self.post("advance", http=202, **request)
            self.assertEqual((pending["status"], pending["next_beat"]), ("pending", 2))
            self.assertEqual(self.record("main", PROGRAM), before)
            self.entry("main", 2, http=404)
            selection = self.select("A")
            self.assertEqual(selection, {"source_id": "A", "basis": {"type": "editor", "request_id": "edit"}})
            self.post("withdraw", http=409, program_id=PROGRAM, target="A", request_id="before_play")
        else:
            with self.stops.at("advance_staged", output="main", beat=2, error=RadioError(503, "fixture_rollback")) as stop:
                future = self.async_call("advance", **request)
                stop.wait()
                stop.release()
                self.assertEqual(future.result(timeout=10)[0], 503)
            self.assertEqual(self.record("main", PROGRAM), before)
            self.assertIsNone(self.preview(2)["selection"])
            self.entry("main", 2, http=404)
            selection = {"source_id": "A", "basis": {"type": "on_air", "output": "main", "beat": 2}}

        with self.stops.at("advance_committed", output="main", beat=2, error=DropReply()) as stop:
            future = self.async_call("advance", **request)
            stop.wait()
            stop.release()
            with self.assertRaises(RemoteDisconnected):
                future.result(timeout=10)
        self.reopen()
        self.check_audio(self.entry("main", 2), 8, "A")
        self.assertEqual(self.record("main", PROGRAM)["next_beat"], 3)
        self.assertEqual(self.preview(2)["selection"], selection)
        self.post("withdraw", http=409, program_id=PROGRAM, target="A", request_id="after_play")
        if policy == "editor":
            self.assertEqual(self.select("A"), selection)
        self.post("select", http=409, program_id=PROGRAM, source_id="B", request_id="edit")
        self.check_audio(self.move("hall", 1, PROGRAM), 7, "A")
        self.check_audio(self.move("hall", 2, PROGRAM), 8, "A")
        tail = self.move("main", 3, PROGRAM)
        self.assert_mix(tail, 6, [contribution("D", "bed", 6)])
        self.assertEqual(self.cut("after_loss")["selection"], selection)


if __name__ == "__main__":
    parser_args = sys.argv[1:]
    if parser_args not in ([], ["--baseline"]):
        raise SystemExit("usage: check_alternates.py [--baseline]")
    case = Baseline if parser_args else Feature
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(case)
    raise SystemExit(0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1)
