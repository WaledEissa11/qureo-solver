import os
import requests
from dotenv import load_dotenv

load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")

if not api_key or "ضع_المفتاح" in api_key or "مفتاحك" in api_key:
    print("ERROR: يرجى وضع مفتاح Gemini الحقيقي في ملف .env أولاً!")
    exit(1)

def test_connection():
    print("Connecting to Gemini API directly...")
    
    # استخدام الموديل الأحدث 3.5-flash
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash:generateContent?key={api_key}"
    
    headers = {'Content-Type': 'application/json'}
    data = {
        "contents": [{
            "parts": [{"text": "اكتب كلمة واحدة فقط: نجاح"}]
        }]
    }
    
    try:
        response = requests.post(url, headers=headers, json=data, timeout=15)
        response.raise_for_status()
        
        result = response.json()
        text = result['candidates'][0]['content']['parts'][0]['text']
        
        print("\n--- GEMINI RESPONSE ---")
        print(text.strip())
        print("-----------------------")
        print("\n=== GEMINI CONNECTION SUCCESSFUL ===")
    except Exception as e:
        print("\n=== GEMINI CONNECTION FAILED ===")
        print(f"Error details: {e}")
        if 'response' in locals() and response.status_code != 200:
            print(f"Server response: {response.text}")

if __name__ == "__main__":
    test_connection()
