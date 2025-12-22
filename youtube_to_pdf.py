# pip install yt-dlp faster-whisper google-generativeai

import os
import sys
import subprocess
import shutil
import logging
import argparse
import time
import urllib.request
from pathlib import Path
from typing import Optional

# Third-party imports
try:
    import yt_dlp
    from openai import OpenAI
    from dotenv import load_dotenv
except ImportError as e:
    print(f"Error: Missing dependency. {e}")
    print("Please run: pip install -r requirements.txt")
    sys.exit(1)

# Configuration
LOG_FORMAT = '%(asctime)s - %(levelname)s - %(message)s'
logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

# Constants
OPENAI_MODEL = "gpt-4o" # or "gpt-3.5-turbo"

def check_system_dependencies():
    """Checks if external tools (ffmpeg, quarto) are installed, verifying local tools first."""
    
    # Define local tool paths
    base_dir = Path(__file__).parent
    local_ffmpeg = base_dir / "tools" / "ffmpeg" / "bin"
    local_quarto = base_dir / "tools" / "quarto"

    # Prepend to PATH if they exist
    if local_ffmpeg.exists():
        os.environ["PATH"] = str(local_ffmpeg) + os.pathsep + os.environ["PATH"]
        logger.info(f"Added local FFmpeg to PATH: {local_ffmpeg}")
    
    if local_quarto.exists():
        os.environ["PATH"] = str(local_quarto) + os.pathsep + os.environ["PATH"]
        # Fix for portable zip structure where share folder contents are at root
        os.environ["QUARTO_SHARE_PATH"] = str(local_quarto)
        logger.info(f"Added local Quarto to PATH: {local_quarto}")
        logger.info(f"Set QUARTO_SHARE_PATH: {local_quarto}")

    missing = []
    if not shutil.which("ffmpeg"):
        missing.append("ffmpeg")
    if not shutil.which("quarto"):
        missing.append("quarto")
    
    if missing:
        logger.error(f"Missing system dependencies: {', '.join(missing)}")
        logger.error("Attempting to run setup_tools.py to install them locally...")
        # Optional: Auto-run setup if missing (or just warn user)
        sys.exit(1)
    logger.info("System dependencies check passed.")

def setup_openai_api():
    """Configures the OpenAI API key."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        logger.error("OPENAI_API_KEY environment variable not found.")
        logger.error("Please Create a .env file with OPENAI_API_KEY='your_key' or set it as an environment variable.")
        sys.exit(1)
    return OpenAI(api_key=api_key)

def download_audio(url: str, output_dir: Path) -> Path:
    """Downloads audio from YouTube using yt-dlp."""
    logger.info(f"Downloading audio from: {url}")
    
    ydl_opts = {
        'format': 'bestaudio/best',
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192',
        }],
        'outtmpl': str(output_dir / '%(title)s.%(ext)s'),
        'quiet': True,
        'no_warnings': True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            filename = ydl.prepare_filename(info)
            # Post-processing changes extension to mp3
            final_path = Path(filename).with_suffix('.mp3')
            logger.info(f"Audio downloaded: {final_path.name}")
            return final_path, info.get('title', 'Untitled')
    except Exception as e:
        logger.error(f"Download failed: {e}")
        sys.exit(1)

def split_audio(audio_path: Path, chunk_size_mb: int = 20) -> list[Path]:
    """Splits audio file into chunks if it exceeds size limit."""
    file_size_mb = audio_path.stat().st_size / (1024 * 1024)
    
    if file_size_mb <= 24:  # Under Whisper API limit
        return [audio_path]
    
    logger.info(f"Audio file is {file_size_mb:.1f}MB, splitting into chunks...")
    
    # Use ffmpeg to split audio
    chunk_duration = int((chunk_size_mb / file_size_mb) * get_audio_duration(audio_path))
    chunks = []
    
    chunk_index = 0
    while True:
        start_time = chunk_index * chunk_duration
        chunk_path = audio_path.parent / f"{audio_path.stem}_chunk{chunk_index}{audio_path.suffix}"
        
        cmd = [
            "ffmpeg", "-i", str(audio_path),
            "-ss", str(start_time),
            "-t", str(chunk_duration),
            "-c", "copy",
            str(chunk_path),
            "-y"
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if not chunk_path.exists() or chunk_path.stat().st_size < 1000:
            break
            
        chunks.append(chunk_path)
        chunk_index += 1
        logger.info(f"Created chunk {chunk_index}: {chunk_path.name}")
    
    return chunks

def get_audio_duration(audio_path: Path) -> int:
    """Gets audio duration in seconds using ffprobe."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(audio_path)
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return int(float(result.stdout.strip()))

