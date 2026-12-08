import asyncio
import ctypes
import datetime
import getpass
import glob
import json
import math
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
import traceback
import urllib.request
import webbrowser
from urllib.parse import quote_plus

import cv2
import edge_tts
import keyboard
import mediapipe as mp
import numpy as np
import psutil
import pyaudio
import pyautogui
import pygame
import pyperclip
import pyttsx3
import speech_recognition as sr
import wikipedia
from google import genai
from langdetect import DetectorFactory, detect

try:
    import pywhatkit
except Exception as _e:
    pywhatkit = None
    print(f"[INFO] pywhatkit unavailable ({_e}); YouTube will open a search page instead.")

IS_WINDOWS = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"

try:
    import comtypes
    from comtypes import CLSCTX_ALL
    from ctypes import POINTER, cast
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

    HAS_WIN_AUDIO = True
except Exception:
    comtypes = None
    CLSCTX_ALL = None
    POINTER = None
    cast = None
    AudioUtilities = None
    IAudioEndpointVolume = None
    HAS_WIN_AUDIO = False

try:
    import screen_brightness_control as sbc
except Exception:
    sbc = None

DetectorFactory.seed = 0 

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _load_dotenv(path):
 
    if not os.path.isfile(path):
        return
    with open(path, "r", encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            v = v.strip().strip('"').strip("'")
            if not v or v.lower().startswith("your-"):
                continue
            os.environ.setdefault(k.strip(), v)


def _is_inside(child, parent):
    try:
        child, parent = os.path.abspath(child), os.path.abspath(parent)
        return os.path.commonpath([child, parent]) == parent
    except ValueError:
        return False


def _default_data_dir():
    override = os.environ.get("ELENOVA_DATA_DIR", "").strip()
    if override:
        return os.path.abspath(os.path.expanduser(override))
    if IS_WINDOWS:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    elif IS_MAC:
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "Elenova")


_load_dotenv(os.path.join(BASE_DIR, ".env"))
DATA_DIR = _default_data_dir()
os.makedirs(DATA_DIR, exist_ok=True)
if not IS_WINDOWS:
    try:
        os.chmod(DATA_DIR, 0o700)
    except OSError:
        pass
_load_dotenv(os.path.join(DATA_DIR, ".env"))

ENV_PATH = os.path.join(DATA_DIR, ".env")
MODELS_DIR = os.path.join(BASE_DIR, "models")
FACE_PROFILES_DIR = os.path.join(DATA_DIR, "face_profiles")
FACE_BACKUP_DIR = os.path.join(DATA_DIR, "_admin_backup")
FACE_MODEL_PATH = os.path.join(DATA_DIR, "face_recognizer.yml")
FACE_LABELS_PATH = os.path.join(DATA_DIR, "face_labels.json")
MEMORY_FILE = os.path.join(DATA_DIR, "elenova_memory.json")
TEMP_AUDIO_FILE = os.path.join(DATA_DIR, "elenova_voice.mp3")
HAND_MODEL_PATH = os.path.join(MODELS_DIR, "hand_landmarker.task")
HAND_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/1/hand_landmarker.task"
)

def _env_number(name, default, cast_to=float):
    try:
        return cast_to(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default

USE_OFFLINE_LOCAL_MODEL = False
ASSISTANT_NAME = "Elenova"
USER_NAME = os.environ.get("ELENOVA_USER_NAME", "Sir")
MEMORY_RETENTION_HOURS = 48
START_GESTURES_ON_BOOT = False
USER_PREFERRED_LANGUAGE = "Auto-Detect"
CURRENT_PERSONA = "default"
VOICE_RATE = "+5%"
MIC_INDEX = None
FACE_SAMPLES = 40
FACE_MIN_HITS = 5
MAX_FACE_FAILS = 5      
FACE_FAIL_COOLDOWN = 10     

FACE_MATCH_THRESHOLD = _env_number("ELENOVA_FACE_THRESHOLD", 60.0)
CLAP_THRESHOLD = _env_number("ELENOVA_CLAP_THRESHOLD", 500, int)
GEMINI_MODEL = os.environ.get("ELENOVA_GEMINI_MODEL", "gemini-2.5-flash")
GEMINI_FALLBACK_MODELS = ["gemini-2.5-flash-lite", "gemini-2.0-flash"]

HOTKEY_REENROLL = "ctrl+alt+shift+f"
HOTKEY_CLIPBOARD = "ctrl+alt+c"
HOTKEY_GESTURE = "ctrl+alt+shift+g"
HOTKEY_QUIT = "ctrl+alt+shift+q"

PROTECTED_PROCESSES = {
    "python", "python3", "pythonw", "py", "explorer", "svchost", "csrss", "wininit", "winlogon",
    "lsass", "services", "smss", "dwm", "system", "registry", "systemd", "init", "launchd",
    "loginwindow", "bash", "sh", "zsh", "login", "sshd",
}

gesture_control_active = False
_cam_lock = threading.Lock()
_reenroll_lock = threading.Lock()
_speak_lock = threading.Lock()

HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (0, 17), (17, 18), (18, 19), (19, 20),
]

TUTOR_PROMPTS = {
    "personalized tutor": "Act as my expert {lang} tutor. Create a personalized 30-day learning plan based on my current level, goals, and available study time. Focus on practical conversation and the most useful vocabulary first.",
    "conversation practice": "Have a natural conversation with me in {lang}. Start at my level and gradually increase the difficulty. Correct my mistakes after each response and explain them simply.",
    "native speaker": "Teach me 20 common phrases that native {lang} speakers actually use in everyday conversations. Include the meaning, pronunciation, and a natural example for each.",
    "vocabulary builder": "Give me 10 high-frequency {lang} words every day. For each word, provide its meaning, pronunciation, an example sentence, and a simple memory trick.",
    "grammar tutor": "Teach me {lang} grammar as if I'm a complete beginner. Use simple explanations, real-life examples, and short exercises. Don't move to the next concept until I understand the current one.",
    "correction mode": "I'll speak sentences in {lang}. Correct every mistake, show me the natural/native version, explain what I did wrong, and give me one similar sentence to practice.",
    "immersion mode": "From now on, act as my {lang} immersion partner. Speak to me mostly in {lang}, but use English only when I genuinely need an explanation. Challenge me with real-life situations like ordering food, traveling, shopping, and job interviews.",
}

VOICE_MAP = {
    "en-us": "en-US-AriaNeural", "en-gb": "en-GB-SoniaNeural", "en-in": "en-IN-NeerjaNeural",
    "hi": "hi-IN-SwaraNeural", "ja": "ja-JP-NanamiNeural", "zh-cn": "zh-CN-XiaoxiaoNeural",
    "zh-tw": "zh-TW-HsiaoChenNeural", "fr": "fr-FR-DeniseNeural", "es": "es-ES-ElviraNeural",
    "de": "de-DE-KatjaNeural", "ru": "ru-RU-SvetlanaNeural", "ar": "ar-SA-ZariyahNeural",
    "ko": "ko-KR-SunHiNeural",
}

WEBSITES = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "chatgpt": "https://chatgpt.com",
    "github": "https://github.com",
    "wikipedia": "https://www.wikipedia.org/",
}

APPS = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "vs code": "code",
    "chrome": "chrome.exe",
    "file explorer": "explorer.exe",
    "whatsapp": "store_app",
}

WINDOWS_PROCESS_NAMES = {
    "calculator": ["CalculatorApp.exe", "calc.exe"],
    "vs code": ["Code.exe"],
    "chrome": ["chrome.exe"],
    "google chrome": ["chrome.exe"],
    "whatsapp": ["WhatsApp.exe", "WhatsApp.Root.exe"],
}

