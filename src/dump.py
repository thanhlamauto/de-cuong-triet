import sys, re, json, xml.etree.ElementTree as ET
W='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
root=ET.parse(sys.argv[1]).getroot()
body=root.find(W+'body')
out=[]
def para(p):
    ppr=p.find(W+'pPr'); style=''; num=None; jc=''
    if ppr is not None:
        s=ppr.find(W+'pStyle'); style=s.get(W+'val') if s is not None else ''
        n=ppr.find(W+'numPr')
        if n is not None:
            il=n.find(W+'ilvl'); ni=n.find(W+'numId')
            num=(ni.get(W+'val') if ni is not None else None, il.get(W+'val') if il is not None else '0')
        j=ppr.find(W+'jc'); jc=j.get(W+'val') if j is not None else ''
    runs=[]
    for r in p.iter(W+'r'):
        rpr=r.find(W+'rPr'); b=i=u=False
        if rpr is not None:
            bb=rpr.find(W+'b'); b= bb is not None and bb.get(W+'val') not in ('0','false')
            ii=rpr.find(W+'i'); i= ii is not None and ii.get(W+'val') not in ('0','false')
            uu=rpr.find(W+'u'); u= uu is not None and uu.get(W+'val') not in ('none',)
        t=''.join((x.text or '') if x.tag==W+'t' else ('\t' if x.tag==W+'tab' else ('\n' if x.tag==W+'br' else '')) for x in r)
        if t: runs.append([t,b,i,u])
    return {'k':'p','style':style,'num':num,'jc':jc,'runs':runs}
for el in body:
    if el.tag==W+'p': out.append(para(el))
    elif el.tag==W+'tbl':
        rows=[]
        for tr in el.findall(W+'tr'):
            rows.append([[para(p) for p in tc.findall(W+'p')] for tc in tr.findall(W+'tc')])
        out.append({'k':'tbl','rows':rows})
json.dump(out,open(sys.argv[2],'w'),ensure_ascii=False)
