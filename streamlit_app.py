"""
streamlit_app.py – Thành phần T10: Giao diện giám sát & điều khiển trên Gateway local
=====================================================================================
Chạy độc lập:
    streamlit run streamlit_app.py
"""

from __future__ import annotations

import json
import os
import time

import pandas as pd
import requests
import streamlit as st

from state_store import StateStore

API_BASE_URL = os.getenv("GATEWAY_API_URL", "http://127.0.0.1:8000")

st.set_page_config(
    page_title="IoT Edge Gateway Dashboard (T10)",
    page_icon="🛡️",
    layout="wide",
)


@st.cache_resource
def get_fallback_store() -> StateStore:
    return StateStore()


@st.cache_data(ttl=1.5, show_spinner=False)
def fetch_status() -> tuple[dict, bool]:
    """Lấy trạng thái thời gian thực từ Gateway API; fallback sang SQLite nếu backend đang khởi động."""
    try:
        res = requests.get(f"{API_BASE_URL}/api/status", timeout=1.5)
        res.raise_for_status()
        return res.json(), True
    except Exception:
        snap = get_fallback_store().get_snapshot()
        snap["lan_url"] = API_BASE_URL
        snap["config"] = {}
        return snap, False


@st.cache_data(ttl=1.5, show_spinner=False)
def fetch_logs(limit: int = 150) -> tuple[list[dict], list[dict]]:
    try:
        res = requests.get(f"{API_BASE_URL}/api/logs", params={"limit": limit}, timeout=1.5)
        res.raise_for_status()
        data = res.json()
        return data.get("telemetry", []), data.get("rpcs", [])
    except Exception:
        store = get_fallback_store()
        return store.get_recent_telemetry(limit=limit), store.get_recent_rpcs(limit=50)


def clear_api_cache() -> None:
    fetch_status.clear()
    fetch_logs.clear()


def send_ai_toggle(target_status: bool) -> bool:
    """Gửi trạng thái AI tuyệt đối lên Gateway API (idempotent)."""
    try:
        res = requests.post(
            f"{API_BASE_URL}/api/ai/toggle",
            json={"active": target_status, "status": target_status},
            timeout=2.0,
        )
        res.raise_for_status()
        clear_api_cache()
        return True
    except Exception as exc:
        st.error(f"Không thể gửi lệnh tới Gateway ({API_BASE_URL}): {exc}")
        return False


def send_alarm_enabled(target_enabled: bool) -> bool:
    """Gửi trạng thái bật/tắt chức năng báo động ESP32 tuyệt đối lên Gateway API (idempotent)."""
    try:
        res = requests.post(
            f"{API_BASE_URL}/api/esp32/alarm_enabled",
            json={"enabled": target_enabled},
            timeout=4.0,
        )
        res.raise_for_status()
        clear_api_cache()
        return True
    except Exception as exc:
        st.error(f"Không gửi được lệnh điều khiển chức năng báo động tới Gateway: {exc}")
        return False


def on_ai_toggle_change() -> None:
    """Callback chỉ chạy khi người dùng thực sự click vào công tắc AI."""
    target_status = bool(st.session_state.ai_toggle)
    st.session_state.last_toggle_ts = time.time()
    send_ai_toggle(target_status)


def on_esp32_alarm_enabled_change() -> None:
    """Callback chỉ chạy khi người dùng thực sự click vào công tắc Kích hoạt chức năng báo động (ESP32)."""
    target_enabled = bool(st.session_state.esp32_alarm_enabled_toggle)
    st.session_state.last_alarm_enabled_ts = time.time()
    send_alarm_enabled(target_enabled)


# ── Khởi tạo dữ liệu lần tải trang đầu tiên ───────────────────────────────
initial_status, backend_online = fetch_status()
initial_ai_active = bool(initial_status.get("ai_active", True))
initial_esp32 = initial_status.get("esp32") or {}
initial_alarm_enabled = bool(initial_status.get("alarm_enabled", initial_esp32.get("alarm_enabled", True)))

