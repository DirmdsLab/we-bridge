/* Local IMFMediaEngineEx subset for local video files and embedded textures on Proton x64. */
typedef unsigned U;
typedef unsigned long long Q;
typedef unsigned short W;
typedef unsigned char B;
typedef void *H;
typedef int R;
typedef struct { U x; W y,z; B tail[8]; } Guid;
typedef R (*Method)(H,...);
typedef struct { Method *v; } Obj;
#define call(o,i,...) ((Obj*)(o))->v[i]((o), ##__VA_ARGS__)
#define BAD ((H)-1)
#define FAIL ((R)0x80004005)
#define INVALID ((R)0x80070057)
#define NOIF ((R)0x80004002)
#define UNSUP ((R)0x80004001)
#define CAP 2048
#define HDR 4096
#define MAXBYTES (160u*1024*1024)
#include "../src/stream_position.h"
extern H GetProcessHeap(void), HeapAlloc(H,U,Q);
extern int HeapFree(H,U,H);
extern U GetModuleFileNameW(H,W*,U),GetTickCount(void),GetCurrentProcessId(void),GetLastError(void);
extern H CreateFileW(const W*,U,U,H,U,U,H);
extern int CloseHandle(H),WriteFile(H,const void*,U,U*,H),ReadFile(H,H,U,U*,H),DeleteFileW(const W*);
extern int CopyFileW(const W*,const W*,int),GetFileSizeEx(H,Q*);
extern H CreateFileMappingW(H,H,U,U,U,const W*),MapViewOfFile(H,U,U,U,Q);
extern int UnmapViewOfFile(H);
extern void Sleep(U);
extern H GetDC(H);
extern int ReleaseDC(H,H),GetClientRect(H,int*),IsWindow(H);
extern int StretchDIBits(H,int,int,int,int,int,int,int,int,const void*,const void*,U,U);
static H module;
int Entry(H instance,U why,H reserved){(void)reserved;if(why==1)module=instance;return 1;}
static void *alloc(Q n){return HeapAlloc(GetProcessHeap(),8,n);}
static void drop(H x){if(x)HeapFree(GetProcessHeap(),0,x);}
static void copybytes(B*d,const B*s,U n){
#ifdef __x86_64__
 __asm__ volatile("rep movsb":"+D"(d),"+S"(s),"+c"(n)::"memory");
#else
 for(U i=0;i<n;i++)d[i]=s[i];
#endif
}
static int same(const Guid*a,const Guid*b){
 for(U i=0;i<16;i++)if(((const B*)a)[i]!=((const B*)b)[i])return 0;
 return 1;
}
static W *append(W *dest,const W*s){while(*s)*dest++=*s++;*dest=0;return dest;}
static W *hex(W*p,U val){for(int i=28;i>=0;i-=4)*p++=L"0123456789abcdef"[(val>>i)&15];*p=0;return p;}
static W *dir(W *buf){
 U n=GetModuleFileNameW(module,buf,CAP-80);
 if(!n||n>=CAP-80)return 0;
 while(n&&buf[n-1]!='\\'&&buf[n-1]!='/')--n;
 if(!n)return 0;
 buf[n]=0;return buf+n;
}
static void note_value(const char *txt,Q n,U digits){
 W *file=alloc(CAP*2);if(!file)return;
 W *p=dir(file);
 if(p){
   append(p,L"we-video.log");
   H h=CreateFileW(file,4,7,0,4,128,0);
   if(h!=BAD){
     char line[180];U i=0,k,pid=GetCurrentProcessId();
     for(int j=28;j>=0;j-=4)line[i++]="0123456789abcdef"[(pid>>j)&15];
     line[i++]=' ';
     while(*txt&&i<150)line[i++]=*txt++;
     line[i++]=' ';
     for(int j=(int)digits*4-4;j>=0;j-=4)line[i++]="0123456789abcdef"[(n>>j)&15];
     line[i++]='\r';line[i++]='\n';WriteFile(h,line,i,&k,0);CloseHandle(h);
   }
 }
 drop(file);
}
static void note(const char *txt,U n){note_value(txt,n,8);}
static void note64(const char *txt,Q n){note_value(txt,n,16);}
static const Guid unknown={0,0,0,{0xc0,0,0,0,0,0,0,0x46}};
extern H CreateThread(H,Q,U(*)(H),H,U,U*);
#define SIZE (HDR+4096u*4096u*4)
static const Guid cls={0xb44392da,0x499b,0x446b,{0xa4,0xcb,0,0x5f,0xea,0xd0,0xe6,0xd5}};
static const Guid cf={1,0,0,{0xc0,0,0,0,0,0,0,0x46}};
static const Guid fac={0x4d645ace,0x26aa,0x4688,{0x9b,0xe1,0xdf,0x35,0x16,0x99,0x0b,0x93}};
static const Guid facex={0xc56156c6,0xea5b,0x48a5,{0x9d,0xf8,0xfb,0xe0,0x35,0xd0,0x92,0x9e}};
static const Guid eng={0x98a1b0bb,0x03eb,0x4935,{0xae,0x7c,0x93,0xc1,0xfa,0x0e,0x1c,0x93}};
static const Guid ex={0x83015ead,0xb1e6,0x40d0,{0xa9,0x8a,0x37,0x14,0x5f,0xfe,0x1a,0xd1}};
static const Guid cbkey={0xc60381b8,0x83a4,0x41f8,{0xa3,0xd0,0xde,5,7,0x68,0x49,0xa9}};
static const Guid notifyid={0xfee7c112,0xe776,0x42b5,{0x9b,0xbf,0,0x48,0x52,0x4e,0x2b,0xd5}};
static const Guid hwndkey={0xd988879b,0x67c9,0x4d92,{0xba,0xa7,0x6e,0xad,0xd4,0x46,0x03,0x9d}};
static const Guid texid={0x6f15aaf2,0xd208,0x4e89,{0x9a,0xb4,0x48,0x95,0x35,0xd3,0x4f,0x9c}};
typedef struct {
 Method *v; U refs,kind; Method methods[96]; H cb,file,map,hwnd;
 volatile U *mem; volatile U ready,dead,playing,busy;
 U pending; B*scratch; U capacity; U *cols;
 B *present; U presentPixels,presentIndex,presentRgba,presentValid;
 U flags; U start,loop,autoplay,last,rgba,frames,muted,ownsSrc,ownsJob,queued,preload,loggedTick;
 double pos,rate,volume; W src[CAP],job[CAP];
} E;
/* Observed for WE 2.9.74 scene texture engines. Other clients can also
 * set these flags. Always respect FORCEMUTE irrespective of this match. */
