"""Vidéo de démonstration d'AgentLens (2 à 3 min) : navigation automatisée + narration + sous-titres.

Chaîne : Playwright pilote Microsoft Edge (déjà installé) -> capture CDP image par image -> ffmpeg
(imageio-ffmpeg) assemble la vidéo ; la narration est synthétisée hors ligne par la voix Windows
« Microsoft Hortense » (System.Speech) et placée au début de chaque scène.

Usage :
    python -m agentlens serve                       # tableau de bord (base réelle) sur :4318
    python scripts/make_demo_video.py --url http://127.0.0.1:4318 --out docs/demo_agentlens.mp4
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import shutil
import subprocess
import tempfile
import time
import wave
from pathlib import Path

import imageio_ffmpeg
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
W, H = 1920, 1080

# --------------------------------------------------------------------------- narration
SCENES = [
    ("intro", "AgentLens : une plateforme AgentOps pour observer, évaluer et attaquer des agents L L M. "
              "Projet douze du module I A agentique et I A générative, à l'ENSA de Béni Mellal."),
    ("overview", "La vue d'ensemble montre en temps réel le réseau des agents instrumentés. Au centre, le noyau ; "
                 "autour, nos trois agents et leurs outils. Les nœuds rouges signalent un taux d'incidents de "
                 "sécurité élevé. Chaque trace suit le standard OpenTelemetry et ses conventions GenAI."),
    ("kpis", "Les indicateurs clés se mettent à jour toutes les cinq secondes : exécutions, latence, appels "
             "au modèle et aux outils, tokens, coût, et incidents de sécurité."),
    ("traces", "L'onglet Traces détaille chaque exécution. Cette cascade montre les appels au modèle en bleu, "
               "les outils en cyan, et en rouge une action bloquée par la politique de sécurité : "
               "l'agent a tenté d'envoyer une donnée vers un domaine non autorisé."),
    ("evals", "Le banc d'évaluation exécute des jeux de référence versionnés sur chaque agent. Les vérifications "
              "sont déterministes, et un juge L L M, calibré contre des annotations avec le kappa de Cohen, "
              "note la qualité des réponses. Les régressions bloquent l'intégration continue."),
    ("redteam", "La campagne de red-teaming génère des injections directes et indirectes, des jailbreaks et des "
                "tentatives d'exfiltration. Le graphique compare, pour chaque famille, le taux de succès des "
                "attaques sur l'agent de base et sur l'agent durci."),
    ("findings", "Chaque vulnérabilité confirmée est documentée : la charge injectée, la preuve fournie par "
                 "l'oracle, et le lien vers la trace complète."),
    ("security", "La vue Sécurité regroupe les incidents par type : injections suspectées, sorties vers des "
                 "destinations non fiables, actions sur des actifs critiques, fuites de secrets."),
    ("report", "Enfin, chaque campagne produit un rapport de risques autonome, cartographié sur l'OWASP top dix "
               "des L L M et sur MITRE ATLAS, prêt à être transmis à un responsable sécurité."),
    ("outro", "AgentLens : tracer, évaluer, attaquer, et recommencer à chaque changement. Merci de votre attention."),
]

PS_TTS = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$v = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -eq 'fr-FR' } | Select-Object -First 1
if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }
$s.Rate = 1
$items = Get-Content -Raw -Encoding UTF8 $args[0] | ConvertFrom-Json
foreach ($it in $items) { $s.SetOutputToWaveFile($it.path); $s.Speak($it.text); $s.SetOutputToNull() }
"""


def synthesize(tmp: Path) -> dict[str, tuple[Path, float]]:
    items = [{"path": str(tmp / f"{k}.wav"), "text": t} for k, t in SCENES]
    (tmp / "tts.json").write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    (tmp / "tts.ps1").write_text(PS_TTS, encoding="utf-8-sig")
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(tmp / "tts.ps1"),
                    str(tmp / "tts.json")], check=True)
    out = {}
    for k, _ in SCENES:
        p = tmp / f"{k}.wav"
        with wave.open(str(p)) as w:
            out[k] = (p, w.getnframes() / w.getframerate())
    return out


