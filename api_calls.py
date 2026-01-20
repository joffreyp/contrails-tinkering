import os
from dotenv import load_dotenv
import requests
from pprint import pprint
import xarray as xr
import matplotlib.pyplot as plt

load_dotenv() 

URL = "https://api.contrails.org"
API_KEY = os.environ["CONTRAILS_API_KEY"]
HEADERS = {"x-api-key": API_KEY}

r = requests.get(f"{URL}/v0/grid/availability", headers=HEADERS)

print(f"HTTP Response Code: {r.status_code} {r.reason}")
pprint(r.json())


# Let's get some forecast data.

params = {
    "time": "2026-01-07T12:00:00",  # format ISO 8601 (UTC)
    "aircraft_class": "default",
    # "flight_level": 340,
}

resp = requests.get(f"{URL}/v1/grids", params=params, headers=HEADERS)
print(f"HTTP Response Code: {resp.status_code} {resp.reason}\n")

filename = "forecast_{}".format(params['time'])

# Save request to disk, then open with xarray
with open(filename + '.nc', "wb") as f:
    f.write(resp.content)

# %%
ds = xr.open_dataset(filename + '.nc', engine="netcdf4")
ds["contrails"].squeeze().plot(x="longitude", y="latitude", cmap="Reds")
plt.savefig(filename + '.png')

r = requests.get(f"{URL}/v0/grid/cocip?time=1768492800&aircraft_type=A320&format=netcdf", headers=HEADERS)
print(f"HTTP Response Code: {r.status_code} {r.reason}")
pprint(r.json())

filename = "cocip_forecast.nc"
with open(filename, "wb") as f:
    f.write(r.content)

ds2 = xr.open_dataset(filename, engine="netcdf4")