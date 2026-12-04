import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch
import requests
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pipeline'))
from spectra import fetch_observation_batches,validate_observations

class SpectralBatchTests(unittest.TestCase):
    def http(self,rows,stall=False,missing=False):
        def request(method,url,data,**kwargs):
            q=json.loads(data['request'])['params']
            if q['columns']=='obsid,dataRights':
                result=[{'obsid':r['obsid'],'dataRights':r['dataRights']} for r in rows]
            else:
                bounds=q['filters'][-1]['values'][0]
                if stall and bounds['max']-bounds['min']>29:raise requests.ReadTimeout()
                result=[r for r in rows if bounds['min']<=r['obsid']<=bounds['max']]
                if missing:result=result[:-1]
            response=Mock();response.json.return_value={'status':'COMPLETE','paging':{'rowsFiltered':len(result),'pagesFiltered':1},'data':result}
            return response
        return request
    def rows(self):
        return [{'obsid':i,'dataRights':'PUBLIC','dataproduct_type':'spectrum','dataURL':str(i)} for i in range(60)]
    def test_timeout_splits_and_recovers_without_losing_rows(self):
        rows=self.rows()
        with patch('spectra.http',side_effect=self.http(rows,stall=True)):
            result=fetch_observation_batches([], 'PUBLIC',batch_size=60)
        self.assertEqual(result['data'],rows)
    def test_same_id_can_represent_cube_and_spectrum_and_identical_duplicates(self):
        rows=self.rows();rows+=[dict(rows[0]),{**rows[0],'dataproduct_type':'cube'}]
        with patch('spectra.http',side_effect=self.http(rows)):
            result=fetch_observation_batches([], 'PUBLIC',batch_size=30)
        self.assertEqual(len(result['data']),62)
        self.assertEqual(len(validate_observations(result,'PUBLIC')),61)
    def test_missing_batch_rows_abort(self):
        with patch('spectra.http',side_effect=self.http(self.rows(),missing=True)):
            with self.assertRaisesRegex(RuntimeError,'batch IDs'):
                fetch_observation_batches([], 'PUBLIC')
