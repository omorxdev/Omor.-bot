import asyncio
import base64
import io
import json
import os
import re
import time
import zipfile

import aiohttp
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, BufferedInputFile
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHANNEL = os.getenv("CHANNEL_USERNAME", "@fishing8886")
CHANNEL_URL = os.getenv("CHANNEL_URL", "https://t.me/fishing8886")
GITHUB_REPOSITORY = os.environ["GITHUB_REPOSITORY"]
WORKFLOW_FILE = os.getenv("WORKFLOW_FILE", "build-apk.yml")
GITHUB_BRANCH = os.getenv("GITHUB_BRANCH", "main")
DEVELOPER = "OMOR CYBER"
API = "https://api.github.com"

def _select_github_token() -> str:
    for key in ("GITHUB_TOKEN_NEW_ON", "GITHUB_TOKEN_NEW", "GITHUB_TOKEN"):
        val = os.environ.get(key)
        if val and val.strip():
            return val.strip()
    raise RuntimeError("No GitHub token found. Set GITHUB_TOKEN_NEW_ON or GITHUB_TOKEN_NEW or GITHUB_TOKEN")

GITHUB_TOKEN = _select_github_token()

HEADERS = {
    "Authorization": f"Bearer {GITHUB_TOKEN}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}

dp = Dispatcher(storage=MemoryStorage())
build_lock = asyncio.Lock()

class BuildForm(StatesGroup):
    html = State()
    app_name = State()
    version = State()

def join_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📢 Join Channel", url=CHANNEL_URL)],
        [InlineKeyboardButton(text="✅ Verify", callback_data="verify_join")]
    ])

def home_text():
    return (
        "👋 স্বাগতম OMOR CYBER APK BUILDER-এ!\n\n"
        "HTML ফাইল থেকে Android APK তৈরি করুন।\n\n"
        "👨‍💻 Developer: OMOR CYBER\n"
        "📢 Channel: @fishing8886"
    )

async def is_member(bot: Bot, user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(CHANNEL, user_id)
        return member.status in ("member", "administrator", "creator")
    except Exception:
        return False

async def gh(session: aiohttp.ClientSession, method: str, url: str, **kwargs):
    async with session.request(method, url, headers=HEADERS, **kwargs) as r:
        body = await r.text()
        if r.status == 404:
            raise FileNotFoundError(f"GitHub resource not found (404): {url}")
        if r.status == 403:
            raise PermissionError(f"GitHub permission denied (403): {body[:300]}")
        if r.status >= 300:
            raise RuntimeError(f"GitHub API error {r.status}: {body[:500]}")
        if not body:
            return None
        try:
            return json.loads(body)
        except Exception:
            return body

@dp.message(CommandStart())
async def start(message: Message, state: FSMContext, bot: Bot):
    await state.clear()
    if await is_member(bot, message.from_user.id):
        await message.answer(home_text() + "\n\n📄 প্রথমে আপনার HTML ফাইল (.html) পাঠান।")
        await state.set_state(BuildForm.html)
    else:
        await message.answer(home_text() + "\n\nবট ব্যবহার করতে আগে আমাদের চ্যানেলে Join করুন।", reply_markup=join_keyboard())

@dp.callback_query(F.data == "verify_join")
async def verify(call: CallbackQuery, state: FSMContext, bot: Bot):
    if await is_member(bot, call.from_user.id):
        await call.answer("Verification successful!", show_alert=True)
        await call.message.edit_text(home_text() + "\n\n📄 এখন আপনার HTML ফাইল (.html) পাঠান।")
        await state.set_state(BuildForm.html)
    else:
        await call.answer("আপনি এখনো চ্যানেলে Join করেননি। Join করে আবার Verify চাপুন।", show_alert=True)

@dp.message(BuildForm.html, F.document)
async def receive_html(message: Message, state: FSMContext, bot: Bot):
    if not await is_member(bot, message.from_user.id):
        await state.clear()
        return await message.answer("চ্যানেলে Join করে /start দিন।", reply_markup=join_keyboard())
    doc = message.document
    name = (doc.file_name or "").lower()
    if not name.endswith((".html", ".htm")):
        return await message.answer("শুধু .html অথবা .htm ফাইল পাঠান।")
    if doc.file_size and doc.file_size > 5 * 1024 * 1024:
        return await message.answer("HTML ফাইল সর্বোচ্চ 5 MB হতে পারবে।")
    f = await bot.get_file(doc.file_id)
    stream = io.BytesIO()
    await bot.download_file(f.file_path, destination=stream)
    data = stream.getvalue()
    if not data or len(data) > 5 * 1024 * 1024:
        return await message.answer("ফাইলটি খালি অথবা 5 MB-এর বেশি।")
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return await message.answer("HTML ফাইলটি UTF-8 encoding-এ সেভ করে আবার পাঠান।")
    await state.update_data(html=data, original_name=doc.file_name)
    await state.set_state(BuildForm.app_name)
    await message.answer("✅ HTML ফাইল পেয়েছি।\n\nএখন আপনার APK-এর নাম লিখুন।")

@dp.message(BuildForm.html)
async def need_file(message: Message):
    await message.answer("প্রথমে একটি HTML ফাইল (.html) Document হিসেবে পাঠান।")

@dp.message(BuildForm.app_name)
async def receive_app_name(message: Message, state: FSMContext):
    app_name = (message.text or "").strip()
    if not app_name or len(app_name) > 40 or any(ord(c) < 32 for c in app_name):
        return await message.answer("অ্যাপের নাম 1–40 অক্ষরের মধ্যে লিখুন।")
    await state.update_data(app_name=app_name)
    await state.set_state(BuildForm.version)
    await message.answer("এখন APK-এর Version Name লিখুন। উদাহরণ: 1.0 অথবা 1.2.3")

@dp.message(BuildForm.version)
async def receive_version(message: Message, state: FSMContext, bot: Bot):
    version = (message.text or "").strip()
    if not re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){0,2}", version):
        return await message.answer("সঠিক Version দিন। উদাহরণ: 1.0 অথবা 2.1.0")
    data = await state.get_data()
    await state.clear()
    status = await message.answer("⏳ Build request তৈরি হচ্ছে... অনুগ্রহ করে অপেক্ষা করুন।")
    async with build_lock:
        try:
            apk = await build_apk(data["html"], data["app_name"], version, message.from_user.id, status)
            await message.answer_document(
                BufferedInputFile(apk, filename=f"{safe_filename(data['app_name'])}-{version}.apk"),
                caption=f"✅ আপনার APK তৈরি হয়েছে!\n\n📱 App: {data['app_name']}\n🔖 Version: {version}\n👨‍💻 Developer: {DEVELOPER}"
            )
        except Exception as e:
            await message.answer(f"❌ Build ব্যর্থ হয়েছে।\nকারণ: {str(e)[:700]}\n\nআবার /start দিয়ে চেষ্টা করুন।")

