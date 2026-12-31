/* Test machine registry backup/restore and COM module identity in Win64 ABI. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#define abi __attribute__((ms_abi))
typedef unsigned U;typedef unsigned short W;typedef void* H;typedef int R;
typedef struct {U type,n; W data[4096];} Value;
static Value current,backup;static int backup_exists,fail_set,wrong_module,wrong_factory,missing_key;
static int closed,uninit;
static const W base[]=L"S:\\steamapps\\common\\wallpaper_engine\\";
static const W target[]=L"S:\\steamapps\\common\\wallpaper_engine\\we-bridge\\video\\we_video_engine.dll";
static const W prior10[]=L"S:\\steamapps\\common\\wallpaper_engine\\we-video-v10\\video\\we_video_engine.dll";
static const W prior[]=L"S:\\steamapps\\common\\wallpaper_engine\\we-video-v11\\video\\we_video_engine.dll";
static const W stock[]=L"%SystemRoot%\\system32\\mfmediaengine.dll";
static const W foreign[]=L"C:\\foreign.dll";
static U len(const W*s){U n=0;while(s[n])n++;return n;}
static int same(const W*a,const W*b){return len(a)==len(b)&&!memcmp(a,b,(len(a)+1)*2);}
static void put(Value*v,const W*s,U type){v->type=type;v->n=(len(s)+1)*2;memcpy(v->data,s,v->n);}
static void reset(void){put(&current,stock,2);backup_exists=fail_set=wrong_module=wrong_factory=missing_key=0;}
U abi we_com_install(const W*);U abi we_com_remove(const W*);U abi we_com_probe(void);
R abi RegOpenKeyExW(H h,const W*p,U a,U access,H*out){assert((intptr_t)h==(int32_t)0x80000002u);assert(same(p,L"Software\\Classes\\CLSID\\{B44392DA-499B-446B-A4CB-005FEAD0E6D5}\\InprocServer32"));assert(access&0x100);if(missing_key)return 2;*out=(H)1;return 0;}
R abi RegQueryValueExW(H k,const W*n,U*a,U*t,void*d,U*size){assert(k==(H)1);if(n&&!backup_exists)return 2;Value*v=n?&backup:&current;assert(*size>=v->n);*size=v->n;*t=v->type;memcpy(d,v->data,v->n);return 0;}
R abi RegSetValueExW(H k,const W*n,U a,U type,const void*d,U size){assert(k==(H)1);if(!n&&fail_set){fail_set=0;return 5;}Value*v=n?&backup:&current;v->type=type;v->n=size;memcpy(v->data,d,size);if(n)backup_exists=1;return 0;}
R abi RegDeleteValueW(H k,const W*n){assert(backup_exists&&n);backup_exists=0;return 0;}
R abi RegCloseKey(H k){closed++;return 0;}
R abi CoInitializeEx(H h,U f){return 0;}void abi CoUninitialize(void){uninit++;}
static U abi release(H h){return 0;}
static R abi create(H o,H outer,H iid,H*out);
static H vtable[4]={0,0,release,create};static H obj=vtable;
static R abi create(H o,H outer,H iid,H*out){if(wrong_factory)return (R)0x80004002;*out=&obj;return 0;}
R abi CoGetClassObject(H c,U ctx,H server,H iid,H*out){*out=&obj;return 0;}
int abi GetModuleHandleExW(U flags,const W*addr,H*out){assert(flags==6&&addr==(const W*)create);*out=(H)1;return 1;}
U abi GetModuleFileNameW(H mod,W*out,U cap){const W*s=wrong_module?foreign:target;memcpy(out,s,(len(s)+1)*2);return len(s);}
U abi we_com_previous(void);
static const W wine[]=L"C:\\windows\\system32\\mfmediaengine.dll";
static const W old[]=L"S:\\steamapps\\common\\wallpaper_engine\\we-video-v6\\video\\we_video_engine.dll";
static void migrate(void){
 for(int i=4;i<=13;i++){
    reset();put(&current,i==13?L"S:\\steamapps\\common\\wallpaper_engine\\we-video-v13\\video\\we_video_engine.dll":i==12?L"S:\\steamapps\\common\\wallpaper_engine\\we-video-v12\\video\\we_video_engine.dll":i==11?prior:i==10?prior10:old,1);
    if(i<10)current.data[len(base)+10]='0'+i;
    put(&backup,wine,1);backup_exists=1;
    assert(we_com_install(base)==0 && we_com_previous()==i);
    assert(backup_exists&&same(backup.data,wine)&&backup.type==1);
    assert(same(current.data,target)&&!we_com_probe());
    assert(!we_com_remove(base)&&!backup_exists&&current.type==1&&same(current.data,wine));
 }
 const W*invalid[]={
    L"S:\\steamapps\\common\\wallpaper_engine\\we-video-v04\\video\\we_video_engine.dll",
    L"S:\\steamapps\\common\\wallpaper_engine\\we-video-v14\\video\\we_video_engine.dll",
    L"S:\\steamapps\\common\\wallpaper_engine\\we-video-v100\\video\\we_video_engine.dll"};
 for(U i=0;i<sizeof(invalid)/sizeof(invalid[0]);i++){
    reset();put(&current,invalid[i],1);put(&backup,wine,1);backup_exists=1;
    assert(we_com_install(base)==183&&backup_exists&&same(current.data,invalid[i]));
 }
 reset();put(&current,old,1);
 assert(we_com_install(base)==183&&!backup_exists&&same(current.data,old));
 put(&backup,foreign,1);backup_exists=1;
 assert(we_com_install(base)==13&&same(current.data,old)&&same(backup.data,foreign));
 put(&backup,stock,2);
 assert(we_com_install(L"D:\\other\\")==183&&same(current.data,old)&&backup_exists);
 assert(we_com_remove(base)==183&&same(current.data,old)&&backup_exists);
 fail_set=1;
 assert(we_com_install(base)==5&&same(current.data,old)&&backup_exists&&same(backup.data,stock));
 assert(!we_com_install(base)&&!we_com_remove(base)&&current.type==2&&same(current.data,stock));
 reset();put(&current,L"C:\\other\\system32\\mfmediaengine.dll",1);
 assert(we_com_install(base)==183&&!backup_exists);
 reset();put(&current,old,2);put(&backup,wine,1);backup_exists=1;
 assert(we_com_install(base)==183&&backup_exists&&same(current.data,old));
 puts("Migration tests passed: v4-v13 incl. multidigit version, rejected lookalike paths, missing/invalid backup, interrupted write, foreign installs");
}
int main(void){
 reset();assert(!we_com_install(base));assert(backup_exists&&backup.type==2&&same(backup.data,stock));assert(current.type==1&&same(current.data,target));assert(!we_com_probe());
 wrong_module=1;assert(we_com_probe()==1);wrong_module=0;wrong_factory=1;assert(we_com_probe()==0x80004002u);assert(uninit==3);
 assert(!we_com_remove(base)&&!backup_exists&&current.type==2&&same(current.data,stock));assert(!we_com_remove(base));
 reset();assert(!we_com_install(base));assert(!we_com_install(base));assert(backup_exists&&same(backup.data,stock));assert(!we_com_remove(base));
 reset();put(&current,foreign,1);assert(we_com_install(base)==183&&!backup_exists&&same(current.data,foreign));
 reset();assert(!we_com_install(base));put(&current,foreign,1);assert(we_com_remove(base)==183&&backup_exists&&same(current.data,foreign));assert(we_com_install(base)==183);
 reset();fail_set=1;assert(we_com_install(base)==5&&!backup_exists&&same(current.data,stock));
 reset();missing_key=1;assert(we_com_install(base)==2);assert(!we_com_remove(base));
 reset();assert(!we_com_install(base));assert(we_com_remove(L"Z:\\other\\")==183&&backup_exists);assert(!we_com_remove(base));
 reset();put(&backup,stock,2);backup_exists=1;assert(!we_com_remove(base)&&!backup_exists);
 migrate();
 puts("Activation mock passed: HKLM, exact restore, stale backup, foreign registry, failed write, wrong DLL/factory, missing key");return 0;
}
