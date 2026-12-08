# Elenova — Voice + Face-Locked Desktop Assistant

Elenova is a Python desktop assistant for **Windows**. Clap to wake it, it checks your face through the webcam, then it listens for a voice command: open apps and sites, play YouTube, set volume/brightness, take screenshots, lock the PC, search Wikipedia, or chat via Google Gemini. It also has an optional webcam hand-gesture "air mouse".

> **Read the Security & Privacy section before using this on a shared or important machine.**

---

## Features

- Clap to wake, then face verification, then a spoken command
- Voice replies (Microsoft Edge neural voices online, offline fallback)
- Open apps/websites, split-screen layouts (`open chrome on the left and whatsapp on the right`)
- Play on YouTube, Google search, Wikipedia summaries
- Volume / brightness / screenshot / lock PC / system status
- Chat answers through Gemini (with 48-hour short-term memory)
- Tutor modes and forced reply language
- Hand-gesture air mouse (optional)
- Global hotkeys

## Platform support

| OS | Status |
|---|---|
| Windows 10/11 | Supported |
| macOS / Linux | Partial. Core loop may run, but volume control, WhatsApp launching, window snapping and global hotkeys are Windows-oriented. The `keyboard` library needs root on Linux/macOS. Not tested. |

---

## 1. Download from GitHub

You need **Python 3.10 – 3.12** (3.13+ may fail to install `mediapipe`/`PyAudio`). Get it from https://www.python.org/downloads/ and tick **"Add Python to PATH"** during install.

### Option A — Git (recommended)

1. Install Git: https://git-scm.com/downloads
2. Open **Command Prompt** or **PowerShell** and run:

```bash
git clone https://github.com/<your-username>/<your-repo>.git
cd <your-repo>
```

### Option B — Download ZIP (no Git needed)

1. Open the repository page on GitHub.
2. Click the green **Code** button, then **Download ZIP**.
3. Right-click the ZIP, **Extract All**, then open the extracted folder in a terminal (in File Explorer click the address bar, type `cmd`, press Enter).

---

## 2. Install

