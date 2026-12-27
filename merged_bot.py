# -*- coding: utf-8 -*-
import html, json, os, re, shutil, subprocess, threading, time, traceback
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

# ==================== الإعدادات الأساسية ====================
TOKEN = "9052387133:AAHWxiz1VRj1biJ22zsyrWv8hVF-KOn5E5M"
GEMINI_KEY = "AQ.Ab8RN6KaOQ8HlVnjwDGZNGGna2HFJlZ3GoVGcubdyla5vMUIOA"

OWNER_ID = 5816094514
CHANNEL_USERNAME = "@BOTQUREO"
GROUP_USERNAME = "@QUREOBOT01GROUP"

DEV_USERNAME = "https://t.me/Abdokhalil09"
DEV_HANDLE = "@Abdokhalil09"
WHATSAPP_URL = "https://wa.me/201287058193"

SPRIX_URL = "https://egy.app.spx-learning-square.com/login"
QUREO_URL = "https://qureo.education/"
DB_FILE = "database.json"
FREE_TRIAL = 5
PROXY = ""  # اتركه فارغاً للتشغيل المباشر من مصر، أو ضع بروكسي مصري شغال عند الحاجة

COURSES = {
    "js": {"title": "📜 جافا اسكربت (JavaScript)", "levels": 90, "mode": "qureo"},
    "py": {"title": "🐍 بايثون (Python)", "levels": 25, "mode": "qureo"},
    "fin": {"title": "💰 الثقافة المالية", "levels": 1, "mode": "sprix",
            "card_title": "الثقافة المالية", "card_btn": ["كمّل", "كمل", "ابدأ", "ابدأ التعلم"]},
    "tofas": {"title": "📝 امتحان توفاس", "levels": 1, "mode": "qureo"},
}

bot = telebot.TeleBot(TOKEN)
BOT_USERNAME = bot.get_me().username

if GEMINI_KEY and "ضع_" not in GEMINI_KEY:
    genai.configure(api_key=GEMINI_KEY)
    gemini_model = genai.GenerativeModel("gemini-2.5-flash")
else:
    gemini_model = None

# ==================== تنسيق الأزرار ====================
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

# ==================== قاعدة البيانات ====================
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
                "grade": "", "edu": "", "sub": "",
                "solved": {"js": 0, "py": 0, "fin": 0, "tofas": 0},
                "code": "", "cost": 1, "joined": int(time.time()),
            }
            save_db()
        else:
            u = db["users"][s]; changed = False
            for k, v in [("free_left", FREE_TRIAL), ("subscribed", False), ("unlimited", False), ("chances", 0), ("grade", ""), ("edu", ""), ("sub", "")]:
                if k not in u: u[k] = v; changed = True
            if "solved" not in u or not isinstance(u.get("solved"), dict):
                u["solved"] = {"js": 0, "py": 0, "fin": 0, "tofas": 0}; changed = True
            if user_obj:
                name = user_obj.first_name
                un = f"@{user_obj.username}" if user_obj.username else "بدون يوزر"
                if name and u.get("name") != name: u["name"] = name; changed = True
                if u.get("username") != un: u["username"] = un; changed = True
            if int(uid) == OWNER_ID: u["unlimited"] = True
            if changed: save_db()
        return db["users"][s]

def is_banned(uid): return str(uid) in [str(x) for x in db.get("banned", [])]
def is_owner(uid):
    try: return int(uid) == OWNER_ID
    except Exception: return False
def is_admin(uid):
    if is_owner(uid): return True
    return str(uid) in [str(x) for x in db.get("admins", [])]
def is_unlimited(uid, u=None):
    if is_owner(uid) or is_admin(uid): return True
    if u is None: u = db["users"].get(str(uid), {})
    return bool(u.get("unlimited"))
def user_total_solved(u):
    try: return sum(int(v or 0) for v in (u.get("solved") or {}).values())
    except Exception: return 0

def is_subscribed_channels(uid):
    if is_admin(uid): return True
    try:
        ch = bot.get_chat_member(CHANNEL_USERNAME, uid).status in ["member", "administrator", "creator"]
        gr = bot.get_chat_member(GROUP_USERNAME, uid).status in ["member", "administrator", "creator"]
        return ch and gr
    except Exception:
        return True

# ==================== محرك المتصفح والذكاء الاصطناعي ====================
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
STEALTH_JS = "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});"

def find_binary(name):
    p = shutil.which(name)
    if p: return p
    for base in ["/usr/bin/", "/usr/local/bin/", "/data/data/com.termux/files/usr/bin/"]:
        if os.path.exists(base + name): return base + name
    return None

def find_chrome():
    for n in ("google-chrome", "chromium", "chromium-browser", "chrome"):
        p = find_binary(n)
        if p: return p
    return None

def test_proxy(proxy_url, timeout=10):
    try:
        r = requests.get("https://api.ipify.org", proxies={"http": proxy_url, "https": proxy_url}, timeout=timeout)
        return r.status_code == 200
    except Exception:
        return False

