import io
import requests
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from . import utils
from .utils import (decode_objid, decode_specid, sql2df, binimg2array,
                    img_cutout, get_release)
from .refs import photo_types


class PhotoObj:
    def __init__(self, objID, release=None):

        self.objID = str(objID)
        self.release = release

        dc = decode_objid(objID)
        self.sky_version = dc['version']
        self.rerun = dc['rerun']
        self.run = dc['run']
        self.camcol = dc['camcol']
        self.field = dc['field']
        self.id_in_field = dc['id_within_field']

        self.specObjID = None
        self.ra = None
        self.dec = None
        self.mag = None
        self.type = None
        self.dist2sel = None
        self.downloaded = False

    def download(self, get_image=False):
        script = "SELECT specObjID,ra,dec,u,g,r,i,z,type "
        script = script + f"FROM PhotoObj WHERE objID={self.objID}"
        df = sql2df(script, self.release)
        if len(df)>0:
            # one column at a time: a row of a DataFrame would turn the
            # large identifiers into floats and lose their last digits
            row = {c: df[c].iloc[0] for c in df.columns}
            self.specObjID = row['specObjID']
            self.ra = float(row['ra'])
            self.dec = float(row['dec'])
            self.mag = {b: float(row[b]) for b in 'ugriz'}
            self.type = photo_types[str(int(row['type']))]
            if get_image:
                self.img_array = self.cutout_image()
        self.downloaded = True

    def cutout_image(self, scale=0.1, width=300, height=300):
        if not self.downloaded:
            self.download()
        if self.ra is None:
            raise Exception('Photo object not found!')
        data = img_cutout(ra=self.ra, dec=self.dec, scale=scale,
                          width=width, height=height, release=self.release)
        return data

    def show(self, scale=0.1, width=200, height=200):
        data = self.cutout_image(scale=scale, width=width, height=height)
        plt.imshow(data)
        plt.axis('off') # new
        plt.show()


class SpecObj:
    """A spectrum of SDSS-I to SDSS-IV (table SpecObj)"""
    def __init__(self, specObjID, release=None):

        self.specObjID = str(specObjID)
        self.release = release

        dc = decode_specid(specObjID)
        self.plate = dc['plate']
        self.fiberID = dc['fiber_id']
        self.mjd = dc['mjd']
        self.run2d = dc['run2d']

        self.bestObjID = None
        self.survey = None
        self.ra = None
        self.dec = None
        self.z = None
        self.zErr = None
        self.zWarning = None
        self.mainClass = None
        self.subClass = None
        self.img = None
        self.dist2sel = None
        self.downloaded = False

        # photoObjs:
        self.mag = None
        self.type = None
        self.run = None
        self.camcol = None
        self.field = None


    def download(self):
        script = f"""SELECT s.bestObjID, s.survey, s.ra, s.dec,
        p.u, p.g, p.r, p.i, p.z, p.type,
        s.z AS redshift, s.zErr, s.zWarning, s.class, s.subClass, s.img
        FROM SpecObj AS s
        LEFT JOIN PhotoObj AS p ON s.bestObjID=p.objID
        WHERE s.specObjID={self.specObjID}"""
        df = sql2df(script, self.release)
        if len(df)>0:
            row = {c: df[c].iloc[0] for c in df.columns}
            self.bestObjID = row['bestObjID']
            self.survey = row['survey']
            self.ra = float(row['ra'])
            self.dec = float(row['dec'])
            self.mag = {b: float(row[b]) for b in 'ugriz'}
            if pd.notna(row['type']):
                self.type = photo_types[str(int(row['type']))]
            self.z = float(row['redshift'])
            self.zErr = float(row['zErr'])
            self.zWarning = int(row['zWarning'])
            self.mainClass = row['class']
            self.subClass = row['subClass']
            self.img = row['img']
        self.downloaded = True

    def show_spec(self, figsize=None):
        if not self.downloaded:
            self.download()
        if figsize is None:
            fig, ax = plt.subplots()
        else:
            fig, ax = plt.subplots(figsize=figsize)
        data = binimg2array(self.img)
        ax.imshow(data, cmap='gray')
        plt.axis('off') # new
        plt.show()

    def spec_url(self, path='', lite=True):
        """Address of the FITS file of the spectrum on the SAS"""
        release = get_release(self.release)
        legacy = self.run2d in ('26', '103', '104')
        plate = str(self.plate).zfill(4)
        fiber = str(self.fiberID).zfill(4)
        if release > 17:
            redux = 'spectro/sdss/redux'
        elif legacy:
            redux = 'sdss/spectro/redux'
        else:
            redux = 'eboss/spectro/redux'
        if lite:
            folder = 'spectra/lite'
        elif legacy or release < 16:
            folder = 'spectra'
        else:
            folder = 'spectra/full'
        filename = f"spec-{plate}-{self.mjd}-{fiber}.fits"
        return (f"{utils.SAS_URL}dr{release}/{redux}/{self.run2d}/{folder}/{plate}/"
                + filename)

    def download_spec(self, path='', filename=None, lite=True, fits=True):
        if len(path)>0:
            if path[-1]!='/':
                path = path + '/'
        if fits:
            url = self.spec_url(lite=lite)
            if filename is None:
                filename = url.split('/')[-1]
            response = requests.get(url, timeout=300)
            response.raise_for_status()
            with open(path+filename, 'wb') as f:
                f.write(response.content)
        else:
            if filename is None:
                filename = f"spec-{self.plate}-{self.mjd}-{self.fiberID}.csv"
            self.spec_df().to_csv(path+filename, index=False)

    def spec_df(self):
        """The spectrum as a DataFrame: wavelength (angstrom), flux, ivar, model"""
        return spec_file_df(self.spec_url(lite=True))


def sdssv_spec_url(field, mjd, catalogid, run2d='v6_2_1', release=None):
    """
    Address of the FITS file of an SDSS-V spectrum (table spAll) on the SAS

    Arguments:
        field, mjd, catalogid (int): the identifiers of the spectrum
        run2d (str): version of the processing (v6_2_1 for DR20)
        release (int): data release (default: 20, see set_release)
    """
    field, mjd = int(field), int(mjd)
    return (f"{utils.SAS_URL}dr{get_release(release)}/spectro/boss/redux/{run2d}/"
            f"spectra/daily/lite/{field // 1000:03d}XXX/{field:06d}/{mjd}/"
            f"spec-{field:06d}-{mjd}-{int(catalogid)}.fits")


def spec_file_df(url):
    """
    Read the spectrum of an SDSS spectrum file (HDU COADD) as a DataFrame,
    with the columns wavelength (angstrom), flux, ivar and model
    """
    from astropy.io import fits
    response = requests.get(url, timeout=300)
    response.raise_for_status()
    with fits.open(io.BytesIO(response.content)) as hdul:
        data = hdul['COADD'].data
        names = {n.lower(): n for n in data.columns.names}
        return pd.DataFrame({
            'wavelength': 10**np.asarray(data[names['loglam']], dtype=float),
            'flux': np.asarray(data[names['flux']], dtype=float),
            'ivar': np.asarray(data[names['ivar']], dtype=float),
            'model': np.asarray(data[names['model']], dtype=float),
            })
