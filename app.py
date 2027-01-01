"""Rampuria electricity billing. Runs on this computer only: python app.py"""
import datetime, html, json, math, os, re, sys, threading, traceback, urllib.parse, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import analysis, calc, cescbill, cescfiles, cesctally, charges, credits, store, tally, updates

PORT = int(os.environ.get('ELEC_PORT', 8765))
esc = lambda x: html.escape('' if x is None else str(x))
money = lambda x: f'{x:,.2f}'
day = lambda d: datetime.date.fromisoformat(d).strftime('%d.%m.%Y')
month = lambda d: datetime.date.fromisoformat(d).strftime("%B'%y")
prev_month = lambda d: (datetime.date.fromisoformat(d).replace(day=1) - datetime.timedelta(1)).strftime("%B'%y")
val = lambda x: '' if x is None else (str(int(x)) if x == int(x) else str(x))

CSS = """
:root{--bg:#111215;--surface:#181a1f;--raised:#1e2127;--line:#2a2e36;--soft:#22252c;--text:#eceef1;--muted:#9097a3;
--accent:#ec6b5b;--hover:#f27f70;--ok:#7cc3a4;--okbg:rgba(124,195,164,.14);--warn:#e8b45e;--warnbg:rgba(232,180,94,.15);
--bad:#ef6f79;--badbg:rgba(239,111,121,.14);color-scheme:dark}
:root[data-theme=light]{--bg:#f1f2f4;--surface:#fff;--raised:#f6f7f9;--line:#dcdfe5;--soft:#e8eaee;--text:#15171b;--muted:#5b6370;
--accent:#d9503f;--hover:#c4432f;--ok:#1f7a58;--okbg:rgba(31,122,88,.11);--warn:#9a6a0c;--warnbg:rgba(154,106,12,.12);
--bad:#c2303c;--badbg:rgba(194,48,60,.1);color-scheme:light}
*{box-sizing:border-box}
body{margin:0;font:14px/1.45 'Instrument Sans',system-ui,'Segoe UI',sans-serif;background:var(--bg);color:var(--text)}
h2,h3,.brand b,.stat b{font-family:'Bricolage Grotesque','Instrument Sans','Segoe UI',sans-serif;letter-spacing:-.03em}
h2{font-size:22px;margin:6px 0 12px}h3{font-size:17px;margin:20px 0 6px}a{color:var(--accent)}
nav{position:sticky;top:0;z-index:5;display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding:12px clamp(14px,3vw,32px);background:var(--bg);border-bottom:1px solid var(--soft)}
.brand{display:flex;align-items:center;gap:12px;margin-right:auto}.brand i{width:38px;height:38px;border-radius:11px;background:var(--accent);color:#fff;display:grid;place-items:center;font:800 14px 'Bricolage Grotesque','Segoe UI',sans-serif}
.brand b{font-size:16px;display:block;line-height:1.1}.brand small{color:var(--muted)}
nav a,nav button{padding:7px 14px;border-radius:999px;border:1px solid var(--line);background:var(--surface);color:var(--text);font:600 13px 'Instrument Sans','Segoe UI',sans-serif;text-decoration:none;cursor:pointer}
nav a.on{background:var(--accent);border-color:var(--accent);color:#fff}
main{padding:14px clamp(14px,3vw,32px) 32px;max-width:1320px;margin:0 auto}
main>table,main>form>table{width:100%;background:var(--surface);border:1px solid var(--line);border-radius:14px;border-collapse:separate;border-spacing:0}
table{border-collapse:collapse;margin:8px 0}
th,td{padding:8px 12px;text-align:left;border-bottom:1px solid var(--soft)}th{color:var(--muted);font-size:12.5px;font-weight:600}
tr:last-child>td{border-bottom:0}main>table tr:hover>td{background:var(--raised)}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
input,select,textarea{font:inherit;color:var(--text);background:var(--raised);border:1px solid var(--line);border-radius:10px;padding:6px 9px;max-width:100%}
input.r{width:115px;text-align:right}input:disabled{opacity:.6}input[type=checkbox]{width:17px;height:17px;accent-color:var(--accent)}
:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
main button,#drawer .acts button,.btn{font:600 13px 'Instrument Sans','Segoe UI',sans-serif;padding:8px 16px;background:var(--accent);color:#fff;border:1px solid var(--accent);border-radius:999px;text-decoration:none;cursor:pointer;display:inline-block}
main button:hover,#drawer .acts button:hover,.btn:hover{background:var(--hover)}
.chip{display:inline-block;padding:2px 10px;border-radius:999px;font-size:12px;font-weight:600;background:var(--raised);color:var(--muted)}
.chip.ok{background:var(--okbg);color:var(--ok)}.chip.warn{background:var(--warnbg);color:var(--warn);border:0;border-radius:999px;padding:2px 10px}
.stats{display:flex;flex-wrap:wrap;border-top:1px solid var(--line);border-bottom:1px solid var(--line);margin:0 0 16px}
.stat{flex:1 1 160px;padding:10px 20px 10px 0}.stat b{display:block;font-size:24px}.stat span{color:var(--muted);font-size:13px}
.err,.warn:not(.chip){border-radius:12px;padding:10px 14px;border:1px solid}
.err{background:var(--badbg);color:var(--bad);border-color:var(--bad)}.warn:not(.chip){background:var(--warnbg);color:var(--warn);border-color:var(--warn)}
.page{width:180mm;max-width:100%;margin:10mm auto;page-break-after:always;font-size:13px;background:#fff;color:#111;padding:8mm;border-radius:6px}
.page h3{margin:12px 0}.page table{width:100%;background:none}.page td,.page th{border:0;padding:3px 6px;color:#111}
.page .box{border:1px solid #000}.page .box th{border-bottom:1px solid #000}.page .tot td{border-top:1px solid #000;font-weight:bold}
.page .hd b{font-size:16px}.page .due{border:1px solid #000;padding:6px;width:62mm;float:right}
.page .sign{margin-top:18mm;text-align:right}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(460px,100%),1fr));gap:14px}
.card{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:12px 16px}.card h3{margin:0}.card p{margin:2px 0;color:var(--muted)}.card p b{color:var(--text)}
.card svg{width:100%;height:auto}.bar{fill:var(--accent)}.bar:hover{fill:var(--hover)}.dot{fill:var(--accent)}.ln{fill:none;stroke:var(--accent);stroke-width:2}
.base{stroke:var(--line)}.ax{fill:var(--muted);font-size:11px;text-anchor:middle}.vl{fill:var(--text);font-size:11px;text-anchor:middle}
.scroll{max-height:430px;overflow:auto;border:1px solid var(--line);border-radius:14px;background:var(--surface);margin:8px 0 18px}
.scroll table{width:100%;margin:0;border-collapse:separate;border-spacing:0}.scroll th{position:sticky;top:0;background:var(--surface);z-index:1}
tr.hov{cursor:pointer}.scroll tr.hov:hover>td,tr.hov.open>td{background:var(--raised)}
#drawer{position:fixed;top:0;right:0;bottom:0;width:min(440px,92vw);overflow:auto;z-index:20;background:var(--surface);border-left:1px solid var(--line);box-shadow:-18px 0 50px rgba(0,0,0,.35);padding:16px 20px;transform:translateX(105%);transition:transform .18s;visibility:hidden}
#drawer.open{transform:none;visibility:visible}#drawer h3{margin:4px 0 8px}#drawer table{width:100%}#drawer td{vertical-align:top;padding:6px 8px 6px 0}
#drawer .x{float:right;background:none;border:0;color:var(--muted);font-size:22px;cursor:pointer;padding:0 4px}
.acts{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0}.acts form{margin:0}.back{margin-bottom:10px}
nav a,nav button{display:inline-flex;align-items:center;gap:7px}
nav svg,.block h2 svg{width:16px;height:16px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.moon{display:none}:root[data-theme=light] .moon{display:block}:root[data-theme=light] .sun{display:none}
nav svg.sun{stroke:#f2a113;stroke-width:2;width:19px;height:19px}nav svg.moon{fill:#2f5bea;stroke:#2f5bea;width:18px;height:18px}
nav svg.i-gear{width:20px;height:20px}nav a:not([aria-current]):not(.on) svg.i-tenants{stroke:#3b82f6;stroke-width:2;width:18px;height:18px}
#clock{margin-right:auto;text-align:center;font-variant-numeric:tabular-nums;min-width:150px}
#clock b{display:block;font:700 22px/1.1 'Bricolage Grotesque','Segoe UI',sans-serif;letter-spacing:.02em}#clock small{color:var(--muted)}
.blocks{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:16px}
.block{grid-column:span 2}.block.wide{grid-column:span 3}
@media(max-width:1100px){.block,.block.wide{grid-column:span 6}}
.ribbon .btn{padding:4px 10px;font-size:12px;white-space:nowrap}
.block{background:var(--surface);border:1px solid var(--line);border-radius:18px;padding:14px 14px 8px;min-width:0}
.blockhead{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:0 2px 10px;min-height:36px}
.block h2{display:flex;align-items:center;gap:9px;margin:0 auto 0 0;font-size:19px}.block h2 svg{width:21px;height:21px;color:var(--accent)}
.block h2 small{font:400 11px/1.2 system-ui,sans-serif;color:var(--muted);letter-spacing:0}
.blockhead form{margin:0}.blockhead button,.blockhead .btn{padding:5px 12px;font-size:12.5px;font-family:inherit}
.ribbons{height:222px;overflow-y:auto;scroll-snap-type:y proximity;padding-right:4px}
.ribbon{display:flex;align-items:center;gap:10px;height:68px;margin-bottom:9px;padding:0 14px;border:1px solid var(--line);border-left:4px solid var(--accent);border-radius:12px;background:var(--raised);cursor:pointer;scroll-snap-align:start}
.ribbon:hover,.ribbon.open{border-color:var(--accent)}
.ribbon .when{flex:1;min-width:0}.ribbon .when b{display:block;font-size:15px}.ribbon .when small{color:var(--muted);display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ribbon .amt{font-weight:700;font-variant-numeric:tabular-nums;font-size:15px;white-space:nowrap}
.blockhead h2{font-family:'Instrument Sans',system-ui,'Segoe UI',sans-serif;font-weight:700;font-size:17px;letter-spacing:0}
:root[data-theme=light] .ribbon .when b,:root[data-theme=light] .ribbon .amt{color:var(--muted)}
.ribbon[hidden]{display:none}
.years{display:flex;align-items:center;gap:5px;margin:0 0 9px}
.years .strip{display:flex;gap:5px;overflow-x:auto;scrollbar-width:none;flex:1;min-width:0}
.years button{flex:none;margin:0;padding:3px 10px;font-size:12px;font-weight:600;border-radius:999px;border:1px solid var(--line);background:var(--raised);color:var(--muted);cursor:pointer;font-variant-numeric:tabular-nums}
.years button[aria-pressed=true]{background:var(--accent);border-color:var(--accent);color:#fff}
.years .step{padding:3px 9px}
.blockfoot{color:var(--muted);font-size:12.5px;margin:6px 4px 2px}
#drawer.left{left:0;right:auto;transform:translateX(-105%);border-left:0;border-right:1px solid var(--line);box-shadow:18px 0 50px rgba(0,0,0,.35)}
#drawer.left.open{transform:none}#drawer h4{margin:16px 0 2px;font-size:14px}
@media print{
#drawer,.back{display:none !important}.scroll{max-height:none;overflow:visible;border:0}
:root,:root[data-theme=light]{--bg:#fff;--surface:#fff;--raised:#fff;--line:#999;--soft:#999;--text:#000;--muted:#000;color-scheme:light}
body{background:#fff;font-family:Arial,Helvetica,sans-serif}h2,h3{font-family:Arial,Helvetica,sans-serif;letter-spacing:0}
nav,.noprint{display:none}main{padding:0 1px;max-width:none}main>table{border-collapse:collapse;border-radius:0}main>table th,main>table td{border:1px solid #999;padding:4px 8px}
.page{margin:0 auto;padding:0;border-radius:0;width:180mm}@page{size:A4;margin:14mm}}
"""

SCRIPT = """
var r=document.documentElement;
var openT,closeT,pinned,cur;
function show(row){var d=document.getElementById('drawer'),t=document.getElementById(row.dataset.d);if(!t)return;
if(cur)cur.classList.remove('open');cur=row;row.classList.add('open');
var b=row.getBoundingClientRect();d.classList.toggle('left',row.classList.contains('ribbon')&&b.left+b.width/2>window.innerWidth/2);d.querySelector('div').innerHTML=t.innerHTML;d.classList.add('open');d.scrollTop=0}
function shut(){var d=document.getElementById('drawer');d.classList.remove('open');pinned=false;if(cur)cur.classList.remove('open');cur=null}
function later(){clearTimeout(closeT);closeT=setTimeout(function(){var d=document.getElementById('drawer');if(!pinned&&!d.contains(document.activeElement))shut()},500)}
document.addEventListener('DOMContentLoaded',function(){var d=document.getElementById('drawer');
document.querySelectorAll('.years').forEach(function(y){var box=y.parentNode,strip=y.querySelector('.strip'),key='fy-'+y.dataset.card;
function pick(fy){var t=strip.querySelector('[data-fy="'+fy+'"]');if(!t)return;
strip.querySelectorAll('button').forEach(function(b){b.setAttribute('aria-pressed',b===t)});
box.querySelectorAll('.ribbon').forEach(function(r){r.hidden=r.dataset.fy!==fy});box.querySelector('.ribbons').scrollTop=0;
strip.scrollLeft+=t.getBoundingClientRect().left-strip.getBoundingClientRect().left-(strip.clientWidth-t.offsetWidth)/2;
try{sessionStorage.setItem(key,fy)}catch(e){}}
strip.addEventListener('click',function(e){if(e.target.dataset.fy){shut();pick(e.target.dataset.fy)}});
strip.addEventListener('wheel',function(e){if(e.deltaY){e.preventDefault();strip.scrollLeft+=e.deltaY}},{passive:false});
y.querySelectorAll('.step').forEach(function(b){b.addEventListener('click',function(){strip.scrollLeft+=b.dataset.step*strip.clientWidth*.8})});
try{var was=sessionStorage.getItem(key);if(was)pick(was)}catch(e){}});
document.querySelectorAll('.hov').forEach(function(r){r.tabIndex=0;
r.addEventListener('mouseenter',function(){clearTimeout(closeT);clearTimeout(openT);if(!pinned)openT=setTimeout(function(){show(r)},250)});
r.addEventListener('mouseleave',function(){clearTimeout(openT);later()});
r.addEventListener('click',function(){show(r);pinned=true});
r.addEventListener('keydown',function(e){if(e.key==='Enter'){show(r);pinned=true}})});
d.addEventListener('mouseenter',function(){clearTimeout(closeT)});d.addEventListener('mouseleave',later);
d.querySelector('.x').addEventListener('click',shut);
document.addEventListener('keydown',function(e){if(e.key==='Escape')shut()})});
function tick(){var c=document.getElementById('clock');if(!c)return;var n=new Date();
c.querySelector('b').textContent=n.toLocaleTimeString('en-GB');
c.querySelector('small').textContent=n.toLocaleDateString('en-GB',{weekday:'short',day:'numeric',month:'short',year:'numeric'})}
setInterval(tick,1000);document.addEventListener('DOMContentLoaded',tick);
function theme(){var t=r.getAttribute('data-theme')==='light'?'dark':'light';r.setAttribute('data-theme',t);try{localStorage.setItem('billing.theme',t)}catch(e){}}
"""

ICONS = {
    'credit': '<path d="M6 2h9l4 4v16H6zM15 2v4h4M9 14h7M12 11l-3 3 3 3"/>',
    'dash': '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    'electricity': '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
    'rent': '<path d="M3 21h18M5 21V4h10v17M15 9h4v12M8 8h1M11 8h1M8 12h1M11 12h1M8 16h1M11 16h1"/>',
    'service': '<path d="M14.7 6.3a4 4 0 0 0-5.4 5.2L3 17.8 6.2 21l6.3-6.3a4 4 0 0 0 5.2-5.4l-2.6 2.6-2.8-.4-.4-2.8z"/>',
    'generator': '<rect x="3" y="7" width="18" height="11" rx="2"/><path d="M7 7V4h4v3M6 18v2M18 18v2m-5.5-10-2.5 3h4l-2.5 3"/>',
    'tenants': '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.6-3.6 3.2-5.5 6.5-5.5s5.9 1.9 6.5 5.5M16 4.8a3.5 3.5 0 0 1 0 6.4M17.5 14.8c2.3.7 3.6 2.5 4 5.2"/>',
    'gear': '<path d="M9.84 4.92 L10.19 1.76 L13.81 1.76 L14.16 4.92 L15.47 5.47 L17.97 3.48 L20.52 6.03 L18.53 8.53 L19.08 9.84 L22.24 10.19 L22.24 13.81 L19.08 14.16 L18.53 15.47 L20.52 17.97 L17.97 20.52 L15.47 18.53 L14.16 19.08 L13.81 22.24 L10.19 22.24 L9.84 19.08 L8.53 18.53 L6.03 20.52 L3.48 17.97 L5.47 15.47 L4.92 14.16 L1.76 13.81 L1.76 10.19 L4.92 9.84 L5.47 8.53 L3.48 6.03 L6.03 3.48 L8.53 5.47Z"/><circle cx="12" cy="12" r="3.4"/>'}
def icon(name, cls=''):
    return f'<svg viewBox="0 0 24 24" aria-hidden="true"{f" class={cls}" if cls else ""}>{ICONS[name]}</svg>'
THEME_ICONS = ('<svg viewBox="0 0 24 24" aria-hidden="true" class=moon><path d="M21 13A9 9 0 1 1 11 3a7 7 0 0 0 10 10z"/></svg>'
               '<svg viewBox="0 0 24 24" aria-hidden="true" class=sun><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>')

# remembers the pages visited, so that Back returns to the one that led here (also after a Save)
TRAIL = ("(function(){var k='pd.trail',here=location.pathname+location.search,t=[];"
         "try{t=JSON.parse(sessionStorage.getItem(k))||[]}catch(e){}"
         "if(location.pathname==='/')t=[here];else if(document.title!=='Please check'){"
         "var i=t.lastIndexOf(here);if(i>=0)t=t.slice(0,i+1);else t.push(here)}"
         "try{sessionStorage.setItem(k,JSON.stringify(t.slice(-30)))}catch(e){}"
         "var b=document.querySelector('.back');if(!b)return;if(location.pathname==='/')b.remove();"
         "else b.href=(document.title==='Please check'?t[t.length-1]:t[t.length-2])||'/'})()")

# tick boxes: the one in the heading ticks or clears all
TICKS = ("<script>var all=document.getElementById('tickall'),ticks=[].slice.call(document.querySelectorAll('.tick'));"
         "function mark(){all.checked=ticks.every(function(c){return c.checked});"
         "ticks.forEach(function(c){var r=c.closest('tr');if(r.dataset.sheet)r.classList.toggle('noprint',!c.checked)})}"
         "all.onchange=function(){ticks.forEach(function(c){c.checked=all.checked});mark()};"
         "ticks.forEach(function(c){c.onchange=mark});mark();"
         "function printTicked(d,kind){var t=ticks.filter(function(c){return c.checked}).map(function(c){return c.value});"
         "if(!t.length){alert('Tick at least one tenant first.');return}"
         "location.href='/print?d='+d+'&kind='+kind+'&t='+t.join(',')}</script>")

def page(title, body):
    links = ''.join(f'<a href="{u}">{icon(i, "i-" + i)}{n}</a>' for u, n, i in
                    (('/', 'Dashboard', 'dash'), ('/tenants', 'Tenants', 'tenants'), ('/credits', 'Credit notes', 'credit'), ('/settings', 'Settings', 'gear')))
    return ('<!doctype html><html data-theme=dark><meta charset="utf-8"><meta name=viewport content="width=device-width,initial-scale=1">'
            f'<title>{esc(title)}</title>'
            "<script>try{if(localStorage.getItem('billing.theme')==='light')document.documentElement.setAttribute('data-theme','light')}catch(e){}</script>"
            '<link rel=stylesheet href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,700;12..96,800&family=Instrument+Sans:wght@400;500;600;700&display=swap">'
            f'<style>{CSS}</style><script>{SCRIPT}</script>'
            '<nav><div class=brand><i>RI</i><div><b>Property Desk</b><small>Rampuria Industries &amp; Investments Ltd.</small></div></div>'
            '<div id=clock aria-label="Clock"><b>&nbsp;</b><small>&nbsp;</small></div>'
            f'{links}<button type=button onclick="theme()" title="Switch between dark and light">{THEME_ICONS}Light / Dark</button></nav>'
            f'<main><a class="btn back" href="/">&larr; Back</a>{body}</main>'
            '<aside id=drawer aria-label=Details><button type=button class=x aria-label=Close>&times;</button><div></div></aside>'
            "<script>document.querySelectorAll('nav a').forEach(function(a){if(a.pathname===location.pathname)a.className='on'});" + TRAIL + "</script>")

# ---------- screens ----------
CHARTS = (('CESC units', ',.0f', False), ('CESC amount (Rs.)', ',.0f', False),
          ('Maximum demand', ',.1f', False), ('Power factor', '.2f', True))

CESC_KEYS = (('units', 'Units consumed'), ('paid', 'Amount for e-Payment (Rs.)'),
             ('max_demand', 'Max demand'), ('power_factor', 'Power factor'))

METER = '6725696'
REBATES = (('rebate_epay', 'Rebate for e-payment within due date (Rs.)'), ('rebate_timely', 'Rebate for timely payment (Rs.)'))
REBATES_FROM = cescbill.FROM

def payment(d):
    """Payment details of one month's CESC bill. A changed meter number carries on to later months."""
    all_p = store.get('cesc_payment', {})
    mine = dict(all_p.get(d, {}))
    if not mine.get('meter'):
        mine['meter'] = next((all_p[x]['meter'] for x in sorted(all_p, reverse=True) if x < d and all_p[x].get('meter')), METER)
    return mine

def bill_of(d):
    """The saved bill details of a month, with the figures worked out, or None."""
    rec = store.get('cesc_bill', {}).get(d)
    if not rec:
        return None
    c = cescbill.compute(rec['bill'], rec['duty'])
    p = payment(d)
    return rec['bill'], c, cescbill.settle(c, p.get('due'), p.get('paid_on'), p.get('paid_amt'))