if "ai_toggle" not in st.session_state:
    st.session_state.ai_toggle = initial_ai_active
if "last_toggle_ts" not in st.session_state:
    st.session_state.last_toggle_ts = 0.0

if "esp32_alarm_enabled_toggle" not in st.session_state:
    st.session_state.esp32_alarm_enabled_toggle = initial_alarm_enabled
if "last_alarm_enabled_ts" not in st.session_state:
    st.session_state.last_alarm_enabled_ts = 0.0

if "last_backend_online" not in st.session_state:
    st.session_state.last_backend_online = backend_online

init_now = time.time()
if init_now - st.session_state.last_toggle_ts > 3.0:
    st.session_state.ai_toggle = initial_ai_active
if init_now - st.session_state.last_alarm_enabled_ts > 3.0:
    st.session_state.esp32_alarm_enabled_toggle = initial_alarm_enabled

# ── Sidebar Điều khiển ───────────────────────────────────────────────────
with st.sidebar:
    st.header("Điều khiển Gateway")
    if backend_online:
        st.success("Gateway Service: ONLINE")
    else:
        st.warning("Gateway Service: OFFLINE (Hãy chạy `python gateway_main.py`)")

    st.divider()
    st.subheader("Module Edge AI (T09)")
    st.toggle(
        "Kích hoạt nhận diện & cảnh báo AI",
        key="ai_toggle",
        on_change=on_ai_toggle_change,
        disabled=not backend_online,
        help="Đồng bộ trực tiếp với VisionAgent và lệnh RPC set_ai_status từ CoreIOT.",
    )

    st.divider()
    auto_refresh = st.checkbox("Tự động cập nhật (mỗi 2 giây)", value=True)
    if st.button("Làm mới dữ liệu ngay", width="stretch"):
        clear_api_cache()
        st.rerun()

    st.divider()
    lan_url = initial_status.get("lan_url", API_BASE_URL)
    st.markdown(f"**Local Webserver (T07):** [{lan_url}]({lan_url})")
    cfg = initial_status.get("config", {})
    if cfg:
        st.caption(
            f"Gateway: `{cfg.get('gateway_name', 'BTL_PC_GATEWAY')}` | "
            f"Device: `{cfg.get('device_name', 'Camera_AI_01')}`\n\n"
            f"Quarantine: `conf > {cfg.get('conf_threshold', 0.6)}` × `{cfg.get('quarantine_frames', 15)} frames` | "
            f"Window: `{cfg.get('causal_window_sec', 5.0)}s`"
        )

run_interval: str | None = "2s" if auto_refresh else None

# ── Header cố định ───────────────────────────────────────────────────────
st.title("IoT Edge Gateway – Bảng Điều Khiển Giám Sát Cục Bộ (T10)")
st.caption("Giám sát số lượng người thời gian thực, log cảnh báo Gemini LLM và trạng thái đồng bộ CoreIOT Cloud.")


