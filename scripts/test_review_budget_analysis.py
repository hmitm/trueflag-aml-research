"""Small deterministic fixtures for tie selection and capture edge cases."""
import numpy as np
import review_budget_lib as lib


def run_tests():
    checks=[]
    def check(scores,ids,K,expected_top,expected_diag,label):
        scores=np.array(scores,dtype=np.float64);ids=np.array(ids);keys=lib.keys_for(ids)
        r,order,m=lib.select(scores,ids,keys,K);d,_,dm=lib.select(scores,ids,keys,K,True)
        assert set(ids[r])==set(expected_top),(label,ids[r],expected_top)
        assert set(ids[d])==set(expected_diag),(label,ids[d],expected_diag)
        assert r.sum()==K and d.sum()<=K and np.array_equal(d,scores>=dm['threshold'])
        if not m['boundary_tie_split']:assert np.array_equal(r,d)
        checks.append(label);return r,d,m,dm
    ids=np.array(['a','b','c','d']);keys=lib.keys_for(ids);tie=sorted(['b','c'],key=lambda i:(lib.keys_for([i])[0],i))
    r,d,m,dm=check([.9,.5,.5,.1],ids,2,['a',tie[0]],['a'],'split boundary fills top K and leaves one diagnostic slot')
    assert m['boundary_tie_split'] and m['boundary_group_size']==2 and m['boundary_group_retained']==1 and dm['unused_budget_slots']==1
    tied=sorted(ids,key=lambda i:(lib.keys_for([i])[0],i));check([.5]*4,ids,2,tied[:2],[],'all scores tied')
    check([.9,.6,.3,.1],ids,2,['a','b'],['a','b'],'no score ties')
    check([.9,.5,.5,.1],ids,0,[],[],'K zero')
    check([.9,.5,.5,.1],ids,4,list(ids),list(ids),'K equals N')
    check([.9,.5,.5,.1],ids,3,['a','b','c'],['a','b','c'],'complete boundary group')
    # A one-ULP difference must not be treated as a tie.
    check([np.nextafter(.5,np.inf),.5],['a','b'],1,['a'],['a'],'exact float equality only')
    # Selection cannot access labels/priority. Alter both while keeping the selection inputs fixed.
    before=lib.select(np.array([.9,.5,.5,.1]),ids,keys,2)[0]
    for y,h in [(np.array([0,1,1,0]),np.array([0,1,0,1],bool)),(np.array([1,0,0,1]),np.array([1,0,1,0],bool))]:
        after=lib.select(np.array([.9,.5,.5,.1]),ids,keys,2)[0];assert np.array_equal(before,after);lib.measures(y,h,after)
    checks.append('label and priority changes cannot change ranking')
    m=lib.measures([0,1,0,1],[False]*4,[True,True,False,False]);assert m['high_priority_sar_capture'] is None and m['high_capture_wilson_low'] is None and m['high_capture_wilson_high'] is None
    assert lib.wilson(0,0)==(None,None)
    z=1.959963984540054
    lo,hi=lib.wilson(0,10);assert abs(lo)<1e-15 and abs(hi-z*z/(10+z*z))<1e-15
    lo,hi=lib.wilson(10,10);assert abs(lo-10/(10+z*z))<1e-15 and abs(hi-1.)<1e-15
    checks.append('zero High positives and zero/all Wilson captures, including zero denominator')
    # Duplicate copies share scores, tie keys and IDs; draw slot is the final key.
    assert lib.rank_order(np.array([.5,.5,.5]),np.array(['a','a','a']),lib.keys_for(['a','a','a']),np.array([2,0,1])).tolist()==[1,2,0]
    checks.append('duplicate bootstrap copies use draw-slot tie order')
    return checks

if __name__=='__main__':
    print('\n'.join(run_tests()))
