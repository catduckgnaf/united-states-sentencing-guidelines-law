import re, sys, html as H
from html.parser import HTMLParser

BLOCK = {'p','div','br','li','tr','table','h1','h2','h3','h4','h5','h6','ul','ol','blockquote'}

class P(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.buf=[]; self.lines=[]; self.skip=0; self.depth=0; self.in_body=False
        self.popups=[]  # (label, [notes])
        self.cur=None; self.pop_depth=None; self.span_cls=[]
        self.bodydepth=None; self.stack=[]
    def flush(self):
        t=''.join(self.buf).replace('\xa0',' '); self.buf=[]
        t=re.sub(r'[ \t]+',' ',t).strip()
        t=re.sub(r'(?:\s*\|\s*)+$','',t)  # empty trailing cells
        t=re.sub(r'(?:\s*\|\s*){2,}',' | ',t)  # runs of empty cells
        if t and t != '|': self.lines.append(('T',t))
    def handle_starttag(self,tag,attrs):
        a=dict(attrs); cls=a.get('class','') or ''
        self.stack.append((tag,cls))
        if self.pop_depth is None and tag=='div' and 'popup-element' in cls.split() :
            self.flush(); self.pop_depth=len(self.stack); self.cur={'label':None,'notes':[]}; return
        if self.pop_depth is not None:
            if tag=='img' and self.cur['label'] is None: self.cur['label']=a.get('alt')
            if tag=='span' and 'date-custom' in cls: self.cur['notes'].append(['',''])
            return
        if not self.in_body:
            if 'field--name-body' in cls: self.in_body=True; self.bodydepth=len(self.stack)
            return
        if tag=='br': self.flush()
        elif tag in BLOCK: self.flush()
        elif tag in ('td','th') and ''.join(self.buf).strip():
            self.buf.append(' | ')  # a table cell: keep the cells of a row apart (the loss and sentencing tables)
        if tag=='a' and 'ck-anchor' in cls: self.lines.append(('A',a.get('id','')))
    def handle_endtag(self,tag):
        if self.stack and self.stack[-1][0]==tag:
            if self.pop_depth is not None and len(self.stack)==self.pop_depth:
                self.popups.append(self.cur); self.lines.append(('P',len(self.popups)-1)); self.cur=None; self.pop_depth=None
            elif self.pop_depth is None and self.in_body:
                if len(self.stack)==self.bodydepth: self.flush(); self.in_body=False
                elif tag in BLOCK: self.flush()
            self.stack.pop()
        else:
            # tolerate mismatches
            for i in range(len(self.stack)-1,-1,-1):
                if self.stack[i][0]==tag:
                    del self.stack[i:]; break
    def handle_data(self,d):
        if self.pop_depth is not None:
            if self.cur['notes'] and self.stack and self.stack[-1][0]=='span' and 'date-custom' in self.stack[-1][1]:
                self.cur['notes'][-1][0]+=d
            elif self.cur['notes'] and self.stack and self.stack[-1][0]=='a':
                self.cur['notes'][-1][1]+=d
            return
        if self.in_body: self.buf.append(d)

def parse(path):
    p=P(); p.feed(open(path,encoding='utf-8',errors='replace').read()); p.flush()
    return p.lines,p.popups
if __name__=='__main__':
    lines,pops=parse(sys.argv[1])
    a=int(sys.argv[2]); b=int(sys.argv[3])
    print(len(lines),len(pops))
    for i,(k,v) in enumerate(lines[a:b],a): print(i,k,(v if k!='T' else v[:170]))
    print(pops[:2])
