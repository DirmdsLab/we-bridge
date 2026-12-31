/* Exercise the adapter's Win64 ABI without WE or Wine binaries. Streams model
 * partial I/O, success-with-wrong-position and failing methods with side effects. */
#include <stdio.h>
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#define abi __attribute__((ms_abi))
typedef unsigned U;
typedef unsigned short W;
typedef unsigned long long Q;
typedef void* H;
typedef int R;
typedef struct { U x; W y,z; unsigned char b[8]; } Guid;
typedef struct { H *v; unsigned char *data; Q n,pos; int refs,mime,ext; } Stream;
#define FAIL ((R)0x80004005)
#define UNSUPPORTED ((R)0xc00d36c4)
#define HR_LENGTH ((R)0x80070001)
#define HR_POSITION ((R)0x80070002)
#define HR_REWIND ((R)0x80070003)
#define HR_RESTORE ((R)0x80070004)
#define HR_IO ((R)0x80070005)
enum { NONE, SHORT_READ, WRITE_ERROR, TEMP_ERROR, RESTORE_ERROR, LENGTH_ERROR,
       OVERREAD, RESOLVER_ERROR, POSITION_ERROR, REWIND_ERROR, REWIND_FALSE_SUCCESS,
       RESTORE_FALSE_SUCCESS, TEMP_LENGTH_ERROR, TEMP_REWIND_ERROR,
       RESOLVER_NULL_SUCCESS, RESOLVER_ERROR_WITH_RESULT,
       POSITION_AFTER_REWIND_ERROR, POSITION_AFTER_RESTORE_ERROR,
       BUFFER_ALLOCATION_ERROR, TEMP_NULL_SUCCESS, ZERO_WRITE, OVERWRITE,
       READ_ERROR, TEMP_ERROR_WITH_OBJECT };
static int heap,skip,other,off,fail,temps,reads,probes,original,live;
static int source_seeks,source_positions;
enum { POS_REAL, POS_ASCII, POS_ERROR, POS_NO_OUTPUT };
enum { CURRENT_REAL, CURRENT_ERROR, CURRENT_NO_OUTPUT, CURRENT_ASCII,
       CURRENT_DIFFERENT, CURRENT_SECOND_ERROR, CURRENT_SECOND_NO_OUTPUT,
       CURRENT_REWIND_ERROR, CURRENT_RESTORE_ERROR, CURRENT_RESTORE_NO_OUTPUT,
       CURRENT_STALE };
