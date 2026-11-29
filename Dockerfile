FROM python:3.11-slim

RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user PATH=/home/user/.local/bin:$PATH PYTHONUNBUFFERED=1 \
    EMBED_CACHE=/home/user/app/models INDEX_DIR=/home/user/app/index EMBED_THREADS=1
WORKDIR /home/user/app

COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# Small embedding model (~70 MB), downloaded once at build time
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5', cache_dir='/home/user/app/models')"

COPY --chown=user app.py blog_index.py monitor.py build_index.py widget.js ./

# Read and index every blog post now, so each start-up loads it in seconds.
# Change INDEX_VERSION (or use "Clear build cache & deploy" on Render) to force a fresh build.
ARG OWN_SITE=vikashkumarroy.com
ARG BLOG_SKIP_LABELS=
ARG INDEX_VERSION=1
RUN OWN_SITE="$OWN_SITE" BLOG_SKIP_LABELS="$BLOG_SKIP_LABELS" python build_index.py

# Render provides $PORT (default 10000); other hosts can set it too
EXPOSE 10000
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-10000} --proxy-headers --forwarded-allow-ips '*'"]