static int scene(const E*a){return a->flags==0x16;}
static U serial;
static U add(E*a){return __atomic_add_fetch(&a->refs,1,5);}
static R qi(E*a,const Guid*i,H*out){
 if(!i||!out)return INVALID;
 *out=0;
 if(!same(i,&unknown)&&!(a->kind==0&&same(i,&cf))&&!(a->kind==1&&(same(i,&fac)||same(i,&facex)))&&
     !(a->kind==2&&(same(i,&eng)||same(i,&ex)))){note("Unsupported IID",i->x);return NOIF;}
 if(a->kind==2&&same(i,&ex))note("EngineEx acquired",a->flags);
 *out=a;add(a);return 0;
}
static U release(E*a){
 U r=__atomic_sub_fetch(&a->refs,1,5);if(r)return r;
 if(a->kind==2)note("Engine released",a->flags);
 if(a->mem){a->mem[1]=6;UnmapViewOfFile((H)a->mem);}
 if(a->map)CloseHandle(a->map);
 if(a->file&&a->file!=BAD)CloseHandle(a->file);
 if(a->ownsJob)DeleteFileW(a->job);
 if(a->ownsSrc)DeleteFileW(a->src);
 drop(a->scratch);drop(a->cols);drop(a->present);
 if(a->cb)call(a->cb,2);
 drop(a);return 0;
}
static R ok(H a,...){(void)a;return 0;}
static R nope(H a,...){(void)a;return UNSUP;}
static R empty(E*a,H*out){(void)a;if(out)*out=0;return 0;}
static R shutdown(E*a){a->dead=1;a->playing=0;if(a->mem)a->mem[12]=0;return 0;}
static R yes(E*a){(void)a;return 1;}
static R no(E*a){(void)a;return 0;}
static R network(E*a){return a->ready?1:a->ownsJob?2:0;}
static R getpreload(E*a){return a->preload;}
static R setpreload(E*a,U value){a->preload=value;return 0;}
static R ready(E*a){return a->ready?4:0;}
static R size(E*a,U*w,U*h){
 if(w)*w=a->ready?(a->mem[20]?a->mem[20]:a->mem[2]):0;
 if(h)*h=a->ready?(a->mem[21]?a->mem[21]:a->mem[3]):0;
 return a->ready?0:FAIL;
}
static R aspect(E*a,U*w,U*h){
 U x=0,y=0;R hr=size(a,&x,&y);if(hr<0||!x||!y)return FAIL;
 U m=x,n=y;while(n){U t=m%n;m=n;n=t;}
 if(w)*w=x/m;
 if(h)*h=y/m;
 return 0;
}
static double zero(E*a){(void)a;return 0;}
static double duration(E*a){return a->ready?a->mem[6]/1000.0:0;}
static double current(E*a){
 double t=a->pos+(a->playing&&a->ready?(GetTickCount()-a->start)*a->rate/1000.:0);
 double d=duration(a);
 if(d>0&&t>=d)return a->loop?t-(Q)(t/d)*d:d;
 return t;
}
/* Job words 10..15: creation flags, source audio, active, position ms,
 * gain per mille and rate per mille. Only the renderer updates playback. */
