"""Tests for the MCP server that lets an AI assistant work on the open drawing. A stand-in plays the browser window."""
import http.client
import json
import re
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import assistant
import server as s


class Mcp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = s.start(0)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        s.Handler.window = assistant.Window(patience=3, hold=2)

    def http(self, method, path, body=None, **head):
        c = http.client.HTTPConnection("127.0.0.1", s.Handler.port, timeout=30)
        c.request(method, path, body if isinstance(body, (str, type(None))) else json.dumps(body), {k.replace("_", "-"): v for k, v in head.items()})
        r = c.getresponse()
        code, text = r.status, r.read()
        c.close()
        return code, json.loads(text) if text else None

    def rpc(self, method, params=None):
        code, r = self.http("POST", "/mcp", dict(jsonrpc="2.0", id=1, method=method, params=params or {}))
        self.assertEqual(code, 200)
        return r

    def tool(self, name, **args):
        r = self.rpc("tools/call", dict(name=name, arguments=args))["result"]
        return r["isError"], r["content"][0]["text"]

    def page(self, **q):
        return self.http("POST", "/assistant", q, X_Token=s.TOKEN)[1]

    def work(self, name, answer):
        """A window that takes one request and answers it."""
        got = []

        def go():
            r = self.page(window=name, take=True)
            got.append(r.get("call"))
            if r.get("call"):
                self.page(window=name, done=dict(id=r["call"]["id"], **answer))
        t = threading.Thread(target=go, daemon=True)
        t.start()
        time.sleep(0.2)
        return got, t

    def test_talks_mcp(self):
        r = self.rpc("initialize", dict(protocolVersion="2025-06-18"))["result"]
        self.assertEqual((r["protocolVersion"], r["serverInfo"]["name"]), ("2025-06-18", "sheetcut"))
        self.assertEqual(self.rpc("initialize", dict(protocolVersion="1999-01-01"))["result"]["protocolVersion"], assistant.VERSIONS[0])
        self.assertEqual(self.http("POST", "/mcp", dict(jsonrpc="2.0", method="notifications/initialized")), (202, None))
        self.assertEqual(self.rpc("nonsense")["error"]["code"], -32601)
        self.assertEqual(self.rpc("tools/call", dict(name="load"))["error"]["code"], -32602)
        self.assertEqual(self.http("GET", "/mcp")[0], 405)
        self.assertEqual(self.http("DELETE", "/mcp")[0], 405)
        self.assertEqual(self.http("POST", "/mcp", "{oops")[0], 400)
        self.assertEqual(self.http("POST", "/mcp", [])[0], 400)
        self.assertEqual(self.http("POST", "/mcp", dict(jsonrpc="2.0", id=1, method="ping"), MCP_Protocol_Version="1999-01-01")[0], 400)

    def test_only_this_pc_and_no_web_pages(self):
        q = dict(jsonrpc="2.0", id=1, method="ping")
        self.assertEqual(self.http("POST", "/mcp", q)[0], 200)
        port = s.Handler.port
        for head in (dict(Origin="http://evil.example"), dict(Origin=f"http://127.0.0.1:{port}"), dict(Host="evil.example"), dict(Host=f"192.0.2.7:{port}")):
            self.assertEqual(self.http("POST", "/mcp", q, **head)[0], 403, head)
        self.assertEqual(self.http("POST", "/assistant", dict(window="a", take=True))[0], 403)      # needs the page's token

    def test_nothing_that_saves_loads_or_changes_a_material(self):
        names = {t["name"] for t in self.rpc("tools/list")["result"]["tools"]}
        self.assertEqual(names, set(assistant.BY_NAME))
        self.assertFalse([n for n in names if re.search(r"save|load|practi|press|start|cancel|material|open", n)])
        js = (s.HERE / "web/assistant.js").read_text(encoding="utf8")
        self.assertEqual(set(re.findall(r"call\('([^']+)'", js)), {"/export", "/make", "/import", "/combine", "/assistant", "/machine"})      # /machine: only to read it, see test_app
        self.assertEqual({n for n in names if not re.search(rf"^(async )?{n}\(", js, re.M)}, set())   # the window knows every tool

    def test_off_until_a_window_allows_it(self):
        bad, text = self.tool("get_status")
        self.assertTrue(bad)
        self.assertIn("No SheetCut window is open", text)

    def test_a_request_goes_to_the_window_and_back(self):
        got, t = self.work("a", dict(result=dict(deleted=2)))
        self.assertEqual(self.tool("delete_shapes", ids=[1, 2]), (False, '{"deleted":2}'))
        self.assertEqual((got[0]["tool"], got[0]["args"]), ("delete_shapes", dict(ids=[1, 2])))
        t.join()
        self.work("a", dict(error="shape 9 is locked"))
        self.assertEqual(self.tool("delete_shapes", ids=[9]), (True, "shape 9 is locked"))

    def test_bad_arguments_never_reach_the_window(self):
        for name, args in (("delete_shapes", {}), ("delete_shapes", dict(ids=[])), ("delete_shapes", dict(ids=["1"])), ("delete_shapes", dict(ids=[True])), ("update_layer", dict(layer="L1", power=101)),
                           ("update_layer", dict(layer="L1", locked=False)), ("add_shapes", dict(shapes=[dict(kind="blob")])), ("transform_shapes", dict(ids=[1], dx=float("nan")))):
            bad, text = self.tool(name, **args)
            self.assertTrue(bad)
            self.assertNotIn("No SheetCut window is open", text, (name, args))

    def test_the_newest_window_wins_and_leaving_stops_it(self):
        self.assertEqual(self.page(window="a", take=True), {})
        self.assertEqual(self.page(window="b", take=True), {})
        self.assertEqual(self.page(window="a"), dict(gone=True))
        self.page(window="a", leave=True)                   # the old one can't switch the new one off
        self.assertEqual(self.page(window="b"), {})
        self.page(window="b", leave=True)
        self.assertIn("No SheetCut window is open", self.tool("get_status")[1])

    def test_a_window_that_vanishes(self):
        c = http.client.HTTPConnection("127.0.0.1", s.Handler.port)
        c.request("POST", "/assistant", json.dumps(dict(window="a", take=True)), {"X-Token": s.TOKEN})
        time.sleep(0.2)
        c.sock.close()
        c.close()
        time.sleep(0.8)
        bad, text = self.tool("delete_shapes", ids=[1])
        self.assertTrue(bad)
        self.assertIn("Nothing was done", text)
        got, _ = self.work("a", dict(result=1))             # and the dead request isn't carried out later
        time.sleep(2.2)
        self.assertEqual(got, [None])


if __name__ == "__main__":
    unittest.main()
