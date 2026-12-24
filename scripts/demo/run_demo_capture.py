#!/usr/bin/env python3
"""Record the demo media under docs/demo/ from real runs on synthetic data.

The CLI runs live in a temporary copy of the repository. The two skill steps
replay output saved in scripts/demo/recorded/; ``--record`` makes that output
again with two headless ``claude -p`` runs (this uses your Claude plan).

    pip install click pyyaml pytest setuptools playwright pillow
    python -m playwright install chromium
    python scripts/demo/run_demo_capture.py            # needs ffmpeg on PATH
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
RECORDED = HERE / "recorded"
OUT = REPO / "docs" / "demo"
PLUGIN = "memoriant-voice-test-skill"
MODEL = "sonnet"
PROMPT = "demo@platform:/workspace$ "
CLI = ["python", "-m", "src.cli.main"]
AUGMENTED = "demo/balance_augmented.yaml"

SKILL_PROMPTS = {
    "inject-noise": (
        f"/{PLUGIN}:inject-noise demo/balance_clean.yaml\n"
        "Use the default noise configuration and do not ask questions. You have "
        "read-only tools, so do not write a file: reply with only the augmented "
        "test set as one yaml code block, then the summary."
    ),
    "score-robustness": (
        f"/{PLUGIN}:score-robustness Use runs/evidence.log.jsonl and the "
        "runs/results-*.json files. Do not ask questions and do not write files. "
        "Reply with the score report only, under 45 lines, and say plainly which "
        "components could not be measured."
    ),
}


# --- privacy -----------------------------------------------------------------

def blocklist() -> list[re.Pattern]:
    """Patterns for local identifiers. Built in memory and never written out."""
    values = {getpass.getuser(), str(Path.home()), socket.gethostname(),
              socket.gethostname().split(".")[0], str(REPO.parent)}
    for key in ("user.name", "user.email"):
        got = subprocess.run(["git", "-C", str(REPO), "config", key],
                             capture_output=True, text=True, check=False).stdout.strip()
        values.add(got)
    patterns = [re.compile(rf"(?<![A-Za-z0-9]){re.escape(v)}(?![A-Za-z0-9])", re.IGNORECASE)
                for v in values if len(v) > 2]
    patterns += [re.compile(p) for p in (
        r"/Users/\w+", r"/home/\w+", r"sk-[A-Za-z0-9_-]{16,}", r"gh[pousr]_[A-Za-z0-9]{20,}",
        r"AKIA[0-9A-Z]{16}", r"\b(?:192\.168|10\.\d+|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+\b",
    )]
    return patterns


def assert_clean(text: str, where: str) -> None:
    for pattern in blocklist():
        if pattern.search(text):
            raise SystemExit(f"Privacy check failed in {where}: a blocked value is present")


def scrub(text: str, workspace: Path) -> str:
    """Make output repo-relative and mask timestamps."""
    for root in sorted({str(workspace.resolve()), str(workspace)}, key=len, reverse=True):
        text = text.replace(root, "/workspace")
    text = text.replace(str(Path.home()), "~")
    text = re.sub(r"results-\d{4}-\d\d-\d\dT\d\d-\d\d-\d\d(\.\d+)?Z", "results-<timestamp>", text)
    return re.sub(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(\+00:00|Z)", "<timestamp>", text)


# --- real runs ---------------------------------------------------------------

def make_workspace() -> Path:
    workspace = Path(tempfile.mkdtemp(prefix="platform-demo-"))
    shutil.copytree(REPO, workspace / "repo", ignore=shutil.ignore_patterns(
        ".git", "docs", "runs", ".env*", "__pycache__", "*.egg-info", ".venv", ".pytest_cache"))
    src = workspace / "repo" / "src"
    (src / "runs").mkdir()
    (src / "demo").mkdir()
    shutil.copy(HERE / "data" / "balance_clean.yaml", src / "demo")
    (src / "demo" / "unknown_label.yaml").write_text(
        "test_set_id: flight-demo\nexpected_label: book_flight\nutterances:\n"
        "  - {id: f1, text: Book me a flight to Springfield}\n", encoding="utf-8")
    (src / "demo" / "two_lines.yaml").write_text(
        "test_set_id: llm-demo\nexpected_label: balance_inquiry\nutterances:\n"
        "  - {id: l1, text: What is my balance}\n"
        "  - {id: l2, text: How much is in my account}\n", encoding="utf-8")
    return workspace / "repo"


def run(args: list[str], cwd: Path, env: dict | None = None, check: bool = True) -> str:
    """Run a real command and return its combined, scrubbed output."""
    real = [sys.executable if a == "python" else a for a in args]
    full_env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1",
                "CI": "1", "NO_COLOR": "1", **(env or {})}
    if not env or "LLM_API_KEY" not in env:
        full_env.pop("LLM_API_KEY", None)
    proc = subprocess.run(real, cwd=cwd, env=full_env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, timeout=600, check=False)
    if check and proc.returncode:
        raise SystemExit(f"{' '.join(args)} failed:\n{proc.stdout}")
    return scrub(proc.stdout, cwd.parent).rstrip()


def write_augmented(src: Path) -> None:
    """Save the test set the inject-noise skill produced."""
    output = load_recorded("inject-noise")["output"]
    block = re.search(r"```ya?ml\n(.*?)```", output, re.DOTALL)
    if not block:
        raise SystemExit("The recorded inject-noise output has no yaml block")
    (src / AUGMENTED).write_text(block.group(1), encoding="utf-8")


def load_recorded(skill: str) -> dict:
    path = RECORDED / f"{skill}.json"
    if not path.is_file():
        raise SystemExit(f"Missing {path.relative_to(REPO)}; run with --record first")
    return json.loads(path.read_text(encoding="utf-8"))


def record_skill(skill: str, repo_copy: Path) -> None:
    """One real headless run: read-only tools, no user settings, no MCP servers."""
    proc = subprocess.run(
        ["claude", "-p", SKILL_PROMPTS[skill], "--plugin-dir", str(repo_copy),
         "--model", MODEL, "--setting-sources", "", "--strict-mcp-config",
         "--tools", "Read,Glob,Grep", "--allowedTools", "Read,Glob,Grep",
         "--no-session-persistence", "--output-format", "json"],
        cwd=repo_copy / "src", capture_output=True, text=True, timeout=600, check=False)
    if proc.returncode:
        raise SystemExit(f"claude -p failed for {skill}:\n{proc.stdout}{proc.stderr}")
    reply = json.loads(proc.stdout)
    if reply.get("is_error"):
        raise SystemExit(f"claude -p returned an error for {skill}: {reply.get('result')}")
    output = scrub(reply["result"], repo_copy.parent)
    assert_clean(output, f"recorded {skill}")
    RECORDED.mkdir(exist_ok=True)
    (RECORDED / f"{skill}.json").write_text(json.dumps({
        "skill": skill, "model": MODEL, "recorded": date.today().isoformat(),
        "prompt": SKILL_PROMPTS[skill], "output": output}, indent=2) + "\n", encoding="utf-8")
    print(f"recorded {skill}")


def record() -> None:
    repo_copy = make_workspace()
    src = repo_copy / "src"
    try:
        run([*CLI, "run", "--test-set", "demo/balance_clean.yaml"], src)
        record_skill("inject-noise", repo_copy)
        write_augmented(src)
        run([*CLI, "run", "--test-set", AUGMENTED], src)
        record_skill("score-robustness", repo_copy)
    finally:
        shutil.rmtree(repo_copy.parent)


# --- storyboard --------------------------------------------------------------

def command(src: Path, args: list[str], env: dict | None = None,
            shown: str | None = None) -> list[dict]:
    prefix = "".join(f"{k}={v} " for k, v in (env or {}).items())
    return [{"kind": "cmd", "text": PROMPT + (shown or prefix + " ".join(args))},
            {"kind": "out", "text": run(args, src, env)}]


def skill_step(skill: str) -> list[dict]:
    saved = load_recorded(skill)
    ask = saved["prompt"].split("\n")[0].split(" Use ")[0]
    return [{"kind": "note", "text": f"Recorded output of one headless skill run "
                                     f"(claude -p, {saved['model']}, read-only tools, {saved['recorded']}). "
                                     "Command shortened; full prompt in scripts/demo/recorded/"},
            {"kind": "cmd", "text": PROMPT + f'claude -p "{ask}"'},
            {"kind": "out", "text": re.sub(r"(?m)^```\w*\n?", "", saved["output"]).strip()}]


def storyboard(repo_copy: Path) -> list[dict]:
    src = repo_copy / "src"
    scenes = []

    def scene(slug, stage, title, steps):
        scenes.append({"slug": slug, "stage": stage, "title": title, "steps": steps})

    overview = []
    if shutil.which("claude"):
        overview += [{"kind": "cmd", "text": PROMPT + "claude plugin validate ."},
                     {"kind": "out", "text": run(["claude", "plugin", "validate", "."], repo_copy)
                      .split("\n")[-1]},
                     {"kind": "cmd", "text": PROMPT + f"claude plugin details {PLUGIN}"},
                     {"kind": "out", "text": run(["claude", "--plugin-dir", str(repo_copy),
                                                  "plugin", "details", PLUGIN], repo_copy)
                      .split("Projected token cost")[0].rstrip()}]
    overview += command(src, [*CLI, "run", "--help"])
    scene("01-overview", 0, "Plugin and CLI overview", overview)

    clean = command(src, ["cat", "demo/balance_clean.yaml"])
    clean += command(src, [*CLI, "run", "--test-set", "demo/balance_clean.yaml"])
    scene("02-clean-run", 2, "Clean baseline: test set in, report out", clean)

    scene("03-inject-noise", 1, "inject-noise skill: clean utterances become noisy variants",
          skill_step("inject-noise"))

    write_augmented(src)
    scene("04-noisy-run", 2, "Run the noisy variants through the classifier",
          command(src, [*CLI, "run", "--test-set", AUGMENTED]))

    guard = command(src, [*CLI, "run", "--test-set", "demo/unknown_label.yaml"])
    guard += command(src, [*CLI, "run", "--test-set", "demo/two_lines.yaml",
                           "--classifier", "llm"], env={"LLM_API_KEY": "demo_tok_000000"})
    scene("05-guardrails", 3, "Guardrails: a meaningless 0% now says so", guard)

    evidence = command(src, ["cat", "runs/evidence.log.jsonl"])
    tagged = sorted((src / "runs").glob("results-*.json"))[1]
    sample = json.loads(tagged.read_text(encoding="utf-8"))["results"][1]
    evidence += [{"kind": "note", "text": "One entry of the second run's results file, with its tags"},
                 {"kind": "out", "text": json.dumps(sample, indent=2)}]
    evidence += [{"kind": "cmd", "text": PROMPT + "python -m pytest -q"},
                 {"kind": "out", "text": run(["python", "-m", "pytest", "-q", "-p",
                                              "no:cacheprovider"], src)}]
    scene("06-evidence", 4, "Evidence log, tagged results and the test suite", evidence)

    scene("07-score", 5, "score-robustness skill: from evidence to a grade",
          skill_step("score-robustness"))
    return scenes


# --- rendering ---------------------------------------------------------------

PAGE = """<!DOCTYPE html><meta charset="utf-8"><style>
*{box-sizing:border-box}body{margin:0;width:1280px;height:720px;overflow:hidden;background:#0d1117;
color:#e6edf3;font:15px/1.4 system-ui,sans-serif;padding:18px 24px}
#flow{display:flex;gap:8px;margin-bottom:10px}#flow span{border:1px solid #30363d;border-radius:6px;
padding:3px 12px;color:#8b949e;font-size:13px}#flow span.on{background:#1f6feb;border-color:#1f6feb;color:#fff}
h1{font-size:21px;margin:0 0 10px}#term{height:603px;overflow:hidden;background:#010409;border:1px solid #30363d;
border-radius:10px;padding:14px 18px;font:13px/1.45 Menlo,Consolas,monospace}
#term div{white-space:pre-wrap;word-break:break-word}.cmd{color:#7ee787;margin-top:8px}
.note{color:#d29922;font-family:system-ui;margin:4px 0}.warn{color:#f0b72f}.bad{color:#ff7b72}
</style><div id="flow"></div><h1 id="title"></h1><div id="term"></div>
<script>
const STAGES=['Test set','Noise injection','Classify and report','Guardrails','Evidence','Score'];
function start(stage,title){
 document.getElementById('flow').replaceChildren(...STAGES.map((s,i)=>{const e=document.createElement('span');
  e.textContent=s;if(i===stage)e.className='on';return e}));
 document.getElementById('title').textContent=title;document.getElementById('term').replaceChildren();}
function line(kind,text){
 const t=document.getElementById('term'),e=document.createElement('div');e.className=kind;e.textContent=text||' ';
 if(kind==='out'&&/^Warning|^WARNING/.test(text))e.className='warn';
 else if(kind==='out'&&/^\\s+\\S+\\s+(fail|ambiguous)\\s/.test(text))e.className='bad';
 t.append(e);t.scrollTop=t.scrollHeight;}
function seek(marker){
 const t=document.getElementById('term');
 const e=[...t.children].find(c=>c.textContent.includes(marker));
 t.scrollTop=e?e.offsetTop-t.offsetTop-10:0;}
</script>"""

# The line each screenshot should start from; the top of the scene otherwise.
SHOT_FROM = {"02-clean-run": "run --test-set", "04-noisy-run": "=== Robustness Report",
             "06-evidence": "cat runs/evidence.log.jsonl"}


def capture(scenes: list[dict], scratch: Path) -> tuple[Path, dict]:
    """Play the scenes in headless Chromium; return the video and scene times."""
    from playwright.sync_api import sync_playwright

    shots = OUT / "screenshots"
    shots.mkdir(parents=True, exist_ok=True)
    for old in shots.glob("*.png"):
        old.unlink()
    times = {}
    with sync_playwright() as play:
        browser = play.chromium.launch()
        context = browser.new_context(
            viewport={"width": 1280, "height": 720}, device_scale_factor=2,
            record_video_dir=str(scratch), record_video_size={"width": 1280, "height": 720})
        page = context.new_page()
        import time
        began = time.monotonic()
        page.set_content(PAGE)
        for item in scenes:
            start = time.monotonic() - began
            page.evaluate("([s,t])=>start(s,t)", [item["stage"], item["title"]])
            page.wait_for_timeout(500)
            for step in item["steps"]:
                lines = step["text"].split("\n")
                pause = max(25, min(110, 2200 // len(lines)))
                for text in lines:
                    page.evaluate("([k,t])=>line(k,t)", [step["kind"], text])
                    page.wait_for_timeout(pause)
                page.wait_for_timeout(500)
            page.wait_for_timeout(900)
            page.evaluate("m=>seek(m)", SHOT_FROM.get(item["slug"], "\u0000"))
            page.wait_for_timeout(1600)
            assert_clean(page.inner_text("body") + page.text_content("#term"), item["slug"])
            page.screenshot(path=str(shots / f"{item['slug']}.png"))
            times[item["slug"]] = (start, time.monotonic() - began)
        video = page.video
        context.close()
        path = Path(video.path())
        browser.close()
    return path, times


def strip_png_metadata() -> None:
    try:
        from PIL import Image
    except ImportError:
        return
    for png in (OUT / "screenshots").glob("*.png"):
        with Image.open(png) as image:
            clean = image.convert("RGB")
        clean.save(png, optimize=True)


def encode(video: Path, times: dict) -> None:
    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg is needed to encode the GIFs and video")
    gifs, videos = OUT / "gifs", OUT / "videos"
    gifs.mkdir(parents=True, exist_ok=True)
    videos.mkdir(parents=True, exist_ok=True)

    def ffmpeg(*args):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True, timeout=600)

    mp4 = videos / "01-walkthrough.mp4"
    ffmpeg("-i", str(video), "-c:v", "libx264", "-crf", "26", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", "-an", "-map_metadata", "-1", "-fflags", "+bitexact",
           str(mp4))

    def gif(name, first, last, speed):
        start, end = times[first][0], times[last][1]
        graph = (f"setpts=PTS/{speed},fps=10,scale=960:-2:flags=lanczos,split[s0][s1];"
                 "[s0]palettegen=max_colors=96:stats_mode=diff[p];"
                 "[s1][p]paletteuse=dither=none:diff_mode=rectangle")
        ffmpeg("-ss", f"{start:.2f}", "-t", f"{end - start:.2f}", "-i", str(mp4),
               "-filter_complex", graph, "-loop", "0", "-map_metadata", "-1", str(gifs / name))

    slugs = list(times)
    gif("01-hero-walkthrough.gif", slugs[0], slugs[-1], 1.6)
    gif("02-noise-to-failures.gif", "03-inject-noise", "04-noisy-run", 1.2)
    gif("03-guardrails.gif", "05-guardrails", "05-guardrails", 1.0)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--record", action="store_true",
                        help="re-record the two skill outputs with claude -p first")
    if parser.parse_args().record:
        record()
    repo_copy = make_workspace()
    scratch = repo_copy.parent / "video"
    try:
        scenes = storyboard(repo_copy)
        assert_clean(json.dumps(scenes), "transcripts")
        video, times = capture(scenes, scratch)
        strip_png_metadata()
        encode(video, times)
    finally:
        shutil.rmtree(repo_copy.parent)
    for path in sorted(OUT.rglob("*.*")):
        print(f"{path.stat().st_size / 1024:8.0f} KB  {path.relative_to(REPO)}")


if __name__ == "__main__":
    main()
