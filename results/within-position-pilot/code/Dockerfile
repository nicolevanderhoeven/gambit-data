# Stockfish 15.1 (the Debian 12 build used by the OG difficulty pass, the Kaggle replication and the Lichess baseline)
FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends stockfish && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir chess==1.11.2
ENV PATH=/usr/games:$PATH SF=/usr/games/stockfish
WORKDIR /w