def payment_rows(d):
    p = payment(d)
    rows = [('Meter No.', esc(p['meter'])), ('Due date for payment', day(p['due']) if p.get('due') else '-'),
            ('Date of payment', day(p['paid_on']) if p.get('paid_on') else '-')]
    found = bill_of(d)
    if found:
        _, c, st = found
        if p.get('paid_amt') is not None:
            rows.append(('Amount actually paid (Rs.)', money(p['paid_amt'])))
        if p.get('paid_on'):
            rows += [(REBATES[0][1].replace(' (Rs.)', ' earned'), money(st['earned_epay'])),
                     (REBATES[1][1].replace(' (Rs.)', ' earned'), money(st['earned_timely']))]
            if st['late']:
                rows.append(('<b>Paid late</b>', f'{st["days"]} day{"" if st["days"] == 1 else "s"}'))
        else:
            rows += [(label, money(c['rebate'])) for _, label in REBATES]
    return rows

def payment_form(q):
    d = q['d']
    if d not in dict(cesc_series()) and d not in store.period_dates():
        raise store.Problem('No such month.')
    p = payment(d)
    rows = (f'<tr><td>Meter No.</td><td><input name=meter value="{esc(p["meter"])}" autocomplete=off></td></tr>'
            f'<tr><td>Due date for payment</td><td><input type=date name=due value="{esc(p.get("due") or "")}"></td></tr>'
            f'<tr><td>Date of payment</td><td><input type=date name=paid_on value="{esc(p.get("paid_on") or "")}"></td></tr>')
    return page('CESC payment', f'<h2>CESC payment: {month(d)}</h2><form method=post action="/cesc-pay"><input type=hidden name=d value="{d}">'
                f'<table>{rows}<tr><td>Approval PIN</td><td><input type=password name=pin autocomplete=new-password></td></tr></table>'
                '<button>Save</button></form><p>The amount for e-Payment is entered with the other CESC figures.</p>')

def a_date(f, k, label):
    v = f.get(k, '').strip()
    if v:
        try:
            datetime.date.fromisoformat(v)
        except ValueError:
            raise store.Problem(f'Check the {label}.')
    return v

def pay_details(f, d):
    new = {}
    meter = f.get('meter', '').strip()
    if meter and meter != payment(d)['meter']:
        new['meter'] = meter
    new['due'] = a_date(f, 'due', 'due date')
    new['paid_on'] = a_date(f, 'paid_on', 'date of payment')
    return new

def put_payment(d, new):
    all_p = store.get('cesc_payment', {})
    all_p[d] = {**all_p.get(d, {}), **new}
    store.put(cesc_payment=all_p)

def save_payment(f):
    d = f.get('d', '')
    if d not in dict(cesc_series()) and d not in store.period_dates():
        raise store.Problem('No such month.')
    new = pay_details(f, d)
    store.check_pin(f.get('pin', ''))
    put_payment(d, new)
    return '/'

def savings_block():
    """What paying CESC on time and online has saved, and what paying late has cost."""
    rows, saved, lost = [], 0, 0
    for d in sorted(store.get('cesc_bill', {}), reverse=True):
        if not payment(d).get('paid_on'):
            continue
        _, c, st = bill_of(d)
        a, b = st['earned_epay'], st['earned_timely']
        cost = 2 * c['rebate'] - a - b + st['dps']
        saved, lost = saved + a + b, lost + cost
        rows.append(f'<tr><td>{month(d)}</td><td class=n>{money(a)}</td><td class=n>{money(b)}</td><td class=n>{money(a + b)}</td>'
                    f'<td class=n>{money(cost) if cost else "-"}</td></tr>')
    if not rows:
        return ''
    return ('<h2 id=savings>Savings from CESC rebates</h2><table><tr><th>Month</th><th class=n>e-Payment</th><th class=n>Timely payment</th>'
            f'<th class=n>Saved (Rs.)</th><th class=n>Rebate lost and late charges (Rs.)</th></tr>{"".join(rows)}'
            f'<tr><th>Total</th><th></th><th></th><th class=n>{money(saved)}</th><th class=n>{money(lost) if lost else "-"}</th></tr></table>')

# ---------- the month's CESC bill in full ----------
CHECKS = {}  # figures tried out but not saved yet, by month

def previous_month(d):
    return (datetime.date.fromisoformat(d).replace(day=1) - datetime.timedelta(1)).isoformat()

def defaults(d):
    """What a new bill starts with: standing rates, and what paying last month's bill brings forward."""
    s = store.period(d)['settings']
    b = dict(rate=calc.rate_for(int(d[5:7]), s), rent=350.0, bill_kva=load_for(d))
    found = bill_of(previous_month(d))
    if found and payment(previous_month(d)).get('paid_on'):
        st = found[2]
        b.update(bf=st['bf'], dps=st['dps'], reversal=st['reversal'])
    return b

def from_pdf(d):
    """Figures read out of the month's PDF in the CESC folder."""
    found = cescfiles.chosen(d)
    if not found:
        raise store.Problem(f'No PDF for {month(d)} was found. Save it in the {cescfiles.label(cescfiles.fin_year(d))} folder first.')
    b = cescbill.read_pdf(cescfiles.read(found[0]))
    if b is None:
        raise store.Problem(f'{os.path.basename(found[0])} could not be read. Please type the figures in.')
    if b['month'] != d[:7]:
        raise store.Problem(f'{os.path.basename(found[0])} is the bill for {month(b["month"] + "-01")}, not {month(d)}.')
    return b, os.path.basename(found[0])

def statement(d, b, c, duty):
    """The bill laid out line by line."""
    v = lambda k: b.get(k) or 0.0
    lines = [('Demand charge', v('demand')), (f'Unit charge: {val(v("units"))} units @ {v("rate"):.2f}', c['energy']),
             (f'Power factor rebate {v("pf_pct"):g}%', -c['pf']), ('Load factor surcharge', v('lf')), ('Excess drawal charge', v('excess')),
             (f'FPPAS {v("fppas_unit"):g} paise a unit' if v('fppas_unit') else f'FPPAS {v("fppas_pct"):g}%', c['fppas']), ('Other, before rebate and duty', v('other1')),
             (f'<i>Sub-total</i>', c['base']), ('Rebate for timely payment 1%', -c['rebate']), ('<b>Net charge</b>', c['net_charge']),
             ('Rental of meters', v('rent')), ('Brought forward from last bill', v('bf')), ('Delayed payment surcharge', v('dps')),
             ('Timely payment rebate taken back', v('reversal')), ('Other, after duty', v('other2')),
             (f'Govt. duty {duty:g}%', c['duty']), ('<b>Net amount (other than e-Payment)</b>', c['net']),
             ('Additional rebate for e-Payment 1%', -c['rebate']), ('<b>Net amount (e-Payment)</b>', c['epay']),
             ('<b>Amount for e-Payment</b>', c['pay_epay'])]
    zero = {'Load factor surcharge', 'Excess drawal charge', 'Other, before rebate and duty', 'Delayed payment surcharge',
            'Timely payment rebate taken back', 'Other, after duty'}
    return pairs([(k, money(x)) for k, x in lines if x or k not in zero])

def checks_of(d, b, c):
    """Points worth a second look."""
    out = []
    if b.get('printed') is not None and abs(b['printed'] - c['pay_epay']) >= 1:
        out.append(f'The bill shows Rs.{b["printed"]:,.0f} for e-Payment; these figures give Rs.{c["pay_epay"]:,.0f}. Please check them.')
    s = store.period(d)['settings']
    full = calc.rnd((b.get('bill_kva') or 0) * s['demand_rate'])
    if b.get('demand') and abs(full - b['demand']) >= 1:
        out.append(f'Demand charge: {val(b["bill_kva"])} kVA x Rs.{s["demand_rate"]:g} is Rs.{money(full)}; the bill charges Rs.{money(b["demand"])}.')
    due_lf = cescbill.expected_lf(b, d, load_for(d))
    if abs(due_lf - (b.get('lf') or 0)) >= 1:
        out.append(f'Load factor surcharge worked out from the units is Rs.{money(due_lf)}; entered Rs.{money(b.get("lf") or 0)}.')
    return out

def entry_form(q):
    d = q['d']
    if d[:7] < cescbill.FROM or d not in store.period_dates():
        raise store.Problem('Full bill details are kept from November 2026.')
    duty = store.period(d)['settings']['duty']
    rec, pay, note = store.get('cesc_bill', {}).get(d), payment(d), ''
    b = dict(rec['bill']) if rec else defaults(d)
    if 'cleared' in q and not rec:
        note = '<p class=warn>The saved bill details have been cleared.</p>'
    if 'check' in q and d in CHECKS:
        b, pay = CHECKS[d][0], {**pay, **CHECKS[d][1]}
        note = '<p class=warn>These figures are not saved yet.</p>'
    elif 'read' in q:
        got, name = from_pdf(d)
        b.update({k: v for k, v in got.items() if v is not None})
        pay = {**pay, **{k: got[k] for k in ('due', 'meter') if got.get(k)}}
        note = f'<p class=warn>Filled in from <b>{esc(name)}</b>. Please compare with the bill, then save.</p>'
        prev = previous_month(d)
        if got.get('prev_paid_on') and prev in store.period_dates() and not payment(prev).get('paid_on'):
            note += (f'<p class=warn>This bill shows {month(prev)} was paid on {day(got["prev_paid_on"])} '
                     f'(Rs.{money(got["prev_paid_amt"])}). <a href="/cesc-pay?d={prev}">Enter it there</a> if it is not recorded.</p>')
    def box(k, label):
        return (f'<tr><td>{label}</td><td><input class=r name="{k}" value="{val(b.get(k))}" inputmode=decimal autocomplete=off></td></tr>')
    def date_box(k, label, value):
        return f'<tr><td>{label}</td><td><input type=date name={k} value="{esc(value or "")}"></td></tr>'
    labels = {k: label for k, label, _ in cescbill.FIELDS}
    part = lambda title, keys, extra='': f'<h3>{title}</h3><table>{extra}{"".join(box(k, labels[k]) for k in keys)}</table>'
    result = ''
    if all(b.get(k) is not None for k in cescbill.NEEDED):
        c = cescbill.compute(b, duty)
        warn = ''.join(f'<p class=warn>{esc(x)}</p>' for x in checks_of(d, b, c))
        result = (f'<h3 id=result>Bill worked out</h3>{warn}<p>Load factor about {cescbill.load_factor(b, d, load_for(d)):.2f}%.</p>'
                  + statement(d, b, c, duty))
        ON_SCREEN[d] = (b, pay)  # what the print button shows
        result += f'<div class=acts>{btn(f"/cesc-print?d={d}", "Print this report")}{tally_buttons(d)}</div>'
    body = (f'<h2>CESC bill: {month(d)}</h2>{note}<div class=acts>{btn(f"/cesc-entry?d={d}&read=1", "Read from the PDF")}{cesc_button(d)}</div>'
            f'<form method=post action="/cesc-entry"><input type=hidden name=d value="{d}">'
            + part('Bill', (), date_box('bill_date', 'Date of bill', b.get('bill_date')) + date_box('due', 'Due date for payment', pay.get('due'))
                   + f'<tr><td>Bill ID</td><td><input name=bill_id value="{esc(b.get("bill_id") or "")}" inputmode=numeric autocomplete=off></td></tr>'
                   + f'<tr><td>Meter No.</td><td><input name=meter value="{esc(pay.get("meter"))}" autocomplete=off></td></tr>')
            + part('Consumption', ('units', 'bill_kva', 'md_kw', 'pf'))
            + part('Charges as billed', ('rate', 'demand', 'pf_pct', 'lf', 'excess', 'fppas_pct', 'fppas_unit', 'other1', 'other2', 'rent'))
            + part('Carried from the last bill', ('bf', 'dps', 'reversal'))
            + part('Check against the bill', ('printed',))
            + part('Payment (fill in when paid)', (), date_box('paid_on', 'Date of payment', pay.get('paid_on'))
                   + f'<tr><td>Amount actually paid, only if different (Rs.)</td><td><input class=r name=paid_amt value="{val(pay.get("paid_amt"))}" inputmode=decimal autocomplete=off></td></tr>')
            + '<div class=acts><button name=do value=check>Work out without saving</button></div>'
            f'{result}<p>Approval PIN <input type=password name=pin autocomplete=new-password> <button name=do value=save>Save</button>'
            + (' <button name=do value=clear>Clear saved bill</button>' if rec else '') + '</p></form>')
    return page('CESC bill', body)

def bill_id_of(text):
    text = (text or '').strip()
    if text and not (text.isdigit() and len(text) <= 15):
        raise store.Problem('The Bill ID should be figures only.')
    return text

def cesc_voucher(f, company):
    """The journal or payment voucher for a month's CESC bill, from the saved bill and what is entered on the screen."""
    d, kind = f.get('d', ''), f.get('t', '')
    rec = store.get('cesc_bill', {}).get(d)
    if kind not in ('journal', 'payment') or not rec:
        raise store.Problem('Save the bill details of this month first.')
    b, pay, kept = rec['bill'], payment(d), store.get('cesc_tally', {}).get(d, {})
    month_end = datetime.date.fromisoformat(d)
    bill_amount = rec['figures']['paid']
    bill_id = f.get('bill_id', b.get('bill_id') or kept.get('bill_id'))
    if not bill_id and 'bill_id' not in f:  # saved before the Bill ID was kept: take it from the PDF
        try:
            bill_id = from_pdf(d)[0].get('bill_id')
        except store.Problem:
            pass
    got = dict(bill_id=bill_id_of(bill_id), bank=f.get('bank', kept.get('bank', cesctally.BANKS[0][0])),
               mode=f.get('mode', kept.get('mode', cesctally.MODES[0])), ref=(f.get('ref', kept.get('ref', '')) or '').strip())
    if got['bank'] not in dict(cesctally.BANKS) or got['mode'] not in cesctally.MODES:
        raise store.Problem('Choose the bank and the mode of transfer.')
    if got['ref'] and not re.fullmatch(r'[A-Za-z0-9/-]{1,35}', got['ref']):
        raise store.Problem('The RTGS/NEFT number should be letters and figures only, without spaces.')
    amount = bill_amount
    if kind == 'payment':
        typed = number(f.get('amount'), 'the amount paid') if 'amount' in f else pay.get('paid_amt')
        amount = bill_amount if typed is None else typed
    got['amount'] = amount
    need = [] if got['bill_id'] else ['the Bill ID']
    if kind == 'journal':
        date = b.get('bill_date')
        need += [] if date else ['the date of bill (under Enter or edit bill details)']
    else:
        date = pay.get('paid_on')
        need += [] if date else ['the date of payment (under Enter or edit bill details)']
        need += [] if got['ref'] else [f'the {got["mode"]} number']
    if amount <= 0:
        need.append('the amount')
    if need:
        return None, got, need
    date, test = datetime.date.fromisoformat(date), bool(company) and tally.is_test(company)
    if kind == 'journal':
        v = cesctally.journal(month_end, date, b['units'], amount, got['bill_id'], test)
    else:
        v = cesctally.payment(month_end, date, amount, got['bank'], got['mode'], got['ref'], got['bill_id'], test)
    return v, got, need

def cesc_tally_page(q):
    d, kind = q.get('d', ''), q.get('t', '')
    company, problem, open_now = q.get('c', ''), '', []
    try:
        open_now = tally.companies()
        if company not in open_now:
            company = open_now[0] if len(open_now) == 1 else ''
    except store.Problem as e:
        company, problem = '', str(e)
    v, got, need = cesc_voucher(q, company)
    state = '-'
    if v and company:
        try:
            state = cesctally.check(v, datetime.date.fromisoformat(d), company, f'sent:cesc{kind}:{d}')['state']
        except store.Problem as e:
            problem = str(e)
    pick = lambda name, choices, now: (f'<select name={name}>' + ''.join(f'<option{" selected" if c == now else ""}>{esc(c)}</option>'
                                                                        for c in choices) + '</select>')
    line = lambda label, box: f'<tr><td>{label}</td><td>{box}</td></tr>'
    text = lambda name, value, extra='': f'<input name={name} value="{esc(value)}" autocomplete=off {extra}>'
    boxes = line('Bill ID', text('bill_id', got['bill_id'], 'inputmode=numeric'))
    if kind == 'payment':
        boxes += (line('Paid from', pick('bank', dict(cesctally.BANKS), got['bank'])) + line('By', pick('mode', cesctally.MODES, got['mode']))
                  + line('RTGS / NEFT number', text('ref', got['ref']))
                  + line('Amount transferred (Rs.)', text('amount', val(got['amount']), 'class=r inputmode=decimal')))
    if open_now:
        boxes += line('Company open in Tally', pick('c', open_now, company))
    title = 'Journal: bill received' if kind == 'journal' else 'Payment: bill paid'
    out = (f'<h2>Send to Tally: CESC {month(d)}</h2><h3>{title}</h3><form method=get action="/cesc-tally">'
           f'<input type=hidden name=d value="{esc(d)}"><input type=hidden name=t value="{esc(kind)}"><table>{boxes}</table>'
           '<div class=acts><button>Show the voucher</button></div></form>')
    if problem:
        out += f'<p class=err>{esc(problem)}</p>'
    elif company and tally.is_test(company):
        out += '<p class=warn><b>Test company.</b> The narration starts with TEST.</p>'
    elif company:
        out += f'<p class=warn><b>Live books:</b> this voucher will be created in {esc(company)}.</p>'
    if not v:
        return page('Tally', out + f'<p class=warn>Still needed: {esc(", ".join(need))}.</p>')
    chip = {'ready': '<span class="chip ok">Ready</span>', 'done': '<span class=chip>Already in Tally</span>', '-': '-',
            'sent': '<span class="chip warn">Sent by app, not found in Tally</span>'}.get(state, f'<span class="chip warn">{esc(state)}</span>')
    rows = ''.join(f'<tr><td>{side}</td><td>{esc(ledger)}</td><td class=n>{money(a)}</td></tr>' for ledger, a, side in v['lines'])
    out += (f'<h3>{v["type"]} dated {v["date"]:%d.%m.%Y} {chip}</h3><table><tr><th></th><th>Account</th><th class=n>Amount (Rs.)</th></tr>{rows}</table>'
            f'<p><b>Narration:</b> {esc(v["narration"])}</p>')
    if v.get('payee'):
        out += f'<p><b>Paid into:</b> {esc(v["payee"])}</p>'
    if kind == 'payment' and state == 'ready':
        try:
            made = cesc_voucher(dict(d=d, t='journal', bill_id=got['bill_id']), company)[0]
            if made and cesctally.check(made, datetime.date.fromisoformat(d), company, f'sent:cescjournal:{d}')['state'] == 'ready':
                out += '<p class=warn>The journal for this bill is not in Tally yet. Please send it too.</p>'
        except store.Problem:
            pass
    if state == 'ready':
        hidden = ''.join(f'<input type=hidden name={k} value="{esc(x)}">' for k, x in
                         dict(d=d, t=kind, c=company, bill_id=got['bill_id'], bank=got['bank'], mode=got['mode'], ref=got['ref'],
                              amount=val(got['amount'])).items())
        out += (f'<form method=post action="/cesc-tally-send">{hidden}<p>PIN <input type=password name=pin autocomplete=new-password> '
                '<button>Send to Tally</button></p></form>')
    return page('Tally', out)

def cesc_tally_send(f):
    d, kind, company = f.get('d', ''), f.get('t', ''), f.get('c', '')
    v, got, need = cesc_voucher(f, company)
    if need:
        raise store.Problem('Still needed: ' + ', '.join(need) + '.')
    store.check_pin(f.get('pin', ''))
    sent_key = f'sent:cesc{kind}:{d}'
    cesctally.check(v, datetime.date.fromisoformat(d), company, sent_key)
    if v['state'] != 'ready':
        raise store.Problem('This voucher is not ready to send. Press "Show the voucher" to see why.')
    results = tally.send_ready([v], company, sent_key)
    error = results[0][1]
    if not error:
        kept = store.get('cesc_tally', {})
        kept[d] = {**kept.get(d, {}), 'bill_id': got['bill_id'], **({k: got[k] for k in ('bank', 'mode', 'ref')} if kind == 'payment' else {})}
        store.put(cesc_tally=kept)
        if kind == 'payment':  # remember an amount that differs from the bill's
            bill_amount = store.get('cesc_bill')[d]['figures']['paid']
            put_payment(d, dict(paid_amt=None if abs(got['amount'] - bill_amount) < 0.005 else got['amount']))
    store.put(tally_result=dict(date=d, ok=0 if error else 1, failed=[f'{v["type"]}: {error}'] if error else []))
    return f'/cesc-tally-result?d={d}&t={kind}&c=' + urllib.parse.quote(company)

def cesc_tally_result(q):
    r = store.get('tally_result', {})
    bad = ''.join(f'<li>{esc(x)}</li>' for x in r.get('failed', []))
    again = f'/cesc-tally?d={urllib.parse.quote(q.get("d", ""))}&t={urllib.parse.quote(q.get("t", ""))}&c={urllib.parse.quote(q.get("c", ""))}'
    return page('Tally', f'<h2>Sent to Tally</h2><p>{r.get("ok", 0)} entry created.</p>'
                + (f'<div class=err><b>Not accepted:</b><ul>{bad}</ul></div>' if bad else '')
                + f'<p><a class=btn href="{esc(again)}">Check again</a></p>')

def tally_buttons(d):
    if not store.get('cesc_bill', {}).get(d):
        return ''
    return btn(f'/cesc-tally?d={d}&t=journal', 'Journal to Tally') + btn(f'/cesc-tally?d={d}&t=payment', 'Payment to Tally')

ON_SCREEN = {}

def print_report(q):
    """The worked-out bill on one A4 page: the figures on screen, or the saved ones."""
    d = q['d']
    rec = store.get('cesc_bill', {}).get(d)
    shown = None if 'saved' in q else ON_SCREEN.get(d)
    if not shown and not rec:
        raise store.Problem('There is nothing to print for this month yet.')
    b, pay = shown or (rec['bill'], payment(d))
    duty = rec['duty'] if rec and rec['bill'] == b else store.period(d)['settings']['duty']
    c = cescbill.compute(b, duty)
    date = lambda x: day(x) if x else '-'
    left = [('Date of bill', date(b.get('bill_date'))), ('Due date for payment', date(pay.get('due'))),
            ('Date of payment', date(pay.get('paid_on'))), ('Meter No.', esc(pay.get('meter') or '-'))]
    right = [('Units consumed', val(b.get('units'))), ('Billed kVA', val(b.get('bill_kva'))),
             ('Maximum demand (kW)', val(b.get('md_kw'))), ('Power factor', val(b.get('pf'))),
             ('Load factor (about)', f'{cescbill.load_factor(b, d, load_for(d)):.2f}%')]
    left.append(('', ''))
    top = ''.join(f'<tr><td>{a}</td><td class=n>{x}</td><td>{e}</td><td class=n>{y}</td></tr>'
                  for (a, x), (e, y) in zip(left, right))
    notes = ''.join(f'<p>Note: {esc(x)}</p>' for x in checks_of(d, b, c))
    unsaved = '' if rec and rec['bill'] == b else '<p><b>These figures are not saved yet.</b></p>'
    return page(f'CESC bill report {month(d)}', '<p class=noprint><button onclick="window.print()">Print / Save as PDF</button> '
                + btn(f'/cesc-entry?d={d}', 'Back to the bill') + '</p>'
                + f'<h2>CESC bill report: {month(d)}</h2><p>Rampuria Industries &amp; Investments Ltd.</p>{unsaved}'
                + f'<table>{top}</table><h3>Bill worked out (Rs.)</h3>{statement(d, b, c, duty)}{notes}')

