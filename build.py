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
    return user['public_repos'],stars,user['followers'],langs

def save(path,s):
    ET.fromstring(s)
    Path(path).write_text(s)

def badge(name):
    key=name.lower().replace('-','').replace('+','plus').replace('.','dot').replace('!','').replace('_','')
    label={'Scikit-learn':'Scikit-learn','Pop!_OS':'Pop!_OS','Rate-Limiting':'Rate limiting'}.get(name,name.replace('-',' '))
    path=Path('assets/icons/'+key+'.svg')
    if path.exists() and 'data-logo="yes"' in path.read_text():return path
    slug={'cuda':'nvidia','openaiapi':'openai','geminiapi':'googlegemini','deepseekapi':'deepseek','colab':'googlecolab','vscode':'visualstudiocode','claudecode':'claude','dockercompose':'docker','dartfrog':'dart','java':'openjdk','jwt':'jsonwebtokens','sql':'sqlite','bash':'gnubash','html5':'html5','css3':'css','ubuntu':'ubuntu','websockets':'socketdotio'}.get(key,key)
    color='#7dd3fc'
    mark=f'<text x="21" y="25" text-anchor="middle" font-size="14" font-weight="bold" fill="{color}">{escape(label[:2].upper())}</text>'
    ok='no'
    try:
        raw=get('https://cdn.jsdelivr.net/npm/simple-icons@v13/icons/'+slug+'.svg')
        p=ET.fromstring(raw).find('{http://www.w3.org/2000/svg}path').attrib['d']
        mark=f'<path transform="translate(10 8)" fill="{color}" d="{escape(p)}"/>'
        ok='yes'
    except Exception:pass
    width=50+len(label)*9
    save(path,f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="40" data-logo="{ok}" font-family="DejaVu Sans,sans-serif"><rect width="100%" height="100%" rx="9" fill="#132239"/>{mark}<text x="42" y="25" font-size="14" fill="#edf5ff">{escape(label)}</text></svg>')
    return path

def stack():
    Path('assets/icons').mkdir(exist_ok=True)
    out=''
    with ThreadPoolExecutor(6) as pool:
        for title,line in json.loads(Path('technologies.json').read_text()).items():
            names=[n for n in line.split() if not (title=='Backend & APIs' and n in ('Django','REST'))]
            out+='\n<h3 align="center">'+escape(title)+'</h3>\n<p align="center">\n'
            for n,path in zip(names,pool.map(badge,names)):
                out+=f'  <img src="{path}" height="34" alt="{escape(n)}">\n'
            out+='</p>\n'
    return out

def graphs(daily,info,mode):
    public,stars,followers,langs=info
    dark=mode=='dark'
    bg,fg,ac,palette=('#0d1728','#e3efff','#59e1ee',['#1b2a41','#135266','#138097','#26b8ba','#88f6df']) if dark else ('#f0f6fc','#142338','#006780',['#dae5f0','#98e5dc','#4cc8c3','#0a9394','#005a68'])
    def canvas(h):
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 {h}" font-family="DejaVu Sans,sans-serif" fill="{fg}"><rect width="960" height="{h}" rx="18" fill="{bg}"/>'
    def text(x,y,t,size=16,col=fg):
        return f'<text x="{x}" y="{y}" font-size="{size}" fill="{col}">{escape(str(t))}</text>'
    dates=sorted(daily)
    streak=best=0
    for k in dates if daily[dates[-1]] else dates[:-1]:
        streak=streak+1 if daily[k] else 0
        best=max(best,streak)
    s=canvas(178)
    for j,(label,v) in enumerate(zip(['Public repos','Stars','Public followers','Contributions','Streak (d)','Best (d)'],[public,stars,followers,sum(daily.values()),streak,best])):
        s+=text(24+j*154,36,label,15)+text(24+j*154,75,v,31,ac)
    x=24
    for j,(lang,n) in enumerate(langs.most_common(5)):
        pct=n/sum(langs.values())
        width=912*pct
        color=[ac,'#9384e5','#24b588','#efa440','#d77385'][j]
        s+=f'<rect x="{x}" y="97" width="{width}" height="9" fill="{color}"/>'+text(24+182*j,132,lang[:12]+f' {pct:.1%}',14)
        x+=width
    s+=text(24,160,'Top languages by bytes · public, non-fork repositories excluding this profile',14)
    save('assets/stats-'+mode+'.svg',s+'</svg>')
    start=date.fromisoformat(dates[0])
    start-=timedelta(days=(start.weekday()+1)%7)
    step=886/(((date.fromisoformat(dates[-1])-start).days//7)+1)
    cells=''
    labels=''
    last=-60
    targets=[]
    for k in dates:
        day=date.fromisoformat(k)
        week,row=divmod((day-start).days,7)
        x=round(52+week*step,2)
        y=75+row*17
        if day.day==1 and x-last>48 and x<920:
            labels+=text(x,62,day.strftime('%b'),14)
            last=x
        n=daily[k]
        level=sum(n>=a for a in [1,3,6,10])
        cells+=f'<rect x="{x}" y="{y}" width="14" height="14" rx="3" fill="{palette[level]}"><title>{k} · {n}</title></rect>'
        if n:targets.append((x+7,y+7))
    for i,d in [(1,'Mo'),(3,'We'),(5,'Fr')]:labels+=text(15,87+17*i,d,13)
    legend=text(670,219,'Less',14)+text(875,219,'More',14)
    for j,col in enumerate(palette):legend+=f'<rect x="{717+j*28}" y="206" width="20" height="14" rx="3" fill="{col}"/>'
    heat=canvas(236)+text(20,32,'CONTRIBUTION ACTIVITY',19,ac)+text(551,32,f'{sum(daily.values())} contributions · {dates[0]} – {dates[-1]}',15)+labels+cells+legend+text(20,219,f'{len(targets)} active days',15)
    save('assets/activity-'+mode+'.svg',heat+'</svg>')
    snake=canvas(213)+text(20,34,'CONTRIBUTION SNAKE',18,ac)+labels+cells
    points=[(32,82)]
    for x,y in targets+[(945,184)]:
        px,py=points[-1]
        while abs(x-px)>1:
            px=min(px+step,x)
            points.append((round(px,2),py))
        while py!=y:
            py+=17 if py<y else -17
            points.append((x,py))
    duration=max(14,len(points)*.11)
    coords=';'.join(f'{x} {y}' for x,y in points)
    snake+='<style>@media(prefers-reduced-motion:reduce){.moving{display:none}}</style><g class="moving">'
    for j in reversed(range(6)):
        snake+=f'<rect x="-7" y="-7" width="14" height="14" rx="5" fill="{ac if j else fg}" opacity="{1-j*.12}"><animateTransform attributeName="transform" type="translate" values="{coords}" dur="{duration}s" begin="{j*duration/len(points)}s" repeatCount="indefinite"/></rect>'
    save('assets/snake-'+mode+'.svg',snake+'</g></svg>')

def run():
    daily=activity()
    info=overview()
    for mode in ['dark','light']:graphs(daily,info,mode)
    md=picture('','Behruzbek Mashiripov · AI & Software Engineering')+'\n## Tech Stack\n'+stack()
    md+='\n## GitHub activity\n\n'
    for key,alt in [('stats','Public GitHub statistics'),('activity','Daily contributions, past year'),('snake','Animated contribution calendar')]:
        md+=picture(key+'-',alt)+'\n'
    md+=f'---\n\n[LinkedIn](https://www.linkedin.com/in/mashiripov-behruzbek/) · [GitHub](https://github.com/{owner})\n'
    Path('README.md').write_text(md)

def picture(file,alt):
 return f'<picture>\n  <source media="(prefers-color-scheme: dark)" srcset="assets/{file}dark.svg">\n  <img width="100%" src="assets/{file}light.svg" alt="{alt}">\n</picture>\n'

if __name__=='__main__':run()