def safe_filename(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_-]+", "-", s).strip("-")
    return (s or "app")[:35]

async def build_apk(html: bytes, app_name: str, version: str, user_id: int, status: Message) -> bytes:
    owner, repo = GITHUB_REPOSITORY.split("/", 1)
    base = f"{API}/repos/{owner}/{repo}"
    path = f"uploads/{user_id}/index.html"
    async with aiohttp.ClientSession() as session:
        sha = None
        try:
            existing = await gh(session, "GET", f"{base}/contents/{path}?ref={GITHUB_BRANCH}")
            if isinstance(existing, dict):
                sha = existing.get("sha")
        except FileNotFoundError:
            pass
        except PermissionError as e:
            raise RuntimeError(f"GitHub permission error while checking existing HTML: {e}") from e
        payload = {
            "message": f"Upload HTML for Telegram user {user_id}",
            "content": base64.b64encode(html).decode(),
            "branch": GITHUB_BRANCH,
        }
        if sha:
            payload["sha"] = sha
        try:
            await gh(session, "PUT", f"{base}/contents/{path}", json=payload)
        except PermissionError as e:
            raise RuntimeError(f"GitHub permission denied while uploading HTML. Check token scopes (contents:write). {e}") from e
        vparts = [int(x) for x in version.split(".")]
        vparts += [0] * (3 - len(vparts))
        version_code = max(1, vparts[0] * 10000 + vparts[1] * 100 + vparts[2])
        inputs = {
            "user_id": str(user_id),
            "app_name": app_name,
            "version_name": version,
            "version_code": str(version_code),
        }
        started = int(time.time())
        try:
            await gh(session, "POST", f"{base}/actions/workflows/{WORKFLOW_FILE}/dispatches",
                     json={"ref": GITHUB_BRANCH, "inputs": inputs})
        except FileNotFoundError:
            raise RuntimeError(f"Workflow file '{WORKFLOW_FILE}' not found. Make sure .github/workflows/build-apk.yml exists.")
        except PermissionError as e:
            raise RuntimeError(f"GitHub permission denied for workflow_dispatch. Token needs actions:write. {e}") from e
        await status.edit_text("🏗️ GitHub Actions-এ APK Build চলছে...")
        run = None
        for _ in range(90):
            await asyncio.sleep(10)
            try:
                runs = await gh(session, "GET", f"{base}/actions/workflows/{WORKFLOW_FILE}/runs?per_page=15")
            except Exception:
                continue
            candidates = [r for r in runs.get("workflow_runs", [])
                          if r.get("event") == "workflow_dispatch"
                          and int(time.time()) - started < 1200
                          and r.get("created_at", "") >= time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(started - 10))]
            if candidates:
                candidates.sort(key=lambda x: x.get("created_at", ""), reverse=True)
                run = candidates[0]
                if run["status"] == "completed":
                    break
        if not run:
            raise RuntimeError("Build run পাওয়া যায়নি। GitHub Actions enabled আছে কি না দেখুন।")
        if run["conclusion"] != "success":
            raise RuntimeError(f"GitHub build failed (conclusion={run.get('conclusion')}). Logs: {run.get('html_url', '')}")
        artifacts = await gh(session, "GET", f"{base}/actions/runs/{run['id']}/artifacts")
        items = [a for a in artifacts.get("artifacts", []) if a.get("name") == "apk-output" and not a.get("expired")]
        if not items:
            raise RuntimeError("Build সম্পন্ন, কিন্তু APK artifact পাওয়া যায়নি।")
        async with session.get(items[0]["archive_download_url"], headers=HEADERS) as r:
            if r.status != 200:
                raise RuntimeError(f"Artifact download failed: HTTP {r.status}")
            archive = await r.read()
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            apk_names = [n for n in z.namelist() if n.endswith(".apk")]
            if not apk_names:
                raise RuntimeError("Artifact-এর মধ্যে APK নেই।")
            return z.read(apk_names[0])

@dp.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("প্রক্রিয়া বাতিল হয়েছে। আবার শুরু করতে /start দিন।")

async def main():
    bot = Bot(BOT_TOKEN)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
