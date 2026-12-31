/*
 * Local adapter for the synchronous IMFSourceReader probe in wallpaper64.exe.
 * No modification of the application's stream, other than a temporary seek.
 * The caller must serialize access to its stream. The native source reader gets
 * an independent, seekable MF temporary file, never the application's stream.
 */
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
#define ARG ((R)0x80070057)
#define UNSUPPORTED ((R)0xc00d36c4)
#define NOMEM ((R)0x8007000e)
#define CAP 2048
#define BLOCK (256u*1024u)
#include "../src/stream_position.h"
extern H GetProcessHeap(void), HeapAlloc(H,U,Q);
extern int HeapFree(H,U,H);
extern U GetModuleFileNameW(H,W*,U),GetCurrentProcessId(void),GetEnvironmentVariableW(const W*,W*,U);
extern U GetCurrentThreadId(void);
extern Q GetTickCount64(void);
extern H CreateFileW(const W*,U,U,H,U,U,H);
extern int CloseHandle(H),WriteFile(H,const void*,U,U*,H);
extern H GetProcAddress(H,const char*),GetModuleHandleW(const W*),LoadLibraryW(const W*);
extern int FreeLibrary(H);
static H module,base;
static U serial;
int Entry(H instance,U why,H reserved){(void)reserved;if(why==1)module=instance;return 1;}
static void *alloc(Q n){return HeapAlloc(GetProcessHeap(),8,n);}
static void drop(H x){if(x)HeapFree(GetProcessHeap(),0,x);}
static W *append(W *dest,const W*s){while(*s)*dest++=*s++;*dest=0;return dest;}
static W *dir(W *buf){
 U n=GetModuleFileNameW(module,buf,CAP-80);
 if(!n||n>=CAP-80)return 0;
 while(n&&buf[n-1]!='\\'&&buf[n-1]!='/')--n;
 if(!n)return 0;
 buf[n]=0;return buf+n;
}
static char* hex(char *p,U n){
 for(int i=28;i>=0;i-=4)*p++="0123456789abcdef"[(n>>i)&15];
 return p;
}
static char* hex64(char *p,Q n){return hex(hex(p,(U)(n>>32)),(U)n);}
/* The per-call sequence number disambiguates concurrent reader probes. */
static void record(U id,const char *txt,Q n,int wide){
 W *file=alloc(CAP*2);if(!file)return;
 W *p=dir(file);
 if(p){
   append(p,L"we-video.log");
   H h=CreateFileW(file,4,7,0,4,128,0);
   if(h!=BAD){
     char line[240];U k;
     char *q=hex(line,GetCurrentProcessId());
     const char *s=" Reader ";while(*s)*q++=*s++;
     q=hex(q,id);*q++=' ';
     while(*txt&&q<line+150)*q++=*txt++;
     *q++=' ';q=wide?hex64(q,n):hex(q,(U)n);
     s=" tid ";while(*s)*q++=*s++;q=hex(q,GetCurrentThreadId());
     s=" tick ";while(*s)*q++=*s++;q=hex64(q,GetTickCount64());
     *q++='\r';*q++='\n';
     WriteFile(h,line,(U)(q-line),&k,0);CloseHandle(h);
   }
 }
 drop(file);
}
static void note(U id,const char *txt,U n){record(id,txt,n,0);}
static void note64(U id,const char *txt,Q n){record(id,txt,n,1);}
static R result(U id,R hr){note(id,"result hr",(U)hr);return hr;}
static R seek_position(U id,H src,Q maximum,Q*out){
 StreamPositionCheck check;
 R hr=stream_current_position(src,maximum,out,&check);
 if(check.count){
   note(id,"seek current first hr",check.hr[0]);note64(id,"seek current first position",check.value[0]);
 }
 if(check.count>1){
   note(id,"seek current second hr",check.hr[1]);note64(id,"seek current second position",check.value[1]);
 }
 note(id,"seek current validation hr",hr);
 return hr;
}
static int renderer(void){
 W *p=alloc(CAP*2);if(!p)return 0;
 U n=GetModuleFileNameW(0,p,CAP);
 const W name[]=L"wallpaper64.exe";
 int ok=0;
 if(n&&n<CAP){
   U i=n;while(i&&p[i-1]!='\\'&&p[i-1]!='/')--i;
   U j=0;
   while(name[j]&&i<n){
     W c=p[i++];if(c>='A'&&c<='Z')c+=32;
     if(name[j]!=c)break;
     j++;
   }
   ok=i==n&&!name[j];
 }
 drop(p);return ok;
}
typedef R (*Reader)(H,H,H*);
typedef R (*Temp)(U,U,U,H*);
/* Keep the original module loaded for the lifetime of its COM objects.
 * No loader calls are made under DllMain's loader lock. */