# ── Fragment 1: 4 Thẻ KPI + Trạng thái Node ESP32 + Cảnh báo LLM mới nhất ──
@st.fragment(run_every=run_interval)
def render_live_overview() -> None:
    status, live_online = fetch_status()

    ai_active = bool(status.get("ai_active", True))
    mqtt_connected = bool(status.get("mqtt_connected", False))
    latest_tel = status.get("latest_telemetry", {})
    people_count = int(latest_tel.get("people_count", 0))
    anomaly_detected = bool(latest_tel.get("anomaly_detected", False))
    llm_alert = str(latest_tel.get("llm_alert", ""))

    esp32 = status.get("esp32") or {}
    alarm_enabled = bool(status.get("alarm_enabled", esp32.get("alarm_enabled", True)))
    alarm_on = bool(status.get("alarm_on", esp32.get("alarm_on", False)))

    now_ts = time.time()
    # Chỉ rerun toàn trang khi trạng thái kết nối backend hoặc công tắc AI ở sidebar thay đổi từ bên ngoài
    if live_online != st.session_state.last_backend_online:
        st.session_state.last_backend_online = live_online
        st.rerun()
    if (now_ts - st.session_state.last_toggle_ts > 3.0) and (ai_active != st.session_state.ai_toggle):
        st.session_state.ai_toggle = ai_active
        st.rerun()
    if now_ts - st.session_state.last_alarm_enabled_ts > 3.0:
        st.session_state.esp32_alarm_enabled_toggle = alarm_enabled

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric(
            label="Số người trong khung hình",
            value=f"{people_count} người",
            delta="Phát hiện xâm nhập" if people_count > 0 else "Khu vực trống",
            delta_color="inverse" if people_count > 0 else "normal",
        )
    with col2:
        st.metric(
            label="Trạng thái Module AI",
            value="ĐANG HOẠT ĐỘNG" if ai_active else "TẠM DỪNG",
        )
    with col3:
        st.metric(
            label="Cờ An Ninh (Anomaly)",
            value="CẢNH BÁO" if anomaly_detected else "AN TOÀN",
        )
    with col4:
        st.metric(
            label="Kết nối CoreIOT MQTT",
            value="ONLINE" if mqtt_connected else "OFFLINE",
            delta=f"Đã gửi {status.get('total_published', 0)} bản tin",
        )

    # ── Node ESP32 (YoloUNO) trong mạng LAN ──────────────────────────────
    if esp32.get("enabled"):
        st.subheader("Node ESP32 (YoloUNO) – báo động tại chỗ")
        esp32_online = bool(esp32.get("connected", False))
        esp32_ip = str(esp32.get("host") or "").strip()
        has_valid_ip = bool(esp32_ip and esp32_ip.upper() != "MOCK")
        dynamic_web_url = str(esp32.get("web_url") or (f"http://{esp32_ip}/" if has_valid_ip else "")).strip()

        e1, e2, e3 = st.columns(3)
        with e1:
            st.metric(
                label="Kết nối LAN",
                value="ONLINE" if esp32_online else "OFFLINE",
                delta="Đã kết nối" if esp32_online else "Chưa kết nối",
                delta_color="off",
            )
            if esp32_online and has_valid_ip and dynamic_web_url:
                st.markdown(f"[Mở Web Server trên ESP32]({dynamic_web_url})")
        with e2:
            st.metric(
                label="Trạng thái đèn thực tế",
                value="ĐANG BÁO ĐỘNG" if alarm_on else "Bình thường",
                delta="Chức năng: ĐANG BẬT" if alarm_enabled else "Chức năng: ĐÃ TẮT",
                delta_color="off",
            )
        with e3:
            st.toggle(
                "Kích hoạt chức năng báo động (ESP32)",
                key="esp32_alarm_enabled_toggle",
                on_change=on_esp32_alarm_enabled_change,
                disabled=not live_online,
                help="Bật/tắt chức năng báo động ở tầng Gateway (đồng bộ với RPC set_alarm_enabled và ghi vào Nhật ký RPC).",
            )
            st.caption(f"Cập nhật: {esp32.get('last_update', '—')}")
        if alarm_on:
            st.error("🚨 ESP32 ĐANG BÁO ĐỘNG – tắt chức năng báo động tại đây, trên Web Server của ESP32 hoặc trên CoreIOT.")

    # ── Khung hiển thị cảnh báo LLM mới nhất ──────────────────────────────
    if anomaly_detected and llm_alert:
        st.error(f"**CẢNH BÁO TỪ TRỢ LÝ ẢO LLM:** {llm_alert}")
    elif not ai_active:
        st.info("Module AI đang tạm dừng theo lệnh điều khiển. Camera vẫn duy trì kết nối.")
    else:
        st.success("Hệ thống đang giám sát bình thường. Không phát hiện người trong khung hình.")


