import os
import io
import sys
import zipfile
import shutil
import urllib.request
from pathlib import Path

# URLs
FFMPEG_URL = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
QUARTO_URL = "https://github.com/quarto-dev/quarto-cli/releases/download/v1.6.39/quarto-1.6.39-win.zip"

TOOLS_DIR = Path("tools")

def download_and_extract(url, name, extract_filter_func=None):
    print(f"Downloading {name}...")
    try:
        with urllib.request.urlopen(url) as response:
            data = response.read()
            print(f"Downloaded {len(data) / 1024 / 1024:.2f} MB")
            
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                # Determine root folder in zip to handle stripping
                root_folder = z.namelist()[0].split('/')[0]
                
                target_dir = TOOLS_DIR / name
                if target_dir.exists():
                    shutil.rmtree(target_dir)
                target_dir.mkdir(parents=True, exist_ok=True)

                print(f"Extracting to {target_dir}...")
                for member in z.infolist():
                    if member.is_dir():
                        continue
                        
                    # Calculate new path (stripping root folder)
                    parts = member.filename.split('/')
                    if len(parts) > 1:
                        # Remove the top-level folder from the path
                        rel_path = "/".join(parts[1:])
                        target_path = target_dir / rel_path
                        
                        target_path.parent.mkdir(parents=True, exist_ok=True)
                        with z.open(member, 'r') as source, open(target_path, 'wb') as target:
                            shutil.copyfileobj(source, target)
        print(f"{name} setup complete.")
    except Exception as e:
        print(f"Failed to setup {name}: {e}")
        sys.exit(1)

def main():
    TOOLS_DIR.mkdir(exist_ok=True)
    
    # 1. Setup FFmpeg
    # Structure: tools/ffmpeg/bin/ffmpeg.exe
    download_and_extract(FFMPEG_URL, "ffmpeg")

    # 2. Setup Quarto
    # Structure: tools/quarto/bin/quarto.exe
    download_and_extract(QUARTO_URL, "quarto")

    print("\nAll tools setup successfully!")
    print(f"FFmpeg: {TOOLS_DIR/'ffmpeg'/'bin'/'ffmpeg.exe'}")
    print(f"Quarto: {TOOLS_DIR/'quarto'/'bin'/'quarto.exe'}")

if __name__ == "__main__":
    main()
