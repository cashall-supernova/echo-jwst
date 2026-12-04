"""Normalize the historical catalogue before any displayed distance selection."""
import collections
from datetime import datetime, timezone
import html
import json
import math
import os
from pathlib import Path
import re

ROOT = Path(os.environ.get('ECHO_WORK_DIR', str(Path(__file__).resolve().parent.parent/'work')))
SOURCE = 'https://raw.githubusercontent.com/astrocatalogs/supernovae/master/output/catalog.json'


def vals(row, key):
    return list(dict.fromkeys(html.unescape(re.sub('<[^>]+>', '', str(v.get('value', '')))).strip()
                             for v in row.get(key, []) if v.get('value') is not None))


def coord(value, ra=False):
    value = str(value).strip()
    if ':' in value or len(value.split()) == 3:
        parts = re.split('[: ]+', value.lstrip('+-'))
        if len(parts) != 3: raise ValueError(value)
        a, b, c = map(float, parts)
        if not 0 <= b < 60 or not 0 <= c < 60: raise ValueError(value)
        result = (a+b/60+c/3600)*(-1 if value.startswith('-') else 1)
        if ra: result *= 15
    else:
        result = float(value)
    if not math.isfinite(result) or not ((0 <= result < 360) if ra else (-90 <= result <= 90)):
        raise ValueError(value)
    return result


def first_coordinate(values, ra=False):
    for value in values:
        try: return coord(value, ra)
        except (ValueError, TypeError): continue
    raise ValueError('No valid coordinate')


def normalize(catalog):
    out = []
    errors = collections.Counter()
    for row in catalog:
        zs = []
        for item in row.get('redshift', []):
            try:
                z = float(item['value'])
                if math.isfinite(z) and z > -1:
                    zs.append({'value': z, **({'kind': item['kind']} if 'kind' in item else {})})
            except (ValueError, KeyError, TypeError): pass
        try:
            ra = first_coordinate(vals(row, 'ra'), True)
            dec = first_coordinate(vals(row, 'dec'))
        except ValueError:
            errors['invalid_or_missing_coordinates'] += 1
            continue
        # Prefer a non-photometric value in source order, independent of distance.
        # Photometric-only and unknown-distance records remain in the catalogue.
        nonphoto = [z for z in zs if 'photo' not in str(z.get('kind', '')).lower()]
        selected = next(iter(nonphoto or zs), {})
        out.append({'name': row['name'], 'ra': ra, 'dec': dec,
                    'redshift': selected.get('value'), 'redshifts': zs,
                    'redshift_kind': selected.get('kind'),
                    'redshift_boundary_conflict': any(z['value'] < .02 for z in zs) and any(z['value'] >= .02 for z in zs),
                    'aliases': vals(row, 'alias'), 'types': vals(row, 'claimedtype'),
                    'hosts': vals(row, 'host'), 'discovery_dates': vals(row, 'discoverdate'),
                    'coordinate_candidates': {'ra': vals(row, 'ra'), 'dec': vals(row, 'dec')},
                    'references': row.get('references', '').split(',') if row.get('references') else [],
                    'provenance': {'catalogue': 'Open Supernova Catalog', 'source_url': SOURCE,
                                   'record_name': row['name'], 'note':
                                   'All redshifts indexed, including missing values. First valid coordinate and first non-photometric redshift in source order preferred; photometric-only values are labelled and all redshift candidates retained.'}})
    summary = {'source_url': SOURCE, 'retrieved_at': datetime.now(timezone.utc).isoformat(),
               'scope': 'all-redshifts', 'input_count': len(catalog), 'indexed_count': len(out),
               'unknown_redshift_count': sum(x['redshift'] is None for x in out),
               'nearby_count': sum(x['redshift'] is not None and x['redshift'] < .02 for x in out),
               'negative_redshift_count': sum(x['redshift'] is not None and x['redshift'] < 0 for x in out),
               'boundary_conflicts': sum(x['redshift_boundary_conflict'] for x in out),
               'excluded': dict(errors)}
    return out, summary


def main(root=ROOT):
    root = Path(root)
    rows, summary = normalize(json.loads((root/'catalog.json').read_text()))
    # Legacy cache filenames are retained for compatibility, not as a selection.
    for name, value in [('nearby.json', rows), ('nearby-summary.json', summary)]:
        path = root/name; tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(value, separators=(',', ':'), allow_nan=False)); tmp.replace(path)
    print('Historical catalogue:', json.dumps(summary), flush=True)
    return rows


if __name__ == '__main__': main()
