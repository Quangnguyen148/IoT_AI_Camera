"""
test_esp32_node.py – Kiểm thử liên kết Gateway <-> Node ESP32 (không cần mạch, không cần Internet)
    python -m unittest discover -s tests -v

Dựng một "ESP32 giả" bằng http.server, trả lời đúng các route của firmware BTL_ESP32_Node:
/status, /alarm, /update. Kiểm tra:
  1. ESP32 đăng ký IP -> Gateway hỏi vòng, báo ONLINE, connect thiết bị con lên CoreIOT.
  2. RPC set_alarm từ CoreIOT -> Gateway gọi /alarm trên ESP32, trả lời đúng chuẩn Gateway API.
  3. Kết quả AI được đẩy xuống /update để dashboard ESP32 hiển thị.
  4. Người dùng tắt báo động trên ESP32 -> telemetry alarm_ack = true.
  5. ESP32 mất mạng -> OFFLINE + v1/gateway/disconnect.
"""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import MagicMock
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import ConfigManager
from esp32_node import ESP32Node
from mqtt_gateway import CoreIOTGatewayClient
from state_store import StateStore


class FakeESP32:
    def __init__(self) -> None:
        self.state = {
            "device": "ESP32_Node_01",
            "alarm": False,
            "led2": False,
            "ack_count": 0,
            "people": 0,
            "anomaly": False,
            "ai": True,
            "conf": 0.6,
            "qframes": 15,
            "window": 5.0,
            "mode": "STA",
        }
        self.requests: list[tuple[str, dict]] = []
        self.local_trigger = False  # mô phỏng handleUpdate() của firmware (báo động theo sườn anomaly)
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                u = urlparse(self.path)
                q = {k: v[0] for k, v in parse_qs(u.query).items()}
                fake.requests.append((u.path, q))
                if u.path == "/alarm":
                    fake.state["alarm"] = q.get("state") in ("on", "1", "true")
                elif u.path == "/update":
                    fake.state["people"] = int(q.get("people", 0))
                    fake.state["anomaly"] = q.get("anomaly") == "1"
                    fake.state["ai"] = q.get("ai") == "1"
                    if "conf" in q:
                        fake.state["conf"] = float(q["conf"])
                    if "qframes" in q:
                        fake.state["qframes"] = int(q["qframes"])
                    if "window" in q:
                        fake.state["window"] = float(q["window"])
                    trigger = fake.state["ai"] and fake.state["anomaly"] and fake.state["people"] >= 1
                    if trigger and not fake.local_trigger and not fake.state["alarm"]:
                        fake.state["alarm"] = True
                    elif not trigger and fake.local_trigger and fake.state["alarm"]:
                        fake.state["alarm"] = False
                    fake.local_trigger = trigger
                elif u.path != "/status":
                    self.send_response(404)
                    self.end_headers()
                    return
                body = json.dumps(fake.state).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.host = f"127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def shutdown(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def wait_for(cond, timeout=5.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


