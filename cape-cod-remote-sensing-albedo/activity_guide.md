# Activity Guide

## Your investigation

**How can satellite images help us identify land-cover patterns around Cape Cod and estimate how much sunlight the landscape reflects?**

You will work with four bands of satellite imagery. Different surfaces reflect different amounts of visible and near-infrared light. By examining those measurements together, you can learn about water, vegetation, sand, and developed areas—and about the uncertainties in making a land-cover map.

This activity is guided by a Python notebook. **You do not need to write the image-processing or clustering code yourself.** Run the provided cells, examine the figures and tables, and explain your interpretations.

## Before you analyze: Get to know the data

Start by examining the **range of valid reflectance values** and **missing-value counts** for each band. The source metadata marks zero as missing. A location may be missing a measurement in just one band or in several bands.

Study the missing-data maps. Where are most missing pixels? Which band is most affected? Why might this matter when combining four bands to classify the landscape?

The images use a prepared 90 m grid for manageable browser-based analysis. Display colors may be stretched to reveal detail; such a display adjustment does not alter the measured reflectance values.

## Explore spectral reflectance

Display the four grayscale bands: blue, green, red, and near-infrared.

- Compare the appearance of ocean and land among the bands.
- Identify a band in which water is especially dark, and explain why that may happen.
- Describe why different surfaces can have different reflectance profiles.

## Build and compare color composites

Create a **true-color** composite (red, green, blue = Bands 3, 2, 1) and a **false-color** composite (red, green, blue display channels = Bands 4, 3, 2).

Observe ocean water, shallow coastal water, beaches, vegetation, and developed areas. How does a surface's appearance change between the two composites? Why does vegetation often look bright red in the false-color view?

## Create and interpret a land-cover classification

The notebook groups pixels into **four spectral groups** based on their measurements in the four bands. This is an unsupervised classification: groups are based on similarities in the data, not preassigned land-cover names.

Study the classification map **and its legend**. Then inspect the table of median reflectance by group. Near-infrared reflectance is particularly useful for identifying a possible water group.

Assign each group one of these **exact standardized names** for the later calculation:

- `Water`
- `Vegetation`
- `Shoreline / sand`
- `Built Environment`

Replace each placeholder (for example, `"Group 1"`) with a land-cover name, **including removing the group number**. Keep each name inside quotation marks and preserve its capitalization and spaces; copying and pasting is recommended. The calculation later uses these exact names to find representative albedo values.

Your names are **working interpretations**, not independently verified labels. If a group seems to contain more than one surface type, explain that limitation.

## Complete the map using a practical simplification

Pixels missing at least one band cannot be assigned by the original four-band clustering procedure. Most occur in water, so this exercise **simplifies** the classification by assigning the unclassified pixels to the group that most closely represents **water**.

This step is useful for completing the map, but it does not mean every missing pixel is water, and it does **not** recover missing reflectance measurements. Examine the updated map and area table.

## Estimate albedo

**Albedo** is the fraction of incoming solar energy reflected by a surface. Use these representative values for the four categories:

| Land cover | Assumed albedo |
| --- | ---: |
| Water | 0.07 |
| Vegetation | 0.15 |
| Built Environment | 0.30 |
| Shoreline / sand | 0.40 |

Use the notebook to calculate the area and proportion of each category. Then find each category's **area-weighted albedo** (albedo × area proportion) and add those contributions to estimate scene albedo.

Assume **50 units of incoming sunlight**. How much is reflected across the scene? Which land-cover type contributes most to the total, and why? Does the land cover with the highest assumed albedo necessarily contribute the most?

These are estimates based on assigned category albedos—not direct measurements of the scene's broadband albedo.

## Interpret the completed map

Examine the map's title, group legend, north arrow, and scale bar. Describe how its land-cover patterns could be relevant to an Earth-system process or feedback, such as surface warming or the water cycle.

What remains uncertain because of missing measurements, simplified categories, or the absence of independent land-cover reference data?

## Optional extension: Estimate missing values from nearby pixels

Instead of assigning every unclassified pixel to the water group, the notebook can **estimate each missing band measurement from nearby valid values in that same band**. It then uses the *original fitted classification model* to assign those previously unclassified pixels. The original class assignments are not changed.

Compare this new map with the simpler water-assignment map. How many pixels receive different group assignments? What might explain the similarity or difference between the approaches? Why is neither method guaranteed to recover the true land cover?
