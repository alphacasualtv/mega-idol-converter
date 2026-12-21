"""Adds images to a copy of a texture store (.ttpf): grow(base file, out file, [(store to take from, hash there, new hash)]).
Stored chunks are copied as they are. A store: RDS5, n words of chunks (word 0 = the index, the last one = the end), ETPF index (see vicerpf docs/FORMAT.md)."""
import struct
def read(path):
    f=open(path,'rb'); h=f.read(16); assert h[:4]==b'RDS5'; n=struct.unpack_from('<I',h,4)[0]; w=struct.unpack(f'<{n}Q',f.read(8*n))
    at=(w[0]&0xffffffff)*256; f.seek(at); e=f.read(16); assert e[:4]==b'ETPF'; t,after=struct.unpack_from('<II',e,8)
    d=[struct.unpack('<4I',f.read(16)) for _ in range(t)]; k=struct.unpack(f'<{t}Q',f.read(8*t)); return f,h,w,e,dict(zip(k,d)),f.read(after)
page=lambda w:w>>30&0x3FFFFF
off=lambda w:(w&0xFFFFFF)<<8
def take(path,key):
    f,_,w,_,tex,_=read(path); d=tex[key]; v=d[2]&0x1FFFFF; starts=sorted(x[2]&0x1FFFFF for x in tex.values()); later=[x for x in starts if x>v]; end=later[0] if later else page(w[-1])
    c=[i for i in range(1,len(w)-1) if v<=page(w[i])<end]; assert page(w[c[0]])==v and page(w[c[-1]+1])==end and c==list(range(c[0],c[-1]+1))
    a=off(w[c[0]]); f.seek(a); return d,[(page(w[i])-v,off(w[i])-a,w[i]>>26&15,w[i]>>52) for i in c],f.read(off(w[c[-1]+1])-a),end-v
def grow(base,out,adds):
    f,h,w,e,tex,after=read(base); a=off(w[1]); f.seek(a); data=bytearray(f.read(off(w[-1])-a)); chunks=[(page(x),off(x)-a,x>>26&15,x>>52) for x in w[1:-1]]; end=page(w[-1]); tex=dict(tex)
    for path,old,new in adds:
        d,cs,raw,pages=take(path,old); assert new not in tex and len(data)%256==0==len(raw)%256
        tex[new]=(d[0],d[1],d[2]&~0x1FFFFF|end,d[3]); chunks+=[(end+p,len(data)+o,c,pad) for p,o,c,pad in cs]; data+=raw; end+=pages
    n=len(chunks)+2; t=len(tex); index=(16+8*n+255)&~255; size=16+24*t+len(after); first=index+((size+4095)&~4095)
    word=lambda p,o,c,pad:pad<<52|p<<30|c<<26|o>>8
    ws=[index>>8|w[0]&~0xffffffff]+[word(p,first+o,c,pad) for p,o,c,pad in chunks]+[word(end,first+len(data),chunks[-1][2],chunks[-1][3])]
    b=bytearray(b'RDS5'+struct.pack('<IQ',n,struct.unpack_from('<Q',h,8)[0]&~((1<<40)-1)|end<<12)+struct.pack(f'<{n}Q',*ws)); b+=bytes(index-len(b)); keys=sorted(tex)
    b+=e[:8]+struct.pack('<II',t,len(after))+b''.join(struct.pack('<4I',*tex[k]) for k in keys)+struct.pack(f'<{t}Q',*keys)+after; b+=bytes(first-len(b)); b+=data
    assert len(b)<1<<32 and all(page(x)<page(y) and off(x)<off(y) for x,y in zip(ws[1:],ws[2:])); open(out,'wb').write(b)
    for path,old,new in adds: x,y=take(path,old),take(out,new); assert x[1:]==y[1:] and x[0][:2]==y[0][:2]
    return t
