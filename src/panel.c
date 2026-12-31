/* WE Panel. Standalone Wine/Proton desktop-window host, Win64 ABI.
   No game executable changes. Optional temporary COM registration for video.
   Build with ./build.sh on Linux x86_64. Types follow Windows LLP64. */
typedef unsigned U;
typedef unsigned short W;
typedef unsigned long long Q;
typedef long long S;
typedef void *H;
typedef S (*Proc)(H,U,Q,S);
typedef struct { U style; Proc proc; int cls_extra,win_extra; H instance,icon,cursor,back; const W *menu,*name; } WC;
typedef struct { U cb; W *reserved,*desk,*title; U x,y,w,h,xc,yc,fill,flags; W show,n; void *ptr; H in,out,err; } SI;
typedef struct { H process,thread; U pid,tid; } PI;
typedef struct { H hwnd; U msg; Q w; S l; U time; int x,y; U priv; } Msg;
typedef struct { int left,top,right,bottom; } Rect;
typedef struct { U size,use,pid; Q heap; U mod,threads,parent; int priority; U flags; W name[260]; } PE;
_Static_assert(sizeof(WC)==72 && sizeof(SI)==104 && sizeof(PI)==24 && sizeof(Msg)==48 && sizeof(PE)==568,"Win64 structures");
extern H GetModuleHandleW(const W*),CreateFileW(const W*,U,U,H,U,U,H),CreateToolhelp32Snapshot(U,U);
extern U GetModuleFileNameW(H,W*,U),GetLastError(void),GetTickCount(void),GetCurrentProcessId(void),WaitForSingleObject(H,U);
extern int GetExitCodeProcess(H,U*);
extern int WriteFile(H,const void*,U,U*,H),CloseHandle(H),Process32FirstW(H,PE*),Process32NextW(H,PE*);
extern int CreateProcessW(const W*,W*,H,H,int,U,H,const W*,SI*,PI*);
extern const W* GetCommandLineW(void);
extern __attribute__((noreturn)) void ExitProcess(U);
extern W RegisterClassW(const WC*);
extern H CreateWindowExW(U,const W*,const W*,U,int,int,int,int,H,H,H,H);
extern H FindWindowExW(H,H,const W*,const W*),GetShellWindow(void),LoadCursorW(H,const W*);
extern S DefWindowProcW(H,U,Q,S),DispatchMessageW(const Msg*);
extern U GetWindowThreadProcessId(H,U*);
extern int EnumChildWindows(H,int (*)(H,S),S),EnumWindows(int (*)(H,S),S);
extern int GetClassNameW(H,W*,int),GetSystemMetrics(int),SetProcessDPIAware(void);
extern int IsWindow(H),IsWindowVisible(H),SetWindowPos(H,H,int,int,int,int,U);
extern int GetClientRect(H,Rect*);
extern H GetAncestor(H,U);
extern Q SetTimer(H,Q,U,H);
extern int GetMessageW(Msg*,H,U,U),TranslateMessage(const Msg*),DestroyWindow(H);
extern int InitCommonControlsEx(const U*);
#define INVALID ((H)-1)
#define COUNT 4096
#define CLIP 0x06000000u
#define CHILD 0x40000000u
#define POP 0x80000000u
#define VIS 0x10000000u
#define TOOL 0x08000080u
#define POSFLAGS 0x0013u
#define SIZINGFLAGS 0x0014u /* SWP_NOZORDER | SWP_NOACTIVATE */
#define PREVIEW_FRAME 0x00cf0000u /* caption, system menu, sizing frame, min/max */
#define WM_SIZE 0x0005u
#define BOTTOM ((H)1)
extern int settings_events_init(const W*);
extern int settings_events_watch(U);
extern void settings_events_unwatch(U);
extern void settings_events_close(void);
static H app,logfile,prog,front,back,view,icons,started;
static U own,t0,requests,prevFlags=~0u,previousChildren=~0u,paths,prevPaths=~0u;
extern int ShowWindow(H,int);
static U preview;
static U classic,direct,attached,all,session,startedOnce;
static int x,y,w,h;
static U action,uiVisible,sent,ready,childSinceControl;
static H control;
static U sizingPreview;
static int lastPreviewW=-1,lastPreviewH=-1;
#ifdef WE_ACTIVATE
extern U we_com_previous(void);
extern U we_com_install(const W*),we_com_remove(const W*),we_com_probe(void);
static U comOwned;
#endif
static W ctlExe[COUNT],ctlCmd[COUNT+64];
static W path[COUNT],base[COUNT],exe[COUNT],cmd[32768];
static U len(const W*s){U n=0;while(s[n])n++;return n;}
static W* append(W*d,const W*s){while(*s)*d++=*s++;*d=0;return d;}
static U cut(W*s){U n=len(s);while(n&&s[n-1]!='\\'&&s[n-1]!='/')--n;if(n)s[n]=0;return n;}
static W lower(W c){return c>='A'&&c<='Z'?c+32:c;}
static int prefix(const W*s,const W*p){while(*p)if(lower(*s++)!=lower(*p++))return 0;return 1;}
static int equal(const W*s,const W*p){return prefix(s,p)&&s[len(p)]==0;}
static char* dec(char*d,U val){if(val>=10)d=dec(d,val/10);*d++='0'+val%10;return d;}
static char* put(char*d,const char*t){while(*t)*d++=*t++;return d;}
static void line(const char*t,U val,const W*name){
 if(!logfile||logfile==INVALID)return;
 char buf[400];char*d=dec(buf,GetTickCount()-t0);d=put(d," ms | ");d=put(d,t);
 if(name){*d++=' ';for(U i=0;name[i]&&i<75;i++)*d++=(name[i]>31&&name[i]<127)?(char)name[i]:'?';}
 d=put(d," = ");d=dec(d,val);*d++='\r';*d++='\n';U n=0;
 WriteFile(logfile,buf,(U)(d-buf),&n,0);
}
static void note(const char*t,U v){line(t,v,0);}
static int isspace16(W c){return c==' '||c==9;}
static const W *skip(const W*s){
 int q=0;while(*s&&(!isspace16(*s)||q)){if(*s=='"')q=!q;s++;}
 while(isspace16(*s))s++;
 return s;
}
static int paths_init(void){
 U n=GetModuleFileNameW(0,path,COUNT-90);
 if(!n||n>=COUNT-90||!cut(path))return 0;
 append(base,path);
 n=len(base);base[n-1]=0;
 if(!cut(base))return 0;
 append(path+len(path),L"session.log");
 logfile=CreateFileW(path,0x40000000u,7,0,2,128,0);
 return logfile!=INVALID;
}
static int command(void){
 const W*s=skip(GetCommandLineW());
 if(*s=='"')s++;
 if(!prefix(s,L"--we-"))return 0;
 const W*p=s+5;
 if(prefix(p,L"classic-")){classic=1;p+=8;}else if(prefix(p,L"split-"))p+=6;else return 0;
 if(prefix(p,L"stop-")){action=1;p+=5;}
 else if(prefix(p,L"pause-")){action=2;p+=6;}
 else if(prefix(p,L"play-")){action=3;p+=5;}
 else if(prefix(p,L"preview-")){preview=1;p+=8;}
 else if(prefix(p,L"hidden-"))p+=7;else return 0;
 if(prefix(p,L"direct")){direct=1;p+=6;}else if(prefix(p,L"original"))p+=8;else return 0;
 if(*p=='"')p++;
 if(*p&&!isspace16(*p))return 0;
 while(isspace16(*p))p++;
 const W*file=direct?L"wallpaper64.exe":L"launcher.exe";
 append(append(exe,base),file);
 if(len(exe)+len(p)+8>=32768)return 0;
 W*e=append(append(append(cmd,L"\""),exe),L"\"");
 if(!direct&&*p)append(append(e,L" "),p);
 note("Original launcher (0=direct)",!direct);
 return 1;
}
static void order(void){
 if(!back||!front)return;
 /* The icon host must be immediately above the empty WorkerW. */
 if(front!=prog)SetWindowPos(prog,BOTTOM,0,0,0,0,POSFLAGS);
 SetWindowPos(front,BOTTOM,0,0,0,0,POSFLAGS);
 SetWindowPos(back,front,0,0,0,0,POSFLAGS);
}
/* Resize only direct wallpaper renderer children of the preview. Never touch
   desktop workers, nested Chromium/CEF controls, or the Wallpaper Engine GUI.
   The timer also handles wallpapers attached after the last WM_SIZE event. */
