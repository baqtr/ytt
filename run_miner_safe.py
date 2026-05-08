#!/usr/bin/env python3
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
CONFIG_FILE = APP_DIR / "config.env"
WALLET_FILE = APP_DIR / "wallet.txt"
XMRIG_DIR = APP_DIR / ".xmrig"
XMRIG_BIN = XMRIG_DIR / "xmrig"
XMRIG_CONFIG = APP_DIR / "xmrig_config.json"

PLACEHOLDERS = {
    "PUT_YOUR_XMR_RECEIVE_ADDRESS_HERE",
    "ضع_عنوان_XMR_هنا",
    "YOUR_XMR_WALLET",
    "YOUR_XMR_ADDRESS",
    "",
}


def log(msg: str) -> None:
    print(msg, flush=True)


def parse_config_env(path: Path) -> dict:
    data = {}
    if not path.exists():
        return data
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        data[key] = value
    return data


def file_or_env(cfg: dict, key: str, default: str = "") -> str:
    # الملف له أولوية حتى لا تبقى Config Vars قديمة مثل XMR_THREADS=8 تسبب crash.
    value = cfg.get(key)
    if value is not None and value.strip() not in PLACEHOLDERS:
        return value.strip()
    return os.environ.get(key, default).strip()


def env_or_file_for_wallet(cfg: dict) -> str:
    value = cfg.get("XMR_WALLET", "").strip().strip('"').strip("'")
    if value and value not in PLACEHOLDERS:
        return value

    # إذا لم يكن موجودًا في config.env، جرّب Heroku Config Var.
    value = os.environ.get("XMR_WALLET", "").strip()
    if value and value not in PLACEHOLDERS:
        return value

    # أخيرًا جرّب wallet.txt.
    if WALLET_FILE.exists():
        value = WALLET_FILE.read_text(encoding="utf-8", errors="ignore").strip()
        if value and value not in PLACEHOLDERS:
            return value
    return ""


def as_int(value: str, default: int, min_value: int, max_value: int) -> int:
    try:
        n = int(str(value).strip())
    except Exception:
        n = default
    return max(min_value, min(max_value, n))


def validate_wallet(wallet: str) -> bool:
    # عناوين Monero العادية غالبًا 95 حرفًا وتبدأ بـ 4 أو 8، والعناوين المدمجة أطول.
    if len(wallet) < 90:
        return False
    if not re.fullmatch(r"[123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz]+", wallet):
        return False
    return True


def download_xmrig(version: str) -> None:
    if XMRIG_BIN.exists():
        return
    XMRIG_DIR.mkdir(parents=True, exist_ok=True)
    archive = APP_DIR / "xmrig.tar.gz"
    url = f"https://github.com/xmrig/xmrig/releases/download/v{version}/xmrig-{version}-linux-static-x64.tar.gz"
    log(f"⬇️ Downloading XMRig {version}...")
    try:
        with urllib.request.urlopen(url, timeout=90) as resp, archive.open("wb") as out:
            shutil.copyfileobj(resp, out)
    except Exception as exc:
        log(f"❌ فشل تحميل XMRig: {exc}")
        sys.exit(1)

    try:
        with tarfile.open(archive, "r:gz") as tar:
            # Python 3.14 يطلب filter لتقليل التحذيرات.
            try:
                tar.extractall(XMRIG_DIR, filter="data")
            except TypeError:
                tar.extractall(XMRIG_DIR)
    except Exception as exc:
        log(f"❌ فشل فك الضغط: {exc}")
        sys.exit(1)
    finally:
        try:
            archive.unlink()
        except FileNotFoundError:
            pass

    found = list(XMRIG_DIR.glob("*/xmrig")) + list(XMRIG_DIR.glob("xmrig"))
    if not found:
        log("❌ لم يتم العثور على ملف xmrig بعد فك الضغط.")
        sys.exit(1)
    found[0].chmod(0o755)
    if found[0] != XMRIG_BIN:
        shutil.copy2(found[0], XMRIG_BIN)
        XMRIG_BIN.chmod(0o755)


def build_xmrig_config(wallet: str, pool: str, worker: str, threads: int, resource_percent: int, randomx_mode: str, donate_level: int) -> None:
    # إجبار Thread واحد/قليل عبر rx/0 يمنع XMRig من استخدام 8 threads تلقائيًا.
    rx_threads = list(range(threads))
    cfg = {
        "autosave": False,
        "background": False,
        "colors": True,
        "title": False,
        "randomx": {
            "init": -1,
            "init-avx2": -1,
            "mode": randomx_mode,
            "1gb-pages": False,
            "rdmsr": False,
            "wrmsr": False,
            "cache_qos": False,
            "numa": False,
            "scratchpad_prefetch_mode": 1,
        },
        "cpu": {
            "enabled": True,
            "huge-pages": False,
            "huge-pages-jit": False,
            "hw-aes": None,
            "priority": 0,
            "memory-pool": False,
            "yield": True,
            "asm": True,
            "argon2-impl": None,
            "max-threads-hint": resource_percent,
            "rx/0": rx_threads,
        },
        "opencl": {"enabled": False},
        "cuda": {"enabled": False},
        "donate-level": donate_level,
        "donate-over-proxy": 0,
        "log-file": None,
        "pools": [
            {
                "algo": "rx/0",
                "coin": "monero",
                "url": pool,
                "user": wallet,
                "pass": worker,
                "rig-id": worker,
                "nicehash": False,
                "keepalive": True,
                "enabled": True,
                "tls": False,
            }
        ],
        "retries": 5,
        "retry-pause": 10,
        "print-time": 30,
        "health-print-time": 60,
    }
    XMRIG_CONFIG.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def stream_output(proc: subprocess.Popen) -> None:
    if proc.stdout is None:
        return
    for line in proc.stdout:
        print(line, end="", flush=True)