def save_entry(f):
    d = f.get('d', '')
    if d[:7] < cescbill.FROM or d not in store.period_dates():
        raise store.Problem('Full bill details are kept from November 2026.')
    if f.get('do') == 'clear':
        return clear_entry(d, f.get('pin', ''))
    b = {}
    for k, label, signed in cescbill.FIELDS:
        text = (f.get(k) or '').strip()
        minus = signed and text.startswith('-')
        x = number(text[1:] if minus else text, label)
        b[k] = None if x is None else (-x if minus else x)
    b['bill_date'] = a_date(f, 'bill_date', 'date of bill')
    b['bill_id'] = bill_id_of(f.get('bill_id'))
    pay = pay_details(f, d)
    pay['paid_amt'] = number(f.get('paid_amt'), 'the amount paid')
    if f.get('do') != 'save':
        CHECKS[d] = (b, {**pay, 'meter': f.get('meter', '').strip()})
        return f'/cesc-entry?d={d}&check=1#result'
    missing = [label for k, label, _ in cescbill.FIELDS if k in cescbill.NEEDED and b[k] is None]
    if missing:
        raise store.Problem('Please fill in: ' + ', '.join(missing) + '.')
    store.check_pin(f.get('pin', ''))
    p = store.period(d)
    duty = p['settings']['duty']
    c = cescbill.compute(b, duty)
    figures = dict(units=b['units'], paid=b['printed'] if b['printed'] is not None else float(c['pay_epay']),
                   max_demand=b['md_kw'], power_factor=b['pf'], demand=b['demand'], fppas=c['fppas'],
                   excess=b['excess'] or 0.0, shortfall=max(b['lf'] or 0.0, 0.0))
    stored = store.get('period:' + d)
    earlier = store.get('cesc_bill', {}).get(d)  # keep what the month held before the first save, for clearing
    before = earlier.get('before') if earlier else {k: stored['cesc'].get(k) for k in store.LATER}
    store.put(cesc_bill={**store.get('cesc_bill', {}), d: dict(bill=b, duty=duty, figures=figures, before=before)})
    put_payment(d, pay)
    stored['cesc'].update({k: figures[k] for k in store.LATER})
    store.put(**{'period:' + d: stored})
    CHECKS.pop(d, None)
    store.backup('cesc-bill-' + d)
    return f'/cesc-entry?d={d}#result'

def clear_entry(d, pin):
    """Removes a month's saved bill details. Payment dates and tenant bills are left alone."""
    store.check_pin(pin)
    bills = store.get('cesc_bill', {})
    rec = bills.pop(d, None)
    if rec is None:
        raise store.Problem('There are no saved bill details for this month.')
    store.backup('before-clear-cesc-bill-' + d)
    if rec.get('before'):
        stored = store.get('period:' + d)
        stored['cesc'].update(rec['before'])
        store.put(**{'period:' + d: stored})
    store.put(cesc_bill=bills)
    CHECKS.pop(d, None)
    return f'/cesc-entry?d={d}&cleared=1'

def past():
    """Months before the app: built-in figures, plus anything typed in or corrected here."""
    return {**CESC_HISTORY, **{d: tuple(v) for d, v in store.get('cesc_history', {}).items()}}

def cesc_list(q):
    periods = store.period_dates()
    data = past()
    rows = ''
    for d in sorted(data, reverse=True):
        if d in periods:
            continue
        rows += (f'<tr><td>{month(d)}</td>' + ''.join(f'<td class=n>{"-" if v is None else val(v)}</td>' for v in data[d])
                 + f'<td><a href="/cesc-edit?d={d}">Edit</a></td></tr>')
    return page('CESC figures', '<h2>Past CESC figures</h2><p>November 2026 onwards comes from the Readings screen of each month.</p>'
                '<table><tr><th>Month</th>' + ''.join(f'<th class=n>{l}</th>' for _, l in CESC_KEYS) + f'<th></th></tr>{rows}</table>')

def cesc_form(q):
    d = q['d']
    if d not in CESC_HISTORY or d in store.period_dates():
        raise store.Problem('No such past month.')
    rows = ''.join(f'<tr><td>{l}</td><td><input class=r name={k} value="{val(v)}" inputmode=decimal></td></tr>'
                   for (k, l), v in zip(CESC_KEYS, past()[d]))
    return page('CESC figures', f'<h2>CESC figures: {month(d)}</h2><form method=post action="/cesc-edit"><input type=hidden name=d value="{d}">'
                f'<table>{rows}<tr><td>Approval PIN</td><td><input type=password name=pin autocomplete=new-password></td></tr></table><button>Save</button></form>')

def save_cesc(f):
    d = f.get('d', '')
    if d not in CESC_HISTORY or d in store.period_dates():
        raise store.Problem('No such past month.')
    values = [number(f.get(k), l) for k, l in CESC_KEYS]
    store.check_pin(f.get('pin', ''))
    store.put(cesc_history={**store.get('cesc_history', {}), d: values})
    return '/cesc'

def cesc_series():
    data = past()
    for d in store.period_dates():
        c = store.period(d)['cesc']
        v = tuple(c.get(k) for k in ('units', 'paid', 'max_demand', 'power_factor'))
        if any(x is not None for x in v):
            data[d] = v
    return sorted(data.items())

def chart(title, fmt, line, points, labels):
    """One SVG chart: bars from zero, or a line on its own scale for power factor."""
    W, H, top, bottom, left = 620, 230, 18, 34, 6
    known = [v for _, v in points if v]
    if not known:
        return ''
    lo = math.floor(min(known) - 0.5) if line else 0
    hi = math.ceil(max(known) + 0.5) if line else max(known) * 1.08
    step = (W - 2 * left) / len(points)
    y = lambda v: top + (H - top - bottom) * (1 - (v - lo) / (hi - lo))
    out, path, pen = '', '', 'M'
    for i, (d, v) in enumerate(points):
        x = left + step * (i + 0.5)
        name = datetime.date.fromisoformat(d).strftime("%b'%y")
        if not line or labels or i % 6 == 0:
            if labels or i % 6 == 0:
                start = '' if labels or i else ' style="text-anchor:start"'
                out += f'<text x="{x if labels or i else 0:.1f}" y="{H - 14}" class=ax{start}>{name}</text>'
        if not v:  # no figure on record: leave a gap rather than draw zero
            pen = 'M'
            if labels:
                out += f'<text x="{x:.1f}" y="{H - bottom - 6}" class=ax>n/a</text>'
            continue
        tip = f'<title>{name}: {v:{fmt}}</title>'
        if line:
            path += f'{pen}{x:.1f} {y(v):.1f}'
            pen = 'L'
            out += f'<circle cx="{x:.1f}" cy="{y(v):.1f}" r="{3.5 if labels else 2}" class=dot>{tip}</circle>'
        else:
            out += f'<rect x="{x - step * 0.36:.1f}" y="{y(v):.1f}" width="{step * 0.72:.1f}" height="{H - bottom - y(v):.1f}" rx="2" class=bar>{tip}</rect>'
        if labels:
            short = f'{v / 1000:.0f}k' if v >= 10000 else f'{v:{".1f" if v < 1000 else ",.0f"}}'
            out += f'<text x="{x:.1f}" y="{y(v) - 6:.1f}" class=vl>{short}</text>'
    if path:
        out = f'<path d="{path}" class=ln />' + out
    last = next((d, v) for d, v in reversed(points) if v)
    year = str(int(last[0][:4]) - 1) + last[0][4:7]
    before = next((v for d, v in cesc_points[title] if d.startswith(year) and v), None)
    note = f'{month(last[0])}: <b>{last[1]:{fmt}}</b>'
    if before:
        note += f' &nbsp; same month last year: {before:{fmt}}'
    return (f'<div class=card><h3>{title}</h3><p>{note}</p><svg viewBox="0 0 {W} {H}" role=img aria-label="{title} by month">'
            f'<line x1="0" y1="{H - bottom}" x2="{W}" y2="{H - bottom}" class=base />{out}</svg></div>')

cesc_points = {}

def charts(all_months):
    series = cesc_series()
    out = ''
    for i, (title, fmt, line) in enumerate(CHARTS):
        cesc_points[title] = [(d, v[i]) for d, v in series]
        shown = cesc_points[title] if all_months else cesc_points[title][-13:]
        out += chart(title, fmt, line, shown, not all_months)
    pick = ('<a href="/units#charts">Last 13 months</a> | <b>Since April 2010</b>' if all_months
            else '<b>Last 13 months</b> | <a href="/units?all=1#charts">Since April 2010</a>')
    return f'<h2 id=charts>CESC charts</h2><p>{pick}</p><div class=grid>{out}</div>'

def row_and_drawer(key, cells, title, detail):
    """A table row, and what the side drawer shows for it."""
    return f'<tr class=hov data-d="{key}">{cells}</tr>', f'<template id="{key}"><h3>{title}</h3>{detail}</template>'

def pairs(items):
    return '<table>' + ''.join(f'<tr><td>{k}</td><td class=n>{v}</td></tr>' for k, v in items) + '</table>'

def scroll_table(head, rows):
    return (f'<div class=scroll><table><tr>' + ''.join(f'<th{" class=n" if h[:1] == "#" else ""}>{h.lstrip("#")}</th>' for h in head)
            + '</tr>' + ''.join(r for r, _ in rows) + '</table></div>' + ''.join(d for _, d in rows))

HISTORY = {}

def history():
    """History as listed: a tenant who has left is not shown for a month in which no units were used."""
    gone = store.departed_names()
    out = {d: [r for r in rows if not (r[0] in gone and not r[1])] for d, rows in all_history().items()}
    return {d: rows for d, rows in out.items() if rows}

def left_out(d):
    """Departed tenants not listed for a month although an amount is on record: (name, amount)."""
    gone = store.departed_names()
    return [(r[0], r[2]) for r in all_history().get(d, []) if r[0] in gone and not r[1] and r[2]]

def all_history():
    """Electricity billed to each customer before the app: month end -> [name, units, amount]."""
    if not HISTORY:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'history.json'), encoding='utf-8') as f:
                HISTORY.update(json.load(f))
        except FileNotFoundError:
            pass
    return HISTORY

def chip(text, kind=''):
    return f'<span class="chip {kind}">{text}</span>'

def status_chip(status):
    return chip(status.title(), 'ok' if status == 'approved' else 'warn')

def figure(x, f=',.0f'):
    return '-' if x is None else format(x, f)

def electricity_off(p, b, prefix='ELS'):
    """(taxable, total, numbers) that credit notes take off one of the app's electricity bills."""
    return credits.off(store.bill_no(p, prefix, b['number']), p['reading_date']) if b['number'] else (0, 0, [])

def electricity_months():
    """Every month with electricity figures, newest first: dicts for the ribbons and the month list."""
    periods, old, cesc = store.period_dates(), history(), past()
    out = []
    for d in sorted(set(periods) | set(old) | set(cesc), reverse=True):
        if d in periods:
            p = store.period(d)
            bs = p['bills'].values()
            reimb, gst = sum(b['reimb'] for b in bs), sum(b['service'] for b in bs)
            gst -= sum(electricity_off(p, b)[1] for b in bs)
            reimb -= sum(electricity_off(p, b, 'ELR')[1] for b in bs)
            c = p['cesc']
            out.append(dict(d=d, period=p, bills=len(bs), units=c.get('units'), paid=c.get('paid'),
                            reimb=reimb if bs else None, gst=gst if bs else None, total=reimb + gst if bs else None,
                            chip=status_chip(p['status'])))
        elif d < periods[0]:
            rows = old.get(d, [])
            c = cesc.get(d, (None, None))
            out.append(dict(d=d, period=None, bills=sum(1 for r in rows if r[2]), units=c[0], paid=c[1], reimb=None, gst=None,
                            total=sum(r[2] for r in rows) - sum(a for a, _ in credits.off_month(d).values()) if rows else None,
                            chip=chip('Earlier')))
    return out

def btn(href, text):
    return f'<a class=btn href="{href}">{text}</a>'

def electricity_row(p, name, b):
    note, total = '', b['reimb'] + b['service']
    for prefix, part in (('ELS', 'service'), ('ELR', 'reimb')):
        taxable, amount, by = electricity_off(p, b, prefix)
        if by:
            total -= amount
            note += f'<br><small><b>{store.bill_no(p, prefix, b["number"])} {"reversed" if amount >= b[part] - 1 else "reduced"} by {esc(", ".join(by))}</b></small>'
    return (f'<tr><td>{esc(name)}<br><small>No. {b["number"] or 0:03d}</small>{note}</td>'
            f'<td class=n>{val(b["units"])}</td><td class=n>{money(total)}</td></tr>')

def electricity_detail(m):
    """Tenant electricity bills of one month, for the side drawer."""
    d, p = m['d'], m['period']
    if p:
        acts = btn(f'/readings?d={d}', 'Readings') + btn(f'/bills?d={d}', 'Bills') + btn(f'/sheet?d={d}', 'Reading sheet')
        if p['status'] == 'approved':
            acts += btn(f'/tally?d={d}', 'Send to Tally')
        figures = [('Bills', m['bills'] or '-'), ('Reimbursement (Rs.)', money(m['reimb']) if m['bills'] else '-'),
                   ('GST bills (Rs.)', money(m['gst']) if m['bills'] else '-'), ('Total billed (Rs.)', money(m['total']) if m['bills'] else '-')]
    else:
        acts = ''
        figures = [('Billed to tenants, excl. GST (Rs.)', figure(m['total']))]
    out = f'<div class=acts>{acts}</div>'
    if p and p['status'] == 'approved':
        hand = [t['name'] for t in p['tenants'] if (p['rows'][str(t['id'])].get('final') or {}).get('hand')]
        if d == '2026-11-30':
            out += '<p><small>Entered in Tally by hand. These cannot be sent to your live books again.</small></p>'
        elif hand:
            out += f'<p><small>{esc(", ".join(hand))}: entered in Tally by hand, and will not be sent again.</small></p>'
    out += pairs(figures)
    if not p:
        rows = history().get(d)
        less = credits.off_month(d)
        if rows:
            out += ('<h4>Tenants</h4><table><tr><th>Name</th><th class=n>Units</th><th class=n>Rs.</th></tr>'
                    + ''.join(f'<tr><td>{esc(n)}{marked(less[n][1], (a or 0) - less[n][0], a or 0) if n in less else ""}</td><td class=n>{val(u)}</td>'
                              f'<td class=n>{figure((a or 0) - less[n][0]) if n in less else figure(a) if a else "-"}</td></tr>' for n, u, a in rows)
                    + '</table><p><small>Amounts exclude GST, as in your Customer Billing file.</small></p>')
        out += ''.join(f'<p><small>Not listed: {esc(n)} (left, no units). Rs.{a:,.0f} excl. GST is on record for this month.</small></p>'
                       for n, a in left_out(d))
    elif p['bills']:
        names = {str(t['id']): t['name'] for t in p['tenants']}
        out += ('<h4>Tenants</h4><table><tr><th>Name</th><th class=n>Units</th><th class=n>Rs.</th></tr>'
                + ''.join(electricity_row(p, names[i], b) for i, b in p['bills'].items()) + '</table>')
    return out + '<h4>Reports</h4><div class=acts>' + btn('/electricity', 'Summary, all months') + '</div>'

def cesc_detail(d, values, series, units):
    """One month's CESC bill, for the side drawer."""
    periods = store.period_dates()
    acts = cesc_button(d)
    full = d in periods and d[:7] >= cescbill.FROM
    if full:
        acts += btn(f'/cesc-entry?d={d}', 'Enter or edit bill details') + tally_buttons(d)
    elif d in periods:
        acts += btn(f'/readings?d={d}', 'Enter or edit figures')
    elif d in CESC_HISTORY:
        acts += btn(f'/cesc-edit?d={d}', 'Edit figures')
    formats = (',.0f', ',.0f', ',.1f', '.2f')
    year = str(int(d[:4]) - 1) + d[4:7]
    before = next((v for x, v in series.items() if x.startswith(year)), None)
    out = (f'<div class=acts>{acts}</div><table><tr><th></th><th class=n>This month</th><th class=n>A year before</th></tr>'
           + ''.join(f'<tr><td>{l}</td><td class=n>{figure(values[i], formats[i])}</td><td class=n>{figure(before[i], formats[i]) if before else "-"}</td></tr>'
                     for i, (_, l) in enumerate(CESC_KEYS))
           + (f'<tr><td>Contracted load (kW)</td><td class=n>{load_for(d):g}</td><td></td></tr>' if d >= '2022-04' else '') + '</table>')
    out += '<h4>Payment</h4>' + pairs(payment_rows(d))
    if not full:
        out += '<div class=acts>' + btn(f'/cesc-pay?d={d}', 'Enter or edit payment details') + '</div>'
    found = bill_of(d)
    if found:
        out += '<h4>Bill details</h4>' + statement(d, found[0], found[1], store.get('cesc_bill')[d]['duty'])
        out += f'<div class=acts>{btn(f"/cesc-print?d={d}&saved=1", "Print this report")}</div>'
    if d in units:
        out += unit_detail(d, *units[d], values[0])
    return (out + '<h4>All months</h4><div class=acts>' + btn('/units', 'Reports and charts') + btn('/cesc-files', 'Bill files') + '</div>')

def home(q):
    """Electricity: the month-by-month list."""
    rows = []
    for m in electricity_months():
        d = m['d']
        if not m['period'] and d not in history():
            continue
        cells = (f'<td>{month(d)}</td><td>{m["chip"]}</td><td class=n>{m["bills"] or "-"}</td><td class=n>{figure(m["units"])}</td>'
                 f'<td class=n>{figure(m["paid"])}</td><td class=n>{figure(m["reimb"], ",.2f")}</td><td class=n>{figure(m["gst"], ",.2f")}</td>'
                 f'<td class=n>{figure(m["total"], ",.2f")}</td>')
        rows.append(row_and_drawer('m' + d, cells, f'{month(d)} {m["chip"]}', electricity_detail(m)))
    table = scroll_table(['Month', 'Status', '#Bills', '#CESC units', '#CESC amount (Rs.)', '#Reimbursement (Rs.)',
                          '#GST bills (Rs.)', '#Total billed (Rs.)'], rows)
    return page('Summary', f'<h2>Tenant electricity bills</h2>{start_electricity()}{table}<p>Point at a month, or click it, to see its details and actions. Totals for &quot;Earlier&quot; months exclude GST.</p>')

def start_electricity():
    dates = store.period_dates()
    if store.period(dates[-1])['status'] != 'approved':
        return ''
    nxt = calc.next_month_end(datetime.date.fromisoformat(dates[-1]))
    return f'<form method=post action="/start"><button>Start {nxt:%B %Y}</button></form>'

# ---------- dashboard ----------
def ribbon(key, title, note, state, amount, heading, detail):
    return (f'<div class="ribbon hov" data-d="{key}"><div class=when><b>{title}</b><small>{note}</small></div>{state}'
            f'<span class=amt>{amount}</span></div>', f'<template id="{key}"><h3>{heading}</h3>{detail}</template>')

def block(name, title, buttons, ribbons, foot, wide=False):
    body = ''.join(r for r, _ in ribbons) or '<p class=blockfoot>Nothing yet.</p>'
    tabs = ''
    # One tab for each financial year; only the chosen year's months are listed, newest year first.
    years = [int(k[:4]) - (int(k[5:7]) < 4) for k in re.findall(r'data-d="[a-z](\d{4}-\d{2})', body)]
    if len(set(years)) > 1:
        label = lambda y: f'{y}-{(y + 1) % 100:02d}'
        top, rest = max(years), iter(years)
        body = re.sub(r'<div class="ribbon hov"', lambda m: f'{m[0]} data-fy="{label(y := next(rest))}"{"" if y == top else " hidden"}', body)
        chips = ''.join(f'<button type=button data-fy="{label(y)}" aria-pressed={"true" if y == top else "false"}>{label(y)}</button>'
                        for y in sorted(set(years), reverse=True))
        tabs = (f'<div class=years data-card="{name}"><button type=button class=step data-step=-1 aria-label="Later years">&lsaquo;</button>'
                f'<div class=strip>{chips}</div><button type=button class=step data-step=1 aria-label="Earlier years">&rsaquo;</button></div>')
    return (f'<section class="block{" wide" if wide else ""}"><div class=blockhead><h2>{icon(name)}{title}</h2>{buttons}</div>{tabs}<div class=ribbons>{body}</div>'
            f'<p class=blockfoot>{foot}</p></section>' + ''.join(d for _, d in ribbons))

def start_run(kind):
    key, ok = charges.startable().get(kind, (None, False))
    if not ok:
        return ''
    return f'<form method=post action="/run-start"><input type=hidden name=t value={kind}><button>Start {kmonth(key)}</button></form>'

def run_part(k, prefix, label):
    """Drawer section for the invoices of one series in one monthly run."""
    r = charges.run(k)
    bills, notes = [], {}
    for b in r['bills']:
        if b['prefix'] != prefix:
            continue
        no = charges.number(b)
        taxable, amount, by = credits.off(no, b['date'])
        if by:
            left = round(b['taxable'] - taxable, 2)
            share = left / b['taxable'] if b['taxable'] else 0
            notes[no] = marked(by, left, b['taxable'])
            b = dict(b, taxable=left, total=round(b['total'] - amount, 2), cgst=round(b['cgst'] * share, 2), sgst=round(b['sgst'] * share, 2))
        bills.append(b)
    who = charges.names()
    total = lambda f: money(sum(b[f] for b in bills))
    out = f'<h4>{label} {status_chip(r["status"])}</h4>'
    acts = f'<a class=btn href="/run?k={k}">{"View invoices" if r["status"] == "approved" else "Check and approve"}</a>'
    if r['status'] == 'approved':
        acts += f'<a class=btn href="/tally?k={k}">Send to Tally</a>'
        if bills and all(b['hand'] for b in bills):
            out += '<p><small>Entered in Tally by hand. These cannot be sent to your live books again.</small></p>'
        elif any(b['hand'] for b in bills):
            out += '<p><small>Some were entered in Tally by hand. Those will not be sent to your live books again.</small></p>'
    acts += f'<a class=btn href="/register?k={k}&p={prefix}">Report</a>'
    out += f'<div class=acts>{acts}</div>'
    if not bills:
        return out + '<p>Nothing raised yet.</p>'
    out += ('<table><tr><th>Tenant</th><th class=n>Taxable</th><th class=n>Total</th></tr>'
            + ''.join(f'<tr><td>{esc(who[b["tid"]]["name"])}<br><small>{charges.number(b)}, {day(b["date"])}</small>{notes.get(charges.number(b), "")}</td>'
                      f'<td class=n>{money(b["taxable"])}</td><td class=n>{money(b["total"])}</td></tr>' for b in bills)
            + f'<tr><th>Total</th><th class=n>{total("taxable")}</th><th class=n>{total("total")}</th></tr></table>'
            + pairs([('CGST', total('cgst')), ('SGST', total('sgst'))]))
    return out

