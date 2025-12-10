from flask import Flask, request, render_template_string
import pickle
import jieba
import time
import re

app = Flask(__name__)

# --- 全域載入索引 ---
print("正在啟動 Web Server，載入索引中...")
try:
    with open("index.pkl", "rb") as f:
        data = pickle.load(f)
        inverted_index = data['index']
        documents = data['documents']
        # 統計資訊 
        total_docs = len(documents)
        total_terms = len(inverted_index)
        print(f"索引載入完成！共 {total_docs} 篇文章，{total_terms} 個關鍵字。")
except FileNotFoundError:
    # 預防還沒跑 indexer.py 就執行 app.py
    print("尚未找到 index.pkl，請先執行 indexer.py")
    inverted_index = {}
    documents = []
    total_docs = 0
    total_terms = 0

def get_snippet(text, query_terms, length=120):
    """
    產生摘要並標記關鍵字位置
    """
    if not query_terms:
        return text[:length] + "..."
        
    # 找到第一個關鍵字出現的位置
    start_pos = 0
    for term in query_terms:
        pos = text.lower().find(term.lower())
        if pos != -1:
            start_pos = max(0, pos - 20) # 往前多取一點讓語意完整
            break
            
    snippet = text[start_pos : start_pos + length]
    if start_pos > 0:
        snippet = "..." + snippet
    if start_pos + length < len(text):
        snippet = snippet + "..."
    return snippet

def search_engine(query, mode='normal'):
    if not query:
        return [], 0

    start_time = time.time()

    # 1) 斷詞：不管什麼模式都先切一次
    query_terms = [t for t in jieba.cut(query) if t.strip()]

    scores = {}

    # 2) 用倒排索引計算 TF-IDF 分數（跟原本一樣）
    for term in query_terms:
        if term in inverted_index:
            for doc_id, score in inverted_index[term]:
                scores[doc_id] = scores.get(doc_id, 0) + score

    # 若完全沒有命中任何 term，就讓每篇文件先有 0 分
    if not scores:
        scores = {doc_id: 0 for doc_id in range(len(documents))}

    # 先依 TF-IDF 分數排序
    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)

    results = []
    WINDOW = 30  # 片語模式下，允許的最大距離（字元數，可自己調）

    for doc_id, score in ranked:
        doc = documents[doc_id]
        text = doc['text']

        # -------------------------
        # 片語模式：所有詞都要出現，
        # 而且出現位置必須「距離不超過 WINDOW」
        # -------------------------
        if mode == 'phrase' and query_terms:
            ok = True
            positions = []

            for term in query_terms:
                pos = text.find(term)
                if pos == -1:          # 有一個詞沒出現 → 直接淘汰
                    ok = False
                    break
                positions.append(pos)

            if not ok:
                continue

            # 最遠與最近的出現位置差太大 → 視為不夠「黏在一起」
            if max(positions) - min(positions) > WINDOW:
                continue

            # 再簡單過濾一次極低分數（避免奇怪噪音）
            if score <= 0:
                continue

        # 3) 產生摘要與 highlight（兩種模式都一樣）
        snippet_keys = query_terms
        raw_snippet = get_snippet(text, snippet_keys)

        highlighted_snippet = raw_snippet
        for term in snippet_keys:
            if not term:
                continue
            pattern = re.compile(re.escape(term), re.IGNORECASE)
            highlighted_snippet = pattern.sub(
                f'<span class="highlight">{term}</span>',
                highlighted_snippet
            )

        results.append({
            'title': doc['title'],
            'url': doc['url'],
            'score': round(score, 4),
            'snippet': highlighted_snippet
        })

        if len(results) >= 10:
            break

    execution_time = time.time() - start_time
    return results, execution_time

