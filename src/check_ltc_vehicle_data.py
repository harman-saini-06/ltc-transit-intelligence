# importing requests to retrieve data from LTC
# importing json to correctly utilize JSON data

import requests
import json 

# Live vehicle positions provided by LTC 
vehicle_url = "http://gtfs.ltconline.ca/Vehicle/VehiclePositions.json" 

# Get live vehicle dta and check for HTTP errors
response = requests.get(vehicle_url, timeout=30)
response.raise_for_status()

# Convert JSON response to python data
vehicle_data = response.json()

print("Data type:", type(vehicle_data))

if isinstance(vehicle_data, dict):
    print("Top-level keys:", list(vehicle_data.keys()))

print(json.dumps(vehicle_data, indent=2)[:4000])

# Get the list of entities containing the vehicle data
vehicles = vehicle_data["entity"]

# Determine how many entities were returned by the feed
print("Total entities:", len(vehicles))

# find an entity that contains vehicle information
for entity in vehicles:
    vehicle = entity.get("vehicle")

    if vehicle:
        print(json.dumps(vehicle, indent=2))
        break

