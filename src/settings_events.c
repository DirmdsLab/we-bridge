/*
 * Scoped, out-of-process MSAA event observer for the native Wallpaper Engine GUI.
 * Runs in panelhost, never injects a DLL, never interacts with the clipboard,
 * never synthesizes GUI input. If Wine/CEF does not publish MSAA WinEvents,
 * it writes no property events and the safe Python consumer changes nothing.
 * No C runtime, compatible with the existing freestanding Win64 build.
 */
typedef unsigned U;typedef unsigned short W;typedef unsigned long long Q;typedef long long S;typedef void *H;
typedef struct { W vt, r1, r2, r3; Q data, unused; } Var;
_Static_assert(sizeof(Var)==24,"VARIANT size Win64");
extern H CreateFileW(const W *,U,U,H,U,U,H);
extern int WriteFile(H,const void*,U,U*,H),CloseHandle(H);
extern U GetLastError(void);
extern H SetWinEventHook(U,U,H,void (*)(H,U,H,int,int,U,U),U,U,U);
extern int UnhookWinEvent(H);
extern int AccessibleObjectFromEvent(H,U,U,H*,Var*);
extern int AccessibleObjectFromWindow(H,U,const void*,H*);
extern int VariantClear(Var*);
extern void SysFreeString(W*);
extern U SysStringLen(const W*);
extern U CoInitializeEx(H,U);
extern void CoUninitialize(void);
static H out;
static int comOwned;
static H hooked[12];static U hookedPid[12];
static const W*filename=L"we-bridge\\gui-events.log";
static W pathname[4096];
static char buf[4096];
static char* hex(char*s,Q v,int n){static const char t[]="0123456789abcdef";for(int shift=n*4-4;shift>=0;shift-=4)*s++=t[(v>>shift)&15];return s;}
static char* widehex(char*s,const W*p,U cap){
 U n=0;if(p){n=SysStringLen(p);if(n>cap)n=cap;}
 for(U i=0;i<n;i++){if(s+4>=buf+sizeof(buf))break;s=hex(s,p[i],4);}
 return s;
}
typedef U(*StrFn)(H,Var,W**);
typedef U(*VarFn)(H,Var,Var*);
typedef U(*ReleaseFn)(H);
typedef U(*QueryFn)(H,const void*,H*);
static const U iid[4]={0x618736e0u,0x11cf3c3du,0xaa000c81u,0x719b3800u};
static void release(H obj){if(obj)((ReleaseFn)(*(H**)obj)[2])(obj);}
static H access_from_dispatch(H dispatch){
 H acc=0;
 if(dispatch){
  ((QueryFn)(*(H**)dispatch)[0])(dispatch,iid,&acc);
  release(dispatch);
 }
 return acc;
}
static W *label(H obj,Var cid){
 W *name=0; H *vt=*(H**)obj;
 if(((StrFn)vt[10])(obj,cid,&name)==0 && name && *name)return name;
 if(name)SysFreeString(name);
 name=0;
 if(((StrFn)vt[12])(obj,cid,&name)==0 && name && *name)return name;
 if(name)SysFreeString(name);
 return 0;
}
static void callback(H hook,U event,H window,int object,int child,U tid,U tick){
 (void)hook;(void)tid;(void)tick;
 if(!out||!window||(event!=0x800a&&event!=0x800e&&event!=0x8006))return;
 if(object!=0&&object!=-4)return;
 H obj=0;Var cid={0};
 if(AccessibleObjectFromEvent(window,(U)object,(U)child,&obj,&cid)!=0||!obj){
  obj=0;
  if(AccessibleObjectFromWindow(window,(U)object,iid,&obj)!=0||!obj)return;
  cid.vt=3;cid.data=(U)child;
 }
 H *vt=*(H**)obj;
 W *name=0,*value=0;Var role={0},state={0};
 if(cid.vt!=3)goto finish;
 /* Chromium may use negative child IDs. Prefer the child's own accessible
    interface, but retain the parent+id for simple MSAA child elements. */
 if((U)cid.data){
  H disp=0;
  if(!((U(*)(H,Var,H*))vt[9])(obj,cid,&disp)){
   H sub=access_from_dispatch(disp);
   if(sub){release(obj);obj=sub;vt=*(H**)obj;cid.data=0;}
  }
 }
 if(((VarFn)vt[13])(obj,cid,&role)!=0||role.vt!=3)goto finish;
 U r=(U)role.data;
 if(r!=34&&r!=44&&r!=45&&r!=46&&r!=51&&r!=52&&r!=42)goto finish;
 if(event==0x8006&&r!=34&&r!=46&&r!=45)goto finish;
 if(r==34&&event!=0x8006)goto finish;
 if(((VarFn)vt[14])(obj,cid,&state)!=0||state.vt!=3||(state.data&0x20000001u))goto finish;
 if((r==44||r==45)&&(state.data&0x20))goto finish;
 if(event==0x800a&&r!=44&&r!=45)goto finish;
 name=label(obj,cid);
 if(!name&&r!=34){
  H disp=0;Var self={.vt=3};
  if(cid.data)name=label(obj,self);
  else if(!((U(*)(H,H*))vt[7])(obj,&disp)){
   H parent=access_from_dispatch(disp);
   if(parent){name=label(parent,self);release(parent);}
  }
 }
 if(!name||SysStringLen(name)>140)goto finish;
 if(r!=44&&r!=45&&r!=34){
  if(((StrFn)vt[11])(obj,cid,&value)!=0||!value||SysStringLen(value)>800)goto finish;
 }
 char*p=buf;
 p=hex(p,event,4);*p++='\t';p=hex(p,r,4);*p++='\t';p=hex(p,(U)state.data,8);*p++='\t';
 p=widehex(p,name,140);*p++='\t';p=widehex(p,value,800);*p++='\n';
 U written=0;WriteFile(out,buf,(U)(p-buf),&written,0);
finish:
 if(value)SysFreeString(value);
 if(name)SysFreeString(name);
 VariantClear(&role);VariantClear(&state);VariantClear(&cid);
 release(obj);
}
int settings_events_init(const W*we_root){
 U i=0;while(we_root[i]&&i<3960){pathname[i]=we_root[i];i++;}
 if(we_root[i])return 0;
 for(U j=0;filename[j]&&i<4095;j++)pathname[i++]=filename[j];
 pathname[i]=0;
 out=CreateFileW(pathname,4,7,0,3,128,0);
 if(!out||out==(H)-1){out=0;return 0;}
 U hr=CoInitializeEx(0,2);
 if((int)hr<0){CloseHandle(out);out=0;return 0;}
 U written=0;WriteFile(out,"SESSION\n",8,&written,0);
 comOwned=1;
 return 1;
}
int settings_events_watch(U pid){
 if(!out||!pid)return 0;
 for(int i=0;i<12;i++)if(hookedPid[i]==pid)return hooked[i]!=0;
 for(int i=0;i<12;i++)if(!hookedPid[i]){
  hooked[i]=SetWinEventHook(0x8006,0x800e,0,callback,pid,0,2); /* OUTOFCONTEXT (0) | SKIPOWNPROCESS (2) */
  if(!hooked[i])return 0;
  hookedPid[i]=pid;return 1;
 }
 return 0;
}
void settings_events_unwatch(U pid){
 for(int i=0;i<12;i++)if(hookedPid[i]==pid){
  if(hooked[i])UnhookWinEvent(hooked[i]);
  hooked[i]=0;hookedPid[i]=0;
 }
}
void settings_events_close(void){
 for(int i=0;i<12;i++)if(hookedPid[i])settings_events_unwatch(hookedPid[i]);
 if(out){CloseHandle(out);out=0;}
 if(comOwned){CoUninitialize();comOwned=0;}
}
