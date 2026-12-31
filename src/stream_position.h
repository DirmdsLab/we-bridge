/* IMFByteStream::Seek is vtable slot 15. Use its exact signature: the signed
 * 64-bit offset and fifth (stack) argument must follow the Windows x64 ABI.
 * Callers provide H, U, Q, R, Obj and FAIL, and compile with -mabi=ms.
 *
 * A failed/inconsistent GetCurrentPosition is not an offset. A zero-offset,
 * current-origin seek asks the stream itself for a second way to observe its
 * cursor. Flags stay zero (do not cancel pending I/O). Access to the caller's
 * stream must already be serialized. No logical movement is requested here.
 * Both observations must write a bounded, identical result before it is used
 * as a position. The same check also verifies explicit rewind/restoration.
 */
#ifndef WE_STREAM_POSITION_H
#define WE_STREAM_POSITION_H
typedef R (*StreamSeekMethod)(H,U,long long,U,Q*);
typedef struct {
 Q value[2];
 R hr[2];
 U count;
} StreamPositionCheck;
static R stream_current_position(H stream,Q maximum,Q*out,StreamPositionCheck*check){
 *out=~0ull;
 check->count=0;
 check->value[0]=check->value[1]=~0ull;
 check->hr[0]=check->hr[1]=FAIL;
 StreamSeekMethod seek=(StreamSeekMethod)((Obj*)stream)->v[15];
 if(!seek)return FAIL;
 for(U i=0;i<2;i++){
   check->count=i+1;
   check->hr[i]=seek(stream,1,0LL,0,&check->value[i]); /* msoCurrent */
   if(check->hr[i]<0)return check->hr[i];
   if(check->value[i]>maximum)return FAIL;
 }
 if(check->value[0]!=check->value[1])return FAIL;
 *out=check->value[0];
 return 0;
}
#endif
