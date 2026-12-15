# Etna Explorer

A simple interactive web map of Mount Etna (Sicily), built with [Leaflet](https://leafletjs.com/) as a semester project for the GeoWeb course.

The map shows:

- **Hiking trails**, coloured by difficulty (easy, moderate, difficult, not classified), with length calculated in the page
- **Huts and shelters**
- **Peaks, viewpoints and monuments**
- **Craters and caves**
- **Overlays**: Etna Park boundary, the summit area that requires a guide, and the Valle del Bove

A side panel (Google Maps style) offers search, filters, a list of results and a detail card for each feature.

## How to open it

No server or installation is needed. Download or clone the repository and open `index.html` in a web browser (double-click works). An internet connection is required for the Leaflet library and the basemap tiles.

## Project structure

```
index.html                    the web map
data/geojson/                 cleaned GeoJSON data
data/js/                      the same data saved as JavaScript variables (loaded by index.html)
tools/prepare_data.py         script that cleans the raw data and generates data/geojson and data/js
tools/raw/                    raw exports from Overpass Turbo
overpass_queries.txt          the Overpass Turbo queries used to download the data
EtnaExplorer_documentation.pdf  project documentation
```

## Data

All point, line and area data comes from [OpenStreetMap](https://www.openstreetmap.org/copyright) (© OpenStreetMap contributors, ODbL), downloaded with [Overpass Turbo](https://overpass-turbo.eu/). The summit area and Valle del Bove polygons were drawn by hand with geojson.io. Basemap: Esri World Street Map.

To regenerate the data from the raw exports:

```
python3 tools/prepare_data.py
```
