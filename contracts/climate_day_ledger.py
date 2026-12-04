# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *
import hashlib
import json
import re


MAX_RESPONSE_LENGTH = 12000


def _json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _clean_coordinate(value: str, axis: str) -> str:
    if not isinstance(value, str):
        raise gl.vm.UserError(axis + " must be text")

    coordinate = value.strip()
    if re.fullmatch(r"-?\d{1,3}(?:\.\d{1,6})?", coordinate) is None:
        raise gl.vm.UserError(
            axis + " must be a decimal coordinate with up to six places"
        )

    numeric = float(coordinate)
    limit = 90 if axis == "Latitude" else 180
    if numeric < -limit or numeric > limit:
        raise gl.vm.UserError(axis + " is outside the valid range")

    normalized = format(numeric, ".6f").rstrip("0").rstrip(".")
    if normalized in ("", "-0"):
        normalized = "0"
    return normalized


def _clean_date(value: str) -> str:
    if not isinstance(value, str):
        raise gl.vm.UserError("Date must be text in YYYY-MM-DD format")

    date_text = value.strip()
    match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", date_text)
    if match is None:
        raise gl.vm.UserError("Use date format YYYY-MM-DD")

    year = int(match.group(1))
    month = int(match.group(2))
    day = int(match.group(3))

    if year < 1940 or year > 2100 or month < 1 or month > 12:
        raise gl.vm.UserError("Date is outside the supported range")

    days_in_month = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    maximum_day = days_in_month[month - 1]
    leap_year = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)

    if month == 2 and leap_year:
        maximum_day = 29
    if day < 1 or day > maximum_day:
        raise gl.vm.UserError("Date is not a valid calendar date")

    return date_text


def _number_text(value, minimum: float, maximum: float):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if value < minimum or value > maximum:
        return None

    text = format(float(value), ".4f").rstrip("0").rstrip(".")
    if text in ("", "-0"):
        return "0"
    return text


def _extract_daily(
    payload_text: str,
    latitude: str,
    longitude: str,
    requested_date: str,
):
    if (
        not isinstance(payload_text, str)
        or not payload_text.strip()
        or len(payload_text) > MAX_RESPONSE_LENGTH
    ):
        return None

    try:
        payload = json.loads(payload_text)
    except Exception:
        return None

    if not isinstance(payload, dict) or payload.get("error") is True:
        return None

    daily = payload.get("daily")
    units = payload.get("daily_units")
    if not isinstance(daily, dict) or not isinstance(units, dict):
        return None

    dates = daily.get("time")
    temperatures = daily.get("temperature_2m_mean")
    precipitation = daily.get("precipitation_sum")

    if not isinstance(dates, list) or dates != [requested_date]:
        return None
    if not isinstance(temperatures, list) or len(temperatures) != 1:
        return None
    if not isinstance(precipitation, list) or len(precipitation) != 1:
        return None

    if units.get("temperature_2m_mean") != "°C":
        return None
    if units.get("precipitation_sum") != "mm":
        return None

    timezone = payload.get("timezone")
    if timezone not in ("GMT", "UTC"):
        return None

    grid_latitude = _number_text(payload.get("latitude"), -90, 90)
    grid_longitude = _number_text(payload.get("longitude"), -180, 180)
    if grid_latitude is None or grid_longitude is None:
        return None

    temperature = temperatures[0]
    rainfall = precipitation[0]

    if temperature is None and rainfall is None:
        return {
            "status": "NO_DATA",
            "latitude": latitude,
            "longitude": longitude,
            "grid_latitude": grid_latitude,
            "grid_longitude": grid_longitude,
            "requested_date": requested_date,
            "timezone": timezone,
        }

    temperature_text = _number_text(temperature, -100, 70)
    rainfall_text = _number_text(rainfall, 0, 1000)

    if temperature_text is None or rainfall_text is None:
        return None

    return {
        "status": "OK",
        "latitude": latitude,
        "longitude": longitude,
        "grid_latitude": grid_latitude,
        "grid_longitude": grid_longitude,
        "requested_date": requested_date,
        "temperature_mean_c": temperature_text,
        "precipitation_sum_mm": rainfall_text,
        "temperature_unit": "°C",
        "precipitation_unit": "mm",
        "timezone": timezone,
    }


