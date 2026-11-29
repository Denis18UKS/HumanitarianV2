import base64, array, hashlib, io, json, os, pathlib, shutil, subprocess, sys, tempfile, threading, wave, zipfile
from game_patch import AH,RH,NAMES,patch,sha
import dev_patch
P=pathlib.Path
APP=P(sys.executable).resolve().parent if getattr(sys,'frozen',False) else P(__file__).resolve().parent
ROOT=P(getattr(sys,'_MEIPASS',APP))
LOCAL=P(os.environ.get('LOCALAPPDATA',str(P.home())))
BASE=LOCAL/'ZunserzGames'/'VoiceInstaller'/'Backups'
LEGACY=LOCAL/'HumanitarianRadioDLC'/'Backup_Astra07'
VOICE=APP/'NewVoice'
LINES=["Андерс, база на связи. Проверь груз. Приём.","Первый адрес отмечен на карте. Счастливого пути. Приём.","Груз приняли. Следующий адрес на карте. Приём.","Передача подтверждена. Продолжай маршрут. Приём.","Все поставки приняты. Возвращайся на базу. Конец связи."]
NAMES2=['resources.assets','resources.resource']
ORIGINAL=[AH,RH]
EXT={'.ogg','.oga','.opus','.wav','.mp3','.m4a','.aac','.flac','.webm'}
def no_game():
    if os.name=='nt':
        p=subprocess.run(['tasklist','/FI','IMAGENAME eq Humanitarian_Unity.exe','/FO','CSV','/NH'],capture_output=True,creationflags=0x08000000)
        if p.returncode:raise RuntimeError('Не удалось проверить, закрыта ли игра.')
        if b'humanitarian_unity.exe' in p.stdout.lower():raise RuntimeError('Закрой Humanitarian перед изменением файлов.')
def readpair(d):return tuple((d/n).read_bytes() for n in NAMES2)
def hashes(pair):return [sha(x) for x in pair]
def metadata(p):return json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
def atomic(p,b):
    p.parent.mkdir(parents=True,exist_ok=True)
    fd,t=tempfile.mkstemp(dir=p.parent,prefix=p.name+'.',suffix='.tmp')
    try:
        with os.fdopen(fd,'wb') as f:f.write(b);f.flush();os.fsync(f.fileno())
        os.replace(t,p)
    finally:P(t).unlink(missing_ok=True)
def savejson(p,data):atomic(p,json.dumps(data,ensure_ascii=False,indent=2).encode('utf-8'))
def context(root):
    root=P(root).resolve();d=root if (root/'resources.assets').is_file() else root/'Humanitarian_Unity_Data'
    if not all((d/n).is_file() for n in NAMES2):raise ValueError('Выбери папку установленной Humanitarian, например C:\\Unity07.')
    b=BASE/hashlib.sha256(str(d).casefold().encode()).hexdigest()[:20]
    return d,b
def original_for(d,b,current,restore=False):
    h=hashes(current);m=metadata(b/'state.json');pending=metadata(b/'pending.json')
    if h==ORIGINAL:return current
    allowed=h==m.get('installed')
    if pending and restore:
        before,after=pending.get('before',[]),pending.get('after',[])
        allowed=allowed or (len(before)==len(after)==2 and all(h[i] in (before[i],after[i]) for i in range(2)))
    if allowed and all((b/n).exists() for n in NAMES2):
        old=readpair(b)
        if hashes(old)==ORIGINAL:return old
    legacy=metadata(LEGACY/'installed.json')
    if h==legacy.get('installed') and all((LEGACY/n).is_file() for n in NAMES2):
        old=readpair(LEGACY)
        if hashes(old)==ORIGINAL:return old
    raise ValueError('Неизвестная версия или изменения ресурсов. Файлы не изменены.')
