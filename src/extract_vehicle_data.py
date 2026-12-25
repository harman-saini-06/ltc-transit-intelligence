import requests # Retrive live JSON
import pandas as pd # Convert extracted records into a structured table 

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

# Display the first five rows and the dimensions of dataset
print(df.head())
print("Dataset dimensions:", df.shape)    