static Reader system_reader(void){
 H lib=__atomic_load_n(&base,2);
 if(!lib){
   W *file=alloc(CAP*2);if(!file)return 0;
   W *p=dir(file);
   if(p){append(p,L"we_mfbase.dll");lib=LoadLibraryW(file);}
   drop(file);
   if(lib){
     H expected=0;
     if(!__atomic_compare_exchange_n(&base,&expected,lib,0,5,5)){
       FreeLibrary(lib);lib=expected;
     }
   }
 }
 Reader r=lib?(Reader)GetProcAddress(lib,"MFCreateSourceReaderFromByteStream"):0;
 if(!r){
   H mf=GetModuleHandleW(L"mfplat.dll");
   if(mf)r=(Reader)GetProcAddress(mf,"MFCreateSourceReaderFromByteStream");
 }
 return r;
}
static const Guid attributes={0x2cd2d921,0xc447,0x44a7,{0xa1,0x3c,0x4a,0xda,0xbf,0xc2,0x47,0xe3}};
static const Guid mime={0xfc358289,0x3cb6,0x460c,{0xa4,0x24,0xb6,0x68,0x12,0x60,0x37,0x5a}};
static const Guid origin={0xfc358288,0x3cb6,0x460c,{0xa4,0x24,0xb6,0x68,0x12,0x60,0x37,0x5a}};
static int tag(const B*b,const char*s){for(U i=0;i<4;i++)if(b[i]!=(B)s[i])return 0;return 1;}
static void identify(H dst,const B*head,U n,U id){
 if(n<12||!tag(head+4,"ftyp")){note(id,"untyped copy",n);return;}
 H a=0;
 R hr=call(dst,0,&attributes,&a);
 if(hr>=0&&a){
   int audio=tag(head+8,"M4A ")||tag(head+8,"M4B ");
   int movie=tag(head+8,"qt  ");
   const W*kind=audio?L"audio/mp4":movie?L"video/quicktime":L"video/mp4";
   const W*name=audio?L"we-input.m4a":movie?L"we-input.mov":L"we-input.mp4";
   hr=call(a,25,&mime,kind);
   if(hr>=0)hr=call(a,25,&origin,name);
   call(a,2);
 }
 note(id,"ftyp attributes hr",hr);
}
/* Once an explicit repositioning or read was attempted, restore and verify the
 * original position on success and on failure. Invalid GetCurrentPosition
 * output is never clamped/used as an offset: only two agreeing current+0 Seek
 * results can recover it. Do not pass a partial copy or retry the raw stream. */
