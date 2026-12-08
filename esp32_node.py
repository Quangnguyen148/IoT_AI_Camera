"""
esp32_node.py – Liên kết giữa IoT Gateway (PC) và Node ESP32 (YoloUNO) qua mạng LAN (HTTP)
==========================================================================================
Node ESP32 chạy Web Server riêng (firmware BTL_ESP32_Node, theo khung LAB4). Gateway:

  • Nhận đăng ký:  ESP32 gọi  GET http://<gateway>:8000/api/esp32/register?ip=...&name=...
                   khi vừa có Wi-Fi (semaphore "Internet sẵn sàng"), nhắc lại mỗi 60 s.
  • Hỏi vòng:      GET http://<esp32>/status?src=gateway  mỗi 5 s  (HTTP polling như LAB4)
                   -> đẩy telemetry {"alarm_on": bool} của thiết bị con ESP32_Node_01 lên CoreIOT.
  • Đẩy dữ liệu AI: GET http://<esp32>/update?people=2&anomaly=1&ai=1  để dashboard trên ESP32 hiển thị.
  • Phân phối lệnh: RPC set_alarm(true/false) từ CoreIOT -> GET http://<esp32>/alarm?state=on&src=gateway

Chạy thử độc lập:
    python esp32_node.py 192.168.1.77        # hỏi trạng thái, gõ on/off để bật/tắt báo động
    python esp32_node.py --mock
"""

from __future__ import annotations

import json
import logging
import threading
import time
import urllib.parse
import urllib.request
from typing import Callable

logger = logging.getLogger("ESP32Node")


