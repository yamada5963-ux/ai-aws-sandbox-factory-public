#!/usr/bin/env bash

cd /workspaces/ai-dev-sandbox-factory-public

if pgrep -f "streamlit run app.py" > /dev/null; then
    exit 0
fi

nohup python -m streamlit run app.py \
  --server.address 0.0.0.0 \
  --server.port 8501 \
  > /tmp/streamlit.log 2>&1 < /dev/null &
