# Project Layout

This repository is organized around one rule: **raw Level 2 FITS stays untouched, everything else is derived**.

## Directory Intent

`data/raw/iris/`

- source-of-truth archive for original Level 2 FITS or FITS.GZ files
- recommended convention: one subdirectory per `obs_dir`

`data/metadata/`

- lightweight tables for file discovery and reproducibility
- default output: `iris_file_index.csv`

`data/derived/sji/`

- SJI cubes, normalized subsets, quicklook cutouts, or analysis-ready arrays
- one-row per-OBS analysis summaries such as `sji_analysis_summary_<obs_dir>.csv`
- pair-comparison tables such as `sji_obs_pair_comparison_<first>__<second>.csv`
- forced-ROI pair-audit reruns under `pair_audits/<first>__<second>/`

`data/derived/spec/`

- spectroscopy cutouts or line-window subsets for later fitting

`data/derived/catalogs/`

- event catalogs and tabular science outputs
- merged multi-OBS tables should include `obs_dir` when repeated `obsid` values are possible

`data/derived/timeseries/`

- ROI intensity tracks, per-event summaries, or intermediate signal products

`reports/figures/`

- plots intended for communication, papers, or project reports
- pair-audit figures can live under `reports/figures/pair_audits/<first>__<second>/`

## Why This Layout

- raw and derived products stay physically separated
- metadata indexing can be rerun without touching source files
- the SJI-only workflow remains simple
- spectroscopy can be added later without restructuring the project

## File-Naming Guidance

Keep original IRIS filenames unchanged inside the raw archive.

For derived products, prefer names that include:

- `obs_dir` for per-observation products
- `obsid`
- product family such as `sji` or `spec`
- channel or line window
- time span or raster identifier when relevant

Example:

```text
20130903_080941_4000257165_sji1400_roi_timeseries.csv
20130903_080941_4000257165_siiv1403_fit_map.npy
```
