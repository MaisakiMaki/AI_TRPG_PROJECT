# scenario_maker.py
from google.genai import types
from config import client, MODEL_NAME
import json
import re
import time

def generate_scenario(theme):
    MAX_RETRIES = 3
    print(f"🔄 シナリオ厳格生成スタート... テーマ: {theme}")
    
    # ★Schema定義は削除して、プロンプトで指示するスタイルに戻す
    system_prompt = f"""
    あなたはテキストアドベンチャーゲームのデータ構築エンジンです。
    以下の仕様に基づき、有効なJSONデータを生成してください。

    【テーマ】: {theme}

    【絶対ルール】
    1. locationsは4つ以上作成すること。IDは loc_1, loc_2... の連番。
    2. アイテムは必ずlocationsのitemsに配置すること。
    3. イベント(interactions)で消費したアイテムを再利用する場合は、updatesに "get_item": "アイテム名" を含めること。
    4. ストーリー上、loc_1からスタートして最後の部屋まで到達可能にすること。
    5. キー名は正確に守ること: "trigger_item", "target_location_id", "updates" など。

    【出力JSON形式】
    {{
      "title": "タイトル",
      "intro": "導入",
      "locations": [
        {{ "id": "loc_1", "name": "...", "description": "...", "items": ["item1"], "can_move_to": ["loc_2"] }}
      ],
      "interactions": [
        {{
          "trigger_item": "item1",
          "target_location_id": "loc_1",
          "result_type": "unlock",
          "message": "...",
          "updates": {{
            "update_flags": {{ "flag_name": true }},
            "get_item": "item1",
            "new_location_id": "loc_2"
          }}
        }}
      ]
    }}
    """

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            print(f"   (試行 {attempt}/{MAX_RETRIES} 回目) AIにリクエスト中...")
            
            response = client.models.generate_content(
                model=MODEL_NAME,
                contents="JSONデータのみを出力してください。",
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    response_mime_type="application/json", # ★ここ！JSON出力モードは維持
                    temperature=0.4
                )
            )
            
            text_data = response.text
            # 万が一のMarkdown除去
            if "```json" in text_data:
                text_data = re.sub(r"```json\n|```", "", text_data)
            
            data = json.loads(text_data)

            # リストで返ってきた場合の保険
            if isinstance(data, list):
                if len(data) > 0 and isinstance(data[0], dict):
                    data = data[0]
                else:
                    raise ValueError("不正なリスト形式です")
            
            # --- 自動補正プロセス (ここは超優秀なのでそのまま残す) ---
            data = _ensure_story_spine(data)
            data = _repair_map_links(data)
            data = _repair_missing_items(data)
            _validate_logic(data)
                
            print("✅ シナリオ生成成功！")
            return data

        except Exception as e:
            print(f"⚠️ 試行 {attempt} 失敗: {e}")
            if attempt < MAX_RETRIES:
                time.sleep(2)
            else:
                print("❌ 全リトライ失敗。")

    # 緊急バックアップ
    return {
        "title": "緊急バックアップ",
        "intro": "生成失敗。訓練モード。",
        "locations": [{"id": "loc_1", "name": "訓練室", "description": "白い部屋。", "items": ["スイッチ"], "can_move_to": []}],
        "interactions": [{"trigger_item": "スイッチ", "target_location_id": "loc_1", "message": "クリア！", "updates": {"event_result": "clear"}}]
    }

# --- 以下、補正関数（変更なし） ---
def _ensure_story_spine(data):
    print("🦴 ストーリーの背骨(Spine)を接続中...")
    locations = data.get("locations", [])
    def get_loc_num(loc):
        try: return int(loc["id"].split("_")[1])
        except: return 999 
    sorted_locs = sorted(locations, key=get_loc_num)
    for i in range(len(sorted_locs) - 1):
        current_loc = sorted_locs[i]
        next_loc = sorted_locs[i+1]
        current_moves = current_loc.get("can_move_to", [])
        if next_loc["id"] not in current_moves:
            current_moves.append(next_loc["id"])
            current_loc["can_move_to"] = current_moves
    return data

def _repair_map_links(data):
    print("🔧 マップ結合の修復中...")
    locations = data.get("locations", [])
    loc_map = {loc["id"]: loc for loc in locations}
    for loc in locations:
        current_id = loc["id"]
        moves = loc.get("can_move_to", [])
        for target_id in moves:
            if target_id in loc_map:
                target_loc = loc_map[target_id]
                target_moves = target_loc.get("can_move_to", [])
                if current_id not in target_moves:
                    target_moves.append(current_id)
                    target_loc["can_move_to"] = target_moves
    return data

def _repair_missing_items(data):
    print("📦 欠品アイテムの緊急補充チェック中...")
    all_world_items = set()
    locations = data.get("locations", [])
    for loc in locations:
        for item in loc.get("items", []):
            all_world_items.add(item)
    missing_items = []
    for event in data.get("interactions", []):
        trigger = event.get("trigger_item")
        if trigger and (trigger not in all_world_items):
            if trigger not in missing_items:
                missing_items.append(trigger)
    if missing_items and locations:
        start_loc = next((l for l in locations if l["id"] == "loc_1"), locations[0])
        for item in missing_items:
            print(f"  🎁 補給: 幻のアイテム '{item}' を {start_loc['name']} に配置しました")
            start_loc["items"].append(item)
    return data

def _validate_logic(data):
    pass