def change(root,folder=None):
    no_game();d,b=context(root);current=readpair(d);original=original_for(d,b,current,folder is None)
    if folder is None:target=original;info=[]
    else:
        a,r,info=patch(*original,P(folder));target=(a,r)
    b.mkdir(parents=True,exist_ok=True)
    for n,buf in zip(NAMES2,original):
        if not (b/n).exists():atomic(b/n,buf)
    if hashes(readpair(b))!=ORIGINAL:raise ValueError('Повреждена резервная копия. Файлы игры не изменены.')
    no_game()
    if hashes(readpair(d))!=hashes(current):raise RuntimeError('Файлы изменились после проверки.')
    savejson(b/'pending.json',{'before':hashes(current),'after':hashes(target)})
    try:
        with tempfile.TemporaryDirectory(prefix='.radio-',dir=d) as temp:
            t=P(temp)
            for n,buf in zip(NAMES2,target):atomic(t/n,buf)
            for n in reversed(NAMES2):os.replace(t/n,d/n)
        if hashes(readpair(d))!=hashes(target):raise IOError('Ошибка проверки ресурсов')
        savejson(b/'state.json',{'installed':hashes(target),'original':ORIGINAL,'game_path':str(d),'clips':info})
    except Exception as e:
        try:
            for n,buf in zip(NAMES2,current):atomic(d/n,buf)
            (b/'pending.json').unlink(missing_ok=True)
        except Exception as rollback:raise RuntimeError(f'Ошибка записи: {e}. Автооткат не завершён: {rollback}. Используй восстановление.') from e
        raise
    (b/'pending.json').unlink(missing_ok=True)
    return str(b),info
def dev_state(root):
    d,b=context(root);dll=d/'Managed'/'Assembly-CSharp.dll';current=dll.read_bytes()
    if sha(current)==dev_patch.ORIGINAL:return 'Dev-режим доступен (исходная DLL)'
    if sha(current)==dev_patch.PATCHED:return 'Dev-режим отключён (проверенная DLL)'
    return 'Неизвестная DLL — Dev-патч заблокирован'
def dev_change(root,restore=False):
    no_game();d,b=context(root);dll=d/'Managed'/'Assembly-CSharp.dll';current=dll.read_bytes()
    backup=b/'Assembly-CSharp.dll.original'
    if sha(current)==dev_patch.PATCHED and not restore:return dev_state(root)
    if sha(current)==dev_patch.ORIGINAL:original=current
    elif backup.is_file() and sha(backup.read_bytes())==dev_patch.ORIGINAL and current==dev_patch.disable(backup.read_bytes()):original=backup.read_bytes()
    else:raise ValueError('DLL не совпадает с Astra 0.7. Не изменено.')
    if backup.exists() and backup.read_bytes()!=original:raise ValueError('Резервная DLL не совпадает.')
    if not backup.exists():atomic(backup,original)
    result=original if restore else dev_patch.disable(original)
    no_game()
    if dll.read_bytes()!=current:raise ValueError('DLL изменилась после проверки')
    atomic(dll,result)
    if dll.read_bytes()!=result:raise IOError('Ошибка проверки DLL')
    return dev_state(root)
