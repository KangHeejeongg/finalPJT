from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

"""Fast API 앱의 시작점"""
from app.routers import ws


"""서버 앱 만들기"""
app = FastAPI(
    title="Jetson WebSocket Backend",
    description="1:1 hearing/signer WebSocket skeleton with mock translation handlers.",
    version="0.1.0",
)

"""CORS 설정"""
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

"""
- /ws router 등록
- ws.py 에 있는 websocket 주소들을 /ws 아래에 붙인다
"""
app.include_router(ws.router, prefix="/ws", tags=["WebSocket"])


"""/health api 제공"""
@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
