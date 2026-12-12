import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import requests
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pipeline'))
from spectra import fetch_observation_batches,validate_observations,fetch_products,product_batches

class SpectralBatchTests(unittest.TestCase):
    def product(self,identifier):
        return {'obsID':identifier,'dataRights':'PUBLIC','productType':'SCIENCE','dataURI':f'mast:JWST/product/test{identifier}_x1d.fits'}

    def test_interrupted_product_scan_resumes_verified_groups(self):
        with tempfile.TemporaryDirectory() as directory:
            def first(ids):
                if '3' in ids.split(','):raise requests.ReadTimeout()
                return [self.product(i) for i in ids.split(',')]
            with patch('spectra.fetch_products',side_effect=first):
                with self.assertRaises(requests.ReadTimeout):
                    list(product_batches(['1','2','3','4'],batch_size=2,workers=1,checkpoint_dir=directory))
            with patch('spectra.fetch_products',side_effect=lambda ids:[self.product(i) for i in ids.split(',')]) as fetch:
                products=[p for group in product_batches(['1','2','3','4'],batch_size=2,workers=1,checkpoint_dir=directory) for p in group]
            self.assertEqual(sorted(p['obsID'] for p in products),['1','2','3','4'])
            self.assertEqual([call.args[0] for call in fetch.call_args_list],['3,4'])

    def test_expired_or_mismatched_checkpoints_are_not_reused(self):
        for damage in ['expired','ids','rights']:
            with self.subTest(damage=damage),tempfile.TemporaryDirectory() as directory:
                with patch('spectra.fetch_products',return_value=[self.product('1')]):
                    list(product_batches(['1'],checkpoint_dir=directory))
                path=next(Path(directory).glob('*.json'));value=json.loads(path.read_text())
                if damage=='expired':value['verifiedAt']=0
                elif damage=='ids':value['ids']=['9']
                else:value['products'][0]['dataRights']='EXCLUSIVE_ACCESS'
                path.write_text(json.dumps(value))
                with patch('spectra.fetch_products',return_value=[self.product('1')]) as fetch:
                    list(product_batches(['1'],checkpoint_dir=directory))
                fetch.assert_called_once_with('1')

    def test_executing_product_query_is_polled_without_restarting_it(self):
        responses=[Mock(),Mock()]
        responses[0].json.return_value={'status':'EXECUTING'}
        responses[1].json.return_value={'status':'COMPLETE','data':[],'paging':{'rowsFiltered':0,'pagesFiltered':1}}
        with patch('spectra.http',side_effect=responses) as http,patch('spectra.time.sleep'):
            self.assertEqual(fetch_products('123'),[])
        queries=[json.loads(call.kwargs['data']['request']) for call in http.call_args_list]
        self.assertEqual([q['clearcache'] for q in queries],[True,False])
        self.assertEqual(queries[0]['params'],queries[1]['params'])

    def test_expired_product_deadline_makes_no_more_requests(self):
        with patch('spectra.http') as http,patch('spectra.time.monotonic',return_value=100):
            with self.assertRaises(requests.Timeout):fetch_products('1,2',deadline=99)
            http.assert_not_called()

    def test_slow_product_response_allowance_respects_remaining_budget(self):
        response=Mock();response.json.return_value={'status':'COMPLETE','data':[]}
        for deadline,read_timeout in [(400,240),(220,120),(140,40)]:
            with self.subTest(deadline=deadline),patch('spectra.http',return_value=response) as http,patch('spectra.time.monotonic',return_value=100):
                self.assertEqual(fetch_products('1',deadline=deadline),[])
                self.assertEqual(http.call_args.kwargs['timeout'],(10,read_timeout))

    def test_product_batches_use_small_groups_and_preserve_all_ids(self):
        with patch('spectra.fetch_products',side_effect=lambda ids:ids.split(',')) as fetch:
            groups=list(product_batches([str(i) for i in range(25)]))
            self.assertEqual(sorted(int(x) for group in groups for x in group),list(range(25)))
            self.assertTrue(all(len(call.args[0].split(','))<=10 for call in fetch.call_args_list))

    def test_failed_product_group_retries_after_successful_groups_without_repeating_them(self):
        def fetch(ids):
            if ids=='0,1,2,3':raise requests.ReadTimeout()
            return ids.split(',')
        with patch('spectra.fetch_products',side_effect=fetch) as request:
            groups=list(product_batches([str(i) for i in range(8)],batch_size=4,workers=1))
        self.assertEqual(groups,[['4','5','6','7'],['0','1','2','3']])
        self.assertEqual([call.args[0] for call in request.call_args_list],
                         ['0,1,2,3','4,5,6,7','0','1','2','3'])

    def test_persistent_product_failure_still_rejects_incomplete_scan(self):
        with patch('spectra.fetch_products',side_effect=requests.ReadTimeout()) as request:
            with self.assertRaises(requests.ReadTimeout):
                list(product_batches(['1','2','3','4'],workers=1))
        self.assertEqual([call.args[0] for call in request.call_args_list],['1,2,3,4','1'])

    def test_product_timeouts_split_without_losing_successful_products(self):
        def request(method,url,data,**kwargs):
            ids=json.loads(data['request'])['params']['obsid'].split(',')
            if len(ids)>1:raise requests.ReadTimeout()
            rows=[{'obsID':ids[0],'dataRights':'PUBLIC','productType':'SCIENCE','dataURI':ids[0]+'_x1d.fits'}]
            response=Mock();response.json.return_value={'status':'COMPLETE','data':rows,'paging':{'rowsFiltered':1,'pagesFiltered':1}}
            return response
        with patch('spectra.http',side_effect=request):
            self.assertEqual([r['obsID'] for r in fetch_products('1,2,3')],['1','2','3'])
        with patch('spectra.http',side_effect=requests.ReadTimeout()):
            with self.assertRaises(requests.ReadTimeout):fetch_products('1')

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
