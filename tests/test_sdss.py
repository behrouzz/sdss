"""
Tests of the sdss package.

The offline tests replace the SkyServer by fake answers. The online tests
query the real SkyServer and SAS; run them with:  SDSS_ONLINE=1 pytest
"""
import os

import numpy as np
import pytest
import requests

import sdss
from sdss import (decode_objid, decode_specid, hmsdms_to_deg, sql2df,
                  sql2table, SpecObj, sdssv_spec_url)
from sdss.photometry import frame_url, frames_url

online = pytest.mark.skipif(os.environ.get('SDSS_ONLINE') != '1',
                            reason='set SDSS_ONLINE=1 to query the SDSS')


class FakeResponse:
    def __init__(self, text, status=200):
        self.text = text
        self.status_code = status
        self.ok = status < 400
        self.content = text.encode()

    def json(self):
        import json
        return json.loads(self.text)


class FakeServer:
    def __init__(self):
        self.answer = FakeResponse('#Table1\nx\n1\n')
        self.sent = []

    def get(self, url, params=None, timeout=None):
        self.sent.append((url, params))
        return self.answer


@pytest.fixture
def server(monkeypatch):
    """Replace the SkyServer by a fake one"""
    fake = FakeServer()
    monkeypatch.setattr(requests, 'get', fake.get)
    return fake


CSV = ('#Table1\n'
       'specObjID,plate,run2d,class,z,txt\n'
       '12768852975134464000,11341,v5_13_2,QSO,2.5,"a,b"\n'
       '320932083365079040,285,26,GALAXY,0.0948,c\n')


# ---------- queries ----------

def test_sql2df_types(server):
    server.answer = FakeResponse(CSV)
    df = sql2df('SELECT ...')
    assert df['specObjID'].dtype == np.uint64
    assert df['specObjID'].iloc[0] == 12768852975134464000
    assert df['plate'].dtype == np.int64
    assert df['z'].dtype == np.float64
    assert df['txt'].tolist() == ['a,b', 'c']
    assert df['z'].sum() == pytest.approx(2.5948)


def test_sql2table_types(server):
    server.answer = FakeResponse(CSV)
    t = sql2table('SELECT ...')
    assert t['specObjID'].dtype == np.uint64
    assert t['specObjID'][0] == 12768852975134464000
    assert t['plate'].dtype.kind == 'i'
    assert t['z'].dtype.kind == 'f'
    assert list(t['class']) == ['QSO', 'GALAXY']
    # a text column of digits and letters stays text
    assert t['run2d'].dtype.kind == 'U'


def test_query_is_encoded(server):
    sql = "SELECT TOP 1 objID FROM PhotoObj WHERE a = 1 AND b LIKE 'x%&#+'"
    sql2df(sql)
    url, params = server.sent[0]
    assert params == {'cmd': sql, 'format': 'csv'}
    assert url == ('https://skyserver.sdss.org/dr20/'
                   'SkyServerWS/SearchTools/SqlSearch')


def test_release(server):
    sql2df('SELECT 1', release=17)
    assert '/dr17/' in server.sent[-1][0]
    sdss.set_release(18)
    try:
        sql2df('SELECT 1')
        assert '/dr18/' in server.sent[-1][0]
    finally:
        sdss.set_release(20)


def test_server_error(server):
    server.answer = FakeResponse(
        '{"ErrorCode":500,"ErrorMessage":"Invalid column name \'x\'."}', 500)
    with pytest.raises(RuntimeError, match="Invalid column name 'x'"):
        sql2df('SELECT x FROM PhotoObj')


def test_empty_result(server):
    server.answer = FakeResponse('#Table1\nobjID,ra\n')
    assert len(sql2df('SELECT ...')) == 0
    assert len(sql2table('SELECT ...')) == 0



def test_photoobj_keeps_large_identifiers(server):
    server.answer = FakeResponse(
        '#Table1\nspecObjID,ra,dec,u,g,r,i,z,type\n'
        '320932083365079043,179.6,-0.4,19.1,17.6,16.8,16.4,16.1,3\n')
    p = sdss.PhotoObj(1237648720693755918)
    p.download()
    assert p.specObjID == 320932083365079043
    assert p.type == 'GALAXY'
    assert p.mag['r'] == pytest.approx(16.8)

# ---------- identifiers and coordinates ----------

