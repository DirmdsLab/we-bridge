/* Linux test doubles for the Windows API used in panel.c. Tests run in a new
   temporary directory without opening Steam or changing the user's prefix. */
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <string.h>
#include <assert.h>
#define abi __attribute__((ms_abi))
typedef unsigned U;
typedef unsigned short W;
typedef unsigned long long Q;
typedef long long S;
typedef void *H;
typedef S (abi *PROC)(H,U,Q,S);
typedef struct {U style;PROC proc;int x,y; H instance,icon,cursor,bg;const W*menu,*name;} Cls;
typedef struct {U size,usage,pid;Q heap;U mod,threads,parent;int pri;U flags;W name[260];} ProcessEntry;
typedef struct {H hwnd;U msg;Q w;S l;U t;int x,y;U priv;} M;
typedef struct {H parent;const W*cls;U vis;int dead;int clientw,clienth;} Win;
int abi settings_events_init(const W *root){(void)root;return 1;}
int abi settings_events_watch(U pid){(void)pid;return 1;}
void abi settings_events_unwatch(U pid){(void)pid;}
void abi settings_events_close(void){}
static Win win[16],external={NULL,L"WPEDesktopDX11Window",0,0,960,540};
static Win nested={NULL,L"WPEDesktopCEFWindow",1,0,480,270},ui_child={NULL,L"WPEUI",1,0,300,200};
static H order[16],host,progman; static int num,tot,clockms,cycles,isClassic,isPreview,isDirect,existing;
static PROC handler;
static Win ui={NULL,L"WPEUI",1,0};
static int action,created,controls,preview_resizes;
typedef struct {U pid;int until,closed;U code;} GuiHandle;
static GuiHandle gui_handles[24];
static U gui_opens,gui_attempts,gui_snapshot_index;
static GuiHandle*gui_handle(H h){
 for(U i=0;i<gui_opens;i++)if(h==&gui_handles[i])return &gui_handles[i];
 return NULL;
}
static int renderer_until(void){
 return getenv("GUI_CONCURRENT")||getenv("GUI_PID_REUSE")||getenv("GUI_DENIED_REAPPEAR")||getenv("GUI_CAPACITY")?8:5;
}
static U gui_pid(U index){
 if(getenv("GUI_CONCURRENT")){
   U n=0;
   for(U pid=449;pid<=451;pid++)if(cycles<(int)(3+2*(pid-449))){if(n++==index)return pid;}
   return 0;
 }
 if(getenv("GUI_CAPACITY"))return cycles<5&&index<9?449+index:0;
 if(index)return 0;
 if(getenv("GUI_PID_REUSE"))return cycles<7?449:0;
 if(getenv("GUI_DENIED_REAPPEAR"))return cycles<3||(cycles>=5&&cycles<7)?449:0;
 return cycles<5?449:0;
}
#ifdef MOCK_ACTIVATE
static int installed,removed;
U abi we_com_previous(void){return 6;}
U abi we_com_install(const W *base){if(getenv("FAIL_REG"))return 5;installed=1;return 0;}
U abi we_com_probe(void){assert(installed);return getenv("FAIL_PROBE")?1:0;}
U abi we_com_remove(const W *base){assert(installed);removed++;return 0;}
#endif
H abi OpenProcess(U access,int inherit,U pid){
 assert(access==0x101000&&!inherit&&pid>=448&&pid<=457);
 if(pid==448)return (H)57;
 gui_attempts++;
 if(getenv("GUI_QUERY_DENIED")||getenv("GUI_DENIED_REAPPEAR"))return 0;
 assert(gui_opens<24);GuiHandle*g=&gui_handles[gui_opens++];
 g->pid=pid;g->until=5;g->code=0xc06d007f;
 if(getenv("GUI_CONCURRENT")){g->until=3+2*(pid-449);g->code=pid==449?0xc06d007f:pid==450?0xc0000005:0;}
 if(getenv("GUI_PID_REUSE")){g->until=cycles<3?3:7;g->code=cycles<3?0xc06d007f:0;}
 return g;
}
int abi GetExitCodeProcess(H h,U *code){
 if(h==(H)57){*code=0xc0000005;return 1;}
 GuiHandle*g=gui_handle(h);
 if(g){assert(!g->closed&&cycles>=g->until);*code=g->code;return 1;}
 assert(h==(H)56);*code=0;return 1;
}
static W command[4096];
static int equal(const W*a,const W*b){while(*a&&*a==*b){a++;b++;}return *a==*b;}
static U set(W*d,const W*s){U n=0; while(*s)d[n++]=*s++; d[n]=0;return n;}
H abi GetModuleHandleW(const W *a){return (H)10;}
H abi CreateFileW(const W*a,U b,U c,H d,U e,U f,H g){assert(equal(a,L"S:\\Games Here\\wallpaper_engine\\we-panel\\session.log"));return stdout;}
int abi WriteFile(H h,const void *b,U n,U*r,H z){*r=fwrite(b,1,n,stdout);return 1;}
int abi CloseHandle(H h){
 GuiHandle*g=gui_handle(h);
 if(g){assert(!g->closed&&cycles>=g->until);g->closed=1;}
 return 1;
}
U abi GetTickCount(void){return clockms;}
U abi GetLastError(void){return 18;}
U abi GetCurrentProcessId(void){return 123;}
U abi GetModuleFileNameW(H h,W*s,U cap){return set(s,L"S:\\Games Here\\wallpaper_engine\\we-panel\\panelhost.exe");}
const W* abi GetCommandLineW(void){return command;}
int abi CreateProcessW(const W*path,W*cmd,H a,H b,int c,U d,H e,const W*dir,H info,H pi){
 assert(equal(dir,L"S:\\Games Here\\wallpaper_engine\\"));
 assert(*(U*)info==104);
 if(created++){
   assert(action&&cycles==3&&controls++==0);
   assert(equal(path,L"S:\\Games Here\\wallpaper_engine\\wallpaper64.exe"));
   W want[256];U n=set(want,L"\"S:\\Games Here\\wallpaper_engine\\wallpaper64.exe\" -control ");
   set(want+n,action==1?L"stop":action==2?L"pause":L"play");
   assert(equal(cmd,want));
   ((H*)pi)[0]=(H)56;((H*)pi)[1]=(H)99;((U*)pi)[4]=223;return 1;
 }
 assert(equal(path,isDirect?L"S:\\Games Here\\wallpaper_engine\\wallpaper64.exe":L"S:\\Games Here\\wallpaper_engine\\launcher.exe"));
 assert(equal(cmd,isDirect?L"\"S:\\Games Here\\wallpaper_engine\\wallpaper64.exe\"":L"\"S:\\Games Here\\wallpaper_engine\\launcher.exe\" -run wallpaper64.exe -nobrowse"));
 ((H*)pi)[0]=(H)55;((H*)pi)[1]=(H)98;((U*)pi)[4]=222;
 assert(host&&progman&&handler);return 1;
}
U abi WaitForSingleObject(H h,U t){
 if(h==(H)57)return cycles<renderer_until()?258:0;
 GuiHandle*g=gui_handle(h);
 if(g){assert(!g->closed);return cycles<g->until?258:0;}
 return 0;
}
H abi CreateToolhelp32Snapshot(U a,U b){return (H)91;}
int abi Process32FirstW(H h,ProcessEntry*p){assert(p->size==568);
#ifdef MOCK_ACTIVATE
 if(!created){p->pid=123;set(p->name,L"panelhost.exe");return !getenv("BROKEN_SNAPSHOT");}
#endif
 gui_snapshot_index=0;p->pid=448;set(p->name,L"wallpaper64.exe");return cycles<renderer_until();}