def ask_ai(prompt):
    if not gemini_model: return ""
    try:
        resp = gemini_model.generate_content(prompt[:1800])
        return resp.text.strip()
    except Exception as e:
        print("Gemini err:", e, flush=True)
        return ""

def make_driver(headless=True):
    opts = Options()
    chromium = find_chrome()
    if chromium: opts.binary_location = chromium
    args = ["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage",
            "--disable-gpu", "--window-size=1280,900", "--lang=ar-EG",
            "--disable-blink-features=AutomationControlled", "--user-agent=" + UA]
    if PROXY: args.append(f"--proxy-server={PROXY}")
    if headless: args.append("--headless=new")
    for a in args: opts.add_argument(a)
    chromedriver = find_binary("chromedriver")
    svc = Service(executable_path=chromedriver) if chromedriver else Service()
    d = webdriver.Chrome(service=svc, options=opts)
    d.set_page_load_timeout(60)
    try: d.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": STEALTH_JS})
    except Exception: pass
    return d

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
    return "
".join(parts)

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

def fill_login_here(driver, code, password):
    try: inputs = driver.find_elements(By.TAG_NAME, "input")
    except Exception: inputs = []
    t_in, p_in = [], []
    for i in inputs:
        try:
            typ = (i.get_attribute("type") or "").lower()
            blob = (typ + " " + (i.get_attribute("placeholder") or "") + " " + (i.get_attribute("name") or "")).lower()
            if typ == "password" or "pass" in blob or "كلمة" in blob: p_in.append(i)
            elif typ in ("text", "email", "number", "tel", ""): t_in.append(i)
        except Exception: continue
    if not (t_in and p_in): return False
    try:
        t_in[0].clear(); t_in[0].send_keys(code)
        p_in[0].clear(); p_in[0].send_keys(password)
        time.sleep(0.5)
        p_in[0].send_keys(Keys.ENTER)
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
    for _ in range(20):
        try:
            if driver.execute_script("return document.readyState") == "complete": break
        except Exception: pass
        time.sleep(1)
    time.sleep(2)

def is_blocked(driver):
    t = frames_text(driver).lower()
    return any(x in t for x in ["error 403", "request blocked", "403 forbidden", "access denied"])