static int position_reply,current_reply,current_queries;
static Q bad_position;
static Stream *active;
static Q expected_old;
static char logs[65536];
static size_t logsize;
static int eq(const W*a,const W*b){while(*a&&*a==*b){a++;b++;}return *a==*b;}
H abi GetProcessHeap(void){return 0;}
H abi HeapAlloc(H h,U u,Q n){
 if(fail==BUFFER_ALLOCATION_ERROR&&n==262144)return 0;
 void *p=calloc(1,n);if(p)heap++;return p;
}
R abi HeapFree(H h,U u,H p){heap--;free(p);return 1;}
U abi GetModuleFileNameW(H h,W*s,U n){
 const W*path=h?L"S:\\we\\mfreadwrite.dll":other?L"S:\\we\\bin\\wallpaperui.exe":L"S:\\we\\Wallpaper64.exe";
 U i=0;while(path[i]){s[i]=path[i];i++;assert(i<n);}s[i]=0;return i;
}
U abi GetCurrentProcessId(void){return 432;}
U abi GetCurrentThreadId(void){return 796;}
Q abi GetTickCount64(void){return 0x123456789abcdef0ull;}
H abi CreateFileW(const W*p,U a,U b,H s,U d,U e,H o){assert(eq(p,L"S:\\we\\we-video.log"));return (H)3;}
R abi WriteFile(H h,char*b,U n,U*k,H o){
 assert(h==(H)3&&n<240&&logsize+n<sizeof(logs));
 memcpy(logs+logsize,b,n);logsize+=n;logs[logsize]=0;*k=n;return 1;
}
R abi CloseHandle(H h){return 1;}
U abi GetEnvironmentVariableW(const W*k,W*val,U n){assert(eq(k,L"WE8_SKIP_PROBE"));val[0]='1';return skip;}
H abi GetModuleHandleW(const W*name){
 if(eq(name,L"mfplat.dll"))return (H)1;
 assert(eq(name,L"we_video_engine.dll"));return off?0:(H)4;
}
H abi LoadLibraryW(const W*name){assert(eq(name,L"S:\\we\\we_mfbase.dll"));return (H)2;}
R abi FreeLibrary(H lib){abort();}
static R abi length(Stream*s,Q*n){
 *n=s->n;
 if(s==active&&fail==LENGTH_ERROR)return HR_LENGTH;
 if(s!=active&&fail==TEMP_LENGTH_ERROR){(*n)--;return 0;}
 return 0;
}
static R abi pos(Stream*s,Q*p){
 if(s!=active){*p=s->pos;return 0;}
 source_positions++;
 if(position_reply==POS_ERROR)return HR_POSITION;
 if(position_reply==POS_NO_OUTPUT)return 0;
 if(position_reply==POS_ASCII){*p=bad_position;return 0;}
 *p=s->pos;
 if(fail==POSITION_ERROR&&source_positions==1)return HR_POSITION;
 if(fail==POSITION_AFTER_REWIND_ERROR&&source_positions==2)return HR_POSITION;
 if(fail==POSITION_AFTER_RESTORE_ERROR&&source_positions==3)return HR_POSITION;
 return 0;
}
/* Exact IMFByteStream::Seek prototype also checks Win64 argument placement.
 * GetCurrentPosition can lie independently while this API has a real cursor. */
