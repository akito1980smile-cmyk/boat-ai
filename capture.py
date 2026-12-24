"""Independent exhibition collector. Keep post-event values in their own store."""
from datetime import datetime, timedelta, date
import os
from pathlib import Path
import time
import backfill as h
import original as o
import source

ROOT = Path(__file__).parent / 'capture-store'
LOG = ROOT / 'attempts.json'
POST = ROOT / 'post.json.gz'


def now():
    return datetime.now(o.JST)


def record(rows, log):
    for r in rows:
        if 'attempt_at' in r:
            log[h.key(r)] = dict(at=r['attempt_at'], state=r['original_status'],
                                 ids=[b['id'] for b in r['boats']])


def eligible(rows, stamp):
    return [r for r in rows if r['date'] == str(stamp.date())
            and not r.get('invalid') and not r.get('finished')
            and o.expected(r['venue']) and not o.complete(r)
            and o.deadline(r) and stamp < o.deadline(r) <= stamp + timedelta(minutes=35)]


def finished_plan(rows, stamp):
    # Only completed races with verified results. No results in the request plan.
    valid = [r for r in rows if r.get('finished') and o.deadline(r)
             and o.deadline(r) <= stamp and not o.complete(r)]
    return h.make_plan(valid, stamp.date()+timedelta(days=1), 2)


def collect():
    if o.mode() != 'enabled':
        raise RuntimeError('BOATCAST unavailable')
    day = now().date()
    o.CACHE = ROOT / 'live'
    o.CACHE.mkdir(parents=True, exist_ok=True)
    rows, report = source.fetch_with_status(day)
    if report['state'] == 'error':
        raise RuntimeError('Schedule unavailable')
    log = h.read(LOG)
    cutoff = str(day-timedelta(days=7))
    log = {k:v for k,v in log.items() if k[:10] >= cutoff}
    for p in o.CACHE.glob('????-??-??.json'):
        if p.stem < cutoff:
            p.unlink()
    for turn in range(2):
        o.merge(rows, o.load_day(day), now())
        pending = eligible(rows, now())
        if not pending:
            break
        o.collect(day, pending)
        record(pending, log)
        h.dump(LOG, log)
        print('Live pass', turn+1, len(pending), 'complete', sum(map(o.complete,pending)), flush=True)
        if turn == 0 and any(r['original_status'] in ('partial','empty','timeout','budget')
                             and o.deadline(r)>now()+timedelta(seconds=50) for r in pending):
            time.sleep(45)
        else:
            break
    h.dump(LOG, log)
    if os.getenv('HISTORY_ENABLED','true') != 'true':
        return
    db = {k:v for k,v in h.read(POST).items() if k[:10] >= cutoff}
    plan = finished_plan(rows, now())
    summary = h.batch(plan, db, limit=10, save=False)
    h.dump(POST, db)
    print('Post-event', summary['run'], summary['errors'], 'stored', len(db), flush=True)


def import_live():
    # Merge isolated worker snapshots into the regular pre-deadline archive.
    for p in (ROOT/'live').glob('????-??-??.json'):
        day = date.fromisoformat(p.stem)
        import json
        rows = json.loads(p.read_text(encoding='utf8'))
        o.save_day(day, o.load_day(day)+rows)


def merge_post(db, plan):
    if os.getenv('HISTORY_ENABLED','true') != 'true':
        return
    for k, entry in h.read(POST).items():
        boats = plan['targets'].get(k)
        if not boats or not h.same(entry, boats) or not entry['fields']:
            continue
        prior = db.get(k)
        if not prior or not h.same(prior,boats):
            db[k] = entry
            continue
        for name, values in entry['fields'].items():
            if name not in prior['fields']:
                prior['fields'][name] = values
                prior['times'][name] = entry['times'][name]
        if all(f in prior['fields'] for f in o.expected(int(k.split('/')[1]))):
            prior['state'] = 'done'


def annotate(rows, log, post):
    for r in rows:
        k = h.key(r)
        ids = [b['id'] for b in r['boats']]
        item = log.get(k,{})
        if item.get('ids') == ids:
            r['last_check'] = item['at']
            r['last_reason'] = item['state']
        late = post.get(k,{})
        if late.get('ids') == ids:
            r['post_state'] = late['state']
            r['post_checked'] = late['checked']
            r['post_saved'] = max(late['times'].values(), default=None)


if __name__ == '__main__':
    collect()
