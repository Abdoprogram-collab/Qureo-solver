# -*- coding: utf-8 -*-
import html, json, os, re, shutil, subprocess, threading, time, traceback
import urllib.request, urllib.parse

import telebot
from telebot import types
import google.generativeai as genai
import requests

try:
    from selenium import webdriver
    from selenium.webdriver.chrome.service import Service
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
    SELENIUM_OK = True
except ImportError:
    SELENIUM_OK = False

# ============================================================
TOKEN = "9052387133:AAGMhDF6wfcv8VOujeSsu354M2m5U82DFeA"
OWNER_ID = 5816094514
EXTRA_ADMIN = 0
ADMIN_ID = OWNER_ID

CHANNEL_USERNAME = "@BOTQUREO"
GROUP_USERNAME = "@QUREOBOT01GROUP"

DEV_USERNAME = "https://t.me/Abdokhalil09"
DEV_HANDLE = "@Abdokhalil09"
WHATSAPP_URL = "https://wa.me/201287058193"

SPRIX_URL = "https://egy.app.spx-learning-square.com/login"
QUREO_URL = "https://qureo.education/"
DB_FILE = "database.json"
FREE_TRIAL = 5
PROXY = "http://41.196.16.228:1976"

COURSES = {
    "java": {"title": "☕ جافا (Java)", "levels": 90, "mode": "qureo",
             "names": ["JavaScript", "جافا", "Java", "javascript"]},
    "python": {"title": "🐍 بايثون (Python)", "levels": 25, "mode": "qureo",
               "names": ["Python", "بايثون", "python"]},
    "financial": {"title": "💰 الثقافة المالية", "levels": 1, "mode": "sprix",
                  "card_title": "الثقافة المالية", "card_btn": ["كمّل", "كمل", "ابدأ", "ابدأ التعلم"]},
}

bot = telebot.TeleBot(TOKEN)
BOT_USERNAME = bot.get_me().username

GEMINI_KEY = os.getenv("GEMINI_API_KEY")
if GEMINI_KEY:
    genai.configure(api_key=GEMINI_KEY)
    gemini_model = genai.GenerativeModel("gemini-2.5-flash")
else:
    gemini_model = None

GREEN, BLUE, RED = "success", "primary", "danger"

def btn(text, style=None, **kw):
    b = types.InlineKeyboardButton(text, **kw)
    if style:
        try: b.style = style
        except Exception: pass
    return b

try:
    _orig_to_dict = types.InlineKeyboardButton.to_dict
    def _to_dict(self):
        d = _orig_to_dict(self); st = getattr(self, "style", None)
        if st and "style" not in d: d["style"] = st
        return d
    types.InlineKeyboardButton.to_dict = _to_dict
except Exception:
    pass

def gbtn(text, **kw): return btn("🟢 " + text, GREEN, **kw)
def bbtn(text, **kw): return btn("🔵 " + text, BLUE, **kw)
def ybtn(text, **kw): return btn("🟡 " + text, None, **kw)
def rbtn(text, **kw): return btn("🔴 " + text, RED, **kw)

# ============================================================
db_lock = threading.RLock()

def load_db():
    data = {}
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f: data = json.load(f) or {}
        except Exception: data = {}
    data.setdefault("users", {}); data.setdefault("banned", [])
    data.setdefault("admins", []); data.setdefault("total_solved", 0)
    return data

db = load_db()

def save_db():
    with db_lock:
        try:
            with open(DB_FILE, "w", encoding="utf-8") as f:
                json.dump(db, f, ensure_ascii=False, indent=2)
        except Exception: traceback.print_exc()

user_states, admin_states = {}, {}
active_jobs = {}; jobs_lock = threading.Lock()

def get_user(uid, user_obj=None):
    s = str(uid)
    with db_lock:
        if s not in db["users"]:
            db["users"][s] = {
                "name": (user_obj.first_name if user_obj else None) or f"مستخدم {s}",
                "username": (f"@{user_obj.username}" if (user_obj and user_obj.username) else "بدون يوزر"),
                "chances": 0, "refs": 0, "free_left": FREE_TRIAL,
                "subscribed": False, "unlimited": False,
                "solved": {"java": 0, "python": 0, "financial": 0},
                "code": "", "cost": 1, "joined": int(time.time()),
            }
            save_db()
        else:
            u = db["users"][s]; changed = False
            if "free_left" not in u: u["free_left"] = FREE_TRIAL; changed = True
            if "subscribed" not in u: u["subscribed"] = False; changed = True
            if "unlimited" not in u: u["unlimited"] = False; changed = True
            if "solved" not in u or not isinstance(u.get("solved"), dict):
                u["solved"] = {"java": 0, "python": 0, "financial": 0}; changed = True
            if "chances" not in u: u["chances"] = 0; changed = True
            if user_obj:
                name = user_obj.first_name
                un = f"@{user_obj.username}" if user_obj.username else "بدون يوزر"
                if name and u.get("name") != name: u["name"] = name; changed = True
                if u.get("username") != un: u["username"] = un; changed = True
            if int(uid) == OWNER_ID: u["unlimited"] = True
            if changed: save_db()
        return db["users"][s]

def is_banned(uid): return str(uid) in [str(x) for x in db.get("banned", [])]

def is_admin(uid):
    try:
        if int(uid) == OWNER_ID: return True
    except Exception: pass
    return str(uid) in [str(x) for x in db.get("admins", [])]

def is_owner(uid):
    try: return int(uid) == OWNER_ID
    except Exception: return False

def is_unlimited(uid, u=None):
    if is_owner(uid) or is_admin(uid): return True
    if u is None: u = db["users"].get(str(uid), {})
    return bool(u.get("unlimited"))

def user_total_solved(u):
    try: return sum(int(v or 0) for v in (u.get("solved") or {}).values())
    except Exception: return 0

# ============================================================
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
STEALTH_JS = r"""
Object.defineProperty(navigator,'webdriver',{get:()=>undefined});
Object.defineProperty(navigator,'languages',{get:()=>['ar-EG','ar','en-US','en']});
Object.defineProperty(navigator,'plugins',{get:()=>[1,2,3,4,5]});
window.chrome=window.chrome||{runtime:{}};
"""

def find_binary(name):
    p = shutil.which(name)
    if p: return p
    for base in ["/data/data/com.termux/files/usr/bin/", "/usr/bin/", "/usr/local/bin/"]:
        c = base + name
        if os.path.exists(c): return c
    return None

def find_chrome():
    for n in ("chromium", "chromium-browser"):
        p = find_binary(n)
        if p: return p
    return None

def test_proxy(proxy_url, timeout=10):
    try:
        r = requests.get("https://api.ipify.org", proxies={"http": proxy_url, "https": proxy_url}, timeout=timeout)
        if r.status_code == 200:
            print(f"✅ البروكسي شغال! IP: {r.text}", flush=True)
            return True
    except Exception as e:
        print(f"❌ البروكسي فشل: {e}", flush=True)
    return False

def ask_ai(prompt, timeout=30, tries=2):
    if not gemini_model:
        print("❌ GEMINI_API_KEY مش متظبط", flush=True)
        return ""
    try:
        resp = gemini_model.generate_content(prompt[:1800])
        return resp.text.strip()
    except Exception as e:
        print("Gemini err:", e, flush=True)
        return ""

def apply_stealth(d):
    try: d.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": STEALTH_JS})
    except Exception: pass
    try:
        d.execute_cdp_cmd("Network.setUserAgentOverride", {
            "userAgent": UA, "acceptLanguage": "ar-EG,ar;q=0.9,en-US;q=0.8", "platform": "Linux x86_64"})
    except Exception: pass

