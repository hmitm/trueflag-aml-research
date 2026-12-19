// Optional offline Chromium interaction checks. Run with Node and a local browser executable.
"use strict";
const assert = require("node:assert/strict");
const path = require("node:path");
const os = require("node:os");
const fs = require("node:fs");
const {pathToFileURL} = require("node:url");
const {spawn} = require("node:child_process");
const {setTimeout: pause} = require("node:timers/promises");
const root = path.resolve(__dirname, "..");

async function browser(executable, test) {
  const scratch = fs.mkdtempSync(path.join(os.tmpdir(), "TrueFlag test "));
  const chrome = spawn(executable, ["--headless", "--remote-debugging-pipe", "--disable-gpu",
    "--disable-background-networking", "--no-first-run", "--disable-sync", "--disable-extensions",
    "--no-default-browser-check", "--user-data-dir=" + scratch],
    {stdio:["ignore", "ignore", "pipe", "pipe", "pipe"]});
  const waiting = new Map();
  const faults = [], requests = [];
  let seq = 0, rest = "", session, stderr = "";
  chrome.stderr.on("data", v => { stderr += v; });
  chrome.on("error", err => {stderr += err.message;});
  const exit = new Promise(resolve => chrome.on("close", () => {
    for (const job of waiting.values()) {
      clearTimeout(job.timer);
      job.reject(new Error("Browser closed. " + stderr.slice(-500)));
    }
    resolve();
  }));
  function call(method, params = {}, sessionId = session) {
    return new Promise((resolve, reject) => {
      const id = ++seq;
      const timer = setTimeout(() => reject(new Error("Timeout in " + method)), 12000);
      waiting.set(id, {resolve, reject, timer});
      chrome.stdio[3].write(JSON.stringify({id, method, params, sessionId}) + "\0");
    });
  }
  chrome.stdio[4].setEncoding("utf8");
  chrome.stdio[4].on("data", text => {
    const parts = (rest + text).split("\0");
    rest = parts.pop();
    for (const part of parts) {
      const {id, result, method, params, error} = JSON.parse(part);
      if (id) {
        const job = waiting.get(id);
        clearTimeout(job.timer);
        waiting.delete(id);
        if (error) job.reject(new Error(error.message));
        else job.resolve(result);
      } else if (method === "Runtime.exceptionThrown") {
        faults.push(params.exceptionDetails.exception?.description || "Page error");
      } else if (method === "Runtime.consoleAPICalled" && ["error","warning"].includes(params.type)) {
        faults.push("Console " + params.type);
      } else if (method === "Log.entryAdded" && ["error","warning"].includes(params.entry.level)) {
        faults.push(params.entry.text);
      } else if (method === "Network.requestWillBeSent") {
        requests.push(params.request.url);
      } else if (method === "Network.loadingFailed" || method === "Network.webSocketCreated") {
        faults.push(method);
      } else if (method === "Page.javascriptDialogOpening") {
        call("Page.handleJavaScriptDialog", {accept:true});
      }
    }
  });
  async function run(expression) {
    const r = await call("Runtime.evaluate", {expression, awaitPromise:true, returnByValue:true, userGesture:true});
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || "Evaluation failed");
    return r.result.value;
  }
  async function until(condition) {
    for (let i=0; i<100; i++) {
      if (await run(condition)) return;
      await pause(30);
    }
    throw new Error("Condition failed: " + condition + " " + faults.join(", "));
  }
  async function resize(width, height=900) {
    return call("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false});
  }
  async function open(file="ui/workspace.html") {
    await call("Page.navigate",{url:pathToFileURL(path.resolve(root,file)).href});
    await until('document.readyState==="complete" && Boolean(document.querySelector("main"))');
  }
  async function selectFile(file) {
    const {root:doc} = await call("DOM.getDocument");
    const {nodeId} = await call("DOM.querySelector",{nodeId:doc.nodeId,selector:"#local-file"});
    await call("DOM.setFileInputFiles",{nodeId,files:[file]});
  }
  try {
    console.log((await call("Browser.getVersion")).product);
    const {targetId} = await call("Target.createTarget",{url:"about:blank"});
    session = (await call("Target.attachToTarget",{targetId,flatten:true})).sessionId;
    for (const k of ["Page","Runtime","Network","Log"]) await call(k+".enable");
    await call("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
    await call("Browser.setDownloadBehavior",{behavior:"allow",downloadPath:scratch});
    await resize(1440);
    await test({run,call,until,open,resize,scratch,selectFile,root});
    assert.deepEqual(faults, []);
    assert.equal(requests.filter(url => !url.startsWith("file:") && !url.startsWith("blob:")).length,0);
    console.log("PASS no browser errors, console warnings, failed loads or external requests");
  } finally {
    if (chrome.exitCode === null) chrome.kill("SIGTERM");
    await exit;
    fs.rmSync(scratch,{recursive:true,force:true});
  }
}
module.exports = browser;

async function exercise({run,call,open,until,resize,scratch,selectFile,root}) {
  const eq = async (expr,expected) => assert.deepEqual(await run(expr),expected,expr);
  const check = expr => eq("Boolean("+expr+")",true);
  const click = selector => run('document.querySelector('+JSON.stringify(selector)+').click()');
  const set = (id,value,type="change") => run(`(() => {
    const el = document.getElementById(${JSON.stringify(id)});
    el.value = ${JSON.stringify(value)};
    el.dispatchEvent(new Event("${type}",{bubbles:true}));
  })()`);
  const search = value => set("search",value,"input");
  const note = value => set("review-note",value,"input");
  const find = async id => {
    await click('[data-filter="all"]');
    await search(id);
    await eq("selected",id);
  };
  const apply = async m => {
    await set("mode",m);
    await check('!$("pending-change").hidden && !$("run-batch").disabled');
    await click("#run-batch");
    await eq("activeRun().mode",m);
  };
  const output = async kind => {
    const dest = path.join(scratch,"TrueFlag_Review_Records_"+kind+".json");
    await click("#export");
    for(let i=0; i<60 && !fs.existsSync(dest); i++) await pause(50);
    const data = JSON.parse(fs.readFileSync(dest,"utf8"));
    assert.equal(data.source,kind);
    assert.equal(data.draftsIncluded,false);
    assert(!/contributions|csrNotes|technicalRowId|draft-only|totalSpend90d/.test(JSON.stringify(data)));
    return data;
  };

  await open();
  await until('document.querySelectorAll(".case-row").length === 25');
  await check('role==="analyst" && $("decision").hidden && $("mode-admin").hidden && $("export").hidden');
  await eq('counts()', {total:84,dismiss:45,retain:36,notProcessed:3});
  await check('CASE_INDEX.size===84 && $("case-header").innerText.includes(selected)');
  await click('[data-view="plan"]');
  await check('!$("plan-view").hidden && $("workspace-view").hidden && $("reset").hidden');
  await check('document.querySelectorAll("#study tbody tr").length===3');
  await click('[data-view="workspace"]');
  await check('!$("workspace-view").hidden && $("plan-view").hidden');
  await click('[data-filter="all"]');
  await set("queue-sort","source");
  await eq("visibleCases()[0].id","LAB-001");
  await eq("selected","LAB-002");
  await click("#page-next");
  await eq("selected","LAB-026");
  await click("#page-next");
  await click("#page-next");
  await check('document.querySelectorAll(".case-row").length===9 && $("page-next").disabled');
  await click("#page-prev");
  await eq("selected","LAB-051");
  await click('[data-case="LAB-055"]');
  await eq("selected","LAB-055");
  await set("queue-sort","score");
  await check('visibleCases().every((c,i,a)=>!i || (c.score??-1)<=(a[i-1].score??-1))');
  await set("queue-sort","priority");
  await check('visibleCases()[0].kyc>=3 && visibleCases().at(-1).kyc<3');
  await click('[data-filter="dismiss"]');
  await eq("visibleCases().length",45);
  await search("lab-002");
  await check('!selected && !$("search-hint").hidden');
  await click("#search-all-cases");
  await eq("selected","LAB-002");
  await search("zzz");
  await check('!selected && !$("empty-selection").hidden');
  await click('[data-filter="retain"]');
  await eq("visibleCases().length",36);
  await set("role","admin");
  await check('!$("decision").hidden && !$("export").hidden && !$("mode-admin").hidden');
  await click('[data-view="plan"]');
  for (const [policy,expected] of [["Efficiency",["76.65%","92.20%","92.86%"]],
                                   ["Balanced",["74.90%","97.56%","100.00%"]],
                                   ["Coverage",["63.50%","97.56%","100.00%"]]]) {
    await set("study-mode",policy);
    await eq('Array.from(document.querySelectorAll("#study .evaluation-value"),n=>n.textContent)',expected);
    await eq('activeRun().mode',"balanced");
  }
  for (const id of ["metric-info","overall-info","priority-info"]) {
    await click("#"+id);
    await check('!$("toast").hidden && $("toast").textContent.length>20');
  }
  await click('[data-view="workspace"]');
  console.log("PASS all historical metric cards, information buttons and independence from queue mode");
  await run('$("export").focus()');
  await check('!$("field-tooltip").hidden');
  console.log("PASS offline startup, roles, views, queue selection, search, filter, sort, pagination and tooltips");

  await eq(`(async()=>{
    await Batch.verify(DEMO_BATCH);
    let scored=0;
    for(const c of CASES){
      const factors=explanationFactors(c);
      if(c.score===null){if(factors!==null)return false;continue;}
      scored++;
      if(factors.all.length!==27 || Math.abs(LOCAL_EXPLANATIONS.metadata.base_score+
        factors.all.reduce((a,b)=>a+b.value,0)-c.score)>1e-8)return false;
    }
    return scored===81;
  })()`,true);
  await find("LAB-002");
  await click(".xai-details summary");
  await check('document.querySelectorAll(".xai-table tbody tr").length===27 && document.querySelector(".xai-up") && document.querySelector(".xai-down")');
  await check(`DEMO_BATCH.fields.every(field=>{
    const b=document.querySelector('.xai-table [data-source-field="'+field+'"]');
    b.click();
    const tr=document.getElementById('field-'+field);
    const focused=tr===document.activeElement && tr.offsetHeight>0;
    tr.querySelector('button').focus();
    return focused && !$("field-tooltip").hidden && $("field-tooltip").textContent.length>0;
  })`);
  await click("#tab-regulation");
  await set("guide-question","2");
  await click(".guide .cite");
  await eq("document.activeElement.id","field-kycRiskScore");
  await click("#tab-activity");
  await run('$("tab-activity").dispatchEvent(new KeyboardEvent("keydown",{key:"Home"}))');
  await eq("tab","notes");
  await find("LAB-001");
  await check('document.querySelector("#field-income").textContent.includes("Not available") && document.querySelector(".source-note-empty")');
  await click(".overview-fact .cite");
  await check('document.querySelector(".structured-evidence").open');
  await click(".raw-evidence summary");
  await check('document.querySelectorAll(".raw-evidence tbody tr").length===28');
  console.log("PASS TreeSHAP reconstruction, 27 evidence links and definitions, tabs, guide, optional values and raw display");

  const limits = {balanced:0.16040515630453706, coverage:0.16040515630453706, efficiency:0.19088491043724937};
  const previous = n => {
    const data=new Float64Array([n]);
    new BigUint64Array(data.buffer)[0]--;
    return data[0];
  };
  for(const [mode,t] of Object.entries(limits)){
    await eq('MODES.'+mode+'.threshold',t);
    for(const k of [0,2,3,6]) {
      for(const s of [0,previous(t),t,1]){
        await eq(`resultFor({scoreStatus:"available",score:${s},kyc:${k}},"${mode}").decision`,
          s>=t || (mode==="coverage" && k>=3) ? "retain":"dismiss");
      }
    }
    await check(`[NaN,Infinity,-Infinity,-1,1.1,true,null,undefined,"", "0"].every(score =>
      resultFor({scoreStatus:"available",score,kyc:4},"${mode}").decision===null)`);
    await check(`[NaN,Infinity,-1,7,1.5,true,null,undefined,"","3"].every(kyc =>
      resultFor({scoreStatus:"available",score:1,kyc},"${mode}").decision===null)`);
  }
  await find("LAB-004");
  await apply("coverage");
  await check('result(selected).policyOverride && document.querySelector(".xai-policy-note")');
  await click(".case-policy-comparison summary");
  await eq('document.querySelectorAll(".case-policy-comparison li").length',3);
  await click('[data-filter="pending"]');
  await check('visibleCases().length===3 && result(selected).decision===null && caseById(selected).kyc>=3');
  await check('document.querySelector(".local-explanation").textContent.includes("Manual review")');
  await apply("balanced");
  console.log("PASS ties and adjacent lower floats for all modes, missing and invalid inputs, KYC boundary and Coverage override");

  await find("LAB-083");
  await click("#go-to-review");
  await set("outcome","complete");
  await click("#review-form button[type=submit]");
  await check('latestReview(selected)===null && document.activeElement.id==="sar-disposition"');
  await set("sar-disposition","close");
  await note("First assessment");
  await call("Page.reload");
  await until('typeof role!=="undefined" && role==="analyst"');
  await find("LAB-083");
  await check('$("review-note").value==="First assessment" && $("sar-disposition").value==="close"');
  await click("#review-form button[type=submit]");
  await eq('workState(selected).kind',"complete");
  await set("filter","completed");
  await eq('visibleCases().length',1);
  await set("filter","all");
  await set("role","admin");
  await apply("efficiency");
  await eq('workState(selected).kind',"recheck");
  await click("#reopen-for-review");
  await check('workState(selected).kind==="continue" && result(selected).decision==="dismiss"');
  await find("LAB-083");
  await set("outcome","complete");
  await set("sar-disposition","recommend");
  await note("Second assessment");
  await click("#review-form button[type=submit]");
  await click("#tab-activity");
  await check('state.reviews[selected].length===3 && $("case-content").innerText.includes("First assessment") && $("case-content").innerText.includes("Second assessment")');
  await note("draft-only");
  await apply("balanced");
  await check('!$("review-changed").hidden && $("review-note").value==="draft-only"');
  const demo = await output("demo");
  assert.equal(demo.runs.at(-1).routes.length,84);
  assert.equal(demo.reviews["LAB-083"].at(-1).disposition,"recommend");
  assert.equal(demo.reviews["LAB-083"][0].disposition,"close");
  console.log("PASS review validation, draft reload, amendments, recheck, reopening, activity and downloaded review JSON");


  const localFile = path.join(root,"examples","local_batch.json");
  const example = JSON.parse(fs.readFileSync(localFile,"utf8"));
  const stored = await run('localStorage.getItem(KEY)');
  await click("#open-session");
  const bad = path.join(scratch,"invalid.json");
  const errors = [
    [x => delete x.schema, "Missing"],
    [x => x.cases.push(x.cases[0]), "repeated ID"],
    [x => x.cases[0].id="bad id", "ID"],
    [x => x.cases[0].values.SAR=1, "unexpected fields"],
    [x => delete x.cases[0].values.income, "Missing"],
    [x => x.cases[0].values.kycRiskScore=3.1, "Invalid kycRiskScore"],
    [x => x.cases[0].values.kycRiskScore=7, "Invalid kycRiskScore"],
    [x => x.cases[0].values.income="unknown", "Invalid income"],
    [x => x.cases[0].values.indOwnsHome=true, "Invalid indOwnsHome"],
    [x => x.cases[0].note={}, "short note"],
    [x => x.fields.reverse(), "27 original"],
    [x => x.encoded[0]="state_bad", "41-to-27"],
    [x => x.baseScore=-1, "reference score"],
    [x => x.cases[0].prediction.score=1.2, "prediction"],
    [x => x.cases[0].prediction.score="0.1", "prediction"],
    [x => x.cases[0].prediction.modelId="OTHER", "prediction"],
    [x => x.cases[0].prediction.caseId="OTHER", "prediction"],
    [x => x.cases[0].explanation.score=0, "Misaligned explanation"],
    [x => x.cases[0].explanation.caseId="OTHER", "Misaligned explanation"],
    [x => x.cases[0].explanation.modelId="OTHER", "Misaligned explanation"],
    [x => x.cases[0].explanation.contributions.pop(), "27 finite"],
    [x => x.cases[0].explanation.contributions[0]=null, "27 finite"],
    [x => x.cases[0].explanation.contributions[0]+=0.01, "reconstruction"],
    [x => x.cases[0].explanation.contributions.reverse(), "digest"],
    [x => x.cases[0].values.creditScore+=1, "digest"],
    [x => x.cases[0].prediction=null, "Misaligned explanation"],
    [x => x.cases=[], "between 1"],
    [() => {}, "Duplicate", '{"schema":"a","schema":"b"}'],
    [() => {}, "valid UTF-8 JSON", "invalid file"]
  ];
  for (const [edit,why,raw] of errors) {
    const copy = structuredClone(example);
    edit(copy);
    fs.writeFileSync(bad, raw || JSON.stringify(copy));
    await selectFile(bad);
    await click("#load-file");
    await until('!switching && !$("import-error").hidden');
    await check('$("import-error").textContent.includes('+JSON.stringify(why)+')');
    await check('!local && selected==="LAB-083" && $("session-dialog").open');
    await eq('localStorage.getItem(KEY)',stored);
  }
  console.log("PASS",errors.length,"malformed or misaligned local files rejected without changing the active session");

  async function load(file) {
    await selectFile(file);
    // Reopening before the previous close event arrives must keep the new selection.
    await run('$("session-dialog").dispatchEvent(new Event("close"))');
    await check('$("local-file").files.length===1');
    await click("#load-file");
    await until('local && !switching && !$("session-dialog").open');
  }
  await load(localFile);
  await check('role==="analyst" && counts().total===4 && !Object.keys(state.reviews).length');
  await set("role","admin");
  await find("LAB-083");
  await check('!$("review-note").value && document.querySelectorAll(".xai-table tbody tr").length===27');
  await note("Local assessment");
  await set("outcome","continue");
  await click("#review-form button[type=submit]");
  await note("local draft-only");
  await find("LAB-002");
  await check('result(selected).status==="processed" && $("decision").innerText.includes("No local explanation")');
  await find("LAB-014");
  await apply("coverage");
  await check('result(selected).decision===null && result(selected).status==="not_processed"');
  await find("LAB-004");
  await check('result(selected).policyOverride');
  await find("LAB-083");
  await eq('$("review-note").value',"local draft-only");
  const exported = await output("local");
  assert.equal(exported.runs[0].routes.length,4);
  assert.equal(exported.reviews["LAB-083"].length,1);
  assert.equal(exported.reviews["LAB-083"][0].note,"Local assessment");
  await eq('localStorage.getItem(KEY)',stored);

  // The note is display-only and cannot supply markup.
  const marked = path.join(scratch,"literal.json");
  example.cases[0].note="<b>Quoted text</b>";
  fs.writeFileSync(marked,JSON.stringify(example));
  await click("#open-session");
  await load(marked);
  await find("LAB-083");
  await check('!latestReview(selected) && document.querySelector(".source-note p").textContent==="<b>Quoted text</b>" && !document.querySelector(".source-note p b")');
  await set("role","admin");
  await click('[data-view="plan"]');
  await click("#reset");
  await check('local && counts().total===4 && role==="analyst"');
  await eq('localStorage.getItem(KEY)',stored);
  await click("#open-session");
  await click("#use-demo");
  await find("LAB-083");
  await check('!local && state.reviews[selected].length===3 && $("review-note").value==="draft-only"');
  await click("#open-session");
  await load(localFile);
  await call("Page.reload");
  await until('typeof local!=="undefined" && !local && counts().total===84');
  await check('!document.body.textContent.includes("Local assessment") && !localStorage.getItem(KEY).includes("Local assessment")');
  await set("role","admin");
  await click('[data-view="plan"]');
  await check('!$("reset").hidden && document.querySelectorAll("#run-history .tag").length>=4');
  await click("#reset");
  await check('role==="analyst" && state.runs.length===1 && activeRun().mode==="balanced" && Object.keys(state.reviews).length===0 && !Object.keys(state.drafts).length');
  console.log("PASS local batch loading, missing explanations, review export, reset, isolated drafts and same-ID sessions");

  const fit = async () => check('document.documentElement.scrollWidth===document.documentElement.clientWidth');
  for (const width of [320,375,520,768,900,1024,1280,1440]) {
    await resize(width,800);
    await set("role","analyst");
    await click('[data-filter="all"]');
    await click(".case-row");
    await fit();
    await set("role","admin");
    await apply("coverage");
    await find("LAB-004");
    await click(".xai-details summary");
    await click(".structured-evidence summary");
    await click(".additional-evidence summary");
    await click(".raw-evidence summary");
    await fit();
    await click(".xai-source-link");
    await check('document.activeElement.id.startsWith("field-")');
    await click("#tab-regulation");
    await fit();
    await click("#tab-activity");
    await fit();
    await click("#open-session");
    await check('$("session-dialog").scrollWidth<=$("session-dialog").clientWidth');
    await click("#close-session");
    await click('[data-view="plan"]');
    await run('document.querySelectorAll("#plan-view details").forEach(e=>e.open=true)');
    await fit();
    await click("#reset");
    await check('role==="analyst" && activeRun().mode==="balanced"');
    console.log("PASS workspace, calculation, evidence, guide, activity, dialog, system details and reset at",width);
  }

  await open("ui/policy_demo.html");
  for (const width of [320,1280]) {
    await resize(width);
    await set("example","Between thresholds");
    for(const [mode,t] of Object.entries(limits)) {
      const title = mode[0].toUpperCase()+mode.slice(1);
      await click('[data-mode="'+title+'"]');
      for (const k of ["2","3"]) {
        await set("kyc",k,"input");
        for (const s of [previous(t), t]) {
          await set("score",String(s),"input");
          await eq('document.getElementById("outcome").textContent',
            s>=t || (mode==="coverage" && k==="3") ? "Retain human review":"Dismiss");
        }
      }
      for (const s of ["", "NaN", "-1","1.01","1e999"]) {
        await set("score",s,"input");
        await eq('document.getElementById("outcome").textContent',"Not processed");
      }
      await click("#reset");
      await eq('document.getElementById("score").value',"0.17");
      await fit();
    }
  }
  console.log("PASS supplementary simulator boundaries, invalid inputs and resets at 320 and 1280");
}

if (require.main === module) {
  if (!process.argv[2]) throw new Error("Pass a Chromium executable as the first argument.");
  browser(process.argv[2],exercise).catch(err => {console.error(err);process.exitCode=1;});
}
