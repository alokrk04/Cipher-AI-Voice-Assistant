from services.system_info import _parse_battery, _parse_wifi_summary


def test_parse_battery_discharging():
    raw = "Now drawing from 'Battery Power'\n -InternalBattery-0 (id=123)\t85%; discharging; 4:12 remaining present: true"
    info = _parse_battery(raw)
    assert info == {
        "present": True,
        "charging": False,
        "percent": 85,
        "remaining": "4:12",
    }


def test_parse_battery_charging_on_ac():
    raw = "Now drawing from 'AC Power'\n -InternalBattery-0 (id=123)\t42%; charging; 1:05 remaining present: true"
    info = _parse_battery(raw)
    assert info["present"] is True
    assert info["charging"] is True
    assert info["percent"] == 42
    assert info["remaining"] == "1:05"


def test_parse_battery_charged_without_estimate():
    raw = "Now drawing from 'AC Power'\n -InternalBattery-0 (id=123)\t100%; charged; no estimate remaining present: true"
    info = _parse_battery(raw)
    assert info["present"] is True
    assert info["percent"] == 100
    assert info["remaining"] == "unknown"


def test_parse_battery_without_battery():
    assert _parse_battery("Now drawing from 'AC Power'")["present"] is False


def test_parse_wifi_summary_connected():
    raw = """Current Network Information:
    SSID : Home Network
    RSSI : -54
    Channel : 36
"""
    assert _parse_wifi_summary(raw) == {
        "ssid": "Home Network",
        "signal": -54,
        "connected": True,
    }


def test_parse_wifi_summary_disconnected():
    assert _parse_wifi_summary("") == {
        "ssid": None,
        "signal": None,
        "connected": False,
    }
