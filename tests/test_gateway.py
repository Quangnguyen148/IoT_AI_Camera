"""
test_gateway.py – Kiểm thử tự động hợp đồng dữ liệu CoreIOT, RPC và Local Webserver
Chạy:
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

# Đảm bảo import từ thư mục gốc hoạt động bình thường khi chạy từ bất kỳ thư mục nào
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from fastapi.testclient import TestClient
    from web_server import create_web_app
    HAS_FASTAPI = True
except ImportError:
    TestClient = None  # type: ignore
    create_web_app = None  # type: ignore
    HAS_FASTAPI = False

from config import ConfigManager, GatewayConfig
from mqtt_gateway import CoreIOTGatewayClient
from state_store import StateStore


class TestIoTGatewayMember2(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db_path = Path(self.tmp_dir.name) / "test_state.db"
        self.cfg_path = Path(self.tmp_dir.name) / "test_config.json"

        self.store = StateStore(db_path=self.db_path)
        self.cfg_mgr = ConfigManager(json_path=self.cfg_path)
        self.ai_state = True

        def set_ai(val: bool) -> None:
            self.ai_state = bool(val)
            self.store.set_ai_active(self.ai_state)

        def get_ai() -> bool:
            return self.ai_state

        self.set_ai = set_ai
        self.get_ai = get_ai
        self.gateway = CoreIOTGatewayClient(
            config=self.cfg_mgr.get(),
            state_store=self.store,
            on_set_ai_status=self.set_ai,
            on_get_ai_status=self.get_ai,
        )

    def tearDown(self) -> None:
        import gc
        gc.collect()
        try:
            self.tmp_dir.cleanup()
        except Exception:
            pass

    def test_telemetry_contract_format(self) -> None:
        """Kiểm tra JSON đóng gói khớp tuyệt đối cấu trúc CoreIOT Gateway API."""
        ai_out = {
            "people_count": 2,
            "anomaly_detected": True,
            "llm_alert": "Cảnh báo: Có 2 người lạ xuất hiện trong phòng.",
        }
        values, envelope = self.gateway.build_gateway_telemetry(ai_out)

        self.assertIn("Camera_AI_01", envelope)
        self.assertEqual(len(envelope["Camera_AI_01"]), 1)
        record = envelope["Camera_AI_01"][0]
        self.assertIsInstance(record["ts"], int)
        self.assertGreater(record["ts"], 1_700_000_000_000)
        self.assertEqual(record["values"], values)
        self.assertEqual(record["values"]["people_count"], 2)
        self.assertTrue(record["values"]["anomaly_detected"])

    def test_connect_payload_device_type(self) -> None:
        """Kiểm tra bản tin v1/gateway/connect gửi kèm type: Camera_AI để CoreIOT tự gán profile."""
        mock_client = MagicMock()
        self.gateway._handle_connect(mock_client, None, {}, 0)
        expected_payload = json.dumps({"device": "Camera_AI_01", "type": "Camera_AI"}, ensure_ascii=False)
        mock_client.publish.assert_any_call("v1/gateway/connect", expected_payload, qos=1)

    def test_rpc_set_and_get_ai_status(self) -> None:
        """Kiểm tra luồng RPC set_ai_status và get_ai_status phản hồi boolean đúng topic."""
        mock_client = MagicMock()

        # 1. Gửi lệnh tắt AI (set_ai_status = false)
        msg_off = MagicMock()
        msg_off.topic = "v1/gateway/rpc"
        msg_off.payload = json.dumps(
            {"device": "Camera_AI_01", "data": {"id": 101, "method": "set_ai_status", "params": False}}
        ).encode("utf-8")

        self.gateway._handle_message(mock_client, None, msg_off)
        self.assertFalse(self.ai_state)
        mock_client.publish.assert_any_call("v1/gateway/rpc/response/101", "false", qos=1)

        # 2. Gửi lệnh hỏi trạng thái ban đầu (get_ai_status)
        msg_get = MagicMock()
        msg_get.topic = "v1/gateway/rpc"
        msg_get.payload = json.dumps(
            {"device": "Camera_AI_01", "data": {"id": 102, "method": "get_ai_status", "params": None}}
        ).encode("utf-8")

        self.gateway._handle_message(mock_client, None, msg_get)
        mock_client.publish.assert_any_call("v1/gateway/rpc/response/102", "false", qos=1)

    def test_publish_ai_status_two_way_sync(self) -> None:
        """Kiểm tra đồng bộ trạng thái AI lên CoreIOT Cloud qua Client Attributes và Telemetry."""
        mock_client = MagicMock()
        self.gateway._client = mock_client
        self.gateway._connected = True

        # Gọi đồng bộ trạng thái AI = True
        self.gateway.publish_ai_status(True)
        expected_attr = json.dumps({"Camera_AI_01": {"ai_active": True, "ai_status": True}}, ensure_ascii=False)
        mock_client.publish.assert_any_call("v1/gateway/attributes", expected_attr, qos=1)

        # Gọi đồng bộ trạng thái AI = False
        self.gateway.publish_ai_status(False)
        expected_attr_off = json.dumps({"Camera_AI_01": {"ai_active": False, "ai_status": False}}, ensure_ascii=False)
        mock_client.publish.assert_any_call("v1/gateway/attributes", expected_attr_off, qos=1)

    def test_direct_device_rpc_and_resilience(self) -> None:
        """Kiểm tra RPC gửi trực tiếp tới Gateway (v1/devices/me/rpc/request/+) và khả năng chống crash khi gặp echo."""
        mock_client = MagicMock()

        # 1. Direct device RPC: v1/devices/me/rpc/request/201
        msg_direct = MagicMock()
        msg_direct.topic = "v1/devices/me/rpc/request/201"
        msg_direct.payload = json.dumps({"method": "set_ai_status", "params": {"value": True}}).encode("utf-8")

        self.gateway._handle_message(mock_client, None, msg_direct)
        self.assertTrue(self.ai_state)
        mock_client.publish.assert_any_call("v1/devices/me/rpc/response/201", "true", qos=1)

        # 2. Bản tin echo phản hồi trên v1/gateway/rpc (data là boolean, không có method)
        msg_echo = MagicMock()
        msg_echo.topic = "v1/gateway/rpc"
        msg_echo.payload = json.dumps({"device": "Camera_AI_01", "id": 101, "data": True}).encode("utf-8")

        # Không được gây ra lỗi AttributeError hoặc exception
        try:
            self.gateway._handle_message(mock_client, None, msg_echo)
        except Exception as exc:
            self.fail(f"_handle_message không xử lý an toàn bản tin echo: {exc}")

    def test_reload_config_no_deadlock(self) -> None:
        """Kiểm tra reload cấu hình không bị deadlock ngay cả khi MQTT đang kết nối."""
        mock_client = MagicMock()
        self.gateway._client = mock_client
        self.gateway._connected = True

        # 1. Cập nhật chỉ cấu hình AI (không đổi MQTT) -> không cần reconnect
        cfg_ai_only = self.cfg_mgr.get()
        cfg_ai_only.conf_threshold = 0.85
        self.gateway.reload(cfg_ai_only)
        # client cũ vẫn được giữ nguyên
        self.assertEqual(self.gateway._client, mock_client)

        # 2. Cập nhật cấu hình MQTT -> reload an toàn, không block
        cfg_mqtt = self.cfg_mgr.get()
        cfg_mqtt.coreiot_host = "new.broker.io"
        self.gateway.reload(cfg_mqtt)
        # Hàm phải trả về ngay lập tức, không gây treo lock
        self.assertEqual(self.gateway._config.coreiot_host, "new.broker.io")

    def test_publish_ai_status_suppresses_duplicate_echo(self) -> None:
        """Kiểm tra publish_ai_status tự động chặn phát trùng lặp (chống echo loop)."""
        mock_client = MagicMock()
        self.gateway._client = mock_client
        self.gateway._connected = True

        # Lần 1: publish True -> gọi MQTT client.publish
        self.gateway.publish_ai_status(True)
        call_count_1 = mock_client.publish.call_count

        # Lần 2: tiếp tục publish True -> phải bị chặn (không tăng call_count)
        self.gateway.publish_ai_status(True)
        self.assertEqual(mock_client.publish.call_count, call_count_1)

        # Lần 3: publish False -> trạng thái thay đổi, phải gọi MQTT client.publish
        self.gateway.publish_ai_status(False)
        self.assertGreater(mock_client.publish.call_count, call_count_1)

    def test_telemetry_reads_realtime_ai_status(self) -> None:
        """Kiểm tra Telemetry luôn đọc trạng thái AI thời gian thực, không bị đè giá trị cũ."""
        self.ai_state = False
        _, envelope = self.gateway.build_gateway_telemetry({
            "people_count": 0,
            "anomaly_detected": False,
            "llm_alert": "",
            "ai_active": True,  # Dữ liệu cũ trong payload
        })
        self.assertFalse(envelope["Camera_AI_01"][0]["values"]["ai_active"])

    def test_esp32_host_not_stuck_on_stale_hotspot_ip(self) -> None:
        """Kiểm tra khi ESP32_HOST để trống, ConfigManager không nạp lại IP tĩnh cũ từ gateway_config.json."""
        import os
        old_env = os.environ.pop("ESP32_HOST", None)
        try:
            self.cfg_path.write_text(json.dumps({"esp32_host": "172.20.10.2"}), encoding="utf-8")
            fresh_mgr = ConfigManager(json_path=self.cfg_path)
            self.assertEqual(fresh_mgr.get().esp32_host, "")
        finally:
            if old_env is not None:
                os.environ["ESP32_HOST"] = old_env

    @unittest.skipUnless(HAS_FASTAPI, "Cần cài đặt fastapi và httpx để kiểm thử Webserver")
    def test_webserver_endpoints_and_config_reload(self) -> None:
        """Kiểm tra Local Webserver: API status, toggle AI idempotent, ESP32 APIs và lưu cấu hình HTML."""
        esp32_registered: list[tuple[str, str | None]] = []
        esp32_alarm = {"on": False, "enabled": True}

        def reg_fn(ip: str, name: str | None = None) -> None:
            esp32_registered.append((ip, name))

        def alarm_fn(on: bool) -> bool:
            if on and not esp32_alarm["enabled"]:
                return esp32_alarm["on"]
            esp32_alarm["on"] = bool(on)
            self.store.update_esp32(alarm_on=esp32_alarm["on"])
            return esp32_alarm["on"]

        def set_alarm_enabled_fn(en: bool) -> bool:
            en_bool = bool(en)
            esp32_alarm["enabled"] = en_bool
            self.store.update_esp32(alarm_enabled=en_bool)
            if not en_bool and esp32_alarm["on"]:
                alarm_fn(False)
            return esp32_alarm["enabled"]

        def get_alarm_enabled_fn() -> bool:
            return esp32_alarm["enabled"]

        app = create_web_app(
            config_manager=self.cfg_mgr,
            state_store=self.store,
            get_frame_fn=lambda: None,
            set_ai_status_fn=self.set_ai,
            get_ai_status_fn=self.get_ai,
            esp32_register_fn=reg_fn,
            esp32_alarm_fn=alarm_fn,
            esp32_set_alarm_enabled_fn=set_alarm_enabled_fn,
            esp32_get_alarm_enabled_fn=get_alarm_enabled_fn,
        )
        client = TestClient(app)

        # Kiểm tra trang chủ HTML (bao gồm badge #alarm-pill và nút bật/tắt chức năng báo động)
        home_res = client.get("/")
        self.assertEqual(home_res.status_code, 200)
        self.assertIn("Edge Gateway – Local Webserver", home_res.text)
        self.assertIn('id="alarm-pill"', home_res.text)
        self.assertIn("toggleAlarmEnabled()", home_res.text)
        self.assertIn("/api/esp32/alarm_enabled", home_res.text)

        # Kiểm tra API bật/tắt AI với payload {"active": False}
        toggle_res1 = client.post("/api/ai/toggle", json={"active": False})
        self.assertEqual(toggle_res1.status_code, 200)
        self.assertFalse(toggle_res1.json()["ai_active"])
        self.assertFalse(self.ai_state)

        # Kiểm tra tính Idempotent: gọi lại {"active": False} vẫn giữ nguyên False
        toggle_res2 = client.post("/api/ai/toggle", json={"active": False})
        self.assertEqual(toggle_res2.status_code, 200)
        self.assertFalse(toggle_res2.json()["ai_active"])
        self.assertFalse(self.ai_state)

        # Kiểm tra bật lại với {"active": True}
        toggle_res3 = client.post("/api/ai/toggle", json={"active": True})
        self.assertEqual(toggle_res3.status_code, 200)
        self.assertTrue(toggle_res3.json()["ai_active"])
        self.assertTrue(self.ai_state)

        # Kiểm tra blind toggle (không truyền payload)
        toggle_res4 = client.post("/api/ai/toggle", json={})
        self.assertEqual(toggle_res4.status_code, 200)
        self.assertFalse(toggle_res4.json()["ai_active"])
        self.assertFalse(self.ai_state)

        # Kiểm tra API đăng ký & báo động Node ESP32 (idempotent)
        reg_res = client.get("/api/esp32/register", params={"ip": "192.168.1.77", "name": "ESP32_Node_01"})
        self.assertEqual(reg_res.status_code, 200)
        self.assertEqual(esp32_registered, [("192.168.1.77", "ESP32_Node_01")])

        al_res1 = client.post("/api/esp32/alarm", json={"active": True})
        self.assertEqual(al_res1.status_code, 200)
        self.assertTrue(al_res1.json()["alarm_on"])

        # Tắt chức năng báo động qua POST /api/esp32/alarm_enabled -> tắt luôn đèn đang bật & ghi rpc_logs
        en_off1 = client.post("/api/esp32/alarm_enabled", json={"enabled": False})
        self.assertEqual(en_off1.status_code, 200)
        self.assertEqual(en_off1.json(), {"ok": True, "alarm_enabled": False, "alarm_on": False})

        # Gọi lặp idempotent {"enabled": False} -> không sinh thêm bản ghi thừa trong rpc_logs
        logs_after_off1 = len(self.store.get_recent_rpcs())
        en_off2 = client.post("/api/esp32/alarm_enabled", json={"enabled": False})
        self.assertEqual(en_off2.status_code, 200)
        self.assertFalse(en_off2.json()["alarm_enabled"])
        self.assertEqual(len(self.store.get_recent_rpcs()), logs_after_off1)

        # Bật lại chức năng báo động
        en_on = client.post("/api/esp32/alarm_enabled", json={"enabled": True})
        self.assertEqual(en_on.status_code, 200)
        self.assertTrue(en_on.json()["alarm_enabled"])

        # Kiểm tra cả 2 nút Local UI đều đã ghi nhận đầy đủ vào bảng rpc_logs
        local_logs = self.store.get_recent_rpcs()
        local_methods = [r["method"] for r in local_logs]
        self.assertIn("set_ai_status (Local)", local_methods)
        self.assertIn("set_alarm_enabled (Local)", local_methods)
        self.assertTrue(all(r["request_id"] == "LOCAL" for r in local_logs))

        # Kiểm tra lưu cấu hình qua form HTML
        cfg_res = client.post(
            "/config",
            data={
                "coreiot_host": "demo.coreiot.io",
                "coreiot_port": "1883",
                "gateway_access_token": "TEST_TOKEN_123",
                "gemini_api_key": "FAKE_GEMINI_SECRET_KEY",
                "conf_threshold": "0.75",
                "quarantine_frames": "20",
                "causal_window_sec": "5.0",
            },
            follow_redirects=False,
        )
        self.assertEqual(cfg_res.status_code, 303)
        updated = self.cfg_mgr.get()
        self.assertEqual(updated.coreiot_host, "demo.coreiot.io")
        self.assertEqual(updated.gateway_access_token, "TEST_TOKEN_123")
        self.assertEqual(updated.conf_threshold, 0.75)

        # Kiểm tra POST /api/ai/config (được gọi từ ESP32 Webserver) & không reload MQTT
        mock_mqtt = MagicMock()
        self.gateway._config = self.cfg_mgr.get()
        self.gateway._client = mock_mqtt
        self.gateway._connected = True
        self.cfg_mgr.register_listener(self.gateway.reload)

        ai_cfg_ok = client.post(
            "/api/ai/config",
            json={
                "conf_threshold": 0.82,
                "quarantine_frames": 240,
                "causal_window_sec": 12.5,
            },
        )
        self.assertEqual(ai_cfg_ok.status_code, 200)
        self.assertEqual(
            ai_cfg_ok.json(),
            {
                "ok": True,
                "conf_threshold": 0.82,
                "quarantine_frames": 240,
                "causal_window_sec": 12.5,
            },
        )
        self.assertEqual(self.gateway._client, mock_mqtt, "Đổi ngưỡng AI không được phép ngắt kết nối MQTT")

        # Kiểm tra GET /api/status trả về đủ 3 trường ở top-level và KHÔNG lộ token/API key
        st_res = client.get("/api/status")
        self.assertEqual(st_res.status_code, 200)
        st_body = st_res.json()
        self.assertEqual(st_body["conf_threshold"], 0.82)
        self.assertEqual(st_body["quarantine_frames"], 240)
        self.assertEqual(st_body["causal_window_sec"], 12.5)
        raw_status = json.dumps(st_body)
        self.assertNotIn("TEST_TOKEN_123", raw_status)
        self.assertNotIn("FAKE_GEMINI_SECRET_KEY", raw_status)

        # Kiểm tra validate lỗi trả về HTTP 400 cho POST /api/ai/config
        for bad_payload in (
            {"conf_threshold": 0.01, "quarantine_frames": 15, "causal_window_sec": 5.0},
            {"conf_threshold": 1.2, "quarantine_frames": 15, "causal_window_sec": 5.0},
            {"conf_threshold": 0.6, "quarantine_frames": 0, "causal_window_sec": 5.0},
            {"conf_threshold": 0.6, "quarantine_frames": 301, "causal_window_sec": 5.0},
            {"conf_threshold": 0.6, "quarantine_frames": 15.5, "causal_window_sec": 5.0},
            {"conf_threshold": 0.6, "quarantine_frames": 15, "causal_window_sec": 0.5},
            {"conf_threshold": 0.6, "quarantine_frames": 15, "causal_window_sec": 65.0},
            {"conf_threshold": True, "quarantine_frames": 15, "causal_window_sec": 5.0},
            {"conf_threshold": 0.6},
        ):
            bad_res = client.post("/api/ai/config", json=bad_payload)
            self.assertEqual(bad_res.status_code, 400, f"Payload {bad_payload} phải bị chặn HTTP 400")
            self.assertFalse(bad_res.json().get("ok", True))


if __name__ == "__main__":
    unittest.main()