def run_with_optional_duty_cycle(cmd: list, duty_cycle: str, percent: int, window_seconds: int) -> int:
    log("🚀 بدء تشغيل التعدين الآمن...")
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        preexec_fn=os.setsid,
    )

    # تشغيل قارئ السجل في عملية فرعية خفيفة عبر threading لتجنب حجب دورة الإيقاف/التشغيل.
    import threading

    t = threading.Thread(target=stream_output, args=(proc,), daemon=True)
    t.start()

    if duty_cycle.lower() != "on" or percent >= 100:
        return proc.wait()

    active = max(2, int(window_seconds * percent / 100))
    pause = max(1, window_seconds - active)
    log(f"🛡️ Resource Guard: active={active}s pause={pause}s average≈{percent}%")

    running = True
    while proc.poll() is None:
        if not running:
            try:
                os.killpg(proc.pid, signal.SIGCONT)
                running = True
            except ProcessLookupError:
                break
        time.sleep(active)
        if proc.poll() is not None:
            break
        try:
            os.killpg(proc.pid, signal.SIGSTOP)
            running = False
            log(f"⏸️ تقليل الاستهلاك لمدة {pause}s...")
        except ProcessLookupError:
            break
        time.sleep(pause)
    return proc.wait()


def main() -> None:
    cfg = parse_config_env(CONFIG_FILE)
    wallet = env_or_file_for_wallet(cfg)
    if not wallet or wallet in PLACEHOLDERS:
        log("❌ XMR_WALLET غير مضبوط. ضع عنوان المحفظة داخل config.env أو wallet.txt.")
        sys.exit(1)
    if not validate_wallet(wallet):
        log("⚠️ تحذير: عنوان XMR يبدو غير مكتمل. تأكد أنه عنوان Receive الصحيح.")

    pool = file_or_env(cfg, "XMR_POOL", "pool.supportxmr.com:3333")
    worker = file_or_env(cfg, "WORKER_NAME", "afdaa1")
    version = file_or_env(cfg, "XMRIG_VERSION", "6.26.0")
    safe_mode = file_or_env(cfg, "SAFE_MODE", "1") == "1"
    randomx_mode = file_or_env(cfg, "RANDOMX_MODE", "light").lower()
    if randomx_mode not in {"light", "fast", "auto"}:
        randomx_mode = "light"

    resource_percent = as_int(file_or_env(cfg, "RESOURCE_PERCENT", "25"), 25, 5, 100)
    requested_threads = as_int(file_or_env(cfg, "XMR_THREADS", "1"), 1, 1, 64)
    cpu_count = os.cpu_count() or 1
    percent_cap = max(1, math.floor(cpu_count * resource_percent / 100))
    threads = min(requested_threads, percent_cap)
    if safe_mode:
        # على Heroku نستخدم Thread واحد افتراضيًا لمنع status 137.
        threads = min(threads, 1)
        randomx_mode = "light"

    donate_level = as_int(file_or_env(cfg, "DONATE_LEVEL", "1"), 1, 0, 5)
    duty_cycle = file_or_env(cfg, "DUTY_CYCLE", "on").lower()
    duty_window = as_int(file_or_env(cfg, "DUTY_WINDOW_SECONDS", "20"), 20, 10, 120)

    log("✅ تم العثور على عنوان XMR من الملفات/الإعدادات.")
    log(f"🌐 Pool: {pool}")
    log(f"🧩 Worker: {worker}")
    log(f"🛡️ SAFE_MODE: {int(safe_mode)}")
    log(f"🧠 RandomX mode: {randomx_mode}")
    log(f"⚙️ Threads: {threads} / detected CPU threads: {cpu_count}")
    log(f"📉 Resource target: {resource_percent}%")
    log(f"⏱️ Duty cycle: {duty_cycle}")

    download_xmrig(version)
    build_xmrig_config(wallet, pool, worker, threads, resource_percent, randomx_mode, donate_level)

    cmd = [str(XMRIG_BIN), "--config", str(XMRIG_CONFIG), "--no-color"]

    # إعادة محاولة هادئة إذا خرج miner بدون قتل كامل للـ dyno.
    while True:
        code = run_with_optional_duty_cycle(cmd, duty_cycle, resource_percent, duty_window)
        log(f"⚠️ XMRig خرج بالكود: {code}")
        log("🔁 إعادة المحاولة بعد 30 ثانية بوضع آمن...")
        time.sleep(30)


if __name__ == "__main__":
    main()
