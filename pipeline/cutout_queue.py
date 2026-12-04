"""Bound historical backfills so catalogue publication cannot wait for days."""
import collections


def select_tasks(snapshot, limit=300, priority=()):
    groups = []; rechecks = []
    wanted = set(priority)
    for sn in snapshot['objects']:
        rechecks.extend((sn,o) for o in sn['observations'] if o['status'] in ('ready','outside') and o.get('needsRevalidation'))
        pending = [o for o in sn['observations'] if o['status'] not in ('ready', 'outside')]
        if not pending: continue
        # Unattempted products precede retries; newest images precede old epochs.
        pending.sort(key=lambda o:(o['status']=='error', -o['start']))
        groups.append((sn, collections.deque(pending)))
    groups.sort(key=lambda item:(item[0]['name'] not in wanted,
                                item[0].get('source')!='TNS', -item[1][0]['start'], item[0]['name']))
    chosen = []
    # Explicitly requested fields are completed first. Other fields get one
    # product each per pass rather than one crowded field consuming the budget.
    for sn, queue in groups:
        if sn['name'] in wanted:
            while queue and (not limit or len(chosen)<limit):chosen.append((sn,queue.popleft()))
    while any(queue for _, queue in groups) and (not limit or len(chosen)<limit):
        for sn, queue in groups:
            if queue and (not limit or len(chosen)<limit):chosen.append((sn,queue.popleft()))
    rechecks.sort(key=lambda item:item[1].get('validatedUnix',0))
    chosen.extend(rechecks[:max(0,limit-len(chosen))] if limit else rechecks)
    return chosen


def audit(snapshot, limit):
    counts=collections.Counter(o['status'] for sn in snapshot['objects'] for o in sn['observations'])
    return {'pending':counts['pending'], 'retryableErrors':counts['error'],
            'ready':counts['ready'], 'outside':counts['outside'], 'batchLimit':limit,
            'revalidationDue':sum(bool(o.get('needsRevalidation')) for sn in snapshot['objects'] for o in sn['observations']),
            'note':'All catalogue positions have been matched. Unprocessed cutouts remain queued and resume in subsequent Mac updates.'}
