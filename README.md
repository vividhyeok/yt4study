# YT4Study - YouTube Technical Lecture to PDF Converter

YouTube 기술 강의 영상을 자동으로 전문적인 PDF 학습 자료로 변환하는 도구입니다.

## 주요 기능

- 🎥 YouTube 영상 자동 다운로드 및 음성 추출
- 🎤 OpenAI Whisper API를 통한 고품질 음성-텍스트 변환
- 🤖 GPT-4o를 활용한 전문적인 기술 문서 구조화
- 📊 Mermaid 다이어그램 자동 생성 및 렌더링
- 📄 Quarto를 통한 고품질 PDF 출력
- 🌐 한글 완벽 지원

## 설치 방법

### 1. 저장소 클론
```bash
git clone https://github.com/vividhyeok/yt4study.git
cd yt4study
```

### 2. 환경 설정
```bash
# Windows
setting.bat

# 또는 수동 설정
pip install -r requirements.txt
python setup_tools.py
```

### 3. API 키 설정
`.env` 파일을 열고 OpenAI API 키를 입력하세요:
```
OPENAI_API_KEY=sk-your-api-key-here
```

## 사용 방법

```bash
python youtube_to_pdf.py "YouTube_URL"
```

**예시:**
```bash
python youtube_to_pdf.py "https://youtu.be/ftXHjWZsV9Q"
```

생성된 PDF는 `workspace/` 디렉토리에 저장됩니다.

## 출력 형식

생성되는 PDF는 다음과 같은 구조로 정리됩니다:

1. **핵심 개념** - 주제의 정의와 목표
2. **문제 및 해결책** - 다루는 이슈와 접근 방법
3. **핵심 원칙** - 주요 설계 원칙 및 패턴
4. **심화 내용** - 기술적 세부사항 및 트레이드오프
5. **요약** - 핵심 내용 정리

모든 내용은 학술적이고 간결한 톤으로 작성되며, 불필요한 대화체는 제거됩니다.

## 시스템 요구사항

- Python 3.8 이상
- Windows 10/11 (현재 Windows 전용)
- 인터넷 연결 (API 호출 및 도구 다운로드)
- OpenAI API 키 (유료)

## 자동 설치 도구

스크립트는 다음 도구들을 자동으로 설치합니다:
- **FFmpeg** - 오디오 처리
- **Quarto** - PDF 렌더링
- **TinyTeX** - LaTeX 엔진

## 문제 해결

### "API key not found" 오류
`.env` 파일이 올바르게 설정되었는지 확인하세요.

### PDF 생성 실패
첫 실행 시 TinyTeX 설치로 인해 시간이 걸릴 수 있습니다. 재시도하세요.

### 한글 깨짐
스크립트가 자동으로 `Malgun Gothic` 폰트를 설정합니다. 시스템에 해당 폰트가 없으면 설치하세요.

## 라이선스

MIT License

## 기여

이슈 및 풀 리퀘스트를 환영합니다!

## 개발자

Created by vividhyeok