def make_driver(headless=True, display=None):
    try:
        import undetected_chromedriver as uc
        opts = uc.ChromeOptions()
        args = ["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage", "--disable-gpu",
                "--window-size=1280,900", "--lang=ar-EG",
                f"--proxy-server={PROXY}"]
        for a in args: opts.add_argument(a)
        if headless: opts.add_argument("--headless=new")
        d = uc.Chrome(options=opts, version_main=None)
        d.set_page_load_timeout(60); d.implicitly_wait(0)
        print("✅ undetected-chromedriver شغال (مع بروكسي)", flush=True)
        return d
    except Exception as e:
        print("⚠️ undetected-chromedriver فشل:", e, flush=True)

    chromium = find_chrome(); chromedriver = find_binary("chromedriver")
    if not chromium: raise RuntimeError("chromium مش متثبت")
    if not chromedriver: raise RuntimeError("chromedriver مش متثبت")
    opts = Options(); opts.binary_location = chromium
    args = ["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage", "--disable-gpu",
            "--window-size=1280,900", "--lang=ar-EG", "--disable-blink-features=AutomationControlled",
            "--disable-features=IsolateOrigins,site-per-process", "--user-agent=" + UA,
            f"--proxy-server={PROXY}"]
    if headless: args.append("--headless=new")
    for a in args: opts.add_argument(a)
    try:
        opts.add_experimental_option("excludeSwitches", ["enable-automation"])
        opts.add_experimental_option("useAutomationExtension", False)
    except Exception: pass
    env = os.environ.copy()
    if display: env["DISPLAY"] = display
    try: svc = Service(executable_path=chromedriver, env=env)
    except TypeError: svc = Service(executable_path=chromedriver)
    d = webdriver.Chrome(service=svc, options=opts)
    d.set_page_load_timeout(60); d.implicitly_wait(0)
    apply_stealth(d)
    return d