int abi Process32NextW(H h,ProcessEntry*p){
#ifdef MOCK_ACTIVATE
 if(!created && getenv("OLDER_SESSION")){p->pid=999;set(p->name,L"panelhost.exe");return 1;}
 if(!created)return 0;
#endif
 U pid=gui_pid(gui_snapshot_index++);
 if(pid){p->pid=pid;set(p->name,pid==450?L"ui32.exe":L"wallpaperui.exe");return 1;}
 return 0;
}
void abi ExitProcess(U c){
#ifdef MOCK_ACTIVATE
 if(getenv("OLDER_SESSION")||getenv("BROKEN_SNAPSHOT")){
   assert(c==10&&!created&&!installed&&!removed);exit(0);
 }
 if(getenv("FAIL_REG")||getenv("FAIL_PROBE")){
   assert(created==0&&cycles==0&&host&&((Win*)host)->dead);
   assert(c==(getenv("FAIL_REG")?8:9));
   assert(removed==!!getenv("FAIL_PROBE"));exit(0);
 }
 assert(installed&&removed==1);
#endif
 if(!existing){assert(controls==!!(action&&!getenv("NO_UI")));assert(c==0&&cycles>9&&num==(isClassic?4:5));assert(((Win*)host)->dead);
  if(isPreview)assert(preview_resizes>=2);else assert(preview_resizes==0);}
 else assert(c==4&&num==0);
 for(U i=0;i<gui_opens;i++)assert(gui_handles[i].closed);
 if(getenv("GUI_CONCURRENT"))assert(gui_opens==3&&gui_attempts==3);
 if(getenv("GUI_PID_REUSE"))assert(gui_opens==2&&gui_attempts==2);
 if(getenv("GUI_CAPACITY"))assert(gui_opens==8&&gui_attempts==8);
 if(getenv("GUI_QUERY_DENIED"))assert(gui_opens==0&&gui_attempts==1);
 if(getenv("GUI_DENIED_REAPPEAR"))assert(gui_opens==0&&gui_attempts==2);
 exit(0);
}
W abi RegisterClassW(const Cls*c){handler=c->proc;return 1;}
H abi CreateWindowExW(U ex,const W*c,const W*t,U style,int x,int y,int w,int h,H p,H menu,H inst,H more){
 assert(w>0&&h>0);assert(num<16);
 Win*v=win+num++;v->parent=p;v->cls=c;v->vis=!!(style&0x10000000);v->clientw=w;v->clienth=h;
 if(equal(c,L"WorkerW")&&!p&&equal(t,L"WE Video Preview")){
  assert(isPreview&&(style&0x00040000u)&&(style&0x00010000u));
 }
 if(!p){memmove(order+1,order,tot*sizeof(H));order[0]=v;tot++;}
 if(equal(c,L"Progman"))progman=v;
 if(equal(c,L"WorkerW"))host=v;
 if(equal(c,L"SHELLDLL_DefView"))assert(isClassic?(p==progman):(p!=progman));
 return v;
}
H abi FindWindowExW(H p,H after,const W*c,const W*t){
 if(existing&&!p&&equal(c,L"Progman"))return (H)2;
 if(p){for(int i=0;i<num;i++)if(win[i].parent==p&&equal(win[i].cls,c))return win+i;return 0;}
 int active=!after;
 for(int i=0;i<tot;i++){Win*v=order[i];if(active&&equal(v->cls,c))return v;if(v==after)active=1;}
 return 0;
}
int abi SetWindowPos(H a,H b,int x,int y,int w,int h,U flags){
 if(a==&external){
  assert(isPreview&&b==0&&x==0&&y==0&&w>0&&h>0&&flags==0x0014u);
  external.clientw=w;external.clienth=h;preview_resizes++;return 1;
 }
 int k=0;H sorted[16];
 for(int i=0;i<tot;i++){if(order[i]!=a)sorted[k++]=order[i];if(order[i]==b)sorted[k++]=a;}
 if(b==(H)1)sorted[k++]=a;
 assert(k==tot);memcpy(order,sorted,tot*sizeof(H));return 1;
}
H abi GetShellWindow(void){return 0;}
H abi LoadCursorW(H a,const W*b){return 0;}
S abi DefWindowProcW(H w,U m,Q a,S b){return 0;}
S abi DispatchMessageW(const M*m){return 0;}
U abi GetWindowThreadProcessId(H w,U*p){*p=w==&external||w==&nested||w==&ui_child?222:w==&ui?224:123;return 1;}
int abi EnumChildWindows(H p,int(abi *cb)(H,S),S v){
 if(p==host&&cycles>=2&&cycles<5){
  nested.parent=&external;ui_child.parent=host;
  cb(&external,v);cb(&nested,v);cb(&ui_child,v);
 }
 return 1;
}
int abi EnumWindows(int(abi *cb)(H,S),S v){for(int i=0;i<tot;i++)cb(order[i],v);if(!getenv("NO_UI")&&cycles>=2&&cycles<5)cb(&ui,v);return 1;}
int abi GetClassNameW(H w,W*b,int n){return set(b,((Win*)w)->cls);}
H abi GetAncestor(H w,U how){assert(how==1);return ((Win*)w)->parent;}
typedef struct {int left,top,right,bottom;} R;
int abi GetClientRect(H w,R*r){
 Win *a=(Win*)w;
 r->left=0;r->top=0;r->right=a->clientw;r->bottom=a->clienth;return 1;
}
int abi GetSystemMetrics(int idx){return idx==78?1920:(idx==79?1080:(idx==80?1:0));}
int abi SetProcessDPIAware(void){return 1;}
int abi IsWindow(H w){return !((Win*)w)->dead;}
int abi IsWindowVisible(H w){return ((Win*)w)->vis;}
int abi ShowWindow(H w,int mode){((Win*)w)->vis=!!mode;return 0;}
Q abi SetTimer(H w,Q a,U t,H cb){return 1;}
int abi GetMessageW(M*m,H a,U b,U c){
 ++cycles;clockms+=750;assert(cycles<30);
 if(cycles==1){assert(((Win*)host)->vis==isPreview);handler(progman,0x052c,13,1);}
 if(isPreview&&cycles==3){
   /* Win32 sends WM_SIZE when the user drags the preview frame. */
   external.parent=host;
   ((Win*)host)->clientw=1234;((Win*)host)->clienth=699;
   handler(host,0x0005,0,0);
   assert(preview_resizes==1&&external.clientw==1234&&external.clienth==699);
   assert(nested.clientw==480&&nested.clienth==270&&ui_child.clientw==300);
   /* Minimized windows have a zero-size client; never collapse video. */
   ((Win*)host)->clientw=((Win*)host)->clienth=0;
   handler(host,0x0005,1,0);
   assert(preview_resizes==1);
   ((Win*)host)->clientw=1234;((Win*)host)->clienth=699;
 }
 if(isPreview&&cycles==4){
   /* Reattached wallpaper needs the current preview size as well. */
   external.clientw=960;external.clienth=540;
 }
 m->msg=0x113;m->hwnd=0;return 1;
}
int abi TranslateMessage(const M*m){return 1;}
int abi DestroyWindow(H w){((Win*)w)->dead=1;return 1;}
int abi InitCommonControlsEx(const U*x){return 1;}
extern void abi Entry(void);
int main(int argc,char**argv){
 assert(argc==2);action=strstr(argv[1],"stop")?1:strstr(argv[1],"pause")?2:strstr(argv[1],"play")?3:0;isClassic=!!strstr(argv[1],"classic");isPreview=!!strstr(argv[1],"preview");isDirect=!!strstr(argv[1],"direct");existing=!!getenv("EXISTING");
 U i=set(command,L"\"S:\\Games Here\\wallpaper_engine\\we-panel\\panelhost.exe\" ");
 for(char*s=argv[1];*s;s++)command[i++]=*s;
 set(command+i,L" -run wallpaper64.exe -nobrowse");Entry();return 1;
}
