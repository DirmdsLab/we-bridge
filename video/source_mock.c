/* Byte-stream failure tests. The existing mock supplies the Win64 ABI shim.
 * No decoder thread is run: reaching CreateThread proves the validated copy
 * was admitted to startjob; playback success is tested by video/test.py. */
#define main unused_media_main
#define CreateThread unused_CreateThread
#include "mock.c"
#undef CreateThread
#undef main
#include <glob.h>

#define EFAIL ((int)0x80004005)
static const unsigned char bytes[]={0,0,0,16,'f','t','y','p','i','s','o','m',1,2,3,4};
static Q cursor,reported_length;
static int length_error,position_error,seek_error,seek_lie,restore_error,restore_lie;
static int restore_query_error,read_error,truncated,overread;
enum { POS_REAL, POS_ASCII, POS_ERROR, POS_NO_OUTPUT };
enum { CURRENT_REAL, CURRENT_ERROR, CURRENT_NO_OUTPUT, CURRENT_ASCII,
       CURRENT_DIFFERENT, CURRENT_SECOND_ERROR, CURRENT_SECOND_NO_OUTPUT,
       CURRENT_REWIND_ERROR, CURRENT_RESTORE_ERROR, CURRENT_RESTORE_NO_OUTPUT,
       CURRENT_STALE };
static int position_reply,current_reply;
static Q bad_position;
static U reads,sets,queries,current_queries,thread_calls;
static Q original;

