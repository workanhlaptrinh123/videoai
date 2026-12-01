# PhongBanAI production v2 on the laptop (ported from VPS3, 28/10/2026)

Agents SUBMIT, the worker EXECUTES.
- Worker: Task Scheduler "PhongBanAI-Production-Worker" (at logon, hidden, restarts on failure)
  runs `C:\PhongBanAI\.venv\Scripts\pythonw.exe -X utf8 production_worker.py`; one process serves
  the live queue (state\workflow.sqlite3) and the pilot queue (state\production-pilot.sqlite3).
  Log: C:\PhongBanAI\state\production-worker.log (+ .heartbeat).
- Steps: prepare (Pexels + edge-tts in parallel, cache video-factory\.production-cache) -> evidence-pre
  -> check-pre (code gate, replaces AI QA-pre) -> render (software capture) -> evidence-post
  -> qa-post (one aid-qa call via openclaw agent; aid-qa writes its report, worker records the verdict)
  -> handoff -> delivery (live only: tools\aid-sheet\aid_sheet.py add-job, new row PA/PA).
- CLI (agents): `C:\PhongBanAI\.venv\Scripts\python.exe C:\PhongBanAI\tools\production\aid_production.py [--pilot] submit|status|wait|retry|reconcile|approval ...`
  `aid_workflow.py validate-content --script FILE`.
- QA limit 10 verdicts/step (workflow.POLICY). Pilot = no Sheet/Drive/Telegram/posting.
- Stop the worker: `schtasks /End /TN PhongBanAI-Production-Worker`; disable: `/Change /DISABLE`.
- Rollback: disable the task and restore the AGENTS.md *.bak-20261028-2034 backups; the old
  pbai_video.py flow (aid-video) is unchanged and still works.
