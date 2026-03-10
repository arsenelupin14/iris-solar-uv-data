# IRIS Solar UV Data

An astrophysics + scientific computing project for working with **IRIS Level 2 solar ultraviolet data**, with an initial focus on **Slit-Jaw Images (SJI)** and a later expansion path toward synchronized **spectroscopy + imaging** workflows.

## Core Problem

IRIS data are scientifically rich but operationally easy to mishandle. FITS products are multi-extension, spectroscopy volumes grow quickly, and project structure becomes messy unless raw files, metadata tables, and derived analysis products are separated from the start.

## Scientific Focus

IRIS observes the **chromosphere** and **transition region**, making it a strong instrument for projects at the intersection of:

- astrophysics
- scientific computing
- reproducible data pipelines
- data-intensive workflow design

The two main IRIS data families are:

1. **Slit-Jaw Images (SJI)**  
   Time-resolved ultraviolet imaging in channels such as **1330, 1400, 2796, and 2830 Å**.

2. **Spectrograph Data**  
   Raster or sit-and-stare spectroscopy for extracting spectral structure, line evolution, and spatial-spectral relationships.

## Initial Project Direction

This project starts with a practical, analysis-ready path:

- use **Level 2 calibrated IRIS products** as the default starting point
- start with an **SJI-first workflow** because it is the cleanest and fastest path to a usable pipeline
- begin with **SJI 1400 Å** as the likely first channel for transition-region activity
- keep the architecture flexible enough for a later **SJI + spectroscopy** synchronization workflow

## Data Products to Manage

### Raw Archive

Preserve the original Level 2 FITS products as the raw source of truth.

Suggested layout:

```text
data/
  raw/
    iris/
      <obsid>/
        *.fits.gz
```

### Metadata Table

Each file should have a lightweight metadata record, ideally in **Parquet** or **CSV**, containing fields such as:

- `obsid`
- `start_time`
- `end_time`
- `product_type` (`SJI` or `SPEC`)
- `channel` or spectral line content
- `cadence`
- `exposure`
- field of view summary
- pointing / WCS summary

### Derived Data Products

Optional derived products should remain separate from raw data:

- **SJI cubes** stored as `zarr`, `numpy memmap`, or another array-friendly format
- **spectroscopy sub-windows** around lines such as **Si IV**, **C II**, or **Mg II**
- event catalogs, region-of-interest time series, and visualization outputs

## Planned Retrieval and Tooling

The intended Python stack is:

- **Astropy** for FITS, WCS, and time handling
- **SunPy** for solar data search and VSO-based retrieval workflows
- **irispy** for IRIS-aware reading and visualization

Retrieval strategy:

- use direct **IRIS Level 2 portal access** when OBS IDs or observing windows are already known
- use **SunPy Fido + VSO** when automated search and download are reliable in the environment

## Planned Output Modes

### 1. SJI-Based Event Detection

Likely first use case:

- short observational segments from SJI 1400 Å
- event detection for brightenings or related transition-region activity
- outputs such as:
  - event catalogs
  - ROI intensity tracks
  - overlay figures

### 2. Spectroscopy + Imaging Expansion

Second-stage direction:

- synchronized spectroscopy with co-temporal SJI
- fitted line-parameter maps
- Doppler or centroid-shift proxies
- time evolution for selected regions

## Immediate Starter Checklist

- choose one concrete use case first: **SJI-only** or **SJI + spectroscopy**
- download **one short OBS ID** as a sanity dataset
- verify the pipeline can:
  - open FITS files
  - plot a single frame
  - extract one ROI intensity series cleanly
- only then scale to a small multi-OBS archive with reproducible metadata and a consistent raw-to-derived layout

## Current Scope

This repository is currently in the **project-definition stage**. The first commit is intentionally lightweight and centered on documenting:

- the scientific motivation
- the data management strategy
- the initial workflow direction
- the roadmap for later ingestion and analysis tooling

## Status

Initial README-only setup before implementing the first ingest and analysis pipeline.