# --- HTML 模板 (使用 Bootstrap 美化) ---
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="zh-TW">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>體育搜尋引擎</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <style>
        body { background-color: #f8f9fa; font-family: "Microsoft JhengHei", sans-serif; }
        .hero-section { background: linear-gradient(135deg, #0d6efd, #0dcaf0); color: white; padding: 60px 0; margin-bottom: 30px; box-shadow: 0 4px 6px rgba(0,0,0,0.1); }
        .search-card { background: white; padding: 30px; border-radius: 15px; box-shadow: 0 10px 20px rgba(0,0,0,0.1); margin-top: -50px; }
        .result-card { border: none; border-left: 5px solid #0d6efd; margin-bottom: 20px; transition: transform 0.2s; }
        .result-card:hover { transform: translateY(-3px); box-shadow: 0 5px 15px rgba(0,0,0,0.1); }
        .result-title { font-size: 1.25rem; font-weight: bold; text-decoration: none; color: #0d6efd; }
        .result-url { font-size: 0.85rem; color: #28a745; margin-bottom: 5px; }
        .result-snippet { color: #555; font-size: 0.95rem; line-height: 1.6; }
        .highlight { color: #d63384; font-weight: bold; background-color: #fff0f5; padding: 0 2px; border-radius: 3px; }
        .stats-badge { font-size: 0.9rem; background: rgba(255,255,255,0.2); padding: 5px 15px; border-radius: 20px; }
        .score-badge { font-size: 0.8rem; background: #6c757d; color: white; padding: 2px 8px; border-radius: 4px; }
    </style>
</head>
<body>

    <div class="hero-section text-center">
        <div class="container">
            <h1 class="display-4 fw-bold">🏀 體育專欄 Search Engine</h1>
            <p class="lead">專屬於體育新聞的垂直搜尋引擎</p>
            <div class="mt-3">
                <span class="stats-badge">📚 已索引文章：{{ total_docs }} 篇</span>
                <span class="stats-badge ms-2">🔑 關鍵字庫：{{ total_terms }} 個</span>
            </div>
        </div>
    </div>

    <div class="container">
        <div class="row justify-content-center">
            <div class="col-md-8">
                <div class="search-card">
                    <form action="/" method="get" class="d-flex flex-wrap gap-2">
                        <input type="text" name="q" class="form-control form-control-lg"
                            value="{{ query }}"
                            placeholder="輸入關鍵字 (例如: 中華隊, 大谷翔平)..." autofocus>

                        <select name="mode" class="form-select form-select-lg" style="max-width: 180px;">
                            <option value="normal" {% if mode != 'phrase' %}selected{% endif %}>一般搜尋</option>
                            <option value="phrase" {% if mode == 'phrase' %}selected{% endif %}>片語搜尋</option>
                        </select>

                        <button type="submit" class="btn btn-primary btn-lg px-4">搜尋</button>
                    </form>
                </div>
            </div>
        </div>

        {% if query %}
        <div class="row justify-content-center mt-5">
            <div class="col-md-8">
                <p class="text-muted mb-4">
                    🔍 搜尋 "<b>{{ query }}</b>" 找到 {{ results|length }} 筆結果 
                    <small>
                        (耗時 {{ "%.4f"|format(exec_time) }} 秒，
                        模式：{{ '片語搜尋' if mode == 'phrase' else '一般搜尋' }})
                    </small>
                </p>

                {% for res in results %}
                <div class="card result-card shadow-sm">
                    <div class="card-body">
                        <div class="d-flex justify-content-between align-items-start">
                            <a href="{{ res.url }}" class="result-title" target="_blank">{{ res.title }}</a>
                            <span class="score-badge" title="Relevance Score">Score: {{ res.score }}</span>
                        </div>
                        <div class="result-url text-truncate">{{ res.url }}</div>
                        <div class="result-snippet">{{ res.snippet | safe }}</div>
                    </div>
                </div>
                {% endfor %}

                {% if results|length == 0 %}
                <div class="text-center py-5 text-muted">
                    <h4>🤷‍♂️ 找不到相關新聞</h4>
                    <p>試試看其他關鍵字？例如：NBA, 棒球, 冠軍</p>
                </div>
                {% endif %}
            </div>
        </div>
        {% endif %}

        <footer class="text-center mt-5 mb-4 text-muted small">
            <p>&copy; 2025 Term Project II - Information Retrieval</p>
        </footer>
    </div>

</body>
</html>
"""

@app.route('/')
def home():
    query = request.args.get('q', '')
    mode = request.args.get('mode', 'normal')  # 新增：搜尋模式（normal / phrase）
    
    results = []
    exec_time = 0
    if query:
        results, exec_time = search_engine(query, mode=mode)
    
    return render_template_string(
        HTML_TEMPLATE, 
        query=query, 
        results=results, 
        exec_time=exec_time,
        total_docs=total_docs,
        total_terms=total_terms,
        mode=mode   # 傳給前端，讓選單顯示正確
    )

if __name__ == '__main__':
    app.run(debug=True, port=5000)