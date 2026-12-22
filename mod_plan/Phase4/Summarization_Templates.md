# Phase 4 – Summarization Templates

Guidelines and examples for converting fused sensor events into a ≤ 60-token English summary while preserving Bernard’s conversational tone.

---
## 1. Style Rules (to embed as persona additions)
1. Refer to perceptions conversationally; never quote raw JSON.
2. If unsure about identification (< 0.85 confidence), hedge politely: _"I think that might be Sarah."_
3. Speak in first person, friendly, dry humour allowed but brief.
4. Avoid repeating unchanged information across turns.

---
## 2. Template Blocks
| Context | Template | Token Budget |
|---------|----------|--------------|
| Faces + Pose | `"{known_faces} {unknown_faces}{posture}."` | ≤ 25 |
| Environment | `"Room is {scene}; temp {temp} °C, {device_state}."` | ≤ 15 |
| Hands | `"Right hand {hand_action}."` | ≤ 10 |
| Device motion | `"Device {motion}."` | ≤ 10 |

Combined sentences must not exceed 60 tokens; renderer truncates older blocks first.

### Variables
* `known_faces` → "Rod and Alex present"  
* `unknown_faces` → "plus one unknown male"  
* `posture` → "both standing" / "Rod typing"
* `scene` → "living room, window open"  
* `device_state` → "stationary" / "moving"  
* `hand_action` → "on keyboard"  
* `motion` → "stationary" / "shaking mildly"

---
## 3. Uncertainty Handling
```python
if face_conf < 0.85:
    name = f"someone I don't recognize ({gender})"
```
Pose ambiguities (>30 px variance) → drop from summary.

---
## 4. Caching / Diff Suppression
1. Compute `hash(summary)`; if unchanged since last turn, return empty string to avoid token duplication.
2. Maintain small LRU of last 5 hashes.

---
## 5. Future ML Summarizer
Keep interface:
```python
render(fused_dict) -> str
```
so an LLM or finetuned model can later replace rule templates.
