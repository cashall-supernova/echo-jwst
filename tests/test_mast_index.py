import sys
import unittest
import json
import requests
from unittest.mock import Mock, patch
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline'))
from mast_index import validate, fetch_batches, query, fetch


class MastIndexTests(unittest.TestCase):
    def test_level_three_uses_complete_id_index_before_bounded_metadata(self):
        calls=[];normal=self.batch_http(list(range(601)))
        def http(*args,**kwargs):
            calls.append(json.loads(kwargs['data']['request'])['params'])
            return normal(*args,**kwargs)
        result=fetch(http,3)
        self.assertEqual(len(result['data']),601)
        self.assertEqual(calls[0]['columns'],'obsid')
        self.assertTrue(all(q['filters'][-1]['paramName']=='obsid' for q in calls[1:]))
        self.assertEqual(result['retrieval'],'complete-id-index-and-verified-batches')

    def test_empty_restricted_index_is_valid_but_empty_public_index_is_not(self):
        self.assertEqual(fetch(self.batch_http([]),3,'EXCLUSIVE_ACCESS')['data'],[])
        with self.assertRaisesRegex(RuntimeError,'empty'):fetch(self.batch_http([]),3)

    def test_fresh_query_clears_completed_cache_only_once(self):
        responses = [Mock(), Mock()]
        responses[0].json.return_value = {'status': 'EXECUTING'}
        responses[1].json.return_value = {'status': 'COMPLETE'}
        http = Mock(side_effect=responses)
        with patch('mast_index.time.sleep'):
            query(http, [])
        requests = [json.loads(call.kwargs['data']['request']) for call in http.call_args_list]
        self.assertEqual([r['clearcache'] for r in requests], [True, False])

    def batch_http(self, ids, change=None):
        def http(method, url, data, **kwargs):
            query = json.loads(data['request'])['params']
            if query['columns'] == 'obsid':
                rows = [{'obsid': i} for i in ids]
            else:
                bounds = query['filters'][-1]['values'][0]
                rows = [{'obsid': i, 'dataRights': 'PUBLIC'} for i in ids if bounds['min'] <= i <= bounds['max']]
                if change:
                    rows = change(rows)
            response = Mock()
            response.json.return_value = {'status': 'COMPLETE', 'paging': {'rowsFiltered': len(rows), 'pagesFiltered': 1}, 'data': rows}
            return response
        return http

    def test_timeout_splits_batch_and_still_requires_every_id(self):
        normal = self.batch_http(list(range(1, 61)))
        def http(method, url, data, **kwargs):
            q = json.loads(data['request'])['params']
            if q['columns'] != 'obsid':
                bounds = q['filters'][-1]['values'][0]
                if bounds['max'] - bounds['min'] > 29:
                    raise requests.ReadTimeout()
            return normal(method, url, data, **kwargs)
        result = fetch_batches(http, [], batch_size=60)
        self.assertEqual([r['obsid'] for r in result['data']], list(range(1, 61)))

    def test_persistent_outage_does_not_publish_partial_batches(self):
        normal = self.batch_http(list(range(1, 61)))
        def http(method, url, data, **kwargs):
            if json.loads(data['request'])['params']['columns'] != 'obsid':
                raise requests.ReadTimeout()
            return normal(method, url, data, **kwargs)
        with self.assertRaises(requests.ReadTimeout):
            fetch_batches(http, [], batch_size=60)

    def test_batches_preserve_every_id_without_offset_pagination(self):
        result = fetch_batches(self.batch_http([2, 13, 40, 51, 99]), [], batch_size=2)
        self.assertEqual([r['obsid'] for r in result['data']], [2, 13, 40, 51, 99])

    def test_missing_or_changed_batch_ids_rejected_even_if_count_matches(self):
        for change in (lambda rows: rows[:-1], lambda rows: [{**r, 'obsid': r['obsid'] + 1} for r in rows]):
            with self.assertRaisesRegex(RuntimeError, 'batch IDs'):
                fetch_batches(self.batch_http([2, 13, 40, 51], change), [], batch_size=2)

    def test_duplicate_batch_or_index_ids_rejected(self):
        with self.assertRaisesRegex(RuntimeError, 'duplicate'):
            fetch_batches(self.batch_http([2, 2]), [], batch_size=2)
        with self.assertRaisesRegex(RuntimeError, 'duplicate'):
            fetch_batches(self.batch_http([2, 13], lambda rows: [rows[0], rows[0]]), [], batch_size=2)

    def test_complete_result(self):
        result = {'status': 'COMPLETE', 'paging': {'rowsFiltered': 2, 'pagesFiltered': 1}, 'data': [{'obsid': 1}, {'obsid': 2}]}
        self.assertEqual(len(validate(result)), 2)

    def test_overlapping_pages_cannot_pass_row_count(self):
        result = {'status': 'COMPLETE', 'paging': {'rowsFiltered': 2, 'pagesFiltered': 1}, 'data': [{'obsid': 1}, {'obsid': 1}]}
        with self.assertRaisesRegex(RuntimeError, 'duplicate'):
            validate(result)

    def test_truncation_and_incomplete_results_rejected(self):
        for result in [
            {'status': 'COMPLETE', 'paging': {'rowsFiltered': 3, 'pagesFiltered': 2}, 'data': [{'obsid': 1}, {'obsid': 2}]},
            {'status': 'EXECUTING', 'paging': {'rowsFiltered': 1}, 'data': [{'obsid': 1}]},
            {'status': 'COMPLETE', 'paging': {}, 'data': [{'obsid': 1}]},
        ]:
            with self.assertRaises(RuntimeError):
                validate(result)