PAST = []

def past_bills_raw():
    """Bills raised outside this app, as read from Tally, before any credit note."""
    if not PAST:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'past_bills.json'), encoding='utf-8') as f:
                PAST.extend(json.load(f))
        except FileNotFoundError:
            pass
    return PAST + credits.added()

def past_bills():
    """The same bills with confirmed credit notes taken off."""
    out, offs = [], credits.offs()
    for b in past_bills_raw():
        taxable, total, by = offs.get((b['no'], b['date']), (0, 0, []))
        if by:
            less = lambda x, y: None if x is None else round(x - y, 2)
            left = less(b['taxable'], taxable)
            share = left / b['taxable'] if b['taxable'] else 0
            b = dict(b, taxable=left, total=less(b['total'], total), by=by, was=b['taxable'],
                     cgst=None if b['cgst'] is None else round(b['cgst'] * share, 2),
                     sgst=None if b['sgst'] is None else round(b['sgst'] * share, 2))
        out.append(b)
    return out

def marked(by, left, was):
    """The note on a bill that a credit note has reversed or reduced."""
    word = 'Reversed' if abs(left) < 1 else 'Reduced'
    return f'<br><small><b>{word} by {esc(", ".join(by))}</b> (was Rs.{money(was)} before GST)</small>'

def past_detail(bills, parts):
    # Before August 2023 these were journal entries; a ledger export has no GST lines.
    plain = any(b['total'] is None for b in bills)
    detail = ''
    for _, prefix, heading, _ in parts:
        mine = [b for b in bills if b['s'] == prefix]
        if not mine:
            continue
        total = lambda f: money(sum(b[f] for b in mine))
        cell = lambda b: '' if plain else f'<td class=n>{money(b["total"])}</td>'
        detail += (f'<h4>{"Journal entries" if plain else heading}</h4><table><tr><th>Tenant</th><th class=n>Taxable</th>'
                   + ('' if plain else '<th class=n>Total</th>') + '</tr>'
                   + ''.join(f'<tr><td>{esc(b["who"])}<br><small>{esc(b["no"])}, {day(b["date"])}<br>{esc(b["what"])}</small>'
                             + (f'<br><small><b>Please check: {esc(b["check"])}</b></small>' if b.get('check') else '')
                             + (marked(b['by'], b['taxable'], b['was']) if b.get('by') else '')
                             + f'</td><td class=n>{money(b["taxable"])}</td>{cell(b)}</tr>' for b in mine)
                   + f'<tr><th>Total</th><th class=n>{total("taxable")}</th>'
                   + ('' if plain else f'<th class=n>{total("total")}</th>') + '</tr></table>'
                   + ('<p><small>GST is not in the ledger file, so amounts are without GST.</small></p>' if plain
                      else pairs([('CGST', total('cgst')), ('SGST', total('sgst'))])))
    return detail

def past_ribbon(name, ym, bills, parts):
    plain = any(b['total'] is None for b in bills)
    detail = past_detail(bills, parts)
    title = kmonth('adv:' + ym)
    word = ('entry', 'entries') if plain else ('invoice', 'invoices')
    note = (f'{len(bills)} {word[len(bills) != 1]}' + (' &middot; excl. GST' if plain else '')
            + (' &middot; please check' if any(b.get('check') for b in bills) else ''))
    amount = sum(b['taxable' if plain else 'total'] for b in bills)
    return ribbon(f'{name}{ym}', title, note, '<span class="chip ok">In Tally</span>', f'Rs.{amount:,.0f}',
                  f'{ {"r": "Rent", "s": "Service charges", "g": "Generator"}[name]}: {title}', detail)

def charge_ribbons(name, parts):
    """One ribbon per month. parts: (run type, series, drawer heading, note) making up this block."""
    months = {}
    for k in charges.keys():
        kind, ym = k.split(':')
        for part in parts:
            if part[0] == kind:
                months.setdefault(ym, []).append((k, part[1], part[2], part[3]))
    out = []
    past = {}
    for _, prefix, _, _ in parts:
        for b in past_bills():
            if b['s'] == prefix:
                past.setdefault(b['month'], []).append(b)
    for ym in sorted(set(months) | set(past), reverse=True):
        if ym not in months:
            out.append(past_ribbon(name, ym, past[ym], parts))
            continue
        total, count, draft, detail = 0, 0, False, ''
        notes = []
        for k, prefix, heading, note in months[ym]:
            r = charges.run(k)
            bills = [b for b in r['bills'] if b['prefix'] == prefix]
            if prefix == 'CAM' and not bills:
                continue
            total += sum(b['total'] - credits.off(charges.number(b), b['date'])[1] for b in bills)
            count += len(bills)
            draft = draft or r['status'] != 'approved'
            if note:
                notes.append(note)
            detail += run_part(k, prefix, heading)
        # Bills read from Tally for a series the app has no run for in this month.
        covered = {prefix for k, prefix, _, _ in months[ym] if any(b['prefix'] == prefix for b in charges.run(k)['bills'])}
        extra = [b for b in past.get(ym, []) if b.get('added') or b['s'] not in covered]
        if extra:
            total += sum(b['total'] for b in extra)
            count += len(extra)
            detail += past_detail(extra, parts)
        title = kmonth(months[ym][0][0])
        detail += ('<h4>Masters</h4><div class=acts><a class=btn href="/charges">Charges and increases</a>'
                   '<a class=btn href="/rent">All months</a></div>')
        note = f'{count} invoice{"" if count == 1 else "s"}' + (f' &middot; {" + ".join(notes)}' if notes else '')
        out.append(ribbon(f'{name}{ym}', title, note, status_chip('draft' if draft else 'approved'), f'Rs.{total:,.0f}',
                          f'{ {"r": "Rent", "s": "Service charges", "g": "Generator"}[name]}: {title}', detail))
    return out

def dashboard(q):
    charges.auto_drafts()
    rent = charge_ribbons('r', [('adv', 'RNT', 'Rent invoices', '')])
    service = charge_ribbons('s', [('adv', 'SCG', 'Service charge invoices', ''), ('adv', 'CAM', 'Common Area Maintenance (CAM)', '')])
    generator = charge_ribbons('g', [('adv', 'GSC', 'Monthly charge (in advance)', 'monthly'),
                                     ('gen', 'GEN', 'Running charges', 'running')])
    cesc, series, units = [], dict(cesc_series()), month_units()
    for d in sorted(set(series) | set(store.period_dates()), reverse=True):
        v = series.get(d, (None,) * 4)
        note = ' &middot; '.join(x for x in (f'{v[0]:,.0f} units' if v[0] is not None else '',
                                             f'MD {v[2]:g}' if v[2] else '', f'PF {v[3]:g}' if v[3] else '') if x) or 'Bill not entered yet'
        pdf = cesc_button(d).replace('CESC bill (PDF)', 'PDF').replace('<a ', '<a onclick="event.stopPropagation()" ')
        amount = '' if v[1] is None else f'Rs.{v[1]:,.0f}'
        cesc.append(ribbon('c' + d, month(d), note, pdf, amount, f'CESC bill: {month(d)}', cesc_detail(d, v, series, units)))
    tenants = []
    for m in electricity_months():
        d = m['d']
        if not m['period'] and d not in history():
            continue
        p = m['period']
        waiting = bool(p) and p['status'] != 'approved' and any(
            t['active'] and t['mode'] == 'bill' and p['rows'][str(t['id'])].get('present') is None for t in p['tenants'])
        note = ' &middot; '.join(x for x in (f'{m["bills"]} bill{"" if m["bills"] == 1 else "s"}' if m['bills'] else '',
                                             'readings awaited' if waiting else '', '' if p else 'excl. GST') if x)
        amount = '' if m['total'] is None else f'Rs.{m["total"]:,.0f}'
        tenants.append(ribbon('e' + d, month(d), note, m['chip'], amount, f'Tenant electricity: {month(d)} {m["chip"]}', electricity_detail(m)))
    ahead = charges.increases_ahead()[:2]
    who = charges.names()
    coming = '; '.join(f'{esc(who[c["tid"]]["name"].split()[0])} {charges.KINDS[c["kind"]].split()[0].lower()} from {day(x)}' for x, c, _ in ahead)
    body = (reminders() + '<div class=blocks>'
            + block('rent', 'Rent', btn('/analysis?b=rent', 'Analysis') + btn('/charges', 'Charges') + start_run('adv'), rent,
                    'Totals include GST unless marked.' + (f' Next increases: {coming}.' if coming else ''))
            + block('service', 'Service Charges', btn('/analysis?b=service', 'Analysis'), service, 'Totals include GST unless marked. Approved together with Rent.')
            + block('generator', 'Generator', btn('/analysis?b=generator', 'Analysis') + start_run('gen'), generator, 'Totals include GST unless marked.')
            + block('electricity', 'CESC Bills', btn('/cesc-files', 'Bill files'), cesc, 'What the company pays CESC.', True)
            + block('tenants', 'Tenant Electricity Bills', btn('/analysis?b=electricity', 'Analysis') + btn('/electricity', 'Summary') + start_electricity(), tenants,
                    'What is recovered from tenants.', True)
            + '</div>')
    return page('Dashboard', body)

def register(q):
    """A printable list of one month's invoices of one series."""
    k, p = q['k'], q['p']
    if p not in charges.SERIES:
        raise store.Problem('No such series.')
    r = charges.run(k)
    title = {'RNT': 'Rent', 'SCG': 'Service charges', 'GSC': 'Generator monthly charge', 'GEN': 'Generator running charges'}[p]
    draft = '' if r['status'] == 'approved' else '<p class=warn>Draft: not approved yet.</p>'
    return page('Report', f'<h2>{title}: {kmonth(k)}</h2>{draft}<p class=noprint><button onclick="window.print()">Print / Save as PDF</button></p>'
                + bill_rows(dict(r, bills=[b for b in r['bills'] if b['prefix'] == p])))

def readings(q):
    d = q['d']
    p = store.period(d)
    locked = p['status'] == 'approved'
    dis = ' disabled' if locked else ''
    fixed = store.from_bill(d)
    def fields(later):
        return ''.join(f'<tr><td>{label}</td><td><input class=r name="c_{k}" value="{val(p["cesc"].get(k))}"{" disabled" if k in fixed else "" if later else dis}></td></tr>'
                       for k, label in store.CESC_FIELDS if (k in store.LATER) == later)
    rows = ''
    for t in p['tenants']:
        if not t['active']:
            continue
        r = p['rows'][str(t['id'])]
        u = calc.units_of(r)
        i = t['id']
        dis = ' disabled' if locked or r.get('final') else ''
        rows += (f'<tr><td>{esc(t["floor"])}</td><td>{esc(t["name"])}{" (vacant premises)" if t.get("vacant") else ""}</td><td class=n>{val(r["prev"])}</td>'
                 f'<td><input class=r name="p_{i}" value="{val(r["present"])}" inputmode=decimal{dis}></td>'
                 f'<td><input class=r name="x_{i}" value="{val(r["extra"]) if r["extra"] else ""}"{dis}></td>'
                 f'<td class=n>{"" if u is None else val(u)}</td><td class=n>{val(r["prev_units"])}</td></tr>')
    dis = ' disabled' if locked else ''
    msgs = ''
    if not locked:
        errors, warnings = store.checks(p)
        if warnings:
            msgs += '<div class=warn>' + '<br>'.join(map(esc, warnings)) + '</div>'
        if errors:
            msgs += '<p class=err><b>Still needed before approval:</b><br>' + '<br>'.join(map(esc, errors)) + '</p>'
    if locked:
        action = (f'<form method=post action="/reopen"><input type=hidden name=d value="{d}">PIN <input type=password name=pin autocomplete=new-password> '
                  '<button>Reopen this month</button></form>') if d != '2026-11-30' else ''
    else:
        action = ('<h3>Approve (Vinod)</h3>PIN <input type=password name=pin autocomplete=new-password> '
                  '<button formaction="/approve">Approve and lock</button>'
                  '<p>Approving also saves the readings typed above. The first approval sets the PIN.</p>')
    body = (f'<h2>Readings: {month(d)} ({p["status"]})</h2><p><a class=btn href="/bills?d={d}">View bills</a> '
            f'<a class=btn href="/sheet?d={d}">Print blank reading sheet</a></p>{msgs}'
            f'<form method=post action="/save"><input type=hidden name=d value="{d}">'
            f'<h3>Charges to recover: {prev_month(d)} (needed for billing)</h3><table>{fields(False)}</table>'
            f'<h3>CESC bill for {month(d)} (fill in when it arrives)</h3><table>{fields(True)}</table>'
            + (f'<p>PIN, only to change a figure already saved: <input type=password name=pin autocomplete=new-password> <button>Save CESC figures</button></p>' if locked else '')
            + ('<p>Greyed boxes come from the CESC bill details and are changed there.</p>' if fixed else '')
            + f'<h3>Sub-meter readings on {day(d)}</h3>'
            '<table><tr><th>Floor</th><th>Tenant</th><th class=n>Previous</th><th>Present</th>'
            '<th>Extra units*</th><th class=n>Units</th><th class=n>Last month</th></tr>'
            f'{rows}</table><p>*Only if a meter was replaced: units used on the old meter.</p>'
            + (f'</form>{action}' if locked else f'<button>Save</button>{action}</form>{final_block(d, p)}'))
    return page('Readings', body)

def final_block(d, p):
    done, options = '', ''
    for t in p['tenants']:
        i = str(t['id'])
        f = p['rows'][i].get('final')
        if f:
            b = f['bill']
            links = (f'{esc(t["name"])}: bill no. {b["number"]:03d}, dated {day(f["date"])}. '
                     f'<a href="/print?d={d}&kind=reimb&t={i}">Reimbursement</a> | <a href="/print?d={d}&kind=service&t={i}">GST working</a>')
            if f.get('hand'):
                done += f'<p>{links} <small>Already entered in Tally. Nothing more to do.</small></p>'
            else:
                done += (f'<form method=post action="/unfinal"><input type=hidden name=d value="{d}"><input type=hidden name=t value="{i}">'
                         f'<p>{links} &nbsp; PIN <input type=password name=pin autocomplete=new-password> <button>Cancel this final account</button></p></form>')
        elif t['mode'] == 'bill':
            options += f'<option value="{i}">{esc(t["name"])}</option>'
    today = min(datetime.date.today().isoformat(), d)
    if today[:7] != d[:7]:
        today = d
    return (f'<h3>Final account (tenant leaving)</h3>{done}<p>Save the CESC figures and the tenant\'s closing reading first. '
            f'Leave an estimate blank to use the same rate per unit as the {prev_month(d)} CESC bill.</p>'
            f'<form method=post action="/final"><input type=hidden name=d value="{d}"><table>'
            f'<tr><td>Tenant</td><td><select name=t><option value="">Choose</option>{options}</select></td></tr>'
            f'<tr><td>Bill date</td><td><input type=date name=date value="{today}"></td></tr>'
            f'<tr><td>Estimated FPPAS for {month(d)} (Rs., before duty)</td><td><input class=r name=fppas></td></tr>'
            '<tr><td>Estimated excess drawal (Rs.)</td><td><input class=r name=excess></td></tr>'
            '<tr><td>Estimated shortfall (Rs.)</td><td><input class=r name=shortfall></td></tr>'
            '<tr><td>PIN</td><td><input type=password name=pin autocomplete=new-password></td></tr></table><button>Save final account</button></form>')

def bills(q):
    d = q['d']
    p = store.period(d)
    names = {str(t['id']): t for t in p['tenants']}
    plain = statement_only_ids()
    rows = ''
    sums = [0, 0, 0, 0, 0]
    for tid, b in p['bills'].items():
        t = names[tid]
        vals = [b['reimb'], b['taxable'], b['cgst'], b['sgst'], b['service']]
        sums = [a + v for a, v in zip(sums, vals)]
        links = []
        if b['reimb'] > 0:
            links.append(f'<a href="/print?d={d}&kind=reimb&t={tid}">Reimbursement</a>')
        if tid in plain:
            links.append(f'<a href="/print?d={d}&kind=statement&t={tid}">Statement</a>')
        if b['service'] > 0 and tid not in plain:
            links.append(f'<a href="/print?d={d}&kind=service&t={tid}">GST working</a>')
        send = 'Statement' if tid in plain else ('Email' if t['email'] else 'Hard copy')
        number = f'{b["number"]:03d}' if b.get('number') else '-'
        rows += (f'<tr><td><input type=checkbox class=tick value="{tid}" aria-label="Print {esc(t["name"])}"></td>'
                 f'<td>{number}</td><td>{esc(t["name"])}</td><td class=n>{val(b["units"])}</td>'
                 + ''.join(f'<td class=n>{money(v)}</td>' for v in vals)
                 + f'<td>{send}</td><td>{" | ".join(links)}</td></tr>')
    draft = '' if p['status'] == 'approved' else '<p class=warn>Draft: these figures are not approved yet.</p>'
    body = (f'<h2>Bills: {month(d)}</h2>{draft}<p><a class=btn href="/print?d={d}&kind=statement">Print statements</a>'
            + (f' <a class=btn href="/tally?d={d}">Send to Tally</a>' if p['status'] == 'approved' else '') + '</p>'
            f'<p><button type=button onclick="printTicked(\'{d}\',\'reimb\')">Print ticked reimbursement bills</button> '
            f'<button type=button onclick="printTicked(\'{d}\',\'service\')">Print ticked GST working</button></p>'
            '<table><tr><th><input type=checkbox id=tickall aria-label="Tick all"></th><th>No.</th><th>Tenant</th><th class=n>Units</th><th class=n>Reimbursement</th>'
            '<th class=n>GST taxable</th><th class=n>CGST</th><th class=n>SGST</th><th class=n>GST bill total</th>'
            f'<th>Send by</th><th></th></tr>{rows}<tr><th></th><th></th><th>Total</th><th></th>'
            + ''.join(f'<th class=n>{money(v)}</th>' for v in sums) + '<th></th><th></th></tr></table>' + TICKS)
    return page('Bills', body)

def tally_source(q):
    """What the Tally screen is showing: an electricity month (d) or a rent/generator month (k)."""
    if q.get('k'):
        k = q['k']
        r = charges.run(k)
        return ('k', k, f'{charges.TITLES[k.split(":")[0]]}, {kmonth(k)}', r['status'] == 'approved', f'sent:{k}',
                lambda c: charges.check(k, c), lambda: charges.vouchers(k, ''))
    d = q['d']
    p = store.period(d)
    return ('d', d, month(d), p['status'] == 'approved', f'sent:{d}', lambda c: tally.check(p, c), lambda: tally.vouchers(p, ''))

def tally_page(q):
    name, d, label, approved, _, check, preview = tally_source(q)
    company = q.get('c', '')
    title = f'<h2>Send to Tally: {label}</h2>'
    if not approved:
        raise store.Problem('Approve the month before sending it to Tally.')
    try:
        open_now = tally.companies()
        if company not in open_now:
            company = open_now[0] if len(open_now) == 1 else ''
        items = check(company) if company else []
        problem = ''
    except store.Problem as e:
        open_now, company, problem = [], '', str(e)
        items = preview()
    pick = ''
    if open_now:
        pick = ('<form method=get action="/tally"><input type=hidden name=' + name + ' value="' + d + '"><p>Company open in Tally: <select name=c>'
                + ''.join(f'<option{" selected" if c == company else ""}>{esc(c)}</option>' for c in open_now)
                + '</select> <button>Check</button></p></form>')
    if problem:
        pick += f'<p class=err>{esc(problem)}</p><p>Below is what would be sent.</p>'
    elif company and tally.is_test(company):
        pick += ('<p class=warn><b>Test company.</b> Numbers start with TLS and TLR so they do not clash with your own entries. '
                 'Do not generate e-invoices from these.</p>')
    elif company:
        pick += f'<p class=warn><b>Live books:</b> these entries will be created in {esc(company)}.</p>'
    rows = ''
    for v in items:
        state = v.get('state', '-')
        chip = {'ready': '<span class="chip ok">Ready</span>', 'done': '<span class=chip>Already in Tally</span>', '-': '-',
                'sent': '<span class="chip warn">Sent by app, not found in Tally</span>'}.get(
            state, f'<span class="chip warn">{esc(state)}</span>')
        detail = ''.join(f'<br><small>{esc(l)}: {money(a)} ({esc(r)})</small>' for l, a, r in v.get('lines', []))
        rows += (f'<tr><td>{v["type"]}</td><td>{esc(v["number"])}</td><td>{v["date"]:%d.%m.%Y}</td><td>{esc(v["party"])}{detail}</td>'
                 f'<td class=n>{money(v["amount"])}</td><td>{chip}</td></tr>')
    ready = sum(v.get('state') == 'ready' for v in items)
    action = ''
    if ready:
        action = (f'<form method=post action="/tally-send"><input type=hidden name={name} value="{d}"><input type=hidden name=c value="{esc(company)}">'
                  f'<p>PIN <input type=password name=pin autocomplete=new-password> <button>Send {ready} entr{"y" if ready == 1 else "ies"} to Tally</button></p></form>')
    return page('Tally', title + pick + '<table><tr><th>Voucher</th><th>Number</th><th>Date</th><th>Account</th><th class=n>Amount</th><th>Status</th></tr>'
                + rows + '</table>' + action)

def tally_send(f):
    name, d, _, _, sent_key, check, _ = tally_source(f)
    company = f.get('c', '')
    store.check_pin(f.get('pin', ''))
    results = tally.send_ready(check(company), company, sent_key)
    failed = [(v, e) for v, e in results if e]
    store.put(tally_result=dict(date=d, ok=len(results) - len(failed), failed=[f'{v["number"]} {v["party"]}: {e}' for v, e in failed]))
    return f'/tally-result?{name}={d}&c=' + urllib.parse.quote(company)

def tally_result(q):
    r = store.get('tally_result', {})
    bad = ''.join(f'<li>{esc(x)}</li>' for x in r.get('failed', []))
    return page('Tally', f'<h2>Sent to Tally</h2><p>{r.get("ok", 0)} entries created.</p>'
                + (f'<div class=err><b>Not accepted:</b><ul>{bad}</ul></div>' if bad else '')
                + f'<p><a class=btn href="/tally?{"k" if q.get("k") else "d"}={esc(q.get("k") or q.get("d"))}&c={esc(urllib.parse.quote(q.get("c", "")))}">Check again</a></p>')