class TestESP32Node(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.store = StateStore(db_path=Path(self.tmp.name) / "s.db")
        cfg = ConfigManager(json_path=Path(self.tmp.name) / "c.json").get()
        self.ai_state = True
        self.gateway = CoreIOTGatewayClient(
            config=cfg,
            state_store=self.store,
            on_set_ai_status=lambda v, **kw: setattr(self, "ai_state", bool(v)),
            on_get_ai_status=lambda: self.ai_state,
        )
        self.mqtt = MagicMock()
        self.mqtt.publish.return_value = MagicMock(rc=0)
        self.gateway._client = self.mqtt
        self.gateway._connected = True

        self.esp = FakeESP32()
        name = "ESP32_Node_01"
        self.node = ESP32Node(
            device_name=name,
            state_store=self.store,
            on_telemetry=lambda v: self.gateway.publish_device_telemetry(name, v),
            on_link_change=lambda ok: self.gateway.set_device_online(name, ok),
            on_alarm_enabled_change=lambda en: self.gateway.publish_alarm_enabled(name, en),
        )
        self.node.POLL_SEC = 0.2
        self.gateway.register_device(
            name,
            self.node.handle_rpc,
            get_alarm_enabled=self.node.get_alarm_enabled,
        )
        self.node.start()

    def tearDown(self) -> None:
        self.node.stop()
        self.esp.shutdown()
        self.tmp.cleanup()

    def published(self, topic: str) -> list:
        return [json.loads(c.args[1]) for c in self.mqtt.publish.call_args_list if c.args[0] == topic]

    def rpc(self, device: str, rid: int, method: str, params) -> None:
        msg = MagicMock(
            topic="v1/gateway/rpc",
            payload=json.dumps({"device": device, "data": {"id": rid, "method": method, "params": params}}).encode(),
        )
        self.gateway._handle_message(self.mqtt, None, msg)

    def test_end_to_end(self) -> None:
        name = "ESP32_Node_01"
        self.assertFalse(self.node.is_online)

        # 1. ESP32 đăng ký IP (internet_task trên firmware)
        self.assertTrue(self.node.register(self.esp.host, name))
        self.assertTrue(wait_for(lambda: self.node.is_online))
        self.assertIn({"device": name}, self.published("v1/gateway/connect"))
        self.assertIn(("/status", {"src": "gateway"}), self.esp.requests)
        self.assertEqual(self.store.get_esp32()["web_url"], f"http://{self.esp.host}/")

        # 2. RuleChain bật báo động qua RPC
        self.rpc(name, 11, "set_alarm", True)
        self.assertTrue(self.esp.state["alarm"])
        self.assertIn({"device": name, "id": 11, "data": True}, self.published("v1/gateway/rpc"))
        tele = [e[name][0]["values"] for e in self.published("v1/gateway/telemetry") if name in e]
        self.assertTrue(tele[-1]["alarm_on"])
        self.assertTrue(self.ai_state, "RPC của ESP32 không được đụng tới module AI")

        self.rpc(name, 12, "get_alarm", None)
        self.assertIn({"device": name, "id": 12, "data": True}, self.published("v1/gateway/rpc"))

        # RPC của Camera vẫn về module AI như cũ
        self.rpc("Camera_AI_01", 13, "set_ai_status", False)
        self.assertFalse(self.ai_state)

        # 3. Kết quả AI + cấu hình ngưỡng AI được đẩy xuống ESP32 qua /update
        self.node.push_ai(2, True, True, conf=0.85, qframes=30, window=9.5)
        self.assertTrue(wait_for(lambda: self.esp.state["people"] == 2 and self.esp.state["qframes"] == 30))
        self.assertTrue(self.esp.state["anomaly"])
        self.assertAlmostEqual(self.esp.state["conf"], 0.85)
        self.assertAlmostEqual(self.esp.state["window"], 9.5)

        # 4. Người dùng bấm "Tắt báo động" trên Web Server của ESP32
        self.esp.state["alarm"] = False
        self.esp.state["ack_count"] = 1
        self.assertTrue(
            wait_for(
                lambda: any(
                    e[name][0]["values"].get("alarm_ack")
                    for e in self.published("v1/gateway/telemetry")
                    if name in e
                )
            )
        )
        self.assertFalse(self.node.get_alarm())

        # 5. ESP32 mất mạng
        self.esp.shutdown()
        self.assertTrue(wait_for(lambda: not self.node.is_online))
        self.assertIn({"device": name}, self.published("v1/gateway/disconnect"))
        self.assertFalse(self.node.set_alarm(True), "Mất mạng: trả về trạng thái cuối cùng đã biết")

    def test_register_same_ip_is_not_a_change(self) -> None:
        self.assertTrue(self.node.register(self.esp.host))
        self.assertFalse(self.node.register(self.esp.host))

    def test_alarm_enabled_gating_and_rpc(self) -> None:
        """Kiểm tra tách biệt alarm_enabled và alarm_on, ép anomaly=0 khi tắt, phục hồi đèn khi bật lại & đồng bộ MQTT."""
        name = "ESP32_Node_01"
        self.node.register(self.esp.host, name)
        self.assertTrue(wait_for(lambda: self.node.is_online))

        # Ngay khi ESP32_Node_01 vừa lên mạng (set_device_online(True)), Gateway tự động publish alarm_enabled=True
        self.assertIn({name: {"alarm_enabled": True}}, self.published("v1/gateway/attributes"))

        # Khi kết nối lại MQTT, Gateway cũng publish trạng thái khởi tạo alarm_enabled=True cho ESP32_Node_01
        self.gateway._handle_connect(self.mqtt, None, {}, 0)
        self.assertIn({name: {"alarm_enabled": True}}, self.published("v1/gateway/attributes"))

        # 1. alarm_enabled=True -> set_alarm(True) bật đèn bình thường
        self.rpc(name, 21, "get_alarm_enabled", None)
        self.assertIn({"device": name, "id": 21, "data": True}, self.published("v1/gateway/rpc"))

        self.rpc(name, 22, "set_alarm", True)
        self.assertTrue(self.esp.state["alarm"])
        # Hạ cảnh báo về bình thường trước khi test riêng từng nhánh
        self.rpc(name, 220, "set_alarm", False)
        self.assertFalse(self.esp.state["alarm"])

        # 2. RPC set_alarm_enabled(False) -> tắt đèn & publish attribute alarm_enabled=False
        self.rpc(name, 23, "set_alarm_enabled", False)
        self.assertFalse(self.node.get_alarm_enabled())
        self.assertFalse(self.esp.state["alarm"], "Tắt chức năng báo động phải tắt ngay đèn đang bật")
        self.assertIn({name: {"alarm_enabled": False}}, self.published("v1/gateway/attributes"))

        # Gọi lặp set_alarm_enabled(False) -> không publish lặp MQTT attribute nhưng vẫn ghi vào rpc_logs
        attr_count_before = len(self.published("v1/gateway/attributes"))
        self.rpc(name, 24, "set_alarm_enabled", False)
        self.assertEqual(len(self.published("v1/gateway/attributes")), attr_count_before)
        rpc_ids = [r["request_id"] for r in self.store.get_recent_rpcs()]
        self.assertIn("23", rpc_ids)
        self.assertIn("24", rpc_ids)

        # 3. Kiểm tra Check 1: Khi alarm_enabled=False, push_ai(2, True, True) bắt buộc gửi anomaly=0 trong /update
        req_idx_before_push = len(self.esp.requests)
        self.node.push_ai(people_count=2, anomaly=True, ai_enabled=True)
        self.assertTrue(
            wait_for(
                lambda: any(
                    path == "/update" and q.get("people") == "2"
                    for path, q in self.esp.requests[req_idx_before_push:]
                )
            )
        )
        update_queries = [q for path, q in self.esp.requests[req_idx_before_push:] if path == "/update"]
        self.assertEqual(update_queries[-1].get("anomaly"), "0", "Phải ép anomaly=0 khi alarm_enabled=False")
        self.assertFalse(self.esp.state["anomaly"])
        self.assertFalse(self.esp.state["alarm"])

        # Đưa AI về không có người (anomaly=False) để kiểm tra độc lập nhánh _desired_alarm từ CoreIOT
        req_idx_clear = len(self.esp.requests)
        self.node.push_ai(people_count=0, anomaly=False, ai_enabled=True)
        self.assertTrue(
            wait_for(
                lambda: any(
                    path == "/update" and q.get("people") == "0"
                    for path, q in self.esp.requests[req_idx_clear:]
                )
            )
        )

        # 4. Kiểm tra Check 2: set_alarm(True) bị chặn khi alarm_enabled=False, nhưng khi bật lại alarm_enabled=True
        # thì Gateway tự gửi ngay /alarm?state=on xuống ESP32 mà không cần CoreIOT gửi lại RPC
        self.rpc(name, 25, "set_alarm", True)
        self.assertFalse(self.esp.state["alarm"], "Không được bật đèn khi alarm_enabled=False")
        self.assertIn({"device": name, "id": 25, "data": False}, self.published("v1/gateway/rpc"))

        req_idx_before_reenable = len(self.esp.requests)
        self.rpc(name, 26, "set_alarm_enabled", True)
        self.assertTrue(self.node.get_alarm_enabled())
        self.assertTrue(self.esp.state["alarm"], "Bật lại alarm_enabled khi có set_alarm(True) chờ sẵn phải bật đèn ngay")
        self.assertTrue(
            any(
                path == "/alarm" and q.get("state") == "on"
                for path, q in self.esp.requests[req_idx_before_reenable:]
            ),
            "Phải tự gửi /alarm?state=on xuống ESP32 khi bật lại alarm_enabled",
        )

        # 5. Kiểm tra nhánh không có cảnh báo (_desired_alarm=False và anomaly=False): bật lại alarm_enabled giữ đèn tắt
        self.rpc(name, 27, "set_alarm", False)
        self.assertFalse(self.esp.state["alarm"])
        self.rpc(name, 28, "set_alarm_enabled", False)
        self.rpc(name, 29, "set_alarm_enabled", True)
        self.assertFalse(self.esp.state["alarm"], "Không có người/cảnh báo thì bật lại alarm_enabled phải giữ đèn tắt")

        # 6. Kiểm tra nhánh đang có người trước camera (anomaly=True trong _last_ai_raw, chưa có RPC mới):
        # tắt alarm_enabled -> đèn tắt & anomaly=0; bật lại alarm_enabled -> đèn bật ngay & khôi phục anomaly=1
        self.rpc(name, 30, "set_alarm_enabled", False)
        self.node.push_ai(people_count=2, anomaly=True, ai_enabled=True)
        self.assertTrue(wait_for(lambda: self.esp.state["people"] == 2))
        self.assertFalse(self.esp.state["anomaly"])
        self.assertFalse(self.esp.state["alarm"])

        self.rpc(name, 31, "set_alarm_enabled", True)
        self.assertTrue(self.esp.state["alarm"], "Đang có anomaly=1 trước camera thì bật alarm_enabled phải bật đèn ngay")
        self.assertTrue(wait_for(lambda: self.esp.state["anomaly"] is True))


class TestFirmwareLocalAlarm(TestESP32Node):
    """Lỗi cũ: firmware tự bật báo động khi people >= 2, kể cả khi chức năng báo động đang TẮT,
    và bật lại ngay sau khi người dùng tắt tại chỗ."""

    def test_disabled_alarm_is_not_triggered_by_people(self) -> None:
        self.node.register(self.esp.host)
        self.assertTrue(wait_for(lambda: self.node.is_online))
        self.node.set_alarm_enabled(False, sync_cloud=False)
        self.node.push_ai(3, True, True)
        self.assertTrue(wait_for(lambda: self.esp.state["people"] == 3))
        time.sleep(0.6)
        self.assertFalse(self.esp.state["alarm"], "Chức năng báo động TẮT thì ESP32 không được kêu")

    def test_user_ack_is_not_overridden_by_next_update(self) -> None:
        self.node.register(self.esp.host)
        self.assertTrue(wait_for(lambda: self.node.is_online))
        self.node.push_ai(2, True, True)
        self.assertTrue(wait_for(lambda: self.esp.state["alarm"]))
        # Người dùng bấm "Tắt báo động" trên web ESP32
        self.esp.state["alarm"] = False
        self.esp.state["ack_count"] += 1
        time.sleep(0.5)
        self.node.push_ai(2, True, True)   # chu kỳ AI kế tiếp, vẫn còn người
        time.sleep(0.6)
        self.assertFalse(self.esp.state["alarm"], "Không được bật lại báo động người dùng vừa tắt")


class TestESP32Mock(unittest.TestCase):
    def test_mock_mode(self) -> None:
        sent = []
        node = ESP32Node(mock=True, on_telemetry=sent.append)
        self.assertTrue(node.handle_rpc("set_alarm", "on"))
        self.assertTrue(node.handle_rpc("get_alarm", None))
        self.assertTrue(sent[-1]["alarm_on"])
        self.assertFalse(node.handle_rpc("set_alarm", {"value": False}))


if __name__ == "__main__":
    unittest.main()