def transcribe_audio(client: OpenAI, audio_path: Path) -> str:
    """Transcribes audio using OpenAI API (Whisper), splitting if necessary."""
    logger.info("Starting transcription via OpenAI API...")
    
    # Check if splitting is needed
    chunks = split_audio(audio_path)
    
    if len(chunks) == 1:
        # Single file, transcribe normally
        try:
            with open(audio_path, "rb") as audio_file:
                transcript = client.audio.transcriptions.create(
                    model="whisper-1", 
                    file=audio_file,
                    response_format="text"
                )
            logger.info("Transcription completed.")
            return transcript
        except Exception as e:
            logger.error(f"Transcription failed: {e}")
            sys.exit(1)
    else:
        # Multiple chunks, transcribe and combine
        full_transcript = []
        
        for i, chunk_path in enumerate(chunks, 1):
            logger.info(f"Transcribing chunk {i}/{len(chunks)}...")
            try:
                with open(chunk_path, "rb") as audio_file:
                    transcript = client.audio.transcriptions.create(
                        model="whisper-1",
                        file=audio_file,
                        response_format="text"
                    )
                full_transcript.append(transcript)
                
                # Cleanup chunk
                os.remove(chunk_path)
                
            except Exception as e:
                logger.error(f"Chunk {i} transcription failed: {e}")
                # Cleanup remaining chunks
                for remaining_chunk in chunks[i:]:
                    if remaining_chunk.exists():
                        os.remove(remaining_chunk)
                sys.exit(1)
        
        logger.info("All chunks transcribed successfully.")
        return " ".join(full_transcript)

def generate_quarto_content(client: OpenAI, transcript: str, title: str) -> str:
    """Uses OpenAI to structure the content into a Quarto document."""
    logger.info("Generating Quarto content with OpenAI...")
    
    prompt = f"""
    You are a professional Computer Science technical writer creating comprehensive lecture notes.
    Task: Convert the following YouTube lecture transcript into detailed study material using Quarto (.qmd).

    ### CRITICAL REQUIREMENTS:
    
    **Language**: Output MUST be in **Korean (한국어)**. Keep technical terms in English (e.g., API, Widget, Callback) but explain in Korean.
    
    **Content Philosophy (CRITICAL)**: 
    - **DO NOT SUMMARIZE** - Write everything the instructor says, in order
    - **Follow the video timeline**: Topic 1 → Topic 2 → Topic 3 (exactly as presented)
    - **Include EVERYTHING**: All examples, explanations, side notes, demonstrations
    - **No length limit**: Write as much as needed to cover the entire lecture
    - **Think like a stenographer**: Capture the lecture flow, not reorganize it
    - Students should learn the SAME THINGS in the SAME ORDER as the video
    
    **Structure (Keep it simple)**:
    1. **강의 개요** - Brief intro (1-2 sentences)
    2. **강의 내용** - Main section with subsections for each major topic AS IT APPEARS
       - Use ## for each new topic the instructor introduces
       - Write everything about that topic before moving to the next
       - Preserve the instructor's order and flow
    3. **정리** - Brief summary at the end (optional, only if instructor provides one)
    
    **Formatting Guidelines (CRITICAL - Apply to ENTIRE document)**:
    - **NEVER use numbers in section headers** (e.g., "## 0.1 Title" or "# 1 Title" is WRONG)
    - **CORRECT**: Use descriptive text only (e.g., "## 성능 최적화", "# 실습 예제")
    - **WRONG**: "## 0.1 성능 최적화", "# 1 실습 예제" (Quarto adds numbers automatically)
    - DO NOT manually number sections - Quarto handles ALL numbering
    - Use clear, descriptive headers (# for main, ## for sub, ### for details)
    - **MAINTAIN MARKDOWN FORMATTING THROUGHOUT**: Never switch to plain text mid-document
    - **Bold text**: Use `**text**` for emphasis on key terms and concepts
    - *Italic text*: Use `*text*` for secondary emphasis
    - **Code blocks**: Use 4-space indentation for code (NOT fenced blocks with ```)
      Example:
      
          // This is indented code
          POST /api/endpoint
          {{
            "key": "value"
          }}
      
    - Inline code: Use `backticks` for technical terms, function names, variables
    - Lists: Use `-` for unordered lists, ensure proper spacing
    - Add Mermaid diagrams ONLY when they help visualize complex architecture, flow, or relationships
      (e.g., component interactions, state machines, process flows)
    - **Ensure blank lines between ALL elements** (headers, paragraphs, code blocks, lists)
    - **Every section must use proper markdown headers** (##, ###) - NO plain text section titles
    
    **What to INCLUDE**:
    - All code examples shown in the video
    - Step-by-step procedures
    - Explanations of "why" not just "what"
    - Common mistakes or pitfalls mentioned
    - Best practices discussed
    - Comparisons between different approaches
    
    **What to EXCLUDE**:
    - Speaker introductions ("안녕하세요, 저는...")
    - Filler words and hesitations
    - Off-topic tangents
    
    **YAML Header Template**:
    ---
    title: "{title}"
    format: 
      html:
        toc: true
        toc-depth: 3
        number-sections: true
        theme: cosmo
        code-fold: false
        embed-resources: true
    ---
    
    **Example Mermaid Diagram** (adjust to fit content):
    ```{{mermaid}}
    graph TD;
        A[Component A] -->|interaction| B[Component B];
        B --> C[Result];
    ```
    
    ### Transcript:
    {transcript}
    
    Remember: Create a COMPLETE study resource, not a summary. Students should learn everything from this document.
    """

    try:
        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": "You are a helpful expert technical writer who creates complete, chronological lecture transcriptions."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3,
            max_tokens=16000  # Allow longer output for complete coverage
        )
        content = response.choices[0].message.content
        
        # Cleanup markdown fences if OpenAI adds them
        if content.startswith("```"):
            lines = content.splitlines()
            if lines[0].startswith("```"): lines = lines[1:]
            if lines[-1].startswith("```"): lines = lines[:-1]
            content = "\n".join(lines)
            
        # Post-processing: Ensure Mermaid blocks are Quarto-compatible
        # Replace ```mermaid with ```{mermaid}
        content = content.replace("```mermaid", "```{mermaid}")
            
        return content
    except Exception as e:
        logger.error(f"OpenAI API error: {e}")
        sys.exit(1)

