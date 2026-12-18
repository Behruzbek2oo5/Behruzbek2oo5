from pathlib import Path
from html import escape,unescape
from datetime import date,timedelta
from urllib.request import Request,urlopen
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import collections,json,os,subprocess,re,xml.etree.ElementTree as ET

owner=os.environ['GITHUB_REPOSITORY_OWNER']
def get(url):
    with urlopen(Request(url,headers={'User-Agent':'GitHub-profile-calendar','Accept-Language':'en-US'}),timeout=12) as res:
        return res.read().decode()

class Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells={}
        self.counts={}
        self.tip=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if 'data-date' in a and 'data-level' in a and 'id' in a:
            self.cells[a['id']]=a['data-date']
        if tag=='tool-tip':
            self.tip=a.get('for')
    def handle_endtag(self,tag):
        if tag=='tool-tip': self.tip=None
    def handle_data(self,val):
        m=re.search(r'(No|[\d,]+)\s+contributions?\b',val,re.I)
        if self.tip and m:
            n=m[1].replace(',','')
            self.counts[self.tip]=int(n) if n.isdigit() else 0
    def daily(self):
        return {day:self.counts[key] for key,day in self.cells.items() if key in self.counts}

def query(q):
    return json.loads(subprocess.check_output(['gh','api','graphql','-f','query={user(login:'+json.dumps(owner)+'){'+q+'}}']))['data']['user']

def activity():
    cal=query('contributionsCollection{contributionCalendar{weeks{contributionDays{date contributionCount}}}}')['contributionsCollection']['contributionCalendar']
    api={d['date']:d['contributionCount'] for w in cal['weeks'] for d in w['contributionDays']}
    if len(api)<360: raise ValueError('Incomplete calendar')
    try:
        parser=Calendar()
        parser.feed(get('https://github.com/users/'+owner+'/contributions'))
        web=parser.daily()
        if len(web)>=360 and abs((date.fromisoformat(max(web))-date.fromisoformat(max(api))).days)<=1:
            if sum(web.values())>=sum(api.values()):
                print('Public calendar',sum(web.values()))
                return web
    except Exception as e: print('Calendar fallback:',type(e).__name__)
    print('GraphQL calendar',sum(api.values()))
    return api

def collect_private():
    """Only aggregate metrics leave this step. Never log URLs, bodies or credentials."""
    from urllib.request import build_opener, HTTPRedirectHandler
    from urllib.parse import quote
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):
            return None
    api=build_opener(NoRedirect())
    token=os.environ.pop('PROFILE_STATS_TOKEN','').strip()
    def read(route):
        req=Request('https://api.github.com/'+route,headers={
            'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json',
            'User-Agent':'profile-metadata'})
        with api.open(req,timeout=20) as response:
            return json.load(response)
    try:
        if not token or read('user')['login'].casefold()!=owner.casefold():
            raise ValueError()
        languages=collections.Counter()
        stars=0
        seen=set()
        for page in range(1,101):
            repos=read(f'user/repos?affiliation=owner&visibility=private&per_page=100&page={page}')
            for repo in repos:
                if not repo['private'] or repo['owner']['login'].casefold()!=owner.casefold() or repo['id'] in seen:
                    continue
                seen.add(repo['id'])
                if repo['fork'] or repo['name'].casefold()==owner.casefold():
                    continue
                stars+=repo['stargazers_count']
                languages.update(read('repos/'+quote(owner,safe='')+'/'+quote(repo['name'],safe='')+'/languages'))
            if len(repos)<100:break
        if not seen:
            print('::warning::No owned private repositories were accessible. Check repository selection.')
        Path(os.environ['RUNNER_TEMP'],'profile-totals.json').write_text(json.dumps([len(seen),stars,languages]))
    except Exception as exc:
        status=getattr(exc,'code',None)
        print('::error::Private statistics unavailable. Check PROFILE_STATS_TOKEN and metadata access.',status if isinstance(status,int) else '')
        raise SystemExit(1) from None

