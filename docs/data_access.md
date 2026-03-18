# Data Access

The repository now includes a simple archive-oriented query/download workflow that does not depend on `sunpy` or `requests`.

## Approach

The script works against the IRIS Level 2 directory structure directly:

```text
<archive-root>/<YYYY>/<MM>/<DD>/<YYYYMMDD_HHMMSS_OBSID>/
```

Inside each observation directory, it looks for files such as:

- `iris_l2_..._SJI_1400_t000.fits.gz`
- `iris_l2_..._raster.tar.gz`
- `iris_l2_..._SDO.tar.gz`

## Commands

Query a date range:

```bash
PYTHONPATH=src python3 -m iris_solar_uv_data query-archive --start-date 2022-04-02
```

Download one observation:

```bash
PYTHONPATH=src python3 -m iris_solar_uv_data download-obs \
  --obs-dir 20220402_041952_3600260076 \
  --sji-channel 1400
```

Generate the first quicklook and ROI time series once one file is local:

```bash
PYTHONPATH=src python3 -m iris_solar_uv_data sji-quicklook \
  --input data/raw/iris/<obs_dir>/iris_l2_..._SJI_1400_t000.fits.gz \
  --roi 200,250,40,40
```

## Output

- query results go to `data/metadata/iris_remote_candidates.csv`
- downloaded files go to `data/raw/iris/<obs_dir>/`

## Why This Script Exists

- it gives a practical first path to acquiring 1 to 3 OBS IDs
- it avoids taking a dependency on `sunpy` before the archive layout is proven
- it matches the repository's current SJI-first stage
