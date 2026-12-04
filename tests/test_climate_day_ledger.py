import importlib.util
import json
import sys
import types
from pathlib import Path


class _Decorators:
    @staticmethod
    def write(function):
        return function

    @staticmethod
    def view(function):
        return function


class _UserError(Exception):
    pass


_fake_genlayer = types.ModuleType("genlayer")
_fake_genlayer.gl = types.SimpleNamespace(
    Contract=object,
    public=_Decorators(),
    vm=types.SimpleNamespace(UserError=_UserError),
)
_fake_genlayer.u256 = int
_fake_genlayer.TreeMap = dict

_contract_path = (
    Path(__file__).resolve().parents[1]
    / "contracts"
    / "climate_day_ledger.py"
)

_previous_genlayer = sys.modules.get("genlayer")
sys.modules["genlayer"] = _fake_genlayer

try:
    _spec = importlib.util.spec_from_file_location(
        "climate_day_ledger_under_test",
        _contract_path,
    )
    _contract = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_contract)
finally:
    if _previous_genlayer is None:
        sys.modules.pop("genlayer", None)
    else:
        sys.modules["genlayer"] = _previous_genlayer


def _weather_response(temperature=7.2, precipitation=0.1):
    return json.dumps({
        "latitude": 35.676624,
        "longitude": 139.69112,
        "timezone": "GMT",
        "daily_units": {
            "time": "iso8601",
            "temperature_2m_mean": "°C",
            "precipitation_sum": "mm",
        },
        "daily": {
            "time": ["2025-01-02"],
            "temperature_2m_mean": [temperature],
            "precipitation_sum": [precipitation],
        },
    })


def test_clean_coordinate_normalizes_value():
    assert _contract._clean_coordinate(" 35.676200 ", "Latitude") == "35.6762"
    assert _contract._clean_coordinate("-0.000", "Longitude") == "0"


def test_clean_coordinate_rejects_out_of_range_or_invalid_values():
    for value, axis in (
        ("91", "Latitude"),
        ("181", "Longitude"),
        ("north", "Latitude"),
        ("35.1234567", "Latitude"),
        ("", "Longitude"),
    ):
        try:
            _contract._clean_coordinate(value, axis)
        except _UserError:
            pass
        else:
            raise AssertionError(f"Expected invalid {axis}: {value!r}")


def test_clean_date_accepts_leap_day():
    assert _contract._clean_date("2024-02-29") == "2024-02-29"


def test_clean_date_rejects_invalid_dates():
    for value in ("2023-02-29", "2025-13-01", "2025-04-31", "2025/01/02"):
        try:
            _contract._clean_date(value)
        except _UserError:
            pass
        else:
            raise AssertionError(f"Expected invalid date: {value!r}")


def test_number_text_formats_valid_values():
    assert _contract._number_text(7.2, -100, 70) == "7.2"
    assert _contract._number_text(0, 0, 1000) == "0"


def test_number_text_rejects_invalid_values():
    for value, minimum, maximum in (
        (True, 0, 1000),
        (-0.1, 0, 1000),
        (71, -100, 70),
        ("7.2", -100, 70),
        (None, 0, 1000),
    ):
        assert _contract._number_text(value, minimum, maximum) is None


def test_extract_daily_reads_open_meteo_archive_response():
    result = _contract._extract_daily(
        _weather_response(),
        "35.6762",
        "139.6503",
        "2025-01-02",
    )

    assert result == {
        "status": "OK",
        "latitude": "35.6762",
        "longitude": "139.6503",
        "grid_latitude": "35.6766",
        "grid_longitude": "139.6911",
        "requested_date": "2025-01-02",
        "temperature_mean_c": "7.2",
        "precipitation_sum_mm": "0.1",
        "temperature_unit": "°C",
        "precipitation_unit": "mm",
        "timezone": "GMT",
    }


def test_extract_daily_reports_no_data_when_both_values_are_null():
    result = _contract._extract_daily(
        _weather_response(temperature=None, precipitation=None),
        "35.6762",
        "139.6503",
        "2025-01-02",
    )

    assert result == {
        "status": "NO_DATA",
        "latitude": "35.6762",
        "longitude": "139.6503",
        "grid_latitude": "35.6766",
        "grid_longitude": "139.6911",
        "requested_date": "2025-01-02",
        "timezone": "GMT",
    }


def test_extract_daily_rejects_partial_measurements():
    assert _contract._extract_daily(
        _weather_response(temperature=None, precipitation=0.1),
        "35.6762",
        "139.6503",
        "2025-01-02",
    ) is None


def test_extract_daily_rejects_wrong_units():
    payload = json.loads(_weather_response())
    payload["daily_units"]["precipitation_sum"] = "inch"

    assert _contract._extract_daily(
        json.dumps(payload),
        "35.6762",
        "139.6503",
        "2025-01-02",
    ) is None


def test_extract_daily_rejects_wrong_requested_date():
    assert _contract._extract_daily(
        _weather_response(),
        "35.6762",
        "139.6503",
        "2025-01-03",
    ) is None


def test_extract_daily_rejects_invalid_precipitation():
    assert _contract._extract_daily(
        _weather_response(precipitation=-1),
        "35.6762",
        "139.6503",
        "2025-01-02",
    ) is None


def test_extract_daily_rejects_malformed_json():
    assert _contract._extract_daily(
        "{not valid json",
        "35.6762",
        "139.6503",
        "2025-01-02",
    ) is None


def test_extract_daily_rejects_oversized_response():
    assert _contract._extract_daily(
        "x" * 12001,
        "35.6762",
        "139.6503",
        "2025-01-02",
    ) is None