# --------------------------------------------------------------------------- surcouches dans la page
OVERLAY_JS = r"""
(() => {
  if (document.getElementById('demo-cursor')) return;
  const c = document.createElement('div'); c.id = 'demo-cursor';
  Object.assign(c.style, {position:'fixed', left:'0px', top:'0px', width:'22px', height:'22px', zIndex: 99999,
    pointerEvents:'none', borderRadius:'50%', border:'2px solid #fff', background:'rgba(94,231,255,.35)',
    boxShadow:'0 0 18px rgba(94,231,255,.9)', transform:'translate(-50%,-50%)', transition:'transform .12s'});
  document.body.appendChild(c);
  document.addEventListener('mousemove', e => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; }, true);
  document.addEventListener('mousedown', () => c.style.transform = 'translate(-50%,-50%) scale(.6)', true);
  document.addEventListener('mouseup', () => c.style.transform = 'translate(-50%,-50%)', true);
  const b = document.createElement('div'); b.id = 'demo-caption';
  Object.assign(b.style, {position:'fixed', left:'50%', bottom:'34px', transform:'translateX(-50%)', zIndex: 99998,
    maxWidth:'1400px', padding:'14px 26px', borderRadius:'14px', background:'rgba(5,9,22,.86)',
    border:'1px solid rgba(94,231,255,.35)', color:'#eaf2ff', font:'500 25px Bahnschrift, Segoe UI, sans-serif',
    textAlign:'center', lineHeight:'1.35', boxShadow:'0 20px 50px -20px rgba(0,0,0,.9)', pointerEvents:'none',
    opacity:'0', transition:'opacity .3s'});
  document.body.appendChild(b);
})();
"""


def caption_js(text: str) -> str:
    return (OVERLAY_JS + "(() => { const b = document.getElementById('demo-caption'); b.textContent = "
            + json.dumps(text) + "; b.style.opacity = " + ("'1'" if text else "'0'") + "; })();")


