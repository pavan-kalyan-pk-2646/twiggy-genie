"""Makes the food photographs with a local, open image model. No web images are used.

    python generate.py <folder with sd-cli and models> <folder for full-size PNGs> [slug ...]

Model: Z-Image-Turbo (Apache 2.0) through stable-diffusion.cpp. Finished pictures are skipped, so it can be stopped and started.
"""
import ctypes
import json
import os
import subprocess
import sys
import time
import zlib
from pathlib import Path

here, tool, out = Path(__file__).parent, Path(sys.argv[1]), Path(sys.argv[2])
only = set(sys.argv[3:])
STYLE = ("A real photograph from a premium restaurant menu, photorealistic. {} Only the food and its tableware are in the picture. The dish fills most of the frame, centred, seen from a 35 degree angle. "
         "Dark espresso brown wooden tabletop, softly blurred dark warm brown background, warm key light from the left with gentle highlights, natural shadows, shallow depth of field, true-to-life textures and proportions. No people, no candles, no equipment, no text, no logo, no watermark.")
env = {**os.environ, "GGML_VK_ALLOW_SYSMEM_FALLBACK": "1", "GGML_VK_SUBALLOCATION_BLOCK_SIZE": "536870912", "GGML_VK_MAX_NODES_PER_SUBMIT": "8"}
BELOW_NORMAL = 0x00004000
SIZE = os.environ.get("PHOTO_SIZE", "640")  # the site never shows one wider


def wait_for_mains() -> None:
    """On a laptop, works only while plugged in, and keeps the computer awake only while it is working."""
    if os.name != "nt":
        return
    power, said = (ctypes.c_ubyte * 12)(), False
    while ctypes.windll.kernel32.GetSystemPowerStatus(power) and power[0] == 0:
        if not said:
            print("On battery. Waiting for the charger.", flush=True)
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
            said = True
        time.sleep(30)
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)


(out / "generate.pid").write_text(str(os.getpid()))
for group, slug, name, look in json.loads((here / "dishes.json").read_text("utf-8")):
    f = out / group / f"{slug}.png"
    if f.exists() or only and slug not in only:
        continue
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp.png")
    override = here / "seeds.json"
    seed = (json.loads(override.read_text()) if override.exists() else {}).get(slug, zlib.crc32(slug.encode()) % 100000)
    for attempt in range(8):
        wait_for_mains()
        t = time.time()
        r = subprocess.run([str(tool / "bin/sd-cli.exe"), "--diffusion-model", str(tool / "m/zimage.gguf"), "--llm", str(tool / "m/qwen3.gguf"), "--vae", str(tool / "m/ae.safetensors"),
                            "--cfg-scale", "1.0", "--steps", "8", "-H", SIZE, "-W", SIZE, "--offload-to-cpu", "--vae-tiling", "--seed", str(seed), "-o", str(tmp),
                            "-p", STYLE.format(look[0].upper() + look[1:] + ".")], env=env, capture_output=True, creationflags=BELOW_NORMAL if os.name == "nt" else 0)
        if r.returncode == 0 and tmp.exists():
            tmp.rename(f)
            print(f"{slug} {time.time() - t:.0f}s", flush=True)
            break
        why = [x for x in (r.stdout + r.stderr).decode("utf-8", "replace").replace("\r", "\n").splitlines() if "[E]" in x]
        print(f"{slug} attempt {attempt + 1} failed after {time.time() - t:.0f}s, exit {r.returncode}: {why[0][:160] if why else 'no message'}", flush=True)
        time.sleep(30 + 30 * attempt)  # usually another program is using the graphics chip
