FACTEX AI — Windows starter release
=====================================

WHAT IT DOES
- Searches Pexels for reusable stock video footage matching the topic/scenes.
- Generates a short narration (built-in starter facts; optional OpenAI API key for topic-specific scripts).
- Creates AI narration using Microsoft Edge text-to-speech voices.
- Adds burned-in captions and edits a 1080x1920 (9:16) MP4.
- Saves output in the output folder.

INSTALL
1. Install Python 3.11 (64-bit) from:
   https://www.python.org/downloads/release/python-3119/
   During setup, tick "Add python.exe to PATH".
2. Extract this FACTEX_AI folder somewhere easy, e.g. Desktop.
3. Double-click install.bat and wait for it to finish.
4. Double-click run.bat.

API KEYS
Pexels key (required):
1. Visit https://www.pexels.com/api/
2. Create/sign in to a Pexels account and request a free API key.
3. Paste the key into FACTEX AI. Follow Pexels API and media license terms.

OpenAI key (optional):
1. Visit https://platform.openai.com/api-keys
2. Create a key and paste it into the app.
3. API usage is billed separately; ChatGPT subscription does not include API credits.
Without an OpenAI key, the app uses its small built-in sample fact library and a generic fallback script.

OUTPUT
Your MP4 and last_script.txt are saved in FACTEX_AI/output.
Video format: 1080x1920, 30 fps, MP4.

IMPORTANT
- Pexels search results are stock footage, not guaranteed viral clips or exact documentary evidence.
- Check facts and the rights/terms for every asset before publishing. Keep a record of asset sources.
- Do not paste API keys into public posts or share screenshots showing them.
- This is an initial working starter version. It requires an internet connection for Pexels and online voice generation.
- If a clip search fails, try a shorter or more general topic such as "ocean", "space", "sharks", or "history".
