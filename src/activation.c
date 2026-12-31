/* Wine combase resolves CLSIDs in Machine/Software/Classes. Modify only the
 * default server of the existing 64-bit Media Engine class in this prefix.
 * Preserve its original bytes/type in an adjacent recovery value BEFORE write. */
typedef unsigned U; typedef unsigned short W; typedef void *H; typedef int R;
typedef struct { U a; W b,c; unsigned char d[8]; } Guid;
#define HKLM ((H)(long long)(int)0x80000002u)
#define ACCESS 0x2011bu
#define COUNT 4096
static const W keypath[]=L"Software\\Classes\\CLSID\\{B44392DA-499B-446B-A4CB-005FEAD0E6D5}\\InprocServer32";
static const W backup[]=L"WEVideoV3OriginalServer";
static W expected[COUNT],actual[COUNT];
static U previous;
U we_com_previous(void){return previous;}
typedef struct { U type,n; W data[COUNT]; } Value;
static Value current,original;
extern R RegOpenKeyExW(H,const W*,U,U,H*),RegQueryValueExW(H,const W*,U*,U*,void*,U*);
extern R RegSetValueExW(H,const W*,U,U,const void*,U),RegDeleteValueW(H,const W*),RegCloseKey(H);
extern R CoInitializeEx(H,U),CoGetClassObject(const Guid*,U,H,const Guid*,H*);
extern void CoUninitialize(void);
extern int GetModuleHandleExW(U,const W*,H*);
extern U GetModuleFileNameW(H,W*,U);
static U length(const W*s){U n=0;while(s[n])n++;return n;}
static W lower(W c){return c>='A'&&c<='Z'?c+32:c;}
static int same(const W*a,const W*b){while(*a&&*b&&lower(*a)==lower(*b)){a++;b++;}return !*a&&!*b;}
static int path(const W*base){
 static const W suffix[]=L"we-bridge\\video\\we_video_engine.dll";
 U a=length(base),b=length(suffix);if(a+b>=COUNT)return 0;
 for(U i=0;i<a;i++)expected[i]=base[i];
 for(U i=0;i<=b;i++)expected[a+i]=suffix[i];
 return 1;
}
static R readval(H k,const W*name,Value*v){
 v->n=sizeof(v->data);v->type=0;
 R r=RegQueryValueExW(k,name,0,&v->type,v->data,&v->n);
 if(r)return r;
 if((v->type!=1&&v->type!=2)||v->n<2||v->n>sizeof(v->data)||(v->n&1)||v->data[v->n/2-1]||length(v->data)!=v->n/2-1)return 13;
 return 0;
}
static int equalval(const Value*a,const Value*b){
 if(a->type!=b->type||a->n!=b->n)return 0;
 for(U i=0;i<a->n/2;i++)if(a->data[i]!=b->data[i])return 0;
 return 1;
}
static int stock(const Value*v){
 const W*s=v->data;
 return same(s,L"mfmediaengine.dll")||
        same(s,L"C:\\windows\\system32\\mfmediaengine.dll")||
        same(s,L"%SystemRoot%\\system32\\mfmediaengine.dll")||
        same(s,L"%windir%\\system32\\mfmediaengine.dll");
}
/* Allow only our known REG_SZ installations in the same WE directory.
 * The old DLL is never loaded. Nothing is inferred from its basename. */
static U known_version(const W*base,const Value*v){
 if(v->type!=1)return 0;
 if(same(v->data,expected))return 100; /* stable package */
 const W*s=v->data;
 while(*base){if(lower(*s)!=lower(*base))return 0;s++;base++;}
 static const W family[]=L"we-video-v";
 for(U i=0;family[i];i++)if(lower(*s++)!=family[i])return 0;
 if(*s<'1'||*s>'9')return 0;
 U version=0,digits=0;
 while(*s>='0'&&*s<='9'&&digits<2){version=version*10+(*s++-'0');digits++;}
 if(version<4||version>13||!same(s,L"\\video\\we_video_engine.dll"))return 0;
 return version;
}
static int owned(const Value*v){return v->type==1&&same(v->data,expected);}
static R restore(H k){
 R r=readval(k,backup,&original);
 if(r==2)return 0;
 if(r)return r;
 if(!stock(&original))return 13;
 r=readval(k,0,&current);if(r)return r;
 if(owned(&current)){
   r=RegSetValueExW(k,0,0,original.type,original.data,original.n);if(r)return r;
 }else if(!equalval(&current,&original))return 183;
 return RegDeleteValueW(k,backup);
}
U we_com_remove(const W*base){
 if(!path(base))return 87;
 H k=0;R r=RegOpenKeyExW(HKLM,keypath,0,ACCESS,&k);
 if(r==2)return 0;
 if(r)return (U)r;
 r=restore(k);RegCloseKey(k);return (U)r;
}
U we_com_install(const W*base){
 previous=0;
 if(!path(base))return 87;
 H k=0;R r=RegOpenKeyExW(HKLM,keypath,0,ACCESS,&k);if(r)return (U)r;
 r=readval(k,0,&current);if(r)goto done;
 U version=known_version(base,&current);
 R saved=readval(k,backup,&original);
 if(saved&&saved!=2){r=saved;goto done;}
 if(!saved&&!stock(&original)){r=13;goto done;}
 if(version){
   if(saved==2){r=183;goto done;}
   /* The saved stock type and bytes survive the switch, even if the
    * program exits halfway through. Never save a previous patch as stock. */
   previous=version;
   if(owned(&current))goto done;
 }else{
   if(!stock(&current)||(!saved&&!equalval(&current,&original))){r=183;goto done;}
   if(saved==2){
     r=RegSetValueExW(k,backup,0,current.type,current.data,current.n);
     if(r)goto done;
   }
 }
 r=RegSetValueExW(k,0,0,1,expected,(length(expected)+1)*2);
 if(r&&!version&&saved==2)restore(k);
done:
 RegCloseKey(k);return (U)r;
}
/* Check the actual factory vtable's module, not simply a loaded DLL name. */
U we_com_probe(void){
 static const Guid cls={0xb44392da,0x499b,0x446b,{0xa4,0xcb,0,0x5f,0xea,0xd0,0xe6,0xd5}};
 static const Guid cf={1,0,0,{0xc0,0,0,0,0,0,0,0x46}};
 static const Guid fac={0x4d645ace,0x26aa,0x4688,{0x9b,0xe1,0xdf,0x35,0x16,0x99,0x0b,0x93}};
 R r=CoInitializeEx(0,0);if(r<0)return (U)r;
 H obj=0;r=CoGetClassObject(&cls,1,0,&cf,&obj);
 U result=(U)r;
 if(r>=0&&obj){
   H *vt=*(H**)obj,mod=0;
   U n=GetModuleHandleExW(6,(const W*)vt[3],&mod)?GetModuleFileNameW(mod,actual,COUNT):0;
   result=n&&n<COUNT&&same(actual,expected)?0:1;
   if(!result){
     H f=0;typedef R (*Create)(H,H,const Guid*,H*);
     r=((Create)vt[3])(obj,0,&fac,&f);
     if(r<0||!f)result=r<0?(U)r:3;
     if(f){typedef U (*Release)(H);((Release*)(*(H*)f))[2](f);}
   }
   typedef U (*Release)(H);((Release*)vt)[2](obj);
 }else if(r>=0)result=2;
 CoUninitialize();return result;
}
