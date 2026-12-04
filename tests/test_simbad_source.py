import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline'))
from simbad_source import REQUIRED, refresh


def save(path, value):
    path.write_text(json.dumps(value))


class SimbadSourceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cache = self.root / 'simbad-nearby.json'
        self.payload = {'metadata': [{'name': key} for key in sorted(REQUIRED)],
                        'data': [[None] * len(REQUIRED)]}
        self.query = 'SELECT historical supernovae'

    def test_outage_retains_cache_bytes_and_original_date(self):
        save(self.cache, self.payload)
        os.utime(self.cache, (1700000000, 1700000000))
        original = self.cache.read_bytes()
        request = Mock(side_effect=requests.ReadTimeout('private request details'))
        status = refresh(self.root, self.query, save, request)
        self.assertEqual(status['status'], 'cached')
        self.assertEqual(status['retrievedAt'], '2023-11-14T22:13:20Z')
        self.assertEqual(self.cache.read_bytes(), original)
        self.assertNotIn('private', (self.root / 'simbad-status.json').read_text())

    def test_fresh_response_replaces_cache_and_later_outage_keeps_provenance(self):
        response = Mock()
        response.json.return_value = self.payload
        fresh = refresh(self.root, self.query, save, Mock(return_value=response))
        cached = refresh(self.root, self.query, save, Mock(side_effect=requests.HTTPError()))
        self.assertEqual(fresh['status'], 'fresh')
        self.assertEqual(cached['retrievedAt'], fresh['retrievedAt'])
        self.assertEqual(cached['timestampSource'], 'retrieval')

    def test_unavailable_or_corrupt_cache_stops_scan(self):
        request = Mock(side_effect=requests.ConnectionError())
        for content in (None, '{}', '{invalid'):
            if content is not None:
                self.cache.write_text(content)
            with self.assertRaisesRegex(RuntimeError, 'no valid historical supplement'):
                refresh(self.root, self.query, save, request)

    def test_empty_or_partial_response_does_not_replace_last_good_cache(self):
        save(self.cache, self.payload)
        original = self.cache.read_bytes()
        for payload in ({**self.payload, 'data': []},
                        {**self.payload, 'status': 'OVERFLOW'}):
            response = Mock()
            response.json.return_value = payload
            status = refresh(self.root, self.query, save, Mock(return_value=response))
            self.assertEqual(status['status'], 'cached')
            self.assertEqual(self.cache.read_bytes(), original)

    def test_changed_query_cannot_reuse_cache(self):
        response = Mock()
        response.json.return_value = self.payload
        refresh(self.root, self.query, save, Mock(return_value=response))
        with self.assertRaisesRegex(RuntimeError, 'no valid historical supplement'):
            refresh(self.root, 'a different selection', save,
                    Mock(side_effect=requests.ReadTimeout()))

    def test_full_catalogue_requires_independent_count_to_match(self):
        query="SELECT * FROM basic AS b WHERE b.otype='SN*'"
        count=Mock();count.json.return_value={'data':[[2]]}
        response=Mock();response.json.return_value=self.payload
        with self.assertRaisesRegex(RuntimeError,'no valid historical supplement'):
            refresh(self.root,query,save,Mock(side_effect=[count,response]))
        self.assertFalse(self.cache.exists())
        count.json.return_value={'data':[[1]]}
        status=refresh(self.root,query,save,Mock(side_effect=[count,response]))
        self.assertEqual(status['rows'],1)
        self.assertEqual(json.loads(self.cache.read_text())['_echo']['expectedRows'],1)


if __name__ == '__main__':
    unittest.main()
