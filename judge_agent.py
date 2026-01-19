# judge_agent.py
from google.genai import types
from config import client, MODEL_NAME
import json

def run_judge(user_action, game_state, scenario_data):
    """
    user_action: ユーザーの入力
    game_state: { "current_location_id": "...", "items": [...], "stats": {...} }
    scenario_data: Makerが作ったJSON
    """
    
    # 1. 現在地のデータ取得
    current_loc_id = game_state["current_location_id"]
    current_loc = next((loc for loc in scenario_data["locations"] if loc["id"] == current_loc_id), None)
    
    
    if not current_loc:
        return {"success": False, "message": "エラー: 現在地データ喪失", "updates": {}}

    # 2. 移動可能リストの作成
    movable_locations = []
    if "can_move_to" in current_loc:
        for target_id in current_loc["can_move_to"]:
            target_data = next((l for l in scenario_data["locations"] if l["id"] == target_id), None)
            if target_data:
                movable_locations.append(f"{target_data['name']} (ID: {target_id})")
    
    current_flags = game_state.get("flags", {})
    for flag_name, is_on in current_flags.items():
        if is_on: # フラグがONなら
            # interactionsの中から、このフラグを立てるイベントを探し、その new_location_id を探す
            for event in scenario_data.get("interactions", []):
                updates = event.get("updates", {})
                updated_flags = updates.get("update_flags", {})
                
                # フラグが一致するかチェック
                if flag_name in updated_flags:
                    new_loc_id = None
                    
                    # パターン1: "new_location_id" キーがある場合 (プロンプト通りの素直なAI)
                    if "new_location_id" in updates:
                        new_loc_id = updates["new_location_id"]
                        
                    # パターン2: "new_exits" キーがある場合 (今回のように気を利かせたAI)
                    # 構造: "new_exits": { "loc_1": { "通路": "loc_2" } }
                    elif "new_exits" in updates:
                        # 辞書の中身を掘ってIDを探す (簡易的な実装)
                        for src_loc, exits in updates["new_exits"].items():
                            for exit_name, target_id in exits.items():
                                new_loc_id = target_id
                                break # 1つ見つかればとりあえずOKとする
                    
                    # IDが見つかったらリストに追加
                    if new_loc_id:
                        target_data = next((l for l in scenario_data["locations"] if l["id"] == new_loc_id), None)
                        if target_data:
                            movable_name = f"{target_data['name']} (ID: {new_loc_id})"
                            if movable_name not in movable_locations:
                                movable_locations.append(movable_name)

    # 3. 正解イベント（Interactions）の抽出
    relevant_interactions = scenario_data.get("interactions", [])
    current_loc_id = game_state["current_location_id"]
    
    for event in relevant_interactions:
        trigger = event.get("trigger_item")
        target_loc = event.get("target_location_id")
        
        # ★★★ 修正ポイント: トリガーがない（None）なら、このイベントはスキップ！ ★★★
        if not trigger:
            continue
        
        updates = event.get("updates", {})
        if "update_flags" in updates:
            # 「このイベントが立てようとしているフラグ」が、すでに全部ONになってるか確認
            is_already_done = True
            current_flags = game_state.get("flags", {})
            
            for key, value in updates["update_flags"].items():
                # もしフラグがまだ立っていない、あるいは値が違うなら「まだ終わってない」
                if current_flags.get(key) != value:
                    is_already_done = False
                    break
            
            # すでに終わってるイベントなら、無視して次（移動イベント等）を探しに行く
            if is_already_done:
                continue

        # 条件: 現在地が一致（または指定なし） AND 入力にアイテム名が含まれている AND アイテムを持っている
        if (target_loc is None or target_loc == current_loc_id) and \
           (trigger in user_action) and \
           (trigger in game_state["items"]):
            
            return {
                "action_type": "puzzle",
                "success": True,
                "message": event.get("message", "仕掛けが作動した！"),
                "updates": event.get("updates", {})
            }
        
    room_items_text = json.dumps(current_loc.get("items", []), ensure_ascii=False)
    system_prompt = f"""
    あなたはTRPGのゲームマスター（判定エンジン）です。
    ユーザーの行動を以下の優先順位で判定してください。

    【基本ルール】
    - ユーザーの行動を判定し、JSONで結果を返してください。

    [現在の状況]
    - 現在地: {current_loc['name']} ({current_loc['description']})
    - 部屋にあるアイテム(未取得): {room_items_text}  <-- ★ これを追加！
    - 所持品: {json.dumps(game_state['items'], ensure_ascii=False)}
    - プレイヤー能力値: {json.dumps(game_state['stats'], ensure_ascii=False)}

    【特殊コマンド: ヒント】
    ユーザーが「ヒント」「わからない」「詰んだ」と言った場合、
    シナリオデータ(Interactions)を参照し、次に何をすべきかのヒントを出力してください。
    - format: {{"action_type": "hint", "success": true, "message": "（例: 物資保管庫の棚をよく見てみよう。そこにバッテリーがあるかもしれない。）", "updates": {{}} }}

    [判定ロジック】
   1. 【確定成功】正解データとの一致:
       シナリオデータの `interactions` を確認し、以下の条件を満たすかチェックしてください。
       
       ★条件: ユーザーの入力文の中に、`trigger_item` の名前が含まれていること。
       （例: trigger="バッテリー", input="バッテリーを接続する" -> OK）
       （例: trigger="鍵", input="ドアを開ける" -> アイテム名がないのでNG。ただし既に持っている場合は考慮しても良い）

       - 該当する場合:
         "action_type": "puzzle"
         "success": true
         "message": interactions内のmessageを使う
         "updates": interactions内のupdatesを使う

    2.【移動判定】:
       - 現在地(`current_loc`)の `can_move_to` に含まれる場所への移動: "success": true
       
       ★重要: ロックされた扉の判定ルール
       - もし移動先がロックされているような描写があっても、現在のフラグ(`flags`)を見て判断してください。
       - 例: `airlock_open: true` というフラグがあるなら、「エアロック」への移動は "success": true として許可してください。
       - 逆にフラグがないなら、「ロックされていて開かない」として "success": false にしてください。

   3. 【ダイス判定】不確実なアクション:
       正解データにないが、物理的に可能な行動（例: ドアを蹴破る、配線を無理やり直す）の場合。
       - `dice_check` フィールドを出力してください。
       - `success` は一旦 null にしてください。
       
       ★重要: 状況変化の予測
       - もしダイスが成功したら世界が変わるはずなら、`updates` にその変化を予測して書いてください。
       - 例: 「配線を直す」 -> "updates": {{ "update_flags": {{ "fixed_wiring": true }} }}
       - 例: 「ドアを蹴る」 -> "updates": {{ "update_flags": {{ "door_broken": true }} }}
       - ※ここで定義した updates は、メインシステムでダイスが成功した時のみ適用されます。
       
    4. 【ダイス判定】不確実なアクション:
       正解データにないが、物理的に可能な行動（例: ドアを蹴破る、聞き耳、隠れる）の場合。
       - `dice_check` フィールドを出力してください。
       - 推奨ステータス(STR, DEX, INT, LUCK)と、難易度補正(-50〜+50)を指定します。
       - `success` は一旦 null にしてください（メインシステムでサイコロを振って決めます）。

    5. 【失敗】不可能・無意味な行動:
       上記に当てはまらない、または物理的に不可能な行動。
       - success: false
       - message: **失敗の理由を具体的に書いてください。**
         (例: "壁を叩いたが、硬くて壊れなかった。", "そこには何もない。")
       - **重要: 存在しないものを「ある」と言ってはいけません。**
    
    6. 【致死的行動（即死トラップ）】:
       物理的に考えて「それをしたら死ぬだろう」という行動（例: 深海で窓を開ける、マグマに飛び込む、爆弾を殴る）の場合。
       - "success": true (行動自体はできてしまう)
       - "message": "死亡に至る描写（例: 水圧で押しつぶされた...）"
       - "updates": {{
           "event_result": "game_over"
         }}
    7. 【アイテム取得ルール】:
        ユーザーが「部屋にあるアイテム」を取得しようとした場合（例:「探す」「拾う」）、
        ダイス判定なしで自動的に成功("success": true)とし、
        "updates": {{ "get_item": "アイテム名" }} を出力してください。

    [出力形式(JSON)]
    {{
      "action_type": "puzzle" or "check" or "invalid",
      "success": true/false/null,
      "message": "判定理由や状況説明",
      
      // ダイスが必要な場合のみ出力
      "dice_check": {{
          "required_stat": "STR" (or DEX, INT, LUCK),
          "difficulty_mod": -10 (例: 難しい=-20, 簡単=+10)
      }},

      "updates": {{
        "new_location_id": "移動先のID",
        "get_items": ["アイテム名1", "アイテム名2"],
        "remove_items": ["消費アイテム名"],
        "event_result": "clear" or "unlock"
      }}
    }}
    """

    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=user_action,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                response_mime_type="application/json"
            )
        )
        return json.loads(response.text)
    except Exception as e:
        print(f"❌ 判定エラー: {e}")
        return {"success": False, "message": "判定不能", "updates": {}}