static R hasaudio(E*a){return a->ready&&a->mem[11];}
static void audio(E*a){
 if((a->flags&4)||!hasaudio(a))return;
 volatile U*m=a->mem;
 double t=current(a);
 m[13]=(U)(t*1000.);
 m[14]=(U)(a->volume*1000.+0.5);
 m[15]=(U)(a->rate*1000.+0.5);
 __atomic_store_n(m+12,!a->dead&&a->playing&&!a->muted&&a->rate>0&&t<duration(a)&&a->frames,3);
}
static R seek(E*a,double t){
 if(!(t>=0&&t<86401))return INVALID;
 a->pos=t;a->start=GetTickCount();a->last=~0u;return 0;
}
static R play(E*a){if(a->dead)return FAIL;if(!a->playing){a->start=GetTickCount();a->playing=1;note("Play",a->ready);if(a->ready){call(a->cb,3,8,(Q)0,0);call(a->cb,3,13,(Q)0,0);}}return 0;}
static R pauseit(E*a){if(a->playing){a->pos=current(a);a->playing=0;audio(a);if(a->ready)call(a->cb,3,9,(Q)0,0);}return 0;}
static R paused(E*a){return !a->playing;}
static R ended(E*a){return a->ready&&!a->loop&&current(a)>=duration(a);}
static double rate(E*a){return a->rate;}
static R setrate(E*a,double r){if(!(r>=0&&r<=32))return INVALID;seek(a,current(a));a->rate=r;return 0;}
static double volume(E*a){return a->volume;}
static R setvolume(E*a,double v){if(!(v>=0&&v<=1))return INVALID;a->volume=v;audio(a);return 0;}
#define PROPERTY(n) static R get##n(E*a){return a->n;} static R set##n(E*a,U b){a->n=!!b;return 0;}
PROPERTY(loop)
PROPERTY(autoplay)
static R getmuted(E*a){return a->muted||!!(a->flags&4);}
static R setmuted(E*a,U b){a->muted=!!b;audio(a);return 0;}
static U indexnow(E*a){
 double pos=current(a),d=duration(a);
 return (U)((pos>=d?d-0.0005:pos)*a->mem[4]/a->mem[5]);
}
static int waitframe(E*,U);
/* Word 18 indicates an interactive renderer. Word 19 is the host request.
 * Only the client, with the transfer lock held, can initiate reconfiguration.
 * No frame buffer or dimensions can change under an in-flight upload. */
static int sync_profile(E*a){
 volatile U*m=a->mem;
 if(!m[18]||m[9]==m[19])return 1;
 if(!waitframe(a,15000))return 0;
 m[22]=(U)(current(a)*1000.);
 m[23]=m[19];
 a->pending=0;a->last=a->queued=~0u;a->presentValid=0;
 __atomic_store_n(m+1,8,3);
 if(!waitframe(a,30000))return 0;
 note("Profile switched preview",m[9]);
 return 1;
}
static R tick(E*a,Q*pts){
 if(pts)*pts=0;
 if(a->dead||!a->ready)return 1;
 if(a->mem[18]){
   if(__atomic_exchange_n(&a->busy,1,5))return 1;
   int ok=sync_profile(a);
   __atomic_store_n(&a->busy,0,3);
   if(!ok)return FAIL;
 }
 if(!scene(a))audio(a);
 if(!a->loggedTick){a->loggedTick=1;note("First video tick",0);}
 U idx=indexnow(a);
 /* All Preview texture clients use ready frames, including the first frame and
    ordinary videos. Serialize request publication with transfer's private
    frame copy. Full-quality/export mode keeps its exact synchronous path. */
 if(a->mem[9]&&!a->hwnd){
   if(__atomic_exchange_n(&a->busy,1,5))return 1;
   R result=1;
   if(__atomic_load_n(a->mem+1,2)!=2)goto unlock;
   if(a->pending||!a->frames)idx=a->mem[7];
   else if(idx!=a->last&&idx!=a->mem[7]){
     a->mem[7]=idx;a->mem[8]=0;a->pending=1;
     __atomic_store_n(a->mem+1,3,3);goto unlock;
   }
   if(pts)*pts=(Q)idx*10000000*a->mem[5]/a->mem[4];
   if(a->last!=idx){a->queued=idx;result=0;}
unlock:
   __atomic_store_n(&a->busy,0,3);return result;
 }
 if(pts)*pts=(Q)idx*10000000*a->mem[5]/a->mem[4];
 if(a->last==idx)return 1;
 a->queued=idx;return 0;
}
static int waitframe(E*a,U limit){
 U start=GetTickCount();
 while(!a->dead&&GetTickCount()-start<limit){
   U state=__atomic_load_n(a->mem+1,2);
   if(state==2)return 1;
   if(state==6||state==7)break;
   Sleep(1);
 }
 note("Decoder unavailable state",a->mem[1]);return 0;
}
/* A private native-size frame keeps direct transfers valid while the shared
 * buffer is being decoded. Preview requests stay BGRA; a destination channel
 * change is a bounded native conversion, never an FFmpeg process restart.
 * Called only while busy is held and the worker has published state 2. */
