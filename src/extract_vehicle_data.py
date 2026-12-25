import requests # Retrive live JSON
import pandas as pd # Convert extracted records into a structured table 
from zoneinfo import ZoneInfo

# Get the live vehicle data from LTC's servers
vehicle_url = "http://gtfs.ltconline.ca/Vehicle/VehiclePositions.json"

response = requests.get(vehicle_url, timeout=30)
response.raise_for_status()

vehicle_data = response.json()

vehicle_records =[]

# Nested Vehicle Information
for entity in vehicle_data["entity"]:
    vehicle = entity.get("vehicle")

    # Skip any entities that dont have any vehicle data
    if not vehicle:
        continue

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
df = pd.DataFrame(vehicle_records)

# Ensure that vehicle data was received before processing
if df.empty:
    print("No vehicle observations returned.")
    raise SystemExit(0)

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

# Determine how many missing values exist in each column
print("\nMissing values:")
print(df.isna().sum())

# Display the processed vehicle data
print("\nUpdated data:")
print(df.head().to_string(index=False))

# Determine the dimensions of our processed dataset
print("Dataset dimensions:", df.shape)    