def head(s, title, due=None, extra='', word='bill'):
    pan = s['gstin'][2:12]
    due_box = ('' if due is None else f'<div class=due>Please pay within {due:g} days to avoid delayed payment surcharge '
               f'@ 3/4% per week or part thereof from the date of receipt of {word}</div>')
    return (f'<div class=hd><b>{esc(s["company"])}</b><br>{esc(s["address"])}<br>CIN: {esc(s["cin"])}<br>'
            f'PAN-{esc(pan)}</div>{extra}<h3>{title}</h3>{due_box}')

def line(label, amount, units='', rate=''):
    return f'<tr><td>{label}</td><td class=n>{units}</td><td class=n>{rate}</td><td class=n>{amount}</td></tr>'

def units_block(p, t, b):
    r = p['rows'][str(t['id'])]
    extra = f' (+ {val(r["extra"])} units on replaced meter)' if r.get('extra') else ''
    return (f'<table><tr><td>Date of Reading : {day(p["reading_date"])}</td><td class=n>Period : {month(p["reading_date"])}</td></tr></table>'
            '<table class=box><tr><th>Meter No.</th><th>Present Reading</th><th>Previous Reading</th><th>Chargeable Units</th></tr>'
            f'<tr><td>{esc(t["meter_no"])}</td><td>{val(r["present"])}</td><td>{val(r["prev"])}{extra}</td><td>{val(b["units"])}</td></tr></table>')

def reimb_lines(p, b):
    s = p['settings']
    pm = prev_month(p['reading_date'])
    out = line('Basic Rate charged by CESC Ltd.', money(b['basic']), val(b['units']), money(b['rate']))
    out += line(f'FPPAS for {pm}', money(b['fppas']))
    if b['shortfall']:
        out += line(f'Add: Shortfall in consumption for {pm}', money(b['shortfall']))
    if b['excess']:
        out += line(f'Add: Demand charge for excess drawal for {pm}', money(b['excess']))
    cm = month(p['reading_date'])
    est = 0
    for k, label in (('est_fppas', 'FPPAS'), ('est_shortfall', 'Shortfall in consumption'),
                     ('est_excess', 'Demand charge for excess drawal')):
        if b.get(k):
            out += line(f'Add: {label} for {cm} (on estimate)', money(b[k]))
            est += b[k]
    out += line('Sub-total', money(b['basic'] + b['fppas'] + b['excess'] + b['shortfall'] + est))
    out += line(f'Add: Govt. Duty @ {s["duty"]:g}%', money(b['duty']))
    return out

HDR = '<tr><th>Particulars</th><th class=n>Units</th><th class=n>Rate/Unit</th><th class=n>Amount</th></tr>'

def foot(p, t, number, prefix, gstin=True):
    s = p['settings']
    ref = t['ref_label']
    return (f'<table class=box><tr><td>{"Ref No." if ref else "Bill No."} : {store.bill_no(p, prefix, number)}<br>'
            f'{"Date" if ref else "Bill Date"} : {day(p["reading_date"])}'
            + (f' &nbsp; GSTIN: {esc(s["gstin"])}' if gstin else '')
            + f'</td><td class=sign>For {esc(s["company"].title())}<br><br><br><br>Director</td></tr></table>'
            + (f'<p>{esc(t["footnote"])}</p>' if t['footnote'] else ''))

def addr(t):
    return '<p><b>' + esc(t['name']) + '</b><br>' + '<br>'.join(map(esc, t['address'])) + '</p>'

def reimb_page(p, t, b, word='bill'):
    return ('<div class=page>' + head(p['settings'], 'ELECTRICITY REIMBURSEMENT STATEMENT', t['due_reimb'], word=word) + addr(t)
            + '<div style="clear:both"></div>' + units_block(p, t, b) + '<table class=box>' + HDR + reimb_lines(p, b)
            + f'<tr class=tot><td colspan=3>Total amount payable (rounded off)</td><td class=n>{money(b["reimb"])}</td></tr>'
            f'<tr><td colspan=4>{calc.rupees_in_words(b["reimb"])}</td></tr></table>' + foot(p, t, b['number'], 'ELR') + '</div>')

def service_lines(p, t, b):
    s = p['settings']
    basis = (f'{t["kva"]:g} kVA x {s["demand_rate"]:g}' if t['demand_mode'] == 'kva' else 'share of CESC demand charge')
    return (line(f'Demand Charge ({basis})', money(b['demand']))
            + line(f'Add: Govt. Duty @ {s["duty"]:g}%', money(b['demand_duty']))
            + line(f'Maintenance etc. @ {s["maint"]:g}% on Rs.{val(b["demand_total"])}', money(b['maint_demand']))
            + line(f'Maintenance etc. @ {s["maint"]:g}% on Rs.{val(b["reimb"])}', money(b['maint_reimb']))
            + line('<b>Taxable value</b>', money(b['taxable']))
            + line(f'CGST @ {s["cgst"]:g}%', money(b['cgst'])) + line(f'SGST @ {s["sgst"]:g}%', money(b['sgst']))
            + line('Rounding off', money(b['round_off'])))

def service_page(p, t, b):
    return (f'<div class=page><h3>GST bill working: {month(p["reading_date"])} (not a tax invoice)</h3>' + addr(t)
            + f'<p>Number: {store.bill_no(p, "ELS", b["number"])}. The tax invoice and e-invoice are issued from Tally.</p>'
            '<table class=box>' + service_lines(p, t, b)
            + f'<tr class=tot><td colspan=3>Total</td><td class=n>{money(b["service"])}</td></tr></table></div>')

def statement_only_ids():
    """Tenants who get one statement and nothing worded as a bill or an invoice. Read from the present tenant
    records, so that months approved earlier are covered too."""
    return {str(t['id']) for t in store.tenants() if t['mode'] == 'statement' or t.get('statement_only')}

def statement_page(p, t, b):
    s = p['settings']
    d = p['reading_date']
    gst = f'GSTIN-{esc(t["gstin"])}' if t['print_gstin'] and t['gstin'] else ''
    a = b['reimb']
    bsum = b['demand_total']
    return ('<div class=page><div style="text-align:right">Without Prejudice</div>'
            f'<div class=hd><b>{esc(s["company"])}</b><br>{esc(s["address"])}</div><h3>STATEMENT OF ELECTRICITY CHARGES</h3>'
            + addr(t) + f'<p>GSTIN-{esc(s["gstin"])} &nbsp; HSN Code-9969 &nbsp; {gst}</p>' + units_block(p, t, b)
            + '<table class=box>' + HDR + reimb_lines(p, b)
            + line('<b>(A)</b>', f'<b>{money(a)}</b>')
            + line(f'Demand Charge for {month(d)}: {t["kva"]:g} kVA x {s["demand_rate"]:g}', money(b['demand']))
            + line(f'Add: Govt. Duty @ {s["duty"]:g}%', money(b['demand_duty']))
            + line('<b>(B)</b>', f'<b>{money(bsum)}</b>')
            + line(f'Add: Transmission loss and cost of electricity conversion charges, maintenance, administration, etc. @ {s["maint"]:g}% on (A) + (B)', money(b['maint']))
            + line('', money(b['taxable']))
            + line(f'Add: CGST @ {s["cgst"]:g}%', money(b['cgst'])) + line(f'Add: SGST @ {s["sgst"]:g}%', money(b['sgst']))
            + line('<b>(C)</b>', f'<b>{money(b["service"])}</b>')
            + f'<tr class=tot><td colspan=3>Total amount payable (rounded off) (A) + (C)</td><td class=n>{money(a + b["service"])}</td></tr>'
            f'<tr><td colspan=4>{calc.rupees_in_words(a + b["service"])}</td></tr></table>'
            f'<table class=box><tr><td>'
            + (f'Ref No. : {store.bill_no(p, "ELR", b["number"])} for (A)<br>' if a else '')
            + f'Ref No. : {store.bill_no(p, "ELS", b["number"])} for (C)<br>Date : {day(d)}</td>'
            f'<td class=sign>For {esc(s["company"].title())}<br><br><br><br>Director</td></tr></table>'
            + (f'<p>{esc(t["footnote"])}</p>' if t['footnote'] else '') + '</div>')

def printing(q):
    p = store.period(q['d'])
    kind, only = q['kind'], set(filter(None, q.get('t', '').split(',')))
    out = ''
    plain = statement_only_ids()
    for t in p['tenants']:
        b = p['bills'].get(str(t['id']))
        if not b or (only and str(t['id']) not in only):
            continue
        final = p['rows'][str(t['id'])].get('final')
        shown = dict(p, reading_date=final['date']) if final else p
        if kind == 'reimb' and b['reimb'] > 0:
            if str(t['id']) in plain:
                out += f'<p class="warn noprint">{esc(t["name"])}: file copy only. Send them the combined statement.</p>'
            # the litigation parties' copy says "statement" and "Ref No." throughout
            if str(t['id']) in plain:
                copy = reimb_page(shown, dict(t, ref_label=True), b, 'statement')
                out += copy.replace('<div class=page>', '<div class=page><div style="text-align:right">Without Prejudice</div>', 1)
            else:
                out += reimb_page(shown, t, b)
        elif kind == 'service' and str(t['id']) not in plain:
            out += service_page(shown, t, b)
        elif kind == 'statement' and str(t['id']) in plain:
            out += statement_page(shown, t, b)
    issued = only and all(p['rows'].get(i, {}).get('final') for i in only)
    draft = '' if p['status'] == 'approved' or issued else '<p class=err>DRAFT, NOT APPROVED. Do not send these out.</p>'
    return page('Print', '<p class=noprint><button onclick="window.print()">Print / Save as PDF</button></p>'
                + draft + (out or '<p>Nothing to print.</p>'))

def sheet(q):
    p = store.period(q['d'])
    rows = ''.join(f'<tr data-sheet=1><td class=noprint><input type=checkbox class=tick{"" if t.get("vacant") else " checked"}></td>'
                   f'<td>{esc(t["floor"])}</td><td>{esc(t["name"])}{" (vacant)" if t.get("vacant") else ""}</td><td>{esc(t["meter_no"])}</td>'
                   f'<td style="width:45mm;height:8mm"></td><td class=n>{val(p["rows"][str(t["id"])]["prev"])}</td></tr>'
                   for t in p['tenants'] if t['active'])
    return page('Reading sheet', '<p class=noprint><button onclick="window.print()">Print</button> Only ticked rows are printed.</p>'
                f'<h3>3A, Shakespeare Sarani: Electric Reading, {day(q["d"])}</h3><table style="width:100%"><tr>'
                '<th class=noprint><input type=checkbox id=tickall aria-label="Tick all"></th><th>Floor</th><th>Tenant</th>'
                f'<th>Meter No.</th><th>Present Reading</th><th class=n>Previous Reading</th></tr>{rows}</table>' + TICKS)

# ---------- unit reconciliation ----------
# not added to the total: Main Panel and Generator are check readings, IndusInd ATM is inside Madhushree's meter
CHECK_METERS = ('Main Panel', 'Generator', 'IndusInd ATM')
NOT_BILLED = ('Madhushree Enterprises', 'Jewellery Shop', 'Common Services', 'Residence & Lift')
VACANT = 'Vacant: '  # premises a tenant has left: units are the company's cost
# CESC bill on each monthly sheet: month end -> (units, amount, max demand, power factor)
CESC_HISTORY = {
    '2010-04-30': (64265, 407508.97, None, None),
    '2010-05-31': (60013, 378870.7, None, None),
    '2010-06-30': (65410, 412610.53, None, None),
    '2010-07-31': (60577, 376805.38, None, None),
    '2010-08-31': (60723, 404356.62, None, None),
    '2010-09-30': (56877, 454910.2, None, None),
    '2010-10-31': (52806, 367732.93, None, None),
    '2010-11-30': (51250, 343560.06, None, None),
    '2010-12-31': (40179, 264663.26, None, None),
    '2011-01-31': (34244, 216629.39, None, None),
    '2011-02-28': (40280, 280645.8, None, None),
    '2011-03-31': (56868, 384451.96, None, None),
    '2011-04-30': (58874, 431367.8, None, None),
    '2011-05-31': (68719, 495534.95, None, None),
    '2011-06-30': (9660, 120076, 217.6, 94.64),
    '2011-07-31': (0, 0, None, None),
    '2011-08-31': (34734, 269303, 274.8, 97.85),
    '2011-09-30': (74400, 493922, 264.8, 97.52),
    '2011-10-31': (66366, 452386, 274.8, 96.98),
    '2011-11-30': (61124, 413101, 234.8, 96.67),
    '2011-12-31': (51245, 356631, 177.6, 96.66),
    '2012-01-31': (42039, 302722, 162.4, 97.7),
    '2012-02-29': (48720, 403946.15, 206.4, 98.88),
    '2012-03-31': (69027, 551352.15, 271.2, 99.07),
    '2012-04-30': (71523, 589281, 303.6, 99.24),
    '2012-05-31': (84458, 698802, 316, 99.22),
    '2012-06-30': (79428, 662607, 315.6, 99.37),
    '2012-07-31': (70997, 584654.23, 275.2, 99.32),
    '2012-08-31': (67310, 554348, 258.4, 99.33),
    '2012-09-30': (65606, 545730, 268.8, 99.46),
    '2012-10-31': (59315, 502924, 268.8, 99.25),
    '2012-11-30': (52049, 444593, 217.6, 98.91),
    '2012-12-31': (40998, 393230, 156.4, 98.04),
    '2013-01-31': (38482, 374149.07, 146.4, 98.13),
    '2013-02-28': (39718, 384625.63, 186.8, 99.08),
    '2013-03-31': (61423, 547178, 276.4, 99.44),
    '2013-04-30': (72011, 634379, 306.8, 99.56),
    '2013-05-31': (75925, 657595, 300.4, 99.43),
    '2013-06-30': (68297, 594835, 276.8, 99.46),
    '2013-07-31': (71585, 618471, 286.8, 99.42),
    '2013-08-31': (65401, 561082, 280.8, 99.3),
    '2013-09-30': (68015, 579746, 282.4, 99.37),
    '2013-10-31': (56635, 489540, 238, 99.12),
    '2013-11-30': (47034, 422097, 196.8, 98.91),
    '2013-12-31': (36300, 349924, 149.2, 97.8),
    '2014-01-31': (32648, 332058, 121.6, 97.32),
    '2014-02-28': (34423, 344262, 150.4, 98.08),
    '2014-03-31': (53662, 487595, 241.2, 98.89),
    '2014-04-30': (63021, 564750, 260, 99.31),
    '2014-05-31': (55594, 511797, 231.6, 99.11),
    '2014-06-30': (53883, 499133, 228.8, 99.16),
    '2014-07-31': (56820, 522809, 222, 99.35),
    '2014-08-31': (56337, 528251, 223.6, 99.32),
    '2014-09-30': (58604, 551150, 226, 99.59),
    '2014-10-31': (48647, 478137, 214.8, 99.22),
    '2014-11-30': (42094, 428017, 189.2, 98.79),
    '2014-12-31': (36829, 387940, 146.4, 98.56),
    '2015-01-31': (34355, 369686, 138, 98.33),
    '2015-02-28': (39849, 410577, 192, 98.76),
    '2015-03-31': (54594, 543254, 229.6, 99.01),
    '2015-04-30': (57319, 563957, 247.2, 99.04),
    '2015-05-31': (69344, 664046, 269.2, 99.45),
    '2015-06-30': (67442, 648835, 266.4, 99.96),
    '2015-07-31': (61818, 596941, 242, 99.99),
    '2015-08-31': (62165, 599605, 244, 99.97),
    '2015-09-30': (61752, 596433, 241.2, 99.98),
    '2015-10-31': (42432, 448055, 225.2, 99.97),
    '2015-11-30': (34964, 370396, 149.6, 99.97),
    '2015-12-31': (30522, 338368, 135.2, 99.87),
    '2016-01-31': (25698, 303184, 96, 99.97),
    '2016-02-29': (33264, 348067, 142, 99.97),
    '2016-03-31': (41787, 414910, 171.2, 99.96),
    '2016-04-30': (49640, 475425, 195.2, 99.96),
    '2016-05-31': (51869, 492610, 196.4, 99.98),
    '2016-06-30': (45608, 444382, 186.8, 99.98),
    '2016-07-31': (39810, 400013, 144, 100),
    '2016-08-31': (40357, 387154, 154.8, 100),
    '2016-09-30': (38969, 376135, 148, 100),
    '2016-10-31': (35057, 345044, 148.8, 99.99),
    '2016-11-30': (30546, 333625, 135.2, 100),
    '2016-12-31': (26331, 301177, 102.4, 100),
    '2017-01-31': (25751, 297085, 108.8, 100),
    '2017-02-28': (33710, 361289, 151.2, 100),
    '2017-03-31': (46393, 469325, 189.2, 100),
    '2017-04-30': (52847, 531617, 212.8, 100),
    '2017-05-31': (62356, 609779, 214.8, 100),
    '2017-06-30': (58483, 581832, 219.2, 100),
    '2017-07-31': (52886, 508713, 194, 100),
    '2017-08-31': (55003, 525801, 194.4, 100),
    '2017-09-30': (52653, 511812, 205.2, 99.99),
    '2017-10-31': (49876, 488567, 202.8, 100),
    '2017-11-30': (41209, 407883, 157.6, 100),
    '2017-12-31': (33080, 343217, 123.6, 100),
    '2018-01-31': (25751, 320513, 108.8, 100),
    '2018-02-28': (39590, 395005, 169.2, 100),
    '2018-03-31': (56000, 538262, 200, 99.99),
    '2018-04-30': (59240, 576949, 222, 99.94),
    '2018-05-31': (64031, 620332, 228.8, 99.43),
    '2018-06-30': (59808, 602731, 228, 97.65),
    '2018-07-31': (58697, 574589, 206.4, 97.26),
    '2018-08-31': (66773, 651206, 233.6, 98.21),
    '2018-09-30': (64599, 664619, 242.4, 98.14),
    '2018-10-31': (59341, 616236, 202.8, 100),
    '2018-11-30': (51319, 531240, 157.6, 100),
    '2018-12-31': (39538, 397760, 123.6, 100),
    '2019-01-31': (38141, 386534, 114.8, 100),
    '2019-02-28': (39429, 401284, 169.2, 100),
    '2019-03-31': (52551, 532929, 200, 99.99),
    '2019-04-30': (65728, 664628, 235.6, 95.06),
    '2019-05-31': (77972, 789931, 260.8, 94.42),
    '2019-06-30': (73144, 738541, 260.4, 96.74),
    '2019-07-31': (76610, 760524, 258.4, 97.53),
    '2019-08-31': (66773, 656643, 233.6, 98.21),
    '2019-09-30': (64599, 646394, 242.4, 98.14),
    '2019-10-31': (57593, 579481, 220, 97.84),
    '2019-11-30': (50644, 513593, 205.2, 95.81),
    '2019-12-31': (38049, 390369, 148.4, 96.05),
    '2020-01-31': (35993, 373545, 129.6, 96.66),
    '2020-02-29': (39093, 400451, 148, 95.9),
    '2020-03-31': (41704, 431054, 182, 95.7),
    '2020-04-30': (22931, 269266, 94, 97.68),
    '2020-05-31': (26508, 294543, 140.8, 97.47),
    '2020-06-30': (43980, 439929, 171.6, 97.74),
    '2020-07-31': (43817, 442971, 185.2, 97.52),
    '2020-08-31': (38453, 408247, 195.2, 96.21),
    '2020-09-30': (43879, 447002, 176.8, 94.62),
    '2020-10-31': (43226, 440686, 171.2, 93.76),
    '2020-11-30': (29874, 324896, 156.4, 95.58),
    '2020-12-31': (25995, 292916, 96, 96.58),
    '2021-01-31': (27932, 308042, 113.2, 96.97),
    '2021-02-28': (31108, 333763, 142.8, 96.17),
    '2021-03-31': (56425, 578947, 215.2, 94.2),
    '2021-04-30': (50450, 512450, 198, 94.21),
    '2021-05-31': (33290, 356495, 138.8, 94.88),
    '2021-06-30': (33284, 355103, 156.4, 95.05),
    '2021-07-31': (47215, 478842, 181.6, 94.17),
    '2021-08-31': (52142, 526325, 197.8, 94.08),
    '2021-09-30': (50769, 522916, 214, 94.83),
    '2021-10-31': (49312, 508600, 212.8, 95.47),
    '2021-11-30': (42342, 426798, 173.6, 96.03),
    '2021-12-31': (33300, 350305, 128, 97.27),
    '2022-01-31': (27736, 303178, 99.6, 98.61),
    '2022-02-28': (31477, 334996, 136.4, 97.1),
    '2022-03-31': (53776, 547878, 208.4, 95.17),
    '2022-04-30': (64959, 656015, 254, 94.17),
    '2022-05-31': (64250, 645755, 234, 93.79),
    '2022-06-30': (68528, 688850, 254.5, 93.39),
    '2022-07-31': (63300, 632835, 227.2, 93.7),
    '2022-08-31': (59763, 603477, 212, 93.81),
    '2022-09-30': (60169, 606846, 224, 93.92),
    '2022-10-31': (51057, 532710, 212.4, 94.25),
    '2022-11-30': (43245, 464916, 174.8, 95.21),
    '2022-12-31': (36372, 408249, 135.6, 96.61),
    '2023-01-31': (32075, 373417, 120, 97.91),
    '2023-02-28': (38567, 426638, 179.2, 95.28),
    '2023-03-31': (52631, 547501, 186, 94.77),
    '2023-04-30': (59595, 622462, 265.2, 93.95),
    '2023-05-31': (67241, 676799, 246.8, 93.86),
    '2023-06-30': (67507, 683607, 253.6, 93.78),
    '2023-07-31': (63892, 647385, 250.8, 94.14),
    '2023-08-31': (61453, 618564, 223.6, 94.21),
    '2023-09-30': (58321, 592698, 222.8, 94.46),
    '2023-10-31': (52487, 545574, 236.8, 94.92),
    '2023-11-30': (45571, 483949, 181.6, 95.7),
    '2023-12-31': (33893, 387511, 134, 97.34),
    '2024-01-31': (31582, 366957, 112.4, 98.55),
    '2024-02-29': (37997, 420388, 154.4, 96.82),
    '2024-03-31': (48598, 512012, 188.2, 95.32),
    '2024-04-30': (66276, 663442, 248, 95.03),
    '2024-05-31': (55322, 574094, 241.1, 94),
    '2024-06-30': (53448, 585851, 206.9, 94.47),
    '2024-07-31': (49783, 528622, 188, 94.71),
    '2024-08-31': (46113, 496492, 179.5, 94.63),
    '2024-09-30': (48159, 515102, 189.2, 94.73),
    '2024-10-31': (42905, 468490, 184.1, 94.8),
    '2024-11-30': (35674, 412022, 149.3, 95.83),
    '2024-12-31': (27490, 339869, 97.9, 96.87),
    '2025-01-31': (27873, 343100, 101.1, 96.99),
    '2025-02-28': (30283, 364293, 119.9, 95.57),
    '2025-03-31': (41102, 463095, 163.5, 95.36),
    '2025-04-30': (47801, 526511, 191.9, 94.97),
    '2025-05-31': (54121, 582764, 196.3, 95.45),
    '2025-06-30': (50764, 553611, 196.9, 95.35),
    '2025-07-31': (47354, 517168, 174.8, 95.64),
    '2025-08-31': (44952, 495814, 169.3, 95.71),
    '2025-09-30': (46884, 512991, 167.5, 95.54),
    '2025-10-31': (42928, 477820, 158.8, 95.58),
    '2025-11-30': (33475, 391042, 154.7, 96.41),
    '2025-12-31': (27925, 339754, 99.5, 98.08),
    '2026-01-31': (25330, 318219, 97.5, 98.37),
    '2026-02-28': (29472, 360899, 121.8, 97.02),
    '2026-03-31': (39440, 448259, 163.3, 96),
    '2026-04-30': (47364, 519761, 192.8, 95.07),
    '2026-05-31': (47577, 526829, 198.1, 94.98),
    '2026-06-30': (49511, 538161, 182.5, 95.28),
    '2026-07-31': (45386, 501731, 153.6, 94.53),
    '2026-08-31': (43003, 482388, 176.6, 93.17),
    '2026-09-30': (44989, 500225, 171.3, 93.65),
    '2026-10-31': (41879, 465505, 163.8, 93.54),
}
# sub-meter units from the workbook's monthly sheets, before November 2026
UNIT_HISTORY = {
    '2026-03-31': {'ICICI Bank Ltd.': 1517, 'Manash e-Commerce Pvt. Ltd.': 2065, 'IDP Education India Pvt. Ltd.': 4940, 'Sharekhan Ltd.': 5143, 'Kotak Mahindra Life Insurance Co. Ltd.': 3794, 'Family Health Plan Insurance TPA Ltd.': 8299, 'Dealskart Online Services Pvt. Ltd.': 2022, 'Gatim Fashions Pvt. Ltd.': 1721, 'Bright Nutricare Pvt. Ltd.': 209, 'Hindustan Wires Ltd.': 862, 'Nellimarla Jute Mills Co. Ltd.': 3525, 'Atiar Rahman': 55, 'Madhushree Enterprises': 738, 'Jewellery Shop': 440, 'Common Services': 213, 'Residence & Lift': 742},
    '2026-04-30': {'ICICI Bank Ltd.': 1648, 'Manash e-Commerce Pvt. Ltd.': 2240, 'IDP Education India Pvt. Ltd.': 6574, 'Sharekhan Ltd.': 6541, 'Kotak Mahindra Life Insurance Co. Ltd.': 4075, 'Family Health Plan Insurance TPA Ltd.': 12287, 'Dealskart Online Services Pvt. Ltd.': 2638, 'Gatim Fashions Pvt. Ltd.': 75, 'Bright Nutricare Pvt. Ltd.': 208, 'Hindustan Wires Ltd.': 1245, 'Nellimarla Jute Mills Co. Ltd.': 3737, 'Atiar Rahman': 58, 'Madhushree Enterprises': 644, 'Jewellery Shop': 286, 'Common Services': 123, 'Residence & Lift': 718},
    '2026-05-31': {'ICICI Bank Ltd.': 1834, 'Manash e-Commerce Pvt. Ltd.': 2291, 'IDP Education India Pvt. Ltd.': 6125, 'Sharekhan Ltd.': 6775, 'Kotak Mahindra Life Insurance Co. Ltd.': 4179, 'Family Health Plan Insurance TPA Ltd.': 14948, 'Dealskart Online Services Pvt. Ltd.': 2562, 'Gatim Fashions Pvt. Ltd.': 595, 'Bright Nutricare Pvt. Ltd.': 232, 'Hindustan Wires Ltd.': 1364, 'Nellimarla Jute Mills Co. Ltd.': 3703, 'Atiar Rahman': 56, 'Madhushree Enterprises': 620, 'Jewellery Shop': 243, 'Common Services': 126, 'Residence & Lift': 718},
    '2026-06-30': {'ICICI Bank Ltd.': 1927, 'Manash e-Commerce Pvt. Ltd.': 1994, 'IDP Education India Pvt. Ltd.': 6684, 'Sharekhan Ltd.': 7408, 'Kotak Mahindra Life Insurance Co. Ltd.': 4415, 'Family Health Plan Insurance TPA Ltd.': 13867, 'Dealskart Online Services Pvt. Ltd.': 2683, 'Gatim Fashions Pvt. Ltd.': 911, 'Bright Nutricare Pvt. Ltd.': 298, 'Hindustan Wires Ltd.': 1511, 'Nellimarla Jute Mills Co. Ltd.': 3755, 'Atiar Rahman': 67, 'Madhushree Enterprises': 635, 'Jewellery Shop': 321, 'Common Services': 126, 'Residence & Lift': 743},
    '2026-07-31': {'ICICI Bank Ltd.': 1833, 'IDP Education India Pvt. Ltd.': 5794, 'Sharekhan Ltd.': 7242, 'Kotak Mahindra Life Insurance Co. Ltd.': 3729, 'Family Health Plan Insurance TPA Ltd.': 12311, 'Dealskart Online Services Pvt. Ltd.': 2253, 'Gatim Fashions Pvt. Ltd.': 721, 'Bright Nutricare Pvt. Ltd.': 255, 'Hindustan Wires Ltd.': 1398, 'Nellimarla Jute Mills Co. Ltd.': 3621, 'Atiar Rahman': 60, 'Madhushree Enterprises': 561, 'Jewellery Shop': 311, 'Common Services': 128, 'Residence & Lift': 742},
    '2026-08-31': {'ICICI Bank Ltd.': 1780, 'IDP Education India Pvt. Ltd.': 5647, 'Sharekhan Ltd.': 7067, 'Kotak Mahindra Life Insurance Co. Ltd.': 3809, 'Family Health Plan Insurance TPA Ltd.': 12569, 'Dealskart Online Services Pvt. Ltd.': 415, 'Gatim Fashions Pvt. Ltd.': 651, 'Bright Nutricare Pvt. Ltd.': 261, 'Hindustan Wires Ltd.': 1263, 'Nellimarla Jute Mills Co. Ltd.': 3760, 'Atiar Rahman': 66, 'Madhushree Enterprises': 516, 'Jewellery Shop': 333, 'Common Services': 128, 'Residence & Lift': 742},
    '2026-09-30': {'ICICI Bank Ltd.': 1726, 'IDP Education India Pvt. Ltd.': 5646, 'Sharekhan Ltd.': 7301, 'Kotak Mahindra Life Insurance Co. Ltd.': 3838, 'Family Health Plan Insurance TPA Ltd.': 12292, 'Dealskart Online Services Pvt. Ltd.': 1977, 'Gatim Fashions Pvt. Ltd.': 605, 'Bright Nutricare Pvt. Ltd.': 249, 'Hindustan Wires Ltd.': 1302, 'Nellimarla Jute Mills Co. Ltd.': 3986, 'Atiar Rahman': 41, 'Madhushree Enterprises': 529, 'Jewellery Shop': 368, 'Common Services': 128, 'Residence & Lift': 719},
    '2026-10-31': {'ICICI Bank Ltd.': 1738, 'IDP Education India Pvt. Ltd.': 4913, 'Sharekhan Ltd.': 7302, 'Kotak Mahindra Life Insurance Co. Ltd.': 3443, 'Family Health Plan Insurance TPA Ltd.': 11261, 'Dealskart Online Services Pvt. Ltd.': 2485, 'Gatim Fashions Pvt. Ltd.': 705, 'Bright Nutricare Pvt. Ltd.': 293, 'Hindustan Wires Ltd.': 1138, 'Nellimarla Jute Mills Co. Ltd.': 3363, 'Atiar Rahman': 51, 'Madhushree Enterprises': 301, 'Jewellery Shop': 298, 'Common Services': 122, 'Residence & Lift': 742},
}