def test_decode_objid():
    dc = decode_objid(1237648720693755918)
    assert (dc['rerun'], dc['run'], dc['camcol'], dc['field']) == \
        (301, 756, 2, 427)
    assert decode_objid('1237648720693755918') == dc
    assert decode_objid(np.int64(1237648720693755918)) == dc


def test_decode_specid():
    dc = decode_specid(320932083365079040)
    assert dc == {'plate': 285, 'fiber_id': 184, 'mjd': 51930,
                  'run2d': '26'}
    dc = decode_specid(12768852975134464000)
    assert dc == {'plate': 11341, 'fiber_id': 80, 'mjd': 58428,
                  'run2d': 'v5_13_2'}


def test_hmsdms_to_deg():
    ra, dec = hmsdms_to_deg('06 45 08.91728 -16 42 58.0171')
    assert ra == pytest.approx(101.287155333)
    assert dec == pytest.approx(-16.716115861)
    assert hmsdms_to_deg('00 00 00 -00 30 00')[1] == pytest.approx(-0.5)
    assert hmsdms_to_deg('00 00 00 +10 30 00')[1] == pytest.approx(10.5)


# ---------- addresses of files ----------

def test_spec_url():
    s = SpecObj(320932083365079040)
    assert s.spec_url() == (
        'https://data.sdss.org/sas/dr20/spectro/sdss/redux/26/'
        'spectra/lite/0285/spec-0285-51930-0184.fits')
    s = SpecObj(12768852975134464000, release=17)
    assert s.spec_url(lite=False) == (
        'https://data.sdss.org/sas/dr17/eboss/spectro/redux/v5_13_2/'
        'spectra/full/11341/spec-11341-58428-0080.fits')


def test_sdssv_spec_url():
    assert sdssv_spec_url(104646, 59844, 27021597926478872) == (
        'https://data.sdss.org/sas/dr20/spectro/boss/redux/v6_2_1/'
        'spectra/daily/lite/104XXX/104646/59844/'
        'spec-104646-59844-27021597926478872.fits')
    assert '/015XXX/015237/' in sdssv_spec_url(15237, 59256, 4351905087)


def test_frame_urls():
    assert frame_url(756, 2, 427, 'r') == (
        'https://data.sdss.org/sas/dr20/prior-surveys/sdss4-dr17-eboss/'
        'photoObj/frames/301/756/2/frame-r-000756-2-0427.fits.bz2')
    assert frame_url(756, 2, 427, 'r', jpg=True, release=17).endswith(
        'dr17/eboss/photoObj/frames/301/756/2/frame-irg-000756-2-0427.jpg')
    assert frames_url(756).endswith('/301/756/frames-run-000756.html')


def test_sas_url():
    sdss.set_sas_url('https://dr20.sdss.org/sas')
    try:
        assert sdssv_spec_url(1, 2, 3).startswith(
            'https://dr20.sdss.org/sas/dr20/spectro/')
        assert frame_url(756, 2, 427, 'r').startswith(
            'https://dr20.sdss.org/sas/dr20/prior-surveys/')
    finally:
        sdss.set_sas_url('https://data.sdss.org/sas/')


# ---------- mirrors of the SAS ----------

@pytest.fixture(autouse=True)
def reset_sas():
    yield
    sdss.set_sas_url('https://data.sdss.org/sas/')
    sdss.utils._working_sas = None


class FakeSAS:
    """Servers of the SAS, some of them down"""
    def __init__(self, down=(), status=None):
        self.down = down                  # hosts that do not answer
        self.status = status or {}        # host -> HTTP status
        self.sent = []

    def get(self, url, params=None, timeout=None):
        self.sent.append(url)
        host = url.split('/')[2]
        if host in self.down:
            raise requests.ConnectTimeout('no answer')
        r = FakeResponse('data', self.status.get(host, 200))
        def raise_for_status():
            if r.status_code >= 400:
                raise requests.HTTPError(str(r.status_code))
        r.raise_for_status = raise_for_status
        return r


URL20 = 'https://data.sdss.org/sas/dr20/spectro/a.fits'


def test_sas_get_official_server(monkeypatch):
    sas = FakeSAS()
    monkeypatch.setattr(requests, 'get', sas.get)
    sdss.sas_get(URL20)
    assert sas.sent == [URL20]


