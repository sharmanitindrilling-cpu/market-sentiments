import argparse, json, logging, os, re, smtplib, ssl
from datetime import datetime, timedelta, timezone
from pathlib import Path
from email.message import EmailMessage
from urllib.parse import urlparse
from agents import Agents, guard
from technical import TechnicalAgent, technical_guard, describe

QUERIES = [
 'President Trump latest announcements executive orders presidential actions policy White House',
 'Trump latest tariffs trade sanctions export controls company stock market impact',
 'Trump latest energy technology healthcare defense financial regulation infrastructure policy stocks',
 'Trump latest agriculture manufacturing consumer real estate transportation telecom policy stocks',
 'Trump latest statements market reaction affected publicly traded companies Reuters AP financial news',
]
class Research:
    def __init__(self, client):
        self.client=client; self.items=[]; self.urls={}
    def search(self, query, topic='news', days=2, domains=None):
        args=dict(query=query, topic=topic, time_range='day' if days==1 else 'week', max_results=7, search_depth='basic')
        if domains: args['include_domains']=domains
        logging.info("Tavily search: %s", query[:180])
        result=self.client.search(**args)
        found=[]
        for row in result.get('results',[]):
            url=row.get('url',''); parsed=urlparse(url)
            if parsed.scheme not in ('https','http') or not parsed.hostname: continue
            if url not in self.urls:
                item={'id':f'S{len(self.items)+1}', 'url':url,'title':str(row.get('title',''))[:300],'date':str(row.get('published_date','')),'content':str(row.get('content',''))[:3500]}
                self.items.append(item); self.urls[url]=item
            found.append(self.urls[url])
        return found

def send(text, subject):
    user=os.environ['GMAIL_USER']; password=os.environ['GMAIL_APP_PASSWORD'].replace(' ',''); recipient=os.environ['EMAIL_TO']
    msg=EmailMessage(); msg['From']=user; msg['To']=recipient; msg['Subject']=subject; msg.set_content(text)
    with smtplib.SMTP_SSL('smtp.gmail.com',465,context=ssl.create_default_context(),timeout=30) as smtp:
        smtp.login(user,password); smtp.send_message(msg)

def render(report):
    lines=['TRUMP MARKET INTELLIGENCE V2',report['timestamp'],'Research only — not personalized investment advice or trade execution.','']
    for e in report['events']:
        lines.extend([f"POLICY: {e['headline']} ({e['status']}, {e['date']})",e['mechanism'],''])
    for s in report['signals']:
        c=s['candidate']; a=s['signal']
        lines.extend([f"{a['action']} | {c['ticker']} — {c['company']} | {a['confidence']}/100 evidence score",f"Sector: {c['sector']} | Horizon: {a['horizon']}",f"Event: {c['event']}",f"Impact: {s['impact']['reasoning']}",f"Sentiment: {s['sentiment']['reasoning']}",describe(s['technical']),f"Thesis: {a['rationale']}",f"Risk: {a['counterargument']}",f"Invalidation: {a['invalidation']}",f"Sources: {', '.join(a['sources'])}",''])
    if not report['signals']: lines.append('No actionable stock candidates identified. This does not establish that no announcements occurred.')
    lines.extend(['','SOURCE REGISTER']+[f"{s['id']} | {s['title']} | {s['url']}" for s in report['sources']])
    return '\n'.join(lines)

def run(args):
    from dotenv import load_dotenv
    from google import genai
    from tavily import TavilyClient
    load_dotenv()
    now=datetime.now(timezone.utc); cutoff=(now-timedelta(hours=48)).isoformat()
    ai=Agents(genai.Client(api_key=os.environ['GEMINI_API_KEY']),os.getenv('GEMINI_MODEL','gemini-3.8-flash'))
    research=Research(TavilyClient(api_key=os.environ['TAVILY_API_KEY']))
    research.search('President Trump presidential actions statements executive orders latest', 'general',domains=['whitehouse.gov'])
    for q in QUERIES: research.search(q)
    initial=list(research.items)
    events=ai.policy(initial,cutoff).events
    known={x['id'] for x in initial}
    events=[e for e in events if set(e.sources)&known]
    candidates=ai.discover([e.model_dump() for e in events],initial).stocks if events else []
    technical=TechnicalAgent(now) if candidates else None
    signals=[]; seen=set(); limit=max(1,min(20,int(os.getenv('MAX_STOCKS','8'))))
    for c in candidates:
        if len(signals)>=limit: break
        if not re.fullmatch(r'[A-Z][A-Z0-9.-]{0,9}',c.ticker) or c.ticker in seen: continue
        event=next((e for e in events if e.headline==c.event),None)
        if not event: continue
        seen.add(c.ticker)
        logging.info("Analyzing stock %s (%s/%s)", c.ticker, len(signals)+1, limit)
        company=research.search(f'{c.company} {c.ticker} Trump {event.headline} company financial impact','finance')
        market=research.search(f'{c.company} {c.ticker} stock market reaction analyst sentiment {event.headline}','finance')
        ev=[x for x in initial if x['id'] in event.sources]+company+market
        ev=list({x['id']:x for x in ev}.values())
        impact=ai.impact(c.model_dump(),ev); sentiment=ai.sentiment(c.model_dump(),market)
        tech=technical.analyze(c.ticker)
        review=ai.review({'candidate':c.model_dump(),'event':event.model_dump(),'impact':impact.model_dump(),'sentiment':sentiment.model_dump(),'evidence':ev,'technical':tech})
        signal=technical_guard(guard(review,event,impact,sentiment,ev),tech)
        signals.append(dict(candidate=c.model_dump(),impact=impact.model_dump(),sentiment=sentiment.model_dump(),signal=signal.model_dump(),technical=tech))
    signals.sort(key=lambda s:(s['signal']['action'] in ('BUY','SELL'),s['signal']['confidence']),reverse=True)
    report=dict(version='2.0',timestamp=now.isoformat(),events=[e.model_dump() for e in events],signals=signals,sources=research.items)
    out=Path('reports'); out.mkdir(exist_ok=True); (out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8'); text=render(report); (out/'report.txt').write_text(text,encoding='utf-8')
    if not args.dry_run: send(text,f'Trump Market Intelligence V2 | {now.date()} | {len(signals)} stocks')
    logging.info('Report created; email %s', 'skipped' if args.dry_run else 'sent')

if __name__=='__main__':
    logging.basicConfig(level=logging.INFO,format='%(levelname)s %(message)s')
    p=argparse.ArgumentParser(); p.add_argument('--dry-run',action='store_true'); args=p.parse_args(); run(args)
