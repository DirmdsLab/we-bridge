"""Local preview audio. Only FFmpeg reads the file, the player gets a PCM pipe."""
import subprocess as sp
import time,struct,shutil
from contextlib import ExitStack
PLAYER=shutil.which('ffplay') or shutil.which('mpv')
def terminate(p):
    if p.poll() is None:
        p.kill()
    p.wait()
    if p.stdout:p.stdout.close()

def run(m,source,opts,stop,finish,log):
    def info(*args):log(source.stem,'AUDIO',*args)
    if not PLAYER:
        info('no mpv or ffplay')
        return
    mpv=PLAYER.endswith('mpv')
    cmd=([PLAYER,'--no-config','--load-scripts=no','--no-video','--no-terminal','--audio-buffer=0.08',
          '--demuxer=rawaudio','--demuxer-rawaudio-format=s16le','--demuxer-rawaudio-rate=48000',
          '--demuxer-rawaudio-channels=stereo','-'] if mpv else
         [PLAYER,'-nodisp','-autoexit','-loglevel','error','-f','s16le',
          '-ar','48000','-ch_layout','stereo','-probesize','32','-analyzeduration','1','-i','pipe:0'])
    reported=False
    last=-1
    changed=time.monotonic()
    config=None
    player=None
    info('available', 'mpv' if mpv else 'ffplay')
    with ExitStack() as children:
        try:
            while not finish.wait(.04) and not stop.is_set() and m[4] not in (6,7):
                active,pos,gain,rate=struct.unpack_from('<4I',m,48)
                if not reported and rate:
                    info('controls active gain rate',active,gain,rate)
                    reported=True
                now=time.monotonic()
                if last!=pos:changed=now
                discontinuity=last>=0 and (pos<last or pos-last>650)
                last=pos
                if not(active and 0<gain<=1000 and 1<=rate<=32000 and now-changed<1.2):
                    if config:
                        children.close()
                        info('stopped',pos,gain,active)
                        config=None
                    continue
                if config==(gain,rate) and not discontinuity:
                    if player and player.poll() is not None:
                        info('player exit',player.returncode)
                        children.close()
                        player=None
                    continue
                children.close()
                config=gain,rate
                filt=['volume='+str(gain/1000)]
                speed=rate/1000
                while speed<.5:
                    filt.append('atempo=0.5')
                    speed*=2
                if speed!=1:filt.append('atempo='+str(speed))
                dec=sp.Popen(['ffmpeg','-nostdin',*opts,'-ss',str(pos/1000),'-i',str(source),
                    '-map','0:a:0','-vn','-sn','-dn','-af',','.join(filt),'-ar','48000','-ac','2',
                    '-f','s16le','pipe:1'],stdout=sp.PIPE)
                # ExitStack is LIFO. Stop and reap the PCM producer before
                # closing the player's read end, including on mute and seek.
                try:
                    player=sp.Popen(cmd,stdin=dec.stdout)
                except BaseException:
                    terminate(dec)
                    raise
                children.callback(terminate,player)
                children.callback(terminate,dec)
                dec.stdout.close()
                info('start ms gain rate',pos,gain,rate)
        except (OSError,ValueError) as ex:info('ERROR',type(ex).__name__)
