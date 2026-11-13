FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends stockfish && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir chess numpy scipy scikit-learn pandas
ENV PATH=/usr/games:$PATH
WORKDIR /w
