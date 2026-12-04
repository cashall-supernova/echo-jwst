"""Refresh the historical supplement without blocking fresh TNS/MAST scans."""
import hashlib
import json
from datetime import datetime, timezone

import requests

SOURCE = 'https://simbad.cfa.harvard.edu/simbad/sim-tap/sync'
REQUIRED = {'main_id', 'ra', 'dec', 'rvz_redshift', 'rvz_type', 'rvz_qual',
            'rvz_bibcode', 'coo_bibcode', 'otype', 'ids'}
COUNT_QUERY = "SELECT COUNT(*) AS row_count FROM basic AS b WHERE b.otype='SN*'"


def now():
    return datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')


def validate(payload, query):
    keys = [item['name'] for item in payload['metadata']]
    rows = payload['data']
    if not REQUIRED.issubset(keys) or not rows or any(len(row) != len(keys) for row in rows):
        raise ValueError('Invalid SIMBAD historical supplement')
    if payload.get('status', 'COMPLETE') not in ('COMPLETE', 'OK'):
        raise ValueError('Incomplete SIMBAD historical supplement')
    expected = payload.get('_echo', {}).get('expectedRows')
    if expected is not None and len(rows) != expected:
        raise ValueError('Truncated SIMBAD historical supplement')
    recorded = payload.get('_echo', {}).get('querySha256')
    if recorded and recorded != hashlib.sha256(query.strip().encode()).hexdigest():
        raise ValueError('SIMBAD cache was fetched with a different query')
    return len(rows)


def refresh(root, query, save, request=requests.post):
    cache = root / 'simbad-nearby.json'
    checked = now()
    try:
        expected = None
        if "WHERE b.otype='SN*'" in query and 'rvz_redshift <' not in query:
            count_response = request(SOURCE, data={'request':'doQuery','lang':'adql',
                                     'format':'json','query':COUNT_QUERY}, timeout=(10,45))
            count_response.raise_for_status()
            expected = int(count_response.json()['data'][0][0])
        response = request(SOURCE, data={'request': 'doQuery', 'lang': 'adql',
                           'format': 'json', 'query': query, 'maxrec':'500000'}, timeout=(10, 90))
        response.raise_for_status()
        payload = response.json()
        count = validate(payload, query)
        if expected is not None and count != expected:
            raise ValueError('SIMBAD row count changed or response was truncated')
    except (requests.RequestException, ValueError, KeyError, TypeError, IndexError) as error:
        # Never substitute an empty/partial catalogue or silently lose historical
        # objects. The modern TNS source and MAST still require fresh responses.
        try:
            payload = json.loads(cache.read_text())
            count = validate(payload, query)
            provenance = payload.get('_echo', {})
            retrieved = provenance.get('retrievedAt') or datetime.fromtimestamp(
                cache.stat().st_mtime, timezone.utc).isoformat().replace('+00:00', 'Z')
            datetime.fromisoformat(retrieved.replace('Z', '+00:00'))
        except (OSError, ValueError, KeyError, TypeError) as cache_error:
            raise RuntimeError('SIMBAD is unavailable and no valid historical supplement is cached') from cache_error
        status = {'status': 'cached', 'checkedAt': checked, 'retrievedAt': retrieved,
                  'sourceUrl': provenance.get('sourceUrl', SOURCE), 'rows': count,
                  'timestampSource': provenance.get('timestampSource', 'cache-file-modification-time'),
                  'failureType': type(error).__name__}
        print(f'SIMBAD unavailable ({type(error).__name__}); retaining {count} historical rows from {retrieved}', flush=True)
    else:
        provenance = {'retrievedAt': now(), 'sourceUrl': SOURCE,
                      'timestampSource': 'retrieval',
                      'querySha256': hashlib.sha256(query.strip().encode()).hexdigest()}
        if expected is not None:provenance['expectedRows']=expected
        payload['_echo'] = provenance
        save(cache, payload)
        status = {'status': 'fresh', 'checkedAt': checked, 'rows': count, **provenance}
        print(f'SIMBAD historical supplement refreshed: {count} rows', flush=True)
    save(root / 'simbad-status.json', status)
    return status