ai_client = None


def init_gemini() -> bool:
    """Create the Gemini client from GEMINI_API_KEY."""
    global ai_client
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key or key.lower().startswith("your-"):
        ai_client = None
        return False
    try:
        ai_client = genai.Client(api_key=key)
        return True
    except Exception as e:
        print(f"[Gemini Init Error]: {e}")
        ai_client = None
        return False


def prompt_for_api_key():
    """Offer to save the user's own Gemini API key to a private per-user file."""
    print("\n" + "=" * 64)
    print("Elenova needs YOUR OWN free Gemini API key for chat answers.")
    print("  1. Open https://aistudio.google.com/apikey and sign in with Google")
    print("  2. Click 'Create API key' and copy it")
    print("  3. Paste it below (input is hidden; on Windows use right-click to paste).")
    print("     Press Enter to skip.")
    print("Never share this key or commit it to GitHub.")
    print("=" * 64)
    try:
        key = getpass.getpass("Gemini API key: ").strip()
    except Exception:
        return
    if not key:
        print("[INFO] Skipped. Local commands work; chat answers are disabled.")
        return
    if not re.fullmatch(r"[A-Za-z0-9_\-.]{20,}", key):
        print("[WARNING] That does not look like a valid key. Not saved.")
        return
    lines = []
    if os.path.isfile(ENV_PATH):
        with open(ENV_PATH, "r", encoding="utf-8") as f:
            lines = [ln for ln in f.read().splitlines() if not ln.startswith("GEMINI_API_KEY=")]
    lines.append(f"GEMINI_API_KEY={key}")
    with open(ENV_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    try:
        os.chmod(ENV_PATH, 0o600)
    except OSError:
        pass
    os.environ["GEMINI_API_KEY"] = key
    print(f"[INFO] Saved to {ENV_PATH} (outside the project folder).")


init_gemini()


def _find_chrome():
    candidates = []
    if IS_WINDOWS:
        for env in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            base = os.environ.get(env)
            if base:
                candidates.append(os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"))
    elif IS_MAC:
        candidates.append("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    return next((c for c in candidates if os.path.isfile(c)), None)


_CHROME = _find_chrome()
if _CHROME:
    webbrowser.register("chrome", None, webbrowser.BackgroundBrowser(_CHROME))


def open_url(url: str):
    try:
        if _CHROME:
            webbrowser.get("chrome").open(url)
        else:
            webbrowser.open(url)
    except Exception as e:
        print(f"[Browser Error]: {e}")
        webbrowser.open(url)


try:
    pygame.mixer.init()
except Exception as _e:
    print(f"[Audio Mixer Warning]: {_e}")


def detect_language_and_voice(text: str):
    try:
        lang = detect(text).lower()
        if lang == "en":
            t = text.lower()
            if any(w in t for w in ["rupee", "lakh", "crore", "indian", "delhi", "mumbai", "kerala", "bhai", "yaar"]):
                lang = "en-in"
            elif any(w in t for w in ["mate", "quid", "colour", "flavour", "centre", "london"]):
                lang = "en-gb"
            else:
                lang = "en-us"
        return lang, VOICE_MAP.get(lang, VOICE_MAP["en-us"])
    except Exception:
        return "en-us", VOICE_MAP["en-us"]


_net_state = {"t": 0.0, "ok": False}


def has_internet(timeout=2) -> bool:
    """Cached for 15 s so every spoken sentence doesn't pay a network round-trip."""
    if time.time() - _net_state["t"] < 15:
        return _net_state["ok"]
    try:
        socket.create_connection(("8.8.8.8", 53), timeout=timeout).close()
        ok = True
    except OSError:
        ok = False
    _net_state.update(t=time.time(), ok=ok)
    return ok


async def _generate_speech(text: str, filename: str):
    _, voice = detect_language_and_voice(text)
    await edge_tts.Communicate(text, voice, rate=VOICE_RATE).save(filename)


def speak_online(text: str) -> bool:
    try:
        asyncio.run(_generate_speech(text, TEMP_AUDIO_FILE))
        pygame.mixer.music.load(TEMP_AUDIO_FILE)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            time.sleep(0.1)
        pygame.mixer.music.unload()
        try:
            os.remove(TEMP_AUDIO_FILE)
        except OSError:
            pass
        return True
    except Exception as e:
        print(f"\n[Elenova Online Voice Error]: {e}")
        try:
            pygame.mixer.music.unload()
        except Exception:
            pass
        return False


def speak_offline(text: str):
    if comtypes is not None:
        try:
            comtypes.CoInitialize()
        except Exception:
            pass
    try:
        engine = pyttsx3.init()
        voices = engine.getProperty("voices")
        if voices:
            engine.setProperty("voice", voices[0].id)
        engine.setProperty("rate", 175)
        engine.say(text)
        engine.runAndWait()
    except Exception as e:
        print(f"[Offline Voice Error]: {e}")


def speak(text: str):
    print(f"{ASSISTANT_NAME}: {text}")
    with _speak_lock:
        if not has_internet() or not speak_online(text):
            speak_offline(text)


def wish_user():
    speak(f"Hello {USER_NAME}.")
    hour = datetime.datetime.now().hour
    if 5 <= hour < 12:
        part = "Good morning"
    elif 12 <= hour < 17:
        part = "Good afternoon"
    elif 17 <= hour < 21:
        part = "Good evening"
    else:
        part = "Good night"
    speak(f"{part}! {ASSISTANT_NAME} is online and ready.")


def listen_command() -> str:
    recognizer = sr.Recognizer()
    with sr.Microphone(device_index=MIC_INDEX) as source:
        print("\nListening...")
        recognizer.dynamic_energy_threshold = False
        recognizer.pause_threshold = 0.8
        recognizer.energy_threshold = 300
        recognizer.adjust_for_ambient_noise(source, duration=0.5)
        try:
            audio = recognizer.listen(source, timeout=10, phrase_time_limit=8)
        except sr.WaitTimeoutError:
            return ""
    try:
        print("Processing...")
        query = recognizer.recognize_google(audio)
        print(f"You said: {query}")
        return query.lower()
    except sr.UnknownValueError:
        return ""
    except sr.RequestError:
        speak("Check your internet connection, speech service not found.")
        return ""


def wait_for_clap():
    CHUNK, RATE = 1024, 44100
    p = pyaudio.PyAudio()
    stream = None
    try:
        stream = p.open(
            format=pyaudio.paInt16,
            channels=1,
            rate=RATE,
            input=True,
            input_device_index=MIC_INDEX,
            frames_per_buffer=CHUNK,
        )
        print(f"\n[Sleeping... Waiting for a loud sound or clap (threshold={CLAP_THRESHOLD})]")
        while True:
            data = np.frombuffer(stream.read(CHUNK, exception_on_overflow=False), dtype=np.int16)
            if np.abs(data).max() > CLAP_THRESHOLD:
                print("Clap detected! Waking up....")
                break
    finally:
        if stream is not None:
            stream.stop_stream()
            stream.close()
        p.terminate()


def lock_system() -> bool:
    """Lock the screen. Windows is the supported target; macOS/Linux are best-effort."""
    try:
        if IS_WINDOWS:
            try:
                if ctypes.windll.user32.LockWorkStation():
                    return True
            except Exception:
                pass
            subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"], check=False)
            return True
        if IS_MAC:
            subprocess.run(["pmset", "displaysleepnow"], check=False)
            return True
        for cmd in (
            ["loginctl", "lock-session"],
            ["xdg-screensaver", "lock"],
            ["gnome-screensaver-command", "-l"],
            ["xflock4"],
        ):
            if shutil.which(cmd[0]):
                subprocess.run(cmd, check=False)
                return True
    except Exception as e:
        print(f"[Lock Error]: {e}")
    return False


def get_advanced_system_status():
    try:
        battery = psutil.sensors_battery()
        battery_percent = battery.percent if battery else "Unknown"
        cpu_usage = psutil.cpu_percent(interval=1)
        ram_usage = psutil.virtual_memory().percent
        speak(
            f"System Status: Battery at {battery_percent} percent. "
            f"CPU usage is {cpu_usage} percent, and RAM usage is {ram_usage} percent."
        )
    except Exception as e:
        print(f"[System Status Error]: {e}")
        speak("Sorry, I couldn't retrieve the complete system status.")


def auto_type_text(text: str):
    speak("Typing now.")
    if text.isascii():
        pyautogui.write(text, interval=0.05)
    else:
        pyperclip.copy(text)
        pyautogui.hotkey("command" if IS_MAC else "ctrl", "v")


def close_application(app_name: str):
    """Ask an application to close gracefully (no force-kill)."""
    name = re.sub(r"\.exe$", "", app_name.strip(), flags=re.I)
    safe = re.sub(r"[^A-Za-z0-9 _-]", "", name).strip()
    base = safe.lower()
    if not safe:
        speak("I could not understand which application to close.")
        return
    if base.replace(" ", "") in PROTECTED_PROCESSES or base in PROTECTED_PROCESSES:
        speak(f"I will not close {safe}. It is protected.")
        return
    speak(f"Attempting to close {safe}.")
    result = None
    try:
        if IS_WINDOWS:
            for exe in WINDOWS_PROCESS_NAMES.get(base, [safe.replace(" ", "") + ".exe"]):
                result = subprocess.run(
                    ["taskkill", "/im", exe],
                    check=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                if result.returncode == 0:
                    break
        else:
            result = subprocess.run(["pkill", "-ix", safe], check=False)
        if result is not None and result.returncode == 0:
            speak(f"Close request sent for {safe}.")
        else:
            speak(f"I could not close {safe}. It may not be running, or it may need to be closed manually.")
    except Exception as e:
        print(f"[App Close Error]: {e}")
        speak(f"Sorry, I couldn't close {safe}.")


def play_on_youtube(song_name: str):
    speak(f"Playing {song_name} on YouTube.")
    try:
        if pywhatkit is None:
            raise RuntimeError("pywhatkit unavailable")
        pywhatkit.playonyt(song_name)
    except Exception as e:
        print(f"[YouTube Error]: {e}")
        open_url(f"https://www.youtube.com/results?search_query={quote_plus(song_name)}")


def _wikipedia_term(query: str) -> str:
    
    term = re.sub(r"\b(wikipedia|search|please|tell me)\b", " ", query)
    term = re.sub(r"\s+", " ", term).strip()
    term = re.sub(r"^(?:for|about|on)\s+", "", term)
    term = re.sub(r"\s+(?:on|in|from)$", "", term)
    return term.strip()

def search_wikipedia(query: str):
    if not query.strip():
        speak("I didn't catch what you want to search on Wikipedia.")
        return
    speak(f"Searching Wikipedia for {query}.")
    try:
        matches = wikipedia.search(query, results=1)
        title = matches[0] if matches else query
        results = wikipedia.summary(title, sentences=2, auto_suggest=False)
        speak("According to Wikipedia:")
        speak(results)
        open_url(f"https://en.wikipedia.org/wiki/{quote_plus(title.replace(' ', '_'))}")
    except wikipedia.exceptions.DisambiguationError as e:
        speak("There are too many results for that query. Please be more specific.")
        print(f"[Wikipedia Disambiguation]: {e.options[:5]}...")
    except wikipedia.exceptions.PageError:
        speak("Sorry, I couldn't find any Wikipedia page matching your query.")
    except Exception as e:
        print(f"[Wikipedia Error]: {e}")
        speak("Sorry, I encountered an error while connecting to Wikipedia.")


def set_volume(level: int):
    if not HAS_WIN_AUDIO or not IS_WINDOWS or comtypes is None:
        speak("Volume control is only available on Windows.")
        return
    try:
        comtypes.CoInitialize()
        speakers = AudioUtilities.GetSpeakers()
        if hasattr(speakers, "EndpointVolume"):
            volume = speakers.EndpointVolume
        else:
            interface = speakers.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            volume = cast(interface, POINTER(IAudioEndpointVolume))
        level = max(0, min(100, level))
        volume.SetMasterVolumeLevelScalar(level / 100.0, None)
        speak(f"Volume set to {level} percent.")
    except Exception as e:
        print(f"Error setting volume: {e}")
        speak("Sorry, volume control failed.")


def set_brightness(level: int):
    if sbc is None:
        speak("Brightness control is not available on this system.")
        return
    try:
        if comtypes is not None:
            comtypes.CoInitialize()
        level = max(0, min(100, level))
        sbc.set_brightness(level)
        speak(f"Brightness set to {level} percent.")
    except Exception as e:
        print(f"Error setting brightness: {e}")
        speak("Sorry, brightness control failed.")


def take_screenshot():
    try:
        filename = os.path.join(DATA_DIR, f"screenshot_{datetime.datetime.now():%Y%m%d_%H%M%S}.png")
        pyautogui.screenshot(filename)
        speak("Screenshot successfully captured and saved.")
    except Exception as e:
        print(f"Error taking screenshot: {e}")
        speak("Sorry, I encountered an error while taking the screenshot.")


def clear_memory():
    try:
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            json.dump([], f)
        speak("My short-term chat memory has been successfully cleared.")
    except Exception as e:
        print(f"[Memory Clear Error]: {e}")
        speak("Sorry, I encountered an issue while clearing the memory.")


def load_memory() -> list:
    if not os.path.exists(MEMORY_FILE):
        return []
    try:
        with open(MEMORY_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        cutoff = time.time() - MEMORY_RETENTION_HOURS * 3600
        return [m for m in data if m.get("timestamp", 0) > cutoff]
    except Exception as e:
        print(f"[Memory Load Error]: {e}")
        return []

def save_memory(memory: list):
    try:
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            json.dump(memory[-20:], f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[Memory Save Error]: {e}")

def open_application(app_name: str):
    path = APPS.get(app_name)
    if not path:
        speak(f"I don't have {app_name} configured.")
        return
    try:
        if app_name == "chrome" and _CHROME:
            subprocess.Popen([_CHROME])
        elif app_name == "whatsapp":
            if not IS_WINDOWS:
                speak("WhatsApp launching is only configured for Windows.")
                return
            subprocess.run("start whatsapp:", shell=True, check=False)
        elif IS_WINDOWS:
            if path.endswith(".exe"):
                os.startfile(path)
            else:
                subprocess.Popen(path, shell=True)
        elif IS_MAC:
            subprocess.Popen(["open", "-a", app_name])
        else:
            subprocess.Popen([path])
        speak(f"Opening {app_name}.")
    except Exception as e:
        print(f"[Error opening app]: {e}")
        speak(f"Sorry, I couldn't open {app_name}.")

def open_app_or_website(target: str) -> bool:
    target = target.lower()
    for site_name, url in WEBSITES.items():
        if site_name in target:
            open_url(url)
            return True
    for app_name in APPS:
        if app_name in target:
            open_application(app_name)
            return True
    return False

def get_apps_for_split_screen(query: str):
    found = []
    for app in list(WEBSITES) + list(APPS):
        idx = query.find(app)
        if idx != -1:
            found.append((app, idx))
    found.sort(key=lambda x: x[1])
    if len(found) < 2:
        return None, None

    (app1, p1), (app2, _) = found[0], found[1]
    left_words = ["left", "baayein", "bayein"]
    right_words = ["right", "daayein", "dayein"]
    pos_left = min([query.find(w) for w in left_words if w in query] + [9999])
    pos_right = min([query.find(w) for w in right_words if w in query] + [9999])
    if pos_left == 9999 and pos_right == 9999:
        return app1, app2

    d1l = abs(p1 - pos_left) if pos_left != 9999 else 9999
    d1r = abs(p1 - pos_right) if pos_right != 9999 else 9999
    if d1l < d1r:
        return app1, app2
    if d1r < d1l:
        return app2, app1
    return app1, app2

def setup_dynamic_workspace(left_app: str, right_app: str):
    speak(f"Setting up {left_app} on the left and {right_app} on the right.")
    if open_app_or_website(left_app):
        time.sleep(3)
        pyautogui.hotkey("win", "left")
        time.sleep(1)
        pyautogui.press("esc")
    if open_app_or_website(right_app):
        time.sleep(3)
        pyautogui.hotkey("win", "right")
        time.sleep(1)
        pyautogui.press("esc")

def setup_workspace():
    setup_dynamic_workspace("whatsapp", "chrome")


def download_hand_model() -> bool:
    os.makedirs(MODELS_DIR, exist_ok=True)
    try:
        print(f"Downloading the MediaPipe hand model from:\n  {HAND_MODEL_URL}")
        urllib.request.urlretrieve(HAND_MODEL_URL, HAND_MODEL_PATH + ".part")
        os.replace(HAND_MODEL_PATH + ".part", HAND_MODEL_PATH)
        print(f"Saved to {HAND_MODEL_PATH}")
        return os.path.isfile(HAND_MODEL_PATH)
    except Exception as e:
        print(f"Download failed: {e}\nSave the file manually to {HAND_MODEL_PATH}")
        return False


def toggle_gesture():
    """Hotkey handler. Turning gesture control ON requires the admin face."""
    global gesture_control_active
    if not gesture_control_active:
        ok, _ = verify_face(expected_user="admin")
        if not ok:
            speak("Face check failed. Gesture control denied.")
            return
    gesture_control_active = not gesture_control_active
    print("\n[Air Mouse Control Started]" if gesture_control_active else "\n[Air Mouse Control Stopped]")

def run_gesture_control():
    global gesture_control_active
    last_action_time = 0
    swipe_start_x = 0
    cam_w, cam_h = 640, 480
    smoothening = 6

    while True:
        if not gesture_control_active:
            time.sleep(0.1)
            continue
        if not os.path.isfile(HAND_MODEL_PATH):
            print("[GESTURE] Hand model not found. Run:  python elenova.py --download-hand-model")
            gesture_control_active = False
            continue
        while _cam_lock.locked():
            time.sleep(0.1)

        cap = open_camera()
        if not cap.isOpened():
            print("[GESTURE] Webcam unavailable.")
            cap.release()
            gesture_control_active = False
            continue
        cap.set(3, cam_w)
        cap.set(4, cam_h)

        try:
            options = mp.tasks.vision.HandLandmarkerOptions(
                base_options=mp.tasks.BaseOptions(model_asset_path=HAND_MODEL_PATH),
                running_mode=mp.tasks.vision.RunningMode.IMAGE,
                num_hands=1,
                min_hand_detection_confidence=0.7,
                min_hand_presence_confidence=0.7,
                min_tracking_confidence=0.7,
            )
            screen_w, screen_h = pyautogui.size()
            plocX = plocY = 0
            with mp.tasks.vision.HandLandmarker.create_from_options(options) as landmarker:
                while gesture_control_active and not _cam_lock.locked():
                    success, img = cap.read()
                    if not success:
                        time.sleep(0.02)
                        continue

                    img = cv2.flip(img, 1)
                    imgRGB = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=imgRGB)
                    result = landmarker.detect(mp_image)
                    active_command = "Tracking..."

                    if result.hand_landmarks:
                        for hand_landmarks in result.hand_landmarks:
                            h, w, _ = img.shape
                            lmList = [[i, int(lm.x * w), int(lm.y * h)] for i, lm in enumerate(hand_landmarks)]

                            if len(lmList) >= 21:
                                ix, iy = lmList[8][1], lmList[8][2]
                                mx, my = lmList[12][1], lmList[12][2]

                                fingers = [1 if lmList[4][1] > lmList[3][1] else 0]
                                for fid in [8, 12, 16, 20]:
                                    fingers.append(1 if lmList[fid][2] < lmList[fid - 2][2] else 0)

                                main_fingers_up = sum(fingers[1:5])
                                now = time.time()
                                center_y = cam_h / 2

                                if main_fingers_up >= 4:
                                    active_command = "SWIPE MODE"
                                    curr_x = lmList[9][1]
                                    if swipe_start_x == 0:
                                        swipe_start_x = curr_x
                                    else:
                                        dist = curr_x - swipe_start_x
                                        if dist > 100:
                                            if now - last_action_time > 1.0:
                                                active_command = "SWIPED RIGHT!"
                                                pyautogui.hotkey("win", "right")
                                                last_action_time = now
                                            swipe_start_x = curr_x
                                        elif dist < -100:
                                            if now - last_action_time > 1.0:
                                                active_command = "SWIPED LEFT!"
                                                pyautogui.hotkey("win", "left")
                                                last_action_time = now
                                            swipe_start_x = curr_x

                                elif main_fingers_up == 3 and fingers[1] and fingers[2] and fingers[3]:
                                    if iy < center_y - 30:
                                        pyautogui.scroll(50)
                                        active_command = "SCROLLING UP"
                                    elif iy > center_y + 30:
                                        pyautogui.scroll(-50)
                                        active_command = "SCROLLING DOWN"
                                    else:
                                        active_command = "SCROLL READY"
                                    swipe_start_x = 0

                                elif main_fingers_up == 2 and fingers[1] and fingers[2]:
                                    if math.hypot(mx - ix, my - iy) < 40:
                                        cv2.circle(img, (ix, iy), 15, (0, 255, 0), cv2.FILLED)
                                        active_command = "CLICKING"
                                        pyautogui.click()
                                        time.sleep(0.2)
                                    else:
                                        active_command = "READY TO CLICK"
                                    swipe_start_x = 0

                                elif main_fingers_up == 1 and fingers[1]:
                                    active_command = "MOVING MOUSE"
                                    x3 = np.interp(ix, (100, cam_w - 100), (0, screen_w))
                                    y3 = np.interp(iy, (100, cam_h - 100), (0, screen_h))
                                    clocX = plocX + (x3 - plocX) / smoothening
                                    clocY = plocY + (y3 - plocY) / smoothening
                                    pyautogui.moveTo(
                                        min(max(clocX, 5), screen_w - 6),
                                        min(max(clocY, 5), screen_h - 6),
                                    )
                                    cv2.circle(img, (ix, iy), 15, (255, 0, 255), cv2.FILLED)
                                    plocX, plocY = clocX, clocY
                                    swipe_start_x = 0

                                elif main_fingers_up == 0 and fingers[0] == 1:
                                    active_command = "THUMBS UP (MINIMIZE)"
                                    if now - last_action_time > 1.5:
                                        pyautogui.hotkey("win", "down")
                                        last_action_time = now
                                    swipe_start_x = 0
                                else:
                                    swipe_start_x = 0

                            for a, b in HAND_CONNECTIONS:
                                if a < len(lmList) and b < len(lmList):
                                    cv2.line(
                                        img,
                                        (lmList[a][1], lmList[a][2]),
                                        (lmList[b][1], lmList[b][2]),
                                        (0, 255, 255),
                                        2,
                                    )
                            for lm in lmList:
                                cv2.circle(img, (lm[1], lm[2]), 6, (0, 255, 255), cv2.FILLED)

                    cv2.rectangle(img, (0, 0), (cam_w, 60), (0, 0, 0), cv2.FILLED)
                    cv2.putText(
                        img,
                        f"UI STATUS: {active_command}",
                        (20, 40),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        1,
                        (0, 255, 0),
                        2,
                    )
                    cv2.rectangle(img, (100, 100), (cam_w - 100, cam_h - 100), (255, 255, 255), 1)
                    cv2.imshow("Elenova Advanced Vision", img)
                    cv2.waitKey(1)
        except Exception as e:
            print(f"[GESTURE] Stopped: {e}")
            gesture_control_active = False
        finally:
            cap.release()
            try:
              
                cv2.destroyWindow("Elenova Advanced Vision")
            except cv2.error:
                pass

_local_cascade = os.path.join(BASE_DIR, "haarcascade_frontalface_default.xml")
_FACE_CASCADE_PATH = (
    _local_cascade
    if os.path.exists(_local_cascade)
    else os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
)
_face_cascade = cv2.CascadeClassifier(_FACE_CASCADE_PATH)


def open_camera():
    if IS_WINDOWS:
        return cv2.VideoCapture(0, cv2.CAP_DSHOW)
    return cv2.VideoCapture(0)


def open_camera_retry(tries=10, delay=0.15):
    """Retry briefly: the gesture feature may still be releasing the webcam."""
    for _ in range(tries):
        cap = open_camera()
        if cap.isOpened():
            return cap
        cap.release()
        time.sleep(delay)
    return None

def _get_face_recognizer():
    face_module = getattr(cv2, "face", None)
    if face_module is None or not hasattr(face_module, "LBPHFaceRecognizer_create"):
        raise RuntimeError(
            "OpenCV face module missing. Run: pip uninstall opencv-python -y "
            "&& pip install opencv-contrib-python"
        )
    return face_module.LBPHFaceRecognizer_create()

def retrain_face_model():
    os.makedirs(FACE_PROFILES_DIR, exist_ok=True)
    images, labels, label_to_name = [], [], {}
    label_id = 0
    for person_name in sorted(os.listdir(FACE_PROFILES_DIR)):
        person_dir = os.path.join(FACE_PROFILES_DIR, person_name)
        if not os.path.isdir(person_dir):
            continue
        person_images = []
        for filename in os.listdir(person_dir):
            if filename.lower().endswith((".png", ".jpg", ".jpeg")):
                img = cv2.imread(os.path.join(person_dir, filename), cv2.IMREAD_GRAYSCALE)
                if img is not None and img.size:
                    person_images.append(img)
        if person_images:
            label_to_name[str(label_id)] = person_name
            images.extend(person_images)
            labels.extend([label_id] * len(person_images))
            label_id += 1

    if not images:
        raise RuntimeError("No face samples found. Enroll a face before training the model.")

    recognizer = _get_face_recognizer()
    recognizer.train(images, np.asarray(labels, dtype=np.int32))
    recognizer.save(FACE_MODEL_PATH)
    with open(FACE_LABELS_PATH, "w", encoding="utf-8") as f:
        json.dump(label_to_name, f, ensure_ascii=False, indent=2)
    print(f"[FACE] Model trained with {len(images)} images for {len(label_to_name)} profile(s).")


def enroll_new_face(user_name="admin", samples=FACE_SAMPLES, timeout_seconds=90):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", user_name or ""):
        raise ValueError("Profile name may only contain letters, digits, '_' and '-'.")
    if _face_cascade.empty():
        raise RuntimeError("OpenCV face-detection cascade could not be loaded.")

    person_dir = os.path.join(FACE_PROFILES_DIR, user_name)
    os.makedirs(person_dir, exist_ok=True)

    captured = 0
    with _cam_lock:
        cap = open_camera_retry()
        if cap is None:
            raise RuntimeError("Webcam could not be opened. Close other camera apps and try again.")
        start = time.time()
        last_capture = 0.0
        print(
            f"\n[FACE] LOOK AT THE CAMERA NOW! Capturing {samples} samples for '{user_name}'.\n"
            "       Slowly turn your head a little left/right/up/down for better accuracy."
        )
        try:
            while captured < samples and time.time() - start < timeout_seconds:
                ok, frame = cap.read()
                if not ok:
                    time.sleep(0.1)
                    continue
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                faces = _face_cascade.detectMultiScale(gray, scaleFactor=1.2, minNeighbors=5, minSize=(80, 80))
                for (x, y, w, h) in faces[:1]:
                    face = cv2.resize(gray[y : y + h, x : x + w], (200, 200))
                    now = time.time()
                    if now - last_capture >= 0.15:
                        path = os.path.join(person_dir, f"face_{int(now * 1000)}.png")
                        if cv2.imwrite(path, face):
                            captured += 1
                            last_capture = now
                    cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
                    cv2.putText(
                        frame,
                        f"{user_name}: {captured}/{samples}",
                        (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.7,
                        (0, 255, 0),
                        2,
                    )
                cv2.imshow("Elenova - Face Enrollment (press Q to cancel)", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
        finally:
            cap.release()
            cv2.destroyAllWindows()

    if captured < max(5, samples // 2):
        raise RuntimeError(f"Only {captured} face samples captured. Please retry in good lighting.")
    retrain_face_model()
    print(f"[FACE] Enrollment complete for '{user_name}' ({captured} samples).")
    return True


def verify_face(expected_user=None):
    """Returns (ok, name). Needs FACE_MIN_HITS matching frames."""
    if not (os.path.isfile(FACE_MODEL_PATH) and os.path.isfile(FACE_LABELS_PATH)):
        print("[SECURITY] Face model is missing. Authentication denied.")
        return False, None
    if _face_cascade.empty():
        print("[SECURITY] Face-detection cascade unavailable.")
        return False, None

    try:
        recognizer = _get_face_recognizer()
        recognizer.read(FACE_MODEL_PATH)
        with open(FACE_LABELS_PATH, "r", encoding="utf-8") as f:
            label_to_name = json.load(f)
    except Exception as exc:
        print(f"[FACE] Could not load face model: {exc}")
        return False, None

    matched, closest = None, float("inf")
    hits, best = {}, {}
    with _cam_lock:
        cap = open_camera_retry()
        if cap is None:
            print("[SECURITY] Webcam unavailable; face authentication denied.")
            return False, None
        try:
            for _ in range(40):
                ok, frame = cap.read()
                if not ok:
                    continue
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                faces = _face_cascade.detectMultiScale(gray, scaleFactor=1.2, minNeighbors=5, minSize=(80, 80))
                for (x, y, w, h) in faces:
                    face = cv2.resize(gray[y : y + h, x : x + w], (200, 200))
                    label, conf = recognizer.predict(face)
                    name = label_to_name.get(str(label))
                    closest = min(closest, conf)
                    if not name or conf >= FACE_MATCH_THRESHOLD:
                        continue
                    if expected_user is not None and name != expected_user:
                        continue
                    hits[name] = hits.get(name, 0) + 1
                    best[name] = min(best.get(name, conf), conf)
                    if hits[name] >= FACE_MIN_HITS:
                        matched = name
                if matched:
                    break
                cv2.imshow("Elenova - Face Verification (press Q to cancel)", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
        finally:
            cap.release()
            cv2.destroyAllWindows()

    if matched:
        print(f"[FACE] Match: {matched} (distance {best[matched]:.1f}, {hits[matched]} frames)")
        return True, matched
    print(
        f"[SECURITY] Face not recognized (closest distance {closest:.1f}, "
        f"threshold {FACE_MATCH_THRESHOLD}). Tune with ELENOVA_FACE_THRESHOLD."
    )
    return False, None


def enroll_admin_biometrics():
    print("\n=== ELENOVA FIRST-TIME ADMIN FACE SETUP ===")
    speak("First-time setup. Please look at the webcam. I will capture your face samples.")
    enroll_new_face("admin", samples=FACE_SAMPLES)
    print("[SECURITY] Admin face enrollment completed.")


def ensure_admin_biometrics():
    admin_dir = os.path.join(FACE_PROFILES_DIR, "admin")
    has_admin_face = os.path.isdir(admin_dir) and any(
        n.lower().endswith((".png", ".jpg", ".jpeg")) for n in os.listdir(admin_dir)
    )

    if os.path.isfile(FACE_MODEL_PATH) and os.path.isfile(FACE_LABELS_PATH):
        try:
            with open(FACE_LABELS_PATH, "r", encoding="utf-8") as f:
                labels = json.load(f)
            if isinstance(labels, dict) and "admin" in labels.values():
                print("[SECURITY] Saved admin face loaded.")
                return
        except Exception as exc:
            print(f"[FACE] Saved labels could not be loaded: {exc}")

    if has_admin_face:
        retrain_face_model()
        print("[SECURITY] Admin model rebuilt from saved photos.")
        return

    enroll_admin_biometrics()


def enroll_new_user():
    speak("Admin authentication successful. Please look at the webcam for face enrollment.")
    name = f"user_{int(time.time())}"
    try:
        enroll_new_face(name, samples=FACE_SAMPLES)
        speak("New user's face profile has been added.")
    except Exception as e:
        shutil.rmtree(os.path.join(FACE_PROFILES_DIR, name), ignore_errors=True)
        speak("I could not complete face enrollment. Please try again later.")
        print(f"[Enrollment Error]: {e}")


def force_re_enroll_admin():
  
    if not _reenroll_lock.acquire(blocking=False):
        return
    try:
        if os.path.isfile(FACE_MODEL_PATH):
            ok, _ = verify_face(expected_user="admin")
            if not ok:
                speak("Face check failed. Re-enrollment denied.")
                return
        print(f"\n[KEYBOARD] {HOTKEY_REENROLL} pressed. Re-enrolling admin face...")
        speak("Manual override initiated. Please look at the camera to update your face biometrics.")

        admin_dir = os.path.join(FACE_PROFILES_DIR, "admin")
        shutil.rmtree(FACE_BACKUP_DIR, ignore_errors=True)
        had_old = os.path.isdir(admin_dir)
        if had_old:
            shutil.move(admin_dir, FACE_BACKUP_DIR)
        try:
            enroll_admin_biometrics()
        except Exception as e:
            print(f"[Enrollment Error]: {e}")
            shutil.rmtree(admin_dir, ignore_errors=True)
            if had_old:
                shutil.move(FACE_BACKUP_DIR, admin_dir)
            speak("Failed to update face biometrics. Your previous face profile was kept.")
            return
        shutil.rmtree(FACE_BACKUP_DIR, ignore_errors=True)
        speak("Admin face biometrics updated successfully.")
    finally:
        _reenroll_lock.release()

def ask_local_gemma(prompt: str):
    print("[INFO] Using Offline Local Model (placeholder)")
    speak("Offline mode is currently active. Please connect local model weights to get complete responses.")


_FALLBACK_ERROR_HINTS = (
    "404", "not found", "403", "permission", "no longer available", "not supported",
    "429", "quota", "resource_exhausted", "503", "unavailable", "overloaded",
)


def _gemini_reply(full_prompt: str) -> str:
    """Try the configured model, then fall back if it is unavailable, rate-limited or overloaded."""
    models = [GEMINI_MODEL] + [m for m in GEMINI_FALLBACK_MODELS if m != GEMINI_MODEL]
    last = None
    for model in models:
        try:
            response = ai_client.models.generate_content(model=model, contents=full_prompt)
            return response.text or ""
        except Exception as e:
            last = e
            msg = str(e).lower()
            if any(t in msg for t in _FALLBACK_ERROR_HINTS):
                print(f"[Gemini] model '{model}' failed ({e}); trying next...")
                continue
            raise
    if last is not None:
        raise last
    raise RuntimeError("No Gemini models configured.")


def ask_gemini(prompt: str):
    if USE_OFFLINE_LOCAL_MODEL:
        ask_local_gemma(prompt)
        return
    if not ai_client:
        speak("No Gemini API key is set. Run the program in a terminal to add one. See the readme.")
        return

    try:
        memory = load_memory()
        history_context = ""
        if memory:
            history_context = "Recent conversation context:\n"
            for item in memory[-6:]:
                history_context += f"{item['speaker']}: {item['text']}\n"
            history_context += "\n"

        if CURRENT_PERSONA != "default":
            lang = USER_PREFERRED_LANGUAGE if USER_PREFERRED_LANGUAGE != "Auto-Detect" else "English"
            system_instruction = (
                f"You are {ASSISTANT_NAME}, acting in a special mode: {CURRENT_PERSONA.upper()}.\n"
                f"INSTRUCTION: {TUTOR_PROMPTS[CURRENT_PERSONA].format(lang=lang)}\n"
                "FORMATTING: Your output will be read aloud by Text-To-Speech. NEVER use emojis, "
                "markdown asterisks (*), hashtags (#), or bullet points. Keep it conversational."
            )
        else:
            if USER_PREFERRED_LANGUAGE == "Auto-Detect":
                lang_instruction = (
                    "3. LANGUAGE SUPPORT: Reply in the EXACT language the user speaks "
                    "(Japanese -> Japanese, Hindi -> Hindi)."
                )
            else:
                lang_instruction = (
                    f"3. FORCED LANGUAGE: Strictly reply in {USER_PREFERRED_LANGUAGE}, "
                    "regardless of the language the user types in."
                )
            system_instruction = (
                f"You are {ASSISTANT_NAME}, a highly efficient, serious, and professional assistant. "
                "You speak naturally like a serious human being.\n\n"
                "CORE PERSONALITY & BEHAVIOR:\n"
                "1. ENGLISH TUTOR: If the user makes grammatical mistakes in English, briefly and politely correct them first, then reply.\n"
                "2. MOOD: Be strictly professional, serious, and direct. Do not crack jokes. Be concise and factual.\n"
                f"{lang_instruction}\n"
                "4. REGIONAL ENGLISH: About India use Indian English terms (rupees, lakhs). About the UK use British spellings. Otherwise American English.\n"
                "5. SPOKEN-TEXT FORMATTING: Output is read aloud by Text-To-Speech. NEVER use emojis, markdown asterisks (*), hashtags (#), or bullet points."
            )

        full_prompt = f"{system_instruction}\n\n{history_context}User: {prompt}\n{ASSISTANT_NAME}:"
        reply = _gemini_reply(full_prompt)

        reply = re.sub(r"(?m)^\s*#+\s*", "", reply.replace("*", "")).strip()
        if not reply:
            speak("I do not have an answer for that.")
            return

        now = time.time()
        memory.append({"speaker": "User", "text": prompt, "timestamp": now})
        memory.append({"speaker": ASSISTANT_NAME, "text": reply, "timestamp": now})
        save_memory(memory)
        speak(reply)
    except Exception as e:
        print(f"[Gemini Error]: {e}")
        speak("I encountered an issue connecting to my brain. Please check your internet or API key.")

def analyze_clipboard():
    ok, _ = verify_face(expected_user="admin")
    if not ok:
        speak("Face check failed. Clipboard analysis denied.")
        return
    try:
        time.sleep(0.2)
        text = pyperclip.paste()
        if text.strip():
            print(f"\n[Clipboard Analysis] Captured: {text[:50]}...")
            speak("Analyzing copied text. Note: this text is sent to Google Gemini.")
            ask_gemini(f"Please provide a concise and smart summary of this copied text: {text}")
        else:
            speak("Your clipboard is empty.")
    except Exception as e:
        print(f"[Clipboard Error]: {e}")
        speak("Sorry, I could not read the clipboard.")


def _has_word(query: str, *words) -> bool:
    return any(re.search(rf"\b{re.escape(w)}\b", query) for w in words)


def handle_persona_and_language(query: str) -> bool:
    """Switch tutor modes / forced reply language. Returns True if the query was handled."""
    global CURRENT_PERSONA, USER_PREFERRED_LANGUAGE

    if any(p in query for p in ["normal mode", "default mode", "exit tutor", "stop tutor", "end tutor"]):
        CURRENT_PERSONA = "default"
        speak("Back to normal mode.")
        return True

    if _has_word(query, "start", "switch", "enable", "activate", "begin"):
        for key in TUTOR_PROMPTS:
            if key in query:
                CURRENT_PERSONA = key
                speak(f"{key.title()} activated. Say normal mode to go back.")
                return True

    m = re.search(r"\b(?:set|change|switch)\s+(?:the\s+)?language\s+to\s+([a-z][a-z ]{1,20})$", query)
    if m:
        lang = m.group(1).strip()
        USER_PREFERRED_LANGUAGE = "Auto-Detect" if lang.startswith("auto") else lang.title()
        speak(f"Language set to {USER_PREFERRED_LANGUAGE}.")
        return True
    return False


def handle_command(query: str, current_user: str) -> bool:
    query = (query or "").lower().strip()
    query = query.replace("google chrome", "chrome")
    if not query:
        return True
    short = len(query.split()) <= 6

    if any(k in query for k in ["full system status", "system report", "pc status"]):
        get_advanced_system_status()
        return True

    if query.startswith("play "):
        song = query.replace("on youtube", "").replace("play", "", 1).strip()
        play_on_youtube(song)
        return True

    if "wikipedia" in query and not _has_word(query, "open", "kholo", "kholna"):
        search_wikipedia(_wikipedia_term(query))
        return True

    if query.startswith("type "):
        auto_type_text(query[len("type "):].strip())
        return True

    if query.startswith("close "):
        close_application(query[len("close "):].strip())
        return True

    if any(p in query for p in ["clear memory", "forget history", "delete history", "clear chat history"]):
        clear_memory()
        return True

    if handle_persona_and_language(query):
        return True

    level = (
        re.search(r"\b(volume|brightness)\b(?:\s+level)?(?:\s+(?:to|at))?\s+(\d{1,3})\b", query)
        or re.search(r"\b(\d{1,3})\s*(?:%|percent)\s+(volume|brightness)\b", query)
    )
    if level:
        first, second = level.groups()
        target, value = (second, first) if first.isdigit() else (first, second)
        (set_volume if target == "volume" else set_brightness)(int(value))
        return True

    if query in ("mute", "mute volume", "mute the volume"):
        set_volume(0)
        return True

    if short and not query.startswith("search ") and _has_word(query, "screenshot", "screen shot"):
        take_screenshot()
        return True

    # Whole-word match: "brightness" and "copyright" must not trigger split-screen.
    if _has_word(query, "left", "right", "baayein", "daayein", "bayein", "dayein"):
        left_app, right_app = get_apps_for_split_screen(query)
        if left_app and right_app:
            setup_dynamic_workspace(left_app, right_app)
            return True
        if "workspace" in query or "split screen" in query:
            setup_workspace()
            return True
    elif "workspace" in query or "split screen" in query:
        setup_workspace()
        return True

    if len(query.split()) <= 4 and (
        _has_word(query, "exit", "quit", "bye", "stop", "goodbye") or "band karo" in query
    ):
        speak("Alright, signing off. Have a great time!")
        return False

    if any(
        p in query
        for p in [
            "lock pc", "lock system", "pc lock karo", "lock my pc",
            "lock my laptop", "laptop lock", "lock computer",
        ]
    ):
        speak("Locking your system now.")
        if not lock_system():
            speak("Sorry, I could not lock this system.")
        return True

    if any(c in query for c in ["about yourself", "who are you", "tell me about yourself"]):
        speak(f"I am {ASSISTANT_NAME}, your personal assistant and conversational companion.")
        return True

    if any(
        c in query
        for c in [
            "who is your creator", "who made you", "who is your developer",
            "tell me about your creator", "who created you",
        ]
    ):
        speak(
            f"I am {ASSISTANT_NAME}, an AI assistant designed to help with daily tasks, "
            "answer questions, and make everyday interactions smarter and more convenient."
        )
        return True

    if any(c in query for c in ["add new user", "register new face", "add a user"]):
        if current_user == "admin":
            enroll_new_user()
        else:
            speak("Permission denied. Only the admin can register new users.")
        return True

    if short and _has_word(query, "time", "samay"):
        speak(f"The time is {datetime.datetime.now():%I:%M %p}")
        return True

    if short and _has_word(query, "date", "tarikh"):
        speak(f"Today's date is {datetime.datetime.now():%d %B, %Y}")
        return True

    if query.startswith("search ") or "search for" in query:
        m = re.search(r"\bsearch(?:\s+for)?\s+(.+)", query)
        term = m.group(1).strip() if m else ""
        if not term:
            speak("What should I search for?")
            return True
        speak(f"Searching for {term}.")
        open_url(f"https://www.google.com/search?q={quote_plus(term)}")
        return True

    if _has_word(query, "open", "kholo", "kholna"):
        for site_name, url in WEBSITES.items():
            if site_name in query:
                speak(f"Opening {site_name}.")
                open_url(url)
                return True
        for app_name in APPS:
            if app_name in query:
                open_application(app_name)
                return True

    ask_gemini(query)
    return True


class ElenovaGUI:
    def __init__(self, root):
        self.root = root
        self.root.title(f"{ASSISTANT_NAME} UI")
        self.root.geometry("500x500+0+0")
        self.root.configure(bg="#02050A")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", 0.8)

        if IS_WINDOWS:
            try:
                self.root.update_idletasks()
                hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
                GWL_EXSTYLE, WS_EX_LAYERED, WS_EX_TRANSPARENT = -20, 0x00080000, 0x00000020
                style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                ctypes.windll.user32.SetWindowLongW(
                    hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED | WS_EX_TRANSPARENT
                )
            except Exception as e:
                print(f"[GUI]: click-through unavailable: {e}")

        self.canvas = tk.Canvas(root, width=500, height=500, bg="#02050A", highlightthickness=0)
        self.canvas.pack(expand=True, fill="both")
        self.angle = 0
        self.cx = self.cy = 250
        self.update_gui()

    def draw_hologram(self):
        c, cx, cy = self.canvas, self.cx, self.cy
        c.delete("all")
        cyan, dark_cyan, blue = "#00F0FF", "#004455", "#0088FF"
        c.create_oval(cx - 90, cy - 90, cx + 90, cy + 90, outline=cyan, width=2)
        r = 110
        for off in (0, 180):
            c.create_arc(
                cx - r, cy - r, cx + r, cy + r,
                start=self.angle + off, extent=100, outline=cyan, style=tk.ARC, width=5,
            )
        r = 150
        for off in (0, 180):
            c.create_arc(
                cx - r, cy - r, cx + r, cy + r,
                start=-self.angle * 1.5 + off, extent=130, outline=blue, style=tk.ARC, width=3,
            )
        for i in range(0, 360, 15):
            rad = math.radians(i + self.angle * 0.5)
            c.create_line(
                cx + math.cos(rad) * 170, cy + math.sin(rad) * 170,
                cx + math.cos(rad) * 185, cy + math.sin(rad) * 185,
                fill=dark_cyan, width=2,
            )
        c.create_text(cx, cy - 10, text="E.L.E.N.O.V.A", fill=cyan, font=("Helvetica", 20, "bold"))
        c.create_text(cx, cy + 20, text="SYSTEM ONLINE", fill=blue, font=("Helvetica", 9, "bold"))

    def update_gui(self):
        self.angle = (self.angle + 3) % 360
        self.draw_hologram()
        self.root.after(30, self.update_gui)


def run_avatar_gui():
    root = tk.Tk()
    ElenovaGUI(root)
    root.mainloop()


SYNC_HINTS = ("onedrive", "dropbox", "google drive", "icloud", "my drive")


def _legacy_items():
    """Personal files that older versions left inside the project folder."""
    items = []
    for name in (
        "face_profiles", "voice_profiles", "user_data", "face_recognizer.yml",
        "face_labels.json", "elenova_memory.json", "current_input.wav",
        "remote_command.wav", "elenova_voice.mp3",
    ):
        p = os.path.join(BASE_DIR, name)
        if os.path.exists(p) and not _is_inside(p, DATA_DIR):
            items.append(p)
    items += glob.glob(os.path.join(BASE_DIR, "screenshot_*.png"))
    return items


def cli_where():
    print(f"Project folder : {BASE_DIR}")
    print(f"Your data      : {DATA_DIR}   (face photos, face model, memory, saved API key)")


def cli_help():
    print(
        "Usage: python elenova.py [option]\n\n"
        "  (no option)             start the assistant\n"
        "  --where                 show where your personal data is stored\n"
        "  --download-hand-model   download the MediaPipe model for gesture control\n"
        "  --reset-face            delete your enrolled faces and face model\n"
        "  --purge-legacy          delete personal files left inside the project folder\n"
        "  --help                  show this message"
    )


def cli_reset_face():
    print(f"This deletes YOUR enrolled faces and face model in:\n  {DATA_DIR}")
    if input("Type DELETE to continue: ").strip() != "DELETE":
        print("Cancelled.")
        return
    shutil.rmtree(FACE_PROFILES_DIR, ignore_errors=True)
    shutil.rmtree(FACE_BACKUP_DIR, ignore_errors=True)
    for f in (FACE_MODEL_PATH, FACE_LABELS_PATH):
        if os.path.isfile(f):
            os.remove(f)
    print("Done. Elenova will ask you to enroll again on the next start.")


def cli_purge_legacy():
    items = _legacy_items()
    if not items:
        print("No personal files found inside the project folder. Nothing to do.")
        return
    print("These personal files are inside the project folder and would be deleted:")
    for p in items:
        print("  -", p)
    print(
        "\nNote: deleting is not secure erase. If this folder is synced (OneDrive, Dropbox, ...),\n"
        "also empty the cloud recycle bin and check the version history."
    )
    if input("Type DELETE to continue: ").strip() != "DELETE":
        print("Cancelled.")
        return
    for p in items:
        try:
            if os.path.isdir(p):
                shutil.rmtree(p)
            else:
                os.remove(p)
            print("deleted", p)
        except OSError as e:
            print(f"could not delete {p}: {e}")


def startup_warnings():
    legacy = _legacy_items()
    if legacy:
        print(
            "\n[WARNING] Personal files from an older version are still inside the project folder.\n"
            "          Run `python elenova.py --purge-legacy` BEFORE you commit or zip this folder."
        )
    for label, path in (("project folder", BASE_DIR), ("data folder", DATA_DIR)):
        if any(s in path.lower() for s in SYNC_HINTS):
            print(f"[WARNING] Your {label} looks cloud-synced ({path}). Face data there is uploaded to that cloud.")
    if _is_inside(DATA_DIR, BASE_DIR):
        print("[WARNING] ELENOVA_DATA_DIR points inside the project folder. Make sure it is git-ignored.")


def quit_app():
    """Hotkey: the overlay is click-through and borderless, so give the user a way out."""
    print("\n[KEYBOARD] Quit hotkey pressed. Shutting down.")
    try:
        cv2.destroyAllWindows()
        pygame.mixer.quit()
    except Exception:
        pass
    os._exit(0)

def main_assistant_loop():
    wish_user()
    running = True
    fails = 0
    while running:
        try:
            wait_for_clap()
            authorized, user = verify_face()
            if not authorized:
                fails += 1
                speak("Face verification failed. Access denied.")
                print("[SECURITY ALERT] Unauthorized face detected.")
                if fails >= MAX_FACE_FAILS:
                    print(f"[SECURITY] {fails} failed attempts. Pausing for {FACE_FAIL_COOLDOWN}s.")
                    time.sleep(FACE_FAIL_COOLDOWN)
                    fails = 0
                continue
            fails = 0
            speak("I am listening.")
            command = listen_command()
            if command:
                running = handle_command(command, current_user=user)
        except Exception:
            print("[ERROR] The assistant hit a problem and will retry:")
            traceback.print_exc()
            time.sleep(3)
    try:
        cv2.destroyAllWindows()
        pygame.mixer.quit()
    except Exception:
        pass
    os._exit(0)

def _in_background(func):
    """Return a hotkey callback that runs func in a thread, ignoring repeats while it runs."""
    busy = threading.Lock()

    def work():
        try:
            func()
        finally:
            busy.release()

    def trigger():
        if busy.acquire(blocking=False):
            threading.Thread(target=work, daemon=True).start()

    return trigger


def main():
    global gesture_control_active
    args = set(sys.argv[1:])
    if args & {"--help", "-h"}:
        return cli_help()
    if "--where" in args:
        return cli_where()
    if "--reset-face" in args:
        return cli_reset_face()
    if "--purge-legacy" in args:
        return cli_purge_legacy()
    if "--download-hand-model" in args:
        return download_hand_model()

    startup_warnings()
    try:
        for index, name in enumerate(sr.Microphone.list_microphone_names()):
            print(f"Index {index}: {name}")
    except Exception as exc:
        print(f"[WARNING] Could not list microphones ({exc}). Is PyAudio installed and a mic connected?")

    try:
        ensure_admin_biometrics()
    except Exception as exc:
        print(f"[FATAL] Admin face setup failed: {exc}")
        print("Elenova will not start without admin face enrollment.")
        raise SystemExit(1)

    if not ai_client and sys.stdin and sys.stdin.isatty():
        prompt_for_api_key()
        init_gemini()
    if not ai_client:
        print("[WARNING] No Gemini key set. Chat answers disabled; local commands still work.")

    gesture_control_active = START_GESTURES_ON_BOOT

    try:
        keyboard.add_hotkey(HOTKEY_REENROLL, _in_background(force_re_enroll_admin))
        keyboard.add_hotkey(HOTKEY_CLIPBOARD, _in_background(analyze_clipboard))
        keyboard.add_hotkey(HOTKEY_GESTURE, _in_background(toggle_gesture))
        keyboard.add_hotkey(HOTKEY_QUIT, quit_app)
        print(
            f"Hotkeys: {HOTKEY_REENROLL} = re-enroll face, "
            f"{HOTKEY_CLIPBOARD} = summarize clipboard, "
            f"{HOTKEY_GESTURE} = toggle gesture mouse, "
            f"{HOTKEY_QUIT} = quit"
        )
    except Exception as e:
        print(f"[Hotkey Error]: {e} (global hotkeys may need admin/root on this OS)")

    threading.Thread(target=run_gesture_control, daemon=True).start()
    threading.Thread(target=main_assistant_loop, daemon=True).start()

    run_avatar_gui()


if __name__ == "__main__":
    main()