H abi CreateThread(H a,Q b,U(abi *start)(H),H arg,U c,U*d){
 (void)a;(void)b;(void)start;(void)arg;(void)c;(void)d;
 thread_calls++;return 0;
}
static int abi slen(H o,Q*out){(void)o;*out=reported_length;return length_error?EFAIL:0;}
static int abi spos(H o,Q*out){
 (void)o;queries++;
 if(position_error||(restore_query_error&&sets>=2))return EFAIL;
 if(position_reply==POS_ERROR)return EFAIL;
 if(position_reply==POS_NO_OUTPUT)return 0;
 *out=position_reply==POS_ASCII?bad_position:cursor;return 0;
}
static int abi scurrent(H o,U origin,long long offset,U flags,Q*out){
 (void)o;assert(origin==1&&offset==0&&flags==0&&out);current_queries++;
 if(position_error||current_reply==CURRENT_ERROR)return EFAIL;
 if(current_reply==CURRENT_NO_OUTPUT)return 0;
 if(current_reply==CURRENT_SECOND_ERROR&&current_queries==2)return EFAIL;
 if(current_reply==CURRENT_SECOND_NO_OUTPUT&&current_queries==2)return 0;
 if(current_reply==CURRENT_REWIND_ERROR&&sets==1)return EFAIL;
 if(current_reply==CURRENT_RESTORE_ERROR&&sets==2)return EFAIL;
 if(current_reply==CURRENT_RESTORE_NO_OUTPUT&&sets==2)return 0;
 *out=current_reply==CURRENT_ASCII?bad_position:
      current_reply==CURRENT_STALE?original:cursor;
 if(current_reply==CURRENT_DIFFERENT&&current_queries==2)(*out)++;
 return 0;
}
static int abi sset(H o,Q pos){
 (void)o;sets++;
 if(sets==1&&original){
   if(seek_error){cursor=1;return EFAIL;}
   if(seek_lie)return 0;
 }
 if(pos==original&&(sets>=2||original==0)){
   if(restore_error)return EFAIL;
   if(restore_lie){cursor=pos+1;return 0;}
 }
 cursor=pos;return 0;
}
static int abi sread(H o,H out,U want,U*got){
 (void)o;reads++;
 if(read_error){cursor++;*got=0;return EFAIL;}
 if(overread){*got=want+1;return 0;}
 Q end=truncated?sizeof(bytes)-3:sizeof(bytes);
 U n=cursor>=end?0:(U)(end-cursor);
 if(n>want)n=want;
 memcpy(out,bytes+cursor,n);cursor+=n;*got=n;return 0;
}
static U count(const char*pattern){
 glob_t g={0};int r=glob(pattern,0,NULL,&g);U n=r?0:g.gl_pathc;globfree(&g);return n;
}
static void check_copy(void){
 glob_t g={0};assert(!glob("vt-*.src",0,NULL,&g)&&g.gl_pathc==1);
 FILE*f=fopen(g.gl_pathv[0],"rb");unsigned char buf[sizeof(bytes)+1];
 assert(f&&fread(buf,1,sizeof(buf),f)==sizeof(bytes)&&!memcmp(buf,bytes,sizeof(bytes)));
 fclose(f);globfree(&g);
}
static Obj*newengine(Obj*factory){
 Fn am[18]={[8]=(Fn)attr64,[17]=(Fn)attr};Obj attrs={am},*e=0;
 go(factory,3,0,&attrs,&e);return e;
}
static void reset(Q pos){
 cursor=original=pos;reported_length=sizeof(bytes);
 length_error=position_error=seek_error=seek_lie=restore_error=restore_lie=0;
 restore_query_error=read_error=truncated=overread=0;
 reads=sets=queries=current_queries=thread_calls=0;
 position_reply=POS_REAL;current_reply=CURRENT_REAL;
 bad_position=0x76202c3165727574ull;
}
static int copy(Obj*e){
 Fn methods[18]={[4]=(Fn)slen,[6]=(Fn)spos,[7]=(Fn)sset,[9]=(Fn)sread,[15]=(Fn)scurrent};
 Obj stream={methods};return e->v[45](e,&stream,NULL);
}
static void failed(Obj*e){
 assert(copy(e)<0&&thread_calls==0);
 assert(count("vt-*.src")==0&&count("vt-*.job")==0);
}
static void admitted(Obj*e){
 /* Thread creation is intentionally failed by this mock. */
 assert(copy(e)==EFAIL&&thread_calls==1&&cursor==original);
 assert(count("vt-*.src")==1&&count("vt-*.job")==1);
 check_copy();go(e,2);assert(!count("vt-*"));
}
int main(void){
 Obj*factory=0,*class_factory=0,*e=0;
 assert(!DllGetClassObject(&cls,&cf,&class_factory));
 go(class_factory,3,NULL,&fac,&factory);

 reset(3);position_error=1;e=newengine(factory);failed(e);
 assert(reads==0&&sets==0&&cursor==3);
 reset(3);admitted(e); /* failed preflight leaves the same engine retryable */

 reset(sizeof(bytes)+1);e=newengine(factory);
 assert(copy(e)==EFAIL&&reads==0&&sets==0&&thread_calls==0);go(e,2);
 reset(0x100000001ull);e=newengine(factory);
 assert(copy(e)==EFAIL&&reads==0&&sets==0&&thread_calls==0);go(e,2);

 reset(0);e=newengine(factory);admitted(e);
 reset(3);e=newengine(factory);admitted(e);
 reset(sizeof(bytes));e=newengine(factory);admitted(e);
 reset(3);length_error=1;e=newengine(factory);admitted(e);

 reset(3);seek_error=1;e=newengine(factory);failed(e);
 assert(reads==0&&sets==2&&cursor==3);reset(3);admitted(e);
 reset(3);seek_lie=1;e=newengine(factory);failed(e);
 assert(reads==0&&sets==2&&cursor==3);go(e,2);

 reset(3);restore_error=1;e=newengine(factory);failed(e);
 assert(reads==1&&sets==2&&cursor==sizeof(bytes));go(e,2);
 reset(3);restore_lie=1;e=newengine(factory);failed(e);
 assert(reads==1&&sets==2&&cursor==4);go(e,2);
 reset(3);restore_query_error=1;e=newengine(factory);failed(e);
 assert(reads==1&&sets==2&&cursor==3);go(e,2);

 reset(3);read_error=1;e=newengine(factory);failed(e);
 assert(cursor==3&&sets==2);go(e,2);
 reset(3);truncated=1;e=newengine(factory);failed(e);
 assert(cursor==3&&sets==2);go(e,2);
 reset(3);overread=1;e=newengine(factory);failed(e);
 assert(cursor==3&&sets==2);go(e,2);

 Q ascii[]={0x76202c3165727574ull,0x29792e657a69536cull,
            0x6d6f6f6c62203d2bull,0x2f62696c2f757572ull};
 Q positions[]={0,3,sizeof(bytes)};
 for(U i=0;i<4;i++)for(U j=0;j<3;j++){
   reset(positions[j]);position_reply=POS_ASCII;bad_position=ascii[i];e=newengine(factory);admitted(e);
   assert(queries==1&&current_queries==(positions[j]?6:4)&&sets==(positions[j]?2:1));
 }
 for(int reply=POS_ERROR;reply<=POS_NO_OUTPUT;reply++){
   reset(3);position_reply=reply;e=newengine(factory);admitted(e);
   assert(queries==1&&current_queries==6);
 }
 reset(3);length_error=1;position_reply=POS_ASCII;e=newengine(factory);admitted(e);
 assert(queries==1&&current_queries==6);
 for(int reply=CURRENT_ERROR;reply<=CURRENT_SECOND_NO_OUTPUT;reply++){
   reset(3);position_reply=POS_ASCII;current_reply=reply;e=newengine(factory);failed(e);
   assert(cursor==3&&reads==0&&sets==0&&queries==1);go(e,2);
 }
 /* Unknown length still cannot authorize an unbounded cursor. */
 reset(3);length_error=1;position_reply=POS_ASCII;current_reply=CURRENT_ASCII;
 bad_position=0x80000000ull;e=newengine(factory);failed(e);
 assert(cursor==3&&reads==0&&sets==0);go(e,2);
 reset(3);position_reply=POS_ASCII;current_reply=CURRENT_ASCII;
 bad_position=0x100000003ull;e=newengine(factory);failed(e);
 assert(cursor==3&&reads==0&&sets==0);go(e,2); /* never truncate QWORD to 3 */
 for(int reply=CURRENT_REWIND_ERROR;reply<=CURRENT_STALE;reply++){
   reset(3);position_reply=POS_ASCII;current_reply=reply;e=newengine(factory);failed(e);
   assert(cursor==3&&sets==2&&queries==1);
   if(reply==CURRENT_REWIND_ERROR||reply==CURRENT_STALE)assert(reads==0);
   go(e,2);
 }
 reset(3);position_reply=POS_ASCII;seek_error=1;e=newengine(factory);failed(e);
 assert(cursor==3&&sets==2&&queries==1&&reads==0);go(e,2);
 reset(3);position_reply=POS_ASCII;seek_lie=1;e=newengine(factory);failed(e);
 assert(cursor==3&&sets==2&&queries==1&&reads==0);go(e,2);
 reset(3);position_reply=POS_ASCII;restore_error=1;e=newengine(factory);failed(e);
 assert(cursor==sizeof(bytes)&&sets==2&&queries==1&&reads==1);go(e,2);
 reset(3);position_reply=POS_ASCII;restore_lie=1;e=newengine(factory);failed(e);
 assert(cursor==4&&sets==2&&queries==1&&reads==1);go(e,2);
 reset(3);position_reply=POS_ASCII;read_error=1;e=newengine(factory);failed(e);
 assert(cursor==3&&sets==2&&queries==1);go(e,2);

 go(factory,2);go(class_factory,2);
 assert(!count("vt-*"));
 puts("OK: source cursor validation, exact ASCII QWORD recovery, repeated typed Seek checks, missing/unstable/failed fallback, EOF/nonzero/unknown-length copies, failed/lying seek and restore, retry and cleanup");
 return 0;
}
