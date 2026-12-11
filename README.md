# Star Cineplex Ticket Monitor — Starter

## Windows setup
1. Extract this ZIP.
2. Install Python 3.11 or newer.
3. Open the extracted folder in File Explorer.
4. Type `cmd` in the address bar and press Enter.
5. Run:

```bat
py -m venv .venv
.venv\\Scripts\\activate
py -m pip install -r requirements.txt
copy .env.example .env
```

6. Edit `.env` and replace `CHANGE_ME` with the movie title.
7. Start the dashboard:

```bat
py -m uvicorn app:app --reload
```

8. Open http://127.0.0.1:8000

## Important
This is only a starter dashboard. Live Star Cineplex ticket detection, email alerts,
and cloud scheduling are not implemented yet. The live integration must use an
official or otherwise permitted data source. Do not bypass CAPTCHA, authentication,
anti-bot protections, or rate limits.