Create an isolated environment and install dependencies:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt
```

**Important:** install only `opencv-contrib-python`. If you ever installed plain `opencv-python`, remove it or face recognition breaks:

```bash
pip uninstall opencv-python opencv-python-headless -y
pip install --force-reinstall opencv-contrib-python
```

### Common install problems

| Problem | Fix |
|---|---|
| `PyAudio` fails to build | Use Python 3.10–3.12 and `pip install --upgrade pip` then retry. As a last resort: `pip install pipwin` then `pipwin install pyaudio`. |
| `mediapipe` has no matching distribution | Your Python is too new. Install 3.11 or 3.12. |
| `module 'cv2' has no attribute 'face'` | See the OpenCV note above. |
| `ModuleNotFoundError: pycaw` | `pip install pycaw comtypes` (Windows only). |

---

## 3. Get a Gemini API key (free)

Chat answers need your own key. Elenova's local commands work without one.

1. Go to **https://aistudio.google.com/apikey** and sign in with a Google account.
2. Click **Create API key** (choose or create a Google Cloud project if asked).
3. Copy the key (it usually starts with `AIza`).

The free tier has rate limits that Google can change at any time; check https://ai.google.dev/gemini-api/docs/rate-limits. If a model is rate-limited or unavailable, Elenova automatically falls back to the next model in its list.

### Give the key to Elenova (pick one)

**Option 1 — Let Elenova ask (easiest).** Run it from a terminal. If no key is found it asks you to paste one (input is hidden; on Windows **right-click** to paste). It is saved to your private data folder, not the project folder.

**Option 2 — `.env` file.**

```bash
copy .env.example .env
```

Open `.env` in Notepad and replace the placeholder:

```
GEMINI_API_KEY=AIza...your_real_key...
```

**Option 3 — environment variable** (this session only):

```bash
set GEMINI_API_KEY=AIza...your_real_key...
```

> **Never commit your key.** `.env` is in `.gitignore`. If you leak a key, delete it at https://aistudio.google.com/apikey and create a new one.

---

## 4. First run

```bash
python elenova.py
```

1. Elenova lists your microphones. If the wrong one is used, set `MIC_INDEX` near the top of `elenova.py` to the index shown.
2. **First-time face enrollment:** look at the webcam. It captures 40 samples. Slowly turn your head slightly, in good light. Press `Q` to cancel.
3. If no API key is set it prompts for one (Section 3).
4. A cyan overlay appears at the top-left of the screen.

### Using it

1. **Clap** (or make a loud sound). If it doesn't wake, lower `ELENOVA_CLAP_THRESHOLD` (default 3000).
2. Face verification runs. After 3 failures in a row it pauses for 30 seconds.
3. On "I am listening", speak a command.

### Example commands

| Say | Does |
|---|---|
| `open youtube` / `open chrome` / `open notepad` | Opens site/app |
| `open chrome on the left and whatsapp on the right` | Split-screen layout |
| `play <song name>` | Plays on YouTube |
| `search <anything>` | Google search |
| `wikipedia <topic>` | Reads a Wikipedia summary |
| `volume 40` / `brightness 70` / `mute` | Volume / brightness |
| `take a screenshot` | Saves to your data folder |
| `full system status` | Battery, CPU, RAM |
| `lock my pc` | Locks the screen |
| `close notepad` | Gracefully asks the app to close |
| `type hello world` | Types into the focused window |
| `start grammar tutor` / `start correction mode` / `normal mode` | Tutor modes |
| `set language to hindi` / `set language to auto detect` | Reply language |
| `clear memory` | Wipes chat memory |
| `add new user` | Admin only: enroll another face |
| `exit` / `quit` / `bye` | Shut down |
| anything else | Sent to Gemini |

### Hotkeys (global)

| Hotkey | Action |
|---|---|
| `Ctrl+Alt+Shift+F` | Re-enroll admin face (needs current face) |
| `Ctrl+Alt+C` | Summarize clipboard with Gemini (needs face) |
| `Ctrl+Alt+Shift+G` | Toggle gesture mouse (needs face) |
| `Ctrl+Alt+Shift+Q` | Quit immediately |

The overlay is borderless and click-through, so use **`Ctrl+Alt+Shift+Q`**, the voice command `exit`, or close the terminal to stop it.

---

## 5. Gesture control (optional)

```bash
python elenova.py --download-hand-model
```

Then run Elenova and press `Ctrl+Alt+Shift+G`.

| Gesture | Action |
|---|---|
| 1 finger (index) | Move cursor |
| Index + middle, pinch together | Click |
| 3 fingers, move hand up/down | Scroll |
| Open palm, move sideways | Snap window left/right |
| Thumbs up | Minimize |

Tuned for a right hand facing the camera; left-hand thumb detection is unreliable.

---

## 6. Command-line options

```bash
python elenova.py --help
python elenova.py --where                 # where your data lives
python elenova.py --download-hand-model
python elenova.py --reset-face            # delete enrolled faces
python elenova.py --purge-legacy          # remove old personal files from the project folder
```

## 7. Configuration

Environment variables (in `.env` or your shell):

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | — | Your Gemini key |
| `ELENOVA_USER_NAME` | `Sir` | How it addresses you |
| `ELENOVA_GEMINI_MODEL` | `gemini-2.5-flash` | Preferred model |
| `ELENOVA_FACE_THRESHOLD` | `60` | Face match distance. **Lower = stricter.** |
| `ELENOVA_CLAP_THRESHOLD` | `3000` | Wake loudness |
| `ELENOVA_DATA_DIR` | `%LOCALAPPDATA%\Elenova` | Where personal data is stored |

Your face photos, face model, chat memory, screenshots and saved API key live in the data folder (run `--where`), **outside** the project so they can't be committed by accident.

---

## Security & Privacy (read this)

**Face lock is convenience, not real security.** It uses OpenCV Haar + LBPH matching on a 2D webcam image with no liveness detection. A photo or video of you on a phone can likely pass it, and with only one enrolled person it can accept look-alikes. Do not rely on it to protect anything sensitive. Tune `ELENOVA_FACE_THRESHOLD` lower if you get false accepts (and expect more false rejects).

**Data leaves your PC in these cases:**

| What | Goes to |
|---|---|
| Your spoken command audio | Google Web Speech API (via `SpeechRecognition`) |
| Chat prompts, recent conversation, and clipboard text you summarize | Google Gemini API |
| Text Elenova speaks aloud (online voice) | Microsoft Edge TTS service |
| Wikipedia / YouTube queries | Those sites |

Chat memory is stored **unencrypted** in plain JSON in your data folder for 48 hours. Face images are stored unencrypted. Do not put the data folder in OneDrive/Dropbox/iCloud.

**Capabilities to be aware of:** voice `type ...` types into whatever window has focus; `close <app>` sends a close request to any process not on the protected list; the `keyboard` library installs global key hooks (some antivirus tools flag this).

## Troubleshooting

| Symptom | Try |
|---|---|
| Never wakes on clap | Lower `ELENOVA_CLAP_THRESHOLD` (e.g. 1500) or set `MIC_INDEX` |
| "Face verification failed" in good light | Re-enroll (`Ctrl+Alt+Shift+F`) in the lighting you normally use, or raise the threshold slightly (e.g. 70) |
| "Webcam could not be opened" | Close Teams/Zoom/browser tabs using the camera |
| "No Gemini API key is set" | Section 3; run from a terminal so it can prompt |
| Hotkeys don't work | Run the terminal as Administrator |
| Voice is robotic | You're offline; online neural voices need internet |
| Gesture says model not found | `python elenova.py --download-hand-model` |
| Elenova re-asks for the API key every start | Make sure `.env` doesn't contain the placeholder text; real key goes in `GEMINI_API_KEY=` |

## Contributing

Issues and pull requests welcome. Never include screenshots, logs, or files containing API keys or face data.

## License

Add a `LICENSE` file before publishing (for example MIT). Without one, others have no legal right to reuse your code.