R MFCreateSourceReaderFromByteStream(H src,H attrs,H *out){
 if(!out)return ARG;
 *out=0;if(!src)return ARG;
 Reader read=system_reader();
 U id=__atomic_add_fetch(&serial,1,5);
 if(!read||read==MFCreateSourceReaderFromByteStream){note(id,"base unavailable",0);return result(id,FAIL);}
 if(!renderer()||attrs||!GetModuleHandleW(L"we_video_engine.dll")){
   note(id,"passthrough",!!attrs);return result(id,read(src,attrs,out));
 }
 W bypass[4]={0};
 if(GetEnvironmentVariableW(L"WE8_SKIP_PROBE",bypass,4)==1&&bypass[0]=='1'){
    note(id,"skip probe",UNSUPPORTED);return result(id,UNSUPPORTED);
 }
 note(id,"snapshot begin",0);
 note64(id,"source identity",(Q)src);
 H mf=GetModuleHandleW(L"mfplat.dll");
 Temp temp=mf?(Temp)GetProcAddress(mf,"MFCreateTempFile"):0;
 if(!temp){note(id,"temp API unavailable",0);return result(id,FAIL);}
 Q n=0,old=~0ull;
 R hr=call(src,4,&n);
 note(id,"length hr",(U)hr);note64(id,"length bytes",n);
 if(hr<0)return result(id,hr);
 if(n<1||n>=0x80000000ull){note64(id,"invalid length",n);return result(id,UNSUPPORTED);}
 hr=call(src,6,&old);
 note(id,"position hr",(U)hr);note64(id,"position bytes",old);
 U seek_mode=0;
 if(hr<0||old>n){
   if(hr>=0)note64(id,"position out of range",old);
   note(id,"position recovery begin",0);
   hr=seek_position(id,src,n,&old);
   if(hr<0)return result(id,hr);
   seek_mode=1;note64(id,"position recovered",old);
 }
 H dst=0;
 hr=temp(3,1,0,&dst); /* READWRITE, FAIL_IF_EXIST, NONE, delete on close */
 if(hr<0||!dst){note(id,"temp failed",hr);if(dst)call(dst,2);return result(id,hr<0?hr:FAIL);}
 B *buf=alloc(BLOCK);B head[12];
 U total=0,have=0;
 if(!buf){hr=NOMEM;goto done;}
 if(old){
   hr=call(src,7,(Q)0);note(id,"rewind hr",(U)hr);
   if(hr<0)goto restore;
   Q at=~0ull;hr=seek_mode?seek_position(id,src,n,&at):call(src,6,&at);
   note(id,"rewound position hr",(U)hr);note64(id,"rewound position bytes",at);
   if(hr<0||at){if(hr>=0)hr=FAIL;goto restore;}
 }
 note64(id,"read begin",old);
 while(total<n){
    U count=(n-total>BLOCK)?BLOCK:(U)(n-total),got=0;
    hr=call(src,9,buf,count,&got);
    if(hr<0||!got||got>count){if(hr>=0)hr=FAIL;break;}
    for(U i=0;i<got&&have<12;i++)head[have++]=buf[i];
    U off=0;
    while(off<got){
       U wrote=0;
       hr=call(dst,12,buf+off,got-off,&wrote);
       if(hr<0||!wrote||wrote>got-off){if(hr>=0)hr=FAIL;break;}
       off+=wrote;
    }
    if(hr<0)break;
    total+=got;
 }
restore:;
 R restored=call(src,7,old);
 note(id,"restore hr",(U)restored);
 if(restored<0)hr=restored;
 else{
   Q at=~0ull;
   restored=seek_mode?seek_position(id,src,n,&at):call(src,6,&at);
   note(id,"restored position hr",(U)restored);note64(id,"restored position bytes",at);
   if(restored<0)hr=restored;
   else if(at!=old){note64(id,"restore mismatch expected",old);hr=FAIL;}
 }
 if(hr<0||total!=n){note(id,"copy stopped",total);if(hr>=0)hr=FAIL;goto done;}
 /* The Wine file stream writes synchronously. Its Flush can be E_NOTIMPL.
  * Validate the size on the same open handle before rewinding instead. */
 Q stored=0;
 hr=call(dst,4,&stored);
 note(id,"temp length hr",(U)hr);note64(id,"temp length bytes",stored);
 if(hr<0||stored!=n){if(hr>=0)hr=FAIL;goto done;}
 hr=call(dst,7,(Q)0);
 note(id,"temp rewind hr",(U)hr);
 if(hr<0)goto done;
 identify(dst,head,have,id);
 note(id,"snapshot ready",total);
 hr=read(dst,attrs,out);
 if(hr>=0&&!*out)hr=FAIL;
 if(hr<0&&*out){call(*out,2);*out=0;}
done:
 drop(buf);call(dst,2);
 return result(id,hr);
}
