#!/usr/bin/env python3
"""Local, read-only. Print only WE window events, crash metadata and selected Proton events."""
from pathlib import Path
from collections import deque
import re,struct,sys,json
from datetime import datetime
from dumpinfo import read_dump
panel=Path(__file__).resolve().parent
root=panel.parent
SESSION_CRITICAL = (
    'Preview visible', 'Tracking GUI PID', 'GUI exit PID', 'GUI exit code = ',
    'GUI process query unavailable', 'GUI tracking capacity reached',
    'Tracking renderer PID', 'Renderer exit code = ', 'Requested action',
    'Sending -control', 'Control ', 'Processes (', 'Host stopped', 'failed',
    'Window layout', 'Existing Progman', 'Video COM', 'WE Panel', 'GUI MSAA hook', 'GUI automatic settings observer',
)
SESSION_WINDOWS = ('Renderer PID', 'Attached ', 'External child',
                   'Top-level WPE class, visible WPEUI =')


def compact_session(rows):
    """Keep bounded first/last lifecycle facts and the last window observations."""
    first, recent, windows = [], deque(maxlen=64), deque(maxlen=16)
    critical_count = window_count = 0
    for index, row in enumerate(rows):
        row = row.rstrip('\r\n')
        if any(label in row for label in SESSION_CRITICAL):
            critical_count += 1
            if len(first) < 24:
                first.append((index, row))
            else:
                recent.append((index, row))
        elif any(label in row for label in SESSION_WINDOWS):
            window_count += 1
            windows.append((index, row))
    selected = sorted([*first, *recent, *windows])
    omitted = (critical_count - len(first) - len(recent), window_count - len(windows))
    return [row for _, row in selected], omitted


def stamp(f): return datetime.fromtimestamp(f.stat().st_mtime).isoformat(timespec='seconds')
def tail(f,n):
    with f.open('rb') as h:
        h.seek(max(0,f.stat().st_size-n))
        if h.tell():h.readline()
        return h.read(n).decode('utf8','replace').splitlines()
def dump(f):
    facts=read_dump(f)
    if facts is None:return 'metadata tidak lengkap atau tidak valid'
    result=f"TID {facts['tid']:04x} exception {facts['code']:08x} IP {facts['ip']:#x}"
    if 'fast_fail' in facts:result+=' fast-fail subcode='+str(facts['fast_fail'])
    if 'operation' in facts:
        result+=' '+{0:'read',1:'write',8:'execute'}.get(facts['operation'],'access')
        result+=' NULL' if not facts['address'] else ' nonzero'
    if facts['architecture']:result+=' arch='+facts['architecture']
    if 'fault_module' in facts:result+=f" module={facts['fault_module']}+{facts['fault_offset']:#x}"
    delay=facts.get('delay_load')
    if delay:
        result+=' delay-load='+delay['status']
        if 'module' in delay:result+=' DLL='+delay['module']
        if 'name' in delay:result+=' symbol='+delay['name']
        if 'ordinal' in delay:result+=' ordinal='+str(delay['ordinal'])
        if 'last_error' in delay:result+=' last-error='+str(delay['last_error'])
        if 'reason' in delay:result+=' reason='+delay['reason']
    return result
def named_range(dll,rva):
    """Label a PE64 frame only when its unwind record starts at a named export.
    Offsets alone and nearest-symbol guesses are not used as identification.
    No binary code is loaded or executed.
    """
    try:
        if not dll.is_file() or dll.stat().st_size>128*1024**2:return None
        b=dll.read_bytes()
        def get(fmt,k):return struct.unpack_from('<'+fmt,b,k)
        def u(k):return get('I',k)[0]
        pe=u(60)
        if b[pe:pe+4]!=b'PE\0\0' or get('H',pe+24)[0]!=523:return None
        ct=get('H',pe+6)[0]
        if not 1<=ct<=96:return None
        base=pe+24+get('H',pe+20)[0]
        areas=[get('III',base+12+40*i) for i in range(ct)]
        def locate(addr):
            for va,n,raw in areas:
                if va<=addr<va+n:return raw+(addr-va)
            raise ValueError()
        table=pe+24+112
        exc,size=get('II',table+24)
        start=locate(exc)
        entry=None
        for off in range(start,start+min(size,len(b)-start),12):
            begin,end=get('II',off)
            if begin<=rva<end:
                entry=begin
                break
        if entry is None:return None
        exports=locate(u(table))
        funcs,names,addrs,strings,ords=get('IIIII',exports+20)
        if not 0<names<=65536:return None
        addresses,nameset,indices=map(locate,[addrs,strings,ords])
        for i in range(names):
            k=get('H',indices+2*i)[0]
            if k>=funcs or u(addresses+4*k)!=entry:continue
            a=locate(u(nameset+4*i))
            name=b[a:a+96].split(b'\x00')[0]
            if re.fullmatch(rb'[A-Za-z0-9_]+',name):
                return name.decode('ascii')+'+'+hex(rva-entry)
    except (OSError,ValueError,struct.error):pass
    return None
