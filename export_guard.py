"""Best effort Linux resource checks. Only the bridge's own encoder can be stopped."""
from pathlib import Path
import contextlib
import re
import threading
import time

MIB=1024**2

def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ''

def number(text,pattern,default=-1):
    m=re.search(pattern,text,re.M)
    return int(m[1]) if m else default

def sensors(hwmon):
    result=[]
    for chip in hwmon.glob('hwmon*'):
        driver=read(chip/'name')
        if driver not in ('k10temp','coretemp','amdgpu'): continue
        for p in chip.glob('temp*_input'):
            label=read(p.with_name(p.name.replace('_input','_label'))).lower()
            if driver=='amdgpu':
                if label=='junction': kind='junction'
                elif label=='edge' or (not label and p.name=='temp1_input'):kind='gpu'
                else:continue
            elif driver=='coretemp' and label.startswith('package id'):kind='cpu'
            elif driver=='k10temp' and (label in ('tctl','tdie') or p.name=='temp1_input'):kind='cpu'
            else:continue
            result.append((kind,p))
    return result

def snapshot(pid,devices,proc=Path('/proc')):
    meminfo=read(proc/'meminfo')
    mem=number(meminfo,r'^MemAvailable:\s+(\d+)')
    psi=number(read(proc/'pressure/memory'),r'^full avg10=(\d+)')
    info=proc/str(pid)
    storage=number(read(info/'io'),r'^read_bytes:\s+(\d+)') if pid else -1
    rss=number(read(info/'status'),r'^VmRSS:\s+(\d+)') if pid else -1
    data=dict(available_mib=mem//1024,psi_full_pct=psi,rss_mib=rss//1024,
              storage_mib=storage//MIB,cpu=-1,gpu=-1,junction=-1)
    for kind,p in devices:
        value=number(read(p),r'^(\d+)$')
        if 0<value<=160000:data[kind]=max(data[kind],value//1000)
    swap=number(meminfo,r'^SwapTotal:\s+(\d+)')
    free=number(meminfo,r'^SwapFree:\s+(\d+)')
    data['swap_mib']=(swap-free)//1024 if swap>=free>=0 else -1
    data['io_full_pct']=number(read(proc/'pressure/io'),r'^full avg10=(\d+)')
    data['vram_pct']=-1
    for kind,p in devices:
        if kind!='gpu':continue
        device=p.parent/'device'
        used=number(read(device/'mem_info_vram_used'),r'^(\d+)$')
        total=number(read(device/'mem_info_vram_total'),r'^(\d+)$')
        if used>=0 and total>0:data['vram_pct']=max(data['vram_pct'],100*used//total)
    data['unix_s']=int(time.time())
    return data

def reason(s,preflight=False):
    # Conservative application cutoffs. These are not hardware specifications.
    if s['available_mib']<0:return 'memory_unknown'
    if s['available_mib']<(2048 if preflight else 1536):return 'low_memory'
    if s['psi_full_pct']>=5:return 'memory_stall'
    if s.get('io_full_pct',-1)>=15:return 'io_stall'
    if s['cpu']>=85:return 'cpu_limit'
    if s['gpu']>=85 or s['junction']>=95:return 'gpu_limit'
    if s['storage_mib']>=128:return 'encoder_reads'
    if s['rss_mib']>=1024:return 'encoder_rss'
    return ''

class Stopped(RuntimeError):
    pass

class Guard:
    def __init__(self,log):
        self.devices=sensors(Path('/sys/class/hwmon'))
        self.log=log
        self.stop=threading.Event()
        self.tripped=''
        self.proc=None
        self.next_log=0
        self.worker=None

    def check(self):
        data=snapshot(self.proc.pid if self.proc else None,self.devices)
        cause=reason(data,self.proc is None)
        now=time.monotonic()
        if cause:
            self.tripped=cause
            if self.proc and self.proc.poll() is None:
                with contextlib.suppress(ProcessLookupError):self.proc.kill()
        if cause or now>=self.next_log:
            self.next_log=now+10
            self.log('EXPORT guard',cause or 'sample',*(f'{k}={v}' for k,v in data.items()))
        if cause:raise Stopped('Export guard: '+cause)

    def after_job(self):
        # WE may still be packaging. Sample only, never touch its process.
        data=snapshot(None,self.devices)
        cause=reason(data)
        self.log('EXPORT guard','after_'+cause if cause else 'after',*(f'{k}={v}' for k,v in data.items()))
        return cause

    def watch(self):
        while not self.stop.wait(.5):
            if self.proc.poll() is not None:return
            try:self.check()
            except Stopped:return

    @contextlib.contextmanager
    def monitor(self,proc):
        self.proc=proc
        self.worker=threading.Thread(target=self.watch,daemon=True)
        self.worker.start()
        try:
            yield
        finally:
            self.stop.set()
            self.worker.join()
            if self.tripped:raise Stopped('Export guard: '+self.tripped)
