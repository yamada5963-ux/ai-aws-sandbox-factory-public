import json
import re
import subprocess
import tempfile
from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components
import os
import hmac
import time
import sqlite3
import fcntl
from contextlib import contextmanager

st.set_page_config(page_title="AI Dev Sandbox Factory Public", page_icon="🚀", layout="wide")

# ==========================================
# デモ用パスワード認証
# ==========================================
def load_demo_password():
    env_path = Path(__file__).resolve().parent / ".env"

    if not env_path.is_file():
        return None

    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()

        if line.startswith("DEMO_PASSWORD="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")

    return None

# 同じCodespaces内の全セッションで共有する簡易試行制限。
# IP別ではないため、第三者が全利用者をロックできる点に注意。
SECURITY_DB = Path("/tmp/ai-sandbox-demo-login.sqlite3")
MAX_FAILURES = 5
LOCK_SECONDS = 15 * 60


def login_attempt(password, expected):
    now = time.time()
    with sqlite3.connect(str(SECURITY_DB), timeout=10) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS auth (id INTEGER PRIMARY KEY CHECK(id=1), failures INTEGER NOT NULL, locked_until REAL NOT NULL)")
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("INSERT OR IGNORE INTO auth VALUES (1, 0, 0)")
        failures, locked_until = conn.execute("SELECT failures, locked_until FROM auth WHERE id=1").fetchone()
        if locked_until > now:
            return False, f"ログインを一時停止中です。あと{int((locked_until-now+59)//60)}分後にお試しください。"
        if locked_until and locked_until <= now:
            failures = 0
        if hmac.compare_digest(password, expected):
            conn.execute("UPDATE auth SET failures=0, locked_until=0 WHERE id=1")
            return True, "ログイン成功"
        failures += 1
        new_lock = now + LOCK_SECONDS if failures >= MAX_FAILURES else 0
        conn.execute("UPDATE auth SET failures=?, locked_until=? WHERE id=1", (failures, new_lock))
        if new_lock:
            return False, "5回失敗したため15分間ログインを停止します。"
        return False, f"パスワードが正しくありません。残り{MAX_FAILURES-failures}回。"


# Docker操作は全Streamlitセッションで同時に1件だけ実行する。
@contextmanager
def docker_operation():
    with open("/tmp/ai-sandbox-docker-operation.lock", "a+") as lock_file:
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


demo_password = load_demo_password()

# パスワードが未設定ならアプリを停止
if not demo_password:
    st.error("デモ用パスワードが設定されていません。")
    st.stop()

# 認証状態の初期化
if "demo_authenticated" not in st.session_state:
    st.session_state["demo_authenticated"] = False

# 未認証の場合
if not st.session_state["demo_authenticated"]:

    st.title("🔐 AI Dev Sandbox Factory Public")

    st.info("このデモを利用するにはパスワードが必要です。※5回失敗するとロックします")

    with st.form("demo_login_form"):

        entered_password = st.text_input(
            "デモ用パスワード",
            type="password"
        )

        login_button = st.form_submit_button("ログイン")

    if login_button:
        success, message = login_attempt(entered_password, demo_password)
        if success:
            st.session_state["demo_authenticated"] = True
            st.rerun()
        else:
            st.error(message)

    # 認証前は以降の処理を実行しない
    st.stop()

# ログアウト
if st.sidebar.button("🔓 ログアウト"):

    st.session_state["demo_authenticated"] = False
    st.rerun()

BASE_DIR = Path(__file__).resolve().parent
COMPOSE_FILES = {
    "PostgreSQL": BASE_DIR / "sandbox/postgresql/compose.yaml",
    "LocalStack": BASE_DIR / "sandbox/localstack/compose.yaml",
    "FastAPI": BASE_DIR / "sandbox/fastapi/compose.yaml",
}
LANGUAGES = ["Python", "Java", "Node.js"]
ENVIRONMENTS = list(COMPOSE_FILES)
LOCALSTACK_CONTAINER = "ai-sandbox-localstack"


def run_command(command, timeout=120, input_bytes=None):
    try:
        result = subprocess.run(
            command, input=input_bytes, capture_output=True,
            timeout=timeout, check=False,
        )
        return result.returncode, result.stdout.decode("utf-8", "replace"), result.stderr.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        return 1, "", "実行がタイムアウトしました。"
    except OSError as exc:
        return 1, "", f"コマンドを実行できません: {exc}"

def ensure_docker_network():

    network_name = "ai-sandbox-network"

    # ネットワークが存在するか確認
    code, out, err = run_command(
        ["docker", "network", "inspect", network_name]
    )

    if code == 0:
        return True, "Dockerネットワークは作成済みです。"

    # ネットワークが存在しなければ作成
    code, out, err = run_command(
        ["docker", "network", "create", network_name]
    )

    if code == 0:
        return True, "Dockerネットワークを作成しました。"

    return False, f"Dockerネットワークの作成に失敗しました: {err}"

def compose(environment, args):
    file = COMPOSE_FILES[environment]
    if not file.is_file():
        return 1, "", f"設定ファイルがありません: {file}"
    # PostgreSQL / FastAPIの構築時にネットワークを準備
    if environment in ("PostgreSQL", "FastAPI") and "up" in args:
        success, message = ensure_docker_network()
        if not success:
            return 1, "", message
    return run_command([
        "docker",
        "compose",
        "--env-file",
        str(BASE_DIR / ".env"),
        "-f",
        str(file),
        *args
    ])

def awslocal(args):
    return run_command(["docker", "exec", LOCALSTACK_CONTAINER, "awslocal", *args], timeout=60)


def parse_proposal(text):
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        return None, f"JSON形式が正しくありません: {exc.msg}"
    if not isinstance(data, dict):
        return None, "JSONの最上位はオブジェクトにしてください。"
    required = ("language", "framework", "database", "container")
    if any(not isinstance(data.get(k), str) for k in required):
        return None, "language、framework、database、containerには文字列を指定してください。"
    return {k: data[k].strip() for k in required}, None


def suggested_environment(data):
    if data["container"] != "Docker" or data["language"] != "Python":
        return None
    if data["framework"] == "FastAPI" and data["database"] == "PostgreSQL":
        return "FastAPI"
    if data["framework"] in ("", "なし", "未指定") and data["database"] == "PostgreSQL":
        return "PostgreSQL"
    if data["framework"] in ("", "なし", "未指定") and data["database"] == "S3":
        return "LocalStack"
    return None


def validate(data, selected):
    if not isinstance(data, dict):
        return False, "AI解析結果を取り込んでください。"
    expected = suggested_environment(data)
    if expected is None:
        return False, "提案に含まれる言語・フレームワーク・サービスの組み合わせは未対応です。"
    if selected != expected:
        return False, f"AI提案は{expected}向けですが、選択中は{selected}です。"
    return True, "構成チェックOK"


for key, default in (("language_select", "Python"), ("environment_select", "PostgreSQL"),
                     ("ai_result", None), ("last_result", None)):
    if key not in st.session_state:
        st.session_state[key] = default

st.title("🚀 AI Dev Sandbox Factory Public")
st.caption("開発要件をAIで整理し、承認済みテンプレートからDocker Sandboxを構築するPoC")
st.info("Microsoft 365 Copilotの解析結果を手動で貼り付ける方式です。AI APIの直接連携や任意のアプリ生成はまだ行いません。")

st.subheader("① 開発要件を入力")
requirement = st.text_area(
    "作成したい開発環境",
    value=(
        "PythonでAWS S3を利用するアプリケーションを開発したい。"
        "実際のAWSには接続せず、LocalStackを使用した"
        "Docker環境を構築してください。"
    ),
    height=95
)

st.subheader("② Copilotの解析結果を取り込む")
st.caption("Copilotには language / framework / database / container の4項目を持つJSONだけを出力させてください。")
ai_json = st.text_area(
    "Copilotの解析結果（JSON形式）",
    value='''{
  "language": "Python",
  "framework": "なし",
  "database": "S3",
  "container": "Docker"
}''',
    height=160
)
if st.button("🤖 AI解析結果を反映"):
    parsed, error = parse_proposal(ai_json)
    if error:
        st.error(error)
    else:
        st.session_state["ai_result"] = parsed
        proposed = suggested_environment(parsed)
        if proposed:
            st.session_state["language_select"] = parsed["language"]
            st.session_state["environment_select"] = proposed
            st.session_state["last_result"] = ("success", f"{proposed}を自動選択しました。")
        else:
            st.session_state["last_result"] = ("warning", "提案は未対応です。構築は許可されません。")
        st.rerun()
if st.session_state["last_result"]:
    kind, message = st.session_state["last_result"]
    getattr(st, kind)(message)

st.subheader("③ AI提案と構築対象を確認")
proposal = st.session_state["ai_result"]
if proposal:
    st.json(proposal)
else:
    st.info("まだAI解析結果がありません。")
col1, col2 = st.columns(2)
with col1:
    language = st.selectbox("プログラミング言語", LANGUAGES, key="language_select")
with col2:
    environment = st.selectbox("Sandbox環境", ENVIRONMENTS, key="environment_select")
st.caption("FastAPIは既存テンプレートのWeb APIとPostgreSQLを起動します。任意の要件からコードを生成する機能ではありません。")

st.subheader("④ 構成チェック")
valid, reason = validate(proposal, environment)
if valid:
    st.success(reason)
else:
    st.warning(reason)

st.subheader("⑤ 構築を承認して実行")
approved = st.checkbox("構築対象を確認し、Dockerコンテナの起動を承認します")
if st.button("🚀 承認してSandboxを構築", type="primary", disabled=not (approved and valid)):
    with docker_operation() as acquired:
        if not acquired:
            st.warning("他の利用者がDocker操作中です。しばらくして再試行してください。")
            st.stop()
        with st.spinner("Docker環境を構築しています..."):
            if environment == "FastAPI":
                code, out, err = compose("PostgreSQL", ["up", "-d", "--wait", "--wait-timeout", "60"])
                if code != 0:
                    st.error("PostgreSQLの起動またはヘルスチェックに失敗しました。")
                    st.code(err or out)
                    st.stop()
            code, out, err = compose(environment, ["up", "-d"])
    if code == 0:
        st.success(f"{environment}の起動コマンドが成功しました。状態を確認してください。")
        st.code(out or err or "起動処理が完了しました。")
    else:
        st.error("Sandboxの構築に失敗しました。")
        st.code(err or out)

st.subheader("⑥ 稼働状態・動作確認")
left, right = st.columns(2)
with left:
    if st.button("📊 状態確認"):
        code, out, err = compose(environment, ["ps"])
        if code == 0:
            st.code(out or "稼働中のコンテナはありません。")
        else:
            st.error(err or "状態取得に失敗しました。")
with right:
    if st.button("⏹ Sandboxを停止"):
        with docker_operation() as acquired:
            if not acquired:
                st.warning("他の利用者がDocker操作中です。")
                st.stop()
            code, out, err = compose(environment, ["stop"])
        if code == 0:
            st.success(f"{environment}を停止しました。")
        else:
            st.error(err or "停止に失敗しました。")
if environment == "FastAPI":
    if st.button("🔎 /db-check を確認"):
        code, out, err = run_command(["curl", "-fsS", "--max-time", "10", "http://127.0.0.1:8000/db-check"], timeout=15)
        if code == 0:
            st.success("DB接続APIが応答しました。")
            st.code(out)
        else:
            st.error("DB接続APIの確認に失敗しました。PostgreSQLの稼働状態も確認してください。")
            st.code(err or out)

if environment == "LocalStack":
    st.subheader("⑦ LocalStack S3操作")

    # サンプルHTMLのダウンロード
    st.write("### 🌐 S3動作確認用サンプル")
    st.write(
        "サンプルのindex.htmlをダウンロードし、"
        "S3にアップロードして動作確認できます。"
    )
    sample_html = BASE_DIR / "index.html"
    if sample_html.is_file():
        st.download_button(
            label="📥 サンプルHTMLをダウンロード",
            data=sample_html.read_bytes(),
            file_name="index.html",
            mime="text/html",
            key="download_sample_html"
        )
    else:
        st.warning(
            "サンプルHTMLが見つかりません。"
        )

    if st.button("📂 バケット一覧を取得"):
        code, out, err = awslocal(["s3", "ls"])
        if code == 0:
            st.code(out or "バケットはありません。")
        else:
            st.error(err or "バケット一覧を取得できませんでした。")
    bucket = st.text_input("バケット名", value="ai-sandbox-test")
    valid_bucket = bool(re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", bucket))
    if not valid_bucket:
        st.warning("バケット名は3～63文字の英小文字・数字・ピリオド・ハイフンで指定してください。")
    if st.button("📄 ファイル一覧を取得", disabled=not valid_bucket):
        code, out, err = awslocal(["s3", "ls", f"s3://{bucket}/"])
        if code == 0:
            st.code(out or "ファイルはありません。")
        else:
            st.error(err or "ファイル一覧を取得できませんでした。")
    uploaded = st.file_uploader("アップロードするファイルを選択", max_upload_size=10)
    if st.button("⬆ S3へアップロード", disabled=(uploaded is None or not valid_bucket)):
        if uploaded.size > 10 * 1024 * 1024:
            st.error("10MBを超えるファイルはアップロードできません。")
        else:
            filename = Path(uploaded.name).name
            if not filename or filename in (".", "..") or any(x in filename for x in ("/", "\\", "\n", "\r")):
                st.error("ファイル名が不正です。")
            else:
                with docker_operation() as acquired:
                    if not acquired:
                        st.warning("他の利用者がDocker操作中です。")
                        st.stop()
                    with tempfile.NamedTemporaryFile() as temp:
                        temp.write(uploaded.getvalue())
                        temp.flush()
                        code, out, err = run_command(["docker", "cp", temp.name, f"{LOCALSTACK_CONTAINER}:/tmp/sandbox-upload"], timeout=60)
                        if code == 0:
                            code, out, err = awslocal(["s3", "cp", "/tmp/sandbox-upload", f"s3://{bucket}/{filename}"])
                if code == 0:
                    st.success(f"{filename} をアップロードしました。")
                else:
                    st.error(err or "アップロードに失敗しました。")
# ==========================================
# S3 HTMLプレビュー
# ==========================================

if environment == "LocalStack":

    st.subheader("🌐 S3ホームページプレビュー")

    st.write(
        "LocalStackのS3に保存したindex.htmlを取得し、"
        "ホームページとして表示します。"
    )

    if st.button("🌐 S3のHTMLをプレビュー"):

        code, out, err = run_command(
            [
                "docker",
                "exec",
                LOCALSTACK_CONTAINER,
                "awslocal",
                "s3",
                "cp",
                "s3://ai-sandbox-test/index.html",
                "-"
            ],
            timeout=60
        )

        if code == 0:

            st.success(
                "S3からindex.htmlを取得しました！"
            )

            components.html(
                out,
                height=650,
                scrolling=True
            )

        else:

            st.error(
                "S3からHTMLを取得できませんでした。"
            )

            st.code(err)

st.divider()
st.caption("期間限定デモ用：共通パスワードと簡易操作制限を実装。公開URLの取り扱いに注意してください。")
