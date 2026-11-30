"""Fetch complete CAOM results and reject silent truncation.

Independent offset-page requests can receive different row orderings. Counting
rows alone then hides duplicates and missing observations. A single result avoids
that failure; the archive's advertised count and unique IDs are both checked.
Large level-2 indexes use one complete ID list, then bounded ID ranges whose
returned sets must exactly match that list. No offset pagination is used.
"""
import concurrent.futures
import json
import time
import requests
from datetime import datetime, timezone

COLUMNS = 'obsid,obs_id,s_ra,s_dec,s_region,t_min,t_max,t_exptime,instrument_name,filters,proposal_id,dataURL,t_obs_release,dataRights,calib_level'


def validate(result, allow_empty=False):
    if result.get('status') != 'COMPLETE':
        raise RuntimeError('MAST query did not complete; previous publication retained')
    rows = result.get('data', [])
    paging = result.get('paging', {})
    expected = paging.get('rowsFiltered')
    if expected is None or int(expected) != len(rows) or int(paging.get('pagesFiltered', 1)) != 1:
        raise RuntimeError('MAST result is truncated; previous publication retained')
    ids = [str(row['obsid']) for row in rows]
    if len(set(ids)) != len(ids):
        raise RuntimeError('MAST returned duplicate observation IDs; previous publication retained')
    if not rows and not allow_empty:
        raise RuntimeError('MAST index is empty; previous publication retained')
    return rows


def query(http, filters, columns=COLUMNS, batch=False):
    request = {'service': 'Mast.Caom.Filtered', 'params': {'columns': columns, 'filters': filters},
               'format': 'json', 'pagesize': 500000, 'page': 1, 'timeout': 10, 'clearcache': True}
    deadline = time.monotonic() + 300
    while True:
        result = http('POST', 'https://mast.stsci.edu/api/v0/invoke', data={'request': json.dumps(request)},
                      timeout=(10, 30 if batch else 90), attempts=1 if batch else 2).json()
        # Clear a completed server cache once, then poll the same running job.
        request['clearcache'] = False
        if result.get('status') != 'EXECUTING' or time.monotonic() >= deadline:
            break
        print('Waiting for MAST query', flush=True)
        time.sleep(1)
    return result


def fetch_batches(http, filters, batch_size=500):
    index = query(http, filters, 'obsid')
    identifiers = sorted(int(row['obsid']) for row in validate(index))
    groups = [identifiers[i:i + batch_size] for i in range(0, len(identifiers), batch_size)]
    print('MAST calibrated-image index:', len(identifiers), 'IDs;', len(groups), 'metadata batches', flush=True)

    def fetch_group(group):
        subset = filters + [{'paramName': 'obsid', 'values': [{'min': group[0], 'max': group[-1]}]}]
        try:
            rows = validate(query(http, subset, batch=True))
        except requests.RequestException:
            if len(group) <= 25:
                raise
            middle = len(group) // 2
            print('MAST metadata request stalled; splitting', len(group), 'IDs into smaller requests', flush=True)
            return fetch_group(group[:middle]) + fetch_group(group[middle:])
        if {int(row['obsid']) for row in rows} != set(group):
            raise RuntimeError('MAST batch IDs differ from the complete index; publication stopped')
        return rows

    rows = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        for i, batch in enumerate(pool.map(fetch_group, groups), 1):
            rows.extend(batch)
            if i % 10 == 0 or i == len(groups):
                print('MAST calibrated-image metadata', i, '/', len(groups), flush=True)
    result = {'status': 'COMPLETE', 'paging': {'rowsFiltered': len(identifiers), 'pagesFiltered': 1}, 'data': rows}
    validate(result)
    return result


def fetch(http, level, rights='PUBLIC'):
    if rights not in ('PUBLIC','EXCLUSIVE_ACCESS'):
        raise ValueError('Unknown MAST access classification')
    filters = [{'paramName': 'obs_collection', 'values': ['JWST']},
               {'paramName': 'dataproduct_type', 'values': ['image']},
               {'paramName': 'calib_level', 'values': [{'min': level, 'max': level}]},
               {'paramName': 'dataRights', 'values': [rights]}]
    print('Fetching MAST', rights, 'level', level, flush=True)
    batched = level == 2 and rights == 'PUBLIC'
    result = fetch_batches(http, filters) if batched else query(http, filters)
    rows = validate(result, allow_empty=rights=='EXCLUSIVE_ACCESS')
    if any(row.get('dataRights') != rights for row in rows):
        raise RuntimeError('MAST access filter mismatch; publication aborted')
    print('MAST', rights, 'level', level, ':', len(rows), 'unique observations; full result verified', flush=True)
    return {'status': 'COMPLETE', 'paging': result['paging'], 'data': rows, 'dataRights':rights,
            'retrieval': 'complete-id-index-and-verified-batches' if batched else 'single-complete-result',
            'fetchedAt':datetime.now(timezone.utc).isoformat().replace('+00:00','Z')}