def overview():
    try: user=json.loads(get('https://api.github.com/users/'+owner))
    except Exception:
        user=json.loads(subprocess.check_output(['gh','api','users/'+owner]))
    try:
        profile=get('https://github.com/'+owner)
        anchor=re.search(r'<a\b[^>]*href="/'+re.escape(owner)+r'\?tab=followers"[^>]*>(.*?)</a>',profile,re.I|re.S)
        if anchor:
            visible=' '.join(unescape(re.sub('<[^>]*>', ' ',anchor[1])).split())
            found=re.search(r'([\d,]+)\s+followers?\b',visible,re.I)
            if found:user['followers']=int(found[1].replace(',',''))
    except Exception:pass
    langs=collections.Counter()
    stars=0
    cursor='null'
    while True:
        page=query('repositories(first:100,after:'+cursor+',privacy:PUBLIC,ownerAffiliations:OWNER){pageInfo{hasNextPage endCursor} nodes{name isFork stargazerCount languages(first:100,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}')['repositories']
        for r in page['nodes']:
            if r['isFork'] or r['name'].lower()==owner.lower():continue
            stars+=r['stargazerCount']
            for edge in r['languages']['edges']:langs[edge['node']['name']]+=edge['size']
        if not page['pageInfo']['hasNextPage']:break
        cursor=json.dumps(page['pageInfo']['endCursor'])
    private=0
    if os.getenv('USE_PRIVATE_TOTALS')=='yes':
        private,extra_stars,extra_langs=json.loads(Path(os.environ['RUNNER_TEMP'],'profile-totals.json').read_text())
        langs.update(extra_langs)
        stars+=extra_stars
    return user['public_repos'],stars,user['followers'],langs,private

def save(path,s):
    ET.fromstring(s)
    Path(path).write_text(s)

