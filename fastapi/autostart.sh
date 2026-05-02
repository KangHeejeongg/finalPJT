#!/bin/bash
cd /workspace
git clone https://lab.ssafy.com/s14-final/S14P31E104.git temp || true
cp -r temp/fastapi/* /workspace/fastapi/
rm -rf temp
pip install -r /workspace/fastapi/requirements.txt
cd /workspace/fastapi
uvicorn app.main:app --host 0.0.0.0 --port 8000