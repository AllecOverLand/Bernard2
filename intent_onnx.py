"""
intent_onnx.py

ONNX-based intent classifier for Bernard. Uses a compact transformer (e.g. MiniLM, DistilBERT) exported to ONNX for fast, local intent classification.
"""
import onnxruntime as ort
from transformers import AutoTokenizer
import numpy as np
import os
import json

# Path to ONNX model and intent mapping
MODEL_PATH = os.path.join(os.path.dirname(__file__), 'models', 'intent_classifier_v2.onnx')
INTENT_MAP_PATH = os.path.join(os.path.dirname(__file__), 'models', 'intent_map_v2.json')
TOKENIZER_NAME = "distilbert-base-uncased"  # matches the ONNX model

class ONNXIntentClassifier:
    def __init__(self, model_path=MODEL_PATH, tokenizer_name=TOKENIZER_NAME):
        self.tokenizer = AutoTokenizer.from_pretrained(tokenizer_name)
        self.session = ort.InferenceSession(model_path, providers=["CPUExecutionProvider"])
        self.label_map = self._load_label_map()

    def _load_label_map(self):
        # Load the intent mapping from the JSON file
        try:
            if os.path.exists(INTENT_MAP_PATH):
                with open(INTENT_MAP_PATH, 'r') as f:
                    intent_map = json.load(f)
                    return {int(k): v for k, v in intent_map.get('id_to_intent', {}).items()}
            else:
                print(f"Intent map file not found at {INTENT_MAP_PATH}, using default mapping")
                # Fallback to default mapping if file not found
                return {
                    0: "command",
                    1: "question", 
                    2: "internet", 
                    3: "task",
                    4: "news",
                    5: "recall",
                    6: "digest",
                    7: "dictate",
                    8: "save",
                    9: "chat",
                    10: "code",
                    11: "look",
                    12: "switch_to_keyboard",
                    13: "switch_to_microphone"
                }
        except Exception as e:
            print(f"Error loading intent map: {e}")
            # Fallback to default mapping if file cannot be loaded
            return {
                0: "command",
                1: "question", 
                2: "internet", 
                3: "task",
                4: "news",
                5: "recall",
                6: "digest",
                7: "dictate",
                8: "save",
                9: "chat",
                10: "code",
                11: "switch_to_keyboard",
                12: "switch_to_microphone"
            }

    def classify(self, text):
        inputs = self.tokenizer(text, return_tensors="np", padding="max_length", truncation=True, max_length=64)
        
        # Convert input tensors from int32 to int64 as required by ONNX model
        ort_inputs = {}
        for k, v in inputs.items():
            if v.dtype == np.int32:
                ort_inputs[k] = v.astype(np.int64)
            else:
                ort_inputs[k] = v
                
        logits = self.session.run(None, ort_inputs)[0]
        probs = self._softmax(logits[0])
        pred_idx = int(np.argmax(probs))
        confidence = float(probs[pred_idx])
        intent = self.label_map.get(pred_idx, "unknown")
        return {"intent": intent, "score": confidence}

    def _softmax(self, x):
        e_x = np.exp(x - np.max(x))
        return e_x / e_x.sum(axis=-1, keepdims=True)

# Example usage:
# classifier = ONNXIntentClassifier()
# result = classifier.classify("What's the weather like today?")
# print(result)  # {"intent": "question", "score": 0.95}
