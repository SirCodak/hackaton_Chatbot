import requests
import json

from app.core.config import settings

_token = None


def _bearer(r):
    """Pide el token (client credentials) la primera vez y lo agrega a cada request."""
    global _token
    if _token is None:
        resp = requests.post("http://localhost:8000/api/v1/auth/token", data={
            "grant_type": "client_credentials",
            "client_id": settings.AUTH_CLIENT_ID,
            "client_secret": settings.AUTH_CLIENT_SECRET,
        })
        resp.raise_for_status()
        _token = resp.json()["access_token"]
    r.headers["Authorization"] = f"Bearer {_token}"
    return r


api = requests.Session()
api.auth = _bearer


def test_health():
    print("Testing health endpoint...")
    response = api.get("http://localhost:8000/api/v1/health")
    print(f"Status: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}\n")


def test_create_thread():
    print("Testing thread creation...")
    response = api.post(
        "http://localhost:8000/api/v1/threads/create",
        json={"thread_name": "test-session"}
    )
    print(f"Status: {response.status_code}")
    data = response.json()
    print(f"Response: {json.dumps(data, indent=2)}\n")
    return data["thread_id"]


def test_list_threads():
    print("Testing thread listing...")
    response = api.get("http://localhost:8000/api/v1/threads/list")
    print(f"Status: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}\n")


def test_send_message(thread_id: str):
    print("Testing message endpoint (complete response)...")
    response = api.post(
        "http://localhost:8000/api/v1/chat/message",
        json={
            "message": "Hola, ¿cómo estás?",
            "thread_id": thread_id
        }
    )
    print(f"Status: {response.status_code}")
    data = response.json()
    print(f"Response: {json.dumps(data, indent=2)}\n")


def test_stream_message(thread_id: str):
    print("Testing stream endpoint (SSE)...")
    print("Pregunta: '¿Cuáles son las principales alertas del sistema?'")
    print("-" * 50)
    
    response = api.post(
        "http://localhost:8000/api/v1/chat/stream",
        json={
            "message": "¿Cuáles son las principales alertas del sistema?",
            "thread_id": thread_id
        },
        stream=True
    )
    
    token_count = 0
    for line in response.iter_lines():
        if line:
            line_str = line.decode('utf-8')
            if line_str.startswith('data: '):
                try:
                    data = json.loads(line_str[6:])
                    
                    if data["type"] == "start":
                        print(f"\n🚀 [Streaming iniciado - Thread: {data['thread_id'][:8]}...]\n")
                        print("Respuesta: ", end="", flush=True)
                        
                    elif data["type"] == "token":
                        print(data["content"], end="", flush=True)
                        token_count += 1
                        
                    elif data["type"] == "end":
                        print(f"\n\n✅ [Stream finalizado - {token_count} tokens recibidos - Thread: {data['thread_id'][:8]}...]")
                        
                    elif data["type"] == "error":
                        print(f"\n❌ [Error: {data['error']}]")
                        
                except json.JSONDecodeError:
                    pass
    
    print("-" * 50)
    print()


def test_ticketera(user_id: str = "qa-ticketera@infostore.com"):
    """Demo ticketera: responde por stream y NO comparte thread con /chat para el mismo user_id.
    Uso: python -c "import test_client; test_client.test_ticketera()"  (consume 1 interacción de cuota)"""
    base = "http://localhost:8000/api/v1"
    assert api.get(f"{base}/ticketera/health").status_code == 200
    r = api.post(f"{base}/ticketera/chat/stream", json={"message": "¿Cuántos tickets hay?", "user_id": user_id}, stream=True)
    chunks = [json.loads(l[6:]) for l in r.iter_lines(decode_unicode=True) if l and l.startswith("data: ")]
    assert chunks[-1]["type"] == "end", chunks[-1]
    print("Respuesta:", "".join(c.get("content") or "" for c in chunks))
    chat_tid = api.get(f"{base}/chat/history", params={"user_id": user_id}).json()["thread_id"]
    tick = api.get(f"{base}/ticketera/chat/history", params={"user_id": user_id}).json()
    assert tick["thread_id"] != chat_tid, "ticketera y chat comparten thread"
    assert tick["messages"], "historial de ticketera vacío"
    print(f"OK ticketera: thread {tick['thread_id'][:8]} != chat {chat_tid[:8]}, {len(tick['messages'])} mensajes")


def main():
    print("=" * 60)
    print("SQL Chatbot API - Test Client")
    print("=" * 60)
    print()
    
    try:
        test_health()
        
        thread_id = test_create_thread()
        
        test_list_threads()
        
        test_send_message(thread_id)
        
        test_stream_message(thread_id)
        
        print("=" * 60)
        print("All tests completed successfully!")
        print("=" * 60)
        
    except requests.exceptions.ConnectionError:
        print("❌ Error: Could not connect to the API server.")
        print("Make sure the server is running: python main.py")
    except Exception as e:
        print(f"❌ Error: {e}")


if __name__ == "__main__":
    main()