def month_units():
    """Sub-meter units of every month on record: month end -> (units by name, Main Panel)."""
    months = {d: (u, None) for d, u in UNIT_HISTORY.items()}
    for d in store.period_dates():
        p = store.period(d)
        units, panel = {}, None
        for t in p['tenants']:
            r = p['rows'][str(t['id'])]
            u = calc.units_of(r)
            if not t['active'] or u is None:
                continue
            if t['name'] == 'Main Panel' and r['prev']:  # without a previous reading the difference means nothing
                panel = u
            if t['name'] not in CHECK_METERS:
                if not t.get('vacant'):
                    units[t['name']] = u
                elif u:
                    units[VACANT + t['name']] = u
        months[d] = (units, panel)
    return months

def show_units(x):
    return '' if x is None else val(calc.rnd(x, 3))

def unit_detail(d, units, panel, cesc):
    """One month's reconciliation, for the side drawer."""
    if not units:
        return '<h4>Unit reconciliation</h4><p>No readings entered yet.</p>'
    total = sum(units.values())
    diff = f'{show_units(cesc - total)} ({100 * (cesc - total) / cesc:.1f}%)' if cesc else '-'
    spare = [(esc(n), show_units(units.get(n))) for n in NOT_BILLED + tuple(x for x in units if x.startswith(VACANT))]
    return ('<h4>Unit reconciliation</h4>' + pairs([('Billed tenants', show_units(sum(u for n, u in units.items() if n not in NOT_BILLED and not n.startswith(VACANT))))] + spare
            + [('<b>Sub-meter total</b>', show_units(total)), ('CESC units', show_units(cesc) or '-'), ('Shortfall', diff),
               ('Main Panel', show_units(panel) or '-')]))

def unit_block():
    """Sub-meter units against CESC units, one row per month."""
    months = [(d, u, panel) for d, (u, panel) in month_units().items()]
    data = past()
    periods = store.period_dates()
    show = lambda x: '' if x is None else val(calc.rnd(x, 3))
    rows, sub_sum, cesc_sum = [], 0, 0
    for d, units, panel in reversed(months):
        billed = {n: u for n, u in units.items() if n not in NOT_BILLED and not n.startswith(VACANT)}
        vacant = [(esc(n), u) for n, u in units.items() if n.startswith(VACANT)]
        total = sum(units.values()) if units else None
        cesc = store.period(d)['cesc'].get('units') if d in periods else data.get(d, (None,))[0]
        diff, pct = None, ''
        if cesc and total is not None:
            diff = cesc - total
            pct = f'{100 * diff / cesc:.1f}%'
            sub_sum += total
            cesc_sum += cesc
        values = ([sum(billed.values()) if units else None] + [units.get(n) for n in NOT_BILLED] + [total, panel, cesc, diff])
        cells = f'<td>{month(d)}</td>' + ''.join(f'<td class=n>{show(v)}</td>' for v in values) + f'<td class=n>{pct}</td>'
        detail = ('<h3>Billed tenants</h3>' + pairs([(esc(n), show(u)) for n, u in billed.items()] + [('<b>Total</b>', show(sum(billed.values())))])
                  + '<h3>Not billed</h3>' + pairs([(esc(n), show(units.get(n))) for n in NOT_BILLED] + [(n, show(u)) for n, u in vacant])
                  + '<h3>Reconciliation</h3>' + pairs([('Sub-meter total', show(total)), ('CESC units', show(cesc) or '-'),
                                                      ('Shortfall', f'{show(diff)} {pct}' if pct else '-'), ('Main Panel', show(panel) or '-')])
                  ) if units else '<p>No readings entered yet.</p>'
        rows.append(row_and_drawer('u' + d, cells, month(d), detail))
    summary = ''
    if cesc_sum:
        summary = (f'<p><b>All months with both figures:</b> CESC {show(cesc_sum)} units, sub-meters {show(sub_sum)} units, '
                   f'shortfall {show(cesc_sum - sub_sum)} ({100 * (cesc_sum - sub_sum) / cesc_sum:.1f}%).</p>')
    head = ['Month', '#Billed tenants'] + ['#' + esc(n) for n in NOT_BILLED] + ['#Sub-meter total', '#Main Panel', '#CESC units', '#Shortfall', '#%']
    return ('<h2 id=units>Unit reconciliation</h2><p>Shortfall = CESC units less sub-meter total. The IndusInd ATM sub-meter is already inside '
            "Madhushree Enterprises' units, so it is not added again.</p>" + scroll_table(head, rows) + summary)

def cesc_block():
    """The CESC bill of every month on record."""
    data = dict(cesc_series())
    periods = store.period_dates()
    fmt = (',.0f', ',.0f', ',.1f', '.2f')
    text = lambda v: ['-' if x is None else format(x, f) for x, f in zip(v, fmt)]
    rows = []
    for d in sorted(data, reverse=True):
        values = text(data[d])
        year = str(int(d[:4]) - 1) + d[4:7]
        before = next((text(v) for x, v in data.items() if x.startswith(year)), None)
        items = [(l, f'<b>{v}</b>') for (_, l), v in zip(CESC_KEYS, values)]
        if d >= '2022-04':
            items.append(('Contracted load (kW)', f'{load_for(d):g}'))
        detail = pairs(items)
        if before:
            detail += f'<h3>Same month last year</h3>' + pairs([(l, v) for (_, l), v in zip(CESC_KEYS, before)])
        link = f'/readings?d={d}' if d in periods else f'/cesc-edit?d={d}'
        detail += f'<div class=acts>{cesc_button(d)}<a class=btn href="{link}">{"Open readings" if d in periods else "Edit figures"}</a></div>'
        cells = f'<td>{month(d)}</td>' + ''.join(f'<td class=n>{v}</td>' for v in values)
        rows.append(row_and_drawer('c' + d, cells, month(d), detail))
    head = ['Month'] + ['#' + l for _, l in CESC_KEYS]
    return '<h2 id=cesc>CESC bills</h2>' + scroll_table(head, rows)

def units_page(q):
    return page('Electricity reports', unit_block() + cesc_block() + savings_block() + charts('all' in q))

# ---------- credit notes ----------
def elec_months():
    """(month end, name, amount excl. GST) of electricity billed before the app."""
    return [(d, name, amount) for d, rows in history().items() for name, units, amount in rows if amount and d < store.period_dates()[0]]

def known_bills():
    """Every bill the app holds that a credit note could name, with its original amounts."""
    out = [dict(no=b['no'], date=b['date'], who=b['who'], taxable=b['taxable']) for b in past_bills_raw()]
    for k in charges.keys():
        r = charges.run(k)
        if r['status'] != 'approved':
            continue
        who = charges.names()
        out += [dict(no=charges.number(b), date=b['date'], who=who[b['tid']]['name'], taxable=b['taxable']) for b in r['bills']]
    for d in store.period_dates():
        p = store.period(d)
        if p['status'] != 'approved':
            continue
        names = {str(t['id']): t['name'] for t in p['tenants']}
        for i, b in p['bills'].items():
            if not b['number']:
                continue
            for prefix, part in (('ELS', 'service'), ('ELR', 'reimb')):
                if b[part] > 0:
                    before_gst = round(b['service'] - b['cgst'] - b['sgst'], 2) if prefix == 'ELS' else b['reimb']
                    out.append(dict(no=store.bill_no(p, prefix, b['number']), date=d, who=names[i], taxable=before_gst))
    return out

def bill_value(b):
    return f"b|{b['no']}|{b['date']}"

def bill_text(b):
    return f"{b['no']} of {day(b['date'])}, {b['who']}, Rs.{b['taxable']:,.2f}"

def suggest(note, bills, months):
    """(suggested target or '', why, [(value, text)] to choose from) for one reference of a credit note."""
    ref = note['ref']
    plain = ref[1:] if re.match(r'T[A-Z]{3}/', ref) else ref
    exact = [b for b in bills if plain and b['no'].upper() == plain.upper()]
    exact.sort(key=lambda b: (not credits.same_party(b['who'], note['party']), abs(b['taxable'] - note['taxable'])))
    # an electricity credit note is only offered electricity bills, and any other only the rest
    electric = plain.startswith(('ELS/', 'ELR/')) or (not plain and 'electric' in note['narration'].lower())
    mine = [b for b in bills if credits.same_party(b['who'], note['party']) and b['date'][:7] <= note['date'][:7]
            and b['no'].startswith(('ELS/', 'ELR/')) == electric and b not in exact]
    mine.sort(key=lambda b: (abs(b['taxable'] - note['taxable']) > 1, -datetime.date.fromisoformat(b['date']).toordinal()))
    hist = [(f'h|{d}|{name}', f'Electricity of {month(d)}, {name}: app shows Rs.{a:,.2f} before GST', d)
            for d, name, a in sorted(months, reverse=True)
            if electric and d[:7] <= note['date'][:7] and credits.same_party(name, note['party'])]
    options = [(bill_value(b), bill_text(b)) for b in (exact + mine)[:60]]
    options += [(v, t) for v, t, _ in hist[:36]]
    if exact:
        return options[0][0], 'the bill number matches', options
    if electric:
        when = credits.service_month(note['narration'])
        found = [v for v, t, d in hist if d[:7] == when]
        return (found[0], 'tenant and month match', options) if len(found) == 1 else ('', '', options)
    same = [b for b in mine if abs(b['taxable'] - note['taxable']) <= 1]
    if len(same) == 1:
        return bill_value(same[0]), 'tenant and amount match', options
    return '', '', options

def shares(v):
    """A credit note split by the bills it names: one dict for each."""
    refs = v['refs']
    if not refs:
        named = dict.fromkeys(re.findall(r'\b(?:RNT|SCG|CAM|GSC|GEN|ELS|ELR)/\d+A?/\d{4}-\d{2}\b', v['narration']))
        refs = [(n, 1) for n in named] or [('', 1)]
    whole = sum(a for _, a in refs) or 1
    return [dict(v, ref=r, taxable=round(v['taxable'] * a / whole, 2), total=round(v['total'] * a / whole, 2)) for r, a in refs]

def company_and_year(q):
    today = charges.today()
    now = today.year - (today.month < 4)
    fy = int(q['fy']) if q.get('fy', '').isdigit() else now
    open_now = tally.companies()
    company = q.get('c', '')
    if company not in open_now:
        company = open_now[0] if len(open_now) == 1 else ''
    return company, fy, open_now, now

def pin_box(button):
    return f'PIN <input type=password name=pin autocomplete=new-password> <button>{button}</button>'

def credits_page(q):
    out = '<h2>Credit notes</h2>'
    try:
        company, fy, open_now, now = company_and_year(q)
    except store.Problem as e:
        return page('Credit notes', out + f'<p class=err>{esc(e)}</p>' + confirmed_list())
    years = ''.join(f'<option value={y}{" selected" if y == fy else ""}>{y}-{(y + 1) % 100:02d}</option>' for y in range(now, 2022, -1))
    out += ('<form method=get action="/credits" onsubmit="this.querySelector(\'.wait\').hidden=false"><input type=hidden name=go value=1><p>Company open in Tally: <select name=c>'
            + ''.join(f'<option{" selected" if c == company else ""}>{esc(c)}</option>' for c in open_now)
            + f'</select> Year <select name=fy>{years}</select> <button>Check credit notes</button> <span class=wait hidden>Reading Tally, please wait&hellip;</span></p></form>'
            '<p><small>Tally is only read. Nothing in it is changed.</small></p>')
    if not q.get('go') or not company:
        return page('Credit notes', out + confirmed_list())
    try:
        notes, sales, how = credits.read(company, fy, again=q.get('go') != '2')
    except store.Problem as e:
        return page('Credit notes', out + f'<p class=err>{esc(e)}</p>' + confirmed_list())
    if tally.is_test(company):
        out += ('<p class=warn><b>Test company.</b> Whatever you confirm here still changes the figures in the app. '
                'Press Undo or Remove afterwards if it was only a trial.</p>')
    hidden = f'<input type=hidden name=c value="{esc(company)}"><input type=hidden name=fy value={fy}>'
    done = credits.saved()
    new = [v for v in notes if v['number'] not in done and v['number'] not in credits.ALREADY]
    old = [v['number'] for v in notes if v['number'] in credits.ALREADY]
    out += (f'<p>{how}. {len(notes)} credit note{"" if len(notes) == 1 else "s"} in {fy}-{(fy + 1) % 100:02d}, '
            f'{len(new)} waiting for you.</p>')
    for n in old:
        out += f'<p><small>{esc(n)}: the bill it reverses ({credits.ALREADY[n]}) is already left out of the app.</small></p>'
    bills, months = known_bills(), elec_months()
    for v in new:
        rows, ready = '', True
        for i, part in enumerate(shares(v)):
            pick, why, options = suggest(part, bills, months)
            choose = ''.join(f'<option value="{esc(value)}"{" selected" if value == pick else ""}>{esc(text)}</option>' for value, text in options)
            rows += (f'<p>Against <b>{esc(part["ref"] or "(no bill number in the credit note)")}</b>, Rs.{part["taxable"]:,.2f} before GST'
                     f'{f" &middot; suggested: {why}" if why else ""}<br><select name=t{i} required style="max-width:100%">'
                     f'<option value="">Choose the bill it reverses</option>{choose}'
                     f'<option value=none>Change no total (the app is already right, or does not have the bill)</option></select></p>')
        out += (f'<h3>{esc(v["number"])} dated {day(v["date"])}</h3><p>{esc(v["party"])}<br>Rs.{v["total"]:,.2f} with GST, '
                f'Rs.{v["taxable"]:,.2f} before GST<br><small>{esc(v["narration"])}</small></p>'
                f'<form method=post action="/credit-confirm">{hidden}<input type=hidden name=crn value="{esc(v["number"])}">'
                f'{rows}<p>{pin_box("Confirm")}</p></form>')
    have, numbers = {(b['no'], b['date']) for b in bills}, set()
    for k in charges.keys():
        numbers |= {charges.number(b) for b in charges.run(k)['bills']}
    extra = credits.missing(sales, (have, numbers))
    out += '<h3>Bills in Tally that the app does not have</h3>'
    if not extra:
        out += '<p>None among rent, service, CAM and generator bills.</p>'
    else:
        rows = ''.join(f'<tr><td><input type=checkbox name=a{i} value="{esc(b["no"])}|{b["date"]}"></td><td>{esc(b["no"])}<br><small>{day(b["date"])}</small></td>'
                       f'<td>{esc(b["who"])}<br><small>{esc(b["what"])}, for {month(b["month"] + "-01")}</small></td>'
                       f'<td class=n>{money(b["taxable"])}</td><td class=n>{money(b["total"])}</td></tr>' for i, b in enumerate(extra))
        out += ('<p>Tick the ones to add, such as a bill raised in place of a reversed one.</p>'
                f'<form method=post action="/credit-add">{hidden}<table><tr><th></th><th>Number</th><th>Tenant</th><th class=n>Taxable</th>'
                f'<th class=n>Total</th></tr>{rows}</table><p>{pin_box("Add the ticked bills")}</p></form>')
    return page('Credit notes', out + confirmed_list())