# ── Fragment 2: Biểu đồ biến động số người (tách rời khỏi luồng MJPEG) ─────
@st.fragment(run_every=run_interval)
def render_people_chart() -> None:
    telemetry_logs, _ = fetch_logs(limit=150)
    st.subheader("Biến động số lượng người theo thời gian")
    if telemetry_logs:
        df = pd.DataFrame(telemetry_logs).sort_values("id")
        chart_df = df.set_index("iso_time")[["people_count"]]
        st.area_chart(chart_df, height=320)
    else:
        st.info("Chưa có dữ liệu lịch sử. Đợi chu kỳ Causal Window 5 giây đầu tiên...")


# ── Fragment 3: Nhật ký cảnh báo Gemini LLM ───────────────────────────────
@st.fragment(run_every=run_interval)
def render_llm_logs_tab() -> None:
    telemetry_logs, _ = fetch_logs(limit=150)
    st.subheader("Nhật ký nhận xét & cảnh báo từ Gemini LLM (N01)")
    only_alerts = st.checkbox(
        "Chỉ hiển thị các bản tin có phát hiện người / cảnh báo",
        value=True,
        key="only_alerts_filter",
    )

    filtered_logs = [
        item for item in telemetry_logs if (not only_alerts or item["people_count"] > 0 or item["llm_alert"])
    ]

    if filtered_logs:
        for item in filtered_logs[:25]:
            ts_label = item["iso_time"]
            cnt = item["people_count"]
            msg = item["llm_alert"] or "(Không có cảnh báo)"
            cloud_badge = "Đã đồng bộ CoreIOT" if item["sent_to_cloud"] else "Lưu cục bộ (Offline)"
            if cnt > 0:
                st.warning(f"**[{ts_label}]** | Số người: **{cnt}** | *{cloud_badge}*\n\n> {msg}")
            else:
                st.write(f"**[{ts_label}]** | Số người: **0** | *{cloud_badge}* — {msg}")
    else:
        st.info("Chưa có bản ghi cảnh báo nào từ LLM.")


# ── Fragment 4: Payload JSON & Lịch sử RPC ────────────────────────────────
@st.fragment(run_every=run_interval)
def render_protocol_tab() -> None:
    status, _ = fetch_status()
    _, rpc_logs = fetch_logs(limit=150)
    c_json, c_rpc = st.columns(2)
    with c_json:
        st.subheader("Payload Telemetry mới nhất (v1/gateway/telemetry)")
        latest_json = status.get("latest_gateway_json") or {}
        if latest_json:
            st.code(json.dumps(latest_json, ensure_ascii=False, indent=2), language="json")
        else:
            st.info("Chưa có gói tin nào được đóng gói.")

    with c_rpc:
        st.subheader("Nhật ký lệnh điều khiển RPC (v1/gateway/rpc)")
        if rpc_logs:
            st.dataframe(pd.DataFrame(rpc_logs), width="stretch", hide_index=True)
        else:
            st.info("Chưa nhận lệnh RPC nào từ CoreIOT Dashboard.")


render_live_overview()

# ── Các Tab Chi Tiết (Cố định DOM, không bị rerun toàn trang) ─────────────
tab_monitor, tab_llm, tab_protocol = st.tabs(
    ["Biểu đồ & Camera Trực Tiếp", "Log Lịch Sử Cảnh Báo LLM", "Gói Tin JSON & Lịch Sử RPC"]
)

with tab_monitor:
    left_col, right_col = st.columns([1.3, 1.0])
    with left_col:
        render_people_chart()

    with right_col:
        # Khung MJPEG đặt NGOÀI @st.fragment để luồng video giữ cố định, không bao giờ nháy/ghosting
        st.subheader("Luồng Video Webcam Trực Tiếp (T07)")
        if backend_online:
            st.markdown(
                f'<img src="{API_BASE_URL}/video_feed" style="width:100%; border-radius:10px; border:1px solid #334155;" />',
                unsafe_allow_html=True,
            )
        else:
            st.info("Bật `gateway_main.py` để xem luồng video trực tiếp.")

with tab_llm:
    render_llm_logs_tab()

with tab_protocol:
    render_protocol_tab()
