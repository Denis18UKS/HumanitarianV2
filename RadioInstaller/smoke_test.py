import tempfile, subprocess, pathlib, wave, struct, hashlib
import installer as i
import dev_patch as d
P=pathlib.Path
with tempfile.TemporaryDirectory() as t:
    root=P(t);ogg=root/'1.ogg'
    subprocess.run([i.ffmpeg(),'-v','error','-f','lavfi','-i','sine=frequency=440:duration=2','-c:a','libopus',str(ogg)],check=True)
    assert abs(i.convert(ogg,root/'test.wav')-2)<.05
    assert i.scan(root)[0]==str(ogg)
    with wave.open(str(root/'test.wav'),'rb') as w:assert (w.getnchannels(),w.getsampwidth(),w.getframerate())==(1,2,24000)
    try:d.disable(b'bad DLL')
    except ValueError:pass
    else:raise AssertionError('unknown DLL accepted')
    # synthetic header fixture to test the exact in-place patch without distributing original DLL
    buf=bytearray(0xf000)
    buf[0x100:0x100+len(d.HINT)]=d.HINT
    for _,p,n in d.METHODS:struct.pack_into('<HHII',buf,p,0x3013,4,n,0)
    d.ORIGINAL=d.sha(buf)
    expected=bytearray(buf)
    for _,p,n in d.METHODS:
        struct.pack_into('<HHII',expected,p,0x3003,0,1,0);expected[p+12:p+12+n]=b'\x2a'+bytes(n-1)
    expected[0x100:0x100+len(d.HINT)]=(' '*(len(d.HINT)//2)).encode('utf-16le');d.PATCHED=d.sha(expected)
    result=d.disable(bytes(buf));assert result==expected
    for _,p,n in d.METHODS:assert result[p:p+13]==struct.pack('<HHII',0x3003,0,1,0)+b'\x2a' and not any(result[p+13:p+12+n])
print('PASS: OGG conversion, automatic detection, unknown DLL rejected, synthetic IL patch')