static int cache_preview(E*a){
 U pixels=a->mem[2]*a->mem[3];
 if(!pixels||pixels>4096u*4096u)return 0;
 if(a->presentPixels!=pixels){
   B*next=alloc((Q)pixels*4);if(!next)return 0;
   drop(a->present);a->present=next;a->presentPixels=pixels;a->presentValid=0;
 }
 if(!a->presentValid||a->presentIndex!=a->mem[7]){
   copybytes(a->present,(const B*)a->mem+HDR,pixels*4);
   a->presentIndex=a->mem[7];a->presentRgba=a->mem[8];a->presentValid=1;
 }
 return 1;
}
static void cache_format(E*a,U rgba){
 if(a->presentRgba==rgba)return;
 U*p=(U*)a->present;
 for(U i=0;i<a->presentPixels;i++){
   U color=p[i];p[i]=(color&0xff00ff00u)|((color&0xffu)<<16)|((color>>16)&0xffu);
 }
 a->presentRgba=rgba;
}
static R transfer(E*a,H surface,const float*crop,const int*rect,H border){
 if(!surface||!a->ready||a->dead)return FAIL;
 if(__atomic_exchange_n(&a->busy,1,5))return 1;
 H tex=0,dev=0,ctx=0; U desc[11]={0}; R hr=FAIL; B *scaled=0;
 if(!sync_profile(a))goto done;
 if(call(surface,0,&texid,&tex)<0||!tex){note("Missing Texture2D",0);goto done;}
 call(tex,10,desc);
 U w=desc[0],h=desc[1],fmt=desc[4],sw=a->mem[2],sh=a->mem[3];
 if(!w||!h||w>8192||h>8192||(Q)w*h>4096*4096||desc[5]!=1||desc[7]!=0||
    !(fmt==27||fmt==28||fmt==29||fmt==87||fmt==88||fmt==90||fmt==91||fmt==92||fmt==93)){
   if(!a->frames)note("Unsupported texture format",fmt);
   goto done;
 }
 U idx=a->queued==~0u?indexnow(a):a->queued;a->queued=~0u;
 U rgba=fmt==27||fmt==28||fmt==29;
 B*data;
 if(a->mem[9]&&!a->hwnd){
   if(__atomic_load_n(a->mem+1,2)==2){
     if(!cache_preview(a))goto done;
     if(a->pending||!a->frames){idx=a->mem[7];a->pending=0;}
     if(idx!=a->mem[7]){
       a->mem[7]=idx;a->mem[8]=0;a->pending=1;
       __atomic_store_n(a->mem+1,3,3);
     }
   }
   if(!a->presentValid){hr=1;goto done;}
   cache_format(a,rgba);data=a->present;idx=a->presentIndex;
 }else{
   if(a->mem[1]!=2&&!waitframe(a,5000))goto done;
   if(idx!=a->mem[7]||rgba!=a->mem[8]){
     a->mem[7]=idx;a->mem[8]=rgba;__atomic_store_n(a->mem+1,3,3);
     if(!waitframe(a,5000))goto done;
   }
   data=(B*)a->mem+HDR;
 }
 int x0=rect?rect[0]:0,y0=rect?rect[1]:0,x1=rect?rect[2]:(int)w,y1=rect?rect[3]:(int)h;
 float l=crop?crop[0]:0,t=crop?crop[1]:0,r=crop?crop[2]:1,b=crop?crop[3]:1;
 if(!(l>=0&&t>=0&&r<=1&&b<=1&&r>l&&b>t)){l=t=0;r=b=1;}
 if(x0<0||y0<0||x1>(int)w||y1>(int)h||x1<=x0||y1<=y0){x0=y0=0;x1=w;y1=h;}
 if(sw!=w||sh!=h||x0||y0||x1!=(int)w||y1!=(int)h||l||t||r!=1||b!=1){
   if(a->capacity<w*h){
     B*next=alloc((Q)w*h*4);if(!next)goto done;
     drop(a->scratch);a->scratch=next;a->capacity=w*h;
   }
   if(!a->cols)a->cols=alloc(8192*sizeof(U));
   if(!a->cols)goto done;
   scaled=a->scratch;
   for(int x=x0;x<x1;x++){
     U sx=(l+(r-l)*(x-x0)/(x1-x0))*sw;a->cols[x]=sx>=sw?sw-1:sx;
   }
   if(x0||y0||x1!=(int)w||y1!=(int)h){
     const B *c=border;U color=0xff000000u;
     if(c)color=(U)c[3]<<24|(U)c[1]<<8|(U)c[rgba?0:2]<<16|c[rgba?2:0];
     for(Q i=0;i<(Q)w*h;i++)((U*)scaled)[i]=color;
   }
   /* Integer upscaling is the common case with 1080p/4K textures. */
   int exact=a->mem[9]&&!x0&&!y0&&x1==(int)w&&y1==(int)h&&l==0&&t==0&&r==1&&b==1;
   U previous=~0u;
   for(int y=y0;y<y1;y++){
     U sy=(t+(b-t)*(y-y0)/(y1-y0))*sh;if(sy>=sh)sy=sh-1;
     if(exact&&w==4*sw&&h==4*sh)sy=y/4;
     if(exact&&w==2*sw&&h==2*sh)sy=y/2;
     if(y>y0&&sy==previous){
       copybytes(scaled+((Q)y*w+x0)*4,scaled+((Q)(y-1)*w+x0)*4,(x1-x0)*4);
       continue;
     }
     if(exact&&w==4*sw&&h==4*sh){
       typedef U Row4 __attribute__((vector_size(16),may_alias,aligned(1)));
       Row4*dst=(Row4*)scaled+y*sw;
       for(U x=0;x<sw;x++){
         U c=((U*)data)[(y/4)*sw+x];
         dst[x]=(Row4){c,c,c,c};
       }
     }else if(exact&&w==2*sw&&h==2*sh){
       for(U x=0;x<sw;x++){
         U c=((U*)data)[(y/2)*sw+x];
         ((U*)scaled)[y*w+2*x]=((U*)scaled)[y*w+2*x+1]=c;
       }
     }else for(int x=x0;x<x1;x++){
       U sx=a->cols[x];
       ((U*)scaled)[y*w+x]=((U*)data)[sy*sw+sx];
     }
     previous=sy;
   }
   data=scaled;
 }
 call(tex,3,&dev);if(!dev)goto done;
 call(dev,40,&ctx);if(!ctx)goto done;
 call(ctx,48,tex,0,0,data,w*4,0);
 a->last=idx;hr=0;
 if(++a->frames==1||a->frames==30||a->frames%300==0)note("D3D11 uploads hex",a->frames);
 /* Reserved counters let the worker attribute uploads to each layer. */
 a->mem[16]=a->frames;
 if(!scene(a))audio(a);
done:
 if(ctx)call(ctx,2);
 if(dev)call(dev,2);
 if(tex)call(tex,2);
 __atomic_store_n(&a->busy,0,3);return hr;
}
/* Only explicit MF_MEDIA_ENGINE_PLAYBACK_HWND; never draw over a guessed window. */
static void draw_window(E*a){
 if(__atomic_exchange_n(&a->busy,1,5))return;
 if(!sync_profile(a))goto done;
 U idx=indexnow(a);int rc[4];
 if(a->mem[1]!=2&&!waitframe(a,5000))goto done;
 if(idx!=a->mem[7]||a->mem[8]){
   a->mem[7]=idx;a->mem[8]=0;__atomic_store_n(a->mem+1,3,3);
   if(!waitframe(a,5000))goto done;
 }
 if(!GetClientRect(a->hwnd,rc)||rc[2]<=rc[0]||rc[3]<=rc[1])goto done;
 H dc=GetDC(a->hwnd);if(!dc)goto done;
 U w=a->mem[2],h=a->mem[3];
 U bi[10]={40,w,(U)-(int)h,0x00200001,0,0,0,0,0,0};
 int n=StretchDIBits(dc,0,0,rc[2]-rc[0],rc[3]-rc[1],0,0,w,h,(B*)a->mem+HDR,bi,0,0x00cc0020);
 ReleaseDC(a->hwnd,dc);
 if(n>0){if(++a->frames==1||a->frames==30||a->frames%300==0)note("HWND blits hex",a->frames);a->mem[17]=a->frames;}
 else if(!a->frames)note("HWND blit failed",(U)n);
 done:__atomic_store_n(&a->busy,0,3);
}
static U events(H h){
 E*a=h;
 if(waitframe(a,45000)){
   U w=a->mem[2],height=a->mem[3];
   if(w&&height&&w<=8192&&height<=8192&&(Q)w*height<=4096*4096&&a->mem[4]&&a->mem[5]&&a->mem[6]){
     a->start=GetTickCount();__atomic_store_n(&a->ready,1,3);
     U ids[]={21,10,11,14,15,1009};
     for(U i=0;i<6&&!a->dead;i++){
       note("Notify hex",ids[i]);call(a->cb,3,ids[i],(Q)0,0);
     }
     if(!a->dead&&a->autoplay&&!a->playing)play(a);
     else if(!a->dead&&a->playing)call(a->cb,3,13,(Q)0,0);
     if(a->hwnd){
       note("HWND playback started",0);
       while(!a->dead&&__atomic_load_n(&a->refs,5)>1&&IsWindow(a->hwnd)){
         draw_window(a);audio(a);Sleep(33);
       }
     }
   }
 }else if(!a->dead){note("Decode failed",a->mem[1]);call(a->cb,3,5,(Q)3,(U)FAIL);}
 release(a);return 0;
}
static R newpaths(E*a){
 if(a->ownsSrc||a->dead)return INVALID;
 W*p=dir(a->src);if(!p)return FAIL;
 p=hex(hex(hex(append(p,L"vt-"),GetCurrentProcessId()),GetTickCount()),__atomic_add_fetch(&serial,1,5));
 append(append(a->job,a->src),L".job");append(p,L".src");return 0;
}
static int interactive(void){
 W *file=alloc(CAP*2);if(!file)return 0;
 U n=GetModuleFileNameW(0,file,CAP);
 const W name[]=L"wallpaper64.exe";
 U len=sizeof(name)/sizeof(W)-1;
 int ok=n>len&&n<CAP&&(file[n-len-1]=='\\'||file[n-len-1]=='/');
 if(ok)for(U i=0;i<len;i++){
    W c=file[n-len+i];if(c>='A'&&c<='Z')c+=32;
    if(c!=name[i]){ok=0;break;}
 }
 drop(file);return ok;
}
static R startjob(E*a){
 a->file=CreateFileW(a->job,0xc0000000,7,0,1,128,0);
 if(a->file==BAD)return FAIL;
 a->ownsJob=1;
 a->map=CreateFileMappingW(a->file,0,4,0,SIZE,0);if(!a->map)return FAIL;
 a->mem=MapViewOfFile(a->map,6,0,0,0);if(!a->mem)return FAIL;
 note("Decoder job",serial);
 a->mem[18]=interactive();
 a->mem[10]=a->flags;a->mem[0]=0x56544558;__atomic_store_n(a->mem+1,1,3);
 add(a);H thread=CreateThread(0,0,events,a,0,0);
 if(!thread){release(a);return FAIL;}
 CloseHandle(thread);return 0;
}
static R source_current_position(H stream,Q maximum,Q*out){
 StreamPositionCheck check;
 R hr=stream_current_position(stream,maximum,out,&check);
 if(check.count){
   note("Source seek current first hr",check.hr[0]);note64("Source seek current first position",check.value[0]);
 }
 if(check.count>1){
   note("Source seek current second hr",check.hr[1]);note64("Source seek current second position",check.value[1]);
 }
 note("Source seek current validation hr",hr);
 return hr;
}
static R source(E*a,H stream,W*url){
 (void)url;note("SetSourceFromByteStream",0);
 if(!stream||a->ownsSrc||a->dead)return INVALID;
 Q length=0,old=~0ull;
 R lengthhr=call(stream,4,&length);
 note("Source length hr",lengthhr);note64("Source length",length);
 if(lengthhr<0){length=0;note("Length unavailable",lengthhr);}
 if(length>=0x80000000ull){note("Invalid length",1);return FAIL;}
 R hr=call(stream,6,&old);
 note("Source position hr",hr);note64("Source position",old);
 Q maximum=lengthhr>=0?length:0x7fffffffull;
 U seek_mode=0;
 /* Recover a failed/inconsistent query only from two agreeing, bounded
  * Seek(current,0) observations. Neither an ASCII-like QWORD nor zero is a
  * substitute for a cursor the stream actually reports. */
 if(hr<0||old>maximum){
   if(hr>=0)note("Source position outside length",INVALID);
   note("Source position recovery begin",0);
   hr=source_current_position(stream,maximum,&old);
   if(hr<0){note("Source result hr",hr);return hr;}
   seek_mode=1;note64("Source position recovered",old);
 }
 if(newpaths(a)<0)return INVALID;
 H f=CreateFileW(a->src,0x40000000,7,0,1,128,0);
 if(f==BAD)return FAIL;
 a->ownsSrc=1;
 B*buf=alloc(262144);U total=0;
 int success=0,touched=0;
 R result=FAIL;
 note("Stream bytes expected",(U)length);
 if(!buf)goto done;
 if(old){
   touched=1;
   hr=call(stream,7,(Q)0);note("Source rewind hr",hr);
   if(hr<0){result=hr;goto restore;}
   Q check=~0ull;
   hr=seek_mode?source_current_position(stream,maximum,&check):call(stream,6,&check);
   note("Source rewind verify hr",hr);note64("Source rewind position",check);
   if(hr<0||check){result=hr<0?hr:FAIL;goto restore;}
 }
 touched=1;
 while(buf&&total<0x80000000u){
   U n=0,k=0;
   if(length&&total==length){success=1;break;}
   U request=length&&length-total<262144?(U)(length-total):262144;
   hr=call(stream,9,buf,request,&n);
   if(hr<0){result=hr;note("Source read hr",hr);break;}
   if(n>request){note("Source invalid read count",n);break;}
   if(!n){success=!length;break;}
   if(!WriteFile(f,buf,n,&k,0)||k!=n)break;
   total+=n;
 }
restore:
 if(touched){
   hr=call(stream,7,old);note("Source restore hr",hr);
   if(hr<0){result=hr;success=0;}
   else{
     Q check=~0ull;
     hr=seek_mode?source_current_position(stream,maximum,&check):call(stream,6,&check);
     note("Source restore verify hr",hr);note64("Source restored position",check);
     if(hr<0||check!=old){result=hr<0?hr:FAIL;success=0;}
   }
 }
done:
 drop(buf);CloseHandle(f);note("MP4 bytes hex",total);
 if(!success||!total){
   /* No job exists yet. Failed copies must not poison this engine's next
    * SetSource attempt. Retain ownership if deletion itself failed. */
   if(DeleteFileW(a->src)){a->ownsSrc=0;a->src[0]=a->job[0]=0;}
   note("Source result hr",result);return result;
 }
 result=startjob(a);note("Source result hr",result);return result;
}
/* Only local DOS paths or file:/// URLs, not network URLs or UNC paths. */
static W lower(W c){return c>='A'&&c<='Z'?c+32:c;}
static int digit(W c){if(c>='0'&&c<='9')return c-'0';c=lower(c);return c>='a'&&c<='f'?c-'a'+10:-1;}
static R localpath(const W*url,W*out){
 if(!url)return INVALID;
 const W *p=url,*prefix=L"file:///";int file=1;
 for(U i=0;prefix[i];i++){if(!p[i]||lower(p[i])!=prefix[i]){file=0;break;}}
 if(file)p+=8;
 U n=0;
 while(*p&&n<CAP-1){
   W c=*p++;
   if(file&&c=='%'&&p[0]&&p[1]){
     int x=digit(p[0]),y=digit(p[1]);if(x<0||y<0)return INVALID;
     c=(W)(x*16+y);p+=2;if(!c||c>=128)return INVALID;
   }
   out[n++]=c=='/'?'\\':c;
 }
 out[n]=0;
 if(*p||n<4||lower(out[0])<'a'||lower(out[0])>'z'||out[1]!=':'||out[2]!='\\')return INVALID;
 return 0;
}
static R sourceurl(E*a,W*url){
 note("SetSource local file",0);
 W*path=alloc(CAP*2);if(!path)return FAIL;
 R r=localpath(url,path);
 if(r<0||newpaths(a)<0){drop(path);note("Unsupported local source",0);return INVALID;}
 H in=CreateFileW(path,0x80000000,7,0,3,128,0);drop(path);
 if(in==BAD){note("Source open error",GetLastError());return FAIL;}
 Q bytes=0;if(!GetFileSizeEx(in,&bytes)||!bytes||bytes>=0x80000000ull){CloseHandle(in);return FAIL;}
 H f=CreateFileW(a->src,0x40000000,7,0,1,128,0);
 if(f==BAD){CloseHandle(in);return FAIL;}
 a->ownsSrc=1;
 B*buf=alloc(262144);Q total=0;
 while(buf&&total<bytes){U n=0,k=0,want=bytes-total<262144?(U)(bytes-total):262144;
   if(!ReadFile(in,buf,want,&n,0)||!n||n>want||!WriteFile(f,buf,n,&k,0)||k!=n)break;
   total+=n;
 }
 drop(buf);CloseHandle(in);CloseHandle(f);note("File bytes hex",(U)total);
 if(total!=bytes)return FAIL;
 return startjob(a);
}
/* The scene path keeps the v5 property behavior and has no sound client. */
static R sceneVolume(E*a,double v){a->volume=v;return 0;}
static R sceneMuted(E*a){return a->muted;}
static R sceneMute(E*a,U b){a->muted=!!b;return 0;}
static R countstreams(E*a,U*out){(void)a;if(!out)return INVALID;*out=1;return 0;}
static R selection(E*a,U idx,U*out){(void)a;if(!out||idx)return INVALID;*out=1;return 0;}
static R unprotected(E*a,U*out){(void)a;if(!out)return INVALID;*out=0;return 0;}
static R canplay(E*a,W*t,U*out){(void)a;(void)t;if(!out)return INVALID;*out=2;return 0;}
static R factory(E*,H,const Guid*,H*);
static R create(E*,U,H,H*);
#define V(i,f) a->v[i]=(Method)f
static E*make(U kind){
 E*a=alloc(sizeof(E));if(!a)return 0;
 a->v=a->methods;a->refs=1;a->kind=kind;
 for(U i=0;i<96;i++){V(i,nope);}
 V(0,qi);V(1,add);V(2,release);
 if(!kind){V(3,factory);V(4,ok);}
 else if(kind==1){V(3,create);}
 else{
 a->rate=a->volume=1.;a->preload=3;a->last=a->queued=~0u;
 V(3,empty); V(4,ok); V(5,nope); V(6,sourceurl); V(7,empty); V(8,network); V(9,getpreload);
 V(10,setpreload); V(11,nope); V(12,ok); V(13,canplay); V(14,ready); V(15,ok); V(16,current); V(17,seek); V(18,zero); V(19,duration);
 V(20,paused); V(21,rate); V(22,setrate); V(23,rate); V(24,setrate); V(25,nope); V(26,nope); V(27,ended); V(28,getautoplay); V(29,setautoplay);
 V(30,getloop); V(31,setloop); V(32,play); V(33,pauseit); V(34,getmuted); V(35,setmuted); V(36,volume); V(37,setvolume); V(38,yes); V(39,hasaudio);
 V(40,size); V(41,aspect); V(42,shutdown); V(43,transfer); V(44,tick); V(45,source); V(46,nope); V(47,ok); V(48,zero); V(49,ok);
 V(50,yes); V(51,nope); V(52,nope); V(53,nope); V(54,countstreams); V(55,nope); V(56,selection); V(57,ok); V(58,ok); V(59,unprotected);
 V(60,nope); V(61,nope); V(62,ok); V(63,nope); V(64,nope); V(65,ok); V(66,no); V(67,nope); V(68,nope); V(69,nope);
 V(70,nope); V(71,nope); V(72,nope); V(73,nope); V(74,nope); V(75,ok); V(76,nope); V(77,ok); V(78,unprotected); V(79,ok);
 V(80,seek); V(81,ok);
 }
 return a;
}
static R produce(U kind,const Guid*i,H*out){
 E*a=make(kind);if(!a)return FAIL;
 R r=qi(a,i,out);release(a);return r;
}
static R factory(E*f,H outer,const Guid*i,H*out){
 (void)f;return outer?FAIL:produce(1,i,out);
}
static R create(E*f,U flags,H attrs,H*out){
 (void)f;if(!attrs||!out)return INVALID;
 *out=0;note("Create engine flags",flags);
 E*a=make(2);if(!a)return FAIL;
 a->flags=flags;
 if(scene(a)){
   V(34,sceneMuted);V(35,sceneMute);V(37,sceneVolume);V(39,no);
   note("Route scene",flags);
 }else note("Route video",flags);
 R r=call(attrs,17,&cbkey,&notifyid,&a->cb);
 if(r<0||!a->cb){note("Callback unavailable",r);release(a);return FAIL;}

 Q hwnd=0;
 if(((Obj*)attrs)->v[8]&&call(attrs,8,&hwndkey,&hwnd)>=0&&hwnd){a->hwnd=(H)hwnd;note("Playback HWND attribute",1);}
 *out=a;return 0;
}
R DllGetClassObject(const Guid*c,const Guid*i,H*out){
 if(!c||!out)return INVALID;
 *out=0;note("Video class",c->x);
 if(!same(c,&cls))return (R)0x80040111;
 return produce(0,i,out);
}
R DllCanUnloadNow(void){return 1;}
