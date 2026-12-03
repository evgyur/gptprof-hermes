"""Validate and format VClaude cabinet units. No auth, I/O or Demi dependency."""
from datetime import datetime, timezone, timedelta
from decimal import Decimal
MSK=timezone(timedelta(hours=3))
class UsageUnavailable(ValueError):
    pass

def timestamp(value):
    if not isinstance(value,str):raise UsageUnavailable('timestamp_missing')
    try:dt=datetime.fromisoformat(value.replace('Z','+00:00'))
    except ValueError:raise UsageUnavailable('timestamp_invalid') from None
    if dt.tzinfo is None:raise UsageUnavailable('timestamp_unzoned')
    return dt

def normalize(data,now=None):
    if not isinstance(data,dict):raise UsageUnavailable('usage_shape')
    limit=data.get('limit_units');used=data.get('used_units')
    if type(limit) is not int or type(used) is not int or limit<0 or used<0:raise UsageUnavailable('units_invalid')
    generated=timestamp(data.get('generated_at'));now=now or datetime.now(timezone.utc)
    age=(now-generated).total_seconds()
    if not -300<=age<=600:raise UsageUnavailable('usage_not_fresh')
    expiry=data.get('nearest_expiry')
    if expiry is not None:timestamp(expiry)
    parallel=data.get('parallel_requests')
    if type(parallel) is not int or parallel<0:raise UsageUnavailable('parallel_invalid')
    connections=[]
    active_limit=active_used=queued_limit=0
    rows=data.get('connections')
    if not isinstance(rows,list):raise UsageUnavailable('connections_missing')
    for row in rows:
        if not isinstance(row,dict):raise UsageUnavailable('connection_shape')
        cap=row.get('limit_units');spent=row.get('used_units');state=row.get('state')
        if type(cap) is not int or type(spent) is not int or cap<0 or spent<0:raise UsageUnavailable('connection_units_invalid')
        if state=='active':active_limit+=cap;active_used+=spent
        elif state=='waiting':queued_limit+=max(0,cap-spent)
        elif state not in ('expired','exhausted','cancelled','completed'):raise UsageUnavailable('unknown_connection_state')
        # Explicit allowlist excludes keys, identifiers, payment/card details and renewal state.
        connections.append({k:row.get(k) for k in ('name','state','status','limit_units','used_units','valid_until')})
    return {'reported_limit_units':limit,'reported_used_units':used,'limit_units':active_limit,'used_units':active_used,'remaining_units':max(0,active_limit-active_used),'overused_units':max(0,active_used-active_limit),'remaining_percent':str(Decimal(max(0,active_limit-active_used))*100/Decimal(active_limit)) if active_limit else None,'queued_units':queued_limit,'parallel_requests':parallel,'nearest_expiry':expiry,'generated_at':generated.isoformat(),'connections':connections}

def number(n):return f'{n:,}'.replace(',',' ')
def render(data):
    lines=['VClaude · остаток лимита','',f'┈ Осталось: {number(data["remaining_units"])} юнитов из {number(data["limit_units"])}.']
    if data['remaining_percent'] is not None:
        value=Decimal(data['remaining_percent']);pct=f'{value:.1f}'.replace('.',',');lines.append(f'┈ Доступно: {pct}%.')
    lines.append(f'┈ Использовано: {number(data["used_units"])} юнитов.')
    if data['overused_units']:lines.append(f'┈ Превышение лимита: {number(data["overused_units"])} юнитов.')
    if data['queued_units']:lines.append(f'┈ В очереди: ещё {number(data["queued_units"])} юнитов; в доступный остаток не включены.')
    lines.append(f'┈ Параллельных запросов: {data["parallel_requests"]}.')
    if data['nearest_expiry']:
        expiry=timestamp(data['nearest_expiry']).astimezone(MSK);lines.append(f'┈ Ближайшее окончание пакета: {expiry:%d.%m.%Y в %H:%M} МСК.')
    observed=timestamp(data['generated_at']).astimezone(MSK);lines+=['',f'Данные VClaude на {observed:%d.%m, %H:%M} МСК.']
    return '\n'.join(lines)