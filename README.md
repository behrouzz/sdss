**Author:** [Behrouz Safari](https://behrouzz.github.io/)<br/>
**License:** [MIT](https://opensource.org/licenses/MIT)<br/>

# sdss
*A python package for retrieving and analysing data from SDSS (Sloan Digital Sky Survey)*

*Important:*<br/>
[CSV](https://skyserver.sdss.org/dr18/en/tools/quicklook/summary.aspx)

## Installation

Install the latest version of *sdss* from [PyPI](https://pypi.org/project/sdss/):

    pip install sdss

Requirements are *numpy*, *requests*, *Pillow*, *matplotlib*, *pandas* and *astropy*. Python 3.9 or later is needed.
Versions before 1.0.0 are not dependent on *astropy*.

## What is new in version 2.0.0

- The default data release is **DR20**. Choose another one with `sdss.set_release(17)`, or with the argument `release` of the functions.
- `sql2df()` returns columns with their real types (numbers are numbers, not strings), sends any SQL correctly (with `+`, `%`, `&`, `#`, ...), and raises a clear error when the SkyServer refuses a query.
- New `sql2table()`: the same as `sql2df()`, but returns an *astropy* `Table`.
- `SpecObj` gives the right addresses of the files for all the spectra of SDSS-I to SDSS-IV (also BOSS and eBOSS), and `spec_df()` reads the spectrum from its FITS file.
- New `sdssv_spec_url()` for the spectra of SDSS-V.
- `decode_specid()` returns `run2d` as a string, like `'26'` or `'v5_13_2'`.
- `hmsdms_to_deg()` is correct for negative declinations.

## Queries

Send an SQL query to the SkyServer with `sql2df` (returns a pandas DataFrame) or `sql2table` (returns an astropy Table):

```python
from sdss import sql2df

df = sql2df("""
SELECT TOP 3 objID, ra, dec, g, r
FROM PhotoObj
WHERE objID BETWEEN 1237648720693755918 AND 1237648720693755920
""")
print(df)
print((df['g'] - df['r']).round(3).tolist())
```

Output:

```
                 objID          ra       dec         g         r
0  1237648720693755918  179.689293 -0.454379  17.60256  16.82659
1  1237648720693755919  179.691094 -0.452608  21.36761  21.11342
2  1237648720693755920  179.688060 -0.451958  22.41618  21.64387
[0.776, 0.254, 0.772]
```

```python
from sdss import sql2table

t = sql2table("SELECT class, COUNT(*) AS n FROM SpecObj GROUP BY class")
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

To query another data release:

```python
import sdss

df = sdss.sql2df("SELECT TOP 10 objID, ra, dec FROM PhotoObj", release=17)

sdss.set_release(17)   # or change the default for all functions
```

## Spectra

A spectrum of SDSS-I to SDSS-IV is a `SpecObj`:

```python
from sdss import SpecObj

s = SpecObj(320932083365079040)
s.download()
print(s.plate, s.mjd, s.fiberID, s.mainClass, s.subClass, s.z)
print(s.spec_url())
```

Output:

```
285 51930 184 GALAXY STARFORMING 0.09484052
https://data.sdss.org/sas/dr20/spectro/sdss/redux/26/spectra/lite/0285/spec-0285-51930-0184.fits
```

`s.spec_df()` returns the spectrum as a DataFrame (wavelength in angstrom, flux, ivar and model), `s.download_spec()` saves the FITS file, and `s.show_spec()` shows the image of the spectrum made by the SkyServer.

The spectra of SDSS-V (table `spAll`) are identified by their field, MJD and catalogid:

```python
from sdss import sdssv_spec_url, spec_file_df

url = sdssv_spec_url(104646, 59844, 27021597926478872)
df = spec_file_df(url)
```

If `data.sdss.org` does not answer, you can use another address for the files:

```python
import sdss

sdss.set_sas_url('https://dr20.sdss.org/sas/')
```

## Quick start

Let's create a Region:

```python
from sdss import Region

ra = 179.689293428354
dec = -0.454379056007667

reg = Region(ra, dec, fov=0.033)
```

To see the image:

```python
reg.show()
```

![alt text](https://raw.githubusercontent.com/behrouzz/astronomy/main/images/Region-show.png)

To see the image in three *gri* filter bands (green, red, infrared) separately:

```python
reg.show3b()
```

![alt text](https://raw.githubusercontent.com/behrouzz/astronomy/main/images/Region-show3b.png)

To find nearest objects:

```python
df_obj = reg.nearest_objects()
```

To find nearest objects with spectrum:

```python
df_sp = reg.nearest_spects()
```

## Photometry example

Let's download a frame, in fits and jpg, and retrieve all of its objects:

```python
from sdss.photometry import frame_filename, obj_frame_url, \
     download_file, unzip, get_df, df_radec2pixel

objid = 1237646587710013563

zip_file = 'data/' + frame_filename(objid) + '.fits.bz2'
fits_file = zip_file[:-4]
jpg_file = fits_file.replace('-r-', '-irg-').replace('fits', 'jpg')

zip_url = obj_frame_url(objid, 'r')
download_file(zip_url, 'data/')
unzip(zip_file)

jpg_url = obj_frame_url(objid, 'irg', jpg=True)
download_file(jpg_url, 'data/')

df = get_df(objid)
df = df_radec2pixel(df=df, fits_file=fits_file)

df.to_csv('data/COMP.csv', index=False)
```

Now we can plot our target image:

```python
import pandas as pd
import matplotlib.pyplot as plt
from sdss.photometry import frame_filename, obj_from_jpg

objid = 1237646587710013563

jpg_file = 'data/' + frame_filename(objid).replace('-r-', '-irg-') + '.jpg'

df = pd.read_csv('data/COMP.csv')

img = obj_from_jpg(jpg_file=jpg_file, df=df, objid=objid)

fig, ax = plt.subplots()
ax.imshow(img)
plt.show()
```

Let's find the best apparture:

```python
from sdss.photometry import flux

data = img[:,:,0]
half = data.shape[0]//2
center = (half, half)

ls_r_star = [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
ls_background = []
ls_real_flux = []
for r_star in ls_r_star:
    background, real_flux = flux(data, center, r_star)
    ls_background.append(background)
    ls_real_flux.append(real_flux)

fig, ax = plt.subplots()
ax.scatter(ls_r_star, ls_real_flux, c='b')
ax.set_xlabel('R star')
ax.set_ylabel('Sky subtracted flux')
plt.grid()
plt.show()
```

See more examples at [astrodatascience.net](https://astrodatascience.net/)
