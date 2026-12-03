"""VClaude cabinet reader for an ALREADY admitted Playwright browser context.

Does not connect CDP, launch a browser, log in or export credentials. The caller
must supply its verified owner/profile context and expected provider account.
Use from the existing browser owner's task runner, not a competing session.
"""
from urllib.parse import urlsplit

class CabinetUnavailable(ValueError):
    pass

def fetch_from_context(context,expected_account):
    if not isinstance(expected_account,str) or '@' not in expected_account:
        raise CabinetUnavailable('expected_account_required')
    page=context.new_page()
    try:
        page.goto('https://vclaude.ru/cabinet/tariff',wait_until='domcontentloaded',timeout=20000)
        origin=urlsplit(page.url)
        if origin.scheme!='https' or origin.hostname!='vclaude.ru' or origin.port not in (None,443) or origin.username or origin.password:
            raise CabinetUnavailable('origin_mismatch')
        def get(path):
            return page.evaluate('''async(path)=>{const c=new AbortController();const timer=setTimeout(()=>c.abort(),15000);try{const r=await fetch(path,{credentials:'same-origin',signal:c.signal,redirect:'error'});let d=null;try{d=await r.json()}catch{};return {status:r.status,data:d}}finally{clearTimeout(timer)}}''',path)
        session=get('/api/auth/session')
        if session.get('status')!=200 or not isinstance(session.get('data'),dict) or session['data'].get('email')!=expected_account:
            raise CabinetUnavailable('login_required_or_wrong_account')
        response=get('/api/cabinet/tariff')
        data=response.get('data')
        if response.get('status')!=200 or not isinstance(data,dict):
            raise CabinetUnavailable('cabinet_usage_unavailable')
        result={k:data.get(k) for k in ('limit_units','used_units','parallel_requests','generated_at','nearest_expiry')}
        rows=data.get('connections')
        if not isinstance(rows,list):raise CabinetUnavailable('connections_missing')
        if any(not isinstance(row,dict) for row in rows):raise CabinetUnavailable('connection_shape')
        result['connections']=[{k:row.get(k) for k in ('name','state','status','limit_units','used_units','valid_until')} for row in rows]
        return result
    finally:
        page.close()