def confirmed_list():
    out = ''
    done = credits.saved()
    if done:
        rows = ''
        for crn, c in sorted(done.items(), key=lambda x: x[1]['date'], reverse=True):
            against = '<br>'.join(esc(f'Electricity of {month(t["month_end"])}, {t["who"]}' if t.get('month_end') else
                                      f'{t["no"]}, {t["who"]}') for t in c['bills']) or 'No total changed'
            rows += (f'<tr><td>{esc(crn)}<br><small>{day(c["date"])}</small></td><td>{against}</td><td class=n>{money(c["taxable"])}</td>'
                     f'<td><form method=post action="/credit-undo"><input type=hidden name=crn value="{esc(crn)}">{pin_box("Undo")}</form></td></tr>')
        out += f'<h3>Confirmed</h3><table><tr><th>Credit note</th><th>Against</th><th class=n>Before GST</th><th></th></tr>{rows}</table>'
    extra = credits.added()
    if extra:
        rows = ''.join(f'<tr><td>{esc(b["no"])}<br><small>{day(b["date"])}</small></td><td>{esc(b["who"])}</td><td class=n>{money(b["taxable"])}</td>'
                       f'<td><form method=post action="/credit-remove"><input type=hidden name=key value="{esc(b["no"])}|{b["date"]}">{pin_box("Remove")}</form></td></tr>'
                       for b in extra)
        out += f'<h3>Bills added from Tally</h3><table><tr><th>Number</th><th>Tenant</th><th class=n>Taxable</th><th></th></tr>{rows}</table>'
    return out

def credit_back(f, go='&go=2'):
    return f'/credits?c={urllib.parse.quote(f.get("c", ""))}&fy={urllib.parse.quote(f.get("fy", ""))}{go}'

def credit_confirm(f):
    store.check_pin(f.get('pin', ''))
    company, fy, _, _ = company_and_year(f)
    notes, _, _ = credits.read(company, fy, again=False)  # amounts come from Tally's own reading, not from the screen
    v = next((v for v in notes if v['number'] == f.get('crn')), None)
    if not v:
        raise store.Problem('That credit note was not found in Tally.')
    bills, months, targets = {bill_value(b): b for b in known_bills()}, {f'h|{d}|{n}': (d, n, a) for d, n, a in elec_months()}, []
    for i, part in enumerate(shares(v)):
        choice = f.get(f't{i}', '')
        if choice == 'none':
            continue
        if choice in bills:
            b = bills[choice]
            targets.append(dict(no=b['no'], date=b['date'], who=b['who'], taxable=part['taxable'], total=part['total']))
            room = b['taxable'] - credits.off(b['no'], b['date'])[0]
        elif choice in months:
            d, name, room = months[choice]
            targets.append(dict(no=part['ref'], date=d, month_end=d, who=name, taxable=part['taxable'], total=part['taxable']))
            room -= credits.off_month(d).get(name, (0, []))[0]
        else:
            raise store.Problem('Choose the bill that the credit note reverses.')
        if part['taxable'] > room + 1:
            raise store.Problem(f'The credit note is for Rs.{part["taxable"]:,.2f}, more than the Rs.{room:,.2f} left on that bill. Choose another.')
    credits.confirm(v['number'], v, targets)
    return credit_back(f)

def credit_add(f):
    store.check_pin(f.get('pin', ''))
    company, fy, _, _ = company_and_year(f)
    _, sales, _ = credits.read(company, fy, again=False)
    ticked = {v for k, v in f.items() if re.fullmatch(r'a\d+', k)}
    credits.add([credits.record(v) for v in sales if f'{v["number"]}|{v["date"]}' in ticked])
    return credit_back(f)

def credit_undo(f):
    store.check_pin(f.get('pin', ''))
    credits.undo(f.get('crn', ''))
    return '/credits'

def credit_remove(f):
    store.check_pin(f.get('pin', ''))
    store.put(added_bills=[b for b in credits.added() if f'{b["no"]}|{b["date"]}' != f.get('key')])
    return '/credits'

# ---------- analysis ----------
BLOCKS = {'electricity': ('Tenant electricity', None), 'rent': ('Rent', ('adv', 'RNT')),
          'service': ('Service charges', ('adv', 'SCG')), 'generator': ('Generator', None)}

def electricity_records():
    """(name, month, units, amount excl. GST, estimated) for every approved month."""
    old, cesc, out = history(), dict(cesc_series()), []
    measured = month_units()
    approved = {d for d in store.period_dates() if store.period(d)['status'] == 'approved'}
    for d in sorted(set(old) | approved):
        billed = {}
        if d in old:
            less = credits.off_month(d)
            for name, units, amount in old[d]:
                billed[name] = (units, round(amount - less[name][0], 2) if name in less else amount)
        else:
            p = store.period(d)
            names = {str(t['id']): t['name'] for t in p['tenants']}
            billed = {names[i]: (b['units'], round(b['base'] - electricity_off(p, b)[0] - electricity_off(p, b, 'ELR')[0], 2))
                      for i, b in p['bills'].items()}
        v = cesc.get(d)
        rate = v[1] / v[0] if v and v[0] and v[1] else None
        if d in old and d in approved:  # a month held both ways: credit notes may name the app's own bill numbers
            p = store.period(d)
            names = {str(t['id']): t['name'] for t in p['tenants']}
            for i, b in p['bills'].items():
                less = electricity_off(p, b)[0] + electricity_off(p, b, 'ELR')[0]
                name = next((n for n in billed if analysis.SAME.get(n, n) == analysis.SAME.get(names[i], names[i])), None)
                if less and name and billed[name][1] is not None:
                    billed[name] = (billed[name][0], round(billed[name][1] - less, 2))
        units_here = measured.get(d, ({}, None))[0]
        for name in set(billed) | {n for n in units_here if n in NOT_BILLED or n.startswith(VACANT)}:
            units, amount = billed.get(name, (None, None))
            estimated = False
            if (name in NOT_BILLED or name.startswith(VACANT)) and not amount:
                units = units_here.get(name, units)
                amount = units * rate if units is not None and rate else None
                estimated = amount is not None
            out.append((analysis.SAME.get(name, name), d[:7], units, amount, estimated))
    return out

def charge_records(block):
    """The same for rent, service charges or generator: approved bills here, and earlier ones read from Tally."""
    prefixes = {'rent': ('RNT',), 'service': ('SCG', 'CAM'), 'generator': ('GSC', 'GEN')}[block]
    who, out, covered = charges.names(), [], set()
    for k in charges.keys():
        r = charges.run(k)
        ym = k.split(':')[1]
        for b in r['bills']:
            if b['prefix'] in prefixes:
                covered.add((ym, b['prefix']))
                if r['status'] == 'approved':
                    less = credits.off(charges.number(b), b['date'])[0]
                    out.append((who[b['tid']]['name'], ym, None, round(b['taxable'] - less, 2), False))
    out += [(analysis.SAME.get(b['who'], b['who']), b['month'], None, b['taxable'], False)
            for b in past_bills() if b['s'] in prefixes and (b.get('added') or (b['month'], b['s']) not in covered)]
    return out

def block_records(q):
    block = q.get('b')
    if block not in BLOCKS:
        raise store.Problem('No such block.')
    return block, electricity_records() if block == 'electricity' else charge_records(block)

def analysis_page(q):
    block, records = block_records(q)
    title = f'{BLOCKS[block][0]}: analysis'
    body = analysis.render(block, records, q, block == 'electricity') if records else '<p class=warn>Nothing on record yet.</p>'
    return page(title, f'<h2>{title}</h2>{body}')

class Sheet(bytes):
    name = 'analysis.csv'

def analysis_csv(q):
    block, records = block_records(q)
    out = Sheet(analysis.as_csv(records, q, block == 'electricity'))
    out.name = f'{block}-analysis.csv'
    return out

# ---------- reminder to pay CESC ----------
REMIND_FROM = '2026-11'
PDF_CACHE = {}

def pdf_figures(d):
    """Figures from the month's saved PDF, or None. Read once until the file changes."""
    try:
        found = cescfiles.chosen(d)
        if not found:
            return None
        key = (found[0], os.path.getmtime(os.path.join(cescfiles.folder(), found[0])))
        if key not in PDF_CACHE:
            PDF_CACHE[key] = cescbill.read_pdf(cescfiles.read(found[0]))
        b = PDF_CACHE[key]
        return b if b and b['month'] == d[:7] else None
    except Exception:  # a reminder must never stop the dashboard from opening
        traceback.print_exc()
        return None

def bill_due(d):
    """(due date, amount for e-Payment, amount otherwise) of a month's bill, as far as known."""
    p, found, pdf = payment(d), bill_of(d), None
    amount = store.period(d)['cesc'].get('paid')
    other = found[1]['net'] if found else None
    due = p.get('due')
    if not due or not other or not amount:
        pdf = pdf_figures(d) or {}
        due = due or pdf.get('due')
        other = other or pdf.get('total_on_bill')
        amount = amount or pdf.get('printed')
    return due, amount, other

def google_reminder(d, due, amount):
    when = datetime.date.fromisoformat(due) - datetime.timedelta(3)
    stamp = lambda x: x.strftime('%Y%m%d')
    q = dict(action='TEMPLATE', text=f'Pay CESC bill {month(d)} by {day(due)}', dates=f'{stamp(when)}/{stamp(when + datetime.timedelta(1))}',
             details=(f'Rs.{amount:,.0f} by e-payment. ' if amount else '') + 'Due ' + day(due) + '. Record the date of payment in Property Desk.')
    return 'https://calendar.google.com/calendar/render?' + urllib.parse.urlencode(q)

def reminders():
    """Banners for CESC bills not yet marked as paid."""
    today, out = charges.today(), ''
    dates = [d for d in store.period_dates() if d[:7] >= REMIND_FROM]
    for d in dates:
        if payment(d).get('paid_on'):
            continue
        due, amount, other = bill_due(d)
        money_text = f' Rs.{amount:,.0f} by e-payment.' if amount else ''
        if not due:
            end = datetime.date.fromisoformat(d)
            if amount:
                out += (f'<p class=warn><b>CESC bill {month(d)}:</b> no due date recorded.{money_text} '
                        f'<a href="/cesc-pay?d={d}">Enter it, or the date paid</a>.</p>')
            elif today >= end + datetime.timedelta(6):  # it usually arrives about the 4th
                out += (f'<p class=warn><b>CESC bill {month(d)} is not in the app yet.</b> Save its PDF in the CESC folder '
                        f'or <a href="/cesc-entry?d={d}">enter it</a>, so that the due date can be watched.</p>')
            continue
        left = (datetime.date.fromisoformat(due) - today).days
        at_stake = ''
        if other and amount and other > amount:
            rebate = other - amount
            a_day = other * cescbill.DPS_RATE / 36000
            if left >= 0:
                at_stake = f' Paying late would cost about Rs.{2 * rebate:,.0f}, plus Rs.{a_day:,.0f} a day.'
            else:
                at_stake = f' The extra cost so far is about Rs.{2 * rebate - left * a_day:,.0f}, rising Rs.{a_day:,.0f} a day.'
        if left < 0:
            head, cls = f'is OVERDUE by {-left} day{"" if left == -1 else "s"} (due {day(due)})', 'err'
        elif left == 0:
            head, cls = 'must be paid TODAY', 'err'
        else:
            head, cls = f'is due on {day(due)}, in {left} day{"" if left == 1 else "s"}', 'err' if left <= 5 else 'warn'
        calendar_link = ('' if left < 0 else
                         f' &middot; <a href="{esc(google_reminder(d, due, amount))}" target=_blank rel=noreferrer>Add to Google Calendar</a>')
        out += (f'<p class={cls}><b>CESC bill {month(d)} {head}.</b>{money_text}{at_stake} '
                f'<a href="/cesc-pay?d={d}">Already paid? Enter the date</a>{calendar_link}</p>')
    return out

# ---------- CESC's own bills (PDF) ----------
class PDF(bytes):
    name = 'bill.pdf'

def pdf_url(rel):
    return '/cesc-pdf?f=' + urllib.parse.quote(rel)

def cesc_button(d):
    return f'<a class=btn href="/cesc-bill?d={d}" target=_blank>CESC bill (PDF)</a>' if d >= '2012-04' else ''

def no_folder():
    return (f'<p class=warn>No year folders found in <b>{esc(cescfiles.folder())}</b>. '
            'Check the folder under <a href="/settings">Settings</a>.</p>')

def cesc_pdf(q):
    rel = q.get('f', '')
    out = PDF(cescfiles.read(rel))
    out.name = os.path.basename(rel)
    return out

def file_table(names, d=None):
    """PDF files with an Open link; with a month, also a button to tie a file to it."""
    rows = ''
    for f in names:
        use = (f'<form method=post action="/cesc-pick" target=_self><input type=hidden name=d value="{d}">'
               f'<input type=hidden name=f value="{esc(f)}"><button>This is {month(d)}</button></form>') if d else ''
        rows += f'<tr><td>{esc(f)}</td><td><a class=btn href="{pdf_url(f)}" target=_blank>Open</a></td><td>{use}</td></tr>'
    return f'<table><tr><th>File</th><th></th><th></th></tr>{rows}</table>'

def cesc_bill(q):
    """Show the month's bill; where the file name does not settle it, let the user choose."""
    d = q['d']
    found = cescfiles.chosen(d)
    change = q.get('change')
    if len(found) == 1 and not change:
        return cesc_pdf({'f': found[0]})
    fy = cescfiles.fin_year(d)
    names = cescfiles.files(fy)
    if not cescfiles.years():
        body = no_folder()
    elif not names:
        body = f'<p>No PDF files found for {cescfiles.label(fy)}.</p>'
    else:
        why = ('Choose the right file.' if change else
               f'{len(found)} files mention this month.' if found else 'No file name mentions this month.')
        body = (f'<p>{why} Open a file to check it, then press "This is {month(d)}". The app will remember it.</p>'
                + file_table(found + [f for f in names if f not in found], d))
    return page('CESC bill', f'<h2>CESC bill: {month(d)}</h2>{body}')

def cesc_pick(f):
    cescfiles.pick(f.get('d', ''), f.get('f', ''))
    return '/cesc-bill?d=' + f['d']

def cesc_files(q):
    years = sorted(cescfiles.years(), reverse=True)
    if not years:
        return page('CESC bill files', '<h2>CESC bill files</h2>' + no_folder())
    fy = int(q['fy']) if q.get('fy', '').isdigit() and int(q['fy']) in years else years[0]
    tabs = ''.join(f'<a class=btn href="/cesc-files?fy={y}">{cescfiles.label(y)}</a>' if y != fy
                   else f'<span class="chip ok">{cescfiles.label(y)}</span>' for y in years)
    names = cescfiles.files(fy)
    months = ''
    for i in range(12):
        y, m = fy + (i >= 9), (i + 3) % 12 + 1
        d = calc.month_end(y, m).isoformat()
        months += f'<a href="/cesc-bill?d={d}&change=1">{month(d)}</a> '
    return page('CESC bill files', f'<h2>CESC bill files</h2><div class=acts>{tabs}</div>'
                + (file_table(names) if names else '<p>No PDF files in this year.</p>')
                + f'<p>Wrong file opening for a month? Choose it again: {months}</p>')

def save_cesc_folder(f):
    store.check_pin(f.get('pin', ''))
    path = f.get('folder', '').strip().strip('"')
    if not os.path.isdir(path):
        raise store.Problem('That folder was not found on this computer.')
    store.put(cesc_folder=path)
    return '/settings'

# ---------- masters ----------
def tenant_list(q):
    rows = []
    for t in sorted(store.tenants(), key=lambda t: (not t['active'], t['sort'])):
        kind = dict(bill="Billed", statement="Statement only", meter="Meter only")[t["mode"]]
        chip = f'<span class="chip {"ok" if t["active"] else ""}">{"Existing" if t["active"] else "Left"}</span>'
        cells = (f'<td>{esc(t["cust_id"])}</td><td>{esc(t["name"])}</td><td>{esc(t["floor"])}</td><td class=n>{t["kva"]:g}</td>'
                 f'<td>{kind}</td><td>{chip}</td>')
        info = [(l, esc(t[k]) or '-') for k, l in TEXT if k != 'name']
        info += [('Address', '<br>'.join(map(esc, t['address'])) or '-')]
        info += [(l, val(t[k])) for k, l in NUMS if k != 'sort'] + [('Type', kind)]
        info += [(l, 'Yes' if t.get(k) else 'No') for k, l in FLAGS if k != 'active']
        to, label = ('left', 'Mark as Left') if t['active'] else ('existing', 'Mark as Existing')
        ask = (f'Mark this tenant as {"Left" if t["active"] else "Existing"}? This changes the open month and later ones.')
        acts = (f'<div class=acts><a class=btn href="/tenant?id={t["id"]}">Edit</a>'
                f'<form method=post action="/tenant-status" onsubmit="return confirm(\'{ask}\')">'
                f'<input type=hidden name=id value="{t["id"]}"><input type=hidden name=to value="{to}"><button>{label}</button></form></div>')
        rows.append(row_and_drawer(f't{t["id"]}', cells, f'{esc(t["name"])} {chip}', acts + pairs(info)))
    table = scroll_table(['Cust. ID', 'Name', 'Floor', '#kVA', 'Type', 'Status'], rows)
    return page('Tenants', f'<h2>Tenants and meters</h2><p><a class=btn href="/tenant?id=new">Add tenant</a></p>{table}')

def tenant_status(f):
    ts = store.tenants()
    t = next((x for x in ts if str(x['id']) == f.get('id')), None)
    if t is None or f.get('to') not in ('left', 'existing'):
        raise store.Problem('No such tenant.')
    t['active'] = f['to'] == 'existing'
    store.put(tenants=ts)
    return '/tenants'

TEXT = [('name', 'Name'), ('cust_id', 'Customer ID'), ('floor', 'Floor'), ('meter_no', 'Meter number'),
        ('gstin', 'Tenant GSTIN'), ('email', 'Email (blank = hard copy)'), ('ledger', 'Tally ledger name (exact)'), ('footnote', 'Footnote on bill')]
NUMS = [('kva', 'Contracted load (kVA)'), ('due_reimb', 'Days to pay: reimbursement'), ('due_service', 'Days to pay: GST bill'),
        ('opening', 'Opening meter reading (new tenant)'), ('sort', 'Order in lists')]
FLAGS = [('active', 'Existing tenant (untick when the tenant leaves)'), ('in_share', 'Counts in sharing of CESC charges'),
         ('print_gstin', 'Print tenant GSTIN on statement'), ('ref_label', 'Print "Ref No." instead of "Bill No."'),
         ('meter_removed', 'Tenant has left: stop reading this meter (space let again or meter removed)'),
         ('statement_only', 'Under litigation: send one statement only, without the words bill or invoice')]

def tenant_form(q):
    if q['id'] == 'new':
        ts = store.tenants()
        t = dict(id='new', name='', cust_id='', floor='', meter_no='', gstin='', email='', ledger='', footnote='', kva=0,
                 due_reimb=5, due_service=5, opening=0, sort=max(x['sort'] for x in ts) + 10, active=True, in_share=True,
                 print_gstin=True, ref_label=False, mode='bill', address=['3A Shakespeare Sarani', 'Kolkata-700071'])
    else:
        t = next(x for x in store.tenants() if str(x['id']) == q['id'])
    rows = ''.join(f'<tr><td>{l}</td><td><input size=70 name={k} value="{esc(t[k])}"></td></tr>' for k, l in TEXT)
    rows += f'<tr><td>Address (one line each)</td><td><textarea name=address rows=4 cols=70>{esc(chr(10).join(t["address"]))}</textarea></td></tr>'
    rows += ''.join(f'<tr><td>{l}</td><td><input class=r name={k} value="{val(t[k])}"></td></tr>' for k, l in NUMS)
    rows += '<tr><td>Type</td><td><select name=mode>' + ''.join(
        f'<option value={v}{" selected" if t["mode"] == v else ""}>{l}</option>'
        for v, l in (('bill', 'Billed'), ('statement', 'Statement only'), ('meter', 'Meter only, not billed'))) + '</select></td></tr>'
    rows += ''.join(f'<tr><td>{l}</td><td><input type=checkbox name={k}{" checked" if t.get(k) else ""}></td></tr>' for k, l in FLAGS)
    return page('Tenant', f'<h2>Tenant master</h2><form method=post action="/tenant"><input type=hidden name=id value="{t["id"]}">'
                          f'<table>{rows}</table><button>Save</button></form>')

SETTINGS = [('rate_summer', 'Basic rate: summer (Mar-Jun)'), ('rate_monsoon', 'Basic rate: monsoon (Jul-Oct)'),
            ('rate_winter', 'Basic rate: winter (Nov-Feb)'), ('duty', 'Govt. duty %'), ('demand_rate', 'Demand charge per kVA'),
            ('maint', 'Maintenance charge %'), ('cgst', 'CGST %'), ('sgst', 'SGST %')]

def loads():
    """CESC contracted load: [month it applies from ('' = earlier), kVA]."""
    return sorted(store.get('loads', [['', 200.0], ['2026-11', 160.0]]))

def load_for(d):
    return [kva for start, kva in loads() if start <= d[:7]][-1]

def load_block():
    month_name = lambda m: datetime.date.fromisoformat(m + '-01').strftime('%B %Y')
    items = loads()
    rows = ''.join(f'<tr><td>{month_name(m) if m else "Before " + month_name(items[1][0])}</td><td class=n>{kva:g}</td></tr>' for m, kva in reversed(items))
    now = load_for(datetime.date.today().isoformat())
    return (f'<h2>Contracted load with CESC</h2><p>Present load: <b>{now:g} kW</b></p><table><tr><th>Applicable from</th><th class=n>kW</th></tr>{rows}</table>'
            '<form method=post action="/load"><p>New load from <input type=month name=start> kW <input class=r name=kva inputmode=decimal autocomplete=off> '
            'PIN <input type=password name=pin autocomplete=new-password> <button>Add</button></p></form>')

