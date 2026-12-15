"""Exercise the shipped WorkBuddy module through Gale using only loopback fixtures."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer

MODEL = "global:deepseek-v4.1-flash"
SOURCE = Path(__file__).resolve().parents[1] / "packages/workbuddy-provider"


class Upstream(BaseHTTPRequestHandler):
    def reply(self, content, mime="application/json"):
        payload = content.encode()
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if body["model"] == "outside":
            self.reply(json.dumps({"choices": [{"message": {"role": "assistant", "content": "other"}}],
                                   "usage": {"prompt_tokens": 999, "completion_tokens": 999}}))
            return
        assert "__diag" not in body
        assert self.headers["Authorization"] == "Bearer upstream-test"
        assert body["stream_options"]["include_usage"]
        assert self.path == "/v2/chat/completions" and body["stream"]
        assert body["model"] == MODEL.split(":")[1]
        assert body["messages"][0] == {"role": "system", "content": "fixture"}
        assert "text/event-stream" in self.headers["Accept"]
        for key in ("X-Conversation-ID", "X-Conversation-Request-ID", "X-Conversation-Message-ID", "X-Request-ID"):
            value = self.headers[key]
            assert len(value) == 32 and value not in self.server.ids, key
            self.server.ids.add(value)
        frames = [
            {"choices": [{"delta": {"reasoning_content": "think", "content": "he"}}]},
            {"choices": [{"delta": {"content": "llo", "tool_calls": [
                {"index": 0, "id": "call", "function": {"name": "test", "arguments": "{"}}]}}]},
            {"choices": [{"delta": {"tool_calls": [
                {"index": 0, "function": {"arguments": "}"}}]}, "finish_reason": "tool_calls"}]},
            {"choices": [], "usage": {"prompt_tokens": 7, "completion_tokens": 3}},
        ]
        truncated = body["messages"][-1]["content"] == "truncate"
        data = "".join("data: " + json.dumps(frame) + "\r\n\r\n"
                       for frame in (frames[:1] if truncated else frames))
        self.reply(": heartbeat\r\n\r\n" + data + ("" if truncated else "data: [DONE]\n\n"),
                   "text/event-stream; charset=utf-8")


def check(binary, root, upstream):
    plugin = root / "plugins" / SOURCE.name
    shutil.copytree(SOURCE, plugin)
    manifest = plugin / "gale.json"
    spec = json.loads(manifest.read_text())
    # This HTTP fixture tests the adapter with a synthetic key. OAuth only
    # accepts the declared HTTPS origin, so omit it in the temporary copy.
    assert spec["login"]["mode"] == "poll"
    del spec["login"]
    spec["enabled"] = True
    spec["options"]["system_prompt"] = "fixture"
    manifest.write_text(json.dumps(spec))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{upstream.server_port}"
    providers = [dict(id=p["id"], base_url=base, api_key="${GALE_TEST_KEY}", models=[MODEL, "extra"],
                      price_out_per_million=2.0, protocol="plugin:js-workbuddy-provider") for p in spec["providers"]]
    routes = [dict(model=p["id"], targets=[dict(provider=p["id"], model=MODEL)]) for p in providers]
    providers.append(dict(id="outside", base_url=base, models=["outside"]))
    config = root / "config.json"
    config.write_text(json.dumps(dict(server=dict(port=port, api_key="fixture"),
                                      providers=providers, routes=routes)))
    env = {k: v for k, v in os.environ.items() if not k.startswith("GALE_") and not k.lower().endswith("proxy")}
    env.update(GALE_TEST_KEY="upstream-test", GALE_CONFIG=str(config), GALE_STATE_DIR=str(root), HOME=str(root), XDG_CONFIG_HOME=str(root))

    def start():
        return subprocess.Popen([binary, "serve", "--port", str(port)], env=env, stdout=subprocess.DEVNULL)

    process = start()
    panel = "/__gale/plugins/workbuddy-provider/accounts"

    def accounts():
        conn = HTTPConnection("127.0.0.1", port, timeout=8)
        conn.request("GET", panel, headers={"Authorization": "Bearer fixture"})
        response = conn.getresponse()
        data = response.read().decode()
        conn.close()
        assert response.status == 200 and "api_key" not in data and "upstream-test" not in data, data
        return json.loads(data)

    def post(path, body, expected=200):
        conn = HTTPConnection("127.0.0.1", port, timeout=8)
        conn.request("POST", path, json.dumps(body), {"Authorization": "Bearer fixture",
                                                    "Content-Type": "application/json"})
        response = conn.getresponse()
        data = response.read().decode()
        conn.close()
        assert response.status == expected, (response.status, data)
        return data

    def wait_ready():
        for _ in range(100):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=1):
                    return
            except ConnectionRefusedError:
                assert process.poll() is None
                time.sleep(0.05)
        raise AssertionError("gateway did not start")

    try:
        wait_ready()
        assert [row["id"] for row in accounts()["accounts"]] == ["workbuddy-ai"]
        for action in ("edit", "delete", "toggle", "add"):
            post(panel, dict(action=action, id="outside", name="other", models=[]), 400)
        post(panel, dict(action="toggle", id="outside", enabled=False), 400)
        post(panel, dict(action="delete", id="outside"), 400)
        post(panel, dict(action="add", id="second", name="Second", models=[MODEL]), 400)
        post(panel, dict(action="edit", id="workbuddy-ai", name="Edited", models=[]), 400)
        post(panel, dict(action="toggle", id="workbuddy-ai", enabled=False), 400)
        post(panel, dict(action="unlink", id="outside"), 400)
        post(panel, dict(action="remove_model", id="workbuddy-ai", model="extra"))
        assert accounts()["accounts"][0]["models"] == [MODEL]
        assert "${GALE_TEST_KEY}" in config.read_text() and "upstream-test" not in config.read_text()
        path = "/v1/chat/completions"
        body = dict(model="workbuddy-ai", messages=[dict(role="user", content="hello")])
        assert "other" in post(path, dict(body, model="outside"))
        result = json.loads(post(path, body))
        message = result["choices"][0]["message"]
        assert message["content"] == "hello" and message["reasoning_content"] == "think"
        assert message["tool_calls"][0]["function"] == {"name": "test", "arguments": "{}"}
        assert result["usage"]["completion_tokens"] == 3
        stream = post(path, dict(body, stream=True))
        assert stream.count("[DONE]") == 1 and "reasoning_content" in stream and "completion_tokens" in stream
        body["messages"][0]["content"] = "truncate"
        assert "all_relays_failed" in post(path, body, 503)
        for _ in range(80):
            snapshot = accounts()
            if snapshot["total"]["requests"] >= 3:
                break
            time.sleep(0.05)
        total = snapshot["total"]
        assert total == snapshot["accounts"][0]["usage"], snapshot
        assert total["successes"] == 2 and total["failures"] == 1, total
        assert total["tokens_prompt"] == 14 and abs(total["cost_usd"] - 0.000012) < 1e-12, total
        assert total["tokens_completion"] == 6 and total["latency_ms_total"] > 0, total
        process.terminate()
        process.wait(timeout=10)
        process = start()
        wait_ready()
        assert accounts() == snapshot
        assert len(accounts()["accounts"]) == 1
        # Exercise the unmodified OAuth declaration without contacting its issuer.
        process.terminate()
        process.wait(timeout=10)
        shipped = json.loads((SOURCE / "gale.json").read_text())
        manifest.write_text(json.dumps(dict(shipped, enabled=True)))
        config.write_text(json.dumps(dict(server=dict(port=port, api_key="fixture"), providers=[], routes=[])))
        process = start()
        wait_ready()
        post(panel, dict(action="add", id="real-preset", name="Local", models=[MODEL]), 400)
        assert accounts()["accounts"] == []
        post("/__gale/plugins/login/start", {"provider": SOURCE.name, "account": "missing"}, 400)
        print("PASS: account isolation, configuration, usage and restart")
        print("PASS: configured models, direct SSE, buffered tools and usage, truncated response")
    finally:
        process.terminate()
        process.wait(timeout=10)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, HTTPServer(("127.0.0.1", 0), Upstream) as server:
        server.ids = set()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            check(sys.argv[1], Path(tmp), server)
        finally:
            server.shutdown()
