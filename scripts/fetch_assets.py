import json
import os
import subprocess
import sys
import urllib.parse
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "vendor"
FACEPORTS = VENDOR / "faceports"
FONTS = VENDOR / "fonts"
COMPILER = VENDOR / "easyface_compiler"
MICREATE = VENDOR / "micreate"
REFS = VENDOR / "rw5_refs"

for d in [FACEPORTS, FONTS, COMPILER, MICREATE, REFS]:
    d.mkdir(parents=True, exist_ok=True)


def download(url: str, dest: Path):
    if dest.exists() and dest.stat().st_size > 0:
        print(f"[SKIP] {dest.name} ({dest.stat().st_size} bytes)")
        return True
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["curl.exe", "-fSL", "--retry", "2", "--max-time", "60", "-o", str(dest), url]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(f"[FAIL] {url} -> {res.stderr.strip()}")
        if dest.exists():
            dest.unlink()
        return False
    print(f"[OK]   {dest.relative_to(ROOT)} ({dest.stat().st_size} bytes)")
    return True


def gh_raw(owner: str, repo: str, branch: str, path: str) -> str:
    encoded = "/".join(urllib.parse.quote(seg) for seg in path.split("/"))
    return f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{encoded}"


# 1. Apple Watch authentic assets from GoldenChaos/FacePorts
faceports_files = [
    "Watch Face Assets/Hands/42mm Hour Hand.png",
    "Watch Face Assets/Hands/42mm Hour Hand Inlay.png",
    "Watch Face Assets/Hands/42mm Hour Hand Shadow.png",
    "Watch Face Assets/Hands/42mm Minute Hand.png",
    "Watch Face Assets/Hands/42mm Minute Hand Inlay.png",
    "Watch Face Assets/Hands/42mm Minute Hand Shadow.png",
    "Watch Face Assets/Hands/42mm Second Hand.png",
    "Watch Face Assets/Hands/42mm Second Hand Shadow.png",
    "Watch Face Assets/Hands/42mm Center Pin Large.png",
    "Watch Face Assets/Hands/42mm Center Pin Small.png",
    "Watch Face Assets/Complications/42mm Large Corner Gauge Top Left.png",
    "Watch Face Assets/Complications/42mm Large Corner Gauge Top Right.png",
    "Watch Face Assets/Complications/42mm Large Corner Gauge Bottom Left.png",
    "Watch Face Assets/Complications/42mm Large Corner Gauge Bottom Right.png",
    "Watch Face Assets/Complications/42mm Medium Corner Gauge Top Left.png",
    "Watch Face Assets/Complications/42mm Medium Corner Gauge Top Right.png",
    "Watch Face Assets/Complications/42mm Medium Corner Gauge Bottom Left.png",
    "Watch Face Assets/Complications/42mm Medium Corner Gauge Bottom Right.png",
    "Watch Face Assets/Complications/42mm Large Temperature Gauge.png",
    "Watch Face Assets/Complications/42mm Medium Temperature Gauge.png",
    "Watch Face Assets/Complications/42mm Gauge Indicator Tinted.png",
    "Watch Face Assets/Complications/42mm Gauge Indicator Transparent.png",
    "Watch Face Assets/Complications/42mm Circular Gauge.png",
    "Watch Face Assets/California Fullscreen/California Fullscreen 42mm - Symbols - Arabic.png",
    "Watch Face Assets/Typograph/Typograph I 42mm - Arabic Rounded.png",
    "Watch Face Assets/Infograph/Infograph 42mm - Dial.png",
]

for p in faceports_files:
    download(gh_raw("GoldenChaos", "FacePorts", "main", p), FACEPORTS / Path(p).name)

# 2. Apple SF Compact Display / Rounded & SF Pro Rounded fonts
font_files = [
    "SF Compact/SF-Compact-Display-Bold.otf",
    "SF Compact/SF-Compact-Display-Semibold.otf",
    "SF Compact/SF-Compact-Rounded-Regular.otf",
    "SF Compact/SF-Compact-Rounded-Medium.otf",
    "SF Compact/SF-Compact-Rounded-Semibold.otf",
    "SF Compact/SF-Compact-Rounded-Bold.otf",
    "SF Pro/SF-Pro-Rounded-Medium.otf",
    "SF Pro/SF-Pro-Rounded-Semibold.otf",
    "SF Pro/SF-Pro-Rounded-Bold.otf",
]
for p in font_files:
    download(gh_raw("chrstph-gg", "sf-windows", "main", p), FONTS / Path(p).name)

# 3. Mi-Create schemas & unpacker
micreate_files = [
    "src/data/devices.json",
    "src/data/sources.json",
    "src/data/fprj/propertiesFprj.json",
    "src/compiler/unpack.exe",
    "src/compiler/compile.exe",
]
for p in micreate_files:
    download(gh_raw("ooflet", "Mi-Create", "main", p), MICREATE / Path(p).name)

# 4. EasyFace Gen2 Compiler v4.51 (supports Redmi Watch 5)
ef_zip = COMPILER / "EasyFace_Gen2_CompilerV451.zip"
if download(
    "https://github.com/m0tral/EasyFace/releases/download/v4.51/EasyFace_Gen2_CompilerV451.zip",
    ef_zip,
):
    extract_dir = COMPILER / "v451"
    if not extract_dir.exists():
        with zipfile.ZipFile(ef_zip, "r") as zf:
            zf.extractall(extract_dir)
        print(f"[UNZIP] Extracted EasyFace v4.51 -> {extract_dir}")

# 5. Reference real working xmrw5 .bin from AstroBox-Repo
download(
    gh_raw("Cannyworks29", "Three-Disk-Hands", "main", "manifest_v2.json"),
    REFS / "three_disk_manifest.json",
)
download(
    gh_raw("Cannyworks29", "Three-Disk-Hands", "main", "downloads/红米 Watch5-圆饼三指针 .bin"),
    REFS / "rw5_three_disk.bin",
)
download(
    gh_raw("DevonStee", "astrobox-resource-979866159539", "main", "manifest_v2.json"),
    REFS / "md_edge_manifest.json",
)

# Check md_edge_manifest to find its xmrw5 bin (has rings + weather + steps!)
m_path = REFS / "md_edge_manifest.json"
if m_path.exists():
    try:
        m = json.loads(m_path.read_text(encoding="utf-8"))
        dl = m.get("downloads", {})
        x5 = dl.get("xmrw5")
        if isinstance(x5, dict) and x5.get("file_name"):
            fname = x5["file_name"]
            download(
                gh_raw("DevonStee", "astrobox-resource-979866159539", "main", f"downloads/{fname}"),
                REFS / "rw5_md_edge.bin",
            )
    except Exception as e:
        print("manifest parse err:", e)

print("DONE")
