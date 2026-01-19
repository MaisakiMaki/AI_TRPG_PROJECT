# main.py
import sys
import time
import scenario_maker
import judge_agent
import narrator_agent
import random
import json
try:
    import readline
except ImportError:
    pass

def main():
    print("\n=== ♾️  Infinite Text Adventure AI ♾️  ===\n")
    
    # 1. シナリオ生成
    theme = input("遊びたいテーマを入力してください（例: 深海、ゾンビ、魔法学校）\n> ")
    if not theme: theme = "見知らぬ部屋からの脱出"
    
    scenario_data = scenario_maker.generate_scenario(theme)
    
    # データ生成チェック
    if not scenario_data or "locations" not in scenario_data:
        print("シナリオ生成に失敗しました。もう一度やり直してください。")
        return

    # ★★★ ここに追加！デバッグ用ファイル保存 ★★★
    with open("scenario_debug.json", "w", encoding="utf-8") as f:
        json.dump(scenario_data, f, indent=2, ensure_ascii=False)
    print("📝 デバッグ用ファイル 'scenario_debug.json' を保存しました。")

    # 2. 初期設定
    # 最初の場所をスタート地点とする
    start_loc = scenario_data["locations"][0]

    player_stats = {
    "STR": 60, # 筋力
    "DEX": 50, # 敏捷
    "INT": 70, # 知性
    "LUCK": 50 # 運

    }
    
    game_state = {
        "current_location_id": start_loc["id"],
        "items": [],
        "flags": {},
        "stats": player_stats,
        "game_cleared": False,
        "game_over": False
        
    }
    
    

    print(f"\n📖 タイトル: {scenario_data.get('title', '無題')}")
    print("-" * 50)
    print(f"【導入】\n{scenario_data.get('intro', '')}")
    print("-" * 50)
    
    chat_history = [f"GM: {scenario_data.get('intro', '')}"]

    # 3. メインループ
    while not game_state["game_cleared"] and not game_state["game_over"]:
        
        # ユーザー入力
        user_input = input("\nあなたの行動 > ")
        if user_input.lower() in ["exit", "quit", "終了"]:
            break

        if user_input == "debug":
            print("\n🔧 --- DEBUG INFO ---")
            print(f"現在地ID: {game_state['current_location_id']}")
            print(f"所持品: {game_state['items']}")
            print(f"現在のフラグ: {json.dumps(game_state.get('flags', {}), indent=2, ensure_ascii=False)}")
            print("-" * 20)
            print("【シナリオの正解データ(Interactions)】")
            for event in scenario_data.get("interactions", []):
                print(f"- トリガー: {event.get('trigger_item', 'なし')}")
                print(f"  ターゲット: {event.get('target_location_id', 'どこでも')}")
                print(f"  結果: {event.get('updates', {})}")
            print("---------------------\n")
            continue
        
        # --- A. 判定 (Judge) ---
        print(" (判定中...)")
        judge_result = judge_agent.run_judge(user_input, game_state, scenario_data)
        dice_check = judge_result.get("dice_check")
    
        # AIが「ダイス判定が必要だ」と言ってきた場合
        if dice_check and dice_check.get("required_stat"):
            stat_name = dice_check["required_stat"]
            mod = dice_check.get("difficulty_mod", 0)
            
            # 目標値 = ステータス + 補正
            target_value = game_state["stats"].get(stat_name, 50) + mod
            
            # 1D100を振る
            dice_val = random.randint(1, 100)
            print(f"\n🎲 ダイスロール({stat_name})! 目標: {target_value} <= 出目: {dice_val}")

            is_critical = False
            is_fumble = False
            
        
            if dice_val <= 5:
                print("✨✨ 決定的成功（クリティカル）！ ✨✨")
                is_critical = True
                judge_result["success"] = True
                judge_result["message"] = f"奇跡が起きた！({stat_name} クリティカル)"
                # クリティカルボーナスとして、何か良いことが起きるようにナレーターに伝える情報を追加してもいい
                judge_result["updates"]["is_critical"] = True
                if "updates" in judge_result:
                        # フラグ更新
                        if "update_flags" in judge_result["updates"]:
                            for k, v in judge_result["updates"]["update_flags"].items():
                                game_state["flags"][k] = v
                                print(f"🚩 フラグ更新(ダイス成功): {k} = {v}")

            elif dice_val >= 95:
                print("💀💀 致死的失敗（ファンブル）... 💀💀")
                is_fumble = True
                judge_result["success"] = False
                judge_result["message"] = f"最悪の事態だ...({stat_name} ファンブル)"
                judge_result["updates"]["is_fumble"] = True

            # 通常判定
            else:
                if dice_val <= target_value:
                    print("✨ 成功！")
                    judge_result["success"] = True
                    if "updates" in judge_result:
                        # フラグ更新
                        if "update_flags" in judge_result["updates"]:
                            for k, v in judge_result["updates"]["update_flags"].items():
                                game_state["flags"][k] = v
                                print(f"🚩 フラグ更新(ダイス成功): {k} = {v}")
                else:
                    print("☁️ 失敗...")
                    judge_result["success"] = False
                    # ★ここを変更！
                    # 単なる定型文ではなく、状況に合わせた失敗描写にする
                    judge_result["message"] = f"【失敗】{user_input}を試みたが、うまくいかなかった。"
        
        # システムメッセージがあれば表示
        if judge_result.get("message"):
            print(f">> System: {judge_result['message']}")

        # --- B. 状態更新 (Update State) ---
        updates = judge_result.get("updates", {})
        
        # 1. 移動処理
        if updates.get("new_location_id"):
            new_id = updates["new_location_id"]
            
            # 行き先がシナリオデータ内に実在するかチェック
            destination_exists = any(loc["id"] == new_id for loc in scenario_data["locations"])
            
            if destination_exists:
                game_state["current_location_id"] = new_id
                print(f"🚪 エリア移動 -> {new_id}")
            else:
                print(f"⚠️ エラー: 移動先ID '{new_id}' がデータに存在しません！ 移動をキャンセルしました。")
                # 必要ならここでフラグを戻すなどの処理もできるけど、とりあえず移動だけ阻止
        
        # 2. アイテム入手 (複数対応版)
        # AIが "get_items" (リスト) で返してくるか、"get_item" (単体文字) で返してくるか、
        # 両方のパターンに対応できるようにしておくと安全だ。
        new_items = []
        if "get_items" in updates:
            new_items = updates["get_items"]
        elif "get_item" in updates:
            new_items = [updates["get_item"]] # リストに変換
            
        for item in new_items:
            # A. 自分の持ち物に追加
            if item not in game_state["items"]:
                game_state["items"].append(item)
                print(f"★ アイテム入手: {item}")
                
                # B. シナリオデータ（部屋）から削除する処理
                for loc in scenario_data["locations"]:
                    if loc["id"] == game_state["current_location_id"]:
                        if item in loc.get("items", []):
                            loc["items"].remove(item)
                            # print(f"（デバッグ: {item} を部屋から削除）")
        
        # 3. アイテム消費 (複数対応版)
        removed_items = []
        if "remove_items" in updates:
            removed_items = updates["remove_items"]
        elif "remove_item" in updates:
            removed_items = [updates["remove_item"]]

        for item in removed_items:
            if item in game_state["items"]:
                game_state["items"].remove(item)
                print(f"▼ アイテム消費: {item}")

        if "update_flags" in updates:
            # AIが {"hatch_unlocked": True} みたいに送ってくるので、それを反映
            for key, value in updates["update_flags"].items():
                game_state["flags"][key] = value
                print(f"🚩 フラグ更新: {key} = {value}")
        
        # 4. クリア/ゲームオーバー判定
        if updates.get("event_result") == "clear":
            game_state["game_cleared"] = True
        elif updates.get("event_result") == "game_over":
            game_state["game_over"] = True

        # --- C. 描写 (Narrator) ---
        print(" (執筆中...)")
        # ナレーターには「今の場所の名前」も教えてあげると描写しやすい
        current_loc_name = next((l["name"] for l in scenario_data["locations"] if l["id"] == game_state["current_location_id"]), "不明な場所")
        
        story = narrator_agent.run_narrator(
            user_input,
            judge_result,
            scenario_data,
            game_state,  # ★これを追加
            chat_history
        )
        
        print("\n" + "="*50)
        print(story)
        print("="*50)
        
        # 履歴更新
        chat_history.append(f"Player: {user_input}")
        chat_history.append(f"GM: {story}")

    # 終了後
    if game_state["game_cleared"]:
        print("\n🎉 CONGRATULATIONS! 脱出成功！ 🎉")
    elif game_state["game_over"]:
        print("\n💀 GAME OVER... 💀")

if __name__ == "__main__":
    main()