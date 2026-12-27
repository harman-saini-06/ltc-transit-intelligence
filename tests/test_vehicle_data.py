import pytest
import requests
import pandas as pd

from unittest.mock import Mock

from src.extract_vehicle_data import (
    VEHICLE_COLUMNS,
    fetch_vehicle_feed,
    parse_vehicle_entities,
    clean_vehicle_records,
    validate_vehicle_records,
    main
)

# Ensure route IDs keep their leading zeros
def test_preserve_route_id():

    sample_data = {
        "entity": [
            {
                "vehicle": {
                    "trip": {
                        "trip_id": "12345",
                        "route_id": "09"
                    },
                    "vehicle": {
                        "id": "3332"
                    }
                }
            }
        ]
    }

    df = parse_vehicle_entities(sample_data)

    assert df.iloc[0]["route_id"] == "09"

# Create reusable vehicle data for testing
@pytest.fixture
def sample_vehicle_feed():
    return {
        "entity": [
            {
                "vehicle": {
                    "trip": {
                        "trip_id": "12345",
                        "route_id": "09",
                        "start_date": "20261225",
                        "direction_id": 0
                    },
                    "position": {
                        "latitude": 42.98,
                        "longitude": -81.25,
                        "speed": 5.0
                    },
                    "vehicle": {
                        "id": "3332"
                    },
                    "stop_id": "TEST_STOP",
                    "current_stop_sequence": 10,
                    "current_status": 2,
                    "timestamp": 1798210131
                }
            }
        ]
    }

# Ensure an empty feed retains the expected column structure
def test_empty_vehicle_feed():
    df = parse_vehicle_entities({"entity": []})

    assert df.empty
    assert list(df.columns) == VEHICLE_COLUMNS


# Ensure deleted entities and non-vehicle entities are skipped
def test_skip_invalid_entities(sample_vehicle_feed):

    sample_vehicle_feed["entity"].extend([
        {"is_deleted": True, "vehicle": {"trip": {}}},
        {"vehicle": None}
    ])

    df = parse_vehicle_entities(sample_vehicle_feed)

    assert len(df) == 1


# Ensure that missing nested information can be handled safely
def test_missing_nested_information():
    sample_data = {
        "entity": [
            {
                "vehicle": {
                    "trip": None,
                    "position": None,
                    "vehicle": None
                }
            }
        ]
    }

    df = parse_vehicle_entities(sample_data)

    assert pd.isna(df.iloc[0]["trip_id"])
    assert pd.isna(df.iloc[0]["latitude"])


# Ensuring that malformed feed structures raise an error
@pytest.mark.parametrize("invalid_feed", [
    [],
    {},
    {"entity": {}},
    {"entity": [None]},
    {"entity": [{"vehicle": "invalid"}]},
    {"entity": [{"vehicle": {"position": "invalid"}}]}
])
def test_malformed_feed(invalid_feed):

    with pytest.raises(ValueError):
        parse_vehicle_entities(invalid_feed)

# Verify timestamp, date and speed conversions
def test_vehicle_transformations(sample_vehicle_feed):

    original_df = parse_vehicle_entities(sample_vehicle_feed)
    cleaned_df = clean_vehicle_records(original_df)

    row = cleaned_df.iloc[0]

    assert row["observed_at_utc"] == pd.Timestamp(
        "2026-12-25 14:48:51", tz="UTC"
    )
    assert row["observed_at_local"].hour == 9
    assert str(row["service_date"]) == "2026-12-25"
    assert row["speed_kmh"] == pytest.approx(18.0)
    assert len(cleaned_df.columns) == 15

    # Ensure the original dataset was not modified
    assert "speed_kmh" not in original_df.columns


# Verifying that local timestamps account for daylight saving time
def test_toronto_daylight_saving(sample_vehicle_feed):

    df = parse_vehicle_entities(sample_vehicle_feed)

    df["timestamp"] = [
        int(pd.Timestamp("2027-07-01 12:00:00", tz="UTC").timestamp())
    ]

    cleaned_df = clean_vehicle_records(df)

    assert cleaned_df.iloc[0]["observed_at_local"].hour == 8

# Verifying invalid records are rejected
@pytest.mark.parametrize("column, invalid_value, expected_check", [
    ("vehicle_id", "", "missing_identifiers"),
    ("route_id", None, "missing_identifiers"),
    ("latitude", 95, "invalid_coordinates"),
    ("longitude", -190, "invalid_coordinates"),
    ("speed_mps", -5, "invalid_speed"),
    ("speed_mps", "invalid", "invalid_speed"),
    ("timestamp", "invalid", "invalid_dates"),
    ("service_date", "20260230", "invalid_dates")
])
def test_reject_invalid_records(
    sample_vehicle_feed, column, invalid_value, expected_check
):

    df = parse_vehicle_entities(sample_vehicle_feed)

    df[column] = [invalid_value]

    cleaned_df = clean_vehicle_records(df)
    valid_records, report = validate_vehicle_records(cleaned_df)

    assert valid_records.empty
    assert report[expected_check] == 1
    assert report["rejected_records"] == 1


# Verify that stationary buses + missing optional speeds are accepted
@pytest.mark.parametrize("speed", [0, None])
def test_accept_valid_optional_speed(sample_vehicle_feed, speed):

    df = parse_vehicle_entities(sample_vehicle_feed)
    df["speed_mps"] = [speed]

    cleaned_df = clean_vehicle_records(df)
    valid_records, report = validate_vehicle_records(cleaned_df)

    assert len(valid_records) == 1
    assert report["rejected_records"] == 0


# Verify nonstandard direction IDs are flagged and preserved
def test_nonstandard_direction_warning(sample_vehicle_feed):

    df = parse_vehicle_entities(sample_vehicle_feed)
    df["direction_id"] = [11]

    cleaned_df = clean_vehicle_records(df)
    valid_records, report = validate_vehicle_records(cleaned_df)

    assert len(valid_records) == 1
    assert valid_records.iloc[0]["direction_id"] == 11
    assert report["nonstandard_direction_ids"] == 1
    assert report["rejected_records"] == 0

# Verify that retrieval function returns the expected JSON
def test_fetch_vehicle_feed(monkeypatch, sample_vehicle_feed):

    response = Mock()
    response.json.return_value = sample_vehicle_feed

    mock_get = Mock(return_value=response)
    monkeypatch.setattr(requests, "get", mock_get)

    data = fetch_vehicle_feed(
        url="https://example.invalid/vehicles",
        timeout=10
    )

    assert data == sample_vehicle_feed

    mock_get.assert_called_once_with(
        "https://example.invalid/vehicles",
        timeout=10
    )

    response.raise_for_status.assert_called_once()


# Verify that HTTP failures are reported correctly
def test_http_error(monkeypatch):

    response = Mock()
    response.raise_for_status.side_effect = requests.HTTPError(
        "HTTP request failed"
    )

    monkeypatch.setattr(
        requests, "get", Mock(return_value=response)
    )

    with pytest.raises(requests.HTTPError):
        fetch_vehicle_feed()


# Verifying pipeline can handle an offline feed
def test_offline_feed(monkeypatch, capsys):

    monkeypatch.setattr(
        requests,
        "get",
        Mock(side_effect=requests.ConnectionError("Offline"))
    )

    assert main() == 1

    output = capsys.readouterr()

    assert "Vehicle feed request failed" in output.out