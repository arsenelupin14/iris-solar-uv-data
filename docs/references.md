# References

Official references used to shape the starter repository:

- IRIS low-level Python guide: <https://iris.lmsal.com/itn41/itn41.pdf>
- IRIS observation lookup via HCR: <https://www.lmsal.com/hek/hcr?cmd=view-recent-events&instrument=iris>
- IRIS data access landing page: <https://iris.lmsal.com/data.html>
- IRISpy package page: <https://pypi.org/project/irispy-lmsal/>
- IRISpy spectral fitting example showing a Level 2 raster URL: <https://irispy-lmsal.readthedocs.io/en/v0.2.5/generated/gallery/spectral_fitting.html>
- IRISpy AIA cube example showing a Level 2 archive URL: <https://irispy-lmsal.readthedocs.io/en/latest/generated/gallery/using_aia_cubes.html>
- NASA mirror example directory listing for Level 2 compressed products: <https://umbra.nascom.nasa.gov/iris/iris_data/level2_compressed/2022/04/02/20220402_041952_3600260076/>

## Why These Matter

- the low-level guide documents the Level 2 FITS structure and standard header usage
- HCR is the practical way to shortlist OBS IDs before download
- the IRIS data page is the starting point for direct archive access
- the PyPI page confirms that the install name is `irispy-lmsal` while the import name is `irispy`
