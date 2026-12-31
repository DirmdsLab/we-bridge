#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <stdint.h>
#include <time.h>
#define abi __attribute__((ms_abi))
typedef void *H;
typedef unsigned U;
typedef unsigned short W;
typedef unsigned long long Q;
static char unipath[4096];
static char *str(const W*s){U i=0;while(s[i]){unipath[i]=s[i];i++;}unipath[i]=0;return unipath;}
H abi GetProcessHeap(void){return 0;}
H abi HeapAlloc(H h,U u,Q n){return calloc(1,n);}
int abi HeapFree(H h,U u,H p){free(p);return 1;}
U abi GetModuleFileNameW(H a,W*b,U n){char*s="./mfmediaengine.dll";for(int i=0;s[i];i++)b[i]=s[i];return strlen(s);}
U abi GetTickCount(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return 1000u*t.tv_sec+t.tv_nsec/1000000;}
U abi GetCurrentProcessId(void){return getpid();}
U abi GetLastError(void){return 0;}
H abi CreateFileW(const W*p,U access,U share,H s,U disp,U mode,H tmpl){
 char*name=str(p);if(!strncmp(name,"Z:\\",3))name+=3;
 int fd=open(name,disp==1?O_RDWR|O_CREAT|O_EXCL:disp==4?O_WRONLY|O_APPEND|O_CREAT:O_RDONLY,0600);
 return (H)(intptr_t)fd;
}
int abi CloseHandle(H h){return !close((intptr_t)h);}
int abi WriteFile(H h,H data,U n,U*w,H z){*w=write((intptr_t)h,data,n);return *w==n;}
int abi ReadFile(H h,H data,U n,U*w,H z){*w=read((intptr_t)h,data,n);return *w<=n;}
int abi DeleteFileW(const W*p){return !unlink(str(p));}
int abi CopyFileW(const W*s,const W*d,int fail){
 char x[4096];strcpy(x,str(s));return link(x,str(d))==0;
}
int abi GetFileSizeEx(H h,Q*size){struct stat st;if(fstat((intptr_t)h,&st))return 0;*size=st.st_size;return 1;}
static U maplen;
H abi CreateFileMappingW(H h,H s,U prot,U hi,U size,const W*name){
 maplen=size;int fd=dup((intptr_t)h);if(ftruncate(fd,size))abort();return (H)(intptr_t)fd;}