def parse_bool(value: object) -> bool:
    """Chuẩn hoá tham số RPC (true/false, 1/0, "on"/"off", {"value": ...}) sang bool."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        v = value.strip().lower()
        if v in {"true", "1", "on", "yes", "active", "enabled"}:
            return True
        if v in {"false", "0", "off", "no", "inactive", "disabled"}:
            return False
    if isinstance(value, dict):
        for key in ("active", "value", "status", "enabled", "state", "on"):
            if key in value:
                return parse_bool(value[key])
    raise ValueError(f"Không chuyển được {value!r} sang boolean")


class ESP32Node:
    """Quản lý 1 node ESP32 trong mạng LAN: hỏi vòng trạng thái, chuyển lệnh, đẩy dữ liệu AI."""

    POLL_SEC = 5.0
    HTTP_TIMEOUT_SEC = 3.0
    OFFLINE_AFTER_FAILS = 2

    def __init__(
        self,
        host: str = "",
        device_name: str = "ESP32_Node_01",
        on_telemetry: Callable[[dict], None] | None = None,
        on_link_change: Callable[[bool], None] | None = None,
        on_alarm_enabled_change: Callable[[bool], None] | None = None,
        state_store=None,
        mock: bool = False,
        http_get: Callable[[str, float], dict] | None = None,
    ) -> None:
        self.device_name = device_name
        self._host = host.strip()
        self._on_telemetry = on_telemetry or (lambda values: None)
        self._on_link_change = on_link_change or (lambda online: None)
        self._on_alarm_enabled_change = on_alarm_enabled_change or (lambda enabled: None)
        self._store = state_store
        self._mock = mock
        self._http_get = http_get or self._default_http_get

        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None
        self._online = False
        self._fails = 0
        self._alarm_enabled = True
        self._alarm_on = False
        self._desired_alarm: bool = False
        self._ack_count: int | None = None
        self._last_ai_raw: dict | None = None
        self._pending_ai: dict | None = None

    # ── Vòng đời ─────────────────────────────────────────────────────────
    def start(self) -> None:
        self._update_store(
            enabled=True,
            host="MOCK" if self._mock else self._host,
            web_url=self.web_url,
            message="Chưa kết nối",
            alarm_enabled=self.get_alarm_enabled(),
        )
        self._thread = threading.Thread(target=self._loop, name="ESP32-Node", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
        self._set_online(False, "Đã dừng")

    # ── Thông tin ────────────────────────────────────────────────────────
    @property
    def host(self) -> str:
        with self._lock:
            return self._host

    @property
    def web_url(self) -> str:
        host = self.host
        return f"http://{host}/" if host and host != "MOCK" else ""

    @property
    def is_online(self) -> bool:
        with self._lock:
            return self._online

    def get_alarm(self) -> bool:
        with self._lock:
            return self._alarm_on

    def get_alarm_enabled(self) -> bool:
        with self._lock:
            return self._alarm_enabled

    def set_alarm_enabled(self, enabled: bool, sync_cloud: bool = True) -> bool:
        """Bật/tắt chức năng báo động ở tầng Gateway.

        - Khi chuyển sang False: tắt đèn ngay lập tức và đẩy lại /update với anomaly=0.
        - Khi chuyển sang True: nếu đang có cảnh báo hoạt động (_desired_alarm hoặc anomaly=1), bật đèn ngay.
        """
        new_enabled = bool(enabled)
        with self._lock:
            current_enabled = self._alarm_enabled
            if new_enabled == current_enabled:
                logger.debug("Trạng thái alarm_enabled của %s không đổi (%s) – bỏ qua.", self.device_name, new_enabled)
                return current_enabled
            self._alarm_enabled = new_enabled
            should_alarm = self._desired_alarm or bool((self._last_ai_raw or {}).get("anomaly", 0))
            has_raw_ai = self._last_ai_raw is not None
            if has_raw_ai:
                self._pending_ai = dict(self._last_ai_raw)

        self._update_store(alarm_enabled=new_enabled)
        logger.info(
            "Chức năng báo động %s -> %s",
            self.device_name,
            "BẬT (ENABLED)" if new_enabled else "TẮT (DISABLED)",
        )

        if not new_enabled:
            if self._mock or self.host:
                self.set_alarm(False, update_desired=False)
            if has_raw_ai:
                self._wake.set()
        else:
            if should_alarm and (self._mock or self.host):
                self.set_alarm(True, update_desired=False)
            if has_raw_ai:
                self._wake.set()

        if sync_cloud:
            try:
                self._on_alarm_enabled_change(new_enabled)
            except Exception as exc:
                logger.error("Lỗi đồng bộ alarm_enabled lên Cloud: %s", exc)

        return self.get_alarm_enabled()

    # ── ESP32 đăng ký (gọi từ web_server /api/esp32/register) ─────────────
    def register(self, ip: str, name: str | None = None) -> bool:
        """Cập nhật IP của node. Trả về True nếu IP thay đổi."""
        ip = ip.strip()
        if name and name != self.device_name:
            logger.warning(
                "ESP32 đăng ký với tên '%s' khác cấu hình '%s' – vẫn dùng '%s'",
                name,
                self.device_name,
                self.device_name,
            )
        with self._lock:
            changed = ip != self._host
            self._host = ip
            self._fails = 0
        if changed:
            logger.info("ESP32 %s đăng ký tại IP %s", self.device_name, ip)
            self._update_store(host=ip, web_url=self.web_url)
        self._wake.set()   # hỏi trạng thái ngay
        return changed

    # ── RPC từ CoreIOT (qua mqtt_gateway) ────────────────────────────────
    def handle_rpc(self, method: str, params: object) -> bool:
        if method == "set_alarm":
            return self.set_alarm(parse_bool(params))
        if method == "get_alarm":
            return self.get_alarm()
        if method == "set_alarm_enabled":
            return self.set_alarm_enabled(parse_bool(params), sync_cloud=True)
        if method == "get_alarm_enabled":
            return self.get_alarm_enabled()
        logger.warning("RPC không hỗ trợ cho %s: %s", self.device_name, method)
        return self.get_alarm()

    def set_alarm(self, on: bool, *, update_desired: bool = True) -> bool:
        """Gửi lệnh bật/tắt báo động xuống ESP32 (luôn ghi nhận _desired_alarm, chặn bật khi alarm_enabled=False)."""
        on = bool(on)
        with self._lock:
            if update_desired:
                self._desired_alarm = on
            alarm_enabled = self._alarm_enabled

        if on and not alarm_enabled:
            logger.info(
                "Chặn lệnh bật báo động cho %s vì chức năng báo động đang TẮT (alarm_enabled=False).",
                self.device_name,
            )
            return self.get_alarm()

        if self._mock:
            self._apply_status({"alarm": on, "ack_count": self._ack_count or 0})
            logger.info("[MOCK] Báo động ESP32 -> %s", "BẬT" if on else "TẮT")
            return on

        if not self.host:
            if on:
                logger.warning("Không gửi được lệnh báo động tới ESP32 (chưa có IP)")
            return self.get_alarm()

        status = self._request("/alarm", {"state": "on" if on else "off", "src": "gateway"})
        if status is None:
            logger.warning("Không gửi được lệnh báo động tới ESP32 (%s)", self.host)
            return self.get_alarm()
        self._apply_status(status)
        return self.get_alarm()

    # ── Dữ liệu AI để ESP32 hiển thị ─────────────────────────────────────
    def push_ai(
        self,
        people_count: int,
        anomaly: bool,
        ai_enabled: bool,
        conf: float | None = None,
        qframes: int | None = None,
        window: float | None = None,
    ) -> None:
        """Lưu bản sao thô kết quả & ngưỡng AI; luồng nền sẽ kiểm tra alarm_enabled khi đẩy /update."""
        raw_payload: dict[str, int | float] = {
            "people": int(people_count),
            "anomaly": 1 if anomaly else 0,
            "ai": 1 if ai_enabled else 0,
        }
        if conf is not None:
            raw_payload["conf"] = round(float(conf), 4)
        if qframes is not None:
            raw_payload["qframes"] = int(qframes)
        if window is not None:
            raw_payload["window"] = round(float(window), 2)
        with self._lock:
            self._last_ai_raw = dict(raw_payload)
            self._pending_ai = dict(raw_payload)
        self._wake.set()

    # ── Luồng nền ────────────────────────────────────────────────────────
    def _loop(self) -> None:
        if self._mock:
            self._set_online(True, "MOCK – giả lập ESP32")
        while not self._stop.is_set():
            self._wake.clear()
            if not self._mock:
                self._poll_once()
            else:
                self._emit()
            self._wake.wait(self.POLL_SEC)

    def _poll_once(self) -> None:
        if not self.host:
            return
        with self._lock:
            ai_raw, self._pending_ai = self._pending_ai, None
            alarm_enabled = self._alarm_enabled
        if ai_raw is not None:
            send_ai = dict(ai_raw)
            raw_anomaly = bool(send_ai.get("anomaly", 0))
            send_ai["anomaly"] = 1 if (raw_anomaly and alarm_enabled) else 0
            status = self._request("/update", send_ai)
        else:
            status = self._request("/status", {"src": "gateway"})
        if status is None:
            with self._lock:
                self._fails += 1
                fails = self._fails
                if ai_raw is not None and self._pending_ai is None:
                    self._pending_ai = ai_raw   # giữ bản thô để gửi lại lần sau
            if fails >= self.OFFLINE_AFTER_FAILS:
                self._set_online(False, "Chưa kết nối")
            return
        with self._lock:
            self._fails = 0
            prev_ack = self._ack_count
            desired_alarm = self._desired_alarm
        self._set_online(True, "Đã kết nối")
        ack_val = status.get("ack_count")
        user_acked = prev_ack is not None and isinstance(ack_val, int) and ack_val > prev_ack
        if not self.get_alarm_enabled() and bool(status.get("alarm", False)):
            off_status = self._request("/alarm", {"state": "off", "src": "gateway"})
            if off_status is not None:
                status = off_status
        elif (
            ai_raw is not None
            and self.get_alarm_enabled()
            and desired_alarm
            and not bool(status.get("alarm", False))
            and not user_acked
        ):
            on_status = self._request("/alarm", {"state": "on", "src": "gateway"})
            if on_status is not None:
                status = on_status
        self._apply_status(status)

    def _apply_status(self, status: dict) -> None:
        alarm = bool(status.get("alarm", False))
        ack = status.get("ack_count")
        acked = False
        with self._lock:
            self._alarm_on = alarm
            if isinstance(ack, int):
                if self._ack_count is not None and ack > self._ack_count:
                    acked = True
                    self._desired_alarm = False
                self._ack_count = ack
        values = {"alarm_on": alarm}
        if acked:
            values["alarm_ack"] = True
            logger.info("Người dùng đã tắt báo động trên dashboard của ESP32")
        self._update_store(alarm_on=alarm)
        try:
            self._on_telemetry(values)
        except Exception as exc:
            logger.error("Lỗi đẩy telemetry ESP32: %s", exc)

    def _emit(self) -> None:
        self._apply_status({"alarm": self.get_alarm(), "ack_count": self._ack_count or 0})

    # ── HTTP ─────────────────────────────────────────────────────────────
    def _request(self, path: str, params: dict) -> dict | None:
        host = self.host
        if not host:
            return None
        url = f"http://{host}{path}?{urllib.parse.urlencode(params)}"
        try:
            return self._http_get(url, self.HTTP_TIMEOUT_SEC)
        except Exception as exc:
            logger.debug("HTTP %s lỗi: %s", url, exc)
            return None

    @staticmethod
    def _default_http_get(url: str, timeout: float) -> dict:
        with urllib.request.urlopen(url, timeout=timeout) as res:
            return json.loads(res.read().decode("utf-8"))

    # ── Tiện ích ─────────────────────────────────────────────────────────
    def _set_online(self, online: bool, message: str) -> None:
        with self._lock:
            changed = online != self._online
            self._online = online
        self._update_store(connected=online, message=message)
        if changed:
            logger.info("ESP32 %s -> %s", self.device_name, "ONLINE" if online else "OFFLINE")
            try:
                self._on_link_change(online)
            except Exception as exc:
                logger.error("Lỗi on_link_change: %s", exc)

    def _update_store(self, **fields) -> None:
        if self._store is not None:
            self._store.update_esp32(**fields)


if __name__ == "__main__":
    import argparse
    import sys

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s | %(message)s")

    ap = argparse.ArgumentParser(description="Thử liên lạc với Node ESP32 qua LAN")
    ap.add_argument("host", nargs="?", default="", help="IP của ESP32 (xem Serial Monitor: STA IP address)")
    ap.add_argument("--mock", action="store_true")
    args = ap.parse_args()
    if not args.host and not args.mock:
        ap.error("Cần IP của ESP32 hoặc --mock")

    node = ESP32Node(
        args.host,
        mock=args.mock,
        on_telemetry=lambda v: print("⇡", json.dumps(v, ensure_ascii=False)),
        on_link_change=lambda ok: print("● ONLINE" if ok else "○ OFFLINE"),
    )
    node.start()
    print("Gõ 'on' / 'off' + Enter để bật/tắt báo động, Ctrl+C để thoát.")
    try:
        while True:
            cmd = input().strip().lower()
            if cmd in ("on", "off"):
                print("Báo động:", node.set_alarm(cmd == "on"))
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        node.stop()