typedef struct { int width,height; U resized; } PreviewSize;
static int resize_preview_child(H child,S context){
 PreviewSize *size=(PreviewSize*)(Q)context;
 if(GetAncestor(child,1)!=back)return 1; /* GA_PARENT excludes owners. */
 U pid=0;GetWindowThreadProcessId(child,&pid);
 if(!pid||pid==own)return 1;
 W cls[80]={0};
 if(!GetClassNameW(child,cls,80)||!prefix(cls,L"WPE")||equal(cls,L"WPEUI"))return 1;
 Rect rect={0};
 if(GetClientRect(child,&rect)&&rect.right-rect.left==size->width&&
    rect.bottom-rect.top==size->height)return 1;
 if(SetWindowPos(child,0,0,0,size->width,size->height,SIZINGFLAGS))size->resized++;
 return 1;
}
static void resize_preview(void){
 if(!preview||!back||!IsWindow(back)||sizingPreview)return;
 Rect rect={0};if(!GetClientRect(back,&rect))return;
 int width=rect.right-rect.left,height=rect.bottom-rect.top;
 if(width<1||height<1)return; /* Do not collapse children when minimized. */
 if(lastPreviewW!=width||lastPreviewH!=height){
    lastPreviewW=width;lastPreviewH=height;
    note("Preview client width",(U)width);
    note("Preview client height",(U)height);
 }
 PreviewSize size={width,height,0};
 sizingPreview=1;
 EnumChildWindows(back,resize_preview_child,(S)(Q)&size);
 sizingPreview=0;
 if(size.resized)note("Preview renderer windows resized",size.resized);
}
static S procedure(H window,U msg,Q wp,S lp){
 if(msg==0x052c){
    if(++requests<=6){note("Received Progman 0x052c, wParam",(U)wp);note("0x052c lParam",(U)lp);}
    order();return 0;
 }
 if(msg==WM_SIZE&&preview&&window==back){resize_preview();return 0;}
 if(msg==0x10){if(preview&&window==back)ShowWindow(back,0);return 0;}
 if(msg==0x11)return 1;
 return DefWindowProcW(window,msg,wp,lp);
}
static int reg(const W*name){
 WC c={0};c.proc=procedure;c.instance=app;c.name=name;if(preview)c.back=(H)6;c.cursor=LoadCursorW(0,(const W*)32512);
 if(RegisterClassW(&c))return 1;
 line("RegisterClassW failed",GetLastError(),name);return 0;
}
static H make(const W*name,const W*title,H parent){
 U style=parent?CHILD|VIS|CLIP:POP|CLIP;
 H window=CreateWindowExW(parent?0:TOOL,name,title,style,parent?0:x,parent?0:y,
     w,h,parent,0,app,0);
 if(!window)line("CreateWindowExW failed",GetLastError(),name);
 return window;
}
static void inspect(void){
 U mask=0;
 if(FindWindowExW(0,0,L"Progman",0)==prog)mask|=1;
 if(FindWindowExW(front,0,L"SHELLDLL_DefView",0)==view)mask|=2;
 if(FindWindowExW(0,front,L"WorkerW",0)==back)mask|=4;
 if(icons&&FindWindowExW(view,0,L"SysListView32",0)==icons)mask|=8;
 if(mask!=prevPaths){note("Window layout (15=complete)",mask);prevPaths=mask;}
}
static int create_host(void){
 if(FindWindowExW(0,0,L"Progman",0)){note("Existing Progman, skipped duplicate",1);return 0;}
 if(!reg(L"Progman")||!reg(L"WorkerW")||!reg(L"SHELLDLL_DefView"))return 0;
 x=GetSystemMetrics(76);y=GetSystemMetrics(77);w=GetSystemMetrics(78);h=GetSystemMetrics(79);
 if(w<1||h<1){x=y=0;w=GetSystemMetrics(0);h=GetSystemMetrics(1);}
 if(w<1||h<1){note("Missing desktop size",0);return 0;}
 note("Desktop width",w);note("Desktop height",h);note("Monitor count",GetSystemMetrics(80));
 note("Shell window exists",GetShellWindow()!=0);
 prog=make(L"Progman",L"Program Manager",0);
 if(!prog)return 0;
 front=classic?prog:make(L"WorkerW",L"",0);
 if(!front)return 0;
 view=make(L"SHELLDLL_DefView",L"",front);
 if(!view)return 0;
 U spec[2]={8,1};InitCommonControlsEx(spec);
 icons=CreateWindowExW(0,L"SysListView32",L"FolderView",CHILD|VIS|0x00002000u,0,0,w,h,view,(H)1,app,0);
 if(!icons)note("Optional list view missing",GetLastError());
 if(preview){
   int pw=w>960?960:w,ph=h>540?540:h;
   /* Resizable native window; children follow its client area, including
      on maximize, after wallpaper changes, and with HiDPI decorations. */
   back=CreateWindowExW(0,L"WorkerW",L"WE Video Preview",PREVIEW_FRAME|CLIP,
             x+16,y+32,pw,ph,0,0,app,0);
   if(back)ShowWindow(back,4);
 }else back=make(L"WorkerW",L"",0);
 note("Preview visible",back&&IsWindowVisible(back));
 if(!back)return 0;
 order();inspect();return 1;
}
/* Query only. Retain a handle to obtain the renderer exit code even if
   its crash handler produces no dump and the Steam launcher already exited. */
