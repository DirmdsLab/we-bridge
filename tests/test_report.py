from pathlib import Path
import subprocess,sys,tempfile,shutil,contextlib,importlib.util,io,struct,os,re
project=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(project))
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)/'we-panel-v2'
    p.mkdir()
    shutil.copy(Path(__file__).resolve().parents[1]/'report.py',p)
    shutil.copy(project/'dumpinfo.py',p)
    (p/'launch.log').write_text('Started')
    (p/'session.log').write_text('1000 ms | Sending -control (1=stop,2=pause,3=play) = 1')
    (p.parent/'wallpaper64_test.mdmp').touch()
    (p/'steam-431960.log').write_text("""Proton: 1798252491 GE-Proton11-20
8864.499:01b0:0658:trace:seh:dispatch_exception code=c0000005 (EXCEPTION_ACCESS_VIOLATION) flags=0 addr=00006FFFFB5A20AD
8864.499:01b0:0658:warn:seh:virtual_unwind backtrace: 00006FFFFB5A20AD: L"wallpaper64.exe" + 00000000001120AD.
8864.836:01b0:05d8:trace:seh:dispatch_exception code=c0000005 (EXCEPTION_ACCESS_VIOLATION) flags=0 addr=00006FFFFB9CD6F1
8864.836:01b0:05d8:warn:seh:virtual_unwind backtrace: 00006FFFFB9CD6F1: L"wallpaper64.exe" + 000000000053D6F1.
8864.836:01b0:05d8:warn:seh:virtual_unwind backtrace: 00006FFFFBD765FD: L"mfplat.dll" + 00000000000265FD.
8864.845:01b0:05d8:warn:seh:virtual_unwind backtrace: 003A090000650D00: unknown module.
8864.845:01b0:05d8:err:seh:NtRaiseException Unhandled exception code c0000005 flags 0 addr 0x6ffffb9cd6f1
""")
    out=subprocess.check_output([sys.executable,str(p/'report.py')],text=True)
    print(out)
    for token in ['Sending -control','metadata tidak lengkap','GE-Proton11-20','wallpaper64.exe+0x1120ad','wallpaper64.exe+0x53d6f1','mfplat.dll+0x265fd','unhandled c0000005']:
        assert token in out,token
    assert 'unknown module' not in out
    (p/'session.log').write_text('Tracking renderer PID = 432\nRenderer exit code = 3221225477\n')
    log=p/'steam-431960.log'
    old=log.read_text()
    log.write_text('9000.000:01cc:01cd:trace:loaddll:build_module Loaded L"S:\\wallpaper64.exe" at 7000: native\n')
    out=subprocess.check_output([sys.executable,str(p/'report.py')],text=True)
    assert 'PID renderer log Proton berbeda' in out
    log.write_text('8864.001:01b0:05d8:trace:mfplat:MFCreateMFByteStreamOnStream example-file\n8864.002:009c:05d8:trace:mfplat:not_a_match other\n'+old)
    out=subprocess.check_output([sys.executable,str(p/'report.py')],text=True)
    assert 'mfplat!MFCreateMFByteStreamOnStream' in out and 'not_a_match' not in out and 'example-file' not in out
    print('Report: correct renderer, media thread, sanitized method name')
    (p/'session.log').write_text('Video COM registration status = 183\nVideo COM failed - WE not started = 183\n')
    out=subprocess.check_output([sys.executable,str(p/'report.py')],text=True)
    assert '183' in out and 'belum dijalankan' in out and 'c0000005' not in out
    print('183 startup diagnostics passed')
    (p/'session.log').write_text('Tracking renderer PID = 432\n')
    (p/'decoder.log').write_text("""Video Texture | vt-000001b001d5280d00000001 decoded 30 oldsession
Video Texture | wallpaper_engine 000001b0 Reader 00000001 oldring 00000000
--- WE Video 8 launch ---
Video Texture | wallpaper_engine 000001b0 Reader 00000001 snapshot begin 00000000
Video Texture | wallpaper_engine 000001b0 Reader 00000001 result hr 00000000
Video Texture | wallpaper_engine 000001cc Reader 00000003 unrelated 00000000
Video Texture | vt-000001b001d594b000000001 960 540 20 fps 26.8 s
Video Texture | vt-000001b001d594b000000001 decoded 1 index 0 bgra D3D11 0 HWND 0
Video Texture | vt-000001b001d594b000000001 FRAME CHANGE 0 8 rgba
Video Texture | vt-000001b001d594b000000001 ended 120 D3D11 118 HWND 0
Video Texture | vt-000001b001d5973900000002 960 540 20 fps 60.097222 s
Video Texture | vt-000001b001d5973900000002 decoded 1 index 0 bgra D3D11 0 HWND 0
""")
    out=subprocess.check_output([sys.executable,str(p/'report.py')],text=True)
    for t in ['oldsession','oldring','unrelated','01d5280d']:assert t not in out,t
    for t in ['Reader 00000001 result hr 00000000','perubahan piksel False D3D11 0','perubahan piksel True D3D11 118']:assert t in out,t
    print('Launch marker + reader status + independent layer accounting passed')

    # Synthetic process IDs and export names; exception codes/TIDs/EVR offsets
    # match the failure shapes captured in the v8 handoff.
    (p/'decoder.log').unlink()
    (p/'session.log').write_text('Tracking renderer PID = 456\n')
    identities='''1.000:01c8:01cc:trace:loaddll:build_module Loaded L"S:\\private\\wallpaper64.exe" at 7000: native
1.001:024c:029c:trace:loaddll:build_module Loaded L"S:\\private\\bin\\wallpaperui.exe" at 8000: native
1.002:024c:029c:trace:loaddll:build_module Loaded L"S:\\private\\bin\\MFReadWrite.dll" at 9000: native
1.003:01c8:01cc:trace:loaddll:build_module Loaded L"S:\\private\\we_video_engine.dll" at a000: native
'''
    gui='''186.000:024c:029c:err:module:LdrGetProcedureAddress "MissingDemoExport" (ordinal 0) in L"C:\\private-user\\example.dll" not found; https://private.example/secret
186.001:024c:029c:trace:seh:dispatch_exception code=c06d007f flags=0 addr=00006FFFFFB9D987
186.001:024c:029c:warn:seh:virtual_unwind backtrace: 00006FFFFFB9D987: L"kernelbase.dll" + 000000000001D987.
186.002:024c:029c:warn:seh:virtual_unwind backtrace: 0000000012345678: L"wallpaperui.exe" + 0000000000001234.
'''
    renderer='''221.000:01c8:088c:trace:mfplat:video_presenter_process_input sample private-file
221.001:01c8:088c:trace:mfplat:d3d9_surface_buffer_gs_GetService private-file
221.002:01c8:088c:trace:mfplat:memory_buffer_Release sample
221.003:01c8:088c:trace:seh:dispatch_exception code=c0000005 flags=0 addr=00006FFFE0BFC2D4
221.003:01c8:088c:warn:seh:virtual_unwind backtrace: 00006FFFE0BFC2D4: L"evr.dll" + 000000000001C2D4.
221.004:01c8:088c:warn:seh:virtual_unwind backtrace: 00006FFFE0BF90EF: L"evr.dll" + 00000000000190EF.
'''
    unrelated='''222.000:0999:029c:err:module:LdrGetProcedureAddress "UnrelatedSecret" in L"C:\\secret\\other.dll" not found
222.001:0999:029c:trace:seh:dispatch_exception code=c06d007f flags=0 addr=0000000012345678
'''
    log.write_text(identities+gui+renderer*24+unrelated)
    out=subprocess.check_output([sys.executable,str(p/'report.py')],text=True)
    for token in ['Exception proses GUI PID 024c','024c:029c dispatch c06d007f','wallpaperui.exe+0x1234',
                  'Exception proses renderer PID 01c8','01c8:088c dispatch c0000005','evr.dll+0x1c2d4',
                  'mfplat!d3d9_surface_buffer_gs_GetService','DLL=example.dll','symbol=MissingDemoExport',
                  'DLL PID 024c MFReadWrite native (GUI)']:
        assert token in out,token
    for token in ['private-user','private.example','private-file','UnrelatedSecret','0999:029c']:
        assert token not in out,token
    assert out.index('024c:029c dispatch')<out.index('01c8:088c dispatch')
    print('Earlier GUI crash retained independently of repeated renderer EVR failures; imports sanitized')

    # Panel PID discovery also works if the log does not contain GUI loaddll.
    (p/'session.log').write_text('Tracking renderer PID = 456\nTracking GUI PID = 588\nGUI exit code = 3228369023\n'+'0 ms | heartbeat\n'*5000)
    log.write_text(gui+renderer)
    out=subprocess.check_output([sys.executable,str(p/'report.py'),'--full'],text=True)
    assert 'Exception proses GUI PID 024c' in out and 'Exception proses renderer PID 01c8' in out
    assert 'PID GUI belum diketahui' not in out
    print('Startup process identities survive long session tails and missing loaddll')

    # If the renderer belongs to another run, its GUI must not be mixed in.
    (p/'session.log').write_text('Tracking renderer PID = 432\n')
    log.write_text(identities+gui+renderer)
    out=subprocess.check_output([sys.executable,str(p/'report.py'),'--full'],text=True)
    assert 'PID renderer log Proton berbeda' in out
    assert 'dispatch c06d007f' not in out and 'dispatch c0000005' not in out
    (p/'session.log').write_text('Requested action = 0\n')
    out=subprocess.check_output([sys.executable,str(p/'report.py')],text=True)
    assert 'Exception proses GUI PID 024c' in out and 'Exception proses renderer PID 01c8' in out
    print('Stale sessions rejected; discovered GUI and renderer both retained without panel IDs')

    # Exercise bounded scanning without allocating a 96 MiB fixture.
    spec=importlib.util.spec_from_file_location('we_report',Path(__file__).resolve().parents[1]/'report.py')
    report=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(report)
    early_media='185.000:024c:029c:trace:mfplat:early_gui_media_call private-filename\n'
    log.write_text(identities+early_media+gui+'noise\n'*3000+renderer)
    captured=io.StringIO()
    with contextlib.redirect_stdout(captured):report.inspect_log(log,{456},max_bytes=2000)
    out=captured.getvalue()
    assert 'Proses GUI PID 024c' in out and '--full' in out
    assert 'dispatch c06d007f' in out and 'dispatch c0000005' in out
    assert 'early_gui_media_call' not in out
    captured=io.StringIO()
    with contextlib.redirect_stdout(captured):report.inspect_log(log,{456},full=True,max_bytes=2000)
    assert 'dispatch c06d007f' in captured.getvalue()
    assert 'mfplat!early_gui_media_call' in captured.getvalue()
    print('Whole-log identities/exceptions/imports, bounded default media history and complete --full trace passed')

    # Unknown function evidence must stay unknown rather than borrow another
    # thread's loader error or infer a function from kernelbase's fault address.
    log.write_text(identities+gui.replace(':029c:err:module:',':0200:err:module:')+renderer)
    captured=io.StringIO()
    with contextlib.redirect_stdout(captured):report.inspect_log(log,{456})
    assert 'DLL dan fungsi yang gagal belum teridentifikasi bersama' in captured.getvalue()

    (p/'session.log').write_text('Tracking renderer PID = 456\n')
    (p/'decoder.log').write_text('''--- WE Video 8 launch ---
Video Texture | video 000001c8 Create engine flags 00000011
--- WE Video 9 launch ---
Video Texture | wallpaper_engine 000001c8 Reader 0000000c length hr 00000000 tid 0000088c tick 0000000012345678
Video Texture | wallpaper_engine 000001c8 Reader 0000000c length bytes 00000000008ce40c tid 0000088c tick 0000000012345679
Video Texture | wallpaper_engine 000001c8 Reader 0000000c position hr 00000000 tid 0000088c tick 000000001234567a
Video Texture | wallpaper_engine 000001c8 Reader 0000000c position bytes ffffffffffffffff tid 0000088c tick 000000001234567b
Video Texture | wallpaper_engine 000001c8 Reader 0000000c position out of range ffffffffffffffff tid 0000088c tick 000000001234567c
Video Texture | wallpaper_engine 000001c8 Reader 0000000c result hr 80004005 tid 0000088c tick 000000001234567d
Video Texture | wallpaper_engine 000001c8 Reader 0000000d snapshot begin 00000000
Video Texture | wallpaper_engine 000001c8 Reader 0000000d result hr 00000000
Video Texture | video 000001c8 Create engine flags 00000016
Video Texture | video 000001c8 Route scene 00000016
Video Texture | video 000001c8 Create engine flags 00000012
Video Texture | video 000001c8 Route video 00000012
Video Texture | video 000001c8 Source result hr 80004005
Video Texture | video 000001c8 Engine released 00000016
Video Texture | vt-000001c801e0e2ae00000005 960 540 20 fps 16.416667 s
Video Texture | vt-000001c801e0e2ae00000005 AUDIO track 1 force mute 0
Video Texture | vt-000001c801e0e2ae00000005 AUDIO available ffplay
Video Texture | vt-000001c801e0e2ae00000005 AUDIO start ms gain rate 3 500 1000
Video Texture | vt-000001c801e1e9c800000006 960 540 20 fps 17.983333 s
Video Texture | vt-000001c801e1e9c800000006 AUDIO track 0 force mute 0
Video Texture | vt-000001c801e1e9c800000006.job ERROR Command /home/private/movie.mp4 https://private.example/secret
Video Texture | vt-0000099901e0e2ae00000005 AUDIO available mpv
''')
    out=subprocess.check_output([sys.executable,str(p/'report.py'),'--full'],text=True)
    for token in ['position bytes ffffffffffffffff','length bytes 00000000008ce40c',
                  'result hr 80004005 tid 0000088c tick 000000001234567d',
                  'Reader 0000000d result hr 00000000','Engine PID 000001c8 Source result hr 80004005',
                  'vt-000001c801e0e2ae00000005 AUDIO start ms gain rate 3 500 1000',
                  'vt-000001c801e1e9c800000006 AUDIO track 0 force mute 0',
                  'vt-000001c801e1e9c800000006 ERROR (detail tersimpan di decoder.log lokal)']:
        assert token in out,token
    for token in ['Engine terakhir','Create engine flags 00000011','/home/private','private.example','vt-00000999']:
        assert token not in out,token
    assert out.index('Engine PID 000001c8 Route scene')<out.index('Engine PID 000001c8 Route video')
    print('v8/v9 reader formats, 64-bit positions and chronological engine evidence; audio belongs to each job')

    exe=p/'architecture.exe'
    b=bytearray(160)
    b[:2]=b'MZ'
    struct.pack_into('<I',b,60,128)
    struct.pack_into('<4sH',b,128,b'PE\0\0',0x8664)
    exe.write_bytes(b)
    assert report.process_architecture(exe)=='x64'
    struct.pack_into('<I',b,60,0xffffffff)
    exe.write_bytes(b)
    assert report.process_architecture(exe)=='tidak diketahui'
    print('PE architecture reads are bounded and do not execute the binary')

    # End-to-end report integration with captured DelayLoadInfo rather than a
    # guessed export name from a faulting kernelbase address.
    b=bytearray(32+3*12)
    struct.pack_into('<4sIII',b,0,b'MDMP',0xa793,3,32)
    exception=bytearray(168)
    struct.pack_into('<I',exception,0,0x029c)
    struct.pack_into('<I',exception,8,0xc06d007f)
    struct.pack_into('<Q',exception,24,0x6fffffb9d987)
    struct.pack_into('<I',exception,32,1)
    struct.pack_into('<Q',exception,40,0x1000)
    system=bytearray(56)
    struct.pack_into('<H',system,0,9)
    for index,(kind,data) in enumerate(((6,exception),(7,system))):
        struct.pack_into('<III',b,32+index*12,kind,len(data),len(b))
        b.extend(data)
    memory_offset=len(b)
    struct.pack_into('<III',b,56,5,52,memory_offset)
    b.extend(struct.pack('<I',3)+bytes(48))
    info=bytearray(72)
    struct.pack_into('<I',info,0,72)
    struct.pack_into('<Q',info,24,0x2000)
    struct.pack_into('<I',info,32,1)
    struct.pack_into('<Q',info,40,0x3000)
    struct.pack_into('<I',info,64,127)
    for index,(address,data) in enumerate(((0x1000,info),(0x2000,b'C:\\secret-user\\MFReadWrite.dll\0'),(0x3000,b'MissingDemoExport\0'))):
        struct.pack_into('<QII',b,memory_offset+4+index*16,address,len(data),len(b))
        b.extend(data)
    diagnostic=p/'diagnostic.mdmp'
    diagnostic.write_bytes(b)
    out=report.dump(diagnostic)
    assert 'TID 029c exception c06d007f' in out and 'arch=x64' in out
    assert 'delay-load=captured DLL=MFReadWrite.dll symbol=MissingDemoExport last-error=127' in out
    assert 'secret-user' not in out
    struct.pack_into('<I',b,memory_offset,0)
    diagnostic.write_bytes(b)
    out=report.dump(diagnostic)
    assert 'delay-load=unavailable' in out and 'MissingDemoExport' not in out
    print('Captured delay-load export integrated; unavailable memory stays unknown, without raw paths')

    # The new user log identifies this function on the actual failing thread;
    # retain it separately from the generic v8 fixture and report loaded aliases.
    (p/'session.log').write_text('Tracking renderer PID = 456\nTracking GUI PID = 588\nAttached class, visible WPEVideoWallpaper = 1\n')
    (p/'launch.log').write_text('WE Video 10 | Steam wrapper started\nMedia trace enabled, including module lookup failures\n')
    actual_gui=gui.replace('MissingDemoExport','DeriveAppContainerSidFromAppContainerName').replace('example.dll','USERENV.dll')
    log.write_text(identities+actual_gui+'''187.000:024c:029c:trace:loaddll:build_module Loaded L"S:\\private\\bin\\userenv.dll" at b000: native
187.001:024c:029c:trace:loaddll:build_module Loaded L"S:\\private\\bin\\we_userenv_orig.dll" at c000: builtin
''')
    (p/'decoder.log').write_text('''--- WE Video 10 launch ---
Video Texture | wallpaper_engine 000001c8 Reader 0000000f position bytes 76202c3165727574 tid 0000088c tick 0000000012345678
Video Texture | wallpaper_engine 000001c8 Reader 0000000f position recovery begin 00000000 tid 0000088c tick 0000000012345679
Video Texture | wallpaper_engine 000001c8 Reader 0000000f seek current first position 0000000000000011 tid 0000088c tick 000000001234567a
Video Texture | wallpaper_engine 000001c8 Reader 0000000f seek current second position 0000000000000011 tid 0000088c tick 000000001234567b
Video Texture | wallpaper_engine 000001c8 Reader 0000000f position recovered 0000000000000011 tid 0000088c tick 000000001234567c
Video Texture | video 000001c8 Source position recovery begin 00000000
Video Texture | video 000001c8 Source seek current first hr 00000000
Video Texture | video 000001c8 Source seek current second position 0000000000000011
Video Texture | video 000001c8 Source seek current validation hr 00000000
Video Texture | video 000001c8 Source position recovered 0000000000000011
''')
    out=subprocess.check_output([sys.executable,str(p/'report.py')],text=True)
    for token in ('symbol=DeriveAppContainerSidFromAppContainerName','DLL=USERENV.dll',
                  'DLL PID 024c userenv native (GUI)','DLL PID 024c we_userenv_orig builtin (GUI)',
                  'position bytes 76202c3165727574','position recovered 0000000000000011',
                  'Engine PID 000001c8 Source seek current validation hr 00000000',
                  'sekalipun Scene DX11 sudah dipilih','Trace-media aktif'):
        assert token in out,token
    assert 'private-user' not in out
    print('v10 recovered cursors, exact missing USERENV export, loaded alias and configured Scene DX11 diagnostics passed')

    # A standalone probe must not borrow a nearby older WE session's exception.
    (p/'gui').mkdir()
    probe=p/'gui/probe.log'
    (p/'launch.log').write_text('WE Video 10 | Steam wrapper started\nGUI probe only; output: private-path\n')
    probe.write_text('Proton diagnostic private-user\nGUI_USERENV_PROBE PASS: SID vectors, invalid arguments, alias exports and environment block\n')
    out=subprocess.check_output([sys.executable,str(p/'report.py')],text=True)
    assert 'GUI_USERENV_PROBE PASS:' in out and 'Sesi uji GUI saja' in out
    for token in ('private-user','private-path','dispatch c06d007f','Reader 0000000f'):
        assert token not in out,token
    probe.write_text('GUI_USERENV_PROBE FAIL stage=0x0000000e status=0x0000007f\n')
    out=subprocess.check_output([sys.executable,str(p/'report.py')],text=True)
    assert 'GUI_USERENV_PROBE FAIL stage=0x0000000e status=0x0000007f' in out
    probe.write_text('GUI_USERENV_PROBE PASS: private-user-path\nWine failed before entry\n')
    out=subprocess.check_output([sys.executable,str(p/'report.py')],text=True)
    assert 'belum menghasilkan status' in out and 'private-user' not in out
    probe.write_text('GUI_USERENV_PROBE PASS\n')
    stale=(p/'launch.log').stat().st_mtime-60
    os.utime(probe,(stale,stale))
    out=subprocess.check_output([sys.executable,str(p/'report.py')],text=True)
    assert 'belum menghasilkan status' in out and 'GUI_USERENV_PROBE PASS' not in out
    print('Probe-only reports sanitize protocol, keep current failures and reject stale or missing results')

    # New user failure: a GUI breakpoint that the v10 dispatch allowlist hid.
    # Nearby optional lookup failures remain evidence, not a claimed cause.
    (p/'launch.log').write_text('WE Video 10 | Steam wrapper started\nException and module diagnostics enabled\n')
    (p/'decoder.log').unlink()
    start_rows=['1 ms | WE Panel v10 PID = 340',
                '32 ms | Video COM registration status = 0',
                '33 ms | Video COM activation probe status = 0',
                '1535 ms | Tracking renderer PID = 456',
                '2286 ms | Tracking GUI PID = 516',
                '32 ms | Window layout (15=complete) = 15']
    window_rows=[]
    for i in range(500):
        window_rows.extend([f'{3000+i} ms | External child windows = 1',
                            f'{3000+i} ms | Renderer PID WPEDesktopDX11Window = 456',
                            f'{3000+i} ms | Attached class, visible WPEDesktopDX11Window = 1'])
    end_rows=['282782 ms | GUI exit PID = 516',
              '282782 ms | GUI exit code = 2147483651',
              '282786 ms | Processes (1=64,2=32,4=UI,8=launcher) = 1',
              '282786 ms | Renderer PID WPEDesktopDX11Window = 456',
              '290286 ms | Tracking GUI PID = 1604',
              '290286 ms | Processes (1=64,2=32,4=UI,8=launcher) = 5',
              '291038 ms | Attached class, visible WPEDesktopDX11Window = 1']
    (p/'session.log').write_text('\n'.join(start_rows+window_rows+end_rows)+'\n')
    breakpoint_ids='''1.000:01c8:01cc:trace:loaddll:build_module Loaded L"S:\\private\\wallpaper64.exe" at 7000: native
1.001:0204:0208:trace:loaddll:build_module Loaded L"S:\\private\\bin\\wallpaperui.exe" at 8000: native
290.000:0644:0638:trace:loaddll:build_module Loaded L"S:\\private\\bin\\wallpaperui.exe" at 9000: native
'''
    breakpoint_body='''184.100:0204:029c:err:module:LdrGetProcedureAddress "AppContainerRegisterSid" (ordinal 0) in L"C:\\private-user\\kernelbase.dll" not found
184.200:0204:029c:err:module:LdrGetProcedureAddress "FlsGetValue2" (ordinal 0) in L"C:\\private-user\\kernelbase.dll" not found
184.300:0204:0300:err:module:LdrGetProcedureAddress "OtherThreadOnly" (ordinal 0) in L"C:\\private-user\\example.dll" not found
185.000:0204:029c:trace:seh:dispatch_exception code=80000003 flags=0 addr=00006FFFFB17C921
185.001:0204:029c:warn:seh:virtual_unwind backtrace: 00006FFFFB17C921: L"wallpaperui.exe" + 000000000018C921.
185.002:0204:029c:warn:seh:virtual_unwind backtrace: 00006FFFFB010001: L"wallpaperui.exe" + 0000000000010001.
'''
    log.write_text(breakpoint_ids+breakpoint_body+'noise\n'*3000+
                   '300.000:01c8:01cc:warn:mfplat:bytestream_QueryInterface private-user\n')
    out=subprocess.check_output([sys.executable,str(p/'report.py')],text=True)
    for token in ('WE Bridge GUI diagnostics', '0204:029c dispatch 80000003',
                  'breakpoint (not necessarily unhandled)', 'wallpaperui.exe+0x18c921',
                  'GUI exit code = 2147483651 0x80000003', 'Tracking GUI PID = 1604',
                  'Video COM registration status = 0', 'Tracking renderer PID = 456',
                  'Ringkasan session:', 'kedekatan waktu belum membuktikan penyebab'):
        assert token in out,token
    history=out[out.index('Import pada thread 0204:029c'):out.index('0204:029c dispatch 80000003')]
    assert 'AppContainerRegisterSid [log-time=184.100]' in history
    assert 'FlsGetValue2 [log-time=184.200]' in history
    assert 'OtherThreadOnly' not in history
    assert 'private-user' not in out and 'Tidak ada exception terpilih' not in out
    assert 'Renderer exit code' not in out
    assert out.index('GUI exit PID = 516')<out.index('Processes (1=64,2=32,4=UI,8=launcher) = 1')<out.index('Tracking GUI PID = 1604')
    window_pattern=r'^\d+ ms [|] (?:External child|Renderer PID|Attached |Top-level WPE)'
    assert len(re.findall(window_pattern,out,re.M))<=16
    verbose=subprocess.check_output([sys.executable,str(p/'report.py'),'--full'],text=True)
    assert len(re.findall(window_pattern,verbose,re.M))>16
    assert '0204:029c dispatch 80000003' in verbose
    print('Breakpoint, timestamped same-thread lookups, GUI-only exit/reopen and compact/default vs full windows passed')

    captured=io.StringIO()
    with contextlib.redirect_stdout(captured):report.inspect_log(log,{456},{516,1604},max_bytes=512)
    assert '0204:029c dispatch 80000003' in captured.getvalue()
    assert 'wallpaperui.exe+0x18c921' in captured.getvalue()
    assert 'AppContainerRegisterSid [log-time=184.100]' in captured.getvalue()
    selected,skipped=report.compact_session([f'{i} ms | Tracking GUI PID = {i}' for i in range(200)])
    assert len(selected)==88 and skipped==(112,0)
    assert selected[0].startswith('0 ms ') and selected[23].startswith('23 ms ')
    assert selected[24].startswith('136 ms ') and selected[-1].startswith('199 ms ')
    print('Early breakpoints survive bounded media tail; lifecycle histories preserve bounded first/last events')

    # The standalone tool can inspect an existing installation with spaces
    # without overwriting its known-working report or any installed files.
    external=Path(tmp)/'Steam Library'/'wallpaper_engine'
    external_panel=external/'we-bridge'
    shutil.copytree(p,external_panel)
    saved={str(q.relative_to(external)):q.read_bytes() for q in external.rglob('*') if q.is_file()}
    external_out=subprocess.check_output([sys.executable,str(project/'report.py'),'--we',str(external)],text=True)
    assert '0204:029c dispatch 80000003' in external_out and 'Tracking GUI PID = 1604' in external_out
    after={str(q.relative_to(external)):q.read_bytes() for q in external.rglob('*') if q.is_file()}
    assert saved==after
    for argv in (['--we'], ['--we',str(Path(tmp)/'missing')]):
        result=subprocess.run([sys.executable,str(project/'report.py'),*argv],text=True,capture_output=True)
        assert result.returncode==2 and 'error:' in result.stderr and 'Traceback' not in result.stderr
    incomplete=Path(tmp)/'no-v10'
    incomplete.mkdir()
    result=subprocess.run([sys.executable,str(project/'report.py'),'--we',str(incomplete)],text=True,capture_output=True)
    assert result.returncode==2 and 'we-bridge' in result.stderr and 'Traceback' not in result.stderr
    print('Standalone --we path with spaces is read-only; missing argument/directory fail cleanly')

    def process_snapshots(text):
        snapshots=report.ProcessSnapshots()
        for number,row in enumerate(text.encode().splitlines(keepends=True),1):
            snapshots.feed(row,number)
        captured=io.StringIO()
        with contextlib.redirect_stdout(captured):snapshots.print_selected(set())
        return snapshots,captured.getvalue()

    # Wine's crash process list uses Windows PIDs and sometimes literal \\t.
    # Main/child arguments must be distinguished; paths and arbitrary options
    # are never copied into the sanitized report.
    process_text=r'''Threads:
process  tid      prio    name (all IDs are in hex)
00000158 panelhost.exe
\t[panelhost.exe --no-sandbox --disable-gpu]
00000204 (D) S:\Games Here\private-user\bin\wallpaperui.exe
\t["S:\Games Here\private-user\bin\wallpaperui.exe" -weuimain --no-sandbox --disable-gpu --caption "secret value"]
000002a0 wallpaperui.exe
\t[wallpaperui.exe -weuimain --type=gpu-process --disable-gpu --caption "--no-sandbox embedded in value"]
System information:
'''
    snapshots,output=process_snapshots(process_text)
    assert set(snapshots.records)=={516,672}
    assert snapshots.records[516][0]=='main' and snapshots.records[516][1]['--no-sandbox']
    assert snapshots.records[672][0]=='child' and not snapshots.records[672][1]['--no-sandbox']
    for token in ('PID 0204 main (-weuimain, tanpa --type)', '--no-sandbox: terlihat',
                  'PID 02a0 child (--type)', '--no-sandbox: tidak ada pada snapshot',
                  'argumen OS bukan bukti penerapan internal CEF', 'proses yang sudah berhenti'):
        assert token in output,token
    for token in ('private-user','secret value','Games Here','panelhost.exe'):
        assert token not in output,token

    # The actual v10 shape has --disable-gpu but no --no-sandbox. A launcher
    # request and a child's flag do not establish a main GUI flag.
    request_only='CEF GUI sandbox workaround requested: --no-sandbox\n'
    (p/'launch.log').write_text('WE Bridge | Steam wrapper started\n'+request_only)
    (p/'session.log').write_text('Tracking renderer PID = 456\nTracking GUI PID = 516\n')
    v10_shape=r'''Threads:
process  tid      prio    name (all IDs are in hex)
000001c8 wallpaper64.exe
\t[wallpaper64.exe -updateuicmd --no-sandbox]
00000204 (D) S:\steamapps\common\wallpaper_engine\bin\wallpaperui.exe
\t[wallpaperui.exe -weuimain -window browsewallpapers --disable-gpu --url="https://private.example/--no-sandbox"]
000002a0 wallpaperui.exe
\t[wallpaperui.exe --type renderer --no-sandbox]
System information:
'''
    log.write_text(breakpoint_ids+v10_shape)
    output=subprocess.check_output([sys.executable,str(p/'report.py')],text=True)
    main_line=next(row for row in output.splitlines() if row.startswith('Argumen GUI PID 0204 '))
    child_line=next(row for row in output.splitlines() if row.startswith('Argumen GUI PID 02a0 '))
    assert '--no-sandbox: tidak ada pada snapshot' in main_line and '--disable-gpu: terlihat' in main_line
    assert 'child (--type)' in child_line and '--no-sandbox: terlihat' in child_line
    assert request_only.strip() in output and 'private.example' not in output
    log.write_text(breakpoint_ids)
    output=subprocess.check_output([sys.executable,str(p/'report.py')],text=True)
    assert 'Argumen GUI utama belum tertangkap' in output and 'Status launcher hanya permintaan' in output
    assert 'Argumen GUI PID' not in output

    # Reject partial/ambiguous attribution, logs outside a Threads section,
    # mismatched executable argv, truncated quoting, and very long commands.
    bad_entries=[
        '00000204 wallpaperui.exe\n\\t[wallpaperui.exe -weuimain --no-sandbox]\n',
        'Threads:\n00000204 wallpaperui.exe\n06b4:err:thread:append_output debug buffer overflow:\n\\t[wallpaperui.exe -weuimain --no-sandbox]\n',
        'Threads:\n00000204 wallpaperui.exe\n\\t[other.exe -weuimain --no-sandbox]\n',
        'Threads:\n00000204 wallpaperui.exe\n\\t[wallpaperui.exe -weuimain "--no-sandbox]\n',
        'Threads:\n00000204 wallpaperui.exe\n\\t[wallpaperui.exe -weuimain --no-sandbox\n',
        'Threads:\n00000204 wallpaperui.exe\n\\t[wallpaperui.exe -weuimain '+('x'*65536)+']\n',
    ]
    for fixture in bad_entries:
        snapshots,output=process_snapshots(fixture)
        assert not snapshots.records
        assert 'Argumen GUI utama belum tertangkap' in output
    actual_tab='Threads:\n00000204 wallpaperui.exe\n\t[wallpaperui.exe -weuimain --no-sandbox]\nSystem information:\n'
    snapshots,output=process_snapshots(actual_tab)
    assert snapshots.records[516][1]['--no-sandbox']
    later=actual_tab+'Threads:\n00000204 wallpaperui.exe\n\t[wallpaperui.exe -weuimain --disable-gpu]\nSystem information:\n'
    snapshots,output=process_snapshots(later)
    assert not snapshots.records[516][1]['--no-sandbox'] and snapshots.records[516][2]==2
    assert report._windows_arguments('wallpaperui.exe -weuimain "--no-sandbox embedded"')[-1]=='--no-sandbox embedded'
    assert report._windows_arguments('wallpaperui.exe '+('x '*513)) is None
    assert report._windows_arguments('wallpaperui.exe\x00 --no-sandbox') is None
    snapshots,output=process_snapshots('Threads:\n000002a0 wallpaperui.exe\n\t[wallpaperui.exe --type=utility --no-sandbox]\nSystem information:\n')
    assert snapshots.records[672][0]=='child' and 'argumen child tidak membuktikan flag pada GUI utama' in output
    print('Bounded Wine GUI argv snapshots: main/child separation, requested-vs-observed flags, stale/partial rejection and no raw argv disclosure passed')