def label_mf(offset):
    file=root.parent.parent/'compatdata/431960/pfx/drive_c/windows/system32/mfplat.dll'
    return named_range(file,offset)

def import_evidence(line):
    """Extract only loader method, module basename and export name, never raw paths."""
    method = re.search(r':(?:trace|warn|err|fixme):(module|loaddll|seh):([A-Za-z0-9_]+)', line, re.I)
    if not method or not re.search(r'not found|failed|failure|unimplemented|unresolved|missing|delay.?load', line, re.I):
        return None
    modules = []
    for name in re.findall(r'(?i)([A-Za-z0-9_.-]+\.(?:dll|exe))\b', line):
        if name.lower() not in [item.lower() for item in modules]:
            modules.append(name)
    symbol = None
    patterns = (
        r'(?:unimplemented|unresolved) function [A-Za-z0-9_.-]+[.](\w[\w?@$-]*)',
        r'LdrGetProcedureAddress\s+"([A-Za-z0-9_?@$-]+)"',
        r'(?:function|procedure|symbol|export)\s+["\']?([A-Za-z_?@$][A-Za-z0-9_?@$-]*)',
    )
    for pattern in patterns:
        match = re.search(pattern, line, re.I)
        if match and match[1].lower() not in ('not', 'was', 'is', 'missing', 'failed', 'at', 'in'):
            symbol = match[1]
            break
    pieces = [method[1] + '.' + method[2]]
    if modules:
        pieces.append('DLL=' + ','.join(modules[:4]))
    if symbol:
        pieces.append('symbol=' + symbol[:128])
    codes = re.findall(r'(?i)\b(?:0x)?(c0000135|c0000139|c06d007e|c06d007f|8007007e|8007007f)\b', line)
    if codes:
        pieces.append('status=' + codes[-1].lower())
    return ' '.join(pieces)


def process_architecture(exe):
    """Read only PE headers from the installed executable when it is available."""
    try:
        with exe.open('rb') as handle:
            head = handle.read(64)
            if len(head) != 64 or head[:2] != b'MZ':
                return 'tidak diketahui'
            offset = struct.unpack_from('<I', head, 60)[0]
            if offset > exe.stat().st_size - 6:
                return 'tidak diketahui'
            handle.seek(offset)
            signature, machine = struct.unpack('<4sH', handle.read(6))
            if signature == b'PE\0\0':
                return {0x8664: 'x64', 0x14c: 'x86', 0xaa64: 'ARM64'}.get(machine, 'tidak diketahui')
    except (OSError, struct.error):
        pass
    return 'belum diperiksa'


