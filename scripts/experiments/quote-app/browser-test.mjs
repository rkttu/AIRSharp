import { spawn } from "node:child_process";
import { once } from "node:events";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createServer } from "node:net";
import path from "node:path";
import assert from "node:assert/strict";

const [firstApp, nextApp, destination, policy, scenario] = process.argv.slice(2).map((v, i) => i === 3 ? Number(v) : path.resolve(v));
const expected = JSON.parse(readFileSync(scenario ?? new URL("../../../specs/009-quote-app-study/oracle.json", import.meta.url), "utf8"));
const originalPolicy = expected.originalPolicy ?? 1;
assert([1, 2, 3].includes(policy));
mkdirSync(destination);
const checks = [];
const errors = [];
const start = performance.now();
const names = ["subtotal", "discount", "couponDiscount", "shipping", "vat", "total", "policy"];
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const ports = await Promise.all([availablePort(), availablePort()]);
const root = "http://127.0.0.1:" + ports[0];
const debuggerRoot = "http://127.0.0.1:" + ports[1];
const edge = process.env.AIRSHARP_EDGE ?? "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
assert(existsSync(edge), "Expected a locally installed Edge.");
let host, browser, cdp;

async function availablePort() {
    const server = createServer();
    server.listen(0,"127.0.0.1");
    await once(server,"listening");
    const port = server.address().port;
    await new Promise(resolve => server.close(resolve));
    return port;
}

async function until(label, action, timeout=12000) {
    const deadline = Date.now()+timeout;
    let last;
    while (Date.now()<deadline) {
        try {
            const value=await action();
            if (value) return value;
        } catch(error) { last=error; }
        await sleep(100);
    }
    throw new Error(label + " timed out" + (last ? ": " + last.message : ""));
}

async function request(route, data, status=200) {
    const options = data ? {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)} : {};
    const response=await fetch(root+route,options);
    assert.equal(response.status,status,route);
    return await response.json();
}

async function startHost(folder) {
    host=spawn(path.join(folder,"QuoteDesk.exe"), [], {cwd:folder,windowsHide:true,
        env:{...process.env,AIRSHARP_QUOTE_NO_BROWSER:"1",AIRSHARP_QUOTE_PORT:String(ports[0]),
             AIRSHARP_QUOTE_DATA:path.join(destination,"data")},stdio:"ignore"});
    host.on("error", e => errors.push(e.message));
    await until("host ready",async()=> (await request("/api/sample")).number);
}

async function stopHost() {
    if (host && host.exitCode===null) {
        const exited=once(host,"exit");
        host.kill();
        await exited;
    }
}

async function protocol() {
    browser=spawn(edge,["--headless=new","--no-first-run","--disable-background-networking","--no-default-browser-check",
        "--remote-debugging-port="+ports[1],"--user-data-dir="+path.join(destination,"edge-profile"),
        "--window-size=1420,1040","about:blank"],{windowsHide:true,stdio:"ignore"});
    const endpoint=await until("debugger",async()=> (await (await fetch(debuggerRoot+"/json/list")).json())
        .find(target=>target.type==="page")?.webSocketDebuggerUrl);
    const socket=new WebSocket(endpoint);
    await new Promise((resolve,reject) => {
        socket.addEventListener("open",resolve,{once:true});
        socket.addEventListener("error",reject,{once:true});
    });
    const pending=new Map();
    let serial=0;
    socket.onmessage=({data})=>{
        const response=JSON.parse(data);
        if(response.method==="Runtime.exceptionThrown"){
            const detail=response.params.exceptionDetails;
            errors.push(detail.exception?.description ?? detail.text);
        }
        const waiting=pending.get(response.id);
        if(!waiting) return;
        pending.delete(response.id);
        if(response.error) waiting.reject(new Error(response.error.message));
        else waiting.resolve(response.result);
    };
    function call(method,params={}) {
        const id=++serial;
        return new Promise((resolve,reject)=>{
            pending.set(id,{resolve,reject});
            socket.send(JSON.stringify({id,method,params}));
        });
    }
    await call("Page.enable");
    await call("Runtime.enable");
    await call("Emulation.setDeviceMetricsOverride",{width:1420,height:1040,deviceScaleFactor:1,mobile:false});
    return {call,socket};
}

