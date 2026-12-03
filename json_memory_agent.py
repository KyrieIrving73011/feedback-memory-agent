import json
import os
import uuid
from pathlib import Path

import numpy as np
from dotenv import load_dotenv
from openai import OpenAI
from sentence_transformers import SentenceTransformer

load_dotenv(Path(__file__).with_name(".env"))


def create_deepseek_client():
    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise ValueError("请在项目根目录的 .env 或环境变量中配置 DEEPSEEK_API_KEY。")
    return OpenAI(api_key=api_key, base_url="https://api.deepseek.com")


class SmartMemoryAgent:
    def __init__(self, path="memory.json"):
        self.path = path
        self.encoder = SentenceTransformer('all-MiniLM-L6-v2', local_files_only=False)
        self.memories = self._load()
        self.threshold = 0.85
        self.sim_threshold = 0.4
        self._ensure_knowledge_embeddings()
        
    def _load(self):
        try:
            with open(self.path) as f:
                data = json.load(f)
                self.memories = data.get("memories", [])
                self.knowledge = data.get("knowledge", [])
                return self.memories
        except:
            self.memories = []
            self.knowledge = []
            return []

    def _save(self):
        with open(self.path, "w") as f:
            json.dump({"memories": self.memories, "knowledge": self.knowledge}, f, indent=2)

    def _cos_sim(self, a, b):
        return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))
    
    def _ensure_knowledge_embeddings(self):
        updated = False
        for item in self.knowledge:
            if "embedding" not in item or not item["embedding"]:
                # 计算 embedding
                item["embedding"] = self.encoder.encode(item["text"]).tolist()
                updated = True
        if updated:
            self._save()

    def retrieve_context(self, query, top_k=3):
        # 全量加载全局
        global_texts = [m["text"] for m in self.memories if m["type"] == "global"]
        candidates = []
        query_vec = self.encoder.encode(query)
        for m in self.memories:
            if m["type"] == "conditional":
                sim = self._cos_sim(query_vec, m["embedding"])
                candidates.append((sim, m["text"]))
        for k in self.knowledge:
            sim = self._cos_sim(query_vec, k["embedding"])
            candidates.append((sim, k["text"]))
        filtered = [(sim, text) for sim, text in candidates if sim >= self.sim_threshold]
        filtered.sort(key=lambda x: x[0], reverse=True)
        scene_texts = [text for _, text in filtered[:top_k]]
        return "\n".join(global_texts + scene_texts)

    def update_memory(self, user_input):
        # 调用LLM裁判（需替换为真实调用）
        judge_results = self._call_llm_judge(user_input)
        if not judge_results:
            return "无新记忆"
        
        updated_count = 0
        for item in judge_results:
            new_text = item["content"]
            new_type = item["type"]
            new_vec = self.encoder.encode(new_text).tolist()

            # 去重与覆盖
            replaced = False
            for i, m in enumerate(self.memories):
                if m["type"] == new_type and self._cos_sim(new_vec, m["embedding"]) > self.threshold:
                    self.memories[i]["text"] = new_text
                    self.memories[i]["embedding"] = new_vec
                    if new_type == "conditional" and "trigger" in item:
                        self.memories[i]["trigger_keywords"] = item["trigger"].split(",")
                    replaced = True
                    updated_count += 1
                    break
            if not replaced:
                # 新增
                entry = {"id": str(uuid.uuid4()), "type": new_type, "text": new_text, "embedding": new_vec}
                if new_type == "conditional" and "trigger" in item:
                    entry["trigger_keywords"] = item["trigger"].split(",")
                self.memories.append(entry)
                updated_count += 1
                
        self._save()
        return f"已更新 {updated_count} 条记忆"

    def _call_llm_judge(self, text):
        """
        调用 DeepSeek API 判断用户输入是否需要记忆。
        返回: dict 或 None
        """
        # 2. 设计“裁判”提示词
        system_prompt = """
        你是一个记忆管理助手。你的任务是根据用户的输入，提取所有需要长期记住的信息。

        判断规则：
        1. 如果输入包含需要长期记住的称呼、身份、偏好、规则、风格等通用信息，提取为 "global" 类型。
        2. 如果输入包含特定场景下的规则或偏好（例如指明做某件特定事情时，或根据上下文推断用户意指做当前这件事情时），提取为 "conditional" 类型。
        3. 如果没有任何需要记忆的信息，返回空数组 []。

        返回格式：一个 JSON 数组，每个元素是：
        - 通用信息：{"type": "global", "content": "提取出的内容"}
        - 场景信息：{"type": "conditional", "content": "提取出的内容", "trigger": "触发场景关键词，用逗号分隔"}

        请只返回 JSON 数组，不要有其他解释。

        """

        # 3. 调用 API[reference:9]
        try:
            client = create_deepseek_client()
            response = client.chat.completions.create(
                model="deepseek-v4-pro",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": text}
                ],
                temperature=0.1,
                response_format={"type": "json_object"}
            )
            result_str = response.choices[0].message.content
            result = json.loads(result_str)
            # 如果返回的是数组，直接返回；如果是空数组，返回 None
            if isinstance(result, list):
                if len(result) > 0:
                    return result
                else:
                    return None
            elif isinstance(result, dict):
                # 单个记忆，包装成列表返回
                return [result]
            else:
                return None
            
        except Exception:
            print("调用 DeepSeek 判断记忆失败，请检查配置或网络。")
            return None

    def chat(self, user_input, history=None):
        """
        生成回复，自动注入记忆上下文。
        history: 可选，多轮对话的历史消息列表（OpenAI 格式）
        """
        try:
            client = create_deepseek_client()
        except ValueError as exc:
            return str(exc)

        # 1. 先更新记忆（基于当前输入）
        update_msg = self.update_memory(user_input)
        print(f"[记忆更新] {update_msg}")  # [新增] 打印更新日志

        # 2. 检索相关上下文
        context = self.retrieve_context(user_input)
        print(f"[检索到的记忆]\n{context}")  # [新增] 打印检索日志

        # 3. 构建系统提示
        system_prompt = f"""
        你是一个智能助手，具有长期记忆能力。以下是你已知的关于用户或场景的信息（来自记忆库），请在回答时优先参考这些信息：

        {context}

        注意：
        - 如果记忆中有用户身份或偏好，请尊重这些偏好。
        - 如果记忆中有特定场景的规则（例如编程库的使用规范），在回答相关问题时务必遵守。
        - 如果当前问题与记忆无关，正常回答即可。
"""
        # 4. 构建消息列表
        messages = [{"role": "system", "content": system_prompt}]
        if history:
            messages.extend(history)
        messages.append({"role": "user", "content": user_input})

        # 5. 调用主模型
        try:
            response = client.chat.completions.create(
                model="deepseek-chat",
                messages=messages,
                temperature=0.7,
                max_tokens=2048
            )
            reply = response.choices[0].message.content
            return reply
        except Exception:
            return "[对话出错] 请检查 DeepSeek API 密钥和网络连接。"

if __name__ == "__main__":
    agent = SmartMemoryAgent()
    print("🧠 智能记忆 Agent 已启动，输入 'exit' 退出。")
    history = []  # 用于多轮对话上下文

    while True:
        user_input = input("\n👤 你: ")
        if user_input.lower() in ["exit", "quit"]:
            print("👋 再见！")
            break

        reply = agent.chat(user_input, history)
        print(f"🤖 Agent: {reply}")

        # 将本轮对话加入历史（保持 OpenAI 格式）
        history.append({"role": "user", "content": user_input})
        history.append({"role": "assistant", "content": reply})
        # 为避免上下文过长，保留最近10轮（20条消息）
        if len(history) > 100:
            history = history[-100:]
        