def _windows_arguments(command):
    """Bounded Windows quote/backslash parsing; never execute or print argv."""
    if len(command) > 65536 or any(ord(c) < 32 and c != '\t' for c in command):
        return None
    args, index = [], 0
    while index < len(command):
        while index < len(command) and command[index] in ' \t':
            index += 1
        if index == len(command):
            break
        value, quoted = [], False
        while index < len(command):
            char = command[index]
            if char in ' \t' and not quoted:
                break
            if char == '\\':
                end = index
                while end < len(command) and command[end] == '\\':
                    end += 1
                count = end - index
                if end < len(command) and command[end] == '"':
                    value.extend('\\' * (count // 2))
                    if count % 2:
                        value.append('"')
                    else:
                        quoted = not quoted
                    index = end + 1
                else:
                    value.extend('\\' * count)
                    index = end
                continue
            if char == '"':
                if quoted and index + 1 < len(command) and command[index + 1] == '"':
                    value.append('"')
                    index += 2
                else:
                    quoted = not quoted
                    index += 1
                continue
            value.append(char)
            index += 1
        if quoted:
            return None
        args.append(''.join(value))
        if len(args) > 512:
            return None
    return args


class ProcessSnapshots:
    """Accept only complete argv immediately after a Wine Threads GUI header.

    Wine's captured process list can contain literal ``\\t`` indentation and
    doubled path backslashes. Only exact executable/switch tokens are used.
    A debug-buffer-overflow row between header and argv breaks attribution.
    The result is historical OS argv, not proof of CEF's internal settings.
    """
    def __init__(self):
        self.active = False
        self.pending = None
        self.number = 0
        self.records = {}

    def feed(self, raw, number):
        if raw.rstrip(b'\r\n') == b'Threads:':
            self.active, self.pending = True, None
            self.number += 1
            return
        if not self.active:
            return
        if raw.startswith(b'System information:'):
            self.active, self.pending = False, None
            return
        if len(raw) > 131072:
            self.pending = None
            return
        line = raw.decode('utf8', 'replace').rstrip('\r\n')
        pending, self.pending = self.pending, None
        if pending is not None:
            entry = re.fullmatch(r'(?:\t|\\t)[ \t]*\[(.*)\][ \t]*', line)
            if entry:
                args = _windows_arguments(entry[1])
                if args and re.split(r'[\\/]', args[0])[-1].lower() == 'wallpaperui.exe':
                    child = any(arg == '--type' or arg.startswith('--type=') for arg in args[1:])
                    role = 'child' if child else ('main' if '-weuimain' in args[1:] else 'other')
                    switches = {name: any(arg == name or arg.startswith(name + '=') for arg in args[1:])
                                for name in ('--no-sandbox', '--disable-gpu')}
                    self.records.pop(pending, None)
                    self.records[pending] = (role, switches, self.number, number)
                    if len(self.records) > 64:
                        self.records.pop(next(iter(self.records)))
        header = re.fullmatch(r'([0-9a-fA-F]{8})[ \t]+(?:\(D\)[ \t]+)?(.+)', line)
        if header and re.split(r'[\\/]', header[2].strip('"'))[-1].lower() == 'wallpaperui.exe':
            self.pending = int(header[1], 16)

    def print_selected(self, selected):
        records = [(pid, entry) for pid, entry in self.records.items() if not selected or pid in selected]
        if records:
            print('Snapshot argumen GUI dari log Wine: dapat berasal dari proses yang sudah berhenti; argumen OS bukan bukti penerapan internal CEF.')
            for pid, (role, flags, snapshot, line) in records:
                label = {'main': 'main (-weuimain, tanpa --type)', 'child': 'child (--type)', 'other': 'peran belum diketahui'}[role]
                print(f'Argumen GUI PID {pid:04x} {label}; snapshot {snapshot}, baris {line}; ' +
                      '; '.join(name + ': ' + ('terlihat' if found else 'tidak ada pada snapshot') for name, found in flags.items()))
        if not any(entry[0] == 'main' for _, entry in records):
            print('Argumen GUI utama belum tertangkap. Status launcher hanya permintaan; argumen child tidak membuktikan flag pada GUI utama.')


def inspect_log(f, pids=None, uipids=None, full=False, max_bytes=96*1024**2):
    # Discover executable identities in the whole log: their loaddll entries often
    # precede the bounded detailed trace, especially after a long media session.
    tag = re.compile(r'(?:^|:)([0-9a-f]{4,8}):([0-9a-f]{4,8}):(?:trace|err|warn|fixme):', re.I)
    loaded = re.compile(r'Loaded L?"([^"\r\n]+)" at (?:0x)?[a-f0-9]+: (native|builtin)', re.I)
    expected = set(pids or ())
    gui = set(uipids or ())
    renderer = set()
    observed = set()
    loads = set()
    process_snapshots = ProcessSnapshots()
    with f.open('rb') as handle:
        for line_number, row in enumerate(handle, 1):
            process_snapshots.feed(row, line_number)
            if b':loaddll:' not in row:
                continue
            line = row[:8192].decode('utf8', 'replace')
            match, module = tag.search(line), loaded.search(line)
            if not match or not module:
                continue
            pid = int(match[1], 16)
            observed.add(pid)
            name = re.split(r'[\\/]', module[1])[-1]
            if not re.fullmatch(r'[A-Za-z0-9_.-]{1,128}', name):
                continue
            if name.lower() in ('wallpaper64.exe', 'wallpaper32.exe'):
                renderer.add(pid)
            elif name.lower() == 'wallpaperui.exe':
                gui.add(pid)
            if name.lower() in ('mfmediaengine.dll', 'mfreadwrite.dll', 'we_mfbase.dll', 'we_video_engine.dll',
                                'mfplat.dll', 'mf.dll', 'evr.dll', 'kernelbase.dll', 'd3d9.dll', 'd3d11.dll', 'dxgi.dll',
                                'userenv.dll', 'we_userenv_orig.dll'):
                loads.add((pid, name[:-4], module[2].lower()))
    gui.update(process_snapshots.records)
    with f.open('rb') as handle:
        for line in handle.read(8192).decode('utf8', 'replace').splitlines():
            if line.startswith('Proton:'):
                print(line[:140])
    if expected and renderer and not expected.intersection(renderer):
        print('PID renderer log Proton berbeda, abaikan log ini. Periksa launch.log dan session.log.')
        return
    selected = (expected or renderer) | gui
    # A log with no identities remains readable for older versions, but is not
    # used to assign an unknown PID to the GUI or the renderer.
    frame = re.compile(r'backtrace:\s*[a-f0-9]+:\s*L"([a-z0-9_.-]+)"\s*\+\s*(?:0x)?([a-f0-9]+)', re.I)
    fault = re.compile(r'(dispatch_exception code=|Unhandled exception code )([0-9a-f]+).*?addr[= ](?:0x)?([a-f0-9]+)', re.I)
    media = re.compile(r':(?:warn|err|fixme):(mf\w*|winegstreamer|d3dkmt|d3d11|dxgi):([a-z0-9_]+)', re.I)
    calls = re.compile(r':(?:trace|warn|err|fixme):(mf[a-z0-9_]*|winegstreamer):([a-z0-9_]+)', re.I)
    recent, import_recent, snapshots, frames = {}, {}, {}, {}
    events, loader_events = {}, {}
    traced, seen = set(), set()
    waiting_subcode={}
    fast_codes={}
    media_events = deque(maxlen=16)
    with f.open('rb') as handle:
        detailed_start = 0 if full else max(0, f.stat().st_size - max_bytes)
        if detailed_start:
            print('Exception/import dan identitas proses: seluruh log. Trace media: 96 MiB terakhir; --full mencakup trace media lebih awal.')
        offset = 0
        for row in handle:
            position = offset
            offset += len(row)
            if b':loaddll:' in row and b'Loaded ' in row:
                continue
            # Keep early GUI/renderer exceptions and loader failures even when
            # verbose media traffic pushes them outside the detailed tail.
            if position < detailed_start and not any(item in row for item in (b':seh:', b':module:', b':loaddll:')):
                continue
            if not any(item in row for item in (b':seh:', b':module:', b':loaddll:', b':warn:', b':err:', b':fixme:', b':trace:mf', b':trace:winegstreamer')):
                continue
            if b'unknown module' in row:
                continue
            line = row[:2000].decode('utf8', 'replace')
            match = tag.search(line)
            if not match:
                continue
            pid = int(match[1], 16)
            if selected and pid not in selected:
                continue
            seen.add(pid)
            key = f'{pid:04x}:{int(match[2], 16):04x}'
            log_time = re.match(r'([0-9]+[.][0-9]+):', line)
            tick = log_time[1] if log_time else ''
            evidence = import_evidence(line)
            if evidence:
                bucket = loader_events.setdefault(pid, deque(maxlen=12))
                record = key + ' ' + evidence
                if record not in bucket:
                    bucket.append(record)
                history = import_recent.setdefault(key, deque(maxlen=6))
                observation = (evidence, tick)
                if not history or history[-1][0] != evidence:
                    history.append(observation)
                else:
                    history[-1] = observation
            api = calls.search(line)
            if api:
                if ':trace:' in line:
                    traced.add(pid)
                seq = recent.setdefault(key, deque(maxlen=16))
                name = api[1] + '!' + api[2]
                if api[2] == 'resolver_get_bytestream_handler':
                    if 'url_ext (null) mimeW (null)' in line:
                        name += '[tanpa ekstensi dan MIME]'
                    elif 'video/mp4' in line:
                        name += '[video/mp4]'
                if not seq or name != seq[-1]:
                    seq.append(name)
            # Match only parameter zero on the same process/thread immediately
            # following a fast-fail dispatch. Never log other parameter values.
            if ':seh:dispatch_exception ' in line:
                pending=waiting_subcode.pop(key,None)
                if pending is not None:
                    param=re.search(r'dispatch_exception info\[0\]\s*=\s*(?:0x)?([0-9a-f]{1,16})\b',line,re.I)
                    if param and int(param[1],16)<=0xffffffff:
                        fast_codes[id(pending)]=(pending,int(param[1],16))
            exception = fault.search(line)
            if exception:
                ip, code = int(exception[3], 16), exception[2].lower()
                unhandled = 'unhandled' in exception[1].lower()
                if not unhandled and (ip < 0x10000 or code not in ('80000003', 'c0000005', 'c06d007e', 'c06d007f', 'c000001d', 'c0000409', 'c00000fd')):
                    continue
                if not unhandled or key not in frames:
                    frames[key] = []
                if not unhandled or key not in snapshots:
                    snapshots[key] = (tuple(recent.get(key, ())), tuple(import_recent.get(key, ())))
                event = (key, code, ip, unhandled, frames[key], snapshots[key], tick)
                if code=='c0000409' and not unhandled:waiting_subcode[key]=event
                events.setdefault(pid, deque(maxlen=20)).append(event)
                continue
            item = frame.search(line)
            if item and key in frames:
                bucket = frames[key]
                entry = item[1] + '+' + hex(int(item[2], 16))
                if len(bucket) < 15 and entry not in bucket:
                    bucket.append(entry)
                    if item[1].lower() == 'mfplat.dll':
                        label = label_mf(int(item[2], 16))
                        if label:
                            bucket.append('(' + label + ')')
                continue
            item = media.search(line)
            if item:
                record = key + ' ' + item[1] + '.' + item[2]
                if record not in media_events:
                    media_events.append(record)
    dllpids = {pid for pid, name, kind in loads if name.lower() == 'mfreadwrite'}
    if expected and not renderer and dllpids and not (dllpids | seen).intersection(expected):
        print('PID renderer log Proton berbeda, abaikan log ini. Periksa launch.log dan session.log.')
        return
    if expected and not (seen | renderer | observed).intersection(expected):
        print('PID renderer belum terlihat di potongan Proton.')
    for pid in sorted(gui):
        print(f'Proses GUI PID {pid:04x} wallpaperui.exe arsitektur {process_architecture(root / "bin/wallpaperui.exe")}')
    if expected and not gui:
        print('PID GUI belum diketahui; aktifkan +loaddll atau gunakan panel yang mencatat Tracking GUI PID.')
    process_snapshots.print_selected(selected)
    for pid, name, kind in sorted(loads):
        if not selected or pid in selected:
            print(f'DLL PID {pid:04x} {name} {kind}' + (' (GUI)' if pid in gui else ''))
    for pid in sorted(loader_events):
        print('Import/delay-load (lookup dapat opsional; tanpa path)', *loader_events[pid], sep='\n')
    if media_events:
        print('Media/GPU (aktivitas, bukan bukti penyebab)', *media_events, sep='\n')
    if not any(kind == 'native' and name.lower() in ('we_video_engine', 'mfmediaengine') and
               (not expected or pid in expected) for pid, name, kind in loads):
        print('DLL video native tidak terdeteksi dalam log yang dipindai; periksa status COM dan log decoder.')
    if not events:
        print('Tidak ada exception terpilih dalam bagian log ini.')
    if traced:
        print('Trace media terdeteksi')
    # Retain a separate bounded history for each process, so later repeated
    # renderer exceptions cannot evict the earlier GUI failure.
    for pid in sorted(events, key=lambda item: (item not in gui, item)):
        role = 'GUI' if pid in gui else ('renderer' if pid in expected | renderer else 'belum dipetakan')
        print(f'Exception proses {role} PID {pid:04x}, urutan log')
        for event in list(events[pid])[-7:]:
            key, code, ip, unhandled, stack, history, tick=event
            media_history, imports = history
            if media_history and (not unhandled or not stack):
                print('Media pada thread', key, 'sebelum exception')
                print(' -> '.join(media_history))
            if imports and (not unhandled or not stack):
                print('Import pada thread', key, 'sebelum exception')
                print(' -> '.join(evidence + (' [log-time=' + at + ']' if at else ' [waktu tidak tercatat]')
                                  for evidence, at in imports))
                if code == '80000003':
                    print('Riwayat lookup pada thread yang sama; kedekatan waktu belum membuktikan penyebab breakpoint.')
            labels = []
            if code=='c0000409':
                labels.append('fast-fail')
                if id(event) in fast_codes:labels.append('subcode='+str(fast_codes[id(event)][1]))
            if code == '80000003':
                labels.append('breakpoint (unhandled)' if unhandled else 'breakpoint (not necessarily unhandled)')
            print(key, 'unhandled' if unhandled else 'dispatch', code, hex(ip), *(['log-time=' + tick] if tick else []), *labels)
            if not unhandled and stack:
                print('  ', *stack)
            if code in ('c06d007e', 'c06d007f') and not any('DLL=' in item and 'symbol=' in item for item, _ in imports):
                print('Exception delay-load tercatat; DLL dan fungsi yang gagal belum teridentifikasi bersama.')
def inspect_decoder(data, pids, full=False):
    # A launch boundary excludes jobs from an earlier invocation of the host.
    boundaries = [index for index, line in enumerate(data) if re.fullmatch(r'--- WE (?:Video \d+|Bridge) launch ---', line)]
    if boundaries:
        data = data[boundaries[-1] + 1:]
    readers = deque(maxlen=160)
    engine = deque(maxlen=48 if full else 24)
    layers = {}
    engine_labels = {
        'Video class', 'Create engine flags', 'Route scene', 'Route video', 'Stream bytes expected',
        'Decoder job', 'EngineEx acquired', 'SetSourceFromByteStream', 'SetSource local file',
        'Engine released', 'First video tick', 'D3D11 uploads hex', 'HWND blits hex',
        'Decoder unavailable state', 'Missing Texture2D', 'Unsupported texture format', 'HWND blit failed',
        'Decode failed', 'Length unavailable', 'Invalid length', 'MP4 bytes hex', 'File bytes hex',
        'Unsupported local source', 'Source open error', 'Callback unavailable', 'Playback HWND attribute',
        'Source position high', 'Source position low', 'Source length high', 'Source length low',
        'Source position hr', 'Source rewind hr', 'Source rewind verify hr', 'Source restore hr',
        'Source restore verify hr', 'Source result hr', 'Source position', 'Source length',
        'Source rewind position', 'Source restored position', 'Source length hr', 'Source read hr',
        'Source position outside length', 'Source invalid read count',
        'Source position recovery begin', 'Source seek current first hr', 'Source seek current first position',
        'Source seek current second hr', 'Source seek current second position', 'Source seek current validation hr',
        'Source position recovered',
    }
    reader_pattern = re.compile(r'Reader ([a-f0-9]{8}) ([A-Za-z][A-Za-z0-9 -]{0,70}) ([a-f0-9]{8}|[a-f0-9]{16})(?: tid ([a-f0-9]{8}) tick ([a-f0-9]{16}))?')
    audio_pattern = re.compile(r'AUDIO (?:track [01] force mute [01]|available (?:ffplay|mpv)|controls active gain rate \d+ \d+ \d+|start ms gain rate \d+ \d+ \d+|stopped \d+ \d+ \d+|player exit -?\d+|no mpv or ffplay|ERROR [A-Za-z]+)')
    for line in data:
        event = re.fullmatch(r'Video Texture [|] (?:video|bin|wallpaper_engine) ([a-f0-9]{8}) (.*)', line)
        if event and (not pids or int(event[1], 16) in pids):
            message = event[2]
            reader = reader_pattern.fullmatch(message)
            if reader:
                readers.append((event[1], message))
            else:
                record = re.fullmatch(r'([A-Za-z][A-Za-z0-9 -]+) ([a-f0-9]{8}|[a-f0-9]{16})', message)
                if record and record[1] in engine_labels:
                    engine.append((event[1], message))
        job = re.fullmatch(r'Video Texture [|] (vt-([a-f0-9]{8})[a-f0-9]{16})(?:[.]job)? (.*)', line)
        if not job or (pids and int(job[2], 16) not in pids):
            continue
        summary = layers.setdefault(job[1], {'source': '?', 'count': 0, 'change': False, 'sent': 'belum tercatat', 'audio': deque(maxlen=8), 'errors': deque(maxlen=3)})
        message = job[3]
        if re.fullmatch(r'\d+ \d+ [0-9./]+ fps [0-9.eE+-]+ s', message):
            summary['source'] = message
        checkpoint = re.match(r'(?:decoded|ended) ([0-9]+)\b', message)
        if checkpoint:
            summary['count'] = checkpoint[1]
            counts = re.search(r'\bD3D11 [0-9]+ HWND [0-9]+\b', message)
            if counts:
                summary['sent'] = counts[0]
        if re.fullmatch(r'FRAME CHANGE \d+ \d+ (?:rgba|bgra)', message):
            summary['change'] = True
        if audio_pattern.fullmatch(message):
            if not summary['audio'] or summary['audio'][-1] != message:
                summary['audio'].append(message)
        if message.startswith('ERROR '):
            # subprocess exceptions may embed a command line, media path or URL.
            # Keep only our known constant failure messages; retain all other
            # details in the local decoder.log rather than copying them to chat.
            known = ('Container tidak didukung (MP4/MOV atau Matroska/WebM)', 'Ukuran tidak didukung',
                     'Durasi tidak valid', 'Frame di luar durasi', 'Frame FFmpeg tidak lengkap', 'Bukan file lokal')
            detail = message[6:] if message[6:] in known else '(detail tersimpan di decoder.log lokal)'
            summary['errors'].append('ERROR ' + detail)
    print('Ringkasan host. Reader, peristiwa engine dan job decoder mempunyai identitas terpisah.')
    for line in [s for s in data if re.fullmatch(
            r'Video Texture [|] EXPORT (?:input \d+ \d+ \d+ \d+ \d+ threads \d+ max feeds/s [\d.]+|desktop [01] filters \d+ rate_pct [\d.]+|color enabled [01] brs [\d.-]+ con [\d.-]+ sa [\d.-]+ hue [\d.-]+ scheme [01] lut [01]|FFmpeg before finalize \d+ frames, rchar \d+ read_bytes \d+ elapsed_s [\d.]+)',s)][-9:]:
        print(line.split('| ',1)[1])
    guard_lines=[s for s in data if re.fullmatch(
        r'Video Texture [|] EXPORT guard [a-z_]{1,24} available_mib=-?\d+ psi_full_pct=-?\d+ rss_mib=-?\d+ storage_mib=-?\d+ cpu=-?\d+ gpu=-?\d+ junction=-?\d+(?: swap_mib=-?\d+ io_full_pct=-?\d+ vram_pct=-?\d+ unix_s=\d+)?',s)]
    active=[s for s in guard_lines if ' guard after ' not in s]
    after=[s for s in guard_lines if ' guard after ' in s]
    for line in active[-4:]+after[-3:]:print(line.split('| ',1)[1])
    if readers:
        print('Tahap reader renderer, urutan log; nilai heksadesimal, tick monoton bila tersedia')
        # Include recent failures with their preceding position/status records.
        ids = list(dict.fromkeys((pid, row.split()[1]) for pid, row in readers))[-6:]
        for pid, row in readers:
            if (pid, row.split()[1]) in ids:
                print(row, 'PID', pid)
    if engine:
        print('Peristiwa engine menurut urutan log (PID saja; tidak dipetakan ke satu engine atau job)')
        for pid, row in engine:
            print('Engine PID', pid, row)
    elif layers:
        print('Job decoder terlihat; peristiwa engine belum ada dalam potongan log.')
    else:
        print('Belum ada Create engine flags dari renderer.')
    for name, info in list(layers.items())[-(20 if full else 8):]:
        print(name, info['source'], 'checkpoint', info['count'], 'perubahan piksel', info['change'], info['sent'])
        for row in (*info['audio'], *info['errors']):
            print(name, row)
    return bool(readers)


def inspect_gui_probe(file, start):
    """Print only the probe protocol, never arbitrary Proton output or paths."""
    found = False
    if file.is_file() and file.stat().st_mtime >= start - 2:
        for row in tail(file, 65536):
            if re.fullmatch(r'GUI_USERENV_PROBE (?:PASS(?:: SID vectors, invalid arguments, alias exports and environment block)?|FAIL stage=0x[0-9a-f]{8} status=0x[0-9a-f]{8})', row):
                print(row)
                found = True
    if not found:
        print('Probe GUI belum menghasilkan status PASS/FAIL untuk sesi ini; periksa gui/probe.log lokal.')


def main():
    import argparse
    global root,panel
    parser=argparse.ArgumentParser(description='Read-only WE GUI diagnostics; no DLL, prefix or running process is changed.')
    parser.add_argument('--we',type=Path,help='Path to wallpaper_engine; read its we-bridge logs without installing this tool there.')
    parser.add_argument('--full',action='store_true',help='Keep detailed session tail and full media history.')
    parser.add_argument('--mf',action='store_true',help='Inspect the known mfplat offset against the selected local prefix.')
    args=parser.parse_args()
    if args.we is not None:
        root=args.we.expanduser().resolve()
        panel=root/'we-bridge'
        if not root.is_dir():parser.error('Folder wallpaper_engine tidak ditemukan: '+str(root))
        if not panel.is_dir():parser.error('Folder we-bridge tidak ditemukan di instalasi yang dipilih.')
    if args.mf:
        print('mfplat.dll + 0x265fd (log GE lama), kandidat dari prefix saat ini',label_mf(0x265fd) or 'tidak ada kecocokan pasti')
        return
    try:
        status=panel/'auto-status.json'
        if not status.is_symlink() and status.is_file() and status.stat().st_size<2048:
            info=json.loads(status.read_bytes())
            keys=('gui_saved','event_count','accepted','unmatched','native_saved','repairs','pending')
            if isinstance(info,dict) and all(type(info.get(k)) is int for k in keys):
                print('Settings host terakhir','direct' if info.get('mode')=='direct' else 'MSAA',*(f'{k}={info[k]}' for k in keys))
                print('Settings snapshot',*(f'{k}={info[k]}' for k in ('restored','export_requests','scene_matched','scene_skipped') if type(info.get(k)) is int))
                if info.get('status')=='retry':print('Settings belum disimpan, periksa terminal host.')
    except (OSError,ValueError):pass
    launch=panel/'launch.log'
    if not launch.is_file():sys.exit('Belum ada launch.log di we-bridge.')
    start=launch.stat().st_mtime
    print('WE Bridge GUI diagnostics',stamp(launch))
    launch_lines=tail(launch,65536)
    if any(row.startswith('GUI probe only;') for row in launch_lines):
        print('Sesi uji GUI saja. Wallpaper Engine tidak dijalankan oleh probe.')
        inspect_gui_probe(panel/'gui/probe.log',start)
        return
    pids=set()
    uipids=set()
    lines=[]
    omitted=(0,0)
    session=panel/'session.log'
    if session.is_file() and session.stat().st_mtime>=start-2:
        if args.full:
            lines=tail(session,65536)
        else:
            with session.open(encoding='utf8',errors='replace') as handle:
                lines,omitted=compact_session(handle)
        # PID announcements are usually at startup, before a long window log's
        # tail. Keep process identity even when only recent windows are printed.
        with session.open(encoding='utf8',errors='replace') as handle:
            for row in handle:
                m=re.search(r'Tracking renderer PID = (\d+)',row)
                if m:pids.add(int(m[1]))
                m=re.search(r'Tracking GUI PID = (\d+)',row)
                if m:uipids.add(int(m[1]))
        if any('WPEVideoWallpaper' in line for line in lines):
            print('WPEVideoWallpaper masih muncul. Periksa keberhasilan reader dan DLL yang benar-benar dimuat, sekalipun Scene DX11 sudah dipilih.')
    if 'Media trace enabled' in '\n'.join(launch_lines):
        print('Trace-media aktif; gunakan logging ringan untuk pengukuran performa.')
    for f in [launch,session]:
        if not f.exists() or f.stat().st_mtime<start-2:continue
        if f==session and any(omitted):
            print(f'Ringkasan session: {omitted[0]} peristiwa lifecycle tengah dan {omitted[1]} observasi jendela diringkas; --full menampilkan detail tail sesi.')
        for row in (launch_lines if f==launch else lines):
            if any(label in row for label in ('Renderer exit code = ', 'GUI exit code = ')) and row.split()[-1].isdigit():
                print(row,hex(int(row.split()[-1])))
                continue
            if f==launch or any(k in row for k in SESSION_CRITICAL+SESSION_WINDOWS):
                print(''.join(ch for ch in row if ch.isprintable())[:160])
    early=next((r for r in lines if 'Video COM failed - WE not started' in r or 'Video COM session check failed' in r),None)
    if early and not pids:
        print('Wallpaper Engine belum dijalankan. Proses Proton lain tidak dianalisis.')
        code=early.rsplit('=',1)[-1].strip()
        if 'session check' in early:
            print('Sesi WE lain masih aktif.' if code=='170' else 'Pemeriksaan proses tidak selesai.')
        elif code=='183':
            print('Registrasi COM tidak cocok atau cadangan asli tidak ada. Jangan hapus prefix.')
        elif code=='13':
            print('Nilai registrasi COM atau cadangannya tidak dikenali.')
        return
    if not pids and any('Video COM cleanup status' in r for r in lines) and not any('Video COM registration status' in r for r in lines):
        print('Sesi pembersihan saja.')
        return
    for folder in ((root,root/'bin',panel/'video') if args.full else ()):
        video=folder/'we-video.log'
        if video.is_file() and video.stat().st_mtime>=start-1:
            print('Decoder',folder.name,'(akhir log, bisa mencakup sesi sebelumnya)')
            for row in tail(video,4096)[-24:]:
                if re.fullmatch(r'[a-zA-Z0-9 _.,=-]{1,130}',row):print(row)
    dlog=panel/'decoder.log'
    if dlog.is_file() and dlog.stat().st_mtime>=start-1:
        readers = inspect_decoder(tail(dlog, 1024*1024), pids, args.full)
        if not readers and any(re.search(r'Reader v\d+', row) for row in tail(launch, 4096)):
            print('Belum ada panggilan reader dalam log sesi ini.')
    writer=root/'bin/we-export.log'
    cursor=next((int(v.split(' = ')[1]) for v in launch_lines if re.fullmatch(r'Writer log offset = [0-9]{1,18}',v)),None)
    rows=[]
    if not writer.is_symlink() and writer.is_file() and writer.stat().st_mtime>=start-1:
        size=writer.stat().st_size
        if cursor is None or cursor>size:
            rows=tail(writer,3500)
            print('Writer, akhir log (termasuk kemungkinan sesi sebelumnya)')
        elif size>cursor:
            with writer.open('rb') as source:
                source.seek(max(cursor,size-3500))
                rows=source.read(3500).decode('ascii','replace').splitlines()
            print('Writer sesi saat ini')
        for line in rows[-10:]:
            if re.fullmatch(r'[A-Za-z0-9 .,()=/_-]{1,175}',line):print(line)
    if not rows:print('Tidak ada aktivitas writer MP4 baru yang teramati.')
    # A process exit code alone cannot identify a faulting module. Do not
    # label it as an encoder or renderer failure without their own evidence.
    if any(re.search(r'GUI exit code = 3221225477(?:\s|$)', row) for row in lines):
        print('PERINGATAN: wallpaperui.exe keluar 0xc0000005 (access violation).')
        print('Renderer/ekspor belum terbukti bermasalah dalam sesi ini.')
        print('Tanpa dump baru/trace SEH, modul penyebab GUI belum diketahui.')
    if any('GUI exit code = 3221226505' in row for row in lines):
        print('GUI berhenti dengan fast-fail 0xc0000409. Periksa subcode dan modul pada exception GUI.')
    ds=[f for folder in (root,root/'bin') for pattern in ('wallpaper64*.mdmp','wallpaperui*.mdmp','wallpaper32*.mdmp') for f in folder.glob(pattern) if f.stat().st_mtime>=start-1]
    if not ds:print('Tidak ada dump baru.')
    for f in sorted(ds,key=lambda f:f.stat().st_mtime)[-3:]:
        try:meta=dump(f)
        except (OSError,struct.error):meta='metadata tidak lengkap'
        print('Dump',f.name[:90],stamp(f),f.stat().st_size,'bytes',meta)
    f=panel/'steam-431960.log'
    if f.is_file() and f.stat().st_mtime>=start-3:inspect_log(f,pids,uipids,args.full)
    else:print('Tidak ada log Proton baru di we-bridge.')
if __name__=='__main__':main()
