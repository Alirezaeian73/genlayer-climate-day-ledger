# ClimateDayLedger

ClimateDayLedger records daily mean temperature and precipitation from the Open-Meteo Historical Weather API for selected coordinates and a date.

The values are historical gridded reanalysis estimates. They are not exact measurements at the requested point or an official station record.

## How it works

1. The caller provides latitude, longitude, and a date.
2. The contract requests daily mean temperature and precipitation from Open-Meteo.
3. Independent evaluations compare the requested coordinates, returned grid coordinates, date, measurements, units, and timezone.
4. The contract stores the result, source URL, and response SHA-256 on-chain.

## Measurements

- `temperature_mean_c`: Daily mean temperature in degrees Celsius.
- `precipitation_sum_mm`: Daily precipitation sum in millimeters.
- `grid_latitude` and `grid_longitude`: Coordinates of the returned data grid cell. These can differ from the requested coordinates.

## Possible results

- `RECORDED`: Both measurements were found and stored.
- `NO_DATA`: The source returned null values for both requested measurements.
- `SOURCE_UNAVAILABLE`: The API could not be reached.
- `UNCLEAR`: The response could not be reliably interpreted.

## Contract interface

### `record_day(latitude, longitude, local_date)`

Fetches and stores the daily weather data. The function returns the record ID.

Example inputs:

    latitude: 35.6762
    longitude: 139.6503
    local_date: 2025-01-02

### `get_record(record_id)`

Returns the stored record as a JSON string.

### `get_record_count()`

Returns the number of stored records.

## Data source

Open-Meteo Historical Weather API:

`https://archive-api.open-meteo.com/v1/archive`

The contract requests `temperature_2m_mean` and `precipitation_sum` with the timezone set to UTC. Source coverage and values may vary by location and date.

## Deployment and live check

- Contract address: [`0x4B95B0b8f62eCB8F3827462B651Cc4C4771eD7C1`](https://explorer-studio.genlayer.com/address/0x4B95B0b8f62eCB8F3827462B651Cc4C4771eD7C1)
- Deployment transaction: [`0x46959bd01ce567ac9dffe21348d153be4f9fb33b533b3be2bc06acc5213069bd`](https://explorer-studio.genlayer.com/tx/0x46959bd01ce567ac9dffe21348d153be4f9fb33b533b3be2bc06acc5213069bd)
- Live record transaction: [`0xf04737d7a2d37ff84583fc9a329873341dc23465c42c40f97092406fbced076a`](https://explorer-studio.genlayer.com/tx/0xf04737d7a2d37ff84583fc9a329873341dc23465c42c40f97092406fbced076a)

The live example requested data for coordinates `35.6762, 139.6503` on `2025-01-02`. Open-Meteo returned grid coordinates `35.6766, 139.6911`, a mean temperature of `7.2°C`, and precipitation of `0.1 mm`. The record ID is `0`. The source response SHA-256 is `e35e2a15a6d06c66b70d91c3f53a5e45cd8a2e0c49a8cad9bce2fe05754441ea`.

## Run local tests

    python -m pip install -r requirements-dev.txt
    python -m pytest -q

## Disclaimer

ClimateDayLedger records historical gridded estimates. It does not provide a forecast, guarantee local conditions, or replace official weather-station observations.