def ensure_tinytex():
    """Checks for TeX engine and installs TinyTeX if missing."""
    if not shutil.which("pdflatex") and not shutil.which("xelatex"):
        logger.info("TeX engine not found. Installing TinyTeX (required for PDF)...")
        try:
            # Requires internet connection
            # Using 'quarto install tinytex'
            cmd = ["quarto", "install", "tinytex", "--update-path", "--no-prompt"]
            subprocess.run(cmd, check=True)
            logger.info("TinyTeX installed successfully. You may need to restart the script/terminal if PATH doesn't update immediately.")
            
            # Update PATH for current session if possible (usually standard locations)
            appdata = os.getenv("APPDATA")
            if appdata:
                tinytex_bin = Path(appdata) / "TinyTeX" / "bin" / "windows"
                if tinytex_bin.exists():
                     os.environ["PATH"] += os.pathsep + str(tinytex_bin)
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to install TinyTeX: {e}")
            logger.warning("PDF generation might fail. You can try installing it manually: 'quarto install tinytex'")

def limit_string_length(s: str, max_chars: int = 2000) -> str:
    """Limits string length for GET requests."""
    return s[:max_chars]

def process_mermaid_visuals(content: str, workspace_dir: Path) -> str:
    """
    Finds ```{mermaid} blocks, renders them via mermaid.ink API, 
    saves as PNG, and replaces block with image link.
    Bypasses Quarto's unstable headless browser logic.
    """
    import base64
    import re
    
    logger.info("Processing diagrams via Mermaid.ink API...")
    
    # Regex to find mermaid blocks: ```{mermaid} ... ```
    # We used {{mermaid}} in the prompt which became {mermaid} in text, 
    # but the previous step replaced ```mermaid with ```{mermaid}.
    # Let's match both ```mermaid and ```{mermaid} to be safe.
    pattern = re.compile(r"```\{?mermaid\}?(.*?)```", re.DOTALL)
    
    def replacer(match):
        code = match.group(1).strip()
        # Basic Mermaid.ink encoding (Base64)
        # Note: For complex unicode/Korean, sometimes pako compression is needed but 
        # simple base64 often works for moderate size.
        code_bytes = code.encode('utf-8')
        base64_code = base64.urlsafe_b64encode(code_bytes).decode('utf-8')
        
        # Mermaid.ink API with quality parameters
        # scale=1.5 for good quality without excessive size
        # Let diagrams render at natural size based on content
        url = f"https://mermaid.ink/img/{base64_code}?bgColor=white&scale=1.5&theme=default"
        
        timestamp = int(time.time() * 1000)
        img_filename = f"diagram_{timestamp}.png"
        img_path = workspace_dir / img_filename
        
        try:
            # Download image
            with urllib.request.urlopen(url) as response:
                if response.status == 200:
                    data = response.read()
                    with open(img_path, "wb") as f:
                        f.write(data)
                    logger.info(f"Generated diagram: {img_filename}")
                    # No width constraint - let diagram scale naturally based on content
                    return f"![Architecture Diagram]({img_filename})"
                else:
                    logger.warning(f"Failed to fetch diagram from API (Status {response.status}). Keeping code block.")
                    return match.group(0) # Keep original
        except Exception as e:
            logger.error(f"Diagram rendering failed: {e}")
            return match.group(0) # Keep original

    new_content = pattern.sub(replacer, content)
    return new_content

