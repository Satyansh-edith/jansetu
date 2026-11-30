# Deploy the JanSetu web edition

Import https://github.com/Satyansh-edith/jansetu into Vercel and select branch `main`.
Authorize Vercel to access this private repository.

- Root Directory: leave at the repository root (`.`).
- Framework Preset: Other.
- Build Command: `npm run build`.
- Output Directory: `dist`.
- Install Command: `npm install --ignore-scripts`.
- Environment variables: none.

The root `vercel.json` supplies these build settings. Click Deploy; subsequent pushes to main trigger deployments when the Git integration is connected.

The build copies only frontend files, the scheme catalogue and the background asset into `dist`. A downloadable ZIP intentionally includes Python application source, setup scripts, and the catalogue. Recordings, local feedback, environment files and model weights are excluded. Visitors can download the ZIP without GitHub access; the repository can remain private.

## Included

37 scheme records, English/Hindi details, keyword search, audience filters, state filters, eligibility/benefit/application summaries, official links, responsive layout and accessible detail dialogs. Category-based filtering is not an eligibility assessment. State schemes are excluded by default until a state or Browse all states is selected.

## Not included in this static edition

Python AI chat, semantic retrieval, Whisper transcription, audio upload, server-side TTS, conversation memory and feedback storage. The existing Gradio application remains available separately. Connecting these later requires a separately hosted backend.

## Local preview

Run `npm run build`, then `python -m http.server 8088 --directory dist` and open http://localhost:8088.
The data is rebuilt from `data/schemes_kb.json` on every deployment.

Vercel build documentation: https://vercel.com/docs/builds/configure-a-build

## Local download
The Download full app button serves `/downloads/JanSetu-Local-App.zip`. Every build generates it from an explicit source allowlist in `scripts/package-local.mjs`; no manual ZIP refresh is needed. Windows setup/start scripts and Mac/Linux instructions are included. This does not host the AI backend online.