async function js(expression) {
    const event=await cdp.call("Runtime.evaluate",{expression,awaitPromise:true,returnByValue:true});
    if(event.exceptionDetails) throw new Error(event.exceptionDetails.exception?.description ?? event.exceptionDetails.text);
    return event.result.value;
}

const literal=JSON.stringify;
const get=(id)=>"document.getElementById("+literal(id)+")";
async function ready() {
    await cdp.call("Page.navigate",{url:root+"/"});
    await until("required controls",()=>js(
        'document.readyState === "complete" && ["supplier","customer","number","issuedOn","validUntil","tier","coupon","rows","calculate","save","sample","history","printQuote","status"].every(x=>document.getElementById(x))'));
}

async function click(id) { await js(get(id)+".click()"); }
async function field(selector, value) {
    await js("(() => {const e=document.querySelector("+literal(selector)+");e.value="+literal(value)+
         '; e.dispatchEvent(new Event("input",{bubbles:true}));e.dispatchEvent(new Event("change",{bubbles:true}));})()');
}

async function readAmounts(expect, label) {
    await until(label,()=>js(names.map(k=>"(Number("+get(k)+".dataset.value)==="+expect[k]+")").join("&&")));
    checks.push({id:label,passed:true,observed:await js("Object.fromEntries("+literal(names)+
        ".map(k=>[k,Number(document.getElementById(k).dataset.value)]))"),expected:Object.fromEntries(names.map(k=>[k,expect[k]]))});
}

async function saved(label, otherId) {
    const id=await until(label,()=>js("(() => {const id=document.getElementById('status').dataset.savedId;return id&&id!=="+
        literal(otherId??"")+"?id:null;})()"));
    checks.push({id:label,passed:true,quoteId:id});
    return id;
}

async function open(id) {
    await until("history entry "+id,()=>js("!!document.querySelector("+literal('[data-quote-id="'+id+'"]')+")"));
    await js("document.querySelector("+literal('[data-quote-id="'+id+'"]')+").click()");
    await until("restored quote",()=>js(get("status")+".dataset.loadedId==="+literal(id)));
}

async function screenshot(name) {
    const result=await cdp.call("Page.captureScreenshot",{format:"png",captureBeyondViewport:false});
    writeFileSync(path.join(destination,name+".png"),Buffer.from(result.data,"base64"));
}

async function print(name) {
    await js("window.print = () => {window.__quotePrinted = true;}");
    await click("printQuote");
    await until("print requested",()=>js("window.__quotePrinted === true"));
    const pdf=await cdp.call("Page.printToPDF",{printBackground:true,displayHeaderFooter:false,preferCSSPageSize:true});
    assert(pdf.data.length>1000);
    writeFileSync(path.join(destination,name+".pdf"),Buffer.from(pdf.data,"base64"));
    checks.push({id:"printed-"+name,passed:true});
}

