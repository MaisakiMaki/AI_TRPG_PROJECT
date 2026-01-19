# narrator_agent.py
from google.genai import types
from config import client, MODEL_NAME
import json
import re

def run_narrator(user_action, judge_result, scenario_data, game_state, chat_history):
    
    # 1. 場所データの取得
    current_loc_id = game_state["current_location_id"]
    current_loc_data = next((loc for loc in scenario_data["locations"] if loc["id"] == current_loc_id), None)
    
    location_name = current_loc_data["name"] if current_loc_data else "不明な場所"
    
    # アイテムリストの整形
    items_text = ", ".join(game_state['items']) if game_state['items'] else "なし"
    
    # ★新機能: フラグ情報の整形（ナレーターに今の状態を教える）
    current_flags = game_state.get("flags", {})
    if current_flags:
        # { "hatch_unlocked": True } -> "hatch_unlocked: True" という文字列にする
        flags_text = ", ".join([f"{k}: {v}" for k, v in current_flags.items()])
    else:
        flags_text = "特になし"

    # 判定結果をシンプルな日本語にする（JSON隠し）
    is_success = judge_result.get("success", False)
    result_status = "【成功】" if is_success else "【失敗】"
    judge_msg = judge_result.get("message", "なし")
    
    # AIに見せるための「指示書」を作る
    instruction_text = f"""
    判定結果: {result_status}
    状況詳細: {judge_msg}
    """

    # 2. ナレーターへの絶対命令プロンプト
    system_prompt = f"""
    あなたはTRPGのテキスト出力エンジンです。
    与えられた【判定結果】と【現在の世界の状態(フラグ)】に従い、結果の描写のみを行ってください。

    【現在の状況】
    - 現在地名: {location_name}
    - 所持品: {items_text}
    - 世界の状態(フラグ): {flags_text}
    - プレイヤー行動: {user_action}

    【重要：判定結果への服従】
    {instruction_text}

    【執筆ルール（絶対厳守）】
    1. **判定が「失敗」の場合:**
       - 絶対に目的を達成させないでください。
       - 「できない」「失敗した」という事実を、絶望的に描写してください。

    2. **判定が「成功」の場合:**
       - 行動が成功した様子を描写してください。
    
    3. **世界の状態(フラグ)の反映:**
       - もしフラグに「unlocked: True」や「fixed: True」があれば、それを前提に描写してください。
       - 例: `hatch_unlocked: True` なら、「ハッチのロックは解除されている」と描写する。

    4. **禁止事項:**
       - JSONデータの出力禁止。
       - システムログの出力禁止。
       - 隠し扉や謎のアイテムを勝手に登場させないでください。
       -出力は全て日本語にしてください。

    5.4. **場所の捏造禁止 (重要):**
       - あなたは今「{location_name}」にいます。
       - アイテムを見つけたからといって、勝手に「物資保管庫」や「倉庫」などの別の部屋に場面を飛ばさないでください。
       - 必ず「{location_name}の棚」「{location_name}の床」など、現在の場所の中で完結させてください。

    【環境定義】
    - 深海: 外は即死。水圧警告中。
    """

    try:
        # 過去の会話履歴を少し渡す（JSON除去済み）
        clean_history = []
        for log in chat_history[-2:]:
            if "{" not in log and "}" not in log:
                clean_history.append(log)
        
        context = "\n".join(clean_history)
        
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=f"文脈:\n{context}\n\n上記の指示に従い、続きを描写せよ。",
            config=types.GenerateContentConfig(system_instruction=system_prompt)
        )
        
        text = response.text

        # 整形処理
        if "{" in text:
            text = re.sub(r"\{.*?\}", "", text, flags=re.DOTALL)
        
        return text.strip()

    except Exception as e:
        return f"(描写エラー: {e})"