import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import requests
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pipeline'))
from run_github_mac import scan_spectra

class IndependentRefreshTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        (self.root/'spectra').mkdir()
        self.old={'updatedAt':'2026-11-30T16:00:00Z','objects':[{'spectra':[{'status':'ready'}]}],'audit':{'readySpectra':1}}
        (self.root/'spectra/snapshot.json').write_text(json.dumps(self.old))
        image={'scanComplete':True,'total':1,'objects':[{'name':'SN1999gu'}],'catalogueAudit':{'eligibleSn':1,'representedSn':1}}
        (self.root/'snapshot.json').write_text(json.dumps(image))
    def tearDown(self):self.tmp.cleanup()
    def test_spectra_timeout_retains_verified_data_and_marks_its_real_age(self):
        with patch('spectra.run',side_effect=requests.ReadTimeout()):
            self.assertFalse(scan_spectra(self.root))
        self.assertEqual(json.loads((self.root/'spectra/snapshot.json').read_text()),self.old)
        status=json.loads((self.root/'spectra/refresh-status.json').read_text())
        self.assertEqual(status['status'],'cached')
        self.assertEqual(status['dataUpdatedAt'],self.old['updatedAt'])
    def test_no_fallback_to_incomplete_spectra(self):
        self.old['audit']['readySpectra']=2
        (self.root/'spectra/snapshot.json').write_text(json.dumps(self.old))
        with patch('spectra.run',side_effect=requests.ReadTimeout()):
            with self.assertRaisesRegex(ValueError,'Incomplete spectral'):scan_spectra(self.root)
    def test_programming_error_is_not_silently_treated_as_archive_outage(self):
        with patch('spectra.run',side_effect=TypeError('bug')):
            with self.assertRaises(TypeError):scan_spectra(self.root)
