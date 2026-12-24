"""Optional capture passes. Keep historical observations out of live features."""
import json, os, sys
from datetime import datetime, timedelta
from pathlib import Path
if __name__ == "__main__": sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import original
import backfill
import source


def candidates(rows, now, minutes):
    result = []
    for row in rows:
        end = original.deadline(row)
        if (end and now < end <= now + timedelta(minutes=minutes)
                and row['date'] == str(now.date()) and not row.get('finished')
                and not row.get('invalid') and original.expected(row['venue'])
                and not original.complete(row)):
            result.append(row)
    return sorted(result, key=original.deadline)


def early(training):
    if original.mode() != 'enabled':
        return
    day = datetime.now(original.JST).date()
    rows, status = source.fetch_with_status(day)
    if status['state'] == 'error':
        print('::warning::Live schedule unavailable for early capture')
        return
    now = datetime.now(original.JST)
    if now.date() != day:
        return
    original.merge(rows, original.load_day(day), now)
    # The usual pass runs again during publication. Bound extra requests.
    pending = candidates(rows, now, 35 if training else 20)[:12 if training else 5]
    original.collect(day, pending)
    print('Early pass:', len(pending), 'complete:', sum(map(original.complete, pending)))


def seed(site):
    if (os.getenv('HISTORY_ENABLED') != 'true' or original.mode() != 'enabled'
            or backfill.DB.exists()):
        return
    data = json.loads(site.read_text(encoding='utf8'))
    plan = backfill.read(backfill.PLAN)
    if (not plan.get('targets') or plan['asof'] != data['collector']['today']
            or plan['days'] != data['requested_days']):
        print('::warning::No matching history plan for first collection')
        return
    result = backfill.batch(plan, {}, min(12, max(1, int(os.getenv('BATCH_SIZE', '90')))))
    print('First batch:', result['run'], result['errors'], flush=True)
    data['backfill'] = result
    tmp = site.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf8')
    tmp.replace(site)


if __name__ == '__main__':
    if sys.argv[1] == 'seed':
        seed(Path('site/data.json'))
    else:
        early(sys.argv[1] == 'true')
