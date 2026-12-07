# Module Guide

## Module overview

**Cape Cod Remote Sensing and Albedo** introduces how satellite imagery can be used to explore land cover and estimate its contribution to a landscape's reflectivity. Students examine four spectral bands from a Landsat scene of Cape Cod, Massachusetts, review true- and false-color composites, classify pixels into four spectral groups, and estimate area-weighted albedo using representative values for land-cover types.

The central question is: **How can satellite measurements help us recognize land-cover patterns and estimate how much incoming sunlight a landscape reflects?**

The activity follows a familiar remote-sensing investigation, with a short data-science extension on handling missing measurements. The classification and albedo estimates are intentionally simplified and should be interpreted as exploratory results, not a validated land-cover product or direct measurement of broadband albedo.

## Intended audience and prerequisites

Designed for introductory undergraduate courses in Earth system science, environmental science, geography, remote sensing, data science, and related fields. No prior Python or machine-learning experience is expected. Students run short, prepared helper-function calls and concentrate on interpreting maps, tables, and assumptions.

Students benefit from a basic introduction to reflected sunlight, visible and near-infrared wavelengths, land cover, and albedo. The activity can introduce these concepts as needed.

## Learning goals

After completing the activity, students should be able to:

- describe how reflectance differs among spectral bands and land-cover types;
- interpret true-color and false-color satellite composites;
- examine band ranges, missing-data counts, and spatial patterns before analysis;
- distinguish a spectral cluster from a verified land-cover category;
- calculate land-cover proportions and estimate area-weighted albedo using supplied representative values; and

## Data

The activity uses **four bands from a Landsat 7 ETM+ scene covering Cape Cod**, provided as uncompressed GeoTIFFs in `data_tiff/`:

- Band 1: blue
- Band 2: green
- Band 3: red
- Band 4: near-infrared

The teaching dataset samples every third row and column of the original 30 m imagery, resulting in **90 m grid spacing**. This reduction is intentional: it preserves the main geographic features while making browser-based exploration more manageable. Each band has approximately **1.69 million pixels**.

The source raster metadata designates a reflectance value of **zero as missing data**. Missing values occur unevenly among bands and are especially common in near-infrared measurements. Students inspect these patterns before classifying the imagery. Raster values represent spectral reflectance; they are *not* direct measurements of broadband albedo.

The complete-resolution source imagery is not required to run the notebook. Area calculations use the pixel area derived from the GeoTIFF spatial transform, rather than assuming the source pixel size.


## Classroom use

The notebook contains independent visual investigations using short helper-function calls. The instructor may select sections to complement the existing GIS lab. This is an **initial draft for the instructor and TAs to review**, and we will further refine the module materials with the instructor.

## Acknowledgements

We gratefully acknowledge [Faculty Collaborator, Department] for their disciplinary expertise, teaching materials, and guidance in developing this module in collaboration with the CROSSROADS team at Clark University.

This work is supported by the National Science Foundation through the CROSSROADS project (Award #2436765).