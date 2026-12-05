# Tango Coach 的容器設定檔（Podman 和 Docker 都能用）
FROM python:3.11-slim

# 讓 print 立刻顯示，並確保中文、日文不會變成亂碼
ENV PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    LANG=C.UTF-8 \
    OLLAMA_HOST=http://host.containers.internal:11434

WORKDIR /app

# 目前只用 Python 內建套件，requirements.txt 是空的；保留這一步，之後加套件不用改這裡
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 再複製程式碼和單字表
COPY src/ src/
COPY data/*.csv data/

# LLM 由主機上的 Ollama 執行，容器透過 host.containers.internal 連過去，不需要 API 金鑰
CMD ["python", "-m", "src.main"]