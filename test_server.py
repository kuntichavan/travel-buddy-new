# test_server.py
from flask import Flask, request, jsonify

app = Flask(__name__)

@app.route("/", methods=["GET"])
def home():
    return "✅ Test Server Running", 200

@app.route("/webhook", methods=["POST"])
def webhook():
    # Get the JSON request from Dialogflow
    req = request.get_json(force=True, silent=True)
    print("DEBUG: incoming request:", req)

    # Extract intent name
    intent = req.get("queryResult", {}).get("intent", {}).get("displayName", "Unknown Intent")
    
    # Simple test responses
    test_responses = {
        "Check_Weather": "This is a test: Weather info placeholder.",
        "Book_Flight": "This is a test: Flight info placeholder.",
        "Book_Hotel": "This is a test: Hotel info placeholder.",
        "Smart_Packaging": "This is a test: Smart travel package placeholder.",
        "AR_Preview": "This is a test: AR preview placeholder.",
        "Trip_Guidance": "This is a test: Trip guidance placeholder."
    }
    
    # Default response if intent not in the test list
    reply = test_responses.get(intent, f"Received intent: {intent}")
    
    # Return response to Dialogflow
    return jsonify({"fulfillmentText": reply})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
