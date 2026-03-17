# SJI-First Workflow

This repository is intentionally optimized for the simplest scientifically useful starting point: **IRIS Level 2 SJI 1400 Å**.

## Recommended First Pass

1. Pick one short observation window, ideally 10 to 20 minutes.
2. Keep the first milestone strictly SJI-only.
3. Store the original file under `data/raw/iris/<obsid>/`.
4. Build the metadata index.
5. Generate one quicklook figure with an ROI overlay.
6. Confirm you can export one ROI mean-intensity time series.
7. Add one target/background ROI comparison and export a first event-candidate table.

## Minimum Success Criteria

The first observation is good enough if the project can do all of the following:

- identify the file in the metadata index
- recover `obsid`, times, exposure, cadence, and pointing from headers
- confirm the file is SJI and identify its passband
- create one quicklook figure in `reports/figures/`
- create one ROI-based time-series CSV in `data/derived/timeseries/`
- create one target/background analysis figure and event-candidate CSV

## Why SJI 1400 First

- it is a common entry point for transition-region activity
- the storage and inspection burden is much smaller than spectroscopy
- it gives a clean path to event detection before introducing slit/FOV synchronization

## Expansion Gate

Only move to spectroscopy after these are stable:

- a raw archive for multiple OBS IDs
- a metadata table that is easy to query
- a repeatable sanity workflow for frame inspection and ROI tracks

At that point, add raster or sit-and-stare data for the same OBS IDs and extend the metadata index to include spectral windows.

## Event Detection v0

The current expansion step above quicklook should stay conservative:

1. choose one reference frame, usually `peak`
2. define one target ROI, either manually or by the brightest fixed-size window
3. define one background ROI, either manually or by a dim non-overlapping window
4. export target/background/net ROI light curves
5. detect candidate brightenings in the net curve using a baseline plus threshold rule with a minimum duration

The first event table is intended for manual inspection, not final science claims.