def test_sas_get_mirror_of_the_release(monkeypatch):
    sas = FakeSAS(down=['data.sdss.org'])
    monkeypatch.setattr(requests, 'get', sas.get)
    sdss.sas_get('https://data.sdss.org/sas/dr17/eboss/a.fits')
    assert sas.sent == ['https://data.sdss.org/sas/dr17/eboss/a.fits',
                        'https://dr17.sdss.org/sas/dr17/eboss/a.fits']
    # the next download starts with the mirror that worked
    sas.sent.clear()
    sdss.sas_get(URL20)
    assert sas.sent == ['https://dr17.sdss.org/sas/dr20/spectro/a.fits']


def test_sas_get_server_error_and_latest_mirror(monkeypatch):
    sas = FakeSAS(down=['dr18.sdss.org'], status={'data.sdss.org': 503})
    monkeypatch.setattr(requests, 'get', sas.get)
    sdss.sas_get('https://data.sdss.org/sas/dr18/a.fits')
    assert [u.split('/')[2] for u in sas.sent] == \
        ['data.sdss.org', 'dr18.sdss.org', 'dr20.sdss.org']


def test_sas_get_all_down(monkeypatch):
    sas = FakeSAS(down=['data.sdss.org', 'dr20.sdss.org'])
    monkeypatch.setattr(requests, 'get', sas.get)
    with pytest.raises(requests.ConnectionError, match='No server'):
        sdss.sas_get(URL20)
    assert len(sas.sent) == 2


def test_sas_get_missing_file_is_not_retried(monkeypatch):
    sas = FakeSAS(status={'data.sdss.org': 404})
    monkeypatch.setattr(requests, 'get', sas.get)
    with pytest.raises(requests.HTTPError):
        sdss.sas_get(URL20)
    assert len(sas.sent) == 1


def test_sas_get_chosen_server_first(monkeypatch):
    sas = FakeSAS(down=['my.mirror.org'])
    monkeypatch.setattr(requests, 'get', sas.get)
    sdss.set_sas_url('https://my.mirror.org/sdss/sas/')
    sdss.sas_get(sdssv_spec_url(104646, 59844, 1))
    assert [u.split('/')[2] for u in sas.sent] == \
        ['my.mirror.org', 'data.sdss.org']


def test_sas_get_other_address(monkeypatch):
    sas = FakeSAS()
    monkeypatch.setattr(requests, 'get', sas.get)
    sdss.sas_get('https://example.org/file.fits')
    assert sas.sent == ['https://example.org/file.fits']


# ---------- online ----------

@online
def test_online_query():
    t = sql2table('SELECT objID, type, r FROM PhotoObj '
                  'WHERE objID = 1237648720693755918')
    assert t['type'][0] == 3
    assert t['r'][0] == pytest.approx(16.82659)
    df = sql2df("SELECT TOP 2 specObjID, run2d FROM SpecObj "
                "WHERE survey = 'eboss'")
    assert df['specObjID'].dtype == np.uint64


@online
def test_online_firewall_query():
    # refused by the security filter of the x_results page of astroquery
    t = sql2table('SELECT TOP 1 class FROM spAll WHERE specprimary = 1')
    assert len(t) == 1


@online
def test_online_error():
    with pytest.raises(RuntimeError, match='nonsense'):
        sql2df('SELECT nonsense FROM PhotoObj')


@online
def test_online_spec_object():
    s = SpecObj(320932083365079040)
    s.download()
    assert (s.mainClass, s.subClass, s.survey) == \
        ('GALAXY', 'STARFORMING', 'sdss')
    assert s.z == pytest.approx(0.09484, abs=1e-4)
    assert s.img.startswith('0x')


@online
def test_online_files():
    for url in (SpecObj(320932083365079040).spec_url(),
                SpecObj(12768852975134464000).spec_url(),
                sdssv_spec_url(104646, 59844, 27021597926478872),
                frame_url(756, 2, 427, 'r')):
        r = sdss.sas_get(url)
        assert len(r.content) > 10000, url


@online
def test_online_spec_df():
    df = SpecObj(320932083365079040).spec_df()
    assert list(df.columns) == ['wavelength', 'flux', 'ivar', 'model']
    assert len(df) == 3839
    assert 3800 < df['wavelength'].iloc[0] < 3820
