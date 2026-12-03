from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List
import uuid

from json_memory_agent import SmartMemoryAgent, create_deepseek_client

# 全局 agent 实例
agent: SmartMemoryAgent = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    global agent
    agent = SmartMemoryAgent()
    print("SmartMemoryAgent 初始化完成")
    yield

app = FastAPI(title="Smart Memory Agent API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============ 数据模型 ============

class ChatRequest(BaseModel):
    message: str
    history: Optional[List[dict]] = None

class ChatResponse(BaseModel):
    reply: str
    memory_update: str

class MemoryUpdate(BaseModel):
    text: str
    trigger_keywords: Optional[List[str]] = None

class KnowledgeCreate(BaseModel):
    text: str

# ============ 对话接口 ============

@app.post("/api/chat", response_model=ChatResponse)
async def chat_endpoint(req: ChatRequest):
    try:
        client = create_deepseek_client()
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    # 先更新记忆
    update_msg = agent.update_memory(req.message)
    # 检索上下文并生成回复（不再调用 agent.chat 避免双重 update_memory）
    context = agent.retrieve_context(req.message)
    system_prompt = f"""你是一个智能助手，具有长期记忆能力。以下是你已知的关于用户或场景的信息（来自记忆库），请在回答时优先参考这些信息：

{context}

注意：
- 如果记忆中有用户身份或偏好，请尊重这些偏好。
- 如果记忆中有特定场景的规则，在回答相关问题时务必遵守。
- 如果当前问题与记忆无关，正常回答即可。
"""
    messages = [{"role": "system", "content": system_prompt}]
    if req.history:
        messages.extend(req.history)
    messages.append({"role": "user", "content": req.message})
    try:
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=messages,
            temperature=0.7,
            max_tokens=2048
        )
        reply = response.choices[0].message.content
    except Exception:
        reply = "[对话出错] 请检查 DeepSeek API 密钥和网络连接。"
    return ChatResponse(reply=reply, memory_update=update_msg)

# ============ 记忆管理接口 ============

@app.get("/api/memories")
async def get_memories():
    return [
        {
            "id": m.get("id", str(uuid.uuid4())),
            "type": m["type"],
            "text": m["text"],
            "trigger_keywords": m.get("trigger_keywords", []),
        }
        for m in agent.memories
    ]

@app.put("/api/memories/{memory_id}")
async def update_memory(memory_id: str, req: MemoryUpdate):
    for m in agent.memories:
        if m.get("id") == memory_id:
            m["text"] = req.text
            m["embedding"] = agent.encoder.encode(req.text).tolist()
            if req.trigger_keywords is not None and m["type"] == "conditional":
                m["trigger_keywords"] = req.trigger_keywords
            agent._save()
            return {"status": "ok", "id": memory_id}
    raise HTTPException(status_code=404, detail="记忆不存在")

@app.delete("/api/memories/{memory_id}")
async def delete_memory(memory_id: str):
    for i, m in enumerate(agent.memories):
        if m.get("id") == memory_id:
            agent.memories.pop(i)
            agent._save()
            return {"status": "ok"}
    raise HTTPException(status_code=404, detail="记忆不存在")

# ============ 知识库接口 ============

@app.get("/api/knowledge")
async def get_knowledge():
    return [
        {
            "id": k.get("id", str(uuid.uuid4())),
            "text": k["text"],
        }
        for k in agent.knowledge
    ]

@app.post("/api/knowledge")
async def add_knowledge(req: KnowledgeCreate):
    new_id = str(uuid.uuid4())
    entry = {
        "id": new_id,
        "text": req.text,
        "embedding": agent.encoder.encode(req.text).tolist(),
    }
    agent.knowledge.append(entry)
    agent._save()
    return {"status": "ok", "id": new_id}

@app.delete("/api/knowledge/{knowledge_id}")
async def delete_knowledge(knowledge_id: str):
    for i, k in enumerate(agent.knowledge):
        if k.get("id") == knowledge_id:
            agent.knowledge.pop(i)
            agent._save()
            return {"status": "ok"}
    raise HTTPException(status_code=404, detail="知识条目不存在")

# ============ 启动 ============

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
