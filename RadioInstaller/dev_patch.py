import hashlib, struct, pathlib
P=pathlib.Path
ORIGINAL="d17b499264545e5b14435f7d268f02c4dec8d874aec8af0865e65b0444f2d3c0"
PATCHED="9e86706f5156d1a8ee3d7367f302714c9887f65933c70074a152e81cfce93b1a"
HINT="   F10   Режим разработчика".encode("utf-16le")
METHODS=[("EnterDev062",0xcc6c,303),("ExitDev062",0xcda8,546),("ToggleDev",0xdeac,289),("DevUpdate",0xdfdc,675),("DevGui",0xe28c,1850)]
def sha(b):return hashlib.sha256(b).hexdigest()
def disable(b):
    if sha(b)!=ORIGINAL:raise ValueError("Неподдерживаемая Assembly-CSharp.dll: Dev-патч не применён.")
    out=bytearray(b)
    for name,p,n in METHODS:
        flags,stack,size,local=struct.unpack_from("<HHII",out,p)
        if flags!=0x3013 or size!=n:raise ValueError("Unexpected IL header: "+name)
        # Void method, no EH sections. Replace entire original IL body, set code size to one.
        struct.pack_into("<HHII",out,p,0x3003,0,1,0)
        out[p+12:p+12+n]=b"\x2a"+bytes(n-1)
    if out.count(HINT)!=1:raise ValueError("Не найдена точная подсказка F10.")
    q=out.index(HINT);out[q:q+len(HINT)]=(" "*(len(HINT)//2)).encode("utf-16le")
    if sha(out)!=PATCHED:raise ValueError("Хеш исправленной DLL не совпадает.")
    return bytes(out)
