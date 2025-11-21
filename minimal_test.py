# minimal_test.py
from flask import Flask, request, jsonify

app = Flask(__name__)

@app.route("/", methods=["GET"])
def home():
    return "✅ Minimal Webhook Running", 200

@app.route("/webhook", methods=["POST"])
def webhook():
    req = request.get_json(force=True, silent=True)
    print("DEBUG: incoming request:", req)
    
    # Get intent name from Dialogflow
    intent = req.get("queryResult", {}).get("intent", {}).get("displayName", "Unknown Intent")
    
    # Example simple responses for testing
    responses = {
        "Check_Weather": "Weather info placeholder.",
        "Book_Flight": "Flight info placeholder.",
        "Book_Hotel": "Hotel info placeholder.",
        "Smart_Packaging": "Smart travel package placeholder.",
        "AR_Preview": "AR preview placeholder.",
        "Trip_Guidance": "Trip guidance placeholder."
    }
    
    reply = responses.get(intent, f"Received intent: {intent}")
    
    return jsonify({"fulfillmentText": reply})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
