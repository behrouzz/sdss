**Author:** [Behrouz Safari](https://behrouzz.github.io/)<br/>
**License:** [MIT](https://opensource.org/licenses/MIT)<br/>

# sdss
*A python package for retrieving and analysing data from SDSS (Sloan Digital Sky Survey)*

The [Sloan Digital Sky Survey](https://www.sdss.org/) has taken images of a third of the sky and spectra of millions of stars, galaxies and quasars, and made all of them public. This package gives simple access to them from Python:

| You want to... | Use |
|---|---|
| send an SQL query to the SDSS database | `sql2df()`, `sql2table()` |
| list the columns of a table | `sql_columns()` |
| decode the identifiers of objects and spectra | `decode_objid()`, `decode_specid()` |
| get the data of one object of the images | `PhotoObj` |
| see a region of the sky and find its objects | `Region`, `img_cutout()`, `show_object()` |
| get a spectrum of SDSS-I to SDSS-IV | `SpecObj`, `show_spect()` |
| get a spectrum of SDSS-V | `sdssv_spec_url()`, `spec_file_df()` |
| work with the original images (frames) and measure fluxes | `sdss.photometry` |
| download any file of the SAS, with automatic mirrors | `sas_get()` |
| choose the data release or the file server | `set_release()`, `set_sas_url()` |

By default, everything uses the latest data release, **DR20**.


## Installation

Install the latest version of *sdss* from [PyPI](https://pypi.org/project/sdss/):

    pip install sdss

Requirements are *numpy*, *requests*, *Pillow*, *matplotlib*, *pandas* and *astropy*. Python 3.9 or later is needed.


## Where are the data?

The SDSS keeps its data in two places, and this package uses both:

1. **The SkyServer** is the database of the catalogues: one row per object or per spectrum, with all the measured values. You query it with SQL. Its *Schema Browser* describes every table and column: [skyserver.sdss.org/dr20/MoreTools/browser](https://skyserver.sdss.org/dr20/MoreTools/browser)
2. **The Science Archive Server (SAS)** keeps the files: images, spectra and large tables, as FITS files: [data.sdss.org/sas/dr20](https://data.sdss.org/sas/dr20/)

The usual way of working is: first select interesting objects with a query, then download the files you need for them.


## SQL queries

### sql2df: the result as a pandas DataFrame

```python
from sdss import sql2df

df = sql2df("""
SELECT TOP 5 objID, ra, dec, type, g, r
FROM PhotoObj
WHERE r BETWEEN 15 AND 15.01
ORDER BY objID
""")
print(df)
print(df.dtypes)
```

Output:

```
                 objID          ra       dec  type         g         r
0  1237645876862386265  339.065523 -0.963137     6  15.42813  15.00137
1  1237645876865400887  345.998318 -0.976686     6  15.77787  15.00017
2  1237645876867956806  351.843698 -0.907211     6  15.74443  15.00400
3  1237645876869660692  355.625380 -0.860813     6  15.52569  15.00366
4  1237645876871168015  359.046756 -0.956641     6  15.47060  15.00240
objID      int64
ra       float64
dec      float64
type       int64
g        float64
r        float64
dtype: object
```

`PhotoObj` is the table of the objects detected in the images: `type` is 6 for a star and 3 for a galaxy, and `u`, `g`, `r`, `i`, `z` are the magnitudes in the five bands. The columns have their real types, so you can compute with them directly, for example a colour:

```python
df['g_r'] = df['g'] - df['r']
print(df[['objID', 'g_r']])
```

Output:

```
                 objID      g_r
0  1237645876862386265  0.42676
1  1237645876865400887  0.77770
2  1237645876867956806  0.74043
3  1237645876869660692  0.52203
4  1237645876871168015  0.46820
```

### sql2table: the result as an astropy Table

`sql2table()` does the same, but returns an *astropy* `Table`:

```python
from sdss import sql2table

t = sql2table("""
SELECT class, COUNT(*) AS n
FROM SpecObj
GROUP BY class
ORDER BY n DESC
""")
print(t)
```

Output:

```
class     n
------ -------
GALAXY 2965945
   QSO 1105286
  STAR 1041493
```

`SpecObj` is the table of the spectra of SDSS-I to SDSS-IV: about five million spectra of galaxies, quasars (`QSO`) and stars. The spectra of SDSS-V are in the table `spAll`:

```python
t = sql2table("""
SELECT TOP 5 programname, COUNT(*) AS n
FROM spAll
WHERE specprimary = 1
GROUP BY programname
ORDER BY n DESC
""")
print(t)
```

Output:

```
programname   n
----------- ------
    ops_sky 642722
 open_fiber 508838
    ops_std 448300
 mwm_filler 209770
   mwm_halo 201687
```

(`ops_sky` and `ops_std` are calibration fibres, on empty sky and on standard stars; remove them before counting real objects.)

### Errors

If the SkyServer refuses a query, for example because of a mistake in the SQL, you get its message:

```python
sql2df("SELECT nonsense FROM PhotoObj")
```

Output:

```
RuntimeError: SkyServer error (500): Invalid column name 'nonsense'. Arithmetic overflow occurred.
```

### The columns of a table

```python
from sdss import sql_columns

cols = sql_columns('SpecObj')
print(len(cols))
print(cols[:8])
```

Output:

```
195
['specObjID', 'bestObjID', 'fluxObjID', 'targetObjID', 'plateID', 'sciencePrimary', 'sdssPrimary', 'legacyPrimary']
```

### Other data releases

All the functions accept the argument `release`. You can also change the default for all of them with `set_release()`:

```python
import sdss

t = sdss.sql2table("SELECT COUNT(*) AS n FROM SpecObj", release=17)
print(t['n'][0])

sdss.set_release(17)    # from now on, use DR17
```

Output:

```
5112724
```


## Identifiers

An SDSS identifier is not a random number: it encodes where the object or the spectrum comes from.

```python
from sdss import decode_objid, decode_specid

print(decode_objid(1237648720693755918))
print(decode_specid(320932083365079040))
print(decode_specid(12768852975134464000))
```

Output:

```
{'version': 2, 'rerun': 301, 'run': 756, 'camcol': 2, 'first_field': 0, 'field': 427, 'id_within_field': 14}
{'plate': 285, 'fiber_id': 184, 'mjd': 51930, 'run2d': '26'}
{'plate': 11341, 'fiber_id': 80, 'mjd': 58428, 'run2d': 'v5_13_2'}
```

- An `objID` gives the place of the object in the images: the *run* (one scan of the sky), the *camcol* (column of the camera, 1 to 6) and the *field* (a piece of the run).
- A `specObjID` gives the plate, the date of observation (MJD) and the fibre of the spectrum, and the version of the software (`run2d`).


## Objects of the images: PhotoObj

```python
from sdss import PhotoObj

obj = PhotoObj(1237648720693755918)
print(obj.run, obj.camcol, obj.field)    # decoded from the objID

obj.download()                           # query the SkyServer
print(obj.type)
print(obj.ra, obj.dec)
print(obj.mag)
print(obj.specObjID)
```

Output:

```
756 2 427
GALAXY
179.689293428393 -0.454379058425512
{'u': 19.09722, 'g': 17.60256, 'r': 16.82659, 'i': 16.43768, 'z': 16.14087}
320932083365079040
```

The object has a spectrum, whose identifier is `specObjID` (0 means no spectrum). To see the object:

```python
import matplotlib.pyplot as plt

img = obj.cutout_image(scale=0.2, width=300, height=300)
plt.imshow(img)
plt.axis('off')
plt.show()
```

![PhotoObj image](https://raw.githubusercontent.com/behrouzz/sdss/main/docs/images/photoobj.png)

`scale` is the size of a pixel in arcseconds (the SDSS images have 0.396″ per pixel), and `width`, `height` the size of the image in pixels. `obj.show()` does the same in one line.


## Regions of the sky

A `Region` is a small part of the sky, around a position (in degrees), with a field of view `fov` (in degrees):

```python
from sdss import Region

reg = Region(179.689293, -0.454379, fov=0.033)
reg.show()
```

![Region show](https://raw.githubusercontent.com/behrouzz/astronomy/main/images/Region-show.png)

To see the image in the three bands *g*, *r* and *i* (green, red, infrared) separately:

```python
reg.show3b()
```

![Region show3b](https://raw.githubusercontent.com/behrouzz/astronomy/main/images/Region-show3b.png)

To find the objects of the region, sorted by their distance from the centre (in arcminutes):

```python
objs = reg.nearest_objects()
print(len(objs))
print(objs[['objID', 'type', 'distance', 'g', 'r']].head())
```

Output:

```
27
                 objID  type  distance         g         r
0  1237648720693755918     3  0.000026  17.60256  16.82659
1  1237648673430307024     3  0.001499  17.59479  16.80324
2  1237648720693755919     3  0.151578  21.36761  21.11342
3  1237648673430307025     3  0.151588  21.25284  20.94795
4  1237648673430307026     6  0.159699  23.89039  22.74479
```

(The first two rows are the same galaxy, observed in two different runs.) And to find the objects with a spectrum, here within 3 arcminutes:

```python
sp = reg.nearest_spects(radius=3)
print(sp[['specObjID', 'class', 'redshift', 'distance']])
```

Output:

```
             specObjID   class  redshift  distance
0   320932083365079040  GALAXY  0.094841  0.001048
1   320942253847635968  GALAXY  0.083809  2.143606
2  4326862017850005504    STAR  0.000604  2.355292
3  3284333942458574848    STAR  0.000193  2.532620
```

### Image cutouts

`img_cutout()` returns a colour image of any part of the sky covered by the SDSS, as a numpy array. The option `opt` adds drawings on the image: `G` a grid, `L` a label, `P` the objects of the images, `S` the objects with a spectrum (see the [list of options](https://skyserver.sdss.org/dr20/en/help/docs/api.aspx)). Here is the galaxy M101, with a grid:

```python
import matplotlib.pyplot as plt
from sdss import img_cutout

img = img_cutout(ra=210.80227, dec=54.34895, scale=1.5, width=500,
                 height=500, opt='G')
plt.imshow(img)
plt.axis('off')
plt.show()
```

![M101](https://raw.githubusercontent.com/behrouzz/sdss/main/docs/images/cutout_m101.png)

`show_object(objID)` shows the image of an object from its `objID`.


## Spectra of SDSS-I to SDSS-IV: SpecObj

```python
from sdss import SpecObj

spec = SpecObj(320932083365079040)
print(spec.plate, spec.mjd, spec.fiberID, spec.run2d)    # decoded

spec.download()                                          # query the SkyServer
print(spec.mainClass, spec.subClass, spec.z, spec.zWarning)
print(spec.bestObjID, spec.survey)
print(spec.spec_url())
```

Output:

```
285 51930 184 26
GALAXY STARFORMING 0.09484052 0
1237648720693755918 sdss
https://data.sdss.org/sas/dr20/spectro/sdss/redux/26/spectra/lite/0285/spec-0285-51930-0184.fits
```

The spectrum is a star-forming galaxy at redshift z = 0.0948. `zWarning` is 0, which means that no problem was found: always check it before you trust a redshift. `bestObjID` is the `objID` of the object in the images (the galaxy of the previous sections), and `spec_url()` gives the address of the FITS file.

`spec_df()` reads the spectrum as a DataFrame, with the wavelength (in ångström), the flux, its inverse variance `ivar` (1 / uncertainty²) and the model fitted by the SDSS software:

```python
import matplotlib.pyplot as plt

df = spec.spec_df()
print(df.head())

plt.plot(df['wavelength'], df['flux'], color='0.6', lw=0.6, label='flux')
plt.plot(df['wavelength'], df['model'], color='k', lw=1, label='model')
plt.xlabel('Wavelength (Å)')
plt.ylabel('Flux (1e-17 erg/s/cm²/Å)')
plt.legend()
plt.show()
```

Output:

```
    wavelength       flux      ivar     model
0  3801.018876   4.972567  0.021463  7.549090
1  3801.893295  11.401632  0.028057  7.506349
2  3802.770004   4.585463  0.035078  7.429691
3  3803.644826   7.781948  0.034733  7.438182
4  3804.521938   8.624151  0.036662  7.160086
```

![Spectrum](https://raw.githubusercontent.com/behrouzz/sdss/main/docs/images/spectrum.png)

The strong emission line near 7190 Å is the Hα line of hydrogen (6565 Å), shifted by the redshift.

Other methods:

- `spec.download_spec(path='data')` saves the FITS file in the folder `data` (`lite=False` for the full file, with the individual exposures; `fits=False` for a CSV file);
- `spec.show_spec()` shows the small image of the spectrum made by the SkyServer, and `show_spect(specObjID)` a large one.


## Spectra of SDSS-V

Since 2020, the SDSS uses robots instead of plates, and its spectra (table `spAll`) are identified by their **field**, **MJD** and **catalogid**. First find the spectra with a query, for example the bright quasars at redshift 2.2 to 2.4:

```python
from sdss import sql2table

q = sql2table("""
SELECT TOP 3 sdss_id, field, mjd, catalogid, z
FROM spAll
WHERE class = 'QSO' AND subclass = 'BROADLINE'
    AND z BETWEEN 2.2 AND 2.4 AND zwarning = 0 AND specprimary = 1
ORDER BY sn_median_all DESC
""")
print(q)
```

Output:

```
sdss_id  field   mjd      catalogid        z
-------- ------ ----- ----------------- --------
71062388 104646 59844 27021597926478872 2.282464
61917156  15237 59256        4351905087  2.22806
57551118  15021 59165        4554383539  2.28178
```

Then `sdssv_spec_url()` gives the address of the file, and `spec_file_df()` reads it:

```python
import matplotlib.pyplot as plt
from sdss import sdssv_spec_url, spec_file_df

row = q[0]
url = sdssv_spec_url(row['field'], row['mjd'], row['catalogid'])
print(url)

df = spec_file_df(url)
smooth = df['flux'].rolling(5, center=True).mean()
plt.plot(df['wavelength'], smooth, color='k', lw=0.7)
plt.xlabel('Observed wavelength (Å)')
plt.ylabel('Flux (1e-17 erg/s/cm²/Å)')
plt.title(f"Quasar sdss_id {row['sdss_id']}, z = {row['z']:.3f}")
plt.show()
```

Output:

```
https://data.sdss.org/sas/dr20/spectro/boss/redux/v6_2_1/spectra/daily/lite/104XXX/104646/59844/spec-104646-59844-27021597926478872.fits
```

![Quasar](https://raw.githubusercontent.com/behrouzz/sdss/main/docs/images/quasar.png)

The broad emission lines of the quasar are far from their rest wavelengths: the Lyman-α line of hydrogen, emitted at 1216 Å in the ultraviolet, is observed near 4000 Å. `spec_file_df()` reads any SDSS spectrum file, of any phase.


## Photometry with the original images

The module `sdss.photometry` works with the original images of the SDSS, called *frames*: FITS files of 2048 × 1489 pixels, one per band, and colour JPEG versions. Let's take a star and download its frame in the *r* band and in colour:

```python
from sdss.photometry import (frame_filename, obj_frame_url, download_file,
                             unzip, get_df, df_radec2pixel, obj_from_jpg,
                             flux)

objid = 1237646587710013563
print(frame_filename(objid))
print(obj_frame_url(objid, 'r'))
print(obj_frame_url(objid, 'irg', jpg=True))

download_file(obj_frame_url(objid, 'r'), 'data/')
unzip('data/' + frame_filename(objid) + '.fits.bz2')
download_file(obj_frame_url(objid, 'irg', jpg=True), 'data/')
```

Output:

```
frame-r-000259-5-0494
https://data.sdss.org/sas/dr20/prior-surveys/sdss4-dr17-eboss/photoObj/frames/301/259/5/frame-r-000259-5-0494.fits.bz2
https://data.sdss.org/sas/dr20/prior-surveys/sdss4-dr17-eboss/photoObj/frames/301/259/5/frame-irg-000259-5-0494.jpg
```

The FITS file is compressed (`.bz2`): `unzip()` decompresses it. `get_df()` queries all the stars of the frame, and `df_radec2pixel()` adds their positions in pixels, computed with the WCS of the FITS file:

```python
fits_file = 'data/' + frame_filename(objid) + '.fits'
jpg_file = fits_file.replace('-r-', '-irg-').replace('.fits', '.jpg')

stars = get_df(objid)
stars = df_radec2pixel(df=stars, fits_file=fits_file)
print(len(stars))
print(stars.head(3))
```

Output:

```
870
                 objid         ra  ...        ra_px      dec_px
0  1237646587710014865  80.591294  ...   485.451728  663.738995
1  1237646587710013922  80.524720  ...  1697.025294   57.853045
2  1237646587710013924  80.526903  ...   410.446499   78.304382

[3 rows x 8 columns]
```

`obj_from_jpg()` cuts a small image (100 × 100 pixels) centred on our star from the colour frame:

```python
import matplotlib.pyplot as plt

star = obj_from_jpg(jpg_file=jpg_file, df=stars, objid=objid)
plt.imshow(star)
plt.axis('off')
plt.show()
```

![Star](https://raw.githubusercontent.com/behrouzz/sdss/main/docs/images/star.png)

Finally, `flux()` measures the light of the star in a circle (an *aperture*) of a given radius, and subtracts the light of the sky, measured in a ring around it. Let's find the best aperture:

```python
data = star[:, :, 0]
center = (data.shape[1] // 2, data.shape[0] // 2)
radii = range(2, 13)
fluxes = [flux(data, center, r)[1] for r in radii]

plt.plot(radii, fluxes, 'o-')
plt.xlabel('Radius of the aperture (pixels)')
plt.ylabel('Flux minus sky')
plt.grid()
plt.show()
```

![Aperture](https://raw.githubusercontent.com/behrouzz/sdss/main/docs/images/aperture.png)

The flux grows with the radius, until the circle contains all the light of the star: beyond about 10 pixels, a larger circle adds only sky. (The pixels of a JPEG image are not calibrated: for real measurements, use the FITS file, whose pixels are in *nanomaggies*.)

Other functions of the module: `frame_url(run, camcol, field, band)` gives the address of any frame, `frames_url(run)` the page listing all the frames of a run, and `star_flux()` and `mean_sky_flux()` the two parts of `flux()`.


## Other tools

```python
from sdss import hmsdms_to_deg, manga_ancillary
from sdss.refs import photo_types

print(hmsdms_to_deg('06 45 08.91728 -16 42 58.0171'))   # Sirius
print(photo_types['3'], photo_types['6'])
print(manga_ancillary[13])
```

Output:

```
(101.28715533333333, -16.71611586111111)
GALAXY STAR
Milky Way Analogs
```

- `hmsdms_to_deg()` converts a position written in hours, minutes, seconds and degrees, minutes, seconds into degrees;
- `photo_types` gives the meaning of the column `type` of `PhotoObj`;
- `manga_ancillary` gives the names of the ancillary programmes of the MaNGA survey.


## The file server

The files are downloaded from the official server, `https://data.sdss.org/sas/`. The same files are also served by mirrors, at `https://drN.sdss.org/sas/` (for example `https://dr20.sdss.org/sas/`). You do not need to do anything: **if the official server does not answer, the package automatically downloads the file from the mirror of its data release** (`dr17.sdss.org` for a file of DR17, for example), then from the mirror of the latest release. The server that worked is used first for the next downloads, so only the first download waits (15 seconds) for the official server.

All the functions that download files use `sas_get()`, which you can also use for any other file of the SAS:

```python
import sdss

r = sdss.sas_get('https://data.sdss.org/sas/dr20/spectro/sdss/redux/26/spectra/lite/0285/spec-0285-51930-0184.fits')
with open('spec-0285-51930-0184.fits', 'wb') as f:
    f.write(r.content)
```

If you have your own copy of the SAS, or prefer a given server, choose it with `set_sas_url()`; it will then be tried first:

```python
sdss.set_sas_url('https://dr20.sdss.org/sas/')
```


## Changes in version 2.0.0

- The default data release is DR20 (`set_release()` and the argument `release` choose another one).
- `sql2df()` returns columns with their real types (numbers are no longer strings), sends any SQL correctly, and raises a `RuntimeError` with the message of the SkyServer.
- New `sql2table()`, which returns an astropy `Table`.
- `SpecObj` gives the right addresses of the files of all spectra of SDSS-I to SDSS-IV (also BOSS and eBOSS); `spec_df()` reads the spectrum from its FITS file; new attribute `survey`.
- New `sdssv_spec_url()` and `spec_file_df()` for the spectra of SDSS-V.
- Downloads switch automatically to the mirrors of the SAS when `data.sdss.org` does not answer (`sas_get()`, `set_sas_url()`).
- `decode_specid()` returns `run2d` as a string, such as `'26'` or `'v5_13_2'`.
- `hmsdms_to_deg()` is correct for negative declinations; the frame addresses of `sdss.photometry` work with DR20.
- The function `download_frame()`, which no longer worked, was removed: use `sdss.photometry`.
