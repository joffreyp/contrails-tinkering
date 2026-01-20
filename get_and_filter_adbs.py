import asyncio
import os
import json
import requests
from dotenv import load_dotenv
from datetime import timedelta

import httpx
import numpy as np
import pandas as pd

"""
Getting a specific flight trajectory JSON object to use with the Contrails API.

This is a bit of a notional script - it can't be run in its current form.
Rather, this is mostly a collection of snippets I ran in an IPython terminal.
"""


load_dotenv() 

URL = "https://api.contrails.org"
API_KEY = os.environ["CONTRAILS_API_KEY"]
HEADERS = {"x-api-key": API_KEY}

times = pd.date_range("2026-01-13T14", "2026-01-14T14", freq="1h", inclusive="both", tz="UTC")

# iterate over datetime_range and fetch ADS-B data, saving it to local disk
destination_dir = "adsb_data"
os.makedirs(destination_dir, exist_ok=True)


async def fetch_target_hour(
    semaphore: asyncio.locks.Semaphore, time: pd.Timestamp, destination_directory: str
) -> None:
    """Call the telemetry endpoint for a single time, and save the parquet file to disk."""

    params = {"date": time.strftime("%Y-%m-%dT%H")}
    async with semaphore, httpx.AsyncClient() as client:
        r = await client.get(
            f"{URL}/v1/adsb/telemetry",
            params=params,
            headers=HEADERS,
            timeout=120,
        )
        r.raise_for_status()

        # write out response content as parquet file
        with open(f"{destination_directory}/{params['date']}.pq", "wb") as f:
            f.write(r.content)


async def run_routines(semaphore: asyncio.locks.Semaphore):
    """Run the fetch_target_hour() function for each time in the times list."""
    routines = [fetch_target_hour(semaphore, time, destination_dir) for time in times]
    await asyncio.gather(*routines)


# limit the number of concurrent tasks running at any given time
max_concurrent_tasks = 6
sem_lock = asyncio.Semaphore(max_concurrent_tasks)
await run_routines(sem_lock)

df = pd.read_parquet(destination_dir)  # load all pq files present in the directory
# df

# Filter out just Boston -> Denver flights

subset = df[(df['arrival_airport_icao'] == 'KDEN') & (df['departure_airport_icao'] == 'KBOS')]

# See all the unique flights:
subset[subset['airline_iata'] == 'UA']['tail_number'].unique()

# Select a flight that has start and end times within the downloaded range
subsetN14523 = subset[(subset['airline_iata'] == 'UA') & (subset['tail_number'] == 'N14523')]



# For some reason barometric altitude comes as an object. Recast:
subsetN14523['altitude_baro'] = subsetN14523['altitude_baro'].astype(np.float64)

# The API doesn't like time gaps > 5 minutes. Let's find the elements where that occurs, and add some interpolated elements.
five_minutes = timedelta(minutes=5)

# Make a row to copy, modify, and insert
row = subsetN14523.iloc[0].copy()
row['altitude_baro'] = np.nan
row['altitude_gnss'] = np.nan
row['longitude'] = np.nan
row['latitude'] = np.nan

gap_times = subsetN14523[subsetN14523['timestamp'].diff() > five_minutes]['timestamp']


new_rows = []
for gap in gap_times:
    new_row = row.copy()
    new_row['timestamp'] = gap - five_minutes
    new_rows.append(new_row.to_frame().T)
# Add new rows for interpolated values
subsetN14523 = pd.concat([subsetN14523] + new_rows, ignore_index=True)
# Sort
subsetN14523 = subsetN14523.sort_values('timestamp')

# For some reason the barometric altitude was again cast as an object dtype
subsetN14523['altitude_baro'] = subsetN14523['altitude_baro'].astype(np.float64)

# Interpolate
subsetN14523['altitude_gnss'] = subsetN14523['altitude_gnss'].interpolate()
subsetN14523['altitude_baro'] = subsetN14523['altitude_baro'].interpolate()
subsetN14523['longitude'] = subsetN14523['longitude'].interpolate()
subsetN14523['latitude'] = subsetN14523['latitude'].interpolate()

flight = {
     "longitude": subsetN14523['longitude'].to_list(),
     "latitude": subsetN14523['latitude'].to_list(),
     "altitude": subsetN14523['altitude_gnss'].to_list(),
     "time": list(subsetN14523['timestamp'].apply(lambda x: x.isoformat())),
     "aircraft_type": "A21N",
 }

# Save dataframe and JSON flight objects
subsetN14523.to_csv('flight_UA_N14523.csv')
with open('flight_UA_N14523.json', 'w') as outfile:
    outfile.write(json.dumps(flight))

r = requests.post(f"{URL}/v0/trajectory/sac", json=flight, headers=HEADERS)
print(f"HTTP Response Code: {r.status_code} {r.reason}\n")

r_json = r.json()
for k, v in r_json.items():
    print(f"{k}: {v}")

with open("flight_UA_N14523_SAC.json", 'w') as outfile:
    outfile.write(json.dumps(r_json))

# Try getting COCIP output:
flight_cocip = flight.copy()
flight_cocip['altitude_ft'] = flight_cocip['altitude']
_ = flight_cocip.pop('altitude')
r2 = requests.post(f"{URL}/v1/trajectory", json=flight_cocip, headers=HEADERS)
print(f"HTTP Response Code: {r2.status_code} {r2.reason}\n")

r2_json = r2.json()
for k, v in r2_json.items():
    print(f"{k}: {v}")

with open("flight_UA_N14523_COCIP.json", "w") as outfile:
    outfile.write(json.dumps(r2_json))