extern H OpenProcess(U,int,U);
static H renderer;
#define GUI_SLOTS 8
typedef struct { H process; U pid,seen; } GuiProcess;
static GuiProcess gui[GUI_SLOTS];
static U guiLimitLogged;
static void watch_gui(U pid){
 if(!pid)return;
 GuiProcess *slot=0;
 for(U i=0;i<GUI_SLOTS;i++){
    if(gui[i].pid==pid){gui[i].seen=1;return;}
    if(!gui[i].pid&&!slot)slot=&gui[i];
 }
 if(!slot){
    if(!guiLimitLogged){note("GUI tracking capacity reached",GUI_SLOTS);guiLimitLogged=1;}
    return;
 }
 /* Remember denied PIDs until they disappear from a complete snapshot. This
    avoids repeated access attempts/logs without replacing another live GUI. */
 slot->pid=pid;slot->seen=1;note("Tracking GUI PID",pid);
 note("GUI MSAA hook",settings_events_watch(pid));
 slot->process=OpenProcess(0x101000,0,pid);
 if(!slot->process)note("GUI process query unavailable",GetLastError());
}
static void poll_exit(void){
 if(renderer&&WaitForSingleObject(renderer,0)==0){
    U code=0;
    if(GetExitCodeProcess(renderer,&code))note("Renderer exit code",code);
    else note("Renderer exit query failed",GetLastError());
    CloseHandle(renderer);renderer=0;
 }
 for(U i=0;i<GUI_SLOTS;i++)if(gui[i].process&&WaitForSingleObject(gui[i].process,0)==0){
    U code=0;note("GUI exit PID",gui[i].pid);
    if(GetExitCodeProcess(gui[i].process,&code))note("GUI exit code",code);
    else note("GUI exit query failed",GetLastError());
    settings_events_unwatch(gui[i].pid);
    CloseHandle(gui[i].process);gui[i].process=0;gui[i].pid=gui[i].seen=0;
 }
}
static U process_flags(void){
 poll_exit();
 H snapshot=CreateToolhelp32Snapshot(2,0);
 if(snapshot==INVALID)return 0;
 for(U i=0;i<GUI_SLOTS;i++)gui[i].seen=0;
 PE item={0};item.size=sizeof(item);U flags=0;
 if(Process32FirstW(snapshot,&item))do{
    if(equal(item.name,L"wallpaper64.exe")){
       flags|=1;
       if(!renderer&&item.pid){
          renderer=OpenProcess(0x101000,0,item.pid);
          if(renderer)note("Tracking renderer PID",item.pid);
       }
    }
    if(equal(item.name,L"wallpaper32.exe"))flags|=2;
    if(equal(item.name,L"wallpaperui.exe")||equal(item.name,L"ui32.exe")){
       flags|=4;
       watch_gui(item.pid);
    }
    if(equal(item.name,L"launcher.exe"))flags|=8;
 }while(Process32NextW(snapshot,&item));
 /* An absent PID with no query handle can be forgotten after enumeration
    completes. Live handles stay owned until their process signals. */
 if(GetLastError()==18){
    U used=0;
    for(U i=0;i<GUI_SLOTS;i++){
       if(!gui[i].seen&&!gui[i].process)gui[i].pid=0;
       if(gui[i].pid)used++;
    }
    if(used<GUI_SLOTS)guiLimitLogged=0;
 }
 CloseHandle(snapshot);return flags;
}
static int child(H hwnd,S mode){
 U pid=0;GetWindowThreadProcessId(hwnd,&pid);
 if(!pid||pid==own)return 1;
 W title[80]={0};GetClassNameW(hwnd,title,80);
 if(!mode&&!prefix(title,L"WPE"))return 1;
 if(!mode&&equal(title,L"WPEUI")&&IsWindowVisible(hwnd))uiVisible=1;
 if(mode)attached++;else all++;
 if(paths&&mode)line("Renderer PID",pid,title);
 if(paths&&attached+all<=12)line(mode?"Attached class, visible":"Top-level WPE class, visible",IsWindowVisible(hwnd),title);
 return 1;
}
static void count(void){
 uiVisible=attached=all=0;
 if(back)EnumChildWindows(back,child,1);
 if(front)EnumChildWindows(front,child,2);
 if(prog&&prog!=front)EnumChildWindows(prog,child,2);
 EnumWindows(child,0);
}
static void trace(void){
 if(back)inspect();
 if(preview)resize_preview();
 paths=0;count();
 U now=attached+(all<<16);
 if(now!=previousChildren){
    previousChildren=now;note("WorkerW visible",back&&IsWindowVisible(back));
    note("External child windows",attached);note("Top-level WPE windows",all);
    paths=1;count();paths=0;
 }
}
static int start(void){
 SI info={0};PI proc={0};info.cb=sizeof(info);
 if(!CreateProcessW(exe,cmd,0,0,0,0,0,base,&info,&proc)){
   note("CreateProcessW failed",GetLastError());return 0;
 }
 CloseHandle(proc.thread);started=proc.process;note("Started PID",proc.pid);return 1;
}
/* Issue a single documented CLI command only after the renderer and
   visible UI have been observed together on two consecutive ticks. */
