/* WE Export: a narrow, synchronous Media Foundation sink writer for x64 Wine.
 * No CRT. Build with build.sh on Linux x86_64. Output is encoded by host.py.
 * Only the MP4 file path or IMFByteStream passed by the caller receives output.
 * Win32 types are explicit because Linux and Windows disagree on sizeof(long).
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
#define INVALID ((R)0x80070057)
#define NOIF ((R)0x80004002)
#define UNSUP ((R)0x80004001)
#define CAP 2048
#define HDR 4096
#define MAXBYTES (160u*1024*1024)
extern H GetProcessHeap(void), HeapAlloc(H,U,Q);
extern int HeapFree(H,U,H);
extern U GetModuleFileNameW(H,W*,U),GetTickCount(void),GetCurrentProcessId(void),GetLastError(void);
extern H CreateFileW(const W*,U,U,H,U,U,H);
extern int CloseHandle(H),WriteFile(H,const void*,U,U*,H),ReadFile(H,H,U,U*,H),DeleteFileW(const W*);
extern int CopyFileW(const W*,const W*,int),GetFileSizeEx(H,Q*);
extern H CreateFileMappingW(H,H,U,U,U,const W*),MapViewOfFile(H,U,U,U,Q);
extern int UnmapViewOfFile(H);
extern void Sleep(U);
static H module;
int Entry(H instance,U why,H reserved){(void)reserved;if(why==1)module=instance;return 1;}
static void *alloc(Q n){return HeapAlloc(GetProcessHeap(),8,n);}
static void drop(H x){if(x)HeapFree(GetProcessHeap(),0,x);}
static int same(const Guid*a,const Guid*b){
 for(U i=0;i<16;i++)if(((const B*)a)[i]!=((const B*)b)[i])return 0;
 return 1;
}
static void copy(B*d,const B*s,U n){
#ifdef __x86_64__
 __asm__ volatile("rep movsb":"+D"(d),"+S"(s),"+c"(n)::"memory");
#else
 for(U i=0;i<n;i++)d[i]=s[i];
#endif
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
static void note(const char *txt,U n){
 W *file=alloc(CAP*2);if(!file)return;
 W *p=dir(file);
 if(p){
   append(p,L"we-export.log");
   H h=CreateFileW(file,4,7,0,4,128,0);
   if(h!=BAD){
     char line[180];U i=0,k;
     while(*txt&&i<150)line[i++]=*txt++;
     line[i++]=' ';
     for(int j=28;j>=0;j-=4)line[i++]="0123456789abcdef"[(n>>j)&15];
     line[i++]='\r';line[i++]='\n';WriteFile(h,line,i,&k,0);CloseHandle(h);
   }
 }
 drop(file);
}
static const Guid unknown={0,0,0,{0xc0,0,0,0,0,0,0,0x46}};
static const Guid writerid={0x3137f1cd,0xfe5e,0x4805,{0xa5,0xd8,0xfb,0x47,0x74,0x48,0xcb,0x3d}};
static const Guid major={0x48eba18e,0xf8c9,0x4687,{0xbf,0x11,0x0a,0x74,0xc9,0xf9,0x6a,0x8f}};
static const Guid subtype={0xf7e34c9a,0x42e8,0x4714,{0xb7,0x4b,0xcb,0x29,0xd7,0x2c,0x35,0xe5}};
static const Guid sizekey={0x1652c33d,0xd6b2,0x4012,{0xb8,0x34,0x72,0x03,0x08,0x49,0xa3,0x7d}};
static const Guid ratekey={0xc459a2e8,0x3d2c,0x4e44,{0xb1,0x32,0xfe,0xe5,0x15,0x6c,0x7b,0xb0}};
static const Guid pitchkey={0x644b4e48,0x1e02,0x4516,{0xb0,0xeb,0xc0,0x1c,0xa9,0xd4,0x9a,0xc6}};
static const Guid sampkey={0x5faeeae7,0x0290,0x4c31,{0x9e,0x8a,0xc5,0x34,0xf6,0x8d,0x9d,0xba}};
static const Guid chankey={0x37e48bf5,0x645e,0x4c5b,{0x89,0xde,0xad,0xa9,0xe2,0x9b,0x69,0x6a}};
static const Guid bitskey={0xf2deb57f,0x40fa,0x4764,{0xaa,0x33,0xed,0x4f,0x2d,0x1f,0xf6,0x69}};
static const Guid asynckey={0x48cb183e,0x7b0b,0x46f4,{0x82,0x2e,0x5e,0x1d,0x2d,0xda,0x43,0x54}};
typedef struct {
 Method *v, methods[14];
 U refs,n,kind[2],w,h,num,den,pix,pitch,pcm,sr,ch,bits,capacity,frames,complete,failed,locked;
 H stream,handle,mapping;
 U *buf;
 W url[CAP],job[CAP],out[CAP];
} Writer;
static U addref(Writer*a){return __atomic_add_fetch(&a->refs,1,__ATOMIC_SEQ_CST);}
static R qi(Writer*a,const Guid*id,H *out){
 if(!out||!id)return INVALID;
 *out=0;if(!same(id,&unknown)&&!same(id,&writerid))return NOIF;
 addref(a);*out=a;return 0;
}
static void state(Writer*a,U x){__atomic_store_n(&a->buf[1],x,__ATOMIC_RELEASE);}
static U release(Writer*a){
 U n=__atomic_sub_fetch(&a->refs,1,__ATOMIC_SEQ_CST);if(n)return n;
 if(a->buf){if(!a->complete)state(a,6);UnmapViewOfFile(a->buf);}
 if(a->mapping)CloseHandle(a->mapping);
 if(a->handle&&a->handle!=BAD){CloseHandle(a->handle);DeleteFileW(a->job);}
 if(a->stream)call(a->stream,2);
 drop(a);return 0;
}
static U guidval(H t,const Guid*k){Guid g={0};return call(t,10,k,&g)<0?0:g.x;}
static U get32(H t,const Guid*k,U d){U v;return call(t,7,k,&v)<0?d:v;}
static void video(Writer*a,H t){
 Q z=0;
 if(call(t,8,&sizekey,&z)>=0&&z){a->w=z>>32;a->h=(U)z;}
 if(call(t,8,&ratekey,&z)>=0&&z){a->num=z>>32;a->den=(U)z;}
}
static R add(Writer*a,H t,U*index){
 if(!t||!index||a->n>=2||a->buf)return INVALID;
 U m=guidval(t,&major);
 note("AddStream output subtype",guidval(t,&subtype));
 if(m==0x73646976)video(a,t);
 else if(m!=0x73647561)return INVALID;
 if(a->n&&a->kind[0]==m)return INVALID;
 *index=a->n;a->kind[a->n++]=m;return 0;
}
static R input(Writer*a,U i,H t,H options){
 (void)options;if(!t||i>=a->n||a->buf)return INVALID;
 U sub=guidval(t,&subtype);note("SetInputMediaType subtype",sub);
 if(a->kind[i]==0x73646976){
   video(a,t);a->pix=sub;a->pitch=get32(t,&pitchkey,0);
 }else{
   a->pcm=sub;a->sr=get32(t,&sampkey,0);a->ch=get32(t,&chankey,0);a->bits=get32(t,&bitskey,0);
 }
 return sub?0:INVALID;
}
static R exchange(Writer*a,U req,U want,U ms){
 if(a->failed)return FAIL;
 state(a,req);U start=GetTickCount();
 for(;;){
   U x=__atomic_load_n(&a->buf[1],__ATOMIC_ACQUIRE);
   if(x==want)return 0;
   if(x==7||x==6||GetTickCount()-start>ms){
     note("Host error or timeout at stage",req);a->failed=1;state(a,6);return FAIL;
   }
   Sleep(1);
 }
}
static U serial;
static R begin(Writer*a){
 if(a->handle||!a->pix||!a->w||!a->h||!a->num||!a->den||a->w>8192||a->h>8192){
    note("BeginWriting missing type, dimensions or FPS",a->pix);return INVALID;
 }
 Q cap=(Q)a->h*(a->w*4u+512u);
 if(cap>MAXBYTES)return INVALID;
 a->capacity=(U)cap<1048576?1048576:(U)cap;
 W*p=dir(a->job);if(!p)return FAIL;
 p=append(p,L"we-");p=hex(p,GetCurrentProcessId());p=hex(p,GetTickCount());
 p=hex(p,__atomic_add_fetch(&serial,1,__ATOMIC_SEQ_CST));append(p,L".frames");
 append(append(a->out,a->job),L".mp4");
 a->handle=CreateFileW(a->job,0xc0000000,7,0,1,128,0);
 if(a->handle==BAD){note("Shared file error",GetLastError());return FAIL;}
 a->mapping=CreateFileMappingW(a->handle,0,4,0,a->capacity+HDR,0);
 if(!a->mapping){note("Mapping failed",GetLastError());return FAIL;}
 U*b=a->buf=MapViewOfFile(a->mapping,6,0,0,0);if(!b)return FAIL;
 b[0]=0x57454d31;b[2]=a->w;b[3]=a->h;b[4]=a->num;b[5]=a->den;
 b[6]=a->pix;b[7]=a->pitch;b[8]=a->pcm;b[9]=a->sr;b[10]=a->ch;b[11]=a->bits;
 note("BeginWriting, waiting for FFmpeg host",a->w);
 return exchange(a,1,2,15000);
}
static R writeone(Writer*a,U i,H sample){
 if(i>=a->n||!a->buf||!sample||a->complete||a->failed)return INVALID;
 H media=0;R hr=call(sample,41,&media); /* IMFSample::ConvertToContiguousBuffer */
 if(hr<0||!media){note("ConvertToContiguousBuffer failed",hr);return FAIL;}
 B*src=0;U max=0,n=0;
 hr=call(media,3,&src,&max,&n); /* IMFMediaBuffer::Lock */
 if(hr>=0){
   if(!n||n>a->capacity||n>max||!src){note("Invalid sample size",n);hr=FAIL;}
   else{
     copy((B*)a->buf+HDR,src,n);
     a->buf[12]=n;a->buf[13]=(a->kind[i]==0x73647561);
   }
   call(media,4);
 }else note("Media buffer lock failed",hr);
 call(media,2);
 if(hr<0)return hr;
 hr=exchange(a,3,2,60000);
 if(hr>=0&&!a->buf[13])a->frames++;
 return hr;
}
static R writeframe(Writer*a,U i,H sample){
 while(__atomic_exchange_n(&a->locked,1,__ATOMIC_ACQUIRE))Sleep(1);
 R r=writeone(a,i,sample);
 if(r<0)a->failed=1;
 __atomic_store_n(&a->locked,0,__ATOMIC_RELEASE);return r;
}
static R deliver(Writer*a){
 if(!a->stream){
   if(CopyFileW(a->out,a->url,1))return 0;
   U err=GetLastError();
   if(err!=80&&err!=183){note("Cannot create destination",err);return FAIL;}
 }
 H dst=0;Q existing=0;
 if(!a->stream){
   dst=CreateFileW(a->url,0x40000000,0,0,3,128,0);
   if(dst==BAD)return FAIL;
   if(!GetFileSizeEx(dst,&existing)||existing){
      note("Refusing to overwrite existing video",1);CloseHandle(dst);return FAIL;
   }
 }
 H f=CreateFileW(a->out,0x80000000,1,0,3,128,0);
 B*b=alloc(65536);R hr=FAIL;
 if(f!=BAD&&b){
   U n,k;Q total=0;
   while(ReadFile(f,b,65536,&n,0)){
     if(!n){if(total>0)hr=0;break;}
     k=0;
     if(a->stream){if(call(a->stream,12,b,n,&k)<0)break;}
     else if(!WriteFile(dst,b,n,&k,0))break;
     if(k!=n)break;
     total+=n;
   }
   if(!hr&&a->stream)hr=call(a->stream,16);
 }
 if(f!=BAD)CloseHandle(f);
 if(dst)CloseHandle(dst);
 drop(b);return hr;
}
static R finish(Writer*a){
 if(!a->buf||a->failed||!a->frames||a->complete)return FAIL;
 if(exchange(a,4,5,180000)<0)return FAIL;
 a->complete=1;
 R r=deliver(a);
 if(!r){DeleteFileW(a->out);note("MP4 delivered, frame count (hex)",a->frames);}
 else note("Delivery failed, intermediate MP4 retained",GetLastError());
 return r;
}
static R ok(H a,...){(void)a;return 0;}
static R unsupported(H a,...){(void)a;return UNSUP;}
static R service(Writer*a,U i,H s,H id,H*out){(void)a;(void)i;(void)s;(void)id;if(out)*out=0;return NOIF;}
R MFCreateSinkWriterFromURL(const W*url,H stream,H attrs,Writer**out){
 if(!out)return INVALID;
 *out=0;note("WE MP4 writer v1, byte stream",stream!=0);
 U type;
 if(attrs&&call(attrs,4,&asynckey,&type)>=0){note("Async callback unsupported",0);return UNSUP;}
 Writer*a=alloc(sizeof(*a));if(!a)return FAIL;
 if(stream){call(stream,1);a->stream=stream;}
 else{
   if(!url){drop(a);return INVALID;}
   U n=0;while(n<CAP&&url[n])n++;
   if(n<5||n>=CAP||(url[n-4]!='.'||(url[n-3]|32)!='m'||(url[n-2]|32)!='p'||url[n-1]!='4')){
     note("Expected local .mp4 output",n);drop(a);return INVALID;
   }
   if(n>=9&&url[4]==':'&&url[5]=='/'&&url[6]=='/'&&url[7]=='/')url+=8;
   append(a->url,url);
 }
 a->refs=1;a->v=a->methods;
 Method*m=a->methods;
 m[0]=(Method)qi;m[1]=(Method)addref;m[2]=(Method)release;m[3]=(Method)add;
 m[4]=(Method)input;m[5]=(Method)begin;m[6]=(Method)writeframe;m[7]=ok; /* fixed cadence */
 m[8]=unsupported;m[9]=ok;m[10]=ok; /* marker, end, flush */
 m[11]=(Method)finish;m[12]=(Method)service;m[13]=unsupported;
 *out=a;return 0;
}
