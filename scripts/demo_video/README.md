# Recording the captioned demo video

**Sunita video (15 Dec 2026, live site with Gemini):** a screen recording of a check-in on eko-ai-worker.vercel.app,
plus the Results page recorded locally, with captions in a band under the picture and title cards.

    python3 scripts/demo_video/serve.py .                        # local copy for the Results page, http://127.0.0.1:8765
    node scripts/demo_video/record_results.js                    # writes /tmp/demo/res/*.webm
    node scripts/demo_video/render_cards.js /tmp/cut             # caption bands and title cards from captions.json
    python3 scripts/demo_video/compose.py LIVE.mp4 /tmp/demo/res/*.webm /tmp/cut eko_demo_sunita.mp4

Caption times in `captions.json` are seconds into each recording; change them if the screen recording changes.

**Offline video (earlier):** `record.js` drives the local copy end to end with in-page captions. Without
`GEMINI_API_KEY` the check-in runs in offline mode, and the video says so on screen.
`record_sunita.js` is the same, playing Sunita offline on the new UI (not used for the final video).
