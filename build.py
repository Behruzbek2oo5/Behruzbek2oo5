from pathlib import Path
from urllib.parse import quote
from html import escape
import json,os,subprocess,collections
def picture(file,alt):
 return f'<picture>\n  <source media="(prefers-color-scheme: dark)" srcset="assets/{file}dark.svg">\n  <img width="100%" src="assets/{file}light.svg" alt="{alt}">\n</picture>\n'
md=picture('','Behruzbek Mashiripov · AI & Software Engineering')+'\n## Tech Stack\n'
logos={'CUDA':'nvidia','OpenAI-API':'openai','Gemini-API':'googlegemini','DeepSeek-API':'deepseek','Colab':'googlecolab','C++':'cplusplus','VS-Code':'visualstudiocode','Claude-Code':'claude','Pop!_OS':'popos','Docker-Compose':'docker','Dart-Frog':'dart','Node.js':'nodedotjs','Next.js':'nextdotjs','JWT':'jsonwebtokens'}
for i,(group,names) in enumerate(json.load(open('technologies.json')).items()):
 color=['A99BFF','51DCE5','51DAB2'][min(2,i//4)]
 md+='\n<h3 align="center">'+escape(group)+'</h3>\n<p align="center">\n'
 for name in names.split():
  logo=logos.get(name,name.lower().replace('-',''))
  label=name.replace('-',' ')
  url='https://img.shields.io/badge/'+quote(label.replace('_','__'))+'-152036?style=for-the-badge&amp;logo='+logo+'&amp;logoColor='+color
  md+=f'  <img alt="{label}" src="{url}" height="29">\n'
 md+='</p>\n'
if os.getenv('GH_TOKEN'):
 def query(q):
  return json.loads(subprocess.check_output(['gh','api','graphql','-f','query='+q]))['data']['user']
 owner=os.environ['GITHUB_REPOSITORY_OWNER']
 data=query('{user(login:"'+owner+'"){followers{totalCount} contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}}}')
 cal=data['contributionsCollection']['contributionCalendar']
 days=[v['contributionCount'] for w in cal['weeks'] for v in w['contributionDays']]
 streak=longest=0
 for v in days[:-1] if days[-1]==0 else days:
  streak=streak+1 if v else 0
  longest=max(longest,streak)
 langs=collections.Counter()
 stars=count=0
 cursor='null'
 while True:
  repos=query('{user(login:"'+owner+'"){repositories(first:100,after:'+cursor+',privacy:PUBLIC,ownerAffiliations:OWNER){pageInfo{hasNextPage endCursor} nodes{name isFork stargazerCount languages(first:20,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}}}')['repositories']
  for repo in repos['nodes']:
   count+=1
   if repo['isFork'] or repo['name'].lower()==owner.lower():continue
   stars+=repo['stargazerCount']
   for e in repo['languages']['edges']:langs[e['node']['name']]+=e['size']
  if not repos['pageInfo']['hasNextPage']:break
  cursor=json.dumps(repos['pageInfo']['endCursor'])
 for mode,bg,fg,ac in [('dark','#091327','#eef6ff','#52e8ef'),('light','#edf5ff','#122037','#006b77')]:
  s=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 206" font-family="sans-serif" fill="{fg}"><rect width="960" height="206" rx="16" fill="{bg}"/>'
  for j,(label,num) in enumerate(zip(['Public repos','Stars','Followers','Contributions','Streak','Best streak'],[count,stars,data['followers']['totalCount'],cal['totalContributions'],streak,longest])):
   s+=f'<text x="{28+153*j}" y="40" font-size="17">{label}</text><text x="{28+153*j}" y="80" fill="{ac}" font-size="31" font-weight="bold">{num}</text>'
  x=28
  for j,(lang,n) in enumerate(langs.most_common(5)):
   pct=n/sum(langs.values())
   width=904*pct
   col=[ac,'#9584ea','#23b58e','#f9a653','#e77492'][j]
   s+=f'<rect x="{x}" y="107" width="{width}" height="10" fill="{col}"/><text x="{28+182*j}" y="146" font-size="16">{escape(lang)} {pct:.1%}</text>'
   x+=width
  s+='<text x="28" y="184" font-size="15">Activity · past year   /   Streaks in days   /   Languages by bytes · top five, excluding forks and profile</text></svg>'
  Path('assets/stats-'+mode+'.svg').write_text(s)
if Path('assets/stats-dark.svg').exists():md+='\n## GitHub activity\n\n'+picture('stats-','GitHub activity and language usage')
if Path('assets/snake-dark.svg').exists():md+='\n'+picture('snake-','Animated contribution calendar')
md+='\n---\n\n[LinkedIn](https://www.linkedin.com/in/mashiripov-behruzbek/) · [GitHub](https://github.com/'+os.getenv('GITHUB_REPOSITORY_OWNER','Behruzbek2oo5')+')\n'
Path('README.md').write_text(md)
