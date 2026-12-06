"""User-approved simplified model; controlled deployment and validation pending."""
from math import isfinite
WEIGHTS=dict(F=30,M=25,S=20,D=7.5,T=3.75,R=3.75,V=10)
def clip(x): return max(0,min(100,x))
def form(results):
    if len(results)!=5 or any(x not in 'WDL' for x in results): raise ValueError('Five oldest-to-newest results required')
    def fn(r): return 100*sum({'W':3,'D':1,'L':0}[x] for x in r)/(3*len(r))
    f5,f3=fn(results),fn(results[-3:]); return .375*f5+.625*f3,f3-f5

def recovery_index(days):
    if days is None: return None
    if not isinstance(days,int) or days<0: raise ValueError('Nonnegative calendar days required')
    return min(100,max(0,(days-2)*25))

def rotation_pressure(days, important):
    if days is None or important is None: return None
    if not isinstance(days,int) or days<0 or not isinstance(important,bool): raise ValueError('Invalid fixture calendar input')
    return max(0,min(100,(6-days)*25)) if important else 0

def components(a,b):
    a,b=dict(a),dict(b)
    for team in (a,b):
        if 'recovery_days' in team: team['recovery_index']=recovery_index(team['recovery_days'])
        if 'next_fixture_days' in team: team['rotation_pressure']=rotation_pressure(team['next_fixture_days'],team.get('next_fixture_important'))
    out={}
    if a.get('results') is not None and b.get('results') is not None:
        f,m=form(a['results']); g,n=form(b['results']); out.update(F=clip(50+(f-g)/2),M=clip(50+m-n))
    for key,field,factor in [('S','gd_per_game',20),('D','defensive_improvement',20),('T','recovery_index',.5),('R','rotation_pressure',-.5),('V','venue_ppg',50/3)]:
        x,y=a.get(field),b.get(field)
        if x is not None and y is not None:
            if not all(isfinite(v) for v in (x,y)): raise ValueError(field)
            out[key]=clip(50+factor*(x-y))
    return out

def score(c,rapid=None):
    if any(k not in WEIGHTS or not isfinite(v) or not 0<=v<=100 for k,v in c.items()): raise ValueError('Invalid component')
    coverage=sum(WEIGHTS[k] for k in c)
    # Provisional threshold recovered from discussion; requires master verification.
    valid=coverage>=60 and len(c)>=3
    return dict(status=('shadow_full' if coverage==100 else 'shadow_weighted') if valid else 'rapid_retained',coverage=coverage,components=c,missing=[k for k in WEIGHTS if k not in c],home=sum(WEIGHTS[k]*v for k,v in c.items())/coverage if valid else None,rapid=rapid)

if __name__=='__main__':
    import unittest
    class Tests(unittest.TestCase):
        def test_recovery(self):
            self.assertEqual([recovery_index(i) for i in range(8)],[0,0,0,25,50,75,100,100])
            self.assertIsNone(recovery_index(None))
        def test_rotation(self):
            self.assertEqual([rotation_pressure(i,True) for i in range(8)],[100,100,100,75,50,25,0,0])
            self.assertEqual(rotation_pressure(2,False),0)
            self.assertIsNone(rotation_pressure(None,True))
            self.assertIsNone(rotation_pressure(2,None))
        def test_calendar_components(self):
            self.assertEqual(components(dict(recovery_days=6,next_fixture_days=2,next_fixture_important=True),dict(recovery_days=2,next_fixture_days=6,next_fixture_important=True)),dict(T=100,R=0))
        def test_full(self): self.assertEqual(score(dict.fromkeys(WEIGHTS,70))['home'],70)
        def test_weighted(self): self.assertAlmostEqual(score(dict(F=70,M=60,S=80))['home'],70-5/7.5)
        def test_missing(self): self.assertEqual(score(dict(F=90),69.86)['status'],'rapid_retained')
        def test_complement(self):
            a=dict(results='WLWWW',gd_per_game=.625,defensive_improvement=.35,venue_ppg=2.4); b=dict(results='LDWWD',gd_per_game=.25,defensive_improvement=.25,venue_ppg=1.4)
            x,y=score(components(a,b)),score(components(b,a)); self.assertAlmostEqual(x['home']+y['home'],100); print('\nRiver shadow:',x)
    unittest.main()
