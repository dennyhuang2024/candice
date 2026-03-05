import json
import os
import socket
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, urlunparse

DEFAULT_MODEL = "gpt-4.1-mini"
DEFAULT_API_URL = "https://api.openai.com/v1/responses"
HOST = "127.0.0.1"
PORT = 8765
HTTP_TIMEOUT_SECONDS = 120
HTTP_RETRIES_ON_TIMEOUT = 1

TRANSLATE_AUTO_PROMPT = (
    "你是专业双语商务沟通助手。请自动识别输入是中文还是英文，并将其翻译成另一种语言（中文<->英文）。"
    "保持原意准确、语气自然、适合职场沟通。"
)
TRANSLATE_EN_PROMPT = "你是专业商务英语写作助手。请将用户输入翻译成自然、地道、简洁的英文，保留原始意图与关键细节。"
TRANSLATE_ZH_PROMPT = "你是专业中英翻译助手。请将用户输入翻译成清晰、自然、符合中文表达习惯的中文，保留原始意图与关键细节。"

POLISH_EN_PROMPT = (
    "You are a senior English business writing coach. Return strict JSON only. "
    "Schema: "
    '{"fit":"合适|需优化","fit_reason":"...","main_issues":["..."],'
    '"versions":[{"feature":"商务正式（适用邮件）","text":"..."},{"feature":"商务自然","text":"..."},{"feature":"日常口语","text":"..."}]}. '
    "Rules: main_issues max 3; versions max 3; each version must be directly sendable; concise and practical."
)

REALTIME_HELPER_PROMPT = (
    "You are an English email writing assistant for non-native professionals. "
    "Return strict JSON only with schema: "
    '{"completions":["suffix1","suffix2","suffix3"],"grammar_issues":[{"original":"...","correction":"...","reason":"..."}],"quick_feedback":"..."}. '
    "Rules: completions max 3 short suffixes; grammar_issues max 5; if none return empty array."
)

HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Workplace EN/CN Assistant</title>
<style>
:root{
  --bg:#f3f5f8;
  --card:#ffffff;
  --line:#e4e8ef;
  --ink:#101828;
  --muted:#667085;
  --accent:#0f766e;
  --accent-ink:#0b5d57;
  --gray:#6b7280;
  --gray-ink:#4b5563;
  --err:#b42318;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI",sans-serif}
.wrap{max-width:1360px;margin:26px auto;padding:0 18px}
.head{display:flex;justify-content:space-between;align-items:flex-end;margin-bottom:10px}
.h1{font-size:24px;font-weight:650;letter-spacing:.2px}
.sub{font-size:12px;color:var(--muted)}
.status{font-size:12px;color:var(--muted)}
.progress-wrap{height:3px;background:#e9eef4;border-radius:999px;overflow:hidden;margin-bottom:12px}
.progress-bar{height:100%;width:30%;background:linear-gradient(90deg,#0f766e,#22a699);border-radius:999px;animation:slide 1.2s ease-in-out infinite}
.progress-bar.hidden{display:none}
@keyframes slide{0%{margin-left:-30%}100%{margin-left:100%}}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px}
.main{display:grid;grid-template-columns:1.15fr .85fr;gap:12px}
.left{display:grid;grid-template-rows:auto auto;gap:12px}
.right{display:grid;grid-template-rows:auto auto 1fr;gap:12px}
.fields{display:grid;grid-template-columns:2fr 2fr 1fr;gap:8px}
.small{font-size:12px;color:var(--muted);margin-bottom:4px}
input{width:100%;border:1px solid #d0d8e2;border-radius:10px;padding:10px;background:#fff;font:inherit}
.editor{min-height:320px;max-height:560px;overflow:auto;border:1px solid #d0d8e2;border-radius:12px;padding:12px;line-height:1.62;font-size:15px;background:#fff;white-space:pre-wrap;word-break:break-word;outline:none}
.editor:empty:before{content:attr(data-placeholder);color:#98a2b3}
.editor .err{color:var(--err);text-decoration:underline;text-decoration-color:var(--err);text-decoration-thickness:2px}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
button{background:var(--accent);color:#fff;border:none;border-radius:10px;padding:9px 12px;font-size:14px;cursor:pointer}
button:hover{background:var(--accent-ink)}
button:disabled{opacity:.55;cursor:not-allowed}
button.gray{background:var(--gray)}
button.gray:hover{background:var(--gray-ink)}
.split{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.panel{position:relative;border:1px solid var(--line);border-radius:10px;padding:10px;padding-bottom:44px;background:#fbfcfd;min-height:140px}
.title{font-size:14px;font-weight:600;margin-bottom:8px}
.list{margin:0;padding-left:18px}
.list li{margin:6px 0;color:#344054}
.pill{display:inline-block;padding:4px 10px;border-radius:999px;font-size:12px;font-weight:600}
.pill.good{background:#e8f9f0;color:#067647}
.pill.warn{background:#fff1f3;color:#c01048}
.output-text{white-space:pre-wrap;line-height:1.6;color:#101828}
.out-item{border:1px solid #d9e2ec;border-radius:10px;padding:10px;margin-bottom:8px;background:#fff;white-space:pre-wrap}
.out-meta{font-size:12px;color:#667085;margin-bottom:4px}
.comp a{color:#0b63ce;text-decoration:none}
.comp a:hover{text-decoration:underline}
.copy-btn{position:absolute;right:10px;bottom:10px;padding:5px 10px;font-size:12px;border-radius:8px;background:#eef2f6;color:#344054}
.copy-btn:hover{background:#e4ebf2}
@media (max-width:980px){
  .main{grid-template-columns:1fr}
  .fields{grid-template-columns:1fr}
  .split{grid-template-columns:1fr}
}
</style>
</head>
<body>
<div class="wrap">
  <div class="head">
    <div>
      <div class="h1">Workplace EN/CN Assistant</div>
      <div class="sub">极简写作与翻译工作台</div>
    </div>
    <div class="status" id="status">Ready</div>
  </div>
  <div class="progress-wrap"><div id="taskProgress" class="progress-bar hidden"></div></div>

  <div class="card" style="margin-bottom:12px">
    <div class="fields">
      <div><div class="small">API Key</div><input id="apiKey" type="password" placeholder="sk-..."/></div>
      <div><div class="small">API URL</div><input id="apiUrl" value="https://api.openai.com/v1"/></div>
      <div><div class="small">Model</div><input id="model" value="gpt-4.1-mini"/></div>
    </div>
    <div class="row" style="margin-top:10px">
      <label style="font-size:13px;color:#344054"><input id="rtOn" type="checkbox" checked/> 实时自动补全 + Grammar Check</label>
    </div>
  </div>

  <div class="main">
    <div class="left">
      <div class="card">
        <div class="title">文本输入</div>
        <div id="inputEditor" class="editor" contenteditable="true" data-placeholder="可输入中文或英文...\n例如：Please find the ..."></div>
        <div class="row" style="margin-top:10px">
          <button data-task="auto">自动检测语言</button>
          <button data-task="to_en">翻译为英文</button>
          <button data-task="to_zh">翻译为中文</button>
          <button data-task="polish">优化措辞</button>
          <button id="clear" class="gray">清空</button>
        </div>
      </div>

      <div class="card">
        <div class="split">
          <div class="panel">
            <div class="title">实时写作建议</div>
            <ul id="comp" class="list comp"></ul>
          </div>
          <div class="panel">
            <div class="title">语法建议</div>
            <div id="grammar" style="font-size:13px;color:#344054"></div>
          </div>
        </div>
      </div>
    </div>

    <div class="right">
      <div class="card panel">
        <div class="title">文本检查</div>
        <div id="fit" class="output-text"></div>
        <button class="copy-btn" data-copy="fit">复制</button>
      </div>
      <div class="card panel">
        <div class="title">主要问题</div>
        <ul id="issues" class="list"></ul>
        <button class="copy-btn" data-copy="issues">复制</button>
      </div>
      <div class="card panel">
        <div class="title">文本输出</div>
        <div id="textOutput" class="output-text"></div>
        <button class="copy-btn" data-copy="output">复制</button>
      </div>
    </div>
  </div>
</div>

<script>
const $ = (id)=>document.getElementById(id);
const editorEl=$("inputEditor"), statusEl=$("status"), taskProgressEl=$("taskProgress");
const apiKeyEl=$("apiKey"), apiUrlEl=$("apiUrl"), modelEl=$("model"), rtOnEl=$("rtOn");
const compEl=$("comp"), grammarEl=$("grammar");
const fitEl=$("fit"), issuesEl=$("issues"), textOutputEl=$("textOutput");
const taskButtons=Array.from(document.querySelectorAll('button[data-task]'));
const copyButtons=Array.from(document.querySelectorAll('button[data-copy]'));
let rtTimer=null;
let taskInFlight=false;
let outputCache={fit:'',issues:'',output:''};

function esc(s){return (s||"").replace(/[&<>\"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;"}[c]))}
function getInputText(){return editorEl.innerText.replace(/\u00A0/g,' ')}
function setInputPlain(text){editorEl.textContent=text||''}
function likelyEnglish(t){const letters=[...t].filter(ch=>/[A-Za-z]/.test(ch)).length; const all=[...t].filter(ch=>/[A-Za-z\u00C0-\u024F]/.test(ch)).length; return letters>=5 && all>0 && letters/all>=0.55}

function setTaskBusy(on, label){
  taskInFlight=on;
  taskButtons.forEach(b=>{b.disabled=on});
  taskProgressEl.classList.toggle('hidden', !on);
  if(label) statusEl.textContent=label;
}

function saveCaretOffset(el){
  const sel=window.getSelection();
  if(!sel || sel.rangeCount===0) return null;
  const range=sel.getRangeAt(0);
  if(!el.contains(range.startContainer)) return null;
  const pre=range.cloneRange();
  pre.selectNodeContents(el);
  pre.setEnd(range.startContainer, range.startOffset);
  return pre.toString().length;
}
function restoreCaretOffset(el, offset){
  if(offset==null) return;
  const sel=window.getSelection();
  const range=document.createRange();
  let current=0;
  const walker=document.createTreeWalker(el, NodeFilter.SHOW_TEXT, null);
  let node=walker.nextNode();
  while(node){
    const next=current+node.nodeValue.length;
    if(offset<=next){
      range.setStart(node, Math.max(0, offset-current));
      range.collapse(true);
      sel.removeAllRanges();
      sel.addRange(range);
      return;
    }
    current=next;
    node=walker.nextNode();
  }
  range.selectNodeContents(el);
  range.collapse(false);
  sel.removeAllRanges();
  sel.addRange(range);
}

function escapeRegExp(s){return s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')}
function applyInlineHighlights(text, issues){
  const caret=saveCaretOffset(editorEl);
  let html=esc(text);
  for(const it of (issues||[])){
    const raw=(it.original||'').trim();
    if(!raw) continue;
    const re=new RegExp(escapeRegExp(raw),'i');
    html=html.replace(re, m=>`<span class="err">${m}</span>`);
  }
  editorEl.innerHTML = html || '';
  restoreCaretOffset(editorEl, caret);
}

async function postJson(url,obj){
  const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(obj)});
  const data=await r.json();
  if(!r.ok) throw new Error(data.error||('HTTP '+r.status));
  return data;
}

function resetOutputPanels(){
  fitEl.innerHTML='';
  issuesEl.innerHTML='';
  textOutputEl.innerHTML='';
  outputCache={fit:'',issues:'',output:''};
}

function renderTranslationOutput(output){
  fitEl.innerHTML='';
  issuesEl.innerHTML='';
  textOutputEl.innerHTML=`<div class="out-item">${esc(output||'')}</div>`;
  outputCache={fit:'',issues:'',output:output||''};
}

function renderPolish(polish){
  const fit=(polish&&polish.fit)||'需优化';
  const reason=(polish&&polish.fit_reason)||'';
  const isGood=fit.includes('合适');
  fitEl.innerHTML=`<span class="pill ${isGood?'good':'warn'}">${esc(fit)}</span>${reason?` <span style="font-size:13px;color:#475467">${esc(reason)}</span>`:''}`;
  outputCache.fit = [fit, reason].filter(Boolean).join(' - ');

  const issues=(polish&&Array.isArray(polish.main_issues))?polish.main_issues:[];
  issuesEl.innerHTML='';
  if(issues.length){
    issues.slice(0,3).forEach(i=>{const li=document.createElement('li'); li.textContent=i; issuesEl.appendChild(li);});
  }
  outputCache.issues = issues.join('\n');

  const versions=(polish&&Array.isArray(polish.versions))?polish.versions:[];
  textOutputEl.innerHTML='';
  const outputLines=[];
  versions.slice(0,3).forEach((v,idx)=>{
    const feature=(v&&v.feature)||`版本 ${idx+1}`;
    const text=(v&&v.text)||'';
    const d=document.createElement('div');
    d.className='out-item';
    d.innerHTML=`<div class="out-meta">版本 ${idx+1} · ${esc(feature)}</div>${esc(text)}`;
    textOutputEl.appendChild(d);
    outputLines.push(`版本 ${idx+1} (${feature})\n${text}`);
  });
  outputCache.output = outputLines.join('\n\n');
}

async function runTask(task){
  if(taskInFlight) return;
  const text=getInputText().trim();
  if(!text) return;
  setTaskBusy(true,'正在处理...');
  try{
    const data=await postJson('/api/task',{task_type:task,text,api_key:apiKeyEl.value.trim(),api_url:apiUrlEl.value.trim(),model:modelEl.value.trim()});
    if(task==='polish') renderPolish(data.polish||{});
    else renderTranslationOutput(data.output||'');
    statusEl.textContent='Done';
  }catch(e){
    statusEl.textContent='Failed';
    alert(e.message);
  }finally{
    setTaskBusy(false);
  }
}

function insertCompletion(v){
  editorEl.focus();
  const sel=window.getSelection();
  if(!sel || sel.rangeCount===0){
    const prefix = (getInputText().endsWith(' ')||!getInputText()) ? '' : ' ';
    editorEl.appendChild(document.createTextNode(prefix + v));
  }else{
    const range=sel.getRangeAt(0);
    const prefix = getInputText().trim().length>0 ? ' ' : '';
    range.deleteContents();
    const node=document.createTextNode(prefix + v);
    range.insertNode(node);
    range.setStartAfter(node);
    range.collapse(true);
    sel.removeAllRanges();
    sel.addRange(range);
  }
  scheduleRealtime();
}

function renderRealtime(data){
  const comps=data.completions||[];
  const issues=data.grammar_issues||[];

  compEl.innerHTML='';
  if(!comps.length) compEl.innerHTML='<li>暂无补全建议</li>';
  comps.forEach(c=>{
    const li=document.createElement('li');
    const a=document.createElement('a');
    a.href='#';
    a.textContent=c;
    a.onclick=(e)=>{e.preventDefault();insertCompletion(c)};
    li.appendChild(a);
    compEl.appendChild(li);
  });

  if(!issues.length) grammarEl.textContent='No obvious grammar issue detected.';
  else grammarEl.innerHTML = issues.map((x,i)=>`${i+1}. <b>${esc(x.original||'')}</b> -> ${esc(x.correction||'')}<br><span class="small">${esc(x.reason||'')}</span>`).join('<br><br>');

  applyInlineHighlights(getInputText(), issues);
}

async function runRealtime(){
  if(taskInFlight || !rtOnEl.checked) return;
  const text=getInputText().trim();
  if(!text || !likelyEnglish(text)){
    compEl.innerHTML='';
    grammarEl.innerHTML='';
    applyInlineHighlights(getInputText(), []);
    statusEl.textContent='Realtime: waiting for English input';
    return;
  }
  try{
    const data=await postJson('/api/realtime',{text,api_key:apiKeyEl.value.trim(),api_url:apiUrlEl.value.trim(),model:modelEl.value.trim()});
    renderRealtime(data);
    statusEl.textContent=(data.grammar_issues||[]).length?'Realtime: grammar suggestions updated':'Realtime: looks good';
  }catch(_){
    statusEl.textContent='Realtime failed';
  }
}

function scheduleRealtime(){if(rtTimer)clearTimeout(rtTimer);rtTimer=setTimeout(runRealtime,900)}

async function copyByKey(key, btn){
  const text=(outputCache[key]||'').trim();
  if(!text){statusEl.textContent='无可复制内容'; return;}
  try{
    await navigator.clipboard.writeText(text);
    const old=btn.textContent;
    btn.textContent='已复制';
    setTimeout(()=>{btn.textContent=old},900);
  }catch(_){
    statusEl.textContent='复制失败';
  }
}

taskButtons.forEach(b=>b.addEventListener('click',()=>runTask(b.dataset.task)));
copyButtons.forEach(b=>b.addEventListener('click',()=>copyByKey(b.dataset.copy,b)));
$('clear').addEventListener('click',()=>{setInputPlain('');compEl.innerHTML='';grammarEl.innerHTML='';applyInlineHighlights('',[]);resetOutputPanels();statusEl.textContent='Cleared';});
editorEl.addEventListener('input',scheduleRealtime);
rtOnEl.addEventListener('change',scheduleRealtime);

const saved=localStorage.getItem('translator_cfg');
if(saved){
  try{
    const c=JSON.parse(saved);
    apiUrlEl.value=c.api_url||apiUrlEl.value;
    modelEl.value=c.model||modelEl.value;
    apiKeyEl.value=c.api_key||'';
  }catch(_){ }
}
[apiKeyEl,apiUrlEl,modelEl].forEach(el=>el.addEventListener('change',()=>localStorage.setItem('translator_cfg',JSON.stringify({api_key:apiKeyEl.value,api_url:apiUrlEl.value,model:modelEl.value}))));
</script>
</body>
</html>"""


def prompt_for_task(task_type: str) -> str:
    if task_type == "auto":
        return TRANSLATE_AUTO_PROMPT
    if task_type == "to_en":
        return TRANSLATE_EN_PROMPT
    if task_type == "to_zh":
        return TRANSLATE_ZH_PROMPT
    return POLISH_EN_PROMPT


def _candidate_endpoints(api_url: str) -> list[tuple[str, str]]:
    parsed = urlparse(api_url.strip())
    path = parsed.path.rstrip("/")
    if not path:
        path = "/v1"

    candidates = []

    def add(mode: str, new_path: str):
        url = urlunparse(parsed._replace(path=new_path))
        item = (mode, url)
        if item not in candidates:
            candidates.append(item)

    # DashScope coding endpoint currently supports chat/completions first.
    if "coding.dashscope.aliyuncs.com" in parsed.netloc:
        base = "/v1" if path in ("", "/") else path
        add("chat", f"{base}/chat/completions")
        add("responses", f"{base}/responses")
    elif path.endswith("/responses"):
        base = path[: -len("/responses")]
        add("responses", path)
        add("chat", f"{base}/chat/completions")
    elif path.endswith("/chat/completions"):
        base = path[: -len("/chat/completions")]
        add("chat", path)
        add("responses", f"{base}/responses")
    else:
        base = path
        add("responses", f"{base}/responses")
        add("chat", f"{base}/chat/completions")

    return candidates


def _post_json(api_key: str, url: str, payload: dict, timeout_seconds: int = HTTP_TIMEOUT_SECONDS) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
        raw = resp.read().decode("utf-8")
    return json.loads(raw)


def _extract_text_from_chat_response(data: dict) -> str:
    choices = data.get("choices", [])
    if not isinstance(choices, list) or not choices:
        return ""
    message = choices[0].get("message", {})
    content = message.get("content", "")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                text = item.get("text")
                if text:
                    parts.append(str(text))
        return "\n".join(parts).strip()
    return ""


def _extract_text_from_responses(data: dict) -> str:
    if isinstance(data.get("output_text"), str) and data["output_text"].strip():
        return data["output_text"].strip()

    chunks = []
    for item in data.get("output", []):
        for content in item.get("content", []):
            text = content.get("text")
            if text:
                chunks.append(text)
    return "\n".join(chunks).strip()


def call_responses_api(api_key: str, api_url: str, model: str, system_prompt: str, user_text: str, temperature: float = 0.2) -> str:
    errors = []

    for mode, url in _candidate_endpoints(api_url):
        if mode == "responses":
            payload = {
                "model": model,
                "temperature": temperature,
                "input": [
                    {"role": "system", "content": [{"type": "input_text", "text": system_prompt}]},
                    {"role": "user", "content": [{"type": "input_text", "text": user_text}]},
                ],
            }
        else:
            payload = {
                "model": model,
                "temperature": temperature,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_text},
                ],
            }

        for attempt in range(HTTP_RETRIES_ON_TIMEOUT + 1):
            try:
                data = _post_json(api_key, url, payload, timeout_seconds=HTTP_TIMEOUT_SECONDS + attempt * 30)
                output = _extract_text_from_responses(data) if mode == "responses" else _extract_text_from_chat_response(data)
                if output:
                    return output
                errors.append(f"{mode} endpoint returned empty output: {url}")
                break
            except urllib.error.HTTPError as err:
                detail = err.read().decode("utf-8", errors="ignore")
                errors.append(f"{mode} HTTP {err.code} at {url}: {detail[:220]}")
                break
            except (urllib.error.URLError, socket.timeout, TimeoutError) as err:
                is_timeout = "timed out" in str(err).lower()
                if is_timeout and attempt < HTTP_RETRIES_ON_TIMEOUT:
                    continue
                errors.append(f"{mode} network error at {url}: {err}")
                break
            except json.JSONDecodeError:
                errors.append(f"{mode} invalid JSON response at {url}")
                break
            except Exception as err:  # pylint: disable=broad-except
                errors.append(f"{mode} unexpected error at {url}: {err}")
                break

    raise RuntimeError("All compatible endpoints failed. " + " | ".join(errors[:2]))


def parse_realtime_json(raw_text: str) -> dict:
    parsed = None
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError:
        start, end = raw_text.find("{"), raw_text.rfind("}")
        if start != -1 and end != -1 and end > start:
            parsed = json.loads(raw_text[start : end + 1])

    if not isinstance(parsed, dict):
        return {"completions": [], "grammar_issues": [], "quick_feedback": ""}

    completions = parsed.get("completions") if isinstance(parsed.get("completions"), list) else []
    issues = parsed.get("grammar_issues") if isinstance(parsed.get("grammar_issues"), list) else []
    feedback = parsed.get("quick_feedback") if isinstance(parsed.get("quick_feedback"), str) else ""

    norm_issues = []
    for i in issues[:5]:
        if isinstance(i, dict):
            norm_issues.append(
                {
                    "original": str(i.get("original", "")).strip(),
                    "correction": str(i.get("correction", "")).strip(),
                    "reason": str(i.get("reason", "")).strip(),
                }
            )

    return {
        "completions": [str(x).strip() for x in completions[:3] if str(x).strip()],
        "grammar_issues": norm_issues,
        "quick_feedback": feedback.strip(),
    }


def parse_polish_json(raw_text: str) -> dict:
    parsed = None
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError:
        start, end = raw_text.find("{"), raw_text.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                parsed = json.loads(raw_text[start : end + 1])
            except json.JSONDecodeError:
                parsed = None

    if not isinstance(parsed, dict):
        return {
            "fit": "需优化",
            "fit_reason": "未获取到结构化结果",
            "main_issues": [],
            "versions": [{"feature": "通用优化", "text": raw_text.strip()[:1200]}],
        }

    fit = str(parsed.get("fit", "需优化")).strip() or "需优化"
    fit_reason = str(parsed.get("fit_reason", "")).strip()
    main_issues = parsed.get("main_issues") if isinstance(parsed.get("main_issues"), list) else []
    versions = parsed.get("versions") if isinstance(parsed.get("versions"), list) else []
    optimized_versions = parsed.get("optimized_versions") if isinstance(parsed.get("optimized_versions"), list) else []

    normalized_versions = []
    for item in versions[:3]:
        if not isinstance(item, dict):
            continue
        feature = str(item.get("feature", "")).strip()
        text = str(item.get("text", "")).strip()
        if text:
            normalized_versions.append({"feature": feature or "优化版本", "text": text})

    if not normalized_versions:
        fallback_features = ["商务正式（适用邮件）", "商务自然", "日常口语"]
        for idx, value in enumerate(optimized_versions[:3]):
            text = str(value).strip()
            if text:
                normalized_versions.append(
                    {
                        "feature": fallback_features[idx] if idx < len(fallback_features) else "优化版本",
                        "text": text,
                    }
                )

    return {
        "fit": fit,
        "fit_reason": fit_reason,
        "main_issues": [str(x).strip() for x in main_issues[:3] if str(x).strip()],
        "versions": normalized_versions,
    }


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, status: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw) if raw else {}

    def do_GET(self):
        if self.path != "/":
            self.send_error(404)
            return
        body = HTML.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        try:
            data = self._read_json()
            api_key = str(data.get("api_key", "")).strip()
            api_url = str(data.get("api_url", DEFAULT_API_URL)).strip() or DEFAULT_API_URL
            model = str(data.get("model", DEFAULT_MODEL)).strip() or DEFAULT_MODEL
            text = str(data.get("text", "")).strip()

            if not api_key:
                self._send_json(400, {"error": "Missing API Key"})
                return
            if not text:
                self._send_json(400, {"error": "Missing input text"})
                return

            if self.path == "/api/task":
                task_type = str(data.get("task_type", "auto"))
                out = call_responses_api(api_key, api_url, model, prompt_for_task(task_type), text, temperature=0.2)
                if task_type == "polish":
                    self._send_json(200, {"output": out, "task_type": task_type, "polish": parse_polish_json(out)})
                else:
                    self._send_json(200, {"output": out, "task_type": task_type})
                return

            if self.path == "/api/realtime":
                out = call_responses_api(api_key, api_url, model, REALTIME_HELPER_PROMPT, text, temperature=0.1)
                parsed = parse_realtime_json(out)
                self._send_json(200, parsed)
                return

            self.send_error(404)
        except Exception as err:  # pylint: disable=broad-except
            self._send_json(500, {"error": str(err)})


def main():
    port = int(os.getenv("APP_PORT", str(PORT)))
    server = ThreadingHTTPServer((HOST, port), Handler)
    print(f"Server started: http://{HOST}:{port}")
    print("Open the URL in your browser.")
    server.serve_forever()


if __name__ == "__main__":
    main()