static void update_control(U flags){
 if(!action)return;
 if(!sent){
   if(!(flags&1)||!uiVisible){ready=0;return;}
   if(++ready<2)return;
   sent=1;
   append(append(ctlExe,base),L"wallpaper64.exe");
   W *a=append(append(append(ctlCmd,L"\""),ctlExe),L"\" -control ");
   append(a,action==1?L"stop":action==2?L"pause":L"play");
   SI info={0};PI proc={0};info.cb=sizeof(info);
   note("Sending -control (1=stop,2=pause,3=play)",action);
   note("Attached before control",attached);
   if(!CreateProcessW(ctlExe,ctlCmd,0,0,0,0,0,base,&info,&proc)){
      note("Control CreateProcessW failed",GetLastError());return;
   }
   CloseHandle(proc.thread);control=proc.process;note("Control PID",proc.pid);
 }else{
   if(control&&WaitForSingleObject(control,0)==0){
      U code=0;
      if(GetExitCodeProcess(control,&code))note("Control exit code",code);
      else note("GetExitCodeProcess error",GetLastError());
      CloseHandle(control);control=0;
   }
   if(!childSinceControl&&attached){
      childSinceControl=1;note("Attached observed after command",attached);
   }
 }
}
static int tick(void){
 U flags=process_flags();
 if(flags!=prevFlags){
    prevFlags=flags;note("Processes (1=64,2=32,4=UI,8=launcher)",flags);
 }
 trace();update_control(flags);
 if(flags&7)startedOnce=1;
 if(flags||WaitForSingleObject(started,0)==258){session=GetTickCount();return 1;}
 return GetTickCount()-session<(startedOnce?5000u:30000u);
}
static void clean(void){
 if(action&&!sent)note("Control not sent, UI or renderer not ready",action);
 if(control)CloseHandle(control);
 if(started)CloseHandle(started);
 poll_exit();if(renderer)CloseHandle(renderer);
 for(U i=0;i<GUI_SLOTS;i++)if(gui[i].process)CloseHandle(gui[i].process);
#ifdef WE_ACTIVATE
 if(comOwned)note("Video COM cleanup status",we_com_remove(base));
#endif
 settings_events_close();
 if(back&&IsWindow(back))DestroyWindow(back);
 if(front&&front!=prog&&IsWindow(front))DestroyWindow(front);
 if(prog&&IsWindow(prog))DestroyWindow(prog);
 note("Host stopped, requests received",requests);
 CloseHandle(logfile);
}
#ifdef WE_ACTIVATE
/* Do not switch a COM registration under a running WE or a previous helper.
   Only take a process snapshot. No process is terminated or modified. */
