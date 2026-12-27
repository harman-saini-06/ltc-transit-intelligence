import requests # Retrive live JSON
import pandas as pd # Convert extracted records into a structured table 
from zoneinfo import ZoneInfo

# Get the live vehicle data from LTC's servers
vehicle_url = "http://gtfs.ltconline.ca/Vehicle/VehiclePositions.json"

def fetch_vehicle_feed(url=vehicle_url, timeout=30):
    response = requests.get(url, timeout=timeout)
    response.raise_for_status()

    return response.json()

# Define the expected columns to maintain a consistent dataset structure
VEHICLE_COLUMNS = [
    "vehicle_id",
    "trip_id",
    "route_id",
    "service_date",
    "direction_id",
    "latitude",
    "longitude",
    "speed_mps",
    "stop_id",
    "stop_sequence",
    "current_status",
    "timestamp"
]

# Extract vehicle information from LTC's nested JSON
def parse_vehicle_entities(vehicle_data):

    if not isinstance(vehicle_data, dict):
        raise ValueError("Vehicle feed must be a dictionary")
    
    if not isinstance(vehicle_data.get("entity"), list):
        raise ValueError("Vehicle feed must contain an entity list")
    
    vehicle_records = []

    # Nested Vehicle Information
    for entity in vehicle_data["entity"]:

        # ensure each entity is a dictionary
        if not isinstance(entity, dict):
            raise ValueError("Invalid vehicle entity structure.")

        vehicle = entity.get("vehicle")

        # skip deleted entities or entities without vehicle data
        if entity.get("is_deleted", False) or vehicle is None:
            continue

        # ensure the vehicle information is a dictionary
        if not isinstance(vehicle, dict):
            raise ValueError("Invalid vehicle data structure.")

        if not vehicle:
            continue

        trip = vehicle.get("trip")
        position = vehicle.get("position")
        vehicle_info = vehicle.get("vehicle")

        # ensure nested information contains dictionaries or missing values
        for field in (trip, position, vehicle_info):
            if field is not None and not isinstance(field, dict):
                raise ValueError("Invalid nested vehicle information.")

        trip = vehicle.get("trip") or {}
        position = vehicle.get("position") or {}
        vehicle_info = vehicle.get("vehicle") or {}

        record = {
            "vehicle_id": vehicle_info.get("id"),
            "trip_id": trip.get("trip_id"),
            "route_id": trip.get("route_id"),
            "service_date": trip.get("start_date"),
            "direction_id": trip.get("direction_id"),
            "latitude": position.get("latitude"),
            "longitude": position.get("longitude"),
            "speed_mps": position.get("speed"),
            "stop_id": vehicle.get("stop_id"),
            "stop_sequence": vehicle.get("current_stop_sequence"),
            "current_status": vehicle.get("current_status"),
            "timestamp": vehicle.get("timestamp")
        }

        # add the vehicle record to list
        vehicle_records.append(record)
        
    # Convert the extracted records into a structured table
    return pd.DataFrame(vehicle_records, columns=VEHICLE_COLUMNS)

# Extracted vehicle data Standardization
def clean_vehicle_records(df):
    df = df.copy() 

    # Convert LTC's unix timestamp -> readable UTC timestamp
    df["observed_at_utc"] = pd.to_datetime(
        pd.to_numeric(df["timestamp"], errors="coerce"),
        unit="s",
        utc=True,
        errors="coerce"
    )

    # Convert UTC to London's local time
    df["observed_at_local"] = df["observed_at_utc"].dt.tz_convert(
        ZoneInfo("America/Toronto")
    )

    # Standardize LTC's service date  
    df["service_date"] = pd.to_datetime(
        df["service_date"].astype("string"),
        format="%Y%m%d",
        errors="coerce"
    ).dt.date

    # Convert vehicle speed to km/h 
    df["speed_kmh"] = pd.to_numeric(
        df["speed_mps"],
        errors="coerce"
    ) * 3.6

    return df

# Validate processed vehicle records before database ingestion
def validate_vehicle_records(df):

    # Identify missing or empty vehicle, trip and route identifiers
    missing_ids = pd.Series(False, index=df.index)

    for column in ["vehicle_id", "trip_id", "route_id"]:
        values = df[column].astype("string").str.strip()
        missing_ids = missing_ids | values.fillna("").eq("")

    # Validate geographical coordinates
    latitude = pd.to_numeric(df["latitude"], errors="coerce")
    longitude = pd.to_numeric(df["longitude"], errors="coerce")

    invalid_coordinates = (
        ~latitude.between(-90, 90).fillna(False)
        | ~longitude.between(-180, 180).fillna(False)
    )

    # Validate speed measurements when they are provided
    speed = pd.to_numeric(df["speed_mps"], errors="coerce")

    invalid_speed = (
        df["speed_mps"].notna()
        & ~speed.between(
            0, float("inf"), inclusive="left"
        ).fillna(False)
    )

    # Identify unsuccessful date and timestamp conversions
    invalid_dates = (
        df["service_date"].isna()
        | df["observed_at_utc"].isna()
    )

    # Combine individual data quality checks
    validation_checks = pd.DataFrame({
        "missing_identifiers": missing_ids,
        "invalid_coordinates": invalid_coordinates,
        "invalid_speed": invalid_speed,
        "invalid_dates": invalid_dates
    }, index=df.index)

    # Identify records that failed at least one validation check
    invalid_rows = validation_checks.any(axis=1)

    # Retain records that passed validation
    valid_records = df.loc[~invalid_rows].copy()

    # Summarize validation results
    quality_report = validation_checks.sum().to_dict()

    # Flag nonstandard direction IDs without rejecting records
    direction_ids = pd.to_numeric(
        df["direction_id"], errors="coerce"
    )

    nonstandard_directions = (
        df["direction_id"].notna()
        & ~direction_ids.isin([0, 1])
    )

    quality_report["nonstandard_direction_ids"] = int(
        nonstandard_directions.sum()
    )

    quality_report["total_records"] = len(df)
    quality_report["valid_records"] = len(valid_records)
    quality_report["rejected_records"] = int(invalid_rows.sum())

    return valid_records, quality_report

# Retrival + Extraction + Transformation + Validation 
def main():

    try:
        # Get and extract vehicle data
        vehicle_data = fetch_vehicle_feed()
        df = parse_vehicle_entities(vehicle_data)

        # Vehicle Data received before it processes
        if df.empty:
            print("No vehicle observations returned.")
            return 0

        # Transform extracted vehicle data 
        df = clean_vehicle_records(df)

        # Validate the transformed vehicle records
        df, quality_report = validate_vehicle_records(df)

        # Display the data quality report
        print("\nData quality report:")

        for check, count in quality_report.items():
            print(f"{check}: {count}")

        if df.empty:
            print("No Vehicle observations passed validation.")
            return 1

        # Determine how many missing values exist in each column
        print("\nMissing values:")
        print(df.isna().sum())

        # Display the processed vehicle data
        print("\nUpdated data:")
        print(df.head().to_string(index=False))

        # Determine the dimensions of our processed dataset
        print("Dataset dimensions:", df.shape)    

        return 0
    
    except requests.RequestException as error:
        print(f"Vehicle feed request failed: {error}")
        return 1
    
    except ValueError as error:
        print(f"Vehicle data processing failed: {error}")
        return 1
    
# Execute pipeline only when file run directly
if __name__ == "__main__":
    raise SystemExit(main())    