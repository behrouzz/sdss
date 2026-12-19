import binascii, io, re, warnings
import requests
import matplotlib.pyplot as plt
import pandas as pd
from PIL import Image
import numpy as np

# data release used when a function is called without `release`
RELEASE = 20


def set_release(release):
    """Choose the data release used by default (for example 17 or 20)"""
    global RELEASE
    RELEASE = int(release)


# address of the Science Archive Server (SAS), where the files are
SAS_URL = "https://data.sdss.org/sas/"


def set_sas_url(url):
    """
    Choose the address of the Science Archive Server, for example
    'https://dr20.sdss.org/sas/'. Usually not needed: when the server does
    not answer, the downloads try its mirrors automatically (see sas_get).
    """
    global SAS_URL
    SAS_URL = url if url.endswith('/') else url + '/'


# The same files are also served at https://drN.sdss.org/sas/ (N = 9 to
# 20); each of these addresses gives access to all the releases.
LATEST_RELEASE = 20
OFFICIAL_SAS = "https://data.sdss.org/sas/"
_SAS_PATTERN = re.compile(r'^https?://(data|dr\d+)\.sdss\.org/sas/(.*)$')
# the address that answered last time, tried first by the next downloads
_working_sas = None


def sas_mirrors(release):
    """Addresses of the SAS to try, in order, for a file of a release"""
    chosen = SAS_URL if SAS_URL != OFFICIAL_SAS else None   # set_sas_url
    urls = [chosen, _working_sas, OFFICIAL_SAS,
            f"https://dr{release}.sdss.org/sas/",
            f"https://dr{LATEST_RELEASE}.sdss.org/sas/"]
    return list(dict.fromkeys(u for u in urls if u))


def sas_get(url, timeout=300, connect_timeout=15):
    """
    Download a file of the Science Archive Server (SAS)

    If the server does not answer (no connection, time-out or server
    error), the same file is downloaded from the mirrors of the SAS:
    https://drN.sdss.org/sas/ for the release N of the file, then the
    mirror of the latest release. The address that worked is tried first
    the next time. Other addresses are downloaded normally.

    Returns:
        requests.Response
    """
    global _working_sas
    match = _SAS_PATTERN.match(url)
    if url.startswith(SAS_URL):
        path = url[len(SAS_URL):]
    elif match:
        path = match.group(2)
    else:
        response = requests.get(url, timeout=timeout)
        response.raise_for_status()
        return response

    release = re.match(r'dr(\d+)/', path)
    release = int(release.group(1)) if release else LATEST_RELEASE
    errors = []
    for base in sas_mirrors(release):
        try:
            response = requests.get(base + path,
                                    timeout=(connect_timeout, timeout))
        except (requests.ConnectionError, requests.Timeout) as e:
            errors.append(f'{base}: {type(e).__name__}')
            continue
        if response.status_code >= 500:
            errors.append(f'{base}: HTTP {response.status_code}')
            continue
        # a missing file (404) is missing on the mirrors too
        response.raise_for_status()
        _working_sas = base
        return response
    raise requests.ConnectionError(
        f'No server of the SAS answered for {path}: ' + '; '.join(errors))


def get_release(release=None):
    return RELEASE if release is None else int(release)


def skyserver_url(release=None):
    return f"https://skyserver.sdss.org/dr{get_release(release)}/"


def hmsdms_to_deg(hmsdms):
    """
    Convert HMS (hours, minutes, seconds) and DMS (degrees, minutes, seconds) to
    RA, DEC in decimal degrees.

    Example:
        hmsdms_to_deg('06 45 08.91728 -16 42 58.0171')
    Return:
        (101.28715533333333, -16.71611586111111)
    """
    ls = hmsdms.split()
    ra_h = int(ls[0])
    ra_m = int(ls[1])
    ra_s = float(ls[2])
    dec_d = abs(int(ls[3]))
    dec_m = int(ls[4])
    dec_s = float(ls[5])

    ra = 15*ra_h + 15*ra_m/60 + 15*ra_s/3600
    dec = dec_d + dec_m/60 + dec_s/3600
    if ls[3].startswith('-'):   # also for '-00'
        dec = -dec

    return ra, dec

def decode_objid(obj_id):
    if isinstance(obj_id, str):
        obj_id = int(obj_id)
    b = bin(int(obj_id))[2:].zfill(64)
    dc = {}
    dc['version'] = int(b[1:5], 2)
    dc['rerun'] = int(b[5:16], 2)
    dc['run'] = int(b[16:32], 2)
    dc['camcol'] = int(b[32:35], 2)
    dc['first_field'] = int(b[35], 2)
    dc['field'] = int(b[36:48], 2)
    dc['id_within_field'] = int(b[48:], 2)
    return dc

def decode_specid(spec_id):
    """
    Decode a specObjID of the SDSS-I to SDSS-IV spectra (table SpecObj)

    run2d is returned as in the table SpecObj: '26', '103', '104' for the
    first spectra, and 'vN_M_P' (for example 'v5_13_2') for BOSS and eBOSS.
    """
    if isinstance(spec_id, str):
        spec_id = int(spec_id)
    b = bin(int(spec_id))[2:].zfill(64)
    dc = {}
    dc['plate'] = int(b[:14], 2)
    dc['fiber_id'] = int(b[14:26], 2)
    dc['mjd'] = int(b[26:40], 2) + 50000
    run2d = int(b[40:54], 2)
    if run2d in (26, 103, 104):
        dc['run2d'] = str(run2d)
    else:
        n, rest = divmod(run2d, 10000)
        m, p = divmod(rest, 100)
        dc['run2d'] = f'v{n+5}_{m}_{p}'
    return dc


# ---------- SQL queries ----------

def sql_csv(script, release=None):
    """
    Send an SQL query to the SkyServer web service; return the CSV text

    The first line of the text is '#Table1'. An error of the server, for
    example a mistake in the SQL, raises a RuntimeError with its message.
    """
    url = skyserver_url(release) + "SkyServerWS/SearchTools/SqlSearch"
    response = requests.get(url, params={'cmd': script, 'format': 'csv'},
                            timeout=600)
    text = response.text
    if response.ok and text.startswith('#Table1'):
        return text
    try:
        message = response.json()['ErrorMessage']
    except (ValueError, KeyError, TypeError):
        message = text[:500]
    # the server often repeats lines of its message
    lines = [x.strip() for x in str(message).splitlines() if x.strip()]
    message = ' '.join(dict.fromkeys(lines))
    raise RuntimeError(f'SkyServer error ({response.status_code}): {message}')


def sql2df(script, release=None):
    """
    Send an SQL query to the SDSS SkyServer; return a pandas DataFrame

    The columns have their real types (int, float or str).

    Arguments:
        script (str): SQL query
        release (int): data release (default: 20, see set_release)
    """
    text = sql_csv(script, release)
    return pd.read_csv(io.StringIO(text), skiprows=1)


def sql2table(script, release=None):
    """
    Send an SQL query to the SDSS SkyServer; return an astropy Table

    Arguments:
        script (str): SQL query
        release (int): data release (default: 20, see set_release)
    """
    from astropy.table import Table
    text = sql_csv(script, release)
    with warnings.catch_warnings():
        # identifiers larger than 2**63 (for example the specObjID of BOSS
        # spectra) are first read as strings; they are converted below
        warnings.filterwarnings('ignore', message='OverflowError converting')
        table = Table.read(text, format='ascii.csv', comment='#')
    for name in table.colnames:
        col = table[name]
        if col.dtype.kind == 'U' and len(col) > 0 and \
                all(re.fullmatch(r'\d+', str(v)) for v in col):
            table[name] = col.astype(np.uint64)
    return table


def sql_columns(table_name, release=None):
    script = ("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
              f"WHERE TABLE_NAME='{table_name}'")
    df = sql2df(script, release)
    return list(df['COLUMN_NAME'])


# ---------- images ----------

def binimg2array(img_raw):
    img_raw = img_raw[2:]
    img_b = binascii.a2b_hex(img_raw)
    img = Image.open(io.BytesIO(img_b))
    data = np.array(img)
    return data

def get_image(url, params=None):
    response = requests.get(url, params=params, timeout=120)
    response.raise_for_status()
    return plt.imread(io.BytesIO(response.content), format='jpeg')

def img_cutout(ra, dec, scale, width, height, opt='', query='', release=None):
    url = skyserver_url(release) + "SkyServerWS/ImgCutout/getjpeg"
    params = {'ra': ra, 'dec': dec, 'scale': scale,
              'width': width, 'height': height}
    if opt != '':
        params['opt'] = opt
    if query != '':
        params['query'] = query
    return get_image(url, params)

def show_spect(specObjID, figsize=(15,20), release=None):
    url = skyserver_url(release) + "en/get/SpecById.ashx"
    data = get_image(url, {'id': specObjID})
    fig, ax = plt.subplots(figsize=figsize)
    ax.imshow(data)
    plt.show()

def show_object(objID, scale=0.1, width=300, height=300, figsize=(10,10),
                release=None):
    script = f"SELECT TOP 1 ra,dec FROM PhotoObj WHERE objID={objID}"
    df = sql2df(script, release)
    ra, dec = df['ra'].iloc[0], df['dec'].iloc[0]
    data = img_cutout(ra, dec, scale=scale, width=width, height=height,
                      release=release)
    fig, ax = plt.subplots(figsize=figsize)
    ax.imshow(data)
    plt.show()