def get_real_chapters(driver):
    txt = frames_text(driver)
    m = re.search(r'(\d+)\s*/\s*(\d+)', txt)
    if "عدد الفصول المكتملة" in txt and m:
        return int(m.group(1)), int(m.group(2))
    return None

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
return '';
"""

SUCCESS_WORDS = ["إجابة صحيحة", "أحسنت", "ممتاز", "نجحت", "رائع", "تم الحل", "✅", "✔"]
FAIL_WORDS = ["إجابة خاطئة", "حاول مرة أخرى", "غير صحيح", "خطأ", "❌", "✖"]

def _answer_exercise(driver):
    txt = frames_text(driver)
    def try_editor(d):
        kind = d.execute_script("if(document.querySelector('textarea'))return 'ta';if(document.querySelector('.CodeMirror'))return 'cm';if(document.querySelector('.monaco-editor'))return 'mo';return null;")
        if not kind: return False
        code = ask_ai(f"حل تمرين البرمجة التالي. أعطني الكود فقط بدون شرح وبدون علامات كود.

{txt[-1400:]}")
        if not code: return False
        code = re.sub(r'^```[a-zA-Z]*
|
```$', '', code.strip())
        if kind == "ta":
            d.execute_script("const ta=document.querySelector('textarea');ta.value=arguments[0];ta.dispatchEvent(new Event('input',{bubbles:true}));", code)
        elif kind == "cm":
            d.execute_script("document.querySelector('.CodeMirror').CodeMirror.setValue(arguments[0]);", code)
        elif kind == "mo":
            d.execute_script("if(window.monaco&&monaco.editor)monaco.editor.getModels()[0].setValue(arguments[0]);", code)
        time.sleep(0.5)
        click_here(d, ["تشغيل", "تحقق", "Run", "Check", "Submit", "إرسال", "تأكيد"])
        return True
    if in_frames(driver, try_editor): time.sleep(2); return True

    def try_mcq(d):
        opts = d.execute_script("const o=[];document.querySelectorAll('div,button,label,li').forEach(e=>{const t=(e.innerText||'').trim();if(/^[A-D]\s*[\)\.\-]/.test(t)&&t.length<300)o.push(t);});return [...new Set(o)].slice(0,6);")
        if not opts: return False
        raw = (ask_ai(f"اختر الحرف الصحيح A/B/C/D فقط:
{txt[-1200:]}
" + "
".join(opts)) or "").upper()
        L = next((c for c in raw if c in "ABCD"), "A")
        d.execute_script("const L=arguments[0];for(const e of document.querySelectorAll('div,button,label,li')){if(new RegExp('^'+L+'[\s\)\.\-]').test((e.innerText||'').trim())){e.click();break;}}", L)
        time.sleep(0.5)
        click_here(d, ["تحقق", "تأكيد", "التالي", "Submit", "Check"])
        return True
    if in_frames(driver, try_mcq): time.sleep(2); return True

    def try_choices(d):
        ch = d.execute_script("const bad=['خروج','رجوع','ابدأ','كمّل','التالي','تحقق','تأكيد'];const o=[];document.querySelectorAll('button,[role=button],li,label,.option').forEach(e=>{const t=(e.innerText||'').trim();if(t.length>1&&t.length<150&&!bad.some(b=>t.includes(b))&&e.children.length<=3)o.push(t);});return [...new Set(o)].slice(0,8);")
        if not ch: return False
        raw = ask_ai(f"أجب برقم الإجابة الصحيحة فقط:
{txt[-1200:]}
" + "
".join(f"{i+1}. {c}" for i, c in enumerate(ch))) or "1"
        nums = re.findall(r'\d+', raw)
        idx = max(0, min(len(ch) - 1, (int(nums[0]) if nums else 1) - 1))
        d.execute_script("const w=arguments[0];const el=Array.from(document.querySelectorAll('button,[role=button],li,label,.option')).find(e=>(e.innerText||'').trim()===w);if(el)el.click();", ch[idx])
        time.sleep(0.5)
        return True
    if in_frames(driver, try_choices): time.sleep(2); return True
    return False

def solve_course(code, password, course_keys, progress, job, quota, chat_id):
    stats = {"levels": 0, "questions": 0, "stopped": False, "error": None}
    if not SELENIUM_OK:
        stats["error"] = "مكتبة selenium غير مثبتة على السيرفر"; return stats
    if not gemini_model:
        stats["error"] = "مفتاح الذكاء الاصطناعي GEMINI_KEY غير مضاف في الكود"; return stats

    driver = None
    try:
        if PROXY:
            progress("🔍 جاري اختبار البروكسي...", force=True)
            if not test_proxy(PROXY):
                stats["error"] = "البروكسي المتصل به متوقف حالياً."; return stats

        progress("🌐 جاري فتح المنصة...", force=True)
        driver = make_driver(headless=True)
        goto_and_wait(driver, SPRIX_URL)
        if is_blocked(driver):
            stats["error"] = "المنصة محظورة على هذا السيرفر (Error 403). تحتاج بروكسي مصري."; return stats

        progress("🔑 جاري تسجيل الدخول بحساب الطالب...", force=True)
        do_login(driver, code, password)
        time.sleep(5)
        maybe_new_tab(driver, driver.window_handles)

        for key in course_keys:
            if job.get("stop"): stats["stopped"] = True; break
            cfg = COURSES[key]
            cap = min(int(cfg["levels"]), int(quota))

            if cfg["mode"] == "sprix":
                progress(f"📚 جاري فتح {cfg['title']}...", force=True)
                old = driver.window_handles
                r = in_frames(driver, lambda d: bool(d.execute_script(CARD_BTN_JS, cfg["card_title"], cfg["card_btn"])))
                if not r:
                    stats["error"] = "لم يتم العثور على زر بدء الثقافة المالية في حسابك."; break
                time.sleep(5); maybe_new_tab(driver, old)
            else:
                progress(f"📚 جاري فتح {cfg['title']} على Qureo...", force=True)
                goto_and_wait(driver, QUREO_URL)
                time.sleep(3)
                if fill_login_here(driver, code, password): time.sleep(5)
                maybe_new_tab(driver, driver.window_handles)

            click_all(driver, ["بدء التعلم", "ابدأ", "كمّل", "كمل"])
            time.sleep(4)

            start_ch = get_real_chapters(driver)
            start_ch0 = start_ch[0] if start_ch else 0
            solved = 0; last = ""; stuck = 0

            while solved < cap:
                if job.get("stop"): stats["stopped"] = True; break
                txt = frames_text(driver)
                ch = get_real_chapters(driver)
                if ch: stats["levels"] = max(stats["levels"], ch[0] - start_ch0)
                stats["questions"] = solved

                progress(
                    f"⏳ <b>جاري الحل الآن...</b>
"
                    f"📚 المادة: <b>{cfg['title']}</b>
"
                    f"✅ تم حل: <b>{solved}</b> سؤال | <b>{stats['levels']}</b> مستوى"
                )

                if txt == last:
                    if click_all(driver, ["التالي", "متابعة", "Next", "Continue"]):
                        time.sleep(2); stuck = 0; continue
                    time.sleep(1.5); stuck += 1
                    if stuck >= 15: break
                    continue

                last = txt; stuck = 0
                if any(w in txt for w in SUCCESS_WORDS):
                    click_all(driver, ["التالي", "متابعة", "Next", "Continue"])
                    solved += 1; time.sleep(2); continue
                if any(w in txt for w in FAIL_WORDS):
                    time.sleep(1); continue

                _answer_exercise(driver)
                time.sleep(2)

        return stats
    except Exception as e:
        traceback.print_exc()
        stats["error"] = f"خطأ أثناء التشغيل: {e}"
        return stats
    finally:
        if driver:
            try: driver.quit()
            except Exception: pass

# ==================== إدارة المهام والتقدم ====================
def stop_kb():
    m = types.InlineKeyboardMarkup(); m.add(rbtn("⏹ إيقاف الحل", callback_data="stop_solve")); return m

def back_main_kb():
    m = types.InlineKeyboardMarkup(); m.add(bbtn("🔙 رجوع للقائمة الرئيسية", callback_data="back_main")); return m

def _job_thread(uid, chat_id, msg_id, code, password, course_keys, quota):
    job = active_jobs.get(uid) or {"stop": False}
    last_edit = [0.0]
    def progress(text, force=False):
        now = time.time()
        if not force and now - last_edit[0] < 2.0: return
        last_edit[0] = now
        try: bot.edit_message_text(text, chat_id, msg_id, parse_mode="HTML", reply_markup=stop_kb())
        except Exception: pass

    stats = solve_course(code, password, course_keys, progress, job, quota, chat_id)
    with jobs_lock: active_jobs.pop(uid, None)

    with db_lock:
        u = get_user(uid)
        main_key = course_keys[0]
        u["solved"][main_key] = int(u["solved"].get(main_key, 0)) + int(stats.get("levels", 0))
        db["total_solved"] = int(db.get("total_solved", 0)) + int(stats.get("levels", 0))
        if not is_unlimited(uid, u) and not u.get("subscribed") and stats.get("levels", 0) > 0:
            used = int(stats["levels"])
            fl = int(u.get("free_left", 0))
            u["free_left"] = max(0, fl - used)
        save_db()

    status_hdr = "⏹ <b>تم إيقاف الحل</b>" if stats.get("stopped") else (f"⚠️ <b>تنبيه:</b> {html.escape(str(stats['error']))}" if stats.get("error") else "✅ <b>تم الانتهاء بنجاح!</b>")
    res_txt = (f"{status_hdr}

"
               f"📊 تم حل: <b>{stats.get('levels', 0)}</b> مستوى | <b>{stats.get('questions', 0)}</b> سؤال
"
               f"📈 إجمالي مستوياتك: <b>{user_total_solved(u)}</b>")
    try: bot.edit_message_text(res_txt, chat_id, msg_id, parse_mode="HTML", reply_markup=back_main_kb())
    except Exception: bot.send_message(chat_id, res_txt, parse_mode="HTML", reply_markup=back_main_kb())

# ==================== القوائم والأزرار المدمجة ====================
def main_menu(uid=None, u=None):
    m = types.InlineKeyboardMarkup(row_width=2)
    m.add(
        gbtn("أولى باكالوريا", callback_data="grade_1"),
        gbtn("تانية باكالوريا", callback_data="grade_2")
    )
    m.add(
        bbtn("امتحان توفاس", callback_data="sub_tofas"),
        bbtn("حسابي", callback_data="my_account")
    )
    m.add(
        ybtn("الرصيد والأسعار", callback_data="my_balance"),
        ybtn("ادع صحابك", callback_data="invite_friends")
    )
    m.add(
        btn("👨‍💻 المطور", url=DEV_USERNAME),
        btn("💬 واتساب", url=WHATSAPP_URL)
    )
    if uid is not None and is_admin(uid):
        m.add(ybtn("⚙️ لوحة الأدمن", callback_data="adm_open"))
    return m

def edu_menu(g):
    m = types.InlineKeyboardMarkup(row_width=2)
    m.add(
        bbtn("حكومي", callback_data=f"edu_{g}_gov"),
        bbtn("أزهر", callback_data=f"edu_{g}_azhar"),
        bbtn("لغات", callback_data=f"edu_{g}_lang"),
        bbtn("فني", callback_data=f"edu_{g}_tech")
    )
    m.add(rbtn("رجوع", callback_data="back_main"))
    return m

def sub_menu(g, e):
    m = types.InlineKeyboardMarkup(row_width=1)
    m.add(gbtn("جافا اسكربت (1 نقطة)", callback_data=f"sub_{g}_{e}_js"))
    if g == "grade_2":
        m.add(
            ybtn("ثقافة مالية (1 نقطة)", callback_data=f"sub_{g}_{e}_fin"),
            gbtn("بايثون (1 نقطة)", callback_data=f"sub_{g}_{e}_py"),
            bbtn("كل المواد معاً (3 نقط)", callback_data=f"sub_{g}_{e}_all")
        )
    m.add(rbtn("رجوع", callback_data=g))
    return m

def welcome_text(u, uid):
    if is_unlimited(uid, u) or u.get("subscribed"):
        bal = "♾️ لا نهائي"
    else:
        bal = f"💰 {u.get('chances', 0)} نقطة | 🎁 تجربة: {u.get('free_left', 0)}/{FREE_TRIAL} فصول"
    return (f"🎓 <b>أهلاً بك يا {html.escape(str(u.get('name', '')))}!</b>

"
            "🤖 بوت <b>حل المنصات التعليمية</b> أوتوماتيكياً.
"
            f"💳 رصيدك: <b>{bal}</b>

"
            "👇 اختر الصف أو القسم للبدء:")

# ==================== لوحة الأدمن ====================
def admin_panel_text():
    tp = sum(int(x.get("chances", 0) or 0) for x in db["users"].values())
    return ("⚙️ <b>لوحة تحكم الأدمن</b>

"
            f"👥 المستخدمين: <b>{len(db['users'])}</b>
"
            f"🚫 المحظورين: <b>{len(db.get('banned', []))}</b>
"
            f"📊 المستويات المحلولة: <b>{db.get('total_solved', 0)}</b>
"
            f"💰 إجمالي النقط: <b>{tp}</b>")

def admin_menu():
    m = types.InlineKeyboardMarkup(row_width=2)
    m.add(gbtn("الإحصائيات", callback_data="adm_stats"), bbtn("المستخدمين", callback_data="adm_users"))
    m.add(ybtn("شحن نقط", callback_data="adm_add_pts"), ybtn("خصم نقط", callback_data="adm_sub_pts"))
    m.add(rbtn("حظر مستخدم", callback_data="adm_ban"), gbtn("فك حظر", callback_data="adm_unban"))
    m.add(bbtn("بحث مستخدم", callback_data="adm_search"), ybtn("إذاعة للكل", callback_data="adm_broadcast"))
    m.add(rbtn("رجوع للقائمة", callback_data="back_main"))
    return m

def users_list_menu(page=0):
    items = list(db["users"].items()); total = len(items)
    pages = max(1, (total + 9) // 10)
    page = max(0, min(int(page), pages - 1))
    m = types.InlineKeyboardMarkup(row_width=1)
    for uid_, info in items[page * 10:(page + 1) * 10]:
        name = str(info.get("name") or f"مستخدم {uid_}")[:18]
        pts = "♾️" if is_unlimited(uid_, info) else str(info.get("chances", 0))
        icon = "🔴" if is_banned(uid_) else "🟢"
        m.add(btn(f"{icon} {name} | {pts} نقطة", BLUE, callback_data=f"selu_view_{uid_}"))
    nav = []
    if page > 0: nav.append(bbtn("السابق", callback_data=f"upage_{page - 1}"))
    if page < pages - 1: nav.append(bbtn("التالي", callback_data=f"upage_{page + 1}"))
    if nav: m.add(*nav)
    m.add(rbtn("رجوع للأدمن", callback_data="adm_open"))
    return m, page, pages, total

def user_view_text(tid):
    u = db["users"].get(str(tid))
    if not u: return "المستخدم غير موجود."
    return ("👤 <b>بيانات الطالب</b>

"
            f"📛 الاسم: <b>{html.escape(str(u.get('name', '')))}</b>
"
            f"🔗 اليوزر: {html.escape(str(u.get('username', '')))}
"
            f"🆔 الآيدي: <code>{tid}</code>
"
            f"💰 النقط: <b>{u.get('chances', 0)}</b> | 🎁 التجربة: <b>{u.get('free_left', 0)}</b>
"
            f"♾️ لا نهائي: <b>{'نعم' if is_unlimited(tid, u) else 'لا'}</b>
"
            f"🔢 الكود: <code>{html.escape(str(u.get('code', '') or '-'))}</code>")

def user_actions_kb(tid):
    tid = str(tid); u = db["users"].get(tid, {})
    m = types.InlineKeyboardMarkup(row_width=2)
    m.add(ybtn("شحن نقط", callback_data=f"uact_add_{tid}"), ybtn("خصم نقط", callback_data=f"uact_sub_{tid}"))
    if is_unlimited(tid, u): m.add(rbtn("إلغاء لا نهائي", callback_data=f"uact_unlimoff_{tid}"))
    else: m.add(gbtn("تفعيل لا نهائي", callback_data=f"uact_unlimon_{tid}"))
    m.add(gbtn("تصفير التجربة", callback_data=f"uact_trial_{tid}"),
          gbtn("فك الحظر", callback_data=f"uact_unban_{tid}") if is_banned(tid) else rbtn("حظر", callback_data=f"uact_ban_{tid}"))
    m.add(bbtn("رجوع للمستخدمين", callback_data="adm_users"))
    return m

# ==================== الأوامر والتفاعلات ====================
@bot.message_handler(commands=["start"])
def start_cmd(m):
    uid = m.from_user.id
    if is_banned(uid): return bot.send_message(m.chat.id, "🚫 حسابك محظور.")
    is_new = str(uid) not in db["users"]
    u = get_user(uid, m.from_user); user_states.pop(uid, None)
    if is_new:
        parts = (m.text or "").split()
        if len(parts) > 1 and parts[1].isdigit() and parts[1] != str(uid) and parts[1] in db["users"]:
            inv = db["users"][parts[1]]; inv["refs"] = int(inv.get("refs", 0)) + 1; save_db()
            try: bot.send_message(int(parts[1]), f"🎉 انضم صديق جديد عبر رابطك! دعواتك: {inv['refs']}")
            except Exception: pass
        try: bot.send_message(OWNER_ID, f"🔔 <b>مستخدم جديد:</b> {html.escape(u['name'])} | <code>{uid}</code>", parse_mode="HTML")
        except Exception: pass

    if not is_subscribed_channels(uid):
        mk = types.InlineKeyboardMarkup(row_width=1)
        mk.add(
            bbtn("اشترك في القناة 📢", url=f"https://t.me/{CHANNEL_USERNAME.replace('@','')}"),
            bbtn("انضم للجروب 👥", url=f"https://t.me/{GROUP_USERNAME.replace('@','')}"),
            gbtn("تم الاشتراك ✅", callback_data="check_sub")
        )
        return bot.send_message(m.chat.id, "⚠️ <b>يرجى الاشتراك في القناة والجروب أولاً لاستخدام البوت:</b>", parse_mode="HTML", reply_markup=mk)

    bot.send_message(m.chat.id, welcome_text(u, uid), parse_mode="HTML", reply_markup=main_menu(uid, u))

@bot.message_handler(commands=["admin"])
def open_admin(m):
    if is_admin(m.from_user.id):
        admin_states.pop(m.from_user.id, None)
        bot.send_message(m.chat.id, admin_panel_text(), parse_mode="HTML", reply_markup=admin_menu())

@bot.message_handler(commands=["stop"])
def stop_cmd(m):
    job = active_jobs.get(m.from_user.id)
    if job: job["stop"] = True; bot.send_message(m.chat.id, "⏹ جاري إيقاف الحل...")

@bot.callback_query_handler(func=lambda c: c.data == "stop_solve")
def stop_solve_cb(c):
    job = active_jobs.get(c.from_user.id)
    if job: job["stop"] = True; bot.answer_callback_query(c.id, "⏹ جاري الإيقاف...")
    else: bot.answer_callback_query(c.id, "لا توجد جلسة نشطة", show_alert=True)

@bot.callback_query_handler(func=lambda c: c.data.startswith(("adm_", "selu_", "uact_", "upage_")))
def adm_callbacks(c):
    uid = c.from_user.id
    if not is_admin(uid): return bot.answer_callback_query(c.id, "❌ للأدمن فقط", show_alert=True)
    data = c.data; chat_id = c.message.chat.id; msg_id = c.message.message_id
    bot.answer_callback_query(c.id)
    def edit(t, kb=None):
        try: bot.edit_message_text(t, chat_id, msg_id, parse_mode="HTML", reply_markup=kb)
        except Exception: bot.send_message(chat_id, t, parse_mode="HTML", reply_markup=kb)

    if data in ("adm_open", "adm_stats"):
        admin_states.pop(uid, None); return edit(admin_panel_text(), admin_menu())
    if data == "adm_users" or data.startswith("upage_"):
        page = int(data.split("_")[1]) if data.startswith("upage_") else 0
        mk, p, pgs, tot = users_list_menu(page)
        return edit(f"👥 <b>المستخدمين ({tot})</b> — صفحة {p+1}/{pgs}", mk)
    if data.startswith("selu_view_"):
        tid = data.split("_")[2]
        return edit(user_view_text(tid), user_actions_kb(tid))
    if data in ("adm_add_pts", "adm_sub_pts"):
        admin_states[uid] = {"step": "wait_pts_id", "act": "add" if data == "adm_add_pts" else "sub"}
        return bot.send_message(chat_id, "🆔 أرسل <b>آيدي المستخدم</b>:", parse_mode="HTML")
    if data in ("adm_ban", "adm_unban"):
        admin_states[uid] = {"step": "wait_ban", "act": "ban" if data == "adm_ban" else "unban"}
        return bot.send_message(chat_id, "🆔 أرسل <b>آيدي المستخدم</b>:", parse_mode="HTML")
    if data == "adm_search":
        admin_states[uid] = {"step": "wait_search"}
        return bot.send_message(chat_id, "🔍 أرسل <b>آيدي المستخدم</b> أو اسمه:", parse_mode="HTML")
    if data == "adm_broadcast":
        admin_states[uid] = {"step": "wait_msg"}
        return bot.send_message(chat_id, "📢 أرسل <b>نص الإذاعة</b>:", parse_mode="HTML")
    if data.startswith("uact_"):
        _, act, tid = data.split("_", 2)
        u = db["users"].get(tid)
        if not u: return
        if act in ("add", "sub"):
            admin_states[uid] = {"step": "wait_pts", "act": act, "tid": tid}
            return bot.send_message(chat_id, "💰 أرسل عدد النقط:")
        if act == "unlimon": u["unlimited"] = True
        elif act == "unlimoff": u["unlimited"] = False
        elif act == "trial": u["free_left"] = FREE_TRIAL
        elif act == "ban": db["banned"].append(tid)
        elif act == "unban": db["banned"] = [x for x in db["banned"] if str(x) != tid]
        save_db()
        return edit(user_view_text(tid), user_actions_kb(tid))

@bot.callback_query_handler(func=lambda c: True)
def main_callbacks(c):
    uid = c.from_user.id
    if is_banned(uid): return bot.answer_callback_query(c.id, "🚫 حسابك محظور", show_alert=True)
    u = get_user(uid, c.from_user); chat_id = c.message.chat.id; msg_id = c.message.message_id
    def edit(t, kb=None):
        try: bot.edit_message_text(t, chat_id, msg_id, parse_mode="HTML", reply_markup=kb)
        except Exception: bot.send_message(chat_id, t, parse_mode="HTML", reply_markup=kb)

    data = c.data
    edus = {"gov": "حكومي", "azhar": "أزهر", "lang": "لغات", "tech": "فني"}
    subs = {"js": "جافا اسكربت", "fin": "ثقافة مالية", "py": "بايثون", "all": "كل المواد"}

    if data == "check_sub":
        if is_subscribed_channels(uid):
            bot.answer_callback_query(c.id, "✅ تم التحقق!")
            return edit(welcome_text(u, uid), main_menu(uid, u))
        return bot.answer_callback_query(c.id, "❌ لم تشترك بعد!", show_alert=True)

    bot.answer_callback_query(c.id)
    if data == "back_main":
        user_states.pop(uid, None)
        return edit(welcome_text(u, uid), main_menu(uid, u))

    if data in ("grade_1", "grade_2"):
        g_name = "أولى باكالوريا" if data == "grade_1" else "تانية باكالوريا"
        return edit(f"🎓 <b>{g_name}</b>
اختر نوع التعليم:", edu_menu(data))

    if data.startswith("edu_"):
        p = data.split("_"); g_code, e_code = f"{p[1]}_{p[2]}", p[3]
        g_name = "أولى باكالوريا" if g_code == "grade_1" else "تانية باكالوريا"
        return edit(f"🎓 <b>{g_name} ({edus.get(e_code,'')})</b>
اختر المادة:", sub_menu(g_code, e_code))

    if data.startswith("sub_"):
        if uid in active_jobs:
            return bot.send_message(chat_id, "⏳ لديك جلسة حل شغالة حالياً.")
        cost = 3 if data.endswith("_all") else 1
        has_free = int(u.get("free_left", 0)) > 0
        if not is_unlimited(uid, u) and not u.get("subscribed") and u.get("chances", 0) < cost and not has_free:
            mk = types.InlineKeyboardMarkup(row_width=1)
            mk.add(gbtn("تواصل لشحن النقط (تليجرام)", url=DEV_USERNAME), bbtn("واتساب", url=WHATSAPP_URL), rbtn("رجوع", callback_data="back_main"))
            return edit("❌ <b>انتهت التجربة المجانية ولا يوجد رصيد كافٍ!</b>

💵 المادة الواحدة: 1 نقطة (50 جنيه)
📚 كل المواد: 3 نقط (100 جنيه)", mk)

        if data == "sub_tofas":
            u["grade"], u["edu"], u["sub"] = "امتحان توفاس", "", ""
            course_keys = ["tofas"]; title = "امتحان توفاس"
        else:
            p = data.split("_")
            u["grade"] = "أولى باكالوريا" if p[2] == "1" else "تانية باكالوريا"
            u["edu"], u["sub"] = edus.get(p[3], ""), subs.get(p[4], "")
            course_keys = ["js", "fin", "py"] if p[4] == "all" else [p[4]]
            title = f"{u['grade']} ({u['edu']}) - {u['sub']}"

        u["cost"] = cost; save_db()
        user_states[uid] = {"step": "wait_code", "courses": course_keys}
        return edit(f"✅ تم اختيار: <b>{title}</b>

📝 أرسل الآن <b>كود الطالب (Login ID)</b>:", back_main_kb())

    if data == "my_balance":
        mk = types.InlineKeyboardMarkup(row_width=1)
        mk.add(gbtn("شحن عبر تليجرام", url=DEV_USERNAME), bbtn("شحن عبر واتساب", url=WHATSAPP_URL), rbtn("رجوع", callback_data="back_main"))
        return edit(f"💰 <b>رصيدك:</b> {u.get('chances', 0)} نقطة
🎁 <b>التجربة المجانية المتبقية:</b> {u.get('free_left', 0)} فصول

"
                    "📋 <b>الأسعار:</b>
🔹 المادة الواحدة: <b>1 نقطة</b> (50 جنيه)
📚 كل المواد: <b>3 نقط</b> (100 جنيه)", mk)

    if data == "my_account":
        solved = u.get("solved") or {}
        return edit(f"👤 <b>بيانات حسابك</b>

🆔 الآيدي: <code>{uid}</code>
💰 النقط: <b>{u.get('chances', 0)}</b>
"
                    f"📊 المحلول: جافا {solved.get('js',0)} | بايثون {solved.get('py',0)} | مالية {solved.get('fin',0)}
"
                    f"🔢 كود الطالب: <code>{u.get('code') or 'غير مسجل'}</code>", back_main_kb())

    if data == "invite_friends":
        return edit(f"📢 <b>شارك البوت مع أصدقائك!</b>

🔗 رابطك:
<code>https://t.me/{BOT_USERNAME}?start={uid}</code>

👥 الدعوات: <b>{u.get('refs', 0)}</b>", back_main_kb())

@bot.message_handler(func=lambda m: m.from_user.id in admin_states)
def adm_inputs(m):
    uid = m.from_user.id; st = admin_states.get(uid)
    if not st or not is_admin(uid): return
    txt = (m.text or "").strip(); step = st.get("step")

    if step == "wait_pts_id" and txt.isdigit() and txt in db["users"]:
        admin_states[uid] = {"step": "wait_pts", "act": st["act"], "tid": txt}
        return bot.send_message(m.chat.id, "💰 أرسل عدد النقط:")
    if step == "wait_pts" and txt.isdigit():
        tid = st["tid"]; pts = int(txt); u = db["users"][tid]
        u["chances"] = u.get("chances", 0) + pts if st["act"] == "add" else max(0, u.get("chances", 0) - pts)
        save_db(); admin_states.pop(uid, None)
        return bot.send_message(m.chat.id, f"✅ تم التحديث. رصيد الطالب الآن: {u['chances']}", reply_markup=admin_menu())
    if step == "wait_ban" and txt.isdigit():
        if st["act"] == "ban": db["banned"].append(txt)
        else: db["banned"] = [x for x in db["banned"] if str(x) != txt]
        save_db(); admin_states.pop(uid, None)
        return bot.send_message(m.chat.id, "✅ تم.", reply_markup=admin_menu())
    if step == "wait_search":
        admin_states.pop(uid, None)
        for k, v in db["users"].items():
            if txt == k or txt.lower() in str(v.get("name", "")).lower():
                return bot.send_message(m.chat.id, user_view_text(k), parse_mode="HTML", reply_markup=user_actions_kb(k))
        return bot.send_message(m.chat.id, "❌ غير موجود.")
    if step == "wait_msg":
        admin_states.pop(uid, None); s = 0
        for k in list(db["users"].keys()):
            try: bot.send_message(int(k), txt); s += 1
            except Exception: pass
        return bot.send_message(m.chat.id, f"✅ تم الإرسال لـ {s} مستخدم.")
    admin_states.pop(uid, None)

@bot.message_handler(func=lambda m: m.from_user.id in user_states)
def login_steps(m):
    uid = m.from_user.id
    if is_banned(uid): return
    u = get_user(uid, m.from_user); st = user_states.get(uid)
    if st.get("step") == "wait_code":
        u["code"] = (m.text or "").strip(); save_db()
        user_states[uid] = {"step": "wait_pass", "courses": st["courses"]}
        return bot.send_message(m.chat.id, "🔒 أرسل الآن <b>كلمة المرور (الباسورد)</b>:
<i>(سيتم حذفها تلقائياً للأمان)</i>", parse_mode="HTML")
    if st.get("step") == "wait_pass":
        pw = (m.text or "").strip(); course_keys = st["courses"]
        try: bot.delete_message(m.chat.id, m.message_id)
        except Exception: pass
        user_states.pop(uid, None)

        cost = u.get("cost", 1)
        has_free = int(u.get("free_left", 0)) > 0
        if not is_unlimited(uid, u) and not u.get("subscribed") and not has_free:
            if u.get("chances", 0) < cost: return bot.send_message(m.chat.id, "❌ رصيدك غير كافٍ.")
            u["chances"] -= cost; save_db()

        quota = 10**6 if (is_unlimited(uid, u) or u.get("subscribed") or u.get("chances", 0) > 0) else int(u.get("free_left", 0))
        msg = bot.send_message(m.chat.id, "⏳ <b>جاري بدء الجلسة والدخول للمنصة...</b>", parse_mode="HTML", reply_markup=stop_kb())
        with jobs_lock: active_jobs[uid] = {"stop": False}
        threading.Thread(target=_job_thread, args=(uid, m.chat.id, msg.message_id, u["code"], pw, course_keys, quota), daemon=True).start()

print("البوت المدمج يعمل الآن بنجاح...")
bot.infinity_polling()
