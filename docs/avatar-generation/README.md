# Avatar generation checkpoint

The user authorized autonomous continuation of all available player avatars, with progress saved in Git. An active Codex Goal continues this thread across batches.

- Read checkpoint.json and catalogue.json first; compare installed PNGs to avoid duplicates.
- Approved style: app/web/static/player_avatars/cartoon-v2/5.png.
- References: data/runtime/player_avatars/references/{api_id}.png. If missing, use the public photo_url recorded in the catalogue and validate it before generation.
- Use only built-in image_gen, one image per player. Inspect each reference first. Match observed skin/hair/face traits with a strongly illustrated cartoon style, thick dark outlines, large expressive eyes and simplified shapes. Use unbranded club colors and a transparent background.
- Review every output before installation. Preserve original generated files. Use install_player_avatar.py or the reviewed batch installer; do not overwrite existing approved PNGs.
- Public assets: app/web/static/player_avatars/cartoon-v2/{api_id}.png.
- Prompts and generation manifests are backed up here. Runtime copies remain under data/runtime/player_avatars/.
- Keep both this checkpoint and runtime progress current. Do not copy credentials, authentication sessions, database dumps or raw administrative row backups into Git.

The local one-off timer in tools/resume_avatars_at.ps1 queues a resume request for this exact thread on 5 December 2026 at 14:45 Europe/Rome. The 14:45 attempt failed on 5 December with a UNC/native-launcher PowerShell error. The launcher has been corrected; no later restart is scheduled. Local state/logs are under data/runtime/. Running the script with -DryRun only describes its action. The computer must remain awake and connected; the queue request still depends on available usage quota and a reachable local Codex daemon.

Runtime helper copies needed to resume are under tools/avatar-generation/. The batch runner is code for the Codex functions.exec environment, not a standalone Node or paid image API process.

When restoring onto a fresh checkout, copy the versioned catalogue, prompts and manifests back into the corresponding data/runtime/player_avatars locations before using the existing runtime scripts. References may be downloaded from their public photo_url if not already present. The approved installed PNGs are committed in app/web/static/player_avatars/cartoon-v2/.

The code_mode_helpers.json file contains orchestration source strings for restoring the thread-local functions store; it contains no credentials. Load those helpers and builtin_batch_runner.mjs only in the Codex code-mode environment, where the tools object and built-in image generation are available.

After manual review and installation of every member of a batch, run the finalizer from the project root:
.venv/bin/python tools/avatar-generation/finalize_batch.py --manifest data/runtime/player_avatars/batch_<date>_<name>.json --reviewed <all batch api IDs>
It verifies the installed assets and updates runtime and versionable checkpoint files. It does not generate, approve, install, commit or push images on its own.

Use -VerifyLauncher to exercise only the corrected native launcher with codex queue --help. This check creates no message and schedules no new restart.
