# IRIS Solar UV Data

Starter repository for an **IRIS Level 2** solar-ultraviolet workflow with a deliberate **SJI-first** scope and a clear expansion path toward synchronized **spectroscopy + imaging** analysis.

## Project Status

The repository now includes:

- a reproducible data layout for raw, metadata, derived, and report outputs
- a small Python CLI for layout validation and metadata indexing
- a remote archive query/download CLI for IRIS Level 2 files
- a starter configuration for the first **SJI 1400 Å** use case
- documentation for the first practical workflow
- a first-pass SJI analysis CLI with target/background ROI comparison and event-candidate export

Raw data are not committed yet. The current repository state is designed to be the staging ground for the first 1 to 3 OBS IDs.

## Current Checkpoint: 2026-03-17

The repository has now been exercised on two real **SJI 1400** observations:

- `20130903_041222_4182010156`
- `20130903_080941_4000257165`

What is already proven to work:

- remote candidate discovery and download for real Level 2 observations
- metadata indexing for multiple local FITS files
- per-OBS quicklook generation
- per-OBS SJI analysis outputs with target/background ROI comparison
- first-pass event detection on real data

Current multi-OBS status:

- `data/metadata/iris_file_index.csv` contains 2 valid SJI 1400 entries
- the second observation produced 5 event candidates with the default detector settings
- per-OBS figures and CSV outputs are now being written with OBS-specific filenames to avoid overwriting prior results

Current engineering gap:

- some archive candidates use different `obs_dir` values that share the same `obsid`
- the downloader currently stores files under `data/raw/iris/<obsid>/`
- before scaling beyond the current 2-OBS checkpoint, the raw-storage layout should be made collision-safe for repeated `obsid` values across multiple observation windows

## Scientific Direction

IRIS Level 2 is the default science-ready input for this project.

The near-term focus is:

1. **Use-case A: SJI-only**
2. **Channel priority: SJI 1400 Å**
3. **Event target: brightenings / compact transition-region activity**
4. **Output target: metadata index, ROI time series, event catalog, figures**

The spectroscopy path remains planned but is intentionally deferred until the SJI archive and metadata workflow are stable.

## Repository Layout

```text
configs/
  sji_1400_starter.toml
data/
  raw/
    iris/
      <obsid>/
        *.fits or *.fits.gz
  metadata/
  derived/
    sji/
    spec/
    catalogs/
    timeseries/
docs/
  project_layout.md
  references.md
  workflow_sji_first.md
reports/
  figures/
scripts/
  build_metadata_index.py
  sji_analyze.py
  sji_quicklook.py
src/
  iris_solar_uv_data/
```

Rationale:

- keep original Level 2 FITS files under `data/raw/iris/<obsid>/`
- generate a lightweight metadata table under `data/metadata/`
- keep analysis-ready but non-raw products in `data/derived/`
- keep presentation outputs in `reports/figures/`

## Minimal Metadata Schema

The starter index captures fields that are immediately useful for archive management:

- `obsid`
- `product_type`
- `channel_or_window`
- `start_time`
- `end_time`
- `exposure_s`
- `cadence_s`
- `solar_x_arcsec`
- `solar_y_arcsec`
- `pixel_scale_x_arcsec`
- `pixel_scale_y_arcsec`
- `shape`
- `path`

This is intentionally lightweight. It is enough to find candidate files, shortlist observations, and support later derived products.

## Quick Start

1. Create an environment and install the package when you are ready for analysis work.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .[analysis]
```

2. Validate the repository layout.

```bash
PYTHONPATH=src python3 -m iris_solar_uv_data validate-layout
```

3. Place Level 2 FITS files under an OBS-specific directory, for example:

```text
data/raw/iris/3610108077/
```

4. Build or refresh the metadata index.

```bash
PYTHONPATH=src python3 -m iris_solar_uv_data index-raw
```

Or use the wrapper:

```bash
python3 scripts/build_metadata_index.py
```

## Remote Query And Download

Query a date or date range directly from the remote Level 2 archive:

```bash
PYTHONPATH=src python3 -m iris_solar_uv_data query-archive \
  --start-date 2022-04-02 \
  --end-date 2022-04-02 \
  --channel 1400
```

This writes candidate observations to:

```text
data/metadata/iris_remote_candidates.csv
```

Download one selected observation directory:

```bash
PYTHONPATH=src python3 -m iris_solar_uv_data download-obs \
  --obs-dir 20220402_041952_3600260076 \
  --sji-channel 1400
```

Download SJI plus raster:

```bash
PYTHONPATH=src python3 -m iris_solar_uv_data download-obs \
  --obs-dir 20220402_041952_3600260076 \
  --sji-channel 1400 \
  --include-raster
```

Files are stored under:

```text
data/raw/iris/<obsid>/
```

## First SJI Quicklook

Once one SJI 1400 FITS file is available locally, generate the first sanity products with:

```bash
PYTHONPATH=src python3 -m iris_solar_uv_data sji-quicklook \
  --input data/raw/iris/<obsid>/iris_l2_..._SJI_1400_t000.fits.gz \
  --roi 200,250,40,40 \
  --frame-index 0
```

Or use the wrapper:

```bash
python3 scripts/sji_quicklook.py \
  --input data/raw/iris/<obsid>/iris_l2_..._SJI_1400_t000.fits.gz \
  --roi 200,250,40,40
```

Outputs:

- `reports/figures/sji_quicklook.png`
- `data/derived/timeseries/sji_roi_timeseries.csv`

## SJI Analysis And Event v0

The next step above the sanity quicklook is a one-OBS exploratory analysis that:

- resolves a target ROI manually or from the brightest window in a reference frame
- resolves a comparison background ROI manually or from a dim non-overlapping window
- writes target/background/net light curves
- writes per-frame summary statistics
- writes a first event-candidate CSV using a median + MAD threshold with a minimum peak rise

Run it with:

```bash
PYTHONPATH=src python3 -m iris_solar_uv_data sji-analyze \
  --input data/raw/iris/<obsid>/iris_l2_..._SJI_1400_t000.fits.gz \
  --roi-mode peak-window \
  --roi-size 40,40 \
  --reference-frame peak
```

Or use the wrapper:

```bash
python3 scripts/sji_analyze.py \
  --input data/raw/iris/<obsid>/iris_l2_..._SJI_1400_t000.fits.gz
```

Default outputs:

- `reports/figures/sji_analysis.png`
- `data/derived/timeseries/sji_analysis_timeseries.csv`
- `data/derived/sji/sji_frame_statistics.csv`
- `data/derived/catalogs/sji_event_candidates.csv`

## Practical First Milestone

For the first sanity dataset, the repository should support this sequence cleanly:

1. add one short Level 2 SJI observation
2. build a metadata index
3. inspect one frame with an ROI overlay
4. extract one ROI intensity time series to CSV
5. scale to a small multi-OBS archive

## Notes

- `astropy` is required for FITS header extraction.
- `matplotlib` is required for quicklook plotting.
- `sunpy` is only needed once automated retrieval is added.
- the PyPI package for IRISpy is `irispy-lmsal`, while the import name is `irispy`
- the remote query/download commands use only the Python standard library

## Next Step

The next practical step is to harden the raw-storage scheme for repeated `obsid` values across different `obs_dir` windows, then add a third SJI 1400 observation and merge per-OBS event outputs into one first-pass catalog.