def start_xvfb():
    xvfb = find_binary("Xvfb")
    if not xvfb: return None
    try:
        p = subprocess.Popen([xvfb, ":99", "-screen", "0", "1280x900x24"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(2); return p
    except Exception: return None

def list_iframes(d):
    try: return d.find_elements(By.TAG_NAME, "iframe")
    except Exception: return []

def in_frames(driver, fn):
    def here():
        try: return bool(fn(driver))
        except Exception: return False
    driver.switch_to.default_content()
    if here(): driver.switch_to.default_content(); return True
    for fr in list_iframes(driver):
        try:
            driver.switch_to.frame(fr)
            if here(): driver.switch_to.default_content(); return True
            for fr2 in list_iframes(driver):
                try:
                    driver.switch_to.frame(fr2)
                    if here(): driver.switch_to.default_content(); return True
                except Exception: pass
                finally:
                    try: driver.switch_to.parent_frame()
                    except Exception: pass
        except Exception: pass
        finally:
            try: driver.switch_to.default_content()
            except Exception: pass
    return False

def frames_text(driver):
    parts = []
    def grab(d):
        try:
            t = d.execute_script("return document.body ? document.body.innerText : ''") or ""
            if t.strip(): parts.append(t)
        except Exception: pass
        return False
    in_frames(driver, grab)
    return "\n".join(parts)

def click_here(driver, texts):
    js = r"""
    const w=arguments[0];
    const els=Array.from(document.querySelectorAll('button,a,div,span,[role=button]'));
    const t=els.find(el=>{const x=(el.innerText||'').trim(); return x.length<80 && w.some(k=>x.includes(k));});
    if(t){t.click();return true;} return false;
    """
    try: return bool(driver.execute_script(js, texts))
    except Exception: return False

def click_all(driver, texts): return in_frames(driver, lambda d: click_here(d, texts))

def maybe_new_tab(driver, old):
    try:
        h = driver.window_handles
        if len(h) > len(old):
            driver.switch_to.window(h[-1]); time.sleep(2); return True
    except Exception: pass
    return False

def classify_inputs(inputs):
    t_in, p_in = [], []
    for i in inputs:
        try:
            typ = (i.get_attribute("type") or "").lower()
            blob = (typ + " " + (i.get_attribute("placeholder") or "") + " " + (i.get_attribute("name") or "") + " " + (i.get_attribute("id") or "")).lower()
        except Exception: continue
        if typ == "password" or "pass" in blob or "باس" in blob or "كلمة" in blob or "سر" in blob: p_in.append(i)
        elif typ in ("text", "email", "number", "tel", ""): t_in.append(i)
    return t_in, p_in

def fill_login_here(driver, code, password):
    try: inputs = driver.find_elements(By.TAG_NAME, "input")
    except Exception: inputs = []
    t, p = classify_inputs(inputs)
    if not (t and p): return False
    try:
        t[0].clear(); t[0].send_keys(code)
        p[0].clear(); p[0].send_keys(password)
    except Exception:
        try:
            driver.execute_script(r"""
            const ins=Array.from(document.querySelectorAll('input'));
            const txt=ins.find(i=>(i.type||'').toLowerCase()!=='password');
            const pw=ins.find(i=>(i.type||'').toLowerCase()==='password');
            const set=(el,v)=>{const s=Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,'value').set;
              s.call(el,v);el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));};
            if(txt) set(txt, arguments[0]); if(pw) set(pw, arguments[1]);
            """, code, password)
        except Exception: pass
    time.sleep(0.5)
    try: p[0].send_keys(Keys.ENTER)
    except Exception: pass
    click_here(driver, ["يلا بينا", "تسجيل الدخول", "دخول", "Login", "Sign in"])
    return True

def do_login(driver, code, password):
    driver.switch_to.default_content()
    if fill_login_here(driver, code, password): return True
    for fr in list_iframes(driver):
        try:
            driver.switch_to.frame(fr)
            if fill_login_here(driver, code, password): return True
        except Exception: pass
        finally: driver.switch_to.default_content()
    return False

def goto_and_wait(driver, url):
    driver.get(url)
    try:
        for _ in range(25):
            if driver.execute_script("return document.readyState") == "complete": break
            time.sleep(1)
    except Exception: pass
    time.sleep(3)

def is_blocked(driver):
    t = frames_text(driver).lower()
    return any(x in t for x in ["error 403", "request blocked", "could not be satisfied", "403 forbidden", "access denied"])

def get_real_chapters(driver):
    txt = frames_text(driver)
    m = re.search(r'(\d+)\s*/\s*(\d+)', txt)
    if "عدد الفصول المكتملة" in txt and m:
        return int(m.group(1)), int(m.group(2))
    return None

def looks_like_loader(txt):
    t = (txt or "").strip()
    if not t: return True
    if "Global Finance Quest" in t and len(t) < 400: return True
    if len(t) < 120: return True
    return False

CARD_BTN_JS = r"""
const title = arguments[0], words = arguments[1];
const all = Array.from(document.querySelectorAll('*'));
const cands = all.filter(e => (e.innerText||'').includes(title) && (e.innerText||'').length < 300);
cands.sort((a,b)=>(a.innerText||'').length-(b.innerText||'').length);
for (const t of cands) {
  let p = t;
  for (let i=0;i<8 && p;i++){
    const btns = Array.from(p.querySelectorAll('button, a, [role=button], div'));
    const b = btns.find(x => { const s=(x.innerText||'').trim(); return s.length<40 && words.some(w=>s.includes(w)); });
    if (b) { try{b.click();}catch(e){} return 'card:'+(b.innerText||'').trim(); }
    p = p.parentElement;
  }
}
const fb = Array.from(document.querySelectorAll('button, a, [role=button]')).find(x=>{
  const s=(x.innerText||'').trim(); return s.length<30 && words.some(w=>s.includes(w));
});
if (fb) { try{fb.click();}catch(e){} return 'fb:'+(fb.innerText||'').trim(); }
return '';
"""

def click_card_btn(driver, card_title, words):
    res = [""]
    def do(d):
        try:
            r = d.execute_script(CARD_BTN_JS, card_title, words)
            if r: res[0] = r; return True
        except Exception: pass
        return False
    in_frames(driver, do)
    return res[0]

EDITOR_DETECT_JS = r"""
if (document.querySelector('textarea')) return 'textarea';
if (document.querySelector('.CodeMirror')) return 'codemirror';
if (document.querySelector('.monaco-editor')) return 'monaco';
if (document.querySelector('[contenteditable="true"]')) return 'contenteditable';
return null;
"""

def _set_editor(d, kind, value):
    if kind == "textarea":
        d.execute_script(r"""const ta=document.querySelector('textarea');ta.focus();ta.value=arguments[0];
        ta.dispatchEvent(new Event('input',{bubbles:true}));ta.dispatchEvent(new Event('change',{bubbles:true}));""", value)
    elif kind == "codemirror":
        d.execute_script(r"""const cm=document.querySelector('.CodeMirror').CodeMirror;cm.setValue(arguments[0]);""", value)
    elif kind == "monaco":
        d.execute_script(r"""if(window.monaco&&monaco.editor){const m=monaco.editor.getModels();if(m.length)m[0].setValue(arguments[0]);}""", value)
    elif kind == "contenteditable":
        d.execute_script(r"""const ce=document.querySelector('[contenteditable="true"]');ce.focus();ce.innerText=arguments[0];
        ce.dispatchEvent(new Event('input',{bubbles:true}));""", value)

OPTS_JS = r"""
const out=[];document.querySelectorAll('div,button,label,li').forEach(el=>{
  const t=(el.innerText||'').trim();
  if(/^[A-D]\s*[\)\.\-]/.test(t)&&t.length>2&&t.length<300)out.push(t);});
return [...new Set(out)].slice(0,6);
"""
CLICK_LETTER_JS = r"""
const L=arguments[0];
const all=Array.from(document.querySelectorAll('div,button,label,li'));
for(const el of all){const t=(el.innerText||'').trim();
 if(new RegExp('^'+L+'[\\s\\)\\.\\-]').test(t)&&t.length<300){el.click();return true;}}
return false;
"""
CHOICES_JS = r"""
const bad=['خروج','رجوع','إعدادات','الملف','تسجيل الدخول','حذف','إعادة','ابدأ','بدء التعلم','كمّل','كمل','التالي','متابعة','تحقق','تأكيد','إرسال'];
const els=Array.from(document.querySelectorAll('button,[role=button],li,label,.option'));
const out=[];
for(const el of els){const t=(el.innerText||'').trim();
 if(t.length<2||t.length>150)continue;
 if(bad.some(b=>t.includes(b)))continue;
 if(el.children.length>3)continue;out.push(t);}
return [...new Set(out)].slice(0,8);
"""

SUCCESS_WORDS = ["إجابة صحيحة", "أحسنت", "ممتاز", "نجحت", "رائع", "تم الحل", "✅", "✔"]
FAIL_WORDS = ["إجابة خاطئة", "حاول مرة أخرى", "غير صحيح", "خطأ", "❌", "✖"]

def _answer_exercise(driver):
    txt = frames_text(driver)

    def try_editor(d):
        kind = d.execute_script(EDITOR_DETECT_JS)
        if not kind: return False
        code = ask_ai(f"حل تمرين البرمجة التالي. أعطني الكود فقط بدون شرح وبدون علامات كود.\n\n{txt[-1400:]}")
        if not code: return False
        code = code.strip()
        if code.startswith("```"):
            code = re.sub(r'^```[a-zA-Z]*\n', '', code); code = re.sub(r'\n```$', '', code)
        _set_editor(d, kind, code)
        time.sleep(0.6)
        click_here(d, ["تشغيل", "تحقق", "Run", "Check", "Submit", "إرسال", "تأكيد"])
        return True
    if in_frames(driver, try_editor): time.sleep(2); return True

    def try_mcq(d):
        opts = d.execute_script(OPTS_JS)
        if not opts: return False
        raw = (ask_ai(f"سؤال اختيار من متعدد.\n{txt[-1400:]}\n\nالخيارات:\n" + "\n".join(opts) + "\n\nأجب بحرف واحد A/B/C/D.") or "").strip().upper()
        L = next((c for c in raw if c in "ABCD"), "A")
        d.execute_script(CLICK_LETTER_JS, L)
        time.sleep(0.5)
        click_here(d, ["تحقق", "تأكيد", "راجع إجابتي", "التالي", "Submit", "Check"])
        return True
    if in_frames(driver, try_mcq): time.sleep(2); return True

    def try_choices(d):
        ch = d.execute_script(CHOICES_JS)
        if not ch: return False
        raw = ask_ai(f"اختر الإجابة الصحيحة. أجب برقم الخيار فقط.\n\n{txt[-1200:]}\n\n" + "\n".join(f"{i+1}. {c}" for i, c in enumerate(ch))) or ""
        nums = re.findall(r'\d+', raw)
        idx = max(0, min(len(ch) - 1, (int(nums[0]) if nums else 1) - 1))
        d.execute_script(r"""const want=arguments[0];const els=Array.from(document.querySelectorAll('button,[role=button],li,label,.option'));
        const el=els.find(e=>(e.innerText||'').trim()===want);if(el)el.click();""", ch[idx])
        time.sleep(0.5)
        return True
    if in_frames(driver, try_choices): time.sleep(2); return True
    return False

def dump_to_chat(chat_id, driver, caption):
    try:
        shot = "diag_page.png"; driver.save_screenshot(shot)
        with open(shot, "rb") as f: bot.send_photo(chat_id, f, caption=caption)
    except Exception as e: print("dump shot err:", e, flush=True)
    try:
        txt = frames_text(driver)[:800]
        bot.send_message(chat_id, ("📝 نص الصفحة:\n" + txt)[:3900])
    except Exception as e: print("dump txt err:", e, flush=True)

# ============================================================
def solve_course(code, password, course_key, progress, job, quota, chat_id):
    cfg = COURSES[course_key]
    stats = {"levels": 0, "questions": 0, "stopped": False, "error": None}
    if not SELENIUM_OK:
        stats["error"] = "selenium مش متثبت"; return stats

    quota = int(quota or 0)
    cap = min(int(cfg["levels"]), quota)
    driver = None; xvfb = None
    try:
        progress("🔍 جاري اختبار البروكسي...", force=True)
        if not test_proxy(PROXY):
            stats["error"] = "البروكسي مش شغال أو بطيء جداً. جرب بروكسي تاني."
            return stats

        progress("🌐 جاري فتح المنصة...", force=True)
        driver = make_driver(headless=True)
        goto_and_wait(driver, SPRIX_URL)
        if is_blocked(driver):
            try: driver.quit()
            except Exception: pass
            driver = None; xvfb = start_xvfb()
            driver = make_driver(headless=not bool(xvfb), display=":99" if xvfb else None)
            goto_and_wait(driver, SPRIX_URL)
        if is_blocked(driver):
            stats["error"] = "المنصة رافضة 403."; return stats

        progress("🔑 جاري الدخول...", force=True)
        do_login(driver, code, password)
        time.sleep(6)
        old = driver.window_handles
        maybe_new_tab(driver, old)
        for _ in range(3):
            if "login" in (driver.current_url or "").lower():
                do_login(driver, code, password); time.sleep(4)
            else: break
        print("after login URL:", driver.current_url, flush=True)

        for _ in range(25):
            t = frames_text(driver)
            if len(t) > 120: break
            time.sleep(2)
        time.sleep(3)

        if cfg["mode"] == "sprix":
            progress("📚 جاري فتح الثقافة المالية...", force=True)
            old = driver.window_handles
            r = click_card_btn(driver, cfg["card_title"], cfg["card_btn"])
            print("card click:", r, flush=True)
            if not r:
                dump_to_chat(chat_id, driver, "الداشبورد — مش لاقي زرار الثقافة المالية")
                stats["error"] = "مش لاقي زرار كمّل بتاع الثقافة المالية."; return stats
            time.sleep(6)
            maybe_new_tab(driver, old)
            print("after card URL:", driver.current_url, flush=True)
        else:
            progress("📚 جاري فتح Qureo...", force=True)
            goto_and_wait(driver, QUREO_URL)
            time.sleep(4)
            if fill_login_here(driver, code, password):
                time.sleep(6)
            old = driver.window_handles
            maybe_new_tab(driver, old)
            print("after qureo URL:", driver.current_url, flush=True)

            for _ in range(10):
                t = frames_text(driver)
                if "ابدأ" in t or "بدء التعلم" in t or "الفصول" in t or "المستوى" in t: break
                time.sleep(2)

        click_all(driver, ["بدء التعلم", "ابدأ", "كمّل", "كمل"])
        time.sleep(5)

        start_ch = get_real_chapters(driver)
        start_ch0 = start_ch[0] if start_ch else 0
        solved = 0; last = ""; stuck = 0; load_wait = 0

        while solved < cap:
            if job.get("stop"):
                stats["stopped"] = True; break

            txt = frames_text(driver)
            ch = get_real_chapters(driver)
            if ch: stats["levels"] = max(stats["levels"], ch[0] - start_ch0)
            elif solved: stats["levels"] = max(stats["levels"], solved // 10)
            stats["questions"] = solved

            pct = int(100 * min(solved, cap) / max(1, cap))
            ch_txt = f"\n📖 الفصول: <b>{ch[0]} / {ch[1]}</b>" if ch else ""
            progress(
                "⏳ <b>جاري الحل...</b>\n"
                f"📚 القسم: <b>{cfg['title']}</b>\n"
                f"📊 نسبة التقدم: <b>{pct}%</b>\n"
                f"✅ تم حل: <b>{solved}</b> سؤال | <b>{stats['levels']}</b> مستوى"
                + ch_txt
            )
            print(f"loop s={solved} ch={ch} url={driver.current_url} len={len(txt)}", flush=True)

            if looks_like_loader(txt):
                load_wait += 1; time.sleep(3)
                if load_wait > 25: break
                continue
            load_wait = 0

            if txt == last:
                if click_all(driver, ["التالي", "متابعة", "Next", "Continue"]):
                    time.sleep(2); stuck = 0; continue
                time.sleep(1.2); stuck += 1
                if stuck >= 20: break
                continue

            last = txt; stuck = 0

            if "عدد الفصول المكتملة" in txt and ("بدء التعلم" in txt or "ابدأ" in txt):
                click_all(driver, ["ابدأ", "بدء التعلم"]); time.sleep(3); continue

            if any(w in txt for w in SUCCESS_WORDS):
                click_all(driver, ["التالي", "متابعة", "Next", "Continue"])
                solved += 1; time.sleep(2); continue

            if any(w in txt for w in FAIL_WORDS):
                time.sleep(1.2); continue

            try: _answer_exercise(driver)
            except Exception as e: print("answer err:", e, flush=True)
            time.sleep(2)

        ch = get_real_chapters(driver)
        if ch: stats["levels"] = max(stats["levels"], ch[0] - start_ch0)
        stats["questions"] = solved

        if solved == 0 and not stats["stopped"] and not stats["error"]:
            dump_to_chat(chat_id, driver, "الصفحة وقت التوقف")
            stats["error"] = "مقدرتش أحل أي سؤال — بعتلك الصورة هنا."
        return stats
    except Exception as e:
        traceback.print_exc()
        stats["error"] = f"خطأ: {e}"
        return stats
    finally:
        try:
            if driver: driver.quit()
        except Exception: pass
        try:
            if xvfb: xvfb.terminate()
        except Exception: pass

# ============================================================
def stop_kb():
    m = types.InlineKeyboardMarkup(); m.add(rbtn("⏹ إيقاف الحل", callback_data="stop_solve")); return m

def back_main_kb():
    m = types.InlineKeyboardMarkup(); m.add(bbtn("🔙 رجوع للقائمة الرئيسية", callback_data="back_main")); return m

def _mk_progress(chat_id, msg_id):
    state = {"last": 0.0}
    def progress(text, force=False):
        now = time.time()
        if not force and now - state["last"] < 1.5: return
        state["last"] = now
        try: bot.edit_message_text(text, chat_id, msg_id, parse_mode="HTML", reply_markup=stop_kb())
        except Exception: pass
    return progress

def _job_thread(uid, chat_id, msg_id, code, password, course_key, quota):
    job = active_jobs.get(uid) or {"stop": False}
    progress = _mk_progress(chat_id, msg_id)
    stats = {"levels": 0, "questions": 0, "stopped": False, "error": None}
    try:
        stats = solve_course(code, password, course_key, progress, job, quota, chat_id)
    except Exception as e:
        traceback.print_exc()
        stats = {"levels": 0, "questions": 0, "stopped": False, "error": f"خطأ غير متوقع: {e}"}
    finally:
        with jobs_lock: active_jobs.pop(uid, None)

    try:
        with db_lock:
            u = db["users"].setdefault(str(uid), {})
            if not isinstance(u.get("solved"), dict):
                u["solved"] = {"java": 0, "python": 0, "financial": 0}
            u["solved"][course_key] = int(u["solved"].get(course_key, 0) or 0) + int(stats.get("levels", 0))
            db["total_solved"] = int(db.get("total_solved", 0) or 0) + int(stats.get("levels", 0))
            unlimited = is_unlimited(uid, u); subscribed = bool(u.get("subscribed"))
            if not unlimited and not subscribed:
                used = int(stats.get("levels", 0) or 0)
                fl = int(u.get("free_left", 0) or 0)
                used_free = min(fl, used); u["free_left"] = fl - used_free
                rest = used - used_free
                if rest > 0: u["chances"] = max(0, int(u.get("chances", 0) or 0) - rest)
            save_db()
            free_left = int(u.get("free_left", 0) or 0)
            chances = int(u.get("chances", 0) or 0)
            total_user = user_total_solved(u)
    except Exception:
        traceback.print_exc(); free_left = chances = total_user = 0; unlimited = subscribed = False

    lines = []
    if stats.get("stopped"): lines.append("⏹ <b>تم إيقاف الحل</b>")
    elif stats.get("error"): lines.append(f"⚠️ <b>وقفنا:</b> {html.escape(str(stats['error']))}")
    else: lines.append("✅ <b>خلصنا الجلسة!</b>")
    lines.append("")
    lines.append(f"📚 القسم: <b>{COURSES[course_key]['title']}</b>")
    lines.append(f"📊 عداد الحل: <b>{stats.get('levels', 0)}</b> مستوى | <b>{stats.get('questions', 0)}</b> سؤال")
    lines.append(f"📈 عدادك الكلي: <b>{total_user}</b> مستوى")
    if not unlimited and not subscribed:
        lines.append(f"🎁 باقي التجربة المجانية: <b>{free_left}</b> فصل")
    text = "\n".join(lines)
    try: bot.edit_message_text(text, chat_id, msg_id, parse_mode="HTML", reply_markup=back_main_kb())
    except Exception:
        try: bot.send_message(chat_id, text, parse_mode="HTML", reply_markup=back_main_kb())
        except Exception: pass

    if not unlimited and not subscribed and free_left <= 0 and chances <= 0:
        try: send_subscription(chat_id)
        except Exception: pass

def start_job(uid, chat_id, msg_id, code, password, course_key, quota):
    with jobs_lock: active_jobs[uid] = {"stop": False, "chat_id": chat_id, "msg_id": msg_id}
    threading.Thread(target=_job_thread, args=(uid, chat_id, msg_id, code, password, course_key, quota), daemon=True).start()

# ============================================================
def subscription_kb():
    m = types.InlineKeyboardMarkup(row_width=1)
    m.add(gbtn("👨‍💻 تواصل مع المطور", url=DEV_USERNAME))
    m.add(bbtn("💬 واتساب", url=WHATSAPP_URL))
    m.add(bbtn("🔙 رجوع للقائمة", callback_data="back_main"))
    return m

def send_subscription(chat_id, edit_msg_id=None):
    txt = ("💳 <b>خلصت تجربتك المجانية (5 فصول)!</b>\n\n"
           "عشان تكمل وتحل كل المستويات، اشترك مع المطور الأصلي:\n\n"
           f"👨‍💻 <b>{DEV_HANDLE}</b>\n💬 واتساب: <b>201287058193</b>\n\nاضغط على زرار التواصل 👇")
    if edit_msg_id:
        try: return bot.edit_message_text(txt, chat_id, edit_msg_id, parse_mode="HTML", reply_markup=subscription_kb())
        except Exception: pass
    bot.send_message(chat_id, txt, parse_mode="HTML", reply_markup=subscription_kb())

# ============================================================
def get_user_quota(uid, u):
    if is_unlimited(uid, u) or u.get("subscribed"): return 10 ** 6
    return int(u.get("free_left", 0) or 0) + int(u.get("chances", 0) or 0)

def main_menu(uid=None, u=None):
    m = types.InlineKeyboardMarkup(row_width=2)
    m.add(gbtn(f"☕ جافا ({COURSES['java']['levels']} مستوى)", callback_data="course_java"),
          gbtn(f"🐍 بايثون ({COURSES['python']['levels']} مستوى)", callback_data="course_python"))
    m.add(ybtn("💰 الثقافة المالية", callback_data="course_financial"))
    m.add(bbtn("👤 حسابي", callback_data="my_account"), bbtn("📊 عداد الحل", callback_data="my_counter"))
    m.add(ybtn("📢 ادع صحابك", callback_data="invite_friends"), bbtn("📞 التواصل", callback_data="contact_dev"))
    if uid is not None and is_admin(uid): m.add(ybtn("⚙️ لوحة الأدمن", callback_data="adm_open"))
    return m

def welcome_text(u, uid):
    total = user_total_solved(u)
    if is_unlimited(uid, u) or u.get("subscribed"): status = "♾️ <b>الحل مفتوح بالكامل</b>"
    else: status = f"🎁 <b>تجربة مجانية:</b> {int(u.get('free_left', 0))} / {FREE_TRIAL} فصول"
    return (f"🎉 <b>أهلاً بيك {html.escape(str(u.get('name', '')))}!</b>\n\n"
            "🤖 ده بوت <b>حل المنصات التعليمية</b> — بيدخل بحسابك ويحل المستويات أوتوماتيك.\n\n"
            "📚 <b>الأقسام المتاحة:</b>\n"
            f"☕ جافا — {COURSES['java']['levels']} مستوى\n"
            f"🐍 بايثون — {COURSES['python']['levels']} مستوى\n"
            "💰 الثقافة المالية\n\n"
            f"{status}\n📊 <b>عداد الحل:</b> {total} مستوى")

def admin_panel_text():
    tp = 0
    for x in db["users"].values():
        try: tp += int(x.get("chances", 0) or 0)
        except Exception: pass
    return ("⚙️ <b>لوحة تحكم الأدمن</b>\n\n"
            f"👥 المستخدمين: <b>{len(db['users'])}</b>\n"
            f"🚫 المحظورين: <b>{len(db.get('banned', []))}</b>\n"
            f"🛡️ الأدمنز: <b>{len(db.get('admins', []))}</b>\n"
            f"📊 إجمالي المستويات المحلولة: <b>{db.get('total_solved', 0)}</b>\n"
            f"💰 إجمالي النقط: <b>{tp}</b>\n\nاختار عملية 👇")

def admin_menu():
    m = types.InlineKeyboardMarkup(row_width=2)
    m.add(gbtn("📊 الإحصائيات", callback_data="adm_stats"), bbtn("👥 المستخدمين", callback_data="adm_users"))
    m.add(ybtn("➕ شحن نقط", callback_data="adm_add_pts"), ybtn("➖ خصم نقط", callback_data="adm_sub_pts"))
    m.add(rbtn("🚫 حظر مستخدم", callback_data="adm_ban"), gbtn("✅ فك حظر", callback_data="adm_unban"))
    m.add(gbtn("🛡️ رفع أدمن", callback_data="adm_add_admin"), rbtn("❌ إزالة أدمن", callback_data="adm_del_admin"))
    m.add(bbtn("📋 قائمة الأدمنز", callback_data="adm_list_admins"), ybtn("📢 إذاعة للكل", callback_data="adm_broadcast"))
    m.add(bbtn("🔍 بحث مستخدم", callback_data="adm_search"), gbtn("🎁 تصفير التجربة", callback_data="adm_reset_trial"))
    m.add(bbtn("🔄 تحديث", callback_data="adm_refresh"))
    return m

USERS_PER_PAGE = 10

def users_list_menu(page=0):
    items = list(db["users"].items()); total = len(items)
    pages = max(1, (total + USERS_PER_PAGE - 1) // USERS_PER_PAGE)
    try: page = int(page)
    except Exception: page = 0
    page = max(0, min(page, pages - 1))
    chunk = items[page * USERS_PER_PAGE:(page + 1) * USERS_PER_PAGE]
    m = types.InlineKeyboardMarkup(row_width=1)
    for uid_, info in chunk:
        name = str(info.get("name") or f"مستخدم {uid_}")[:20]
        pts = "♾️" if is_unlimited(uid_, info) else str(info.get("chances", 0))
        icon = "🔴" if is_banned(uid_) else "🟢"
        m.add(btn(f"{icon} {name} | {pts}", BLUE, callback_data=f"selu_view_{uid_}"))
    nav = []
    if page > 0: nav.append(bbtn("⬅️ السابق", callback_data=f"upage_{page - 1}"))
    if page < pages - 1: nav.append(bbtn("التالي ➡️", callback_data=f"upage_{page + 1}"))
    if nav: m.add(*nav)
    m.add(bbtn("🔙 رجوع للأدمن", callback_data="adm_refresh"))
    return m, page, pages, total

def user_view_text(tid):
    u = db["users"].get(str(tid))
    if not u: return None
    solved = u.get("solved") or {}
    tags = []
    if is_banned(tid): tags.append("🚫 محظور")
    if is_unlimited(tid, u): tags.append("♾️ لا نهائي")
    if u.get("subscribed"): tags.append("✅ مشترك")
    if is_admin(tid): tags.append("🛡️ أدمن")
    return ("👤 <b>بيانات المستخدم</b>\n\n"
            f"📛 الاسم: <b>{html.escape(str(u.get('name', '')))}</b>\n"
            f"🔗 اليوزر: {html.escape(str(u.get('username', '')))}\n"
            f"🆔 الآيدي: <code>{html.escape(str(tid))}</code>\n"
            f"💰 النقط: <b>{u.get('chances', 0)}</b>\n"
            f"🎁 التجربة المجانية: <b>{u.get('free_left', 0)}</b> / {FREE_TRIAL}\n"
            f"✅ مشترك: <b>{'أيوه' if u.get('subscribed') else 'لا'}</b>\n"
            f"♾️ لا نهائي: <b>{'أيوه' if is_unlimited(tid, u) else 'لا'}</b>\n"
            f"📊 الحل: جافا {solved.get('java', 0)} | بايثون {solved.get('python', 0)} | مالية {solved.get('financial', 0)}\n"
            f"🔢 الكود: <code>{html.escape(str(u.get('code', '') or '-'))}</code>\n"
            f"👥 الدعوات: <b>{u.get('refs', 0)}</b>\n"
            f"🚫 محظور: <b>{'أيوه' if is_banned(tid) else 'لا'}</b>\n"
            f"🏷️ الحالة: {' | '.join(tags) if tags else 'عادي'}")

def user_actions_kb(tid):
    tid = str(tid); u = db["users"].get(tid, {})
    m = types.InlineKeyboardMarkup(row_width=2)
    m.add(ybtn("➕ شحن نقط", callback_data=f"uact_add_{tid}"), ybtn("➖ خصم نقط", callback_data=f"uact_sub_{tid}"))
    if is_unlimited(tid, u): m.add(rbtn("🔓 إلغاء لا نهائي", callback_data=f"uact_unlimoff_{tid}"))
    else: m.add(gbtn("♾️ تفعيل لا نهائي", callback_data=f"uact_unlimon_{tid}"))
    if u.get("subscribed"): m.add(rbtn("❌ إلغاء الاشتراك", callback_data=f"uact_suboff_{tid}"))
    else: m.add(gbtn("✅ تفعيل الاشتراك", callback_data=f"uact_subon_{tid}"))
    m.add(gbtn("🎁 تجربة جديدة", callback_data=f"uact_trial_{tid}"), bbtn("✉️ رسالة", callback_data=f"uact_msg_{tid}"))
    if is_banned(tid): m.add(gbtn("✅ فك الحظر", callback_data=f"uact_unban_{tid}"))
    else: m.add(rbtn("🚫 حظر", callback_data=f"uact_ban_{tid}"))
    if is_admin(tid) and not is_owner(tid): m.add(rbtn("❌ إزالة أدمن", callback_data=f"uact_demote_{tid}"))
    elif not is_admin(tid): m.add(gbtn("🛡️ رفع أدمن", callback_data=f"uact_promote_{tid}"))
    m.add(bbtn("🔙 رجوع للمستخدمين", callback_data="adm_users"))
    return m

# ============================================================
@bot.message_handler(commands=["start"])
def start_cmd(m):
    uid = m.from_user.id
    if is_banned(uid): return bot.send_message(m.chat.id, "🚫 حسابك محظور.")
    is_new = str(uid) not in db["users"]
    u = get_user(uid, m.from_user); user_states.pop(uid, None)
    if is_new:
        parts = (m.text or "").split()
        if len(parts) > 1 and parts[1].isdigit() and parts[1] != str(uid) and parts[1] in db["users"]:
            inv = db["users"][parts[1]]; inv["refs"] = int(inv.get("refs", 0) or 0) + 1; save_db()
            try: bot.send_message(int(parts[1]), f"🎉 دخل شخص جديد من رابطك!\n👥 دعواتك: {inv['refs']}")
            except Exception: pass
        try:
            bot.send_message(OWNER_ID, "🔔 <b>مستخدم جديد</b>\n"
                f"👤 {html.escape(str(u.get('name', '')))} ({html.escape(str(u.get('username', '')))}) | <code>{uid}</code>", parse_mode="HTML")
        except Exception: pass
    bot.send_message(m.chat.id, welcome_text(u, uid), parse_mode="HTML", reply_markup=main_menu(uid, u))

@bot.message_handler(commands=["admin", "panel"])
def open_admin(m):
    uid = m.from_user.id
    if not is_admin(uid): return
    user_states.pop(uid, None); admin_states.pop(uid, None)
    bot.send_message(m.chat.id, admin_panel_text(), parse_mode="HTML", reply_markup=admin_menu())

@bot.message_handler(commands=["id"])
def id_cmd(m):
    bot.send_message(m.chat.id, f"🆔 الآيدي بتاعك: <code>{m.from_user.id}</code>", parse_mode="HTML")

@bot.message_handler(commands=["stop"])
def stop_cmd(m):
    uid = m.from_user.id; job = active_jobs.get(uid)
    if job: job["stop"] = True; bot.send_message(m.chat.id, "⏹ جاري إيقاف الحل...")
    else: bot.send_message(m.chat.id, "مفيش جلسة حل شغالة.")

@bot.message_handler(commands=["help"])
def help_cmd(m):
    bot.send_message(m.chat.id,
        "🤖 <b>طريقة الاستخدام:</b>\n1️⃣ اضغط القسم (جافا / بايثون / الثقافة المالية)\n"
        "2️⃣ ابعت كود الطالب\n3️⃣ ابعت كلمة المرور\n4️⃣ البوت يدخل ويحل والعداد يشتغل قدامك\n\n"
        f"🎁 عندك تجربة مجانية {FREE_TRIAL} فصول.", parse_mode="HTML")

@bot.callback_query_handler(func=lambda c: c.data == "stop_solve")
def stop_solve_cb(c):
    job = active_jobs.get(c.from_user.id)
    if job: job["stop"] = True; bot.answer_callback_query(c.id, "⏹ جاري الإيقاف...")
    else: bot.answer_callback_query(c.id, "مفيش جلسة شغالة", show_alert=True)

# ============================================================
@bot.callback_query_handler(func=lambda c: c.data and (
    c.data.startswith("adm_") or c.data.startswith("selu_") or
    c.data.startswith("uact_") or c.data.startswith("upage_")))
def adm_callbacks(c):
    uid = c.from_user.id
    if not is_admin(uid): return bot.answer_callback_query(c.id, "❌ للأدمن فقط", show_alert=True)
    data = c.data; chat_id = c.message.chat.id; msg_id = c.message.message_id
    bot.answer_callback_query(c.id)
    def edit(text, kb=None):
        try: bot.edit_message_text(text, chat_id, msg_id, parse_mode="HTML", reply_markup=kb)
        except Exception: bot.send_message(chat_id, text, parse_mode="HTML", reply_markup=kb)

    if data in ("adm_open", "adm_refresh", "adm_back"):
        admin_states.pop(uid, None); return edit(admin_panel_text(), admin_menu())
    if data == "adm_stats": return edit(admin_panel_text(), admin_menu())
    if data == "adm_users" or data.startswith("upage_"):
        if not db["users"]: return edit("👥 <b>مفيش مستخدمين لسه</b>", admin_menu())
        page = 0
        if data.startswith("upage_"):
            try: page = int(data.split("_", 1)[1])
            except Exception: page = 0
        mk, page, pages, total = users_list_menu(page)
        return edit(f"👥 <b>المستخدمين</b> ({total}) — صفحة {page + 1}/{pages}", mk)
    if data.startswith("selu_view_"):
        tid = data[len("selu_view_"):]
        if str(tid) not in db["users"]: return bot.send_message(chat_id, "❌ المستخدم مش موجود.")
        return edit(user_view_text(tid), user_actions_kb(tid))
    if data in ("adm_add_pts", "adm_sub_pts"):
        admin_states[uid] = {"step": "wait_pts_id", "act": "add" if data == "adm_add_pts" else "sub"}
        return bot.send_message(chat_id, "🆔 ابعت <b>آيدي المستخدم</b>:", parse_mode="HTML")
    if data in ("adm_ban", "adm_unban"):
        admin_states[uid] = {"step": "wait_ban", "act": "ban" if data == "adm_ban" else "unban"}
        return bot.send_message(chat_id, "🆔 ابعت <b>آيدي المستخدم</b>:", parse_mode="HTML")
    if data == "adm_add_admin":
        if not is_owner(uid): return bot.send_message(chat_id, "❌ رفع الأدمن للمطور الأصلي فقط.")
        admin_states[uid] = {"step": "wait_admin_add"}
        return bot.send_message(chat_id, "🛡️ ابعت <b>آيدي الشخص</b>:", parse_mode="HTML")
    if data == "adm_del_admin":
        if not is_owner(uid): return bot.send_message(chat_id, "❌ إزالة الأدمن للمطور الأصلي فقط.")
        admin_states[uid] = {"step": "wait_admin_del"}
        return bot.send_message(chat_id, "🛡️ ابعت <b>آيدي الأدمن</b>:", parse_mode="HTML")
    if data == "adm_list_admins":
        lines = [f"👑 <b>المطور الأصلي:</b> <code>{OWNER_ID}</code>"]
        admins = [str(x) for x in db.get("admins", [])]
        if admins:
            lines.append("\n🛡️ <b>الأدمنز:</b>")
            for a in admins:
                uu = db["users"].get(a, {})
                lines.append(f"• {html.escape(str(uu.get('name', 'مستخدم')))} — <code>{a}</code>")
        else: lines.append("\nمفيش أدمنز تانيين.")
        return edit("\n".join(lines), admin_menu())
    if data == "adm_broadcast":
        admin_states[uid] = {"step": "wait_msg"}
        return bot.send_message(chat_id, "📢 ابعت <b>نص الرسالة</b> للجميع:", parse_mode="HTML")
    if data == "adm_search":
        admin_states[uid] = {"step": "wait_search"}
        return bot.send_message(chat_id, "🔍 ابعت <b>آيدي المستخدم</b> أو يوزره:", parse_mode="HTML")
    if data == "adm_reset_trial":
        admin_states[uid] = {"step": "wait_reset"}
        return bot.send_message(chat_id, "🎁 ابعت <b>آيدي المستخدم</b>:", parse_mode="HTML")

    if data.startswith("uact_"):
        rest = data[len("uact_"):]
        try: action, tid = rest.split("_", 1)
        except Exception: return
        tid = str(tid)
        if tid not in db["users"]: return bot.send_message(chat_id, "❌ المستخدم مش موجود.")
        u = db["users"][tid]
        if action in ("add", "sub"):
            admin_states[uid] = {"step": "wait_pts", "act": action, "tid": tid}
            verb = "أشحن" if action == "add" else "أخصم"
            return bot.send_message(chat_id, f"💰 كام نقطة {verb} لـ <b>{html.escape(str(u.get('name', tid)))}</b>؟", parse_mode="HTML")
        if action == "msg":
            admin_states[uid] = {"step": "wait_user_msg", "tid": tid}
            return bot.send_message(chat_id, "✉️ اكتب <b>الرسالة</b>:", parse_mode="HTML")
        if action == "unlimon": u["unlimited"] = True
        elif action == "unlimoff": u["unlimited"] = False
        elif action == "subon": u["subscribed"] = True
        elif action == "suboff": u["subscribed"] = False
        elif action == "trial": u["free_left"] = FREE_TRIAL
        elif action == "ban":
            if tid not in [str(x) for x in db.get("banned", [])]: db["banned"].append(tid)
        elif action == "unban": db["banned"] = [x for x in db.get("banned", []) if str(x) != tid]
        elif action in ("promote", "demote"):
            if not is_owner(uid): return bot.send_message(chat_id, "❌ ده للمطور الأصلي فقط.")
            admins = [str(x) for x in db.get("admins", [])]
            if action == "promote":
                if tid != str(OWNER_ID) and tid not in admins: admins.append(tid)
            else: admins = [x for x in admins if x != tid]
            db["admins"] = admins
        else: return
        save_db()
        try:
            if action == "promote": bot.send_message(tid, "🛡️ تم ترقيتك أدمن في البوت!")
            elif action == "demote": bot.send_message(tid, "تم إزالة صلاحيات الأدمن من حسابك.")
            elif action == "subon": bot.send_message(tid, "✅ تم تفعيل اشتراكك — تقدر تحل كل المستويات دلوقتي!")
            elif action == "ban": bot.send_message(tid, "🚫 تم حظرك من استخدام البوت.")
        except Exception: pass
        return edit(user_view_text(tid), user_actions_kb(tid))

# ============================================================
@bot.callback_query_handler(func=lambda c: True)
def main_callbacks(c):
    uid = c.from_user.id
    if is_banned(uid): return bot.answer_callback_query(c.id, "🚫 حسابك محظور", show_alert=True)
    u = get_user(uid, c.from_user); chat_id = c.message.chat.id; msg_id = c.message.message_id
    def edit(text, kb=None):
        try: bot.edit_message_text(text, chat_id, msg_id, parse_mode="HTML", reply_markup=kb)
        except Exception: bot.send_message(chat_id, text, parse_mode="HTML", reply_markup=kb)
    data = c.data or ""
    if data == "back_main":
        user_states.pop(uid, None); bot.answer_callback_query(c.id)
        return edit(welcome_text(u, uid), main_menu(uid, u))
    bot.answer_callback_query(c.id)

    if data == "my_account":
        solved = u.get("solved") or {}
        if is_unlimited(uid, u) or u.get("subscribed"): sub_txt = "♾️ <b>الحل مفتوح بالكامل</b>"
        else: sub_txt = f"🎁 <b>تجربة مجانية:</b> باقي {int(u.get('free_left', 0))} من {FREE_TRIAL} فصول"
        txt = ("👤 <b>حسابك</b>\n\n"
               f"📛 الاسم: {html.escape(str(u.get('name', '')))}\n"
               f"🆔 الآيدي: <code>{uid}</code>\n"
               f"💰 النقط: {u.get('chances', 0)}\n{sub_txt}\n"
               f"📊 عداد الحل: <b>{user_total_solved(u)}</b> مستوى\n"
               f"   ☕ جافا: {solved.get('java', 0)} | 🐍 بايثون: {solved.get('python', 0)} | 💰 مالية: {solved.get('financial', 0)}\n"
               f"👥 الدعوات: {u.get('refs', 0)}\n"
               f"🔢 كود الطالب: {html.escape(str(u.get('code', '') or 'لا يوجد'))}")
        return edit(txt, back_main_kb())

    if data == "my_counter":
        solved = u.get("solved") or {}
        txt = ("📊 <b>عداد الحل</b>\n\n"
               f"☕ جافا: <b>{solved.get('java', 0)}</b> / {COURSES['java']['levels']}\n"
               f"🐍 بايثون: <b>{solved.get('python', 0)}</b> / {COURSES['python']['levels']}\n"
               f"💰 الثقافة المالية: <b>{solved.get('financial', 0)}</b>\n\n"
               f"✅ الإجمالي بتاعك: <b>{user_total_solved(u)}</b> مستوى\n"
               f"🌍 إجمالي البوت: <b>{db.get('total_solved', 0)}</b> مستوى")
        return edit(txt, back_main_kb())

    if data == "invite_friends":
        return edit("📢 <b>ادعو صحابك</b>\n\n"
                    f"🔗 <code>https://t.me/{BOT_USERNAME}?start={uid}</code>\n\n"
                    f"👥 عدد دعواتك: <b>{u.get('refs', 0)}</b>", back_main_kb())

    if data == "contact_dev":
        mk = types.InlineKeyboardMarkup(row_width=1)
        mk.add(gbtn("👨‍💻 تواصل مع المطور", url=DEV_USERNAME))
        mk.add(bbtn("💬 واتساب", url=WHATSAPP_URL))
        mk.add(bbtn("🔙 رجوع", callback_data="back_main"))
        return edit("📞 <b>التواصل</b>\n\n"
                    f"👨‍💻 المطور الأصلي: <b>{DEV_HANDLE}</b>\n💬 واتساب: <b>201287058193</b>", mk)

    if data.startswith("course_"):
        key = data.split("_", 1)[1]
        if key not in COURSES: return
        if uid in active_jobs: return bot.send_message(chat_id, "⏳ عندك جلسة حل شغالة — استناها تخلص أو اضغط إيقاف.")
        quota = min(get_user_quota(uid, u), int(COURSES[key]["levels"]))
        if quota <= 0: return send_subscription(chat_id, msg_id)
        user_states[uid] = {"step": "wait_code", "course": key}
        qt = "♾️" if is_unlimited(uid, u) or u.get("subscribed") else str(quota)
        return edit(f"✅ اخترت: <b>{COURSES[key]['title']}</b>\n\n"
                    f"📊 المتاح ليك: <b>{qt}</b> مستوى\n\n📝 ابعت دلوقتي <b>كود الطالب (Login ID)</b>:", back_main_kb())

    return edit(welcome_text(u, uid), main_menu(uid, u))

# ============================================================
@bot.message_handler(func=lambda m: m.from_user.id in admin_states)
def adm_inputs(m):
    uid = m.from_user.id; st = admin_states.get(uid)
    if not st or not is_admin(uid): admin_states.pop(uid, None); return
    text = (m.text or "").strip(); step = st.get("step")

    if step == "wait_pts_id":
        if not text.isdigit(): return bot.send_message(m.chat.id, "⚠️ ابعت آيدي رقمي:")
        if text not in db["users"]: return bot.send_message(m.chat.id, "❌ المستخدم مش موجود.")
        admin_states[uid] = {"step": "wait_pts", "act": st.get("act"), "tid": text}
        verb = "أشحن" if st.get("act") == "add" else "أخصم"
        return bot.send_message(m.chat.id, f"💰 كام نقطة {verb} لـ <code>{text}</code>؟", parse_mode="HTML")

    if step == "wait_pts":
        if not text.lstrip("-").isdigit(): return bot.send_message(m.chat.id, "⚠️ أرقام فقط:")
        pts = int(text); tid = st.get("tid"); u = db["users"].get(tid)
        if not u: admin_states.pop(uid, None); return bot.send_message(m.chat.id, "❌ المستخدم مش موجود.")
        if st.get("act") == "add":
            u["chances"] = int(u.get("chances", 0) or 0) + pts
            bot.send_message(int(tid), f"🎁 تم شحن حسابك بـ {pts} نقطة!")
        else:
            u["chances"] = max(0, int(u.get("chances", 0) or 0) - pts)
            bot.send_message(int(tid), f"⚠️ تم خصم {pts} نقطة من رصيدك.")
        save_db(); admin_states.pop(uid, None)
        return bot.send_message(m.chat.id, f"✅ تم — رصيد {html.escape(str(u.get('name', tid)))}: {u.get('chances', 0)} نقطة", parse_mode="HTML")

    if step == "wait_ban":
        if not text.isdigit(): return bot.send_message(m.chat.id, "⚠️ أرقام فقط:")
        if st.get("act") == "ban":
            if text not in [str(x) for x in db.get("banned", [])]: db["banned"].append(text)
        else: db["banned"] = [x for x in db.get("banned", []) if str(x) != text]
        save_db(); admin_states.pop(uid, None)
        return bot.send_message(m.chat.id, "✅ تم.", reply_markup=admin_menu())

    if step == "wait_admin_add":
        if not text.isdigit(): return bot.send_message(m.chat.id, "⚠️ أرقام فقط:")
        admins = [str(x) for x in db.get("admins", [])]
        if text not in admins: admins.append(text)
        db["admins"] = admins; save_db(); admin_states.pop(uid, None)
        return bot.send_message(m.chat.id, f"✅ تم رفع <code>{text}</code> أدمن.", parse_mode="HTML")

    if step == "wait_admin_del":
        if not text.isdigit(): return bot.send_message(m.chat.id, "⚠️ أرقام فقط:")
        db["admins"] = [x for x in db.get("admins", []) if str(x) != text]
        save_db(); admin_states.pop(uid, None)
        return bot.send_message(m.chat.id, f"✅ تم إزالة <code>{text}</code> من الأدمنز.", parse_mode="HTML")

    if step == "wait_msg":
        admin_states.pop(uid, None); s = f = 0
        for t_id in list(db["users"].keys()):
            if is_banned(t_id): continue
            try: bot.send_message(int(t_id), text); s += 1
            except Exception: f += 1
        return bot.send_message(m.chat.id, f"✅ تمت الإذاعة! (وصلت: {s} | فشلت: {f})")

    if step == "wait_search":
        admin_states.pop(uid, None)
        if text.isdigit() and text in db["users"]:
            return bot.send_message(m.chat.id, user_view_text(text), parse_mode="HTML", reply_markup=user_actions_kb(text))
        for k, v in db["users"].items():
            if text.lstrip("@").lower() in str(v.get("username", "")).lower() or text in str(v.get("name", "")):
                return bot.send_message(m.chat.id, user_view_text(k), parse_mode="HTML", reply_markup=user_actions_kb(k))
        return bot.send_message(m.chat.id, "❌ مش لاقي حد.")

    if step == "wait_reset":
        if not text.isdigit(): return bot.send_message(m.chat.id, "⚠️ أرقام فقط:")
        if text not in db["users"]: return bot.send_message(m.chat.id, "❌ المستخدم مش موجود.")
        db["users"][text]["free_left"] = FREE_TRIAL; save_db(); admin_states.pop(uid, None)
        return bot.send_message(m.chat.id, f"✅ تم تصفير التجربة لـ <code>{text}</code>.", parse_mode="HTML")

    if step == "wait_user_msg":
        tid = st.get("tid"); admin_states.pop(uid, None)
        try: bot.send_message(int(tid), f"✉️ <b>رسالة من الأدمن:</b>\n\n{text}", parse_mode="HTML")
        except Exception as e: return bot.send_message(m.chat.id, f"❌ فشل الإرسال: {e}")
        return bot.send_message(m.chat.id, "✅ تم الإرسال.")

    admin_states.pop(uid, None)

# ============================================================
@bot.message_handler(func=lambda m: m.from_user.id in user_states)
def login_steps(m):
    uid = m.from_user.id
    if is_banned(uid): return
    u = get_user(uid, m.from_user); st = user_states.get(uid)
    if not st: return
    if st.get("step") == "wait_code":
        u["code"] = (m.text or "").strip(); save_db()
        user_states[uid] = {"step": "wait_pass", "course": st.get("course")}
        return bot.send_message(m.chat.id, "🔒 أرسل الآن <b>كلمة المرور (الباسورد)</b>:\n(سيتم حذف الباسورد تلقائياً للأمان)", parse_mode="HTML")
    if st.get("step") == "wait_pass":
        password_text = (m.text or "").strip(); key = st.get("course")
        try: bot.delete_message(m.chat.id, m.message_id)
        except Exception: pass
        user_states.pop(uid, None)
        if key not in COURSES: return bot.send_message(m.chat.id, "❌ القسم مش معروف.")
        quota = min(get_user_quota(uid, u), int(COURSES[key]["levels"]))
        if quota <= 0: return send_subscription(m.chat.id)
        status_msg = bot.send_message(m.chat.id, "⏳ جاري فتح المنصة والدخول...", parse_mode="HTML", reply_markup=stop_kb())
        start_job(uid, m.chat.id, status_msg.message_id, u["code"], password_text, key, quota)
        return

print("البوت يعمل الآن بنجاح...")
bot.infinity_polling()
