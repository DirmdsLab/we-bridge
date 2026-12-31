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
U abi GetModuleFileNameW(H a,W*b,U n){char*s="./mfreadwrite.dll";for(int i=0;s[i];i++)b[i]=s[i];return strlen(s);}
U abi GetTickCount(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return 1000u*t.tv_sec+t.tv_nsec/1000000;}
U abi GetCurrentProcessId(void){return getpid();}
U abi GetLastError(void){return 0;}
H abi CreateFileW(const W*p,U access,U share,H s,U disp,U mode,H tmpl){
 int fd=open(str(p),disp==1?O_RDWR|O_CREAT|O_EXCL:disp==4?O_WRONLY|O_APPEND|O_CREAT:O_RDONLY,0600);
 return (H)(intptr_t)fd;
}
int abi CloseHandle(H h){return !close((intptr_t)h);}
int abi WriteFile(H h,H data,U n,U*w,H z){*w=write((intptr_t)h,data,n);return *w==n;}
int abi ReadFile(H h,H data,U n,U*w,H z){*w=read((intptr_t)h,data,n);return *w<=n;}
int abi DeleteFileW(const W*p){return !unlink(str(p));}
int abi CopyFileW(const W*s,const W*d,int fail){
 char x[4096];strcpy(x,str(s));return link(x,str(d))==0;
}
int abi GetFileSizeEx(H h,Q*size){return 0;}
static U maplen;
H abi CreateFileMappingW(H h,H s,U prot,U hi,U size,const W*name){
 maplen=size;int fd=dup((intptr_t)h);if(ftruncate(fd,size))abort();return (H)(intptr_t)fd;}
H abi MapViewOfFile(H h,U a,U b,U c,Q size){return mmap(NULL,maplen,PROT_READ|PROT_WRITE,MAP_SHARED,(intptr_t)h,0);}
int abi UnmapViewOfFile(H p){return munmap(p,maplen);}
void abi Sleep(U t){usleep(t*1000);}
typedef int (abi *Fn)(H,...);
typedef struct {Fn *v;U sub;} Obj;
static U width,height;
static unsigned char *frame;
int abi getGuid(Obj*o,U*k,U*v){*v=*k==0x48eba18e?0x73646976:o->sub;return 0;}
int abi get64(Obj*o,U*k,Q*v){*v=*k==0x1652c33d?((Q)width<<32)+height:((Q)30<<32)+1;return 0;}
int abi get32(Obj*o,U*k,U*v){*v=width*4;return 0;}
int abi noop(H h){return 0;}
int abi lock(H o,H*p,U*max,U*current){*p=frame;*max=*current=width*height*4;return 0;}
int abi convert(H o,H*v){*v=o;return 0;}
int abi MFCreateSinkWriterFromURL(W*,H,H,Obj**);
#define run(expr) do{int hr=(expr); if(hr<0){fprintf(stderr,"FAILED line %d %x\n",__LINE__,hr);exit(1);}}while(0)
int main(int argc,char**argv){
 width=atoi(argv[1]);height=atoi(argv[2]);U count=atoi(argv[3]);frame=malloc(width*height*4);
 W outname[]={'t','e','s','t','.','m','p','4',0};
 Obj*obj=0;run(MFCreateSinkWriterFromURL(outname,NULL,NULL,&obj));
 Fn media[11]={[7]=(Fn)get32,[8]=(Fn)get64,[10]=(Fn)getGuid};
 Fn sample[42]={[2]=(Fn)noop,[3]=(Fn)lock,[4]=(Fn)noop,[41]=(Fn)convert};
 Obj desc={media,0x34363248},buf={sample,0};U i;
 run(obj->v[3](obj,&desc,&i));desc.sub=22;
 run(obj->v[4](obj,i,&desc,NULL));run(obj->v[5](obj));
 for(U n=0;n<count;n++){
   for(U p=0;p<width*height;p++)((U*)frame)[p]=((p/width<height/2)?0xff0000:0x0000ff)+(n<<8);
   run(obj->v[6](obj,i,&buf));
 }
 run(obj->v[9](obj,i));run(obj->v[11](obj));run(obj->v[2](obj));free(frame);return 0;
}
