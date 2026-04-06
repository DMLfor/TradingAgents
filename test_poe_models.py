import os
import requests

api_key = "sk-poe-EqPAvDohzxmG-w_QTMyU6Y4RKaM5yXrFzpbRlt0N_tI"
url = "https://api.poe.com/v1/chat/completions"

headers = {
    "Authorization": f"Bearer {api_key}",
    "Content-Type": "application/json"
}

models_to_test = ["GPT-5.4-PRO", "GPT-5.4", "GPT-5.4-Pro", "GPT-4.5-Pro"]

for model in models_to_test:
    data = {
        "model": model,
        "messages": [{"role": "user", "content": "Hello"}]
    }
    response = requests.post(url, headers=headers, json=data)
    print(f"Model: {model} -> Status: {response.status_code}")
    if response.status_code != 200:
        print(f"Error: {response.text}")