def badge(name):
    key=name.lower().replace('-','').replace('+','plus').replace('.','dot')
    path=Path('assets/brands/'+key+'.svg')
    if key in ('seaborn','joblib','xgboost','catboost','lightgbm'):
        revised=path.with_name(key+'-original.svg')
        if not revised.exists() and path.exists() and 'data:image/' in path.read_text():
            path.rename(revised)
        path=revised
    if path.exists() and 'data-kind="brand"' in path.read_text():return path
    dev={'cplusplus':'cplusplus','nodedotjs':'nodejs','nextdotjs':'nextjs','vsCode':'vscode','intellijidea':'intellij','sql':'azuresqldatabase','dockercompose':'docker','websockets':'socketio','scikitlearn':'scikitlearn','jwt':'jwt','css3':'css3'}
    slug=dev.get(key,key)
    simple={'cuda':'nvidia','geminiapi':'googlegemini','claudecode':'claude','colab':'googlecolab','jwt':'jsonwebtokens','openaiapi':'openai','deepseekapi':'deepseek','huggingface':'huggingface','bash':'gnubash','css3':'css','websockets':'socketdotio'}
    bg='#202939'
    if key in 'openaiapi github nextdotjs pandas numpy scikitlearn matplotlib jupyter bash linux huggingface langchain ollama cursor webSockets opencv scipy'.lower().split():bg='#f4f6fb'
    primary={'openaiapi':'#10a37f','langchain':'#1c3c3c','ollama':'#111','cuda':'#76b900','claudecode':'#d97757','cursor':'#111','huggingface':'#ffcd40','scipy':'#0969da','seaborn':'#71afc1','colab':'#f9ab00','deepseekapi':'#4d6bfe','geminiapi':'#669df6','jwt':'#ee3ef5','kaggle':'#20beff','websockets':'#171717','css3':'#663399'}
    lobes={'geminiapi':'gemini-color','deepseekapi':'deepseek-color','openaiapi':'openai','claudecode':'claude-color','huggingface':'huggingface-color','ollama':'ollama','cursor':'cursor','langchain':'langchain-color'}
    urls=[]
    official={
        'seaborn':'https://raw.githubusercontent.com/mwaskom/seaborn/master/doc/_static/logo-mark-darkbg.png',
        'joblib':'https://raw.githubusercontent.com/joblib/joblib/main/doc/_static/joblib_logo.svg',
        'xgboost':'https://xgboost.ai/images/logo/xgboost-logo-trimmed.png',
        'catboost':'https://storage.mds.yandex.net/get-devtools-opensource/250854/catboost-logo.png',
        'lightgbm':'https://raw.githubusercontent.com/lightgbm-org/LightGBM/master/docs/logo/LightGBM_logo_black_text_medium.png'}
    if key in official:
        import base64
        try:
            url=official[key]
            with urlopen(url,timeout=12) as resp: raw=resp.read(1500000)
            mime='png'
            if url.endswith('svg'):
                if not ET.fromstring(raw).tag.endswith('svg'):raise ValueError()
                mime='svg+xml'
            elif not raw.startswith(bytes.fromhex('89504e470d0a1a0a')):raise ValueError()
            bg='#202939' if key=='seaborn' else '#fff'
            encoded=base64.b64encode(raw).decode()
            save(path,f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" data-kind="brand" viewBox="0 0 64 64" width="64" height="64"><title>{escape(name)}</title><rect width="64" height="64" rx="14" fill="{bg}"/><image x="4" y="4" width="56" height="56" xlink:href="data:image/{mime};base64,{encoded}"/></svg>')
            return path
        except Exception as err:print(key,type(err).__name__)
    if key in lobes:
        urls.append('https://cdn.jsdelivr.net/npm/@lobehub/icons-static-svg@latest/icons/'+lobes[key]+'.svg')
    urls.append(f'https://cdn.jsdelivr.net/gh/devicons/devicon@v2.17.0/icons/{slug}/{slug}-original.svg')
    urls.append('https://cdn.jsdelivr.net/npm/simple-icons@v13/icons/'+simple.get(key,key)+'.svg')
    color=primary.get(key,'#70d5ee')
    kind='custom'
    for url in urls:
        try:
            raw=get(url)
            root=ET.fromstring(raw)
            if not root.tag.endswith('svg') or not root.get('viewBox'):continue
            if re.search(r'<(?:script|foreignObject|image|style)\b|\bon\w+\s*=|href\s*=\s*["\x27](?!#)',raw,re.I):continue
            if 'simple-icons' in url:root.set('fill',color)
            root.attrib.update(x='9',y='9',width='46',height='46')
            ET.register_namespace('','http://www.w3.org/2000/svg')
            art=ET.tostring(root,encoding='unicode').replace('currentColor','#111' if bg=='#f4f6fb' else '#fff')
            kind='brand'
            break
        except Exception:continue
    if kind=='custom':
        art='<path d="M12 45L25 24 37 36 52 16" fill="none" stroke="'+color+'" stroke-width="4"/>'+''.join(f'<circle cx="{x}" cy="{y}" r="5" fill="{color}"/>' for x,y in [(12,45),(25,24),(37,36),(52,16)])
        art={
        'ratelimiting':'<path d="M10 42a22 22 0 0 1 44 0" fill="none" stroke="#ffa55f" stroke-width="6"/><path stroke="#fff" stroke-width="4" d="M32 42l11-18"/><circle cx="32" cy="42" r="5" fill="#fff"/>',
        'catboost':'<path fill="#fcda32" d="M10 15l15 9h14l15-9-4 29-18 10-18-10z"/><path stroke="#162234" stroke-width="4" d="M20 32l7 4m10 0 7-4"/>',
        'lightgbm':'<path stroke="#a1db74" stroke-width="4" fill="none" d="M32 12v15H15v21m17-21h17v21M32 27v21"/>'+''.join(f'<circle cx="{x}" cy="48" r="6" fill="#7ece80"/>' for x in (15,32,49)),
        'joblib':'<path stroke="#ffa44f" stroke-width="5" fill="none" d="M10 20h44v30H10zM23 20V10h18v10M10 33h44M32 29v10"/>',
        'seaborn':''.join(f'<path fill="none" stroke="{c}" stroke-width="4" d="M8 {y}q12-16 24 0t24 0"/>' for y,c in [(22,'#9de2d9'),(32,'#60aec2'),(42,'#6691cd')])
        }.get(key,art)
    save(path,f'<svg xmlns="http://www.w3.org/2000/svg" data-kind="{kind}" viewBox="0 0 64 64" width="64" height="64"><title>{escape(name)}</title><rect width="64" height="64" rx="14" fill="{bg}"/>{art}</svg>')
    return path

def stack():
    Path('assets/brands').mkdir(exist_ok=True)
    out=''
    with ThreadPoolExecutor(7) as pool:
        for title,line in json.loads(Path('technologies.json').read_text()).items():
            names=line.split()
            out+='\n<h3 align="center">'+escape(title)+'</h3>\n<p align="center">\n'
            labels=[]
            for n,path in zip(names,pool.map(badge,names)):
                label=n.replace('-',' ') if n!='Scikit-learn' else n
                labels.append(label)
                out+=f'  <img src="{path}" height="52" width="52" title="{label}" alt="{label}"> &nbsp;\n'
            out+='<br><sub>'+' · '.join(labels)+'</sub>\n'
            out+='</p>\n'
    return out
def graphs(daily,info,mode):
    public,stars,followers,langs,private=info
    dark=mode=='dark'
    bg,card,fg,muted,ac,palette=('#10151f','#1a2232','#f1f5fc','#b0bfd3','#99bbff',['#222c3b','#184e46','#218462','#41c58a','#9bf3ba']) if dark else ('#f5f7fd','#ffffff','#172038','#485b78','#3557b5',['#e2e8f0','#aeebca','#63d297','#23985e','#066543'])
    css="""<style>@keyframes up{from{opacity:.25;transform:translateY(4px)}to{opacity:1;transform:translateY(0)}}@keyframes breathe{50%{opacity:.58}}@keyframes grow{from{transform:scaleX(.02)}to{transform:scaleX(1)}}.bar{transform-origin:28px 0;animation:grow 1.1s ease-out}.card{animation:up .65s both}.hot{animation:breathe 3s ease-in-out infinite}@media(prefers-reduced-motion:reduce){*{animation:none!important}.moving{display:none}}</style>"""
    def canvas(h):
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 {h}" width="1080" height="{h}" font-family="DejaVu Sans,sans-serif" fill="{fg}">{css}<rect width="1080" height="{h}" rx="20" fill="{bg}"/>'
    def text(x,y,t,size=16,col=fg,anchor='start'):
        return f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" fill="{col}">{escape(str(t))}</text>'
    dates=sorted(daily)
    streak=best=0
    for k in dates if daily[dates[-1]] else dates[:-1]:
        streak=streak+1 if daily[k] else 0
        best=max(best,streak)
    from datetime import datetime,timezone
    updated=datetime.now(timezone(timedelta(hours=5))).strftime('%d %b %Y · %H:%M UZT')
    s=canvas(602)+text(28,47,'GitHub Stats',32,fg)+text(28,76,'@'+owner+(f'    /    {public} public  +  {private} private' if private else ''),19,muted)+text(1050,48,'Updated '+updated,17,muted,'end')
    accents=[ac,'#fcd28a','#c2adff','#7ae4af','#a5bbff'] if dark else [ac,'#88520b','#6444ad','#086844',ac]
    for j,(label,v) in enumerate(zip(['TOTAL REPOS' if private else 'PUBLIC REPOS','TOTAL STARS','PUBLIC FOLLOWERS','CONTRIBUTIONS','CURRENT STREAK'],[public+private,stars,followers,sum(daily.values()),str(streak)+' d'])):
        x=28+207*j
        s+=f'<g class="card" style="animation-delay:{j*.08}s"><rect x="{x}" y="99" width="195" height="96" rx="12" fill="{card}"/><rect x="{x}" y="113" width="4" height="68" rx="2" fill="{accents[j]}"/>'+text(x+15,129,label,15,muted)+text(x+15,173,v,33,accents[j])+'</g>'
    s+=text(28,235,'Top languages',22,fg)+text(1050,235,'Public + private · by source bytes' if private else 'Public source repositories · by bytes',16,muted,'end')
    colors={'TypeScript':'#759fff','Python':'#b29afa','JavaScript':'#f8ce77','Dart':'#5ad7bb','HTML':'#ff998a','Jupyter Notebook':'#f2a6d5','CSS':'#91d8fc','Vue':'#a7dd8c','Other':'#909cb2'}
    groups=langs.most_common(8)
    if len(langs)>8:groups.append(('Other',sum(langs.values())-sum(n for _,n in groups)))
    x=28
    bar='<defs><clipPath id="track"><rect x="28" y="252" width="1024" height="14" rx="7"/></clipPath></defs><g class="bar" clip-path="url(#track)">'
    for j,(lang,n) in enumerate(groups):
        pct=n/sum(langs.values())
        width=1024*pct
        col=colors.get(lang,'#999aaa')
        bar+=f'<rect x="{x}" y="252" width="{width}" height="14" fill="{col}"/>'
        xx=34+342*(j%3)
        yy=298+24*(j//3)
        s+=f'<circle cx="{xx}" cy="{yy-5}" r="6" fill="{col}"/>'+text(xx+15,yy,f'{lang}  {pct:.1%}',16)
        x+=width
    s+=bar+'</g>'
    start=date.fromisoformat(dates[0])
    start-=timedelta(days=(start.weekday()+1)%7)
    step=1024/(((date.fromisoformat(dates[-1])-start).days//7)+1)
    labels=''
    targets=[]
    cells=[]
    last=-60
    for k in dates:
        day=date.fromisoformat(k)
        week,row=divmod((day-start).days,7)
        x=round(28+week*step,2)
        y=69+row*19
        if day.day==1 and x-last>49 and x<1018:
            labels+=text(x,57,day.strftime('%b'),15,muted)
            last=x
        n=daily[k]
        level=sum(n>=a for a in [1,3,6,10])
        edge=f' stroke="{ac}" stroke-width="2"' if k==dates[-1] else ''
        tile=f'<rect x="{x}" y="{y}" width="16" height="16" rx="3" fill="{palette[level]}"{edge}><title>{k} · {n}</title></rect>'
        cells.append((tile,week,n,x,y))
        if n:targets.append((x+8,y+8))
    legend=text(815,230,'Less',15,muted)+text(1012,230,'More',15,muted)
    for j,col in enumerate(palette):legend+=f'<rect x="{863+j*28}" y="217" width="19" height="14" rx="3" fill="{col}"/>'
    s+='<g transform="translate(0 357)">'+text(28,24,'Contribution activity',22,fg)+text(1050,24,f'Longest streak · {best} d',17,muted,'end')+labels
    for tile,w,n,x,y in cells:
        cls='hot' if n and n>=max(daily.values())*.75 else ''
        s+=f'<g style="animation:up .42s {w*.025}s both"><g class="{cls}">{tile}</g></g>'
    s+=legend+text(28,230,f'{len(targets)} active days    /    {dates[0]} – {dates[-1]}',16,muted)+'</g>'
    save('assets/dashboard-'+mode+'.svg',s+'</svg>')
    snake=canvas(222)+text(28,29,'Contribution snake',22,fg)+labels
    points=[(12,77)]
    times={}
    for x,y in targets+[(1066,191)]:
        px,py=points[-1]
        while x-px>1:
            px=min(px+step,x)
            points.append((round(px,2),py))
        while py!=y:
            py+=19 if py<y else -19
            points.append((x,py))
        times[x,y]=len(points)-1
    points.extend([points[-1]]*10)
    duration=max(16,len(points)*.115)
    for tile,w,n,x,y in cells:
        snake+=tile
        if n:
            at=times[x+8,y+8]/(len(points)-1)
            snake+=f'<rect class="moving" x="{x}" y="{y}" width="16" height="16" rx="3" fill="{palette[0]}" opacity="0"><animate attributeName="opacity" dur="{duration}s" values="0;0;1;1;0" keyTimes="0;{at};{at+.002};0.999;1" repeatCount="indefinite"/></rect>'
    snake+='<g class="moving">'
    for j in reversed(range(6)):
        coords=';'.join(f'{x} {y}' for x,y in ([points[0]]*j+points[:len(points)-j]))
        eyes='<circle cx="3" cy="-3" r="1.7" fill="#132033"/><circle cx="3" cy="3" r="1.7" fill="#132033"/>' if not j else ''
        snake+=f'<g opacity="{1-j*.12}"><rect x="-8" y="-8" width="16" height="16" rx="5" fill="{accents[2] if j else fg}"/>{eyes}<animateTransform attributeName="transform" type="translate" values="{coords}" dur="{duration}s" repeatCount="indefinite"/></g>'
    save('assets/snake-'+mode+'.svg',snake+'</g></svg>')

def run():
    daily=activity()
    info=overview()
    for mode in ['dark','light']:graphs(daily,info,mode)
    md=picture('','Behruzbek Mashiripov · AI & Software Engineering')+'\n## Tech Stack\n'+stack()
    md+='\n---\n\n'
    for key,alt in [('dashboard','GitHub stats, languages and contribution activity'),('snake','Animated contribution calendar')]:
        import hashlib
        names=[Path('assets',key+'-'+m+'.svg') for m in ('dark','light')]
        sig=hashlib.sha256(b''.join(p.read_bytes() for p in names)).hexdigest()[:12]
        prefix='live/'+key+'-'+sig+'-'
        folder=Path('assets/live')
        folder.mkdir(exist_ok=True)
        previous=Path('README.md').read_text() if Path('README.md').exists() else ''
        for p,m in zip(names,('dark','light')):
            p.replace(Path('assets',prefix+m+'.svg'))
        for p in folder.glob(key+'-*.svg'):
            if sig not in p.name and p.name not in previous and re.fullmatch(key+r'-[0-9a-f]{12}-(dark|light)\.svg',p.name):
                p.unlink()
        md+=picture(prefix,alt)+'\n'
    md+=f'---\n\n[LinkedIn](https://www.linkedin.com/in/mashiripov-behruzbek/) · [GitHub](https://github.com/{owner})\n'
    Path('README.md').write_text(md)

def picture(file,alt):
 return f'<picture>\n  <source media="(prefers-color-scheme: dark)" srcset="assets/{file}dark.svg">\n  <img width="100%" src="assets/{file}light.svg" alt="{alt}">\n</picture>\n'

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--private']:collect_private()
    else:run()