def save_load(f):
    start = f.get('start', '')
    try:
        datetime.date.fromisoformat(start + '-01')
    except ValueError:
        raise store.Problem('Choose the month from which the load applies.')
    kva = number(f.get('kva'), 'contracted load')
    if not kva:
        raise store.Problem('Enter the contracted load in kW.')
    store.check_pin(f.get('pin', ''))
    store.put(loads=sorted([x for x in loads() if x[0] != start] + [[start, kva]]))
    return '/settings'

def settings_form(q):
    s = store.settings()
    rows = ''.join(f'<tr><td>{l}</td><td><input class=r name={k} value="{s[k]:g}"></td></tr>' for k, l in SETTINGS)
    return page('Settings', '<h2>Rates</h2><p>Changes apply to open and future months. Approved months keep their own rates.</p>'
                f'<form method=post action="/settings"><table>{rows}<tr><td>Approval PIN</td><td><input type=password name=pin autocomplete=new-password></td></tr>'
                '</table><button>Save</button></form>' + load_block()
                + '<h2>Folder of CESC bills</h2><form method=post action="/cesc-folder"><p>'
                + f'<input name=folder size=70 value="{esc(cescfiles.folder())}"> PIN <input type=password name=pin autocomplete=new-password> <button>Save</button></p></form>')

# ---------- actions ----------
def number(text, label, blank=None):
    text = (text or '').replace(',', '').strip()
    if not text:
        return blank
    try:
        x = float(text)
    except ValueError:
        x = math.nan
    if not math.isfinite(x) or x < 0:
        raise store.Problem(f'"{text}" is not a valid number for {label}.')
    return x

def save(f):
    d = f['d']
    p = store.get('period:' + d)
    if p is None:
        raise store.Problem('No such month')
    if p['status'] == 'approved':  # only the month's own CESC bill can still be filled in
        new = {k: number(f.get('c_' + k), label) for k, label in store.CESC_FIELDS
               if k in store.LATER and 'c_' + k in f}
        if any(p['cesc'].get(k) is not None and p['cesc'][k] != v for k, v in new.items()):
            store.check_pin(f.get('pin', ''))
        p['cesc'].update(new)
        store.put(**{'period:' + d: p})
        return '/readings?d=' + d
    fixed = store.from_bill(d)
    shown = store.period(d)['rows']
    for k, label in store.CESC_FIELDS:
        p['cesc'][k] = fixed[k] if k in fixed else number(f.get('c_' + k), label)
    for t in store.tenants():
        i = str(t['id'])
        if 'p_' + i in f:
            r = p['rows'].setdefault(i, dict(shown.get(i) or dict(prev=t['opening'], present=None, extra=0.0, prev_units=0.0)))
            r['present'] = number(f['p_' + i], t['name'])
            r['extra'] = number(f.get('x_' + i), t['name'], 0.0)
    store.put(**{'period:' + d: p})
    return '/readings?d=' + d

def approve_month(f):
    if any(k.startswith('p_') for k in f):
        save(f)
    store.approve(f['d'], f.get('pin', ''))
    return '/bills?d=' + f['d']

def final(f):
    given = {k: number(f.get(k), 'the estimate') for k in ('fppas', 'excess', 'shortfall')}
    store.finalise(f['d'], f.get('t', ''), f.get('date', ''), given, f.get('pin', ''))
    return '/readings?d=' + f['d']

def save_tenant(f):
    ts = store.tenants()
    if f['id'] == 'new':
        t = dict(id=max(x['id'] for x in ts) + 1, demand_mode='kva')
        ts.append(t)
    else:
        t = next(x for x in ts if str(x['id']) == f['id'])
    values = {k: f.get(k, '').strip() for k, _ in TEXT}
    if not values['name']:
        raise store.Problem('Name is required.')
    values.update({k: number(f.get(k), label, 0.0) for k, label in NUMS})
    values.update({k: k in f for k, _ in FLAGS})
    values['mode'] = f['mode'] if f.get('mode') in ('bill', 'statement', 'meter') else 'bill'
    values['address'] = [x.strip() for x in f.get('address', '').splitlines() if x.strip()]
    t.update(values)
    store.put(tenants=ts)
    return '/tenants'

def save_settings(f):
    store.check_pin(f.get('pin', ''))
    s = store.settings()
    for k, label in SETTINGS:
        v = number(f.get(k), label)
        if v is None:
            raise store.Problem(f'{label} is blank.')
        s[k] = v
    store.put(settings=s)
    return '/settings'

# ---------- rent, service and generator invoices ----------
kmonth = lambda k: charges.parts(k)[1].strftime("%B'%y")

def charge_home(q):
    rows = ''
    for k in sorted(charges.keys(), key=lambda k: (k.split(':')[1], k), reverse=True):
        r = charges.run(k)
        chip = f'<span class="chip {"ok" if r["status"] == "approved" else "warn"}">{r["status"].title()}</span>'
        rows += (f'<tr><td>{kmonth(k)}</td><td>{charges.TITLES[k.split(":")[0]]}</td><td>{chip}</td><td class=n>{len(r["bills"])}</td>'
                 f'<td class=n>{money(sum(b["taxable"] for b in r["bills"]))}</td><td class=n>{money(sum(b["total"] for b in r["bills"]))}</td>'
                 f'<td><a class=btn href="/run?k={k}">Open</a></td></tr>')
    start = ''.join(f'<form method=post action="/run-start"><input type=hidden name=t value={t}><button>Start {charges.TITLES[t]}: {kmonth(k)}</button></form>'
                    for t, (k, ok) in charges.startable().items() if ok)
    return page('Rent & Generator', f'<h2>Rent, service and generator invoices</h2><div class=acts>{start}<a class=btn href="/charges">Charges and increases</a></div>'
                '<table><tr><th>Month</th><th>Type</th><th>Status</th><th class=n>Invoices</th><th class=n>Taxable</th><th class=n>Total</th><th></th></tr>'
                f'{rows}</table><p>Rent &amp; service is billed in advance and dated the 1st. Generator is for the month just run and dated its last day.</p>')

def bill_rows(r):
    who = charges.names()
    rows = ''
    for b in r['bills']:
        lines = ''.join(f'<br><small>{esc(i["name"])}: {esc("; ".join(i["desc"]))}</small>' for i in b['items'])
        rows += (f'<tr><td>{charges.number(b)}</td><td>{day(b["date"])}</td><td>{esc(who[b["tid"]]["name"])}{lines}</td><td class=n>{money(b["taxable"])}</td>'
                 f'<td class=n>{money(b["cgst"])}</td><td class=n>{money(b["sgst"])}</td><td class=n>{money(b["round_off"])}</td><td class=n>{money(b["total"])}</td></tr>')
    total = lambda f: money(sum(b[f] for b in r['bills']))
    return ('<table><tr><th>No.</th><th>Date</th><th>Tenant and particulars</th><th class=n>Taxable</th><th class=n>CGST</th><th class=n>SGST</th>'
            f'<th class=n>Round off</th><th class=n>Total</th></tr>{rows}<tr><th></th><th></th><th>Total</th>'
            + ''.join(f'<th class=n>{total(f)}</th>' for f in ('taxable', 'cgst', 'sgst', 'round_off', 'total')) + '</tr></table>')

def run_page(q):
    k = q['k']
    kind = k.split(':')[0]
    r = charges.run(k)
    head = f'<h2>{charges.TITLES[kind]}: {kmonth(k)}</h2>'
    if r['status'] == 'approved':
        extra = ''
        for c, diff, since in charges.shortfalls(k):
            extra += (f'<form method=post action="/run-supplement"><input type=hidden name=k value="{k}"><input type=hidden name=cid value={c["id"]}>'
                      f'<p><b>{esc(charges.names()[c["tid"]]["name"])}</b>: Rs.{money(diff)} plus GST more is due for {esc(c["item"])} from {since:%d.%m.%Y}. '
                      f'Bill date <input type=date name=date value="{datetime.date.today()}" required> '
                      f'Number <input class=r name=no placeholder="{charges.next_number(charges.PREFIX[c["kind"]], datetime.date.today())}"> PIN <input type=password name=pin autocomplete=new-password> '
                      '<button>Raise supplementary bill</button></p></form>')
        if extra:
            extra = '<h3>Supplementary bills due</h3>' + extra
        reopen = ''
        if not any(b['hand'] for b in r['bills']):
            reopen = (f'<form method=post action="/run-reopen"><input type=hidden name=k value="{k}"><p>PIN <input type=password name=pin autocomplete=new-password> '
                      '<button>Reopen</button></p></form>')
        hand = ', '.join(charges.number(b) for b in r['bills'] if b['hand'])
        note = f'<p class=warn>Entered in Tally by hand, so not sent again to the live books: {hand}.</p>' if hand else ''
        return page('Rent & Generator', head + f'{note}<p><a class=btn href="/tally?k={k}">Send to Tally</a></p>' + bill_rows(r) + extra + reopen)
    top = ''
    if kind == 'gen':
        rate = f' &nbsp; Rate per KVA per hour: <b>{charges.per_hour(r["diesel"]):.2f}</b>' if r['diesel'] else ''
        top = ('<p class=warn>Check the running hours and the diesel price. The diesel price is carried from the last month billed.</p>'
               f'<p>Running hours <input class=r name=hours value="{val(r["hours"])}"> &nbsp; Diesel price (Rs.) <input class=r name=diesel value="{val(r["diesel"])}">{rate}</p>')
    date = charges.bill_date(k)
    used = [p for p in charges.SERIES if p in {charges.PREFIX[t] for t in charges.TYPES[kind]}]
    top += '<p>Starting numbers: ' + ' &nbsp; '.join(
        f'{p} <input class=r name="n_{p}" value="{r["first"].get(p, "")}" placeholder="{charges.next_number(p, date)}">' for p in used) + '</p>'
    who = charges.names()
    everything = charges.due(k, dict(r, override={}))
    listed = {c['id'] for c, _ in everything}
    everything += [(c, l) for c, l in charges.due(k, r) if c['id'] not in listed]
    rows = ''
    for c, line in everything:
        i = c['id']
        rows += (f'<tr><td><input type=checkbox name="on_{i}"{"" if i in r["skip"] else " checked"}></td><td>{esc(who[c["tid"]]["name"])}<input type=hidden name="has_{i}" value=1></td>'
                 f'<td>{charges.KINDS[c["kind"]]}</td><td>{esc(line["name"])}<br><small>{esc("; ".join(line["desc"]))}</small></td>'
                 f'<td class=n><input class=r name="a_{i}" value="{val(r["override"].get(str(i)))}" placeholder="{line["amount"]:.2f}"></td></tr>')
    form = (f'<form method=post action="/run-save"><input type=hidden name=k value="{k}">{top}'
            '<table><tr><th>Bill</th><th>Tenant</th><th>Charge</th><th>Particulars</th><th class=n>Amount (blank = as shown)</th></tr>'
            f'{rows}</table><p><button>Save</button> Save before approving.</p></form>')
    approve = (f'<form method=post action="/run-approve"><input type=hidden name=k value="{k}"><p>PIN <input type=password name=pin autocomplete=new-password> '
               '<button>Approve</button></p></form>')
    return page('Rent & Generator', head + '<p class=warn>Draft: check the amounts, save, then approve.</p>' + form
                + '<h3>Invoices as they will be</h3>' + bill_rows(r) + approve)

def run_save(f):
    k = f['k']
    ids = [int(x[4:]) for x in f if x.startswith('has_')]
    r = store.get('run:' + k) or {}
    skip = [i for i in r.get('skip', []) if i not in ids] + [i for i in ids if f'on_{i}' not in f]
    override = {x: v for x, v in r.get('override', {}).items() if int(x) not in ids}
    for i in ids:
        v = number(f.get(f'a_{i}'), 'the amount')
        if v is not None:
            override[str(i)] = v
    first = {p: int(v) for p in charges.SERIES if (v := number(f.get('n_' + p), f'{p} number'))}
    charges.save(k, skip, override, first, number(f.get('diesel'), 'the diesel price'), number(f.get('hours'), 'running hours'))
    return '/run?k=' + k

def charge_list(q):
    who = charges.names()
    rows = ''
    for c in sorted(charges.all_charges(), key=lambda c: (who[c['tid']]['sort'], c['id'])):
        if c['kind'] in ('gsc', 'gen_fixed'):
            amount = f'{c["kva"]:g} KVA x {c["rate"]:g} = {money(c["kva"] * c["rate"])}'
        elif c['kind'] == 'gen_var':
            amount = f'{c["kva"]:g} KVA, by hours'
        else:
            rates = sorted(c['rates'])
            amount = money(rates[0][1]) + ''.join(f'<br><small>{money(a)} from {day(s)}</small>' for s, a in rates[1:])
        state = ('Stopped' if not c['active'] else f'Ends {day(c["end"])}' if c['end'] else 'Running')
        rows += (f'<tr><td>{esc(who[c["tid"]]["name"])}</td><td>{charges.KINDS[c["kind"]]}</td><td>{esc(c["item"])}</td><td class=n>{amount}</td>'
                 f'<td>{state}</td><td><a href="/charge?id={c["id"]}">Edit</a></td></tr>')
    who = charges.names()
    ahead = ''.join(f'<tr><td>{day(x)}</td><td>{esc(who[c["tid"]]["name"])}</td><td>{charges.KINDS[c["kind"]]}</td>'
                    f'<td class=n>{money(a)}</td></tr>' for x, c, a in charges.increases_ahead())
    coming = ('<h3>Increases coming</h3><table><tr><th>From</th><th>Tenant</th><th>Charge</th><th class=n>New amount</th></tr>'
              + ahead + '</table>') if ahead else ''
    page_ = page('Rent & Generator', '<h2>Charges and increases</h2><p><a class=btn href="/charge?id=new">Add a charge</a></p>'
                '<table><tr><th>Tenant</th><th>Charge</th><th>Stock item in Tally</th><th class=n>Monthly amount</th><th>State</th><th></th></tr>'
                f'{rows}</table>')
    return page_.replace('</main>', coming + '</main>')

def charge_form(q):
    if q['id'] == 'new':
        c = dict(id='new', tid=None, kind='rent', item='', lines=[], where='', rates=[], kva=None, rate=None, round=True, end='', active=True)
    else:
        c = next(x for x in charges.all_charges() if str(x['id']) == q['id'])
    tenants = ''.join(f'<option value={t["id"]}{" selected" if t["id"] == c["tid"] else ""}>{esc(t["name"])}</option>'
                      for t in store.tenants() if t['mode'] == 'bill')
    kinds = ''.join(f'<option value={k}{" selected" if k == c["kind"] else ""}>{n}</option>' for k, n in charges.KINDS.items())
    rates = sorted(c['rates'])
    changes = ''.join(f'<tr><td>From {day(s)}</td><td>{money(a)} <label><input type=checkbox name="del_{s}"> remove</label></td></tr>' for s, a in rates[1:])
    row = lambda label, field: f'<tr><td>{label}</td><td>{field}</td></tr>'
    text = lambda n, v, size=60: f'<input name={n} size={size} value="{esc(v)}">'
    body = (row('Tenant', f'<select name=tid>{tenants}</select>') + row('Charge', f'<select name=kind>{kinds}</select>')
            + row('Stock item (exactly as in Tally)', text('item', c['item']))
            + row('Lines under the item', f'<textarea name=lines rows=3 cols=60>{esc(chr(10).join(c["lines"]))}</textarea>')
            + row('Premises, for the narration', text('where', c['where']))
            + row('Monthly amount (rent / amenities)', f'<input class=r name=base value="{val(rates[0][1]) if rates else ""}">')
            + changes
            + row('Increase: new monthly amount', '<input class=r name=new_amount> from <input type=date name=new_from>')
            + row('KVA (generator)', f'<input class=r name=kva value="{val(c["kva"])}">')
            + row('Rate per KVA (generator fixed)', f'<input class=r name=rate value="{val(c["rate"])}">')
            + row('Last day billed (blank = continuing)', f'<input type=date name=end value="{c["end"]}">')
            + row('Round the invoice to a rupee', f'<input type=checkbox name=round{" checked" if c["round"] else ""}>')
            + row('Active', f'<input type=checkbox name=active{" checked" if c["active"] else ""}>'))
    return page('Rent & Generator', f'<h2>Charge</h2><form method=post action="/charge"><input type=hidden name=id value="{c["id"]}"><table>{body}</table>'
                '<p>PIN <input type=password name=pin autocomplete=new-password> <button>Save</button></p></form>')

def save_charge(f):
    cs = charges.all_charges()
    if f['id'] == 'new':
        c = dict(id=max((x['id'] for x in cs), default=0) + 1, rates=[])
        cs.append(c)
    else:
        c = next(x for x in cs if str(x['id']) == f['id'])
    kind = f.get('kind')
    if kind not in charges.KINDS:
        raise store.Problem('Choose the charge.')
    rates = {s: a for s, a in c['rates'] if f'del_{s}' not in f}
    base = number(f.get('base'), 'the monthly amount')
    if base is not None:
        rates[min(rates) if rates else '2000-01-01'] = base
    new = number(f.get('new_amount'), 'the new amount')
    if new is not None:
        start = datetime.date.fromisoformat(f.get('new_from') or '').isoformat() if f.get('new_from') else None
        if not start or not rates:
            raise store.Problem('An increase needs the present monthly amount and the date it starts from.')
        rates[start] = new
    kva, rate = number(f.get('kva'), 'KVA'), number(f.get('rate'), 'the rate')
    if kind in ('rent', 'amenities') and not rates:
        raise store.Problem('Enter the monthly amount.')
    if kind in ('gsc', 'gen_fixed') and not (kva and rate) or kind == 'gen_var' and not kva:
        raise store.Problem('Enter the KVA (and the rate for a fixed charge).')
    item = f.get('item', '').strip()
    if not item:
        raise store.Problem('Enter the stock item name.')
    store.check_pin(f.get('pin', ''))
    c.update(tid=int(f['tid']), kind=kind, item=item, lines=[x.strip() for x in f.get('lines', '').splitlines() if x.strip()],
             where=f.get('where', '').strip(), rates=sorted([s, a] for s, a in rates.items()), kva=kva, rate=rate,
             round='round' in f, end=f.get('end', ''), active='active' in f)
    store.put(charges=cs)
    return '/charges'

GET = {'/': dashboard, '/cesc-bill': cesc_bill, '/cesc-pdf': cesc_pdf, '/cesc-print': print_report, '/cesc-tally': cesc_tally_page, '/cesc-tally-result': cesc_tally_result, '/cesc-files': cesc_files, '/electricity': home, '/register': register, '/rent': charge_home, '/run': run_page, '/charges': charge_list, '/charge': charge_form, '/readings': readings, '/bills': bills, '/print': printing, '/sheet': sheet, '/units': units_page,
       '/cesc': cesc_list, '/cesc-edit': cesc_form, '/cesc-pay': payment_form, '/cesc-entry': entry_form, '/analysis': analysis_page, '/analysis-csv': analysis_csv, '/credits': credits_page, '/tally': tally_page, '/tally-result': tally_result, '/tenants': tenant_list, '/tenant': tenant_form, '/settings': settings_form}
POST = {'/run-start': lambda f: '/run?k=' + charges.start(f['t']), '/run-save': run_save, '/charge': save_charge,
        '/run-approve': lambda f: (charges.approve(f['k'], f.get('pin', '')), '/run?k=' + f['k'])[1],
        '/run-reopen': lambda f: (charges.reopen(f['k'], f.get('pin', '')), '/run?k=' + f['k'])[1],
        '/run-supplement': lambda f: (charges.supplement(f['k'], int(f['cid']), f.get('date', ''), f.get('pin', ''), number(f.get('no'), 'the bill number')), '/run?k=' + f['k'])[1],
        '/start': lambda f: '/readings?d=' + store.start_next_month(),
        '/save': save, '/tally-send': tally_send, '/cesc-edit': save_cesc, '/cesc-pay': save_payment, '/cesc-entry': save_entry, '/cesc-tally-send': cesc_tally_send, '/credit-confirm': credit_confirm, '/credit-add': credit_add, '/credit-undo': credit_undo, '/credit-remove': credit_remove, '/cesc-pick': cesc_pick, '/cesc-folder': save_cesc_folder, '/final': final,
        '/unfinal': lambda f: (store.cancel_final(f['d'], f['t'], f.get('pin', '')), '/readings?d=' + f['d'])[1],
        '/approve': approve_month,
        '/reopen': lambda f: (store.reopen(f['d'], f.get('pin', '')), '/readings?d=' + f['d'])[1],
        '/tenant': save_tenant, '/tenant-status': tenant_status, '/load': save_load, '/settings': save_settings}
LOCK = threading.Lock()

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body='', location=None):
        pdf = isinstance(body, PDF)
        sheet = isinstance(body, Sheet)
        data = body if pdf or sheet else body.encode()
        self.send_response(code)
        if location:
            self.send_header('Location', location)
        self.send_header('Content-Type', 'application/pdf' if pdf else 'text/csv; charset=utf-8' if sheet else 'text/html; charset=utf-8')
        if sheet:
            self.send_header('Content-Disposition', f'attachment; filename="{body.name}"')
        if pdf:  # open in the browser's PDF viewer, under the file's own name
            self.send_header('Content-Disposition', "inline; filename*=UTF-8''" + urllib.parse.quote(body.name))
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def handle_any(self, post):
        hosts = (f'127.0.0.1:{PORT}', f'localhost:{PORT}')
        origin = self.headers.get('Origin')
        # only this computer's own pages may talk to the app
        if self.headers.get('Host') not in hosts or (post and origin and origin.split('//')[-1] not in hosts):
            return self.send(403, 'Forbidden')
        url = urllib.parse.urlsplit(self.path)
        route = (POST if post else GET).get(url.path)
        if not route:
            return self.send(404, 'Not found')
        try:
            text = self.rfile.read(int(self.headers.get('Content-Length') or 0)).decode() if post else url.query
            data = {k: v[0] for k, v in urllib.parse.parse_qs(text, keep_blank_values=True).items()}
            with LOCK:
                result = route(data)
            if post:
                return self.send(303, location=result)
            self.send(200, result)
        except store.Problem as e:
            self.send(400, page('Please check', f'<p class=err>{esc(e)}</p><p><a href="javascript:history.back()">Go back</a></p>'))
        except Exception:
            traceback.print_exc()
            self.send(500, page('Error', '<p class=err>Something went wrong. The details are in the black window.</p>'))

    def do_GET(self):
        self.handle_any(False)

    def do_POST(self):
        self.handle_any(True)

if __name__ == '__main__':
    address = f'http://127.0.0.1:{PORT}/'
    try:
        server = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    except OSError:
        webbrowser.open(address)  # already running
        sys.exit(0)
    store.init()
    charges.init()
    updates.run()
    charges.auto_drafts()
    print('Property Desk is running at', address, '\nKeep this window open. Close it to stop.')
    if '--no-browser' not in sys.argv:
        webbrowser.open(address)
    server.serve_forever()
