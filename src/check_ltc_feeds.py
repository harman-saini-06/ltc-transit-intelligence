# Start by ensuring that LTC actually provides the data we need before building our database.
# This script tests that external data sources independently 

# Data is stored on ltc's servers and we need HTTP requests to retrieve it. 
# Extraction part of ETL pipeline 
import requests 

# store the name and url for each LTC data source 
# dictionary containing key-value pairs
# key=name of data source; value = URL
# external data sources that the platform will depend on 
feeds = {
    "Static Schedule": "https://www.londontransit.ca/gtfsfeed/google_transit.zip",
    "Vehicle Positions": "http://gtfs.ltconline.ca/Vehicle/VehiclePositions.json",
    "Trip Updates": "http://gtfs.ltconline.ca/TripUpdate/TripUpdates.json",
    "Service Alerts": "http://gtfs.ltconline.ca/Alert/Alerts.json"
}

# Loop through data sources
for name, url in feeds.items():
    print(f"\nChecking {name}...")
        
    try:
        # send a GET request to get the data from the feed
        response = requests.get(url, timeout=30)

        # check the status, data format and the size of the response
        print(f"Status: {response.status_code}")
        print(f"Content type: {response.headers.get('Content-Type')}")
        print(f"Size: {len(response.content):,} bytes")

        response.raise_for_status()

        print("Feed accessible")
    
    except requests.exceptions.RequestException as error:
        # display the error and continue checking the other feeds
        print(f"Failed: {error}")