async function verifyCases(rows) {
    for (const sample of rows) {
        const {item, ...changes}=sample.changes;
        const input={...expected.sample,...changes};
        if(item) input.items=[{description:"검증 품목",unitPrice:item,quantity:1}];
        const observed=await request("/api/calculate",input);
        assert.deepEqual(observed,sample.expected,sample.id);
        checks.push({id:"api-"+sample.id,passed:true,observed});
    }
}
const oldCases = expected.positive.filter(row => !scenario || row.expected.policy <= originalPolicy);
const nextCases = expected.positive.filter(row => scenario && row.expected.policy > originalPolicy);
try {
    await startHost(firstApp);
    await verifyCases(oldCases);
    for (const [index, changes] of expected.negative.entries()) {
        const observed=await request("/api/quotes",{...expected.sample,...changes},400);
        assert(observed.error);
        checks.push({id:"api-reject-"+(index+1),passed:true,error:observed.error});
    }
    assert.equal((await request("/api/quotes")).length,0);
    const historical = expected.previousVersion ? await request("/api/quotes",expected.previousVersion.input) : null;
    if(historical) assert.deepEqual(historical.amounts,expected.previousVersion.expected);
    cdp=await protocol();
    await ready();
    await click("sample");
    await until("loaded example",()=>js(get("number")+".value==="+literal(expected.sample.number)));
    assert.equal(await js("document.querySelectorAll('#rows .qrow').length"),2);
    await click("addLine");
    await until("add item",()=>js("document.querySelectorAll('#rows .qrow').length===3"));
    await field("#rows .qrow:last-child .item-name","추가 검증");
    await field("#rows .qrow:last-child .unit-price","1000");
    await field("#rows .qrow:last-child .quantity","2");
    await click("calculate");
    await readAmounts(expected.addedExpected ?? {subtotal:152000,discount:15200,couponDiscount:3000,shipping:0,vat:13380,total:147180,policy:1},"UI added item");
    await js("document.querySelector('#rows .qrow:last-child .remove').click()");
    await until("remove item",()=>js("document.querySelectorAll('#rows .qrow').length===2"));
    await field("#rows .qrow:last-child .quantity","0");
    await click("save");
    await sleep(400);
    assert.equal((await request("/api/quotes")).length,historical ? 1 : 0,"invalid quantity must not save");
    checks.push({id:"invalid UI quantity",passed:true});
    await field("#rows .qrow:last-child .quantity","2");
    await click("calculate");
    const old=expected.positive.find(c=>c.id===("sample_v"+originalPolicy)).expected;
    const current=expected.positive.find(c=>c.id===("sample_v"+policy)).expected;
    await readAmounts(old,"original calculation");
    await click("save");
    const originalId=await saved("original saved");
    const original=await request("/api/quotes/"+originalId);
    assert.deepEqual(original.amounts,old);
    assert.equal(original.revision,1);
    await screenshot("original-ui");
    await print("original-quote");

    await click("quoteHostStop");
    await until("host stopped by button",async()=>host.exitCode!==null,7000);
    checks.push({id:"host stopped by UI",passed:true});
    await startHost(nextApp);
    await verifyCases(nextCases);
    await ready();
    if(historical) {
        await open(historical.id);
        await readAmounts(expected.previousVersion.expected,"restore older policy 1");
        assert.deepEqual(await request("/api/quotes/"+historical.id),historical);
    }
    await open(originalId);
    await readAmounts(old,"restore price snapshot after restart");
    assert.deepEqual(await request("/api/quotes/"+originalId),original);
    await click("clone");
    await until("cloned document has a new number",()=>js(get("number")+".value==="+literal(expected.sample.number+"-복제")));
    await click("calculate");
    await readAmounts(current,"clone uses current policy");
    await click("save");
    const cloneId=await saved("clone saved",originalId);
    const clone=await request("/api/quotes/"+cloneId);
    assert.equal(clone.input.parentId,null);
    assert.equal(clone.revision,1);
    assert.deepEqual(clone.amounts,current);

    await open(originalId);
    await click("edit");
    await click("calculate");
    await readAmounts(current,"edited revision uses current policy");
    await click("save");
    const revisionId=await saved("revision saved",cloneId);
    const changed=await request("/api/quotes/"+revisionId);
    assert.equal(changed.input.parentId,originalId);
    assert.equal(changed.revision,2);
    assert.deepEqual(changed.amounts,current);
    assert.deepEqual(await request("/api/quotes/"+originalId),original);
    await screenshot("revision-ui");
    await print("revision-quote");
    checks.push({id:"original snapshot unchanged",passed:true,originalId,revisionId});
    await click("newQuote");
    await click("sample");
    await until("fresh sample uses two parts",()=>js("document.querySelectorAll('#rows .qrow').length===2"));
    await click("calculate");
    await readAmounts(current,"new draft uses current policy");
    assert.deepEqual(errors,[]);
    writeFileSync(path.join(destination,"result.json"),JSON.stringify({passed:true,seconds:(performance.now()-start)/1000,
        port:ports[0],browser:await cdp.call("Browser.getVersion"),expectedPolicy:policy,checks,original,clone,changed},null,2)+"\n");
} catch(error) {
    if(cdp) {
        try { await screenshot("failure-ui"); } catch {}
    }
    writeFileSync(path.join(destination,"result.json"),JSON.stringify({passed:false,seconds:(performance.now()-start)/1000,
        error:error.stack,checks,browserErrors:errors},null,2)+"\n");
    console.error(error);
    process.exitCode=1;
} finally {
    if(cdp) {
        try { cdp.socket.send(JSON.stringify({id:1_000_000,method:"Browser.close"})); } catch {}
        cdp.socket.close();
    }
    if(browser && browser.exitCode===null) browser.kill();
    await stopHost();
}