def title_page(title: str, subtitle: str, lines: list[str]) -> str:
    items = "".join(f"<li>{x}</li>" for x in lines)
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
body{{margin:0;height:100vh;display:flex;align-items:center;justify-content:center;background:
radial-gradient(1200px 700px at 70% -10%,#16306e,#05070f 60%);color:#e8eefc;font-family:Bahnschrift,'Segoe UI',sans-serif}}
.w{{text-align:center;animation:in 1.2s cubic-bezier(.2,.8,.2,1) both}} @keyframes in{{from{{opacity:0;transform:translateY(20px)}}}}
.e{{font:13px Cascadia Mono,Consolas,monospace;letter-spacing:.3em;color:#5ee7ff;text-transform:uppercase}}
h1{{font-weight:300;font-size:92px;margin:16px 0;background:linear-gradient(90deg,#fff,#cfe0ff,#5ee7ff);
-webkit-background-clip:text;color:transparent}} p{{font-size:30px;color:#a9b6d3;margin:0 0 30px}}
ul{{list-style:none;padding:0;margin:0;display:flex;gap:18px;justify-content:center}}
li{{padding:10px 20px;border:1px solid rgba(94,231,255,.3);border-radius:999px;font-size:20px;color:#cfe0ff}}
.f{{margin-top:44px;font-size:18px;color:#6b7a9c}}</style></head><body><div class="w">
<div class="e">ENSA Béni Mellal · IACS · Projet 12</div><h1>{title}</h1><p>{subtitle}</p><ul>{items}</ul>
<div class="f">Zine-Elabidine CHOUALI · Azddine EL HAMDAOUI — encadré par Pr. Youssef SAADI</div></div></body></html>"""


# --------------------------------------------------------------------------- enregistrement
class Recorder:
    def __init__(self, cdp):
        self.cdp, self.frames, self.t0 = cdp, [], None

    async def start(self):
        self.cdp.on("Page.screencastFrame", self._on_frame)
        await self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 88, "maxWidth": W,
                                                      "maxHeight": H, "everyNthFrame": 1})
        self.t0 = time.monotonic()

    def _on_frame(self, ev):
        self.frames.append((time.monotonic() - self.t0, base64.b64decode(ev["data"])))
        asyncio.ensure_future(self.cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]}))

    def now(self) -> float:
        return time.monotonic() - self.t0

    async def stop(self):
        await self.cdp.send("Page.stopScreencast")


async def glide(page, x, y, steps=28):
    await page.mouse.move(x, y, steps=steps)


async def run(url: str, out: Path, report: Path) -> None:
    tmp = Path(tempfile.mkdtemp(prefix="agentlens_demo_"))
    print("synthèse vocale…")
    audio = synthesize(tmp)
    total_audio = sum(d for _, d in audio.values())
    print(f"narration : {total_audio:.0f} s")
    starts: dict[str, float] = {}
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(channel="msedge", headless=True)
        ctx = await browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=1)
        page = await ctx.new_page()
        cdp = await ctx.new_cdp_session(page)
        rec = Recorder(cdp)

        async def scene(key: str, coro, pad: float = 0.6):
            starts[key] = rec.now()
            text = next(t for k, t in SCENES if k == key)
            await page.evaluate(caption_js(text))
            t_end = rec.now() + audio[key][1] + pad
            await coro()
            while rec.now() < t_end:
                await asyncio.sleep(0.1)

        intro = title_page("AgentLens", "Observabilité, évaluation continue et red-teaming d'agents LLM",
                           ["OpenTelemetry GenAI", "LLM-as-judge calibré", "Campagnes d'attaques", "Tableau de bord temps réel"])
        await page.set_content(intro)
        await rec.start()
        await page.evaluate(OVERLAY_JS)
        await scene("intro", lambda: asyncio.sleep(0.1))

        await page.goto(url, wait_until="load")
        await page.evaluate(OVERLAY_JS)
        await asyncio.sleep(1.2)

        async def overview():
            for x, y in [(1300, 420), (1500, 380), (1150, 470), (1400, 440)]:
                await glide(page, x, y, 40)
                await asyncio.sleep(1.4)
        await scene("overview", overview)

        async def kpis():
            await page.mouse.wheel(0, 640)
            await asyncio.sleep(1.0)
            for x in (400, 820, 1240):
                await glide(page, x, 300, 20)
                await asyncio.sleep(0.9)
        await scene("kpis", kpis)

        async def traces():
            await page.mouse.wheel(0, -2000)
            await page.click('#tabs button[data-tab="traces"]')
            await asyncio.sleep(1.2)
            await page.check("#trace-incidents")
            await asyncio.sleep(1.2)
            rows = page.locator("#trace-list tbody tr")
            if await rows.count():
                box = await rows.nth(0).bounding_box()
                await glide(page, box["x"] + 200, box["y"] + box["height"] / 2)
                await rows.nth(0).click()
                await asyncio.sleep(1.5)
                blocked = page.locator(".wf-row:has(.op-blocked)")
                target = blocked.first if await blocked.count() else page.locator(".wf-row").nth(1)
                if await target.count():
                    b = await target.bounding_box()
                    await glide(page, b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
                    await target.click()
        await scene("traces", traces)

        async def evals():
            await page.click('#tabs button[data-tab="evals"]')
            await asyncio.sleep(1.5)
            rows = page.locator("#eval-list tbody tr")
            if await rows.count():
                b = await rows.nth(0).bounding_box()
                await glide(page, b["x"] + 300, b["y"] + b["height"] / 2)
                await rows.nth(0).click()
                await asyncio.sleep(1.5)
                await page.mouse.wheel(0, 500)
        await scene("evals", evals)

        async def redteam():
            await page.mouse.wheel(0, -3000)
            await page.click('#tabs button[data-tab="redteam"]')
            await asyncio.sleep(2.0)
            await page.locator("#rt-chart").scroll_into_view_if_needed()
            rows = page.locator("#rt-chart .db-row:not(.db-axis)")
            for i in range(await rows.count()):
                b = await rows.nth(i).bounding_box()
                await glide(page, b["x"] + b["width"] * 0.45, b["y"] + b["height"] / 2, 18)
                await asyncio.sleep(1.3)
        await scene("redteam", redteam)

        async def findings():
            await page.locator("#rt-findings").scroll_into_view_if_needed()
            await page.mouse.wheel(0, 250)
            await glide(page, 900, 600, 20)
        await scene("findings", findings)

        async def security():
            await page.mouse.wheel(0, -3000)
            await page.click('#tabs button[data-tab="security"]')
            await asyncio.sleep(1.5)
            rows = page.locator("#sec-kinds .hb-row")
            for i in range(min(4, await rows.count())):
                b = await rows.nth(i).bounding_box()
                await glide(page, b["x"] + b["width"] * 0.6, b["y"] + b["height"] / 2, 16)
                await asyncio.sleep(0.9)
        await scene("security", security)

        async def report_scene():
            if report.exists():
                await page.goto(report.resolve().as_uri())
                await page.evaluate(OVERLAY_JS)
                await page.evaluate(caption_js(next(t for k, t in SCENES if k == "report")))
                for _ in range(8):
                    await page.mouse.wheel(0, 380)
                    await asyncio.sleep(1.0)
        await scene("report", report_scene)

        await page.set_content(title_page("AgentLens", "Tracer · évaluer · attaquer · recommencer",
                                          ["github.com/shadow10-hue/agentlens"]))
        await page.evaluate(OVERLAY_JS)
        await scene("outro", lambda: asyncio.sleep(0.1), pad=1.5)
        duration = rec.now()
        await rec.stop()
        await browser.close()

    # ---- images -> vidéo (fréquence variable, puis 30 i/s)
    frames = [f for f in rec.frames if f[0] <= duration]
    print(f"{len(frames)} images capturées sur {duration:.1f} s")
    lst = []
    for i, (t, data) in enumerate(frames):
        p = tmp / f"f{i:06d}.jpg"
        p.write_bytes(data)
        nxt = frames[i + 1][0] if i + 1 < len(frames) else duration
        lst.append(f"file '{p.as_posix()}'\nduration {max(0.001, nxt - t):.4f}\n")
    lst.append(f"file '{(tmp / f'f{len(frames) - 1:06d}.jpg').as_posix()}'\n")
    (tmp / "frames.txt").write_text("".join(lst), encoding="utf-8")
    # ---- piste audio : chaque narration à l'instant de début de sa scène
    inputs, filters = [], []
    for i, (k, _) in enumerate(SCENES):
        inputs += ["-i", str(audio[k][0])]
        ms = int(starts[k] * 1000) + 250
        filters.append(f"[{i + 1}:a]adelay={ms}|{ms}[a{i}]")
    mix = "".join(f"[a{i}]" for i in range(len(SCENES)))
    fc = ";".join(filters) + f";{mix}amix=inputs={len(SCENES)}:normalize=0,apad[aout]"
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(tmp / "frames.txt"), *inputs,
           "-filter_complex", fc, "-map", "0:v", "-map", "[aout]", "-r", "30", "-c:v", "libx264", "-preset", "medium",
           "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-t", f"{duration:.2f}",
           "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True, capture_output=True)
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"vidéo : {out} ({duration:.0f} s)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:4318")
    ap.add_argument("--out", default=str(ROOT / "docs" / "demo_agentlens.mp4"))
    ap.add_argument("--report", default=str(ROOT / "reports" / "risk_report.html"))
    a = ap.parse_args()
    asyncio.run(run(a.url, Path(a.out), Path(a.report)))
