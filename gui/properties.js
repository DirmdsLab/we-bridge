/* WE Bridge. Only in WE's installed settings UI, not in web wallpapers.
   No network, arbitrary code execution, clipboard or debugger. */
var WEBridgeProps = (function () {
    "use strict";
    const memory = new Map(), replayed = new Map(), recent = new Map();
    const dbKey = "webridgevalues", session = "__WE_SESSION__";
    let owner=null, transport=null, ticket=null, browser = null, revision = Date.now(), timer = 0;
    function identity(file, monitor) {
        if (typeof file !== "string" || !file.length || file.length > 4096 ||
            typeof monitor !== "string" || !monitor || monitor.length > 120) return "";
        return JSON.stringify([file.replace(/\\/g, "/").toLowerCase(), monitor]);
    }
    function valid(k,v) {
        return k.length && k.length <= 128 && !/^(?:__proto__|constructor|prototype)$/i.test(k) &&
            !/[\x00-\x1f]/.test(k) && (typeof v === "boolean" || Number.isFinite(v) ||
            (typeof v === "string" && v.length <= 8192 && !v.includes("\0")));
    }
    function copyValues(dest, obj) {
        if (!obj || typeof obj !== "object") return;
        for (const k of Object.keys(obj)) if (valid(k,obj[k])) dest[k]=obj[k];
    }
    function get(id) {
        if (!memory.has(id)) {
            const item=Object.create(null);
            try { copyValues(item,JSON.parse(localStorage.getItem("we-bridge:"+id))); } catch (_) {}
            memory.set(id,item);
        }
        return memory.get(id);
    }
    function init(scope,api) {
        owner=scope; transport=api;
        try {
            browser=scope.browserSettings;
            const log=JSON.parse(browser[dbKey] || "{}");
            if (Number.isSafeInteger(log.revision)) revision=Math.max(log.revision,revision);
            if (Array.isArray(log.edits)) for (const [file,mon,props] of log.edits) {
                const id=identity(file,mon);
                if (!id) continue;
                const item=Object.create(null);
                copyValues(item,props);
                copyValues(item,get(id));
                memory.set(id,item);
            }
        } catch (_) {}
    }
    function publish(scope,force=false) {
        try {
            clearTimeout(timer);
            timer=0;
            if(owner && owner.browserSettings) browser=owner.browserSettings;
            const rows=Array.from(recent.values());
            // Keep the newest complete rows when a long session reaches the limit.
            revision++;
            let data=JSON.stringify({session,revision,edits:rows,ticket});
            while(rows.length>1 && data.length>524288) {
                rows.splice(0,Math.ceil((rows.length-1)/2));
                data=JSON.stringify({session,revision,edits:rows,ticket});
            }
            if (browser && data.length<=524288) {
                browser[dbKey]=data; // existing Angular persistBrowserSettings watcher
                if(force && transport)
                    transport.callDeferred("browseWallpaperObject","persistBrowserSettings",angular.toJson(browser));
                if(scope && scope.$evalAsync) scope.$evalAsync(function(){});
            }
        } catch (_) {}
    }
    function capture(scope,packet) {
        try {
            const id=identity(packet.file,packet.location);
            if (!id || !packet.properties) return packet;
            if (!browser) init(scope);
            const values=get(id), delta=recent.has(id)?recent.get(id)[2]:Object.create(null);
            let changed=false;
            for (const k of Object.keys(packet.properties)) {
                const spec=packet.properties[k];
                if (!spec || !valid(k,spec.value) || ["button","group","divider","image","quickeffect"].includes(spec.type)) continue;
                values[k]=delta[k]=spec.value;
                changed=true;
            }
            if (changed) {
                const first = !recent.size;
                recent.delete(id);
                recent.set(id,[packet.file,packet.location,delta]);
                replayed.delete(id);
                try {localStorage.setItem("we-bridge:"+id,JSON.stringify(values));} catch (_) {}
                if (first) publish(scope);
                else if (!timer) timer=setTimeout(function(){publish(scope);},80);
            }
        } catch (_) {}
        return packet;
    }
    function restore(scope,api,props) {
        try {
            const file=scope.currentSelection.file, location=scope.selectedMonitor.location;
            const id=identity(file,location);
            if (!id || !props) return props;
            const saved=get(id), patch=Object.create(null);
            for (const k of Object.keys(saved)) {
                if(!Object.prototype.hasOwnProperty.call(props,k)) continue;
                const field=props[k], v=saved[k];
                if (!field || typeof field!=="object" || field.value===v) continue;
                if (field.type==="slider" && (!Number.isFinite(v) || v<field.min || v>field.max)) continue;
                if (field.type==="bool" && typeof v!=="boolean") continue;
                if (field.type==="combo" && Array.isArray(field.options) && !field.options.some(o=>o.value===v)) continue;
                field.value=v;
                patch[k]=field;
            }
            if (Object.keys(patch).length) {
                const now=Date.now();
                if (now-(replayed.get(id)||0)>1500) {
                    replayed.set(id,now);
                    api.callDeferred("browseWallpaperObject","applySingleProperty",
                        angular.toJson({file,location,properties:patch}));
                }
            }
        } catch (_) {}
        return props;
    }
    function flush(scope) {
        if(timer) publish(scope);
    }
    const own=(obj,k)=>Object.prototype.hasOwnProperty.call(obj,k);
    const desktop=/^(?:alignment.*|wec_.*|wcc_.*|rate|pluginledextensionsenableleds)$/i;
    // Preserve v15's correct WE native saturation key. Color/LUT are report-only;
    // never inject a missing scheme-color value into WE's native property map.
    const controls=["wec_e","wec_brs","wec_con","wec_sa","wec_hue",
                    "wcc_v","wcc_amt","rate","alignmentfliph","schemecolor"];
    let selection=null;
    // The property editor binds to these objects. Take a fresh snapshot even
    // when the user only reopened a previously saved scene and made no edits.
    function prepare(scope,api) {
        if(!owner || !transport) init(scope,api);
        selection=null;
        ticket=null;
        try {
            const item=scope.currentSelection, location=scope.selectedMonitor.location;
            const file=item.file, id=identity(file,location);
            const fields=item.properties[location], defaults=item.defaultproperties || {};
            if(!id || !fields) return;
            const previous=get(id), patch=Object.create(null), live=Object.create(null);
            for(const k of Object.keys(fields)) {
                const f=fields[k];
                if(!f || !valid(k,f.value) ||
                   ["group","groupend","divider","button","image","quickeffect"].includes(f.type))continue;
                live[k]=f.value;
                if(own(previous,k) || (own(defaults,k) && defaults[k] && defaults[k].value!==f.value))
                    patch[k]=f;
            }
            selection={id,live,patch,defaults};
            if(Object.keys(patch).length) {
                const packet=capture(scope,{file,location,properties:patch});
                if(transport) transport.callDeferred("browseWallpaperObject","applySingleProperty",angular.toJson(packet));
            }
        } catch (_) {}
        finally { publish(scope,true); }
    }
    // Run BEFORE the original exclusions. Replace only matching typed values.
    // An absent scene key is added only for a scalar map (including an empty one)
    // and the key belongs to this scene's real editor controls.
    function stage(items,location,response,preset) {
        try {
            ticket=null;
            if(preset!=="low" || items.length!==1 || !response || !selection) return;
            const file=items[0].file, id=identity(file,location);
            if(!id || id!==selection.id) return;
            const props=Array.isArray(response.properties)?response.properties[0]:response.properties;
            const live=selection.live, values=Object.create(null);
            for(const k of controls) if(own(live,k)) values[k]=live[k];
            let matched=0, skipped=0;
            const map=props && typeof props==="object" && !Array.isArray(props);
            const keys=map?Object.keys(props):[];
            const scalar=keys.every(k=>valid(k,props[k]));
            for(const k of Object.keys(selection.patch)) {
                if(desktop.test(k))continue;
                const value=live[k];
                if(!map) { skipped++; continue; }
                if(own(props,k)) {
                    const old=props[k];
                    if(old && typeof old==="object" && own(old,"value") && typeof old.value===typeof value)
                        old.value=value;
                    else if(typeof old===typeof value) props[k]=value;
                    else {skipped++;continue;}
                } else if(scalar && own(selection.defaults,k) && selection.defaults[k] &&
                          typeof selection.defaults[k].value===typeof value &&
                          !/^(?:volume|schemecolor|audioprocessing|mouseparallax)$/i.test(k)) props[k]=value;
                else {skipped++;continue;}
                matched++;
            }
            ticket={file,location,values,matched,skipped,created:Date.now(),sequence:revision+1};
        } catch (_) {ticket=null;}
        finally {publish(owner,true);}
    }
    return {init,capture,restore,flush,prepare,stage};
})();
