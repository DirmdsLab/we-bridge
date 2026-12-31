/* Exercise the GUI integration with no Steam account or Windows dependencies. */
const vm=require("node:vm"), fs=require("node:fs"), assert=require("node:assert/strict");
const source=fs.readFileSync(__dirname+"/../gui/properties.js","utf8");
const cache=new Map(), storage={getItem:k=>cache.get(k),setItem:(k,v)=>cache.set(k,v)};
const file="S:/steamapps/workshop/content/431960/3846983554/scene.pkg";
const location="Monitor0", scope={currentSelection:{file},selectedMonitor:{location},browserSettings:{}};
function load(store) {
    let box={localStorage:store,angular:{toJson:JSON.stringify},setTimeout,clearTimeout};
    vm.runInNewContext(source,box);
    box.WEBridgeProps.init(scope);
    return box.WEBridgeProps;
}
const packet={file,location,properties:{breathe:{value:false},rate:{value:76},wec_sa:{value:1.25},
    alignment:{value:2}, tint:{value:"1 0 1"},文字:{value:"夜"},text:{value:""},count:{value:0},
    untrusted:{value:{something:1}},button:{type:"button",value:3}}};
let api=load(storage);
assert.equal(api.capture(scope,packet),packet);
api.capture(scope,{file,location,properties:{rate:{value:71}}});
api.flush(scope);
let ledger=JSON.parse(scope.browserSettings.webridgevalues);
const propsSaved=ledger.edits[0][2];
assert.equal(propsSaved.breathe,false);
assert.equal(propsSaved.rate,71);
assert.equal(propsSaved.alignment,2);
assert.equal(propsSaved.wec_sa,1.25);
assert.equal(propsSaved.文字,"夜");
assert.equal(propsSaved.text,"");
assert.equal(propsSaved.count,0);
assert.equal(propsSaved.untrusted,undefined);
assert.equal(propsSaved.button,undefined);
assert.equal(api.forExport,undefined);
if(process.argv[2])fs.writeFileSync(process.argv[2],JSON.stringify(ledger));
api=load(null);
let test={breathe:{type:"bool",value:true}};
api.restore(scope,{callDeferred(){}},test);
assert.equal(test.breathe.value,false);
test.breathe.value=true;
api.restore({...scope,selectedMonitor:{location:"Monitor1"}},{callDeferred(){}},test);
assert.equal(test.breathe.value,true);
scope.browserSettings={};
api=load(storage);
let replay,props={breathe:{type:"bool",value:true},rate:{type:"slider",value:100,min:0,max:150}};
api.restore(scope,{callDeferred:(obj,cmd,json)=>{assert.equal(cmd,"applySingleProperty");replay=JSON.parse(json)}},props);
assert.equal(props.breathe.value,false);
assert.equal(replay.properties.rate.value,71);
api.capture(scope,{file,location,properties:{breathe:{type:"bool",value:true}}});
api.flush(scope);
assert.equal(JSON.parse(scope.browserSettings.webridgevalues).edits[0][2].breathe,true);
console.log("OK GUI change -> flush -> reload -> preview -> reset");
// No new slider event after reopening. Pull from the selected live controls.
const calls=[];
const app={callDeferred:(obj,cmd,str)=>calls.push([cmd,JSON.parse(str)])};
scope.currentSelection.defaultproperties={breathe:{value:true},zero:{value:4}};
scope.currentSelection.properties={[location]:{breathe:{type:'bool',value:false},
    rate:{value:75},wec_sa:{value:10},wec_e:{value:true},zero:{value:0}}};
api.init(scope,app);
api.prepare(scope);
const nativeProps={breathe:{type:'bool',value:true},rate:100,wec_sa:50};
api.stage([{file}],location,{properties:[nativeProps]},'low');
assert.deepEqual(nativeProps,{breathe:{type:'bool',value:false},rate:100,wec_sa:50});
assert.equal(calls.at(-1)[0],"persistBrowserSettings");
const ticket=()=>JSON.parse(calls.at(-1)[1].webridgevalues).ticket;
assert.deepEqual(ticket().values,{rate:75,wec_sa:10,wec_e:true});
assert.equal(ticket().skipped,1);
const raw={breathe:true,other:1};
api.stage([{file}],location,{properties:raw},'low');
assert.deepEqual(raw,{breathe:false,other:1,zero:0});
const empty={};
api.stage([{file}],location,{properties:empty},'low');
assert.deepEqual(empty,{breathe:false,zero:0});
const bad={breathe:"true"};
api.stage([{file}],location,{properties:bad},'low');
assert.equal(bad.breathe,"true");
for (const [items,mon,preset] of [[[ {file} ],"Monitor1","low"],[[{file},{file}],location,"low"],
    [[{file:"other"}],location,"low"],[[{file}],location,"high"]]) {
    const stale={breathe:true};
    api.stage(items,mon,{properties:[stale]},preset);
    assert.deepEqual(stale,{breathe:true});
    assert.equal(ticket(),null);
}
console.log("OK export snapshot, numeric zero, false, structured and scalar maps, monitor and preset isolation");
// v16: preserve real wec_sa and report scheme RGB, but do not inject a
// scheme-color key that is absent from the native WE response.
const callsColor=[];
const guiColor={callDeferred:(obj,cmd,payload)=>callsColor.push([cmd,JSON.parse(payload)])};
scope.browserSettings={};
api.init(scope,guiColor);
scope.currentSelection.defaultproperties={schemecolor:{type:'color',value:'1 1 1'}};
scope.currentSelection.properties={[location]:{
    schemecolor:{type:'color',value:'0.2 0.5 0.8'},
    wec_e:{type:'bool',value:true},wec_sa:{type:'slider',value:100},
    wec_brs:{type:'slider',value:50},wec_con:{type:'slider',value:75},
    wec_hue:{type:'slider',value:50},breathe:{type:'bool',value:false}
}};
api.prepare(scope,guiColor);
const sceneColors={breathe:true};
api.stage([{file}],location,{properties:[sceneColors]},'low');
assert.equal(sceneColors.schemecolor,undefined);
assert.equal(sceneColors.breathe,false); // Earlier saved checkbox still applies.
let colorTicket=JSON.parse(callsColor.at(-1)[1].webridgevalues).ticket;
assert.deepEqual(colorTicket.values,{wec_e:true,wec_brs:50,wec_con:75,wec_sa:100,
                                     wec_hue:50,schemecolor:'0.2 0.5 0.8'});
assert.equal(colorTicket.matched,1);
assert.equal(colorTicket.skipped,1);
// Compare a real editable RGB value with the same value stored in HTML color form.
const newColor={file,location,properties:{schemecolor:{type:'color',value:'#ff0080'}}};
assert.equal(api.capture(scope,newColor),newColor);
assert.equal(newColor.properties.schemecolor.value,'#ff0080');
api.flush(scope);
const currentLedger=JSON.parse(scope.browserSettings.webridgevalues);
assert.equal(currentLedger.edits[0][2].schemecolor,'#ff0080');
assert.equal(currentLedger.edits[0][2].wec_sa,100);
console.log('OK real saturation key, safe scheme color ticket and raw color persistence');