H abi MapViewOfFile(H h,U a,U b,U c,Q size){return mmap(NULL,maplen,PROT_READ|PROT_WRITE,MAP_SHARED,(intptr_t)h,0);}
int abi UnmapViewOfFile(H p){return munmap(p,maplen);}
void abi Sleep(U t){usleep(t*1000);}
#include <assert.h>
typedef int (abi *Fn)(H,...);
typedef struct {Fn *v;} Obj;
typedef struct {U x;W y,z;unsigned char b[8];} Id;
static Id cls={0xb44392da,0x499b,0x446b,{0xa4,0xcb,0,0x5f,0xea,0xd0,0xe6,0xd5}},cf={1,0,0,{0xc0,0,0,0,0,0,0,0x46}},fac={0x4d645ace,0x26aa,0x4688,{0x9b,0xe1,0xdf,0x35,0x16,0x99,0x0b,0x93}};
int abi DllGetClassObject(Id*,Id*,Obj**);
H abi CreateThread(H a,Q b,U(abi *start)(H),H arg,U c,U*d){start(arg);return (H)(intptr_t)dup(1);}
static FILE *src;
static U uploaded,events;
static int rgba,windowmode,blits;
static Obj *windowengine;
H abi GetDC(H h){return h;}
int abi ReleaseDC(H h,H dc){return 1;}
int abi GetClientRect(H h,int*r){r[0]=r[1]=0;r[2]=160;r[3]=90;return 1;}
int abi IsWindow(H h){return 1;}
int abi StretchDIBits(H dc,int x,int y,int w,int h,int sx,int sy,int sw,int sh,const unsigned char*p,const U*bi,U use,U rop){
 assert(w==160&&h==90&&sw==160&&sh==90&&bi[2]==(U)-90&&p[2]>245&&p[0]<10);
 blits++;windowengine->v[42](windowengine);return h;
}
static int abi attr64(H o,Id*k,Q*out){if(!windowmode)return -1;assert(k->x==0xd988879b);*out=1;return 0;}
static int abi ok(H o){return 0;}
static int abi event(H o,U n,Q a,U b){if(n==14)events++;return 0;}
static int abi attr(H o,Id*k,Id*i,H*out){
 static Fn methods[4]={[2]=(Fn)ok,[3]=(Fn)event};static Obj cb={methods};
 assert(k->x==0xc60381b8&&i->x==0xfee7c112);*out=&cb;return 0;
}
static int abi len(H o,Q*n){long old=ftell(src);fseek(src,0,SEEK_END);*n=ftell(src);fseek(src,old,SEEK_SET);return 0;}
static int abi position(H o,Q*n){*n=ftell(src);return 0;}
static int abi setposition(H o,Q n){return fseek(src,n,SEEK_SET)?-1:0;}
static int abi currentposition(H o,U origin,long long offset,U flags,Q*out){
 assert(origin==1&&offset==0&&flags==0);*out=ftell(src);return 0;
}
static int abi readbytes(H o,H data,U n,U*read){*read=fread(data,1,n,src);return 0;}
static int abi update(H o,H dst,U idx,H box,unsigned char*p,U pitch,U depth){
 assert(pitch==640);
 printf("Upload %u BGRA %u %u %u %u\n",uploaded,p[0],p[1],p[2],p[3]);
 if(rgba){if(uploaded==64)assert(p[2]>245&&p[0]<10);else assert(p[0]>245&&p[2]<10);}
 else if(uploaded==1||(uploaded>=33&&uploaded<63))assert(p[0]>245&&p[2]<10);else assert(p[2]>245&&p[0]<10);
 uploaded++;return 0;
}
static int abi ctx(H o,H*out){
 static Fn m[49]={[2]=(Fn)ok,[48]=(Fn)update}; static Obj c={m};*out=&c;return 0;
}
static int abi dev(H o,H*out){
 static Fn m[41]={[2]=(Fn)ok,[40]=(Fn)ctx}; static Obj d={m};*out=&d;return 0;
}
static int abi qi(H o,Id*i,H*out){assert(i->x==0x6f15aaf2);*out=o;return 0;}
static int abi desc(H o,U*d){d[0]=160;d[1]=90;d[4]=rgba?28:87;d[5]=1;return 0;}
#define go(o,k,...) assert((o)->v[k](o,##__VA_ARGS__)>=0)
int main(){
 src=fopen("test.mp4","rb");
 Obj *a=0,*b=0,*e=0;
 Fn am[18]={[8]=(Fn)attr64,[17]=(Fn)attr},sm[18]={[4]=(Fn)len,[6]=(Fn)position,[7]=(Fn)setposition,[9]=(Fn)readbytes,[15]=(Fn)currentposition};
 Fn tm[11]={[0]=(Fn)qi,[2]=(Fn)ok,[3]=(Fn)dev,[10]=(Fn)desc};
 Obj at={am},s={sm},texture={tm};
 assert(!DllGetClassObject(&cls,&cf,&a));go(a,3,NULL,&fac,&b);go(b,3,0,&at,&e);
 go(e,45,&s,NULL);assert(events==1);
 U w,h;go(e,40,&w,&h);assert(w==160&&h==90);
 for(int i=0;i<3;i++){
  Q ts=0;int(abi *seek)(H,double)=(void*)e->v[17];assert(!seek(e,i==1?1.2:0.0));
  assert(e->v[44](e,&ts)==0);assert(!e->v[43](e,&texture,NULL,NULL,NULL));
 }
 assert(uploaded==3);
 for(int i=0;i<60;i++){
   Q ts=0;int(abi *seek)(H,double)=(void*)e->v[17];assert(!seek(e,(i+0.02)/30));
   assert(e->v[44](e,&ts)==0);
   assert(!e->v[43](e,&texture,NULL,NULL,NULL));
   assert(e->v[44](e,&ts)==1);
 }
 assert(uploaded==63);
 go(e,42);go(e,2);
 e=0;go(b,3,0,&at,&e);rgba=1;
 assert(e->v[6](e,L"https://example.invalid/video.mp4")<0);
 go(e,6,L"file:///Z:/test.mp4");assert(events==2);
 go(e,40,&w,&h);assert(w==160&&h==90);
 int(abi *seek2)(H,double)=(void*)e->v[17];Q ts=0;
 assert(!seek2(e,0.0));go(e,44,&ts);go(e,43,&texture,NULL,NULL,NULL);
 assert(!seek2(e,1.2));go(e,44,&ts);go(e,43,&texture,NULL,NULL,NULL);
 assert(uploaded==65);
 go(e,42);go(e,2);
 windowmode=1;e=0;go(b,3,0,&at,&e);windowengine=e;
 go(e,6,L"Z:\\test.mp4");assert(events==3&&blits==1);
 go(e,42);go(e,2);go(b,2);go(a,2);
 fclose(src);return 0;
}