def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()
def convert(source,dest,radio=False):
    source=P(source);dest=P(dest)
    if not source.is_file():raise ValueError('Файл отсутствует: '+str(source))
    cmd=[ffmpeg(),'-nostdin','-hide_banner','-loglevel','error','-y','-i',str(source),'-map','0:a:0','-vn','-sn','-dn','-t','31','-ac','1','-ar','24000']
    if radio:cmd+=['-af','highpass=f=280,lowpass=f=3400']
    cmd+=['-c:a','pcm_s16le',str(dest)]
    p=subprocess.run(cmd,capture_output=True,timeout=90,creationflags=0x08000000 if os.name=='nt' else 0)
    if p.returncode:raise ValueError('Не удалось прочитать '+source.name+': '+p.stderr.decode('utf-8','replace')[-400:])
    with wave.open(str(dest),'rb') as w:n=w.getnframes();samples=array.array('h',w.readframes(n))
    if not 6000<=n<720000:raise ValueError('Реплика должна длиться от 0,25 до менее 30 секунд: '+source.name)
    peak=max(map(abs,samples),default=0)
    if peak<70:raise ValueError('Почти беззвучный файл: '+source.name)
    scale=27852/peak;out=array.array('h',(round(v*scale) for v in samples))
    with wave.open(str(dest),'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(24000);w.writeframes(out.tobytes())
    return n/24000
def scan(folder):
    folder=P(folder);files=list(folder.iterdir()) if folder.is_dir() else [];result=[]
    for i in range(5):
        matches=[p for p in files if p.is_file() and p.suffix.lower() in EXT and p.stem.casefold() in {str(i+1),NAMES[i].casefold()}]
        if len(matches)>1:raise ValueError('Несколько вариантов реплики '+str(i+1)+'. Оставь один файл или выбери вручную.')
        result.append(str(matches[0]) if matches else '')
    return result
def import_zip(path,folder):
    folder=P(folder);folder.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(path) as z:
        targets=[]
        for name in NAMES:
            matches=[x for x in z.infolist() if not x.is_dir() and P(x.filename.replace('\\','/')).name.casefold()==(name+'.wav').casefold()]
            if len(matches)!=1 or matches[0].file_size>8_000_000:raise ValueError('ZIP должен содержать ровно пять ConvoyDispatch0–4.wav.')
            targets.append(z.read(matches[0]))
        with tempfile.TemporaryDirectory() as t:
            for i,buf in enumerate(targets):
                src=P(t)/(str(i)+'.wav');src.write_bytes(buf);convert(src,P(t)/(str(i)+'-valid.wav'))
        for i,buf in enumerate(targets):atomic(folder/(str(i+1)+'.wav'),buf)
    return [str(folder/(str(i+1)+'.wav')) for i in range(5)]
class API:
    def __init__(self):
        self.window=None;self.lock=threading.Lock();VOICE.mkdir(exist_ok=True)
    def init(self):
        return {'lines':LINES,'folder':str(VOICE),'root':next((str(p) for p in [P(r'C:\Unity07'),P(r'C:\Humanitarian_VKPlay')] if (p/'Humanitarian_Unity_Data').is_dir()),r'C:\Unity07'),'paths':scan(VOICE)}
    def dialog(self,kind,types=()):
        import webview
        mode=getattr(webview.FileDialog,kind) if hasattr(webview,'FileDialog') else getattr(webview,kind+'_DIALOG')
        kw={'allow_multiple':False}
        if types:kw['file_types']=types
        result=self.window.create_file_dialog(mode,**kw)
        return result[0] if isinstance(result,(tuple,list)) and result else result
    def choose_game(self):return self.dialog('FOLDER')
    def choose_audio(self):return self.dialog('OPEN',('Аудио (*.ogg;*.opus;*.oga;*.wav;*.mp3;*.m4a;*.aac;*.flac;*.webm)','Все файлы (*.*)'))
    def scan(self):return scan(VOICE)
    def open_folder(self):os.startfile(str(VOICE))
    def choose_zip(self):
        p=self.dialog('OPEN',('Radio Studio (*.zip)',))
        return import_zip(p,VOICE) if p else None
    def check(self,root):
        d,b=context(root);current=readpair(d);original_for(d,b,current,True)
        return {'voice':'Оригинальная Astra 0.7' if hashes(current)==ORIGINAL else 'Ранее заменённая совместимая озвучка','dev':dev_state(root),'backup':str(b)}
    def preview(self,source,radio):
        with tempfile.TemporaryDirectory() as t:
            dest=P(t)/'preview.wav';n=convert(source,dest,radio)
            return {'audio':'data:audio/wav;base64,'+base64.b64encode(dest.read_bytes()).decode('ascii'),'seconds':n}
    def install(self,root,paths,radio):
        with self.lock:
            if len(paths)!=5 or not all(paths) or len(set(str(P(p).resolve()).casefold() for p in paths))!=5:raise ValueError('Выбери пять разных записей.')
            no_game()
            with tempfile.TemporaryDirectory() as t:
                for name,source in zip(NAMES,paths):convert(source,P(t)/(name+'.wav'),radio)
                b,info=change(root,t)
            return 'Установлено 5 из 5. Старые дорожки обнулены. Backup: '+b
    def restore(self,root):
        with self.lock:return 'Исходная озвучка восстановлена. Backup: '+change(root)[0]
    def dev(self,root,restore=False):
        with self.lock:return dev_change(root,restore)
def main():
    import webview
    api=API();api.window=webview.create_window('Humanitarian | Radio Installer 1.1',str(ROOT/'web'/'installer.html'),js_api=api,width=1050,height=830,min_size=(790,630))
    api.window.events.closing += lambda: not api.lock.locked()
    webview.start(gui='edgechromium' if sys.platform=='win32' else None,debug=False)
if __name__=='__main__':main()