def render_html_to_pdf(qmd_path: Path):
    """Renders QMD to HTML first, then converts HTML to PDF using Playwright."""
    logger.info(f"Rendering HTML: {qmd_path}")
    
    # Step 1: Generate HTML with Quarto
    try:
        cmd = ["quarto", "render", str(qmd_path), "--to", "html"]
        subprocess.run(cmd, check=True)
        logger.info("HTML generation successful.")
    except subprocess.CalledProcessError as e:
        logger.error(f"Quarto HTML render failed: {e}")
        sys.exit(1)
    
    # Step 2: Convert HTML to PDF using Playwright
    html_path = qmd_path.with_suffix('.html')
    pdf_path = qmd_path.with_suffix('.pdf')
    
    if not html_path.exists():
        logger.error(f"HTML file not found: {html_path}")
        sys.exit(1)
    
    logger.info(f"Converting HTML to PDF: {html_path} -> {pdf_path}")
    
    try:
        from playwright.sync_api import sync_playwright
        
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page()
            page.goto(f"file:///{html_path.absolute().as_posix()}")
            page.pdf(path=str(pdf_path), format='A4', print_background=True, margin={
                'top': '20mm',
                'right': '20mm',
                'bottom': '20mm',
                'left': '20mm'
            })
            browser.close()
            
        logger.info("PDF Generation successful.")
        
        # Cleanup HTML file
        if html_path.exists():
            os.remove(html_path)
            logger.info("Temporary HTML file removed.")
            
    except ImportError:
        logger.error("Playwright not installed. Installing...")
        subprocess.run([sys.executable, "-m", "pip", "install", "playwright"], check=True)
        subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=True)
        logger.info("Playwright installed. Please run the script again.")
        sys.exit(1)
    except Exception as e:
        logger.error(f"HTML to PDF conversion failed: {e}")
        sys.exit(1)

def main():
    parser = argparse.ArgumentParser(description="YouTube to Technical PDF Converter")
    parser.add_argument("url", help="YouTube Video URL")
    args = parser.parse_args()

    # 1. System Check
    check_system_dependencies()
    client = setup_openai_api()

    # Setup Workspace
    workspace = Path("workspace")
    workspace.mkdir(exist_ok=True)
    
    try:
        # 2. Download
        audio_path, video_title = download_audio(args.url, workspace)
        
        # 3. Transcribe
        transcript = transcribe_audio(client, audio_path)
        
        # Ensure a safe title for filenames
        safe_title = "".join([c for c in video_title if c.isalnum() or c in (' ', '-', '_')]).strip()
        qmd_path = workspace / f"{safe_title}.qmd"

        # 4. Generate Content & Process Visuals
        if not qmd_path.exists():
            logger.info("Generating Quarto content...")
            qmd_content = generate_quarto_content(client, transcript, video_title)
        else:
            logger.info(f"Quarto file '{qmd_path.name}' already exists. Loading content.")
            with open(qmd_path, "r", encoding="utf-8") as f:
                qmd_content = f.read()

        # Process Visuals (Run on both new and existing files to ensure diagrams are pre-rendered)
        # This fixes the issue where retrying a run on an existing file skipped API diagram generation.
        qmd_content = process_mermaid_visuals(qmd_content, workspace)
        
        # Save updated content (with images) back to file before rendering
        with open(qmd_path, "w", encoding="utf-8") as f:
            f.write(qmd_content)
        
        render_html_to_pdf(qmd_path)
        
        # 6. Cleanup (Optional: Keep PDF, remove others)
        # shutil.rmtree(workspace) # Commented out to inspect intermediate files
        if audio_path.exists():
            os.remove(audio_path)
            logger.info("Temporary audio file removed.")
            
        final_pdf = qmd_path.with_suffix('.pdf')
        if final_pdf.exists():
            # Move to current directory
            shutil.move(str(final_pdf), f"{safe_title}.pdf")
            logger.info(f"Final PDF moved to: {os.getcwd()}/{safe_title}.pdf")

    except KeyboardInterrupt:
        logger.info("Process interrupted by user.")
        sys.exit(0)
    except Exception as e:
        logger.exception(f"Unexpected error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