static R abi current(Stream*s,U origin,long long offset,U flags,Q*out){
 assert(s==active&&origin==1&&offset==0&&flags==0&&out);
 current_queries++;
 if(fail==POSITION_ERROR)return HR_POSITION;
 if(current_reply==CURRENT_ERROR)return HR_IO;
 if(current_reply==CURRENT_NO_OUTPUT)return 0;
 if(current_reply==CURRENT_SECOND_ERROR&&current_queries==2)return HR_IO;
 if(current_reply==CURRENT_SECOND_NO_OUTPUT&&current_queries==2)return 0;
 if(current_reply==CURRENT_REWIND_ERROR&&source_seeks==1)return HR_POSITION;
 if(current_reply==CURRENT_RESTORE_ERROR&&source_seeks==2)return HR_POSITION;
 if(current_reply==CURRENT_RESTORE_NO_OUTPUT&&source_seeks==2)return 0;
 *out=current_reply==CURRENT_ASCII?bad_position:
      current_reply==CURRENT_STALE?expected_old:s->pos;
 if(current_reply==CURRENT_DIFFERENT&&current_queries==2)(*out)++;
 return 0;
}
static R abi seek(Stream*s,Q p){
 assert(p<=s->n);
 if(s!=active){
   if(fail==TEMP_REWIND_ERROR)return HR_REWIND;
   s->pos=p;return 0;
 }
 source_seeks++;
 int rewind=source_seeks==1&&expected_old&&p==0;
 if(rewind&&fail==REWIND_ERROR){s->pos=1;return HR_REWIND;}
 if(rewind&&fail==REWIND_FALSE_SUCCESS)return 0;
 if(!rewind&&fail==RESTORE_ERROR)return HR_RESTORE;
 if(!rewind&&fail==RESTORE_FALSE_SUCCESS)return 0;
 s->pos=p;return 0;
}
static R abi readbytes(Stream*s,H buf,U n,U*out){
 assert(s==active&&s->pos+n<=s->n&&buf&&out&&n&&n<=262144);
 reads++;
 if(fail==SHORT_READ&&s->pos){*out=0;return 0;}
 if(fail==OVERREAD){*out=n+1;return 0;}
 if(fail==READ_ERROR)return HR_IO;
 if(n>40001)n=40001;
 if(!s->pos)n=n>5?5:n;
 memcpy(buf,s->data+s->pos,n);s->pos+=n;*out=n;return 0;
}
static R abi writebytes(Stream*s,H buf,U n,U*out){
 assert(s!=active&&s->n+n<=active->n&&s->pos==s->n);
 if(fail==WRITE_ERROR)return HR_IO;
 if(fail==ZERO_WRITE){*out=0;return 0;}
 if(fail==OVERWRITE){*out=n+1;return 0;}
 if(n>4095)n=4095;
 memcpy(s->data+s->pos,buf,n);s->n+=n;s->pos+=n;*out=n;return 0;
}
static R abi release(Stream*s){
 assert(s!=active&&s->refs>0);
 if(!--s->refs){free(s->data);free(s);live--;}
 return 0;
}
static R abi qi(Stream*s,Guid*k,H*out){
 assert(k->x==0x2cd2d921);*out=s;s->refs++;return 0;
}
static R abi setstr(Stream*s,Guid*k,const W*v){
 if(k->x==0xfc358289)s->mime=eq(v,L"video/mp4");
 else{assert(k->x==0xfc358288);s->ext=eq(v,L"we-input.mp4");}
 return 0;
}
static R abi temp(U mode,U create,U flags,H*out){
 static H methods[26]={[0]=qi,[2]=release,[4]=length,[6]=pos,[7]=seek,[12]=writebytes,[25]=setstr};
 assert(mode==3&&create==1&&!flags);
 if(fail==TEMP_ERROR)return HR_IO;
 if(fail==TEMP_NULL_SUCCESS)return 0;
 Stream*s=calloc(1,sizeof(*s));s->v=methods;s->data=malloc(active->n);s->refs=1;
 live++;temps++;*out=s;return fail==TEMP_ERROR_WITH_OBJECT?HR_IO:0;
}
static R abi real_reader(Stream*s,H attrs,H*out){
 if(s==active){assert(attrs||other||off);original++;*out=s;return 0;}
 assert(!attrs&&s->pos==0&&s->n==active->n&&s->mime&&s->ext&&s->refs==1);
 assert(!memcmp(s->data,active->data,s->n)&&active->pos==expected_old);
 probes++;
 if(fail==RESOLVER_ERROR)return HR_IO;
 if(fail==RESOLVER_NULL_SUCCESS)return 0;
 s->refs++;*out=s;return fail==RESOLVER_ERROR_WITH_RESULT?HR_IO:0;
}
H abi GetProcAddress(H lib,const char*name){
 if(lib==(H)1){assert(!strcmp(name,"MFCreateTempFile"));return temp;}
 assert(lib==(H)2&&!strcmp(name,"MFCreateSourceReaderFromByteStream"));return real_reader;
}
R abi MFCreateSourceReaderFromByteStream(H,H,H*);
R abi Entry(H,U,H);
static void reset(int failure,Q at){
 fail=failure;expected_old=active->pos=at;source_seeks=source_positions=0;
 position_reply=POS_REAL;current_reply=CURRENT_REAL;current_queries=0;
 bad_position=0x76202c3165727574ull;
 logsize=0;logs[0]=0;
}
static R probe(H*out){
 R hr=MFCreateSourceReaderFromByteStream(active,0,out);
 assert(strstr(logs,"000001b0 Reader "));
 assert(strstr(logs," tid 0000031c tick 123456789abcdef0\r\n"));
 assert(strstr(logs,"result hr "));
 assert(!heap);
 return hr;
}
int main(int argc,char**argv){
 static H methods[18]={[4]=length,[6]=pos,[7]=seek,[9]=readbytes,[15]=current};
 assert(argc==2);Entry((H)7,1,0);
 Stream src={.v=methods,.n=800019,.pos=17};
 src.data=calloc(1,src.n);active=&src;
 FILE*fp=fopen(argv[1],"rb");assert(fp&&fread(src.data,1,src.n,fp)>12);fclose(fp);
 assert(!memcmp(src.data+4,"ftyp",4));
 Stream *saved[4];
 for(int i=0;i<4;i++){
   reset(NONE,17);src.data[310432]=i+1;H out=0;
   assert(!probe(&out));saved[i]=out;
   assert(src.pos==17&&out!=&src&&live==i+1&&current_queries==0);
 }
 free(src.data);src.data=0;
 for(int i=3;i>=0;i--){assert(saved[i]->data[310432]==i+1);release(saved[i]);}
 assert(!live&&temps==4&&probes==4);
 src.data=calloc(1,src.n);memcpy(src.data+4,"ftypisom",8);
 for(int f=SHORT_READ;f<=TEMP_ERROR_WITH_OBJECT;f++){
   reset(f,17);H out=(H)5;int before=probes;
   assert(probe(&out)<0&&!out);
   if(f!=RESTORE_ERROR&&f!=RESTORE_FALSE_SUCCESS)assert(src.pos==17);
   assert(!live&&!original);
   if(f==REWIND_ERROR){
     assert(source_seeks==2&&strstr(logs,"rewind hr 80070003"));
     assert(strstr(logs,"restored position bytes 0000000000000011"));
     assert(probes==before);
   }
   if(f==LENGTH_ERROR)assert(strstr(logs,"result hr 80070001")&&!source_seeks);
   if(f==POSITION_ERROR)assert(strstr(logs,"position hr 80070002")&&!source_seeks);
   if(f==RESTORE_ERROR)assert(strstr(logs,"result hr 80070004"));
   if(f==RESTORE_FALSE_SUCCESS)assert(strstr(logs,"restore mismatch expected 0000000000000011"));
   if(f!=RESOLVER_ERROR&&f!=RESOLVER_NULL_SUCCESS&&f!=RESOLVER_ERROR_WITH_RESULT)
     assert(probes==before);
 }
 /* EOF is a valid position. Both zero and EOF must survive successful probes. */
 Q valid[]={0,src.n};
 for(U i=0;i<2;i++){
   reset(NONE,valid[i]);H out=0;assert(!probe(&out)&&out);
   assert(src.pos==valid[i]&&source_seeks==(valid[i]?2:1));release(out);assert(!live);
 }
 /* Invalid/sentinel-like offsets are reported in full and never sought/read. */
 Q invalid[]={src.n+1,0x100000000ull,0xffffffffffffffffull};
 const char*want[]={"position bytes 00000000000c3514","position bytes 0000000100000000","position bytes ffffffffffffffff"};
 for(U i=0;i<3;i++){
   reset(NONE,invalid[i]);H out=(H)5;int before=reads,t=temps,p=probes;
   assert(probe(&out)==FAIL&&!out&&src.pos==invalid[i]);
   assert(reads==before&&temps==t&&probes==p&&!source_seeks&&!live);
   assert(strstr(logs,want[i])&&strstr(logs,"position out of range "));
   assert(strstr(logs,"position hr 00000000")&&strstr(logs,"result hr 80004005"));
 }
 /* Exact values reported by WE are text bytes, not usable seek offsets.
  * A valid independent cursor query permits zero/nonzero/EOF copies and
  * verifies restoration through the same API, never through the lying one. */
 Q ascii[]={0x76202c3165727574ull,0x29792e657a69536cull,
            0x6d6f6f6c62203d2bull,0x2f62696c2f757572ull};
 Q positions[]={0,17,src.n};
 for(U i=0;i<4;i++)for(U j=0;j<3;j++){
   reset(NONE,positions[j]);position_reply=POS_ASCII;bad_position=ascii[i];H recovered=0;
   assert(!probe(&recovered)&&recovered);
   assert(src.pos==positions[j]&&source_positions==1);
   assert(current_queries==(positions[j]?6:4)&&source_seeks==(positions[j]?2:1));
   assert(strstr(logs,"position recovered ")&&strstr(logs,"seek current validation hr 00000000"));
   release(recovered);assert(!live);
 }
 for(int reply=POS_ERROR;reply<=POS_NO_OUTPUT;reply++){
   reset(NONE,17);position_reply=reply;H recovered=0;
   assert(!probe(&recovered)&&recovered&&src.pos==17&&source_positions==1&&current_queries==6);
   release(recovered);assert(!live);
 }
 /* A missing, stale, huge, unstable or failed result never authorizes a
  * rewind/read; in particular S_OK without writing output is not cursor 0. */
 for(int reply=CURRENT_ERROR;reply<=CURRENT_SECOND_NO_OUTPUT;reply++){
   reset(NONE,17);position_reply=POS_ASCII;current_reply=reply;
   H recovered=(H)5;int r=reads,t=temps,p=probes;
   assert(probe(&recovered)<0&&!recovered&&src.pos==17);
   assert(reads==r&&temps==t&&probes==p&&!source_seeks&&!live);
   assert(strstr(logs,"position recovery begin ")&&!strstr(logs,"position recovered "));
 }
 reset(NONE,17);position_reply=POS_ASCII;current_reply=CURRENT_ASCII;
 bad_position=0x100000011ull;H wide_result=(H)5;
 int wide_reads=reads,wide_temps=temps;
 assert(probe(&wide_result)<0&&!wide_result&&src.pos==17&&!source_seeks);
 assert(reads==wide_reads&&temps==wide_temps&&!live); /* do not truncate to 17 */
 for(int reply=CURRENT_REWIND_ERROR;reply<=CURRENT_STALE;reply++){
   reset(NONE,17);position_reply=POS_ASCII;current_reply=reply;
   H recovered=(H)5;int r=reads,p=probes;
   assert(probe(&recovered)<0&&!recovered&&src.pos==17&&source_seeks==2);
   assert(probes==p&&!live&&source_positions==1);
   if(reply==CURRENT_REWIND_ERROR||reply==CURRENT_STALE)assert(reads==r);
 }
 int fallback_failures[]={REWIND_ERROR,REWIND_FALSE_SUCCESS,RESTORE_ERROR,
                          RESTORE_FALSE_SUCCESS,READ_ERROR,SHORT_READ};
 for(U i=0;i<sizeof(fallback_failures)/sizeof(*fallback_failures);i++){
   int f=fallback_failures[i];reset(f,17);position_reply=POS_ASCII;
   H recovered=(H)5;int p=probes;
   assert(probe(&recovered)<0&&!recovered&&probes==p&&!live);
   assert(source_positions==1&&source_seeks==2);
   if(f!=RESTORE_ERROR&&f!=RESTORE_FALSE_SUCCESS)assert(src.pos==17);
 }
 reset(NONE,17);int before=reads;
 H out=0;
 assert(!MFCreateSourceReaderFromByteStream(&src,(H)55,&out)&&out==&src);
 other=1;assert(!MFCreateSourceReaderFromByteStream(&src,0,&out)&&out==&src);other=0;
 off=1;assert(!MFCreateSourceReaderFromByteStream(&src,0,&out)&&out==&src);off=0;
 skip=1;assert(probe(&out)==UNSUPPORTED&&!out);skip=0;
 Q lengths[]={0,0x80000000ull,0x100000001ull};
 for(U i=0;i<3;i++){
   src.n=lengths[i];reset(NONE,17);assert(probe(&out)==UNSUPPORTED&&!out);
   assert(!source_seeks&&!source_positions);
   if(i==2)assert(strstr(logs,"length bytes 0000000100000001"));
 }
 assert(original==3&&reads==before&&!heap&&!live);
 assert(MFCreateSourceReaderFromByteStream(0,0,&out)<0&&!out);
 assert(MFCreateSourceReaderFromByteStream(&src,0,0)<0);
 free(src.data);
 puts("Win64 reader OK: independent lifetimes; partial I/O; original failures; exact ASCII cursor recovery; repeated typed Seek validation; failed/stale/missing/unstable fallback results; verified rewind/restoration; pass-through/skip; no leaks");
}
