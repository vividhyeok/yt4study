@echo off
echo Setting up YouTube to PDF Converter Environment...

if not exist .env (
    echo [INFO] Creating .env file from template...
    copy .env.example .env
    echo [WARNING] Please open .env and add your OpenAI API Key!
) else (
    echo [INFO] .env file already exists.
)

echo.
echo [INFO] Checking/Installing dependencies...
python setup_tools.py

echo.
echo [SUCCESS] Environment setup complete!
echo You can now run the tool using:
echo python youtube_to_pdf.py "YOUR_YOUTUBE_URL"
echo.
pause