class ClimateDayLedger(gl.Contract):
    record_count: u256
    records: TreeMap[u256, str]

    def __init__(self):
        self.record_count = 0
        self.records = TreeMap()

    @gl.public.write
    def record_day(
        self,
        latitude: str,
        longitude: str,
        local_date: str,
    ) -> u256:
        latitude = _clean_coordinate(latitude, "Latitude")
        longitude = _clean_coordinate(longitude, "Longitude")
        local_date = _clean_date(local_date)

        source_url = (
            "https://archive-api.open-meteo.com/v1/archive"
            "?latitude="
            + latitude
            + "&longitude="
            + longitude
            + "&start_date="
            + local_date
            + "&end_date="
            + local_date
            + "&daily=temperature_2m_mean,precipitation_sum"
            + "&timezone=UTC"
        )

        def evaluate_source() -> str:
            try:
                response = gl.nondet.web.get(source_url)
                response_text = response.body.decode("utf-8")
            except Exception:
                return _json({"status": "SOURCE_UNAVAILABLE"})

            result = _extract_daily(
                response_text,
                latitude,
                longitude,
                local_date,
            )
            if result is None:
                return _json({"status": "EXTRACTION_UNCLEAR"})

            result["source_sha256"] = hashlib.sha256(
                response_text.encode("utf-8")
            ).hexdigest()
            return _json(result)

        principle = (
            "Independently inspect the returned Open-Meteo archive JSON. Both "
            "results must agree on status. For status OK, require exact agreement "
            "on requested coordinates, returned grid coordinates, date, mean "
            "temperature, precipitation sum, units, and timezone. For NO_DATA, "
            "require agreement on coordinates, grid coordinates, date, and timezone. "
            "Ignore response hash differences only when all required facts agree. "
            "Do not infer or invent weather measurements."
        )

        consensus_output = gl.eq_principle.prompt_comparative(
            evaluate_source,
            principle=principle,
        )

        try:
            if isinstance(consensus_output, str):
                observed = json.loads(consensus_output)
            elif isinstance(consensus_output, dict):
                observed = consensus_output
            else:
                observed = {"status": "EXTRACTION_UNCLEAR"}
        except Exception:
            observed = {"status": "EXTRACTION_UNCLEAR"}

        status = "UNCLEAR"
        grid_latitude = ""
        grid_longitude = ""
        temperature = ""
        precipitation = ""
        timezone = ""
        source_sha256 = ""

        if isinstance(observed, dict):
            observed_status = observed.get("status")

            if observed_status == "SOURCE_UNAVAILABLE":
                status = "SOURCE_UNAVAILABLE"

            elif (
                observed_status == "NO_DATA"
                and observed.get("latitude") == latitude
                and observed.get("longitude") == longitude
                and observed.get("requested_date") == local_date
                and observed.get("timezone") in ("GMT", "UTC")
                and isinstance(observed.get("grid_latitude"), str)
                and isinstance(observed.get("grid_longitude"), str)
            ):
                status = "NO_DATA"
                grid_latitude = observed.get("grid_latitude", "")
                grid_longitude = observed.get("grid_longitude", "")
                timezone = observed.get("timezone", "")
                source_sha256 = observed.get("source_sha256", "")

            elif (
                observed_status == "OK"
                and observed.get("latitude") == latitude
                and observed.get("longitude") == longitude
                and observed.get("requested_date") == local_date
                and isinstance(observed.get("grid_latitude"), str)
                and isinstance(observed.get("grid_longitude"), str)
                and observed.get("temperature_unit") == "°C"
                and observed.get("precipitation_unit") == "mm"
                and observed.get("timezone") in ("GMT", "UTC")
                and isinstance(observed.get("temperature_mean_c"), str)
                and isinstance(observed.get("precipitation_sum_mm"), str)
                and re.fullmatch(
                    r"-?\d+(?:\.\d+)?",
                    observed.get("temperature_mean_c", ""),
                ) is not None
                and re.fullmatch(
                    r"\d+(?:\.\d+)?",
                    observed.get("precipitation_sum_mm", ""),
                ) is not None
            ):
                status = "RECORDED"
                grid_latitude = observed.get("grid_latitude", "")
                grid_longitude = observed.get("grid_longitude", "")
                temperature = observed.get("temperature_mean_c", "")
                precipitation = observed.get("precipitation_sum_mm", "")
                timezone = observed.get("timezone", "")
                source_sha256 = observed.get("source_sha256", "")

        record_id = self.record_count
        record = {
            "id": int(record_id),
            "status": status,
            "latitude": latitude,
            "longitude": longitude,
            "grid_latitude": grid_latitude,
            "grid_longitude": grid_longitude,
            "requested_date": local_date,
            "temperature_mean_c": temperature,
            "precipitation_sum_mm": precipitation,
            "temperature_unit": "°C",
            "precipitation_unit": "mm",
            "timezone": timezone or "GMT",
            "source_name": "Open-Meteo Historical Weather API",
            "source_url": source_url,
            "source_sha256": source_sha256,
            "notice": (
                "These are historical gridded reanalysis estimates, not exact "
                "measurements at the requested point or an official station record. "
                "Values and coverage may vary by location and date."
            ),
        }

        self.records[record_id] = _json(record)
        self.record_count += 1
        return record_id

    @gl.public.view
    def get_record(self, record_id: u256) -> str:
        return self.records.get(record_id, "")

    @gl.public.view
    def get_record_count(self) -> u256:
        return self.record_count
