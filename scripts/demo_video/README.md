# Recording the captioned demo video

`serve.py` serves `public/` and the four `api/*.py` handlers locally, the same code Vercel runs.
`record.js` drives the site with Playwright, adds captions and title cards, and records a WebM.

    python3 scripts/demo_video/serve.py .            # http://127.0.0.1:8765
    node scripts/demo_video/record.js                # writes /tmp/demo/vid/*.webm
    ffmpeg -i /tmp/demo/vid/*.webm -c:v libx264 -crf 23 -pix_fmt yuv420p eko_demo.mp4

Without `GEMINI_API_KEY` the check-in runs in offline mode, and the video says so on screen.
