"""Small, bounded interpreter for arithmetic in Session bindings. No Lua runtime."""
import math, operator, re

def clamp(x, lo=0., hi=1.):
    return min(hi,max(lo,x))

FUN={'clamp':clamp,'min':min,'max':max,'abs':abs,'sqrt':math.sqrt,'cos':math.cos,
     'sin':math.sin,'usin':lambda x:.5+.5*math.sin(x),'floor':math.floor,'ceil':math.ceil}
OP={'+':operator.add,'-':operator.sub,'*':operator.mul,'/':operator.truediv,
    '%':operator.mod,'==':operator.eq,'~=':operator.ne,'>':operator.gt,'<':operator.lt,
    '>=':operator.ge,'<=':operator.le}
PREC={'or':1,'and':2,'==':3,'~=':3,'<':3,'>':3,'>=':3,'<=':3,'+':4,'-':4,'*':5,'/':5,'%':5}
TOKEN=re.compile(r'''[\s;]+|[a-zA-Z_]\w*|(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[Ee][-+]?[0-9]+)?|"[^"\\\n]*"|'[^'\\\n]*'|==|~=|<=|>=|[+*/%<>=(),-]''')
def truth(x):
    return x is not False and x is not None

class Expression:
    def __init__(self,source):
        if not isinstance(source,str) or len(source)>8192:raise ValueError('expression length')
        tokens=[];pos=0
        while pos<len(source):
            match=TOKEN.match(source,pos)
            if not match:raise ValueError('unsupported syntax')
            pos=match.end()
            if not match[0].isspace() and match[0][0] not in ' \t\r\n;':tokens.append(match[0])
        if len(tokens)>1100:raise ValueError('expression complexity')
        self.t=tokens+[''];self.i=0;self.channels=set();self.names=set();self.alias={'BLEND'}
        if tokens[:4]==['(','function','(',')']:
            self.i=4;self.body=self.block()
            for k in ['end',')','(',')']:self.take(k)
        else:self.body=[('return',self.expr())]
        if self.cur():raise ValueError('trailing statements')
    def cur(self):return self.t[self.i]
    def take(self,k=None):
        t=self.cur()
        if not t or (k is not None and k!=t):raise ValueError('unexpected token')
        self.i+=1
        return t
    def block(self):
        result=[]
        while self.cur() not in ('end','else',''):
            t=self.take()
            if t=='return':result.append(('return',self.expr()))
            elif t=='if':
                cond=self.expr();self.take('then');yes=self.block();no=[]
                if self.cur()=='else':self.take();no=self.block()
                self.take('end');result.append(('if',cond,yes,no))
            else:
                key=self.take() if t=='local' else t
                if not re.fullmatch(r'[A-Za-z_]\w*',key):raise ValueError('bad variable')
                self.take('=')
                if self.cur()=='BLEND' and self.t[self.i+1]!='(':
                    self.take();self.alias.add(key);continue
                val=self.expr();self.names.add(key);result.append(('set',key,val))
        return result
    def expr(self,priority=0):
        t=self.take()
        if t in ('-','not','+'):node=('unary',t,self.expr(6))
        elif t=='(':
            node=self.expr();self.take(')')
        elif t in ('true','false'):node=('lit',t=='true')
        elif t in self.alias:
            self.take('(');key=self.take();self.take(')')
            if key[0] not in '"\'' or len(key)>130:raise ValueError('blend name')
            self.channels.add(key[1:-1]);node=('blend',key[1:-1])
        elif t in FUN or t=='time':
            self.take('(');args=[]
            if self.cur()!=')':
                args.append(self.expr())
                while self.cur()==',':self.take();args.append(self.expr())
            self.take(')')
            if t=='time' and args:raise ValueError('time takes no arguments')
            node=('call',t,args)
        elif t in self.names:node=('var',t)
        else:
            val=float(t)
            if not math.isfinite(val):raise ValueError('invalid number')
            node=('lit',val)
        while PREC.get(self.cur(),0)>priority:
            op=self.take();node=('op',op,node,self.expr(PREC[op]))
        return node
    def __call__(self,data,seconds):
        env={}
        def calc(x):
            typ,k=x[:2]
            if typ=='lit':return k
            if typ=='var':return env[k]
            if typ=='blend':return float(data.get(k,0.))
            if typ=='call':
                if k=='time':return seconds
                return FUN[k](*(calc(a)for a in x[2]))
            a=calc(x[2])
            if typ=='unary':return (not truth(a)) if k=='not' else -a if k=='-' else a
            if k=='and':return calc(x[3]) if truth(a) else a
            if k=='or':return a if truth(a) else calc(x[3])
            return OP[k](a,calc(x[3]))
        def run(block):
            for stmt in block:
                if stmt[0]=='return':return calc(stmt[1])
                if stmt[0]=='set':env[stmt[1]]=calc(stmt[2])
                else:
                    v=run(stmt[2] if truth(calc(stmt[1])) else stmt[3])
                    if v is not None:return v
        value=float(run(self.body))
        if not math.isfinite(value):raise ValueError('nonfinite result')
        return value