static U session_check(void){
 H snapshot=CreateToolhelp32Snapshot(2,0);
 if(snapshot==INVALID)return 1;
 PE item={0};item.size=sizeof(item);
 U result=1;
 if(Process32FirstW(snapshot,&item)){
   do{
     if(item.pid==own)continue;
     if(equal(item.name,L"panelhost.exe")||equal(item.name,L"wallpaper64.exe")||
        equal(item.name,L"wallpaper32.exe")||equal(item.name,L"wallpaperui.exe")||
        equal(item.name,L"ui32.exe")){
       note("Video COM active PID",item.pid);
       result=170;break;
     }
   }while(Process32NextW(snapshot,&item));
   if(result!=170&&GetLastError()==18)result=0;
 }
 CloseHandle(snapshot);return result;
}
#endif
void Entry(void){
 t0=GetTickCount();own=GetCurrentProcessId();app=GetModuleHandleW(0);
 if(!paths_init())ExitProcess(2);
 note("WE Panel PID",own);
#ifdef WE_ACTIVATE
 note("Video COM migration patch",1);
 U guard=session_check();
 if(guard){note("Video COM session check failed",guard);clean();ExitProcess(10);}
 const W*option=skip(GetCommandLineW());if(*option=='"')option++;
 if(prefix(option,L"--we-clean-com")){U r=we_com_remove(base);note("Video COM cleanup status",r);clean();ExitProcess(r?7:0);}
#endif
 if(!command()){note("Invalid helper arguments",1);clean();ExitProcess(3);}
 note("Classic layout",classic);note("Requested action (0=normal,1=stop,2=pause,3=play)",action);
 SetProcessDPIAware();
 if(!create_host()){note("Window setup incomplete",1);clean();ExitProcess(4);}
 if(!SetTimer(0,0,750,0)){note("SetTimer failed",GetLastError());clean();ExitProcess(5);}
 #ifdef WE_ACTIVATE
 U cr=we_com_install(base);
 if(we_com_previous())note("Video COM previous version",we_com_previous());
 note("Video COM registration status",cr);
 if(cr){note("Video COM failed - WE not started",cr);clean();ExitProcess(8);}
 comOwned=1;
 U probe=we_com_probe();note("Video COM activation probe status",probe);
 if(probe){note("Video COM failed - WE not started",probe);clean();ExitProcess(9);}
#endif
 note("GUI automatic settings observer",settings_events_init(base));
 if(!start()){clean();ExitProcess(6);}
 session=GetTickCount();
 Msg msg;
 while(GetMessageW(&msg,0,0,0)>0){
   if(!msg.hwnd&&msg.msg==0x0113){if(!tick())break;continue;}
   TranslateMessage(&msg);DispatchMessageW(&msg);
 }
 clean();ExitProcess